"""
# KAI 加密服务 / KAI encryption service

KaiService 承载 sys 后台 KAI 加密：设置口令、批量加密/解密任意格式文件（加密成功后删除原文件，
生成 .kai，并把原始与密文路径记录在 data["sys","kai","encrypted"]），口令存
data["sys","kai","pass"]。实际密钥 = 口令 + 本机唯一 ID；仅 system 角色可调用。.kai 模块
加载在 worker 中由 DataKeyProvider 使用同一密钥；安全边界与文件服务一致（root 内、拒绝符号链接）。
KaiService backs sys KAI encryption: passphrase, batch encrypt/decrypt of any file format
(encryption removes the plaintext, writes .kai and records original/cipher paths under
data["sys","kai","encrypted"]); the passphrase lives at data["sys","kai","pass"]. The effective
key is passphrase + machine id; system role only. The worker's DataKeyProvider uses the same key
for .kai module loading; path safety matches the file service (inside root, no symlinks).

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) MAX_BATCH_FILES (int): # 单次请求文件上限 500。Per-request file cap.
(variable) RECORDS_PATH (tuple[str, str, str]): # 已加密文件记录路径。Encrypted records path.
```

## Classes
```
class KaiService: # KAI 加密/解密服务。KAI encryption/decryption service.
```
"""

from __future__ import annotations

import os
import stat
import threading
import time
from pathlib import Path
from typing import Any

from h2code.error import H2Error, KaiError
from h2code.kai import (
    MIN_PASSPHRASE_CHARS,
    PASS_PATH,
    decrypt_file,
    encrypt_file,
    get_machine_id,
    get_passphrase,
    runtime_key,
)
from h2code.server import Response

MAX_BATCH_FILES = 500
RECORDS_PATH: tuple[str, str, str] = ("sys", "kai", "encrypted")
ACCESS_REF = "sys/admin/access"
AUTH_REF = "sys/admin/auth"
FILES_REF = "sys/admin/files"
WEBGUARD_REF = "sys/admin/webguard"
SYSTEM_ROLE = "system"
H2_FORBIDDEN = "H2-7108"
H2_NOT_FOUND = "H2-7111"
H2_CONFLICT = "H2-7112"
H2_INVALID = "H2-7003"
H2_ENCRYPT = "H2-8001"
H2_DECRYPT = "H2-8002"
_JSON_HEADERS = {"cache-control": "no-store"}


def _bad_request(message: str, **context: Any) -> H2Error:
    """# 构造 H2-7003 参数错误（内部）。Build an H2-7003 request error (internal)."""
    return H2Error(H2_INVALID, message, context=context or None)


def _json_object(request: Any) -> dict[str, Any]:
    """# 解析 JSON 对象请求体（内部）。Parse a JSON object body (internal)."""
    body = request.json()
    if not isinstance(body, dict):
        raise _bad_request("Invalid HTTP request", reason="JSON body must be an object")
    return body


def _request_paths(request: Any) -> list[str]:
    """# 校验并去重 paths 列表（内部）。Validate/deduplicate the paths list (internal)."""
    body = _json_object(request)
    raw = body.get("paths")
    if not isinstance(raw, list) or not raw:
        raise _bad_request("Invalid HTTP request", reason="paths must be a non-empty list")
    if len(raw) > MAX_BATCH_FILES:
        raise _bad_request("Too many files in one request", limit=MAX_BATCH_FILES, count=len(raw))
    if any(not isinstance(item, str) or not item for item in raw):
        raise _bad_request("Invalid HTTP request", reason="paths must be non-empty strings")
    seen: set[str] = set()
    paths: list[str] = []
    for item in raw:
        if item not in seen:
            seen.add(item)
            paths.append(item)
    return paths


def _failure(path: str, code: str, message: str) -> dict[str, Any]:
    """# 构造单个文件失败结果（内部）。Build one per-file failure result (internal)."""
    return {"path": path, "ok": False, "code": code, "message": message}


def _warn(ctx: Any, message: str, **context: Any) -> None:
    """# 写警告日志（日志异常不影响请求；内部）。Log a warning without masking errors."""
    log = getattr(ctx, "log", None)
    if log is None:
        return
    try:
        log.warning(message, **context)
    except Exception:  # noqa: BLE001 - logging must never break the request
        pass


def _unlink_quietly(path: Path) -> None:
    """# 忽略错误删除回滚文件（内部）。Remove a rollback file quietly (internal)."""
    try:
        path.unlink()
    except OSError:
        pass


