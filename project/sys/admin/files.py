"""
# 文件管理服务 / File manager service

FileService 零参构造，经 ctx.module.load("sys/admin/files", class_name="FileService",
singleton=True) 单例加载；承载 root 范围内的全部文件管理逻辑：目录列表、文本读取、原子保存（sha256
冲突检测、保留权限、保持符号链接）、新建、重命名与删除。路径统一为相对 root 的 POSIX 路径（"" 为
root），包含隐藏项；拒绝空段、"."/".."、绝对路径、反斜杠、NUL 与超长路径，并以 resolve +
is_relative_to 阻止越界。root 外符号链接在读/列/进入/保存时返回 403；删除/重命名只操作链接本身，
且父目录必须解析在 root 内。项目级错误直接返回 JSON（H2-7108/7111/7112）；非法输入抛 H2-7003，
由处理器边界转为 400。
FileService is zero-arg and loaded as a singleton through ctx.module.load(...); it holds all
root-scoped file manager logic: directory listing, text reading, atomic save (sha256 conflict
check, mode preservation, symlink preservation), create, rename and delete. Paths are POSIX paths
relative to root ("" = root) and hidden entries are included; empty segments, "."/"..", absolute
paths, backslashes, NUL and over-long paths are rejected, and resolve + is_relative_to prevents
escapes. Symlinks outside root are denied when read, listed, entered or saved; delete/rename act
on the link itself with a parent resolving inside root. Project-level errors are returned as JSON
(H2-7108/7111/7112); invalid input raises H2-7003 and becomes 400 at the handler boundary.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) MAX_FILE_BYTES (int): # 文本编辑上限 256 KiB。Text edit limit 256 KiB.
(variable) MAX_LIST_ENTRIES (int): # 目录列表上限 2000 项。List entry cap.
(variable) MAX_PATH_LEN (int): # 相对路径最大字符数 2048。Max relative path length.
```

## Classes
```
class FileService: # root 范围文件管理服务。Root-scoped file manager service.
```
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from h2code.error import H2Error
from h2code.server import Response

MAX_FILE_BYTES = 256 * 1024
_WINDOWS_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_WINDOWS_INVALID = frozenset('<>:"|?*')


def _validate_new_name(name: str) -> None:
    """# 校验新建/重命名目标名（拒绝 Windows 保留名/非法字符/尾随点空格；内部）。Validate a new name."""
    if not name or name in {".", ".."} or len(name) > 255:
        raise _bad_request("Invalid file name", name=name[:80])
    if any(ord(char) < 32 for char in name) or any(char in _WINDOWS_INVALID for char in name):
        raise _bad_request("Invalid file name", name=name[:80])
    if name.endswith((" ", ".")):
        raise _bad_request("Invalid file name", name=name[:80])
    if name.split(".", 1)[0].upper() in _WINDOWS_RESERVED:
        raise _bad_request("Invalid file name", name=name[:80])


MAX_LIST_ENTRIES = 2000
MAX_PATH_LEN = 2048
ROOT_OUTSIDE_LABEL = "（root 外）"
ACCESS_REF = "sys/admin/access"
AUTH_REF = "sys/admin/auth"
SYSTEM_ROLE = "system"
H2_FORBIDDEN = "H2-7108"
H2_NOT_FOUND = "H2-7111"
H2_CONFLICT = "H2-7112"
H2_INVALID = "H2-7003"
MSG_PERMISSION_DENIED = "Permission denied"
MSG_NOT_FOUND = "File not found"
MSG_ALREADY_EXISTS = "File already exists"
MSG_CHANGED_ON_DISK = "File changed on disk"
_HASH_CHUNK = 1024 * 1024
_LANGUAGE_BY_SUFFIX: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".json": "json",
    ".css": "css",
    ".html": "htmlmixed",
    ".htm": "htmlmixed",
    ".vue": "htmlmixed",
    ".xml": "xml",
    ".svg": "xml",
    ".md": "markdown",
    ".markdown": "markdown",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
}


def _language_for(rel: str) -> str:
    """# 按扩展名映射编辑器语言模式。Map a path extension to an editor language mode."""
    return _LANGUAGE_BY_SUFFIX.get(Path(rel).suffix.lower(), "text")