def _reason(exc: KaiError) -> str:
    """# 读取 KaiError 的 context.reason（内部）。Read KaiError context.reason (internal)."""
    context = getattr(exc, "context", None)
    if isinstance(context, dict):
        return str(context.get("reason") or "")
    return ""


class KaiService:
    """
    # KAI 加密服务 / KAI encryption service

    零参构造，经 ctx.module.load("sys/admin/kai", class_name="KaiService", singleton=True)
    单例加载；所有方法显式接收 ctx 与 request，仅 system 角色可调用。批量操作持锁串行，
    每次请求重新从 ctx.data 读取口令与记录。页面展示直接读 ctx.data，不依赖本服务缓存。
    Zero-arg constructible and loaded as a singleton via ctx.module.load(...); every method takes
    ctx and request explicitly and only the system role may call it. Batch operations serialise on
    a lock and re-read passphrase/records from ctx.data per request. The page reads ctx.data
    directly rather than caching from this service.

    ## Examples
    ```
    service = ctx.module.load("sys/admin/kai", class_name="KaiService", singleton=True)
    return service.set_pass(ctx, request)
    ```
    """

    def __init__(self) -> None:
        """# 构造服务（仅锁状态）。Construct the service (lock only)."""
        self._lock = threading.RLock()

    # -- infrastructure -------------------------------------------------

    def _json(self, payload: dict[str, Any]) -> Response:
        """# 构造不缓存的成功 JSON 响应（内部）。Build a non-cacheable success response."""
        return Response.json(payload, headers=_JSON_HEADERS)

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
        """# 记录警告并返回错误 JSON（内部）。Log a warning and return an error response."""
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
        _warn(ctx, "kai request failed", **context)
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers=_JSON_HEADERS,
        )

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
                "Permission denied",
                action=action,
                reason="system role required",
            )
        return None

    def _guard_mutation(self, ctx: Any, request: Any, *, action: str) -> Response | None:
        """# 校验写请求 Content-Type/同源（内部）。Validate mutation content type/origin (internal)."""
        guard = ctx.module.load_module(WEBGUARD_REF)
        rejected = guard.check_mutation(request)
        if rejected is None:
            return None
        return self._fail(ctx, rejected[0], rejected[1], rejected[2], action=action)

    # -- data helpers ---------------------------------------------------

    def _read_records(self, ctx: Any) -> list[dict[str, Any]]:
        """# 读取已加密记录（内部）。Read stored encrypted-file records (internal)."""
        raw = ctx.data.get(RECORDS_PATH, [])
        if not isinstance(raw, list):
            return []
        records: list[dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            source = item.get("source")
            encrypted = item.get("encrypted")
            if not isinstance(source, str) or not source:
                continue
            if not isinstance(encrypted, str) or not encrypted:
                continue
            clean = dict(item)
            clean["source"] = source
            clean["encrypted"] = encrypted
            records.append(clean)
        return records

    def _write_records(self, ctx: Any, records: list[dict[str, Any]]) -> None:
        """# 写入已加密记录（内部）。Persist encrypted-file records (internal)."""
        ctx.data.set(RECORDS_PATH, records)

    def _key_for(self, ctx: Any, *, action: str) -> tuple[str | None, Response | None]:
        """# 读取口令并组合本机密钥（内部）。Read passphrase and compose machine key (internal)."""
        passphrase = get_passphrase(ctx.data)
        if passphrase is None:
            return None, self._fail(
                ctx,
                400,
                H2_INVALID,
                "KAI key is not configured",
                action=action,
                reason="missing passphrase",
            )
        if get_machine_id() is None:
            return None, self._fail(
                ctx,
                500,
                H2_ENCRYPT,
                "Machine id unavailable",
                action=action,
                reason="machine id unavailable",
            )
        key = runtime_key(passphrase)
        if key is None:
            return None, self._fail(
                ctx,
                400,
                H2_INVALID,
                "KAI key is not configured",
                action=action,
                reason="invalid key material",
            )
        return key, None

    def _root_path(self, root: Path, files_mod: Any, raw: Any) -> tuple[str, Path]:
        """# 校验 root 内路径并阻挡越界/符号链接父目录（内部）。Validate root path (internal)."""
        rel = files_mod.validate_rel_path(raw, allow_root=False)
        lexical = root / rel
        try:
            resolved = lexical.resolve()
        except (OSError, RuntimeError) as exc:
            raise _bad_request("Invalid path", reason="cannot resolve path") from exc
        if not resolved.is_relative_to(root):
            raise H2Error(H2_FORBIDDEN, "Permission denied", context={"path": rel[:200]})
        return rel, lexical

    # -- endpoints ------------------------------------------------------

    def set_pass(self, ctx: Any, request: Any) -> Response:
        """
        # 设置 KAI 口令 / Set the KAI passphrase

        POST /api/kai/pass {pass}：仅 system + 同源 JSON；口令至少 4 个字符、长度不限，保存到
        data["sys","kai","pass"]。已有加密记录时只允许保持原口令（需先全部解密再改）。
        POST /api/kai/pass {pass}: system only + same-origin JSON; min 4 chars, no upper limit,
        stored at data["sys","kai","pass"]. With existing encrypted records only the current value
        is accepted (decrypt everything before changing).

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON 体 {pass}）。Current request (JSON body).
        ```

        ## Returns
        ```
        Response: # {ok, configured, files} 或错误 JSON。Success or error JSON.
        ```
        """
        denied = self._require_system(ctx, request, action="kai-pass")
        if denied is not None:
            return denied
        denied = self._guard_mutation(ctx, request, action="kai-pass")
        if denied is not None:
            return denied
        try:
            body = _json_object(request)
        except H2Error as exc:
            return self._fail(ctx, 400, exc.code, exc.message, action="kai-pass")
        passphrase = body.get("pass")
        if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_CHARS:
            return self._fail(
                ctx,
                400,
                H2_INVALID,
                f"KAI key must be at least {MIN_PASSPHRASE_CHARS} characters",
                action="kai-pass",
                reason="passphrase too short",
            )
        with self._lock:
            records = self._read_records(ctx)
            current = get_passphrase(ctx.data)
            if records and current != passphrase:
                return self._fail(
                    ctx,
                    409,
                    H2_CONFLICT,
                    "Decrypt all encrypted files before changing the KAI key",
                    action="kai-pass",
                    reason="encrypted files exist",
                )
            ctx.data.set(PASS_PATH, passphrase)
        return self._json({"ok": True, "configured": True, "files": len(records)})

    def encrypt(self, ctx: Any, request: Any) -> Response:
        """
        # 批量加密文件 / Batch-encrypt files

        POST /api/kai/encrypt {paths}：仅 system + 同源 JSON；逐文件校验 root 内普通文件（拒绝
        符号链接与 .kai），加密成功后写入记录并删除原文件；支持部分成功，结果逐文件返回。
        POST /api/kai/encrypt {paths}: system only + same-origin JSON; validates each root-scoped
        regular file (symlinks and .kai rejected), persists the record and removes the plaintext
        after encryption; partial success is reported per file.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON 体 {paths: [...]}）。Current request.
        ```

        ## Returns
        ```
        Response: # {ok, results, succeeded, failed} 或错误 JSON。Success or error JSON.
        ```
        """
        denied = self._require_system(ctx, request, action="kai-encrypt")
        if denied is not None:
            return denied
        denied = self._guard_mutation(ctx, request, action="kai-encrypt")
        if denied is not None:
            return denied
        try:
            paths = _request_paths(request)
        except H2Error as exc:
            return self._fail(ctx, 400, exc.code, exc.message, action="kai-encrypt")
        key, failed_response = self._key_for(ctx, action="kai-encrypt")
        if failed_response is not None:
            return failed_response
        if key is None:  # pragma: no cover - defensive; _key_for returns a response on failure
            return self._fail(
                ctx, 400, H2_INVALID, "KAI key is not configured", action="kai-encrypt"
            )
        files_mod = ctx.module.load_module(FILES_REF)
        root = Path(ctx.paths.root).resolve()
        results: list[dict[str, Any]] = []
        with self._lock:
            records = self._read_records(ctx)
            for raw in paths:
                result, records = self._encrypt_one(ctx, root, files_mod, key, records, raw)
                results.append(result)
        failed = sum(1 for item in results if not item["ok"])
        if failed:
            _warn(
                ctx,
                "kai encryption completed with failures",
                action="kai-encrypt",
                total=len(results),
                failed=failed,
            )
        return self._json(
            {
                "ok": True,
                "results": results,
                "succeeded": len(results) - failed,
                "failed": failed,
            }
        )

    def decrypt(self, ctx: Any, request: Any) -> Response:
        """
        # 批量解密文件 / Batch-decrypt files

        POST /api/kai/decrypt {paths}：仅 system + 同源 JSON；paths 可为已记录的密文路径或原始路径；
        未记录但以 .kai 结尾的文件按去掉 .kai 还原。成功还原后删除密文并移除记录；支持部分成功。
        POST /api/kai/decrypt {paths}: system only + same-origin JSON; paths may be recorded cipher
        paths or original paths; unrecorded .kai files restore by dropping .kai. On success the
        ciphertext is removed and its record dropped; partial success is reported per file.

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        request (Any): # 当前请求（JSON 体 {paths: [...]}）。Current request.
        ```

        ## Returns
        ```
        Response: # {ok, results, succeeded, failed} 或错误 JSON。Success or error JSON.
        ```
        """
        denied = self._require_system(ctx, request, action="kai-decrypt")
        if denied is not None:
            return denied
        denied = self._guard_mutation(ctx, request, action="kai-decrypt")
        if denied is not None:
            return denied
        try:
            paths = _request_paths(request)
        except H2Error as exc:
            return self._fail(ctx, 400, exc.code, exc.message, action="kai-decrypt")
        key, failed_response = self._key_for(ctx, action="kai-decrypt")
        if failed_response is not None:
            return failed_response
        if key is None:  # pragma: no cover - defensive; _key_for returns a response on failure
            return self._fail(
                ctx, 400, H2_INVALID, "KAI key is not configured", action="kai-decrypt"
            )
        files_mod = ctx.module.load_module(FILES_REF)
        root = Path(ctx.paths.root).resolve()
        results: list[dict[str, Any]] = []
        with self._lock:
            records = self._read_records(ctx)
            for raw in paths:
                result, records = self._decrypt_one(ctx, root, files_mod, key, records, raw)
                results.append(result)
        failed = sum(1 for item in results if not item["ok"])
        if failed:
            _warn(
                ctx,
                "kai decryption completed with failures",
                action="kai-decrypt",
                total=len(results),
                failed=failed,
            )
        return self._json(
            {
                "ok": True,
                "results": results,
                "succeeded": len(results) - failed,
                "failed": failed,
            }
        )

    # -- per-file operations --------------------------------------------

    def _encrypt_one(
        self,
        ctx: Any,
        root: Path,
        files_mod: Any,
        key: str,
        records: list[dict[str, Any]],
        raw: Any,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """# 加密单个文件（内部）。Encrypt one file (internal)."""
        raw_text = raw[:200] if isinstance(raw, str) else ""
        try:
            rel, source = self._root_path(root, files_mod, raw)
            if not source.exists():
                return _failure(rel, H2_NOT_FOUND, "File not found"), records
            if source.is_symlink():
                return _failure(rel, H2_INVALID, "Symlinks are not supported"), records
            if not source.is_file():
                return _failure(rel, H2_INVALID, "Not a regular file"), records
            if source.suffix.lower() == ".kai":
                return _failure(rel, H2_INVALID, "File is already an encrypted container"), records
            if any(item.get("source") == rel for item in records):
                return _failure(rel, H2_CONFLICT, "File is already recorded as encrypted"), records
            try:
                info = source.stat()
            except OSError:
                return _failure(rel, H2_ENCRYPT, "Encryption failed"), records
            if not stat.S_ISREG(info.st_mode):
                return _failure(rel, H2_INVALID, "Not a regular file"), records
            try:
                target = encrypt_file(source, key)
            except KaiError as exc:
                if _reason(exc) == "output exists":
                    return _failure(rel, H2_CONFLICT, "File already exists"), records
                return _failure(rel, exc.code, exc.message), records
            except OSError:
                return _failure(rel, H2_ENCRYPT, "Encryption failed"), records
            try:
                if not target.resolve().is_relative_to(root):
                    _unlink_quietly(target)
                    return _failure(rel, H2_FORBIDDEN, "Permission denied"), records
            except OSError, RuntimeError:
                _unlink_quietly(target)
                return _failure(rel, H2_ENCRYPT, "Encryption failed"), records
            try:
                os.chmod(target, stat.S_IMODE(info.st_mode))
            except OSError:
                pass
            target_rel = target.relative_to(root).as_posix()
            record = {
                "source": rel,
                "encrypted": target_rel,
                "size": int(info.st_size),
                "created_at": time.time(),
            }
            new_records = [
                item
                for item in records
                if item.get("source") != rel and item.get("encrypted") != target_rel
            ]
            new_records.append(record)
            try:
                self._write_records(ctx, new_records)
            except Exception:  # noqa: BLE001 - rollback encryption when the record cannot be saved
                _unlink_quietly(target)
                return _failure(rel, H2_ENCRYPT, "Encryption failed"), records
            try:
                source.unlink()
            except OSError:
                try:
                    self._write_records(ctx, records)
                except Exception:  # noqa: BLE001 - best effort rollback
                    pass
                _unlink_quietly(target)
                return _failure(rel, H2_ENCRYPT, "Encryption failed"), records
            return {"path": rel, "ok": True, "output": target_rel}, new_records
        except H2Error as exc:
            return _failure(raw_text, exc.code, exc.message), records
        except KaiError as exc:
            return _failure(raw_text, exc.code, exc.message), records
        except OSError:
            return _failure(raw_text, H2_ENCRYPT, "Encryption failed"), records

    def _resolve_record(
        self, records: list[dict[str, Any]], rel: str
    ) -> tuple[dict[str, Any] | None, str, str]:
        """# 按密文/原始路径查找记录（内部）。Find a record by cipher or source path (internal)."""
        for item in records:
            if item.get("encrypted") == rel:
                return item, rel, str(item.get("source") or "")
        for item in records:
            if item.get("source") == rel:
                return item, str(item.get("encrypted") or ""), rel
        if rel.endswith(".kai"):
            output_rel = rel[:-4]
            if output_rel and not output_rel.endswith("/"):
                return None, rel, output_rel
        return None, "", ""

    def _decrypt_one(
        self,
        ctx: Any,
        root: Path,
        files_mod: Any,
        key: str,
        records: list[dict[str, Any]],
        raw: Any,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """# 解密单个文件（内部）。Decrypt one file (internal)."""
        raw_text = raw[:200] if isinstance(raw, str) else ""
        try:
            rel = files_mod.validate_rel_path(raw, allow_root=False)
            record, container_rel, output_rel = self._resolve_record(records, rel)
            if not container_rel or not output_rel or container_rel == output_rel:
                return _failure(rel, H2_INVALID, "Not an encrypted file"), records
            container_rel_checked, container = self._root_path(root, files_mod, container_rel)
            output_rel_checked, output = self._root_path(root, files_mod, output_rel)
            if not container.exists():
                return _failure(container_rel_checked, H2_NOT_FOUND, "File not found"), records
            if container.is_symlink() or not container.is_file():
                return _failure(container_rel_checked, H2_INVALID, "Not a regular file"), records
            if os.path.lexists(output):
                return _failure(output_rel_checked, H2_CONFLICT, "File already exists"), records
            try:
                container_mode = stat.S_IMODE(container.stat().st_mode)
            except OSError:
                return _failure(container_rel_checked, H2_DECRYPT, "Decryption failed"), records
            try:
                decrypt_file(container, key, output=output)
            except KaiError as exc:
                if _reason(exc) == "output exists":
                    return _failure(output_rel_checked, H2_CONFLICT, "File already exists"), records
                return _failure(container_rel_checked, exc.code, exc.message), records
            except OSError:
                return _failure(container_rel_checked, H2_DECRYPT, "Decryption failed"), records
            try:
                os.chmod(output, container_mode)
            except OSError:
                pass
            if record is not None:
                new_records = [
                    item
                    for item in records
                    if not (
                        item.get("source") == record.get("source")
                        and item.get("encrypted") == record.get("encrypted")
                    )
                ]
                try:
                    self._write_records(ctx, new_records)
                except Exception:  # noqa: BLE001 - rollback plaintext when record save fails
                    _unlink_quietly(output)
                    return _failure(container_rel_checked, H2_DECRYPT, "Decryption failed"), records
            else:
                new_records = records
            try:
                container.unlink()
            except OSError:
                if record is not None:
                    try:
                        self._write_records(ctx, records)
                    except Exception:  # noqa: BLE001 - best effort rollback
                        pass
                _unlink_quietly(output)
                return _failure(container_rel_checked, H2_DECRYPT, "Decryption failed"), records
            return (
                {"path": container_rel_checked, "ok": True, "output": output_rel_checked},
                new_records,
            )
        except H2Error as exc:
            return _failure(raw_text, exc.code, exc.message), records
        except KaiError as exc:
            return _failure(raw_text, exc.code, exc.message), records
        except OSError:
            return _failure(raw_text, H2_DECRYPT, "Decryption failed"), records


__all__: list[str] = ["MAX_BATCH_FILES", "KaiService"]