def _sha256_hex(data: bytes) -> str:
    """# 计算字节的 SHA-256 十六进制摘要。Hex SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def _decode_text(data: bytes) -> str | None:
    """# 解码 UTF-8 文本；含 NUL 或非法编码返回 None。Decode UTF-8 text or None."""
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _hash_stream(handle: Any) -> str:
    """# 流式计算剩余字节的 SHA-256（内部）。Hash remaining stream bytes (internal)."""
    digest = hashlib.sha256()
    for chunk in iter(lambda: handle.read(_HASH_CHUNK), b""):
        digest.update(chunk)
    return digest.hexdigest()


def _bad_request(message: str, **context: Any) -> H2Error:
    """# 构造 H2-7003 参数错误（内部）。Build an H2-7003 request error (internal)."""
    return H2Error(H2_INVALID, message, context=context or None)


def _invalid_path(reason: str) -> H2Error:
    """# 构造非法路径的 H2-7003 错误（内部）。Build an invalid-path error (internal)."""
    return _bad_request("Invalid path", reason=reason)


def validate_rel_path(raw: Any, *, allow_root: bool = True) -> str:
    """
    # 校验 root 相对 POSIX 路径 / Validate a root-relative POSIX path

    路径必须是 str 且不超过 MAX_PATH_LEN；拒绝绝对路径、反斜杠、NUL、空段以及 "."/".."。
    "" 仅表示 root，allow_root=False 时拒绝。返回原路径文本（已是规范形式）。
    The path must be a str no longer than MAX_PATH_LEN; absolute paths, backslashes, NUL, empty
    segments and "."/".." are rejected. "" means root and is rejected when allow_root=False.
    Returns the original text, which is already canonical.

    ## Args
    ```
    raw (Any): # 相对 root 的 POSIX 路径。Root-relative POSIX path.
    allow_root (bool): # 是否允许 ""（root）。Whether "" (root) is allowed.
    ```

    ## Returns
    ```
    str: # 规范相对路径（"" 或 a/b 形式）。Canonical relative path.
    ```

    ## Raises
    ```
    H2Error: # H2-7003 路径非法。H2-7003 when invalid.
    ```
    """
    if not isinstance(raw, str):
        raise _invalid_path("path must be a string")
    if len(raw) > MAX_PATH_LEN:
        raise _invalid_path("path too long")
    if "\x00" in raw:
        raise _invalid_path("path contains NUL")
    if "\\" in raw:
        raise _invalid_path("path contains backslash")
    if ":" in raw:
        raise _invalid_path("path contains colon")
    if raw.startswith("/"):
        raise _invalid_path("path must be relative")
    if raw == "":
        if not allow_root:
            raise _invalid_path("root path is not allowed")
        return ""
    if any(part in {"", ".", ".."} for part in raw.split("/")):
        raise _invalid_path("path contains empty or dot segment")
    return raw


def _resolve_path(root: Path, rel: str) -> Path:
    """# 解析相对路径（不校验包含关系；内部）。Resolve a relative path (internal)."""
    target = root if rel == "" else root / rel
    try:
        return target.resolve()
    except (OSError, RuntimeError) as exc:
        raise _invalid_path("cannot resolve path") from exc


def _split_parent(rel: str) -> tuple[str, str]:
    """# 拆分非 root 路径为 (父路径, 名称)（内部）。Split a non-root path (internal)."""
    if "/" in rel:
        parent, name = rel.rsplit("/", 1)
        return parent, name
    return "", rel


def _join_rel(parent: str, name: str) -> str:
    """# 拼接相对路径（内部）。Join a relative parent and name (internal)."""
    return f"{parent}/{name}" if parent else name


def _parent_of(rel: str) -> str | None:
    """# 计算列表响应的 parent 字段（内部）。Compute the list response parent (internal)."""
    if rel == "":
        return None
    if "/" in rel:
        return rel.rsplit("/", 1)[0]
    return ""


def _is_stable_parent(root: Path, parent: Path) -> bool:
    """# 父目录仍指向 root 内真实目录（防替换；内部）。Parent still stable inside root."""
    try:
        resolved = parent.resolve()
    except OSError, RuntimeError:
        return False
    return resolved == parent and resolved.is_relative_to(root) and resolved.is_dir()


def _kind_from_mode(mode: int) -> str:
    """# 由 lstat 模式判断条目类型（内部）。Classify an lstat mode (internal)."""
    if stat.S_ISLNK(mode):
        return "symlink"
    if stat.S_ISDIR(mode):
        return "dir"
    if stat.S_ISREG(mode):
        return "file"
    return "other"


def _unlink_quietly(path: Path) -> None:
    """# 删除临时文件（忽略缺失；内部）。Remove a temp file quietly (internal)."""
    try:
        path.unlink()
    except OSError:
        pass


def _warn(ctx: Any, message: str, **context: Any) -> None:
    """# 写失败警告（日志异常不影响请求；内部）。Log a warning without masking errors."""
    log = getattr(ctx, "log", None)
    if log is None:
        return
    try:
        log.warning(message, **context)
    except Exception:  # noqa: BLE001 - logging must never break the request
        pass


@contextmanager
def _log_failures(ctx: Any, action: str) -> Iterator[None]:
    """# 将方法内抛出的 H2Error 记为警告后重抛（内部）。Log rising H2Errors (internal)."""
    try:
        yield
    except H2Error as exc:
        _warn(
            ctx,
            "files request failed",
            action=action,
            code=exc.code,
            detail=exc.message,
        )
        raise


def _query_path(request: Any) -> Any:
    """# 读取 GET 查询参数 path（缺失为 ""；内部）。Read the GET path query value (internal)."""
    query = getattr(request, "query", None)
    if isinstance(query, dict):
        return query.get("path", "")
    return ""


def _json_object(request: Any) -> dict[str, Any]:
    """# 解析 JSON 对象请求体（非对象 H2-7003；内部）。Parse a JSON object body (internal)."""
    body = request.json()
    if not isinstance(body, dict):
        raise _bad_request("Invalid HTTP request", reason="JSON body must be an object")
    return body


def _relative_target(root: Path, resolved: Path) -> str:
    """# 计算 root 内解析目标的相对路径（root 为 ""；内部）。Relative target path (internal)."""
    relative = resolved.relative_to(root).as_posix()
    return "" if relative == "." else relative


def _entry_info(root: Path, parent_rel: str, child: os.DirEntry[str]) -> dict[str, Any] | None:
    """
    # 构造目录列表条目 / Build one directory listing entry

    以 lstat 判断链接/目录/普通文件/其他；符号链接解析到 root 外时 external=True、target 为
    ROOT_OUTSIDE_LABEL，解析到 root 内时 target 为相对路径；损坏链接 target=None。目录 size 为 0，
    指向 root 内文件的符号链接沿用目标 size/modified。无法 lstat 的条目返回 None 并跳过。
    Classifies link/dir/file/other from lstat; symlinks resolving outside root get external=True
    and the ROOT_OUTSIDE_LABEL target, inside ones get the relative target, broken ones get
    target=None. Directory size is 0; symlinks to inside files report the target size/modified.
    Entries whose lstat fails return None and are skipped.
    """
    name = child.name
    rel = _join_rel(parent_rel, name)
    try:
        lstat = child.stat(follow_symlinks=False)
    except OSError:
        return None
    size = int(lstat.st_size)
    modified = float(lstat.st_mtime)
    if stat.S_ISLNK(lstat.st_mode):
        info: dict[str, Any] = {
            "name": name,
            "path": rel,
            "kind": "symlink",
            "is_dir": False,
            "editable": False,
            "size": size,
            "modified": modified,
            "symlink": True,
            "external": False,
            "target": None,
        }
        try:
            resolved = Path(child.path).resolve()
        except OSError, RuntimeError:
            return info
        if not resolved.is_relative_to(root):
            info["external"] = True
            info["target"] = ROOT_OUTSIDE_LABEL
            return info
        try:
            target_stat = resolved.stat()
        except OSError:
            return info
        info["target"] = _relative_target(root, resolved)
        info["modified"] = float(target_stat.st_mtime)
        if stat.S_ISDIR(target_stat.st_mode):
            info["is_dir"] = True
            info["size"] = 0
        else:
            info["size"] = int(target_stat.st_size)
            info["editable"] = (
                stat.S_ISREG(target_stat.st_mode) and target_stat.st_size <= MAX_FILE_BYTES
            )
        return info
    kind = _kind_from_mode(lstat.st_mode)
    return {
        "name": name,
        "path": rel,
        "kind": kind,
        "is_dir": kind == "dir",
        "editable": kind == "file" and lstat.st_size <= MAX_FILE_BYTES,
        "size": 0 if kind == "dir" else size,
        "modified": modified,
        "symlink": False,
        "external": False,
        "target": None,
    }


class FileService:
    """
    # 文件管理服务 / File manager service

    零参构造，经 ctx.module.load("sys/admin/files", class_name="FileService", singleton=True)
    单例加载；所有方法显式接收 ctx 与 request，仅 system 角色可调用。handler 只校验方法并转发。
    Zero-arg constructible and loaded as a singleton via ctx.module.load(...); every method takes
    ctx and request explicitly and only the system role may call it. Handlers only enforce the
    routing method and forward.

    ## Examples
    ```
    service = ctx.module.load("sys/admin/files", class_name="FileService", singleton=True)
    return service.list_entries(ctx, request)
    ```
    """

    # -- infrastructure -------------------------------------------------

    def _json(self, payload: dict[str, Any]) -> Response:
        """# 构造不缓存的成功 JSON 响应（内部）。Build a non-cacheable success response."""
        return Response.json(payload, headers={"cache-control": "no-store"})

    def _fail(
        self,
        ctx: Any,
        status: int,
        code: str,
        message: str,
        *,
        action: str,
        path: str | None = None,
        reason: str | None = None,
    ) -> Response:
        """# 记录警告并返回项目级错误 JSON（内部）。Log a warning and return an error response."""
        context: dict[str, Any] = {
            "action": action,
            "status": status,
            "code": code,
            "detail": message,
        }
        if reason:
            context["reason"] = reason
        if path is not None:
            context["path"] = path[:200]
        _warn(ctx, "files request failed", **context)
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers={"cache-control": "no-store"},
        )

    def _os_failure(
        self, ctx: Any, exc: OSError, *, action: str, path: str | None = None
    ) -> Response | None:
        """# 将常见 OSError 映射为 JSON 错误（内部）。Map common OSErrors to responses."""
        if isinstance(exc, FileNotFoundError):
            return self._fail(ctx, 404, H2_NOT_FOUND, MSG_NOT_FOUND, action=action, path=path)
        if isinstance(exc, FileExistsError):
            return self._fail(ctx, 409, H2_CONFLICT, MSG_ALREADY_EXISTS, action=action, path=path)
        if isinstance(exc, PermissionError):
            return self._fail(
                ctx, 403, H2_FORBIDDEN, MSG_PERMISSION_DENIED, action=action, path=path
            )
        if isinstance(exc, (IsADirectoryError, NotADirectoryError)):
            return self._fail(
                ctx,
                400,
                H2_INVALID,
                "Invalid path",
                action=action,
                path=path,
                reason="not a file",
            )
        if exc.errno in {errno.ENAMETOOLONG, errno.ELOOP, errno.EINVAL}:
            return self._fail(
                ctx,
                400,
                H2_INVALID,
                "Invalid path",
                action=action,
                path=path,
                reason="invalid name",
            )
        return None

    def _require_system(self, ctx: Any, request: Any, *, action: str) -> Response | None:
        """# 要求已登录且角色为 system（内部）。Require a signed-in system role (internal)."""
        access = ctx.module.load_module(ACCESS_REF)
        user, _token = access.require_api(ctx, request)
        auth = ctx.module.load_module(AUTH_REF)
        profile = auth.get_user(ctx, user)
        role = profile.get("role") if isinstance(profile, dict) else None
        if role != SYSTEM_ROLE:
            return self._fail(
                ctx,
                403,
                H2_FORBIDDEN,
                MSG_PERMISSION_DENIED,
                action=action,
                reason="system role required",
            )
        return None

    def _guard_mutation(self, ctx: Any, request: Any, *, action: str) -> Response | None:
        """# 校验写请求 Content-Type/同源（内部）。Validate mutation content type/origin (internal)."""
        guard = ctx.module.load_module("sys/admin/webguard")
        rejected = guard.check_mutation(request)
        if rejected is None:
            return None
        return self._fail(ctx, rejected[0], rejected[1], rejected[2], action=action)

    # -- endpoints ------------------------------------------------------

    def list_entries(self, ctx: Any, request: Any) -> Response:
        """
        # GET /api/files/list：列出目录 / List a directory

        仅 system；path 默认 ""（root），必须是 root 内已存在的目录（解析符号链接后仍在 root 内）。
        包含隐藏项；目录（含指向 root 内目录的符号链接）在前，其余按名称不区分大小写排序；超过 2000
        项截断并置 truncated。指向 root 外的符号链接标记 external 但不可进入。
        System only; path defaults to "" (root) and must be an existing directory under root after
        symlink resolution. Hidden entries are included; directories (including symlinks resolving
        to dirs inside root) come first, then case-insensitive name; over 2000 entries are
        truncated. External symlinks are flagged but cannot be entered.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（读取 request.query["path"]）。Current request (GET query).
        ```

        ## Returns
        ```
        Response: # {ok, root, path, parent, entries, truncated} 或错误 JSON。Success or error.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；路径非法或非目录 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "list"):
            denied = self._require_system(ctx, request, action="list")
            if denied is not None:
                return denied
            rel = validate_rel_path(_query_path(request), allow_root=True)
            root = Path(ctx.paths.root).resolve()
            resolved = _resolve_path(root, rel)
            if not resolved.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="list",
                    path=rel,
                    reason="outside root",
                )
            try:
                st = os.stat(resolved)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="list", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if not stat.S_ISDIR(st.st_mode):
                raise _bad_request("Path is not a directory", path=rel)
            entries: list[dict[str, Any]] = []
            try:
                with os.scandir(resolved) as iterator:
                    for child in iterator:
                        info = _entry_info(root, rel, child)
                        if info is not None:
                            entries.append(info)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="list", path=rel)
                if mapped is not None:
                    return mapped
                raise
            entries.sort(
                key=lambda item: (not item["is_dir"], item["name"].casefold(), item["name"])
            )
            truncated = len(entries) > MAX_LIST_ENTRIES
            if truncated:
                entries = entries[:MAX_LIST_ENTRIES]
            return self._json(
                {
                    "ok": True,
                    "root": str(root),
                    "path": rel,
                    "parent": _parent_of(rel),
                    "entries": entries,
                    "truncated": truncated,
                }
            )

    def read_file(self, ctx: Any, request: Any) -> Response:
        """
        # GET /api/files/read：读取文本文件 / Read a file

        仅 system；仅接受 root 内普通文件（或指向 root 内普通文件的符号链接）。超过 MAX_FILE_BYTES
        先判 too_large（content=None、binary=False）；否则含 NUL 或非 UTF-8 判 binary；其余返回
        content 且 editable=True。sha256 恒为文件字节摘要；external 符号链接 403，缺失 404，目录 400。
        System only; only regular files under root (or symlinks resolving to them inside root) are
        accepted. Files over MAX_FILE_BYTES are too_large first (content=None, binary=False);
        otherwise NUL/non-UTF-8 decodes are binary; the rest return content with editable=True.
        sha256 always hashes the file bytes; external symlinks 403, missing 404, directories 400.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（读取 request.query["path"]）。Current request (GET query).
        ```

        ## Returns
        ```
        Response: # 文件元数据、text 内容或错误 JSON。File metadata, text or error JSON.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；路径非法或非文件 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "read"):
            denied = self._require_system(ctx, request, action="read")
            if denied is not None:
                return denied
            rel = validate_rel_path(_query_path(request), allow_root=True)
            root = Path(ctx.paths.root).resolve()
            resolved = _resolve_path(root, rel)
            if not resolved.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="read",
                    path=rel,
                    reason="outside root",
                )
            try:
                st = os.stat(resolved)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="read", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if stat.S_ISDIR(st.st_mode):
                raise _bad_request("Path is a directory", path=rel)
            if not stat.S_ISREG(st.st_mode):
                raise _bad_request("Not a regular file", path=rel)
            symlink = rel != "" and os.path.islink(root / rel)
            size = int(st.st_size)
            modified = float(st.st_mtime)
            sha256 = ""
            too_large = False
            binary = False
            editable = False
            content: str | None = None
            try:
                with open(resolved, "rb") as handle:
                    fst = os.fstat(handle.fileno())
                    size = int(fst.st_size)
                    modified = float(fst.st_mtime)
                    if size > MAX_FILE_BYTES:
                        sha256 = _hash_stream(handle)
                        too_large = True
                    else:
                        data = handle.read(MAX_FILE_BYTES + 1)
                        if len(data) > MAX_FILE_BYTES:
                            size = len(data)
                            digest = hashlib.sha256(data)
                            for chunk in iter(lambda: handle.read(_HASH_CHUNK), b""):
                                digest.update(chunk)
                                size += len(chunk)
                            sha256 = digest.hexdigest()
                            too_large = True
                        else:
                            sha256 = _sha256_hex(data)
                            text = _decode_text(data)
                            if text is None:
                                binary = True
                            else:
                                editable = True
                                content = text
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="read", path=rel)
                if mapped is not None:
                    return mapped
                raise
            name = rel.rsplit("/", 1)[-1] if rel else ""
            return self._json(
                {
                    "ok": True,
                    "path": rel,
                    "name": name,
                    "size": size,
                    "modified": modified,
                    "sha256": sha256,
                    "language": _language_for(rel),
                    "editable": editable,
                    "binary": binary,
                    "too_large": too_large,
                    "symlink": symlink,
                    "content": content,
                }
            )

    def save_file(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/files/save：原子保存文本 / Atomically save a text file

        仅 system；目标必须是已存在的文本文件（或指向 root 内文本文件的符号链接）。校验内容为 str
        且 UTF-8 字节 ≤ MAX_FILE_BYTES、既有文件可解码且不超限；提供 sha256 且不一致时 409。写入
        在目标目录用临时文件 + fsync + chmod（保留原权限）+ os.replace；符号链接写入其解析目标，
        链接本身保留；响应返回请求时的相对路径。
        System only; the path must be an existing text file (or a symlink resolving to one inside
        root). Content must be a str with UTF-8 bytes <= MAX_FILE_BYTES, and the existing file must
        decode as text and fit the limit; a provided sha256 mismatch returns 409. Writes use a temp
        file in the target directory + fsync + chmod (original mode) + os.replace; symlinks are
        written through to their resolved target so the link is preserved. The original relative
        path is returned.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON {path, content, sha256?}）。Current request (JSON body).
        ```

        ## Returns
        ```
        Response: # {ok, path, size, modified, sha256} 或错误 JSON。Success or error.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；内容/既有文件非法 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "save"):
            denied = self._require_system(ctx, request, action="save")
            if denied is not None:
                return denied
            blocked = self._guard_mutation(ctx, request, action="save")
            if blocked is not None:
                return blocked
            body = _json_object(request)
            rel = validate_rel_path(body.get("path"), allow_root=True)
            content = body.get("content")
            if not isinstance(content, str):
                raise _bad_request("Invalid content", field="content")
            try:
                payload = content.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise _bad_request("Invalid content", field="content") from exc
            if len(payload) > MAX_FILE_BYTES:
                raise _bad_request("Content too large", limit=MAX_FILE_BYTES)
            raw_sha = body.get("sha256")
            if raw_sha is not None and not isinstance(raw_sha, str):
                raise _bad_request("Invalid sha256", field="sha256")
            root = Path(ctx.paths.root).resolve()
            resolved = _resolve_path(root, rel)
            if not resolved.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="save",
                    path=rel,
                    reason="outside root",
                )
            try:
                st = os.stat(resolved)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="save", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if stat.S_ISDIR(st.st_mode):
                raise _bad_request("Path is a directory", path=rel)
            if not stat.S_ISREG(st.st_mode):
                raise _bad_request("Not a regular file", path=rel)
            if st.st_size > MAX_FILE_BYTES:
                raise _bad_request("File too large", limit=MAX_FILE_BYTES)
            try:
                with open(resolved, "rb") as handle:
                    data = handle.read(MAX_FILE_BYTES + 1)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="save", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if len(data) > MAX_FILE_BYTES:
                raise _bad_request("File too large", limit=MAX_FILE_BYTES)
            if _decode_text(data) is None:
                raise _bad_request("File is binary or not valid UTF-8", path=rel)
            current_sha = _sha256_hex(data)
            if raw_sha is not None and raw_sha != current_sha:
                return self._fail(
                    ctx, 409, H2_CONFLICT, MSG_CHANGED_ON_DISK, action="save", path=rel
                )
            parent = resolved.parent
            if not _is_stable_parent(root, parent):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="save",
                    path=rel,
                    reason="parent changed",
                )
            mode = stat.S_IMODE(st.st_mode)
            try:
                fd, tmp_name = tempfile.mkstemp(prefix=".h2files-", suffix=".tmp", dir=str(parent))
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="save", path=rel)
                if mapped is not None:
                    return mapped
                raise
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(tmp_path, mode)
                os.replace(tmp_path, resolved)
            except OSError as exc:
                _unlink_quietly(tmp_path)
                mapped = self._os_failure(ctx, exc, action="save", path=rel)
                if mapped is not None:
                    return mapped
                raise
            except BaseException:
                _unlink_quietly(tmp_path)
                raise
            try:
                new_st = os.stat(resolved)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="save", path=rel)
                if mapped is not None:
                    return mapped
                raise
            return self._json(
                {
                    "ok": True,
                    "path": rel,
                    "size": len(payload),
                    "modified": float(new_st.st_mtime),
                    "sha256": _sha256_hex(payload),
                }
            )

    def create_entry(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/files/create：新建文件或目录 / Create a file or directory

        仅 system；path 不能是 root；父目录必须存在且为 root 内目录；目标不得存在（含悬空符号链接，
        否则 409）。kind 仅 "file"/"dir"；文件内容默认 ""，UTF-8 字节 ≤ MAX_FILE_BYTES，文件以
        open("xb") 原子创建；父目录缺失 404。
        System only; path cannot be root; the parent must exist and be a directory inside root; the
        target must not exist (dangling symlinks included, else 409). kind is "file" or "dir"; file
        content defaults to "" with UTF-8 bytes <= MAX_FILE_BYTES and is created atomically with
        open("xb"); a missing parent returns 404.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON {path, kind, content?}）。Current request (JSON body).
        ```

        ## Returns
        ```
        Response: # {ok, path, kind} 或错误 JSON。Success or error.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；参数非法或超限 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "create"):
            denied = self._require_system(ctx, request, action="create")
            if denied is not None:
                return denied
            blocked = self._guard_mutation(ctx, request, action="create")
            if blocked is not None:
                return blocked
            body = _json_object(request)
            rel = validate_rel_path(body.get("path"), allow_root=False)
            raw_kind = body.get("kind")
            if not isinstance(raw_kind, str) or raw_kind not in {"file", "dir"}:
                raise _bad_request("Invalid kind", field="kind")
            payload = b""
            if raw_kind == "file":
                content = body.get("content", "")
                if not isinstance(content, str):
                    raise _bad_request("Invalid content", field="content")
                try:
                    payload = content.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise _bad_request("Invalid content", field="content") from exc
                if len(payload) > MAX_FILE_BYTES:
                    raise _bad_request("Content too large", limit=MAX_FILE_BYTES)
            root = Path(ctx.paths.root).resolve()
            parent_rel, name = _split_parent(rel)
            _validate_new_name(name)
            parent = _resolve_path(root, parent_rel)
            if not parent.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="create",
                    path=rel,
                    reason="outside root",
                )
            try:
                parent_st = os.stat(parent)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="create", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if not stat.S_ISDIR(parent_st.st_mode):
                raise _bad_request("Parent is not a directory", path=parent_rel)
            if not _is_stable_parent(root, parent):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="create",
                    path=rel,
                    reason="parent changed",
                )
            target = parent / name
            if os.path.lexists(target):
                return self._fail(
                    ctx, 409, H2_CONFLICT, MSG_ALREADY_EXISTS, action="create", path=rel
                )
            if raw_kind == "file":
                created = False
                try:
                    with open(target, "xb") as handle:
                        created = True
                        handle.write(payload)
                except OSError as exc:
                    if created:
                        _unlink_quietly(target)
                    mapped = self._os_failure(ctx, exc, action="create", path=rel)
                    if mapped is not None:
                        return mapped
                    raise
            else:
                try:
                    os.mkdir(target)
                except OSError as exc:
                    mapped = self._os_failure(ctx, exc, action="create", path=rel)
                    if mapped is not None:
                        return mapped
                    raise
            return self._json({"ok": True, "path": rel, "kind": raw_kind})

    def rename_entry(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/files/rename：重命名/移动 / Rename or move an entry

        仅 system；源与目标都不能是 root；源必须存在（含指向 root 外的符号链接，此时只移动链接本身），
        其父目录与目标父目录都必须解析在 root 内。目标不得存在（lexists，含悬空链接）；目标不得等于
        源，源为目录时目标不得位于源内；目标父目录缺失 404，非目录 400。使用 os.rename。
        System only; source and destination cannot be root; the source must exist (even a symlink
        pointing outside root, in which case only the link is moved) and both the source and target
        parents must resolve inside root. The target must not exist (lexists, dangling links
        included); it cannot equal the source, nor lie inside the source when the source is a
        directory; a missing target parent is 404 and a non-directory parent 400. Uses os.rename.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON {path, new_path}）。Current request (JSON body).
        ```

        ## Returns
        ```
        Response: # {ok, old_path, path, kind} 或错误 JSON。Success or error.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；路径非法/自嵌套 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "rename"):
            denied = self._require_system(ctx, request, action="rename")
            if denied is not None:
                return denied
            blocked = self._guard_mutation(ctx, request, action="rename")
            if blocked is not None:
                return blocked
            body = _json_object(request)
            rel = validate_rel_path(body.get("path"), allow_root=False)
            new_rel = validate_rel_path(body.get("new_path"), allow_root=False)
            root = Path(ctx.paths.root).resolve()
            parent_rel, name = _split_parent(rel)
            new_parent_rel, new_name = _split_parent(new_rel)
            _validate_new_name(new_name)
            parent = _resolve_path(root, parent_rel)
            new_parent = _resolve_path(root, new_parent_rel)
            if not parent.is_relative_to(root) or not new_parent.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="rename",
                    path=rel,
                    reason="outside root",
                )
            source = parent / name
            target = new_parent / new_name
            try:
                source_st = os.lstat(source)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="rename", path=rel)
                if mapped is not None:
                    return mapped
                raise
            kind = _kind_from_mode(source_st.st_mode)
            if kind == "other":
                raise _bad_request("Unsupported file type", path=rel)
            if target == source:
                raise _bad_request("Source and destination are the same", path=rel)
            if kind == "dir" and target.is_relative_to(source):
                raise _bad_request("Cannot move a directory into itself", path=rel)
            try:
                new_parent_st = os.stat(new_parent)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="rename", path=rel)
                if mapped is not None:
                    return mapped
                raise
            if not stat.S_ISDIR(new_parent_st.st_mode):
                raise _bad_request("Target parent is not a directory", path=new_parent_rel)
            if not _is_stable_parent(root, parent) or not _is_stable_parent(root, new_parent):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="rename",
                    path=rel,
                    reason="parent changed",
                )
            if os.path.lexists(target):
                return self._fail(
                    ctx, 409, H2_CONFLICT, MSG_ALREADY_EXISTS, action="rename", path=rel
                )
            try:
                os.rename(source, target)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="rename", path=rel)
                if mapped is not None:
                    return mapped
                raise
            return self._json({"ok": True, "old_path": rel, "path": new_rel, "kind": kind})

    def delete_entry(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/files/delete：删除文件/目录/链接 / Delete an entry

        仅 system；path 不能是 root；源必须存在（lexists）。符号链接只 unlink 本身（绝不跟随目标）；
        普通文件 unlink；目录要求 recursive 为真，否则 400，随后 shutil.rmtree（不跟随内部符号链接）。
        父目录必须解析在 root 内；缺失 404。
        System only; path cannot be root; the source must exist (lexists). Symlinks are unlinked
        only (targets are never followed); regular files are unlinked; directories require a truthy
        recursive (else 400) and are removed with shutil.rmtree (inner symlinks not followed). The
        parent must resolve inside root; missing returns 404.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON {path, recursive?}）。Current request (JSON body).
        ```

        ## Returns
        ```
        Response: # {ok, path, kind} 或错误 JSON。Success or error.
        ```

        ## Raises
        ```
        H2Error: # 未登录 H2-7102/7105；根路径/未递归删目录 H2-7003。Unauth or invalid input.
        ```
        """
        with _log_failures(ctx, "delete"):
            denied = self._require_system(ctx, request, action="delete")
            if denied is not None:
                return denied
            blocked = self._guard_mutation(ctx, request, action="delete")
            if blocked is not None:
                return blocked
            body = _json_object(request)
            rel = validate_rel_path(body.get("path"), allow_root=False)
            recursive = bool(body.get("recursive"))
            root = Path(ctx.paths.root).resolve()
            parent_rel, name = _split_parent(rel)
            parent = _resolve_path(root, parent_rel)
            if not parent.is_relative_to(root):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="delete",
                    path=rel,
                    reason="outside root",
                )
            source = parent / name
            try:
                source_st = os.lstat(source)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="delete", path=rel)
                if mapped is not None:
                    return mapped
                raise
            kind = _kind_from_mode(source_st.st_mode)
            if kind == "other":
                raise _bad_request("Unsupported file type", path=rel)
            if kind == "dir" and not recursive:
                raise _bad_request("Directory deletion requires recursive=true", path=rel)
            if not _is_stable_parent(root, parent):
                return self._fail(
                    ctx,
                    403,
                    H2_FORBIDDEN,
                    MSG_PERMISSION_DENIED,
                    action="delete",
                    path=rel,
                    reason="parent changed",
                )
            try:
                if kind == "dir":
                    shutil.rmtree(source)
                else:
                    os.unlink(source)
            except OSError as exc:
                mapped = self._os_failure(ctx, exc, action="delete", path=rel)
                if mapped is not None:
                    return mapped
                raise
            return self._json({"ok": True, "path": rel, "kind": kind})


__all__: list[str] = [
    "MAX_FILE_BYTES",
    "MAX_LIST_ENTRIES",
    "MAX_PATH_LEN",
    "FileService",
    "validate_rel_path",
]
