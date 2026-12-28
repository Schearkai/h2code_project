"""
# 项目市场服务 / Project market service

从官网项目 API 读取审批通过的官方项目（默认 https://schear.cn/api；环境变量
H2CODE_PROJECT_MARKET_BASE 优先于 config settings.project_market.base_url），并扫描本机
project/<project_id>/config.json 补充 installed、installed_version/local_version 等状态。
已安装项目按语义化版本比较远端 version 与 installed_version，给出 latest_version、update_available
与顶层 update_count（更新提醒 + 可一键更新）；更新保留 data/.h2/models/logs 运行数据并备份旧版；列表保留上游 has_readme/readme_url。
README 查看由服务端按配置 base 代理 GET {base}/projects/readme?id=<catalog-id>：只使用固定
/projects/readme 路径与安全编码的 id 参数，不跟随跳转，限制超时与响应体积；上游 404/无 README
映射 404 H2-7111，其余上游错误/超时/格式异常映射 502/504 H2-7106，且不向调用方泄漏上游细节。
安装时下载 zip，校验 sha256、zip-slip/绝对路径/反斜杠、符号链接、加密条目、重复路径、
文件数与解压体积，支持根目录 config.json 或唯一顶层目录；先解压到 project/.market-* 临时
目录，校验 config.json（id 存在时必须等于 project_id）；若项目包含 requirements.txt，先用同一 Python 解释器的
pip 在临时目录内安装依赖，成功后原子 rename 到 project/<project_id>/。不覆盖已有项目目录，失败清理临时
目录，也不自动 reload（运行时会自动发现新项目；上传包已统一 enabled=false，默认不自动启动）。
Reads approved official projects from the website project API (default https://schear.cn/api;
H2CODE_PROJECT_MARKET_BASE overrides config settings.project_market.base_url), enriches them with
local project/<project_id>/config.json install state, and installs zips after validating sha256,
zip-slip/absolute/backslash paths, symlinks, encrypted entries, duplicate paths, file count/size and
config.json (id, when present, must match project_id) before atomically renaming from a
project/.market-* temp dir. Never overwrites existing projects, cleans temp dirs on failure, and
does not auto reload (the runtime discovers new projects). Installed projects are compared with
semver to expose latest_version/update_available and top-level update_count as reminders only.
README viewing is proxied server-side via GET {base}/projects/readme?id=<catalog-id>: only the fixed
/projects/readme path and a safely encoded id parameter are used, redirects are not followed, and
timeout/body limits apply; upstream 404/no README maps to 404 H2-7111 while other upstream errors,
timeouts and malformed payloads map to 502/504 H2-7106 without exposing upstream details.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://schear.cn/api"
ENV_BASE_URL = "H2CODE_PROJECT_MARKET_BASE"
SETTINGS_SECTION = "project_market"
SETTINGS_BASE_KEY = "base_url"
H2_INVALID = "H2-7003"
H2_UPSTREAM = "H2-7106"
H2_NOT_FOUND = "H2-7111"
H2_CONFLICT = "H2-7112"
PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
RESERVED_PROJECT_IDS = frozenset({"sys", "example", "h2code_website"})
RESERVED_LABEL = "sys、example、h2code_website"
UPDATE_PRESERVED_DIRS = (".h2", "data", "models", "logs")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
LIST_TIMEOUT = 10.0
DOWNLOAD_TIMEOUT = 30.0
MAX_LIST_BYTES = 4 * 1024 * 1024
MAX_ZIP_BYTES = 120 * 1024 * 1024
README_TIMEOUT = 10.0
MAX_README_BYTES = 8 * 1024 * 1024
README_PATH = "/projects/readme"
README_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
REQUIREMENTS_FILE = "requirements.txt"
PIP_TIMEOUT = 900.0
README_NOT_FOUND_MESSAGE = "该项目的 README 不存在或尚未通过审批"
README_TIMEOUT_MESSAGE = "官网项目 README 请求超时，请稍后重试"
README_UNAVAILABLE_MESSAGE = "官网项目 README 暂时无法获取，请稍后重试"
README_INVALID_MESSAGE = "官网项目 README 返回格式异常，请稍后重试"
MAX_FILES = 2000
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_CONFIG_BYTES = 1024 * 1024
MAX_PATH_LENGTH = 320
MAX_PATH_DEPTH = 32
MAX_ITEMS = 1000
_USER_AGENT = "h2code-sys/0.2.1 (project-market)"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})
_WINDOWS_RESERVED = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{index}" for index in range(1, 10)),
        *(f"lpt{index}" for index in range(1, 10)),
    }
)
_INSTALL_LOCK = threading.Lock()


class ProjectMarketError(Exception):
    """# 项目市场可预期错误（含 HTTP 状态与错误码）/ Expected project-market error with HTTP mapping."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = str(code)
        self.message = str(message)

    def payload(self) -> dict[str, Any]:
        """# 错误响应体。Error response payload."""
        return {"ok": False, "code": self.code, "message": self.message}


def _zip_error(message: str) -> ProjectMarketError:
    """# 构造压缩包校验 400 错误（内部）。Build an archive-validation 400 error (internal)."""
    return ProjectMarketError(400, H2_INVALID, message)


def _text(value: Any, limit: int) -> str:
    """# 清洗为单行受限文本（内部）。Coerce to single-line bounded text (internal)."""
    if value is None:
        return ""
    return " ".join(str(value).split())[:limit]


def _non_negative_int(value: Any) -> int:
    """# 清洗非负整数（内部）。Coerce a non-negative integer (internal)."""
    if isinstance(value, bool):
        return 0
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0
    return number if number > 0 else 0


def _timestamp(value: Any) -> float:
    """# 清洗有限浮点时间戳（内部）。Coerce a finite float timestamp (internal)."""
    if isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _config_version(config: dict[str, Any]) -> str:
    """# 读取 config.json 的版本文本（内部）。Read config.json version text (internal)."""
    value = config.get("version")
    if isinstance(value, str):
        return value.strip()[:80]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)[:80]
    return ""


def _log(ctx: Any, level: str, message: str, **context: Any) -> None:
    """# 写日志（日志异常不影响请求；内部）。Log without masking request errors (internal)."""
    log = getattr(ctx, "log", None)
    if log is None:
        return
    try:
        method = getattr(log, level, None)
        if callable(method):
            method(message, **context)
    except Exception:  # noqa: BLE001 - logging must never break the request
        pass


def _root(ctx: Any) -> Path:
    """# 解析运行根目录（内部）。Resolve the runtime root (internal)."""
    paths = getattr(ctx, "paths", None)
    raw = getattr(paths, "root", None)
    return Path(raw).resolve() if raw else Path(".").resolve()


def _configured_base(ctx: Any) -> str:
    """# 读取 config settings.project_market.base_url（内部）。Read config base_url (internal)."""
    settings = getattr(ctx, "settings", None)
    if not isinstance(settings, dict):
        return ""
    section = settings.get(SETTINGS_SECTION)
    if not isinstance(section, dict):
        return ""
    value = section.get(SETTINGS_BASE_KEY)
    return value if isinstance(value, str) else ""


def _normalize_base(raw: Any) -> str:
    """# 规范化 API 基地址；非法返回空字符串（内部）。Normalize an API base URL (internal)."""
    text = str(raw or "").strip().rstrip("/")
    if not text:
        return ""
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        return ""
    return text


def base_url(ctx: Any) -> str:
    """
    # 解析官网项目 API 基地址 / Resolve the website project API base URL

    优先级：环境变量 H2CODE_PROJECT_MARKET_BASE > config settings.project_market.base_url >
    默认 https://schear.cn/api；非法/空白值跳过并尝试下一来源，末尾斜杠会被去掉。
    Priority: H2CODE_PROJECT_MARKET_BASE > config settings.project_market.base_url > default
    https://schear.cn/api; blank/invalid values fall through, trailing slashes are stripped.

    ## Args
    ```
    ctx (Any): # 项目上下文（读取 settings）。Project context (reads settings).
    ```

    ## Returns
    ```
    str: # 规范化后的 API 基地址。Normalized API base URL.
    ```
    """
    candidates = [os.environ.get(ENV_BASE_URL, ""), _configured_base(ctx), DEFAULT_BASE_URL]
    for raw in candidates:
        value = _normalize_base(raw)
        if value:
            return value
    return DEFAULT_BASE_URL


def _is_loopback(url: str) -> bool:
    """# 判断是否本机地址（本机请求绕过系统代理；内部）。Whether URL targets loopback (internal)."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOOPBACK_HOSTS


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """# 拒绝跟随重定向（README 代理限定配置 base；内部）。Refuse redirects for the README proxy (internal)."""

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Any:
        """# 返回 None 让 urllib 抛出 HTTPError，避免跳转到配置 base 之外。Return None to reject redirects."""
        return None


def _http_get(
    url: str,
    *,
    timeout: float,
    limit: int,
    accept: str,
    purpose: str,
    not_found: str = "",
    allow_redirects: bool = True,
) -> bytes:
    """
    # 拉取上游 HTTP 资源并映射错误 / Fetch an upstream HTTP resource and map errors

    本机地址使用无代理 opener（便于本地联调/测试）；超时映射 504 H2-7106，其他连接/HTTP/体积
    错误映射 502 H2-7106。只读取 limit+1 字节用于判定上限。not_found 非空时把上游 HTTP 404
    映射为 404 H2-7111 并附带该消息；allow_redirects=False 时拒绝跟随跳转（README 代理只访问
    配置 base 上的固定路径）。
    Loopback URLs use a proxy-free opener (local integration/tests); timeouts map to 504 H2-7106
    and other connection/HTTP/oversize errors to 502 H2-7106. Reads at most limit+1 bytes. When
    not_found is non-empty, upstream HTTP 404 maps to 404 H2-7111 with that message; with
    allow_redirects=False redirects are rejected (the README proxy only visits the configured base).

    ## Args
    ```
    url (str): # 上游地址。Upstream URL.
    timeout (float): # 超时秒数。Timeout in seconds.
    limit (int): # 响应体字节上限。Body byte limit.
    accept (str): # Accept 头。Accept header.
    purpose (str): # 错误消息中的用途说明。Purpose label for errors.
    not_found (str): # 非空时把上游 HTTP 404 映射为 404 H2-7111 及该消息。404 message override.
    allow_redirects (bool): # 是否跟随上游跳转；README 代理传 False。Whether to follow redirects.
    ```

    ## Returns
    ```
    bytes: # 响应体字节。Response body bytes.
    ```

    ## Raises
    ```
    ProjectMarketError: # 504/502 H2-7106；not_found 命中 404 时 404 H2-7111。
    ```
    """
    headers = {
        "User-Agent": _USER_AGENT,
        "Accept": accept,
        "Accept-Encoding": "identity",
    }
    request = urllib.request.Request(url, headers=headers, method="GET")
    handlers: list[Any] = []
    if _is_loopback(url):
        handlers.append(urllib.request.ProxyHandler({}))
    if not allow_redirects:
        handlers.append(_NoRedirectHandler())
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            if status < 200 or status >= 300:
                raise ProjectMarketError(502, H2_UPSTREAM, f"官网项目 API 返回 HTTP {status}（{purpose}）")
            data = response.read(limit + 1)
    except ProjectMarketError:
        raise
    except urllib.error.HTTPError as exc:
        code = int(getattr(exc, "code", 0) or 0)
        try:
            exc.close()
        except Exception:  # noqa: BLE001 - closing an error response is best effort
            pass
        if not_found and code == 404:
            raise ProjectMarketError(404, H2_NOT_FOUND, not_found) from exc
        mapped = 504 if code in {408, 504} else 502
        raise ProjectMarketError(
            mapped, H2_UPSTREAM, f"官网项目 API 返回 HTTP {code}（{purpose}）"
        ) from exc
    except TimeoutError as exc:
        raise ProjectMarketError(504, H2_UPSTREAM, f"官网项目 API 请求超时（{purpose}）") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, TimeoutError):
            raise ProjectMarketError(504, H2_UPSTREAM, f"官网项目 API 请求超时（{purpose}）") from exc
        raise ProjectMarketError(502, H2_UPSTREAM, f"无法连接官网项目 API（{purpose}）") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ProjectMarketError(502, H2_UPSTREAM, f"读取官网项目 API 失败（{purpose}）") from exc
    if len(data) > limit:
        raise ProjectMarketError(502, H2_UPSTREAM, f"官网项目 API 响应超过上限（{purpose}）")
    return data


def _fetch_projects(ctx: Any, base: str) -> dict[str, Any]:
    """# 拉取并校验上游项目列表 JSON（内部）。Fetch and validate the upstream project list (internal)."""
    raw = _http_get(
        base + "/projects",
        timeout=LIST_TIMEOUT,
        limit=MAX_LIST_BYTES,
        accept="application/json",
        purpose="项目列表",
    )
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目 API 返回的不是合法 JSON") from exc
    if (
        not isinstance(data, dict)
        or data.get("ok") is False
        or not isinstance(data.get("items"), list)
    ):
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目 API 返回格式不受支持（需要 items 数组）")
    return data


def _safe_readme_link(value: Any) -> str:
    """# 归一化上游 readme_url（仅保留站内相对路径或 http(s)；内部）。Normalize upstream readme_url."""
    text = _text(value, 400)
    if not text:
        return ""
    if text.startswith("/") and not text.startswith("//"):
        return text
    lowered = text.lower()
    return text if lowered.startswith("http://") or lowered.startswith("https://") else ""


def _project_item(raw: Any) -> dict[str, Any] | None:
    """# 归一化单个上游项目条目（内部）。Normalize one upstream project item (internal)."""
    if not isinstance(raw, dict):
        return None
    item_id = _text(raw.get("id"), 200)
    if not item_id:
        return None
    readme_url = _safe_readme_link(raw.get("readme_url"))
    has_readme = raw.get("has_readme") is True or ("has_readme" not in raw and bool(readme_url))
    return {
        "id": item_id,
        "kind": _text(raw.get("kind"), 40) or "projects",
        "name": _text(raw.get("name"), 160) or item_id,
        "version": _text(raw.get("version"), 80),
        "description": _text(raw.get("description"), 1200),
        "filename": _text(raw.get("filename"), 240),
        "size": _non_negative_int(raw.get("size")),
        "sha256": _text(raw.get("sha256"), 128).lower(),
        "license": _text(raw.get("license"), 80),
        "project_id": _text(raw.get("project_id"), 80),
        "approved_at": _timestamp(raw.get("approved_at")),
        "download_count": _non_negative_int(raw.get("download_count")),
        "download_url": _text(raw.get("download_url"), 400),
        "has_readme": has_readme,
        "readme_url": readme_url,
        "source": _text(raw.get("source"), 40) or "official",
    }


def _valid_project_id(project_id: Any) -> bool:
    """# 判断 project_id 是否满足命名规则（内部）。Whether project_id matches the naming rule."""
    return isinstance(project_id, str) and PROJECT_ID_PATTERN.fullmatch(project_id) is not None


def _validate_project_id(value: Any) -> str:
    """
    # 校验并返回可安装的 project_id / Validate and return an installable project_id

    project_id 必须来自官网列表并满足 ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$，且不能是保留项目
    sys、example、h2code_website（大小写不敏感，避免大小写不敏感文件系统冲突）。
    project_id must come from the upstream list, match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$, and must
    not be a reserved id (case-insensitive, to avoid case-insensitive filesystem collisions).

    ## Args
    ```
    value (Any): # 待校验的 project_id。Candidate project_id.
    ```

    ## Returns
    ```
    str: # 规范化后的 project_id。Normalized project_id.
    ```

    ## Raises
    ```
    ProjectMarketError: # 400 H2-7003。400 H2-7003.
    ```
    """
    text = value.strip() if isinstance(value, str) else ""
    if not text or not _valid_project_id(text):
        raise ProjectMarketError(
            400, H2_INVALID, "项目 ID 无效（需满足 ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$）"
        )
    if text.casefold() in RESERVED_PROJECT_IDS:
        raise ProjectMarketError(
            400, H2_INVALID, f"保留项目 ID（{RESERVED_LABEL}）禁止通过项目市场安装"
        )
    return text


def _ascii_digits(text: str) -> bool:
    """# 判断是否 ASCII 十进制数字串（内部）。Whether text is an ASCII decimal string (internal)."""
    return bool(text) and text.isascii() and text.isdigit()


def _parse_version(
    value: Any,
) -> tuple[tuple[int, ...], tuple[tuple[int, int | str], ...]] | None:
    """# 解析语义化版本（内部）。Parse a semver-like version (internal).

    容忍前导 v/V、构建元数据 +...、1 段及以上数字核心与 -预发布 后缀；缺省数字段比较时按 0；
    数字核心非法（含空段/非 ASCII 数字）返回 None。预发布标识按 semver：纯数字为数值型，
    其他为字母数字型。Tolerates leading v/V, +build metadata, 1+ numeric core segments and a
    -prerelease suffix; missing core segments compare as 0; invalid cores return None. Prerelease
    identifiers follow semver: numeric identifiers are numeric, others alphanumeric.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text[:1] in {"v", "V"}:
        text = text[1:].strip()
    if not text:
        return None
    text = text.split("+", 1)[0]
    core_text, _separator, pre_text = text.partition("-")
    core_parts = core_text.split(".")
    if not core_parts or any(not _ascii_digits(part) for part in core_parts):
        return None
    core = tuple(int(part) for part in core_parts)
    pre: list[tuple[int, int | str]] = []
    for identifier in pre_text.split("."):
        if not identifier:
            continue
        if _ascii_digits(identifier):
            pre.append((0, int(identifier)))
        else:
            pre.append((1, identifier))
    return core, tuple(pre)


def _compare_versions(
    left: tuple[tuple[int, ...], tuple[tuple[int, int | str], ...]],
    right: tuple[tuple[int, ...], tuple[tuple[int, int | str], ...]],
) -> int:
    """# 比较两个已解析版本（内部）。Compare two parsed versions (internal)."""
    left_core, left_pre = left
    right_core, right_pre = right
    for index in range(max(len(left_core), len(right_core))):
        left_value = left_core[index] if index < len(left_core) else 0
        right_value = right_core[index] if index < len(right_core) else 0
        if left_value != right_value:
            return -1 if left_value < right_value else 1
    if not left_pre and not right_pre:
        return 0
    if not left_pre:
        return 1
    if not right_pre:
        return -1
    for left_id, right_id in zip(left_pre, right_pre, strict=False):
        if left_id == right_id:
            continue
        if left_id[0] != right_id[0]:
            return -1 if left_id[0] < right_id[0] else 1
        return -1 if left_id[1] < right_id[1] else 1
    if len(left_pre) == len(right_pre):
        return 0
    return -1 if len(left_pre) < len(right_pre) else 1


def is_newer_version(remote_version: Any, installed_version: Any) -> bool:
    """
    # 判断远端版本是否高于本地版本 / Whether the remote version is newer

    语义化版本比较：前导 v/V 与 +build 忽略；缺省数字段按 0；正式版高于同核心预发布版；
    预发布标识按 semver（数字 < 字母数字，短前缀更小）。任一版本缺失/非法返回 False。
    Semver-like comparison: leading v/V and +build ignored; missing core segments count as 0;
    releases rank above prereleases of the same core; prerelease identifiers follow semver
    (numeric < alphanumeric, shorter prefix smaller). Missing/invalid versions return False.

    ## Args
    ```
    remote_version (Any): # 官网版本。Website version.
    installed_version (Any): # 本机 config.json 版本。Local config.json version.
    ```

    ## Returns
    ```
    bool: # 远端版本更高则为 True。True when remote > installed.
    ```
    """
    remote = _parse_version(remote_version)
    installed = _parse_version(installed_version)
    if remote is None or installed is None:
        return False
    return _compare_versions(remote, installed) > 0


def installed_state(ctx: Any, project_id: Any) -> dict[str, Any]:
    """
    # 扫描本机安装状态 / Scan local install state

    检查 project/<project_id>/config.json：存在则 installed=True，并读取 version 作为
    installed_version/local_version；同时返回目标路径是否已存在（dest_exists）。
    Checks project/<project_id>/config.json: installed=True when present, with version exposed as
    installed_version/local_version; also reports whether the destination path already exists.

    ## Args
    ```
    ctx (Any): # 项目上下文（读取 paths.root）。Project context (reads paths.root).
    project_id (Any): # 项目 ID。Project ID.
    ```

    ## Returns
    ```
    dict[str, Any]: # {installed, installed_version, local_version, dest_exists}。
    ```
    """
    result: dict[str, Any] = {
        "installed": False,
        "installed_version": None,
        "local_version": None,
        "dest_exists": False,
    }
    if not _valid_project_id(project_id):
        return result
    dest = _root(ctx) / "project" / project_id
    result["dest_exists"] = os.path.lexists(dest)
    config_path = dest / "config.json"
    if config_path.is_symlink() or not config_path.is_file():
        return result
    result["installed"] = True
    version: str | None = None
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        config = None
    if isinstance(config, dict):
        text = _config_version(config)
        version = text or None
    result["installed_version"] = version
    result["local_version"] = version
    return result


def _blocked_reason(item: dict[str, Any], state: dict[str, Any]) -> str:
    """# 计算不可安装原因；可安装返回空串（内部）。Return why an item cannot be installed."""
    project_id = item.get("project_id") or ""
    if not _valid_project_id(project_id):
        return "项目 ID 无效，无法安装"
    if project_id.casefold() in RESERVED_PROJECT_IDS:
        return f"保留项目 ID（{RESERVED_LABEL}），禁止通过项目市场安装"
    if state.get("installed"):
        version = state.get("installed_version") or "版本未知"
        return f"本机已安装（{version}），不会覆盖已有目录"
    if state.get("dest_exists"):
        return "目标目录已存在（未发现 config.json），不会覆盖"
    return ""


def list_projects(ctx: Any) -> dict[str, Any]:
    """
    # 列出官网项目并合并本机状态 / List website projects with local install state

    每次调用实时请求上游 GET {base}/projects（不缓存；POST refresh 也走此函数），归一化条目、
    去重并补充 installed、installed_version/local_version、can_install、blocked_reason、
    install_path、latest_version、update_available，并在顶层返回 update_count。更新提醒仅针对
    可市场管理的已安装项目（排除保留 ID），只读比较语义化版本，不改变安装/不覆盖语义。
    Fetches GET {base}/projects live on every call (no cache; POST refresh uses this too),
    normalizes and dedupes items, and adds installed, installed_version/local_version, can_install,
    blocked_reason, install_path, latest_version and update_available, plus top-level update_count.
    Update reminders only compare semver for market-managed installed projects (reserved ids
    excluded) and never change install/no-overwrite semantics.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    ```

    ## Returns
    ```
    dict[str, Any]: # {ok, items, count, update_count, source, fetched_at}。
    ```

    ## Raises
    ```
    ProjectMarketError: # 上游失败 502/504 H2-7106。Upstream failure 502/504 H2-7106.
    ```
    """
    base = base_url(ctx)
    data = _fetch_projects(ctx, base)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    update_count = 0
    for raw in data.get("items") or []:
        if len(items) >= MAX_ITEMS:
            break
        item = _project_item(raw)
        if item is None or item["id"] in seen:
            continue
        seen.add(item["id"])
        state = installed_state(ctx, item["project_id"])
        blocked = _blocked_reason(item, state)
        latest_version = item["version"]
        installed = bool(state["installed"])
        # Reminder only: reserved built-ins (sys/example/h2code_website) are never suggested as
        # market updates; installed project directories are never overwritten automatically.
        update_available = (
            installed
            and _valid_project_id(item["project_id"])
            and item["project_id"].casefold() not in RESERVED_PROJECT_IDS
            and is_newer_version(latest_version, state["installed_version"])
        )
        item["installed"] = installed
        item["installed_version"] = state["installed_version"]
        item["local_version"] = state["local_version"]
        item["latest_version"] = latest_version
        item["update_available"] = update_available
        item["can_install"] = blocked == ""
        item["blocked_reason"] = blocked
        item["install_path"] = (
            f"project/{item['project_id']}" if _valid_project_id(item["project_id"]) else ""
        )
        if update_available:
            update_count += 1
        items.append(item)
    return {
        "ok": True,
        "items": items,
        "count": len(items),
        "update_count": update_count,
        "source": "official",
        "fetched_at": time.time(),
    }


def refresh_projects(ctx: Any) -> dict[str, Any]:
    """# 刷新项目列表（实时拉取，无缓存）。Refresh the project list (live fetch, no cache)."""
    return list_projects(ctx)


def _clean_readme_id(value: Any) -> str:
    """# 校验 README 条目 id（仅字母数字与 . _ : -；内部）。Validate a README catalog id (internal)."""
    target = value.strip() if isinstance(value, str) else ""
    if not target or len(target) > 200:
        raise ProjectMarketError(400, H2_INVALID, "缺少有效的项目目录条目 id")
    if README_ID_PATTERN.fullmatch(target) is None:
        raise ProjectMarketError(400, H2_INVALID, "项目目录条目 id 格式不合法")
    return target


def _readme_request_url(base: str, item_id: str) -> str:
    """# 仅由配置 base + 固定 /projects/readme 路径 + 编码后的 id 构造地址（内部）。Build the README URL."""
    target = _clean_readme_id(item_id)
    normalized = base.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(normalized)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ProjectMarketError(502, H2_UPSTREAM, README_UNAVAILABLE_MESSAGE)
    expected_path = parsed.path.rstrip("/") + README_PATH
    encoded = urllib.parse.quote(target, safe="")
    url = normalized + README_PATH + "?id=" + encoded
    check = urllib.parse.urlsplit(url)
    if (
        check.scheme != parsed.scheme
        or check.netloc != parsed.netloc
        or check.path != expected_path
        or check.query != "id=" + encoded
        or check.fragment
    ):
        raise ProjectMarketError(502, H2_UPSTREAM, README_UNAVAILABLE_MESSAGE)
    return url


def _readme_get(url: str) -> bytes:
    """# 请求上游 README 并归一化错误消息（不泄漏上游细节；内部）。Fetch upstream README safely (internal)."""
    try:
        return _http_get(
            url,
            timeout=README_TIMEOUT,
            limit=MAX_README_BYTES,
            accept="application/json",
            purpose="项目 README",
            not_found=README_NOT_FOUND_MESSAGE,
            allow_redirects=False,
        )
    except ProjectMarketError as exc:
        if exc.status == 404:
            raise
        if exc.status == 504:
            raise ProjectMarketError(504, H2_UPSTREAM, README_TIMEOUT_MESSAGE) from exc
        raise ProjectMarketError(502, H2_UPSTREAM, README_UNAVAILABLE_MESSAGE) from exc


def _fetch_readme(ctx: Any, base: str, item_id: str) -> dict[str, Any]:
    """# 拉取并严格校验上游 README JSON（内部）。Fetch and validate upstream README JSON (internal)."""
    raw = _readme_get(_readme_request_url(base, item_id))
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProjectMarketError(502, H2_UPSTREAM, README_INVALID_MESSAGE) from exc
    if not isinstance(data, dict):
        raise ProjectMarketError(502, H2_UPSTREAM, README_INVALID_MESSAGE)
    if data.get("ok") is not True:
        if data.get("ok") is False and data.get("code") == "H2-7004":
            raise ProjectMarketError(404, H2_NOT_FOUND, README_NOT_FOUND_MESSAGE)
        raise ProjectMarketError(502, H2_UPSTREAM, README_INVALID_MESSAGE)
    if data.get("kind") != "projects" or data.get("id") != item_id:
        raise ProjectMarketError(502, H2_UPSTREAM, README_INVALID_MESSAGE)
    html_text = data.get("html")
    markdown = data.get("markdown")
    if not isinstance(html_text, str) or not isinstance(markdown, str):
        raise ProjectMarketError(502, H2_UPSTREAM, README_INVALID_MESSAGE)
    return {
        "ok": True,
        "action": "readme",
        "kind": "projects",
        "id": item_id,
        "name": _text(data.get("name"), 160) or item_id,
        "version": _text(data.get("version"), 80),
        "filename": _text(data.get("filename"), 240) or "README.md",
        "markdown": markdown,
        "html": html_text,
        "words": _non_negative_int(data.get("words")),
    }


def readme_item(ctx: Any, item_id: Any) -> dict[str, Any]:
    """
    # 代理读取官网项目 README / Proxy-read a project README from the website

    严格按配置的官网 API 基地址拼接固定 /projects/readme 路径与 URL 编码后的 id 参数（不使用列表里
    的 readme_url，也不跟随上游跳转），限制超时与响应体积，并校验 JSON 的 ok/kind/id/html/markdown
    字段。上游 404/无 README -> 404 H2-7111；超时 -> 504 H2-7106；连接/HTTP/体积/格式错误 -> 502
    H2-7106；错误消息固定，不包含上游 URL、响应体或状态细节。成功返回归一化的 README 数据，供 sys
    前端白名单重建展示。
    Builds the README URL solely from the configured website API base, the fixed /projects/readme
    path and a URL-encoded id (never using readme_url from the list and never following redirects),
    with timeout/body limits and strict ok/kind/id/html/markdown validation. Upstream 404/no README
    -> 404 H2-7111; timeout -> 504 H2-7106; connection/HTTP/oversize/malformed -> 502 H2-7106,
    always with fixed messages that never expose upstream URLs, bodies or status details.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    item_id (Any): # 官网目录条目 id。Upstream catalog item id.
    ```

    ## Returns
    ```
    dict[str, Any]: # {ok, action, kind, id, name, version, filename, markdown, html, words}。
    ```

    ## Raises
    ```
    ProjectMarketError: # 400/404/502/504。400/404/502/504.
    ```
    """
    target = _clean_readme_id(item_id)
    base = base_url(ctx)
    payload = _fetch_readme(ctx, base, target)
    _log(
        ctx,
        "info",
        "project market readme fetched",
        item_id=target,
        html_chars=len(payload["html"]),
    )
    return payload


def _expected_sha(item: dict[str, Any]) -> str:
    """# 校验并返回条目 sha256（内部）。Validate and return the item sha256 (internal)."""
    sha = str(item.get("sha256") or "").strip().lower()
    if not SHA256_PATTERN.fullmatch(sha):
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目缺少有效的 sha256，无法校验安装包")
    return sha


def _download_url(base: str, item_id: str) -> str:
    """# 由基地址与条目 id 构造下载地址（内部）。Build the download URL from base and item id."""
    return base + "/projects/download?id=" + urllib.parse.quote(item_id, safe="")


def _find_remote_project(ctx: Any, base: str, project_id: str) -> dict[str, Any]:
    """# 按 project_id 在官网列表中查找条目（内部）。Find an upstream item by project_id."""
    data = _fetch_projects(ctx, base)
    for raw in data.get("items") or []:
        item = _project_item(raw)
        if item is not None and item["project_id"] == project_id:
            return item
    raise ProjectMarketError(404, H2_NOT_FOUND, f"官网未找到审批通过的项目：{project_id}")


def _check_install_item(record: Any, project_id: str) -> dict[str, Any]:
    """# 校验待安装条目与目标 project_id 一致（内部）。Validate the item against project_id."""
    if not isinstance(record, dict):
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目数据格式无效")
    item = _project_item(record)
    if item is None:
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目缺少有效的 id")
    if item["project_id"] != project_id:
        raise ProjectMarketError(502, H2_UPSTREAM, "官网项目 project_id 与目标项目不一致")
    return item


def _ensure_installable(dest: Path, project_id: str) -> None:
    """# 检查目标目录不存在（不覆盖已有项目；内部）。Ensure the destination does not exist."""
    if not os.path.lexists(dest):
        return
    if (dest / "config.json").is_file():
        raise ProjectMarketError(
            409, H2_CONFLICT, f"项目已安装：project/{project_id}（不会覆盖已有项目）"
        )
    raise ProjectMarketError(
        409, H2_CONFLICT, f"目标目录已存在：project/{project_id}（不会覆盖已有项目）"
    )


def _normalize_member(name: str, is_dir: bool) -> list[str] | None:
    """# 校验并规范化 zip 条目路径（内部）。Validate and normalize one zip member path."""
    if not name or "\x00" in name:
        raise _zip_error("压缩包包含非法路径")
    if "\\" in name:
        raise _zip_error("压缩包包含反斜杠路径，已拒绝")
    if name.startswith("/") or ":" in name:
        raise _zip_error("压缩包包含绝对路径或盘符，已拒绝")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise _zip_error("压缩包包含控制字符路径，已拒绝")
    parts: list[str] = []
    for part in name.rstrip("/").split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise _zip_error("压缩包包含 .. 路径，已拒绝")
        if part != part.rstrip(" ."):
            raise _zip_error("压缩包包含以点或空格结尾的路径，已拒绝")
        base = part.split(".", 1)[0].casefold()
        if base in _WINDOWS_RESERVED:
            raise _zip_error("压缩包包含 Windows 保留设备名路径，已拒绝")
        parts.append(part)
    if not parts:
        if is_dir:
            return None
        raise _zip_error("压缩包包含非法路径")
    if len(parts) > MAX_PATH_DEPTH or len("/".join(parts)) > MAX_PATH_LENGTH:
        raise _zip_error("压缩包路径层级或长度超过上限")
    return parts


def _read_members(archive: zipfile.ZipFile) -> list[dict[str, Any]]:
    """# 校验 zip 条目类型/路径/重复/体积（内部）。Validate zip entries (internal).

    条目类型只看 external_attr 的 file_type 位：无类型位（0，例如 zipfile.writestr 默认 0o600）
    按普通文件处理；S_IFLNK 拒绝；S_IFREG/S_IFDIR 允许；其他显式类型（FIFO/设备/socket）拒绝。
    Entry type uses only the file_type bits: 0 (e.g. writestr default 0o600) counts as a regular
    file; S_IFLNK is rejected; S_IFREG/S_IFDIR are allowed; other explicit types
    (FIFO/device/socket) are rejected.
    """
    infos = archive.infolist()
    if not infos:
        raise _zip_error("压缩包为空")
    if len(infos) > MAX_FILES:
        raise _zip_error(f"压缩包条目数超过上限（{MAX_FILES}）")
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    total = 0
    for info in infos:
        name = info.filename
        if info.flag_bits & 0x41:
            raise _zip_error("压缩包包含加密条目，已拒绝")
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if file_type == stat.S_IFLNK:
            raise _zip_error("压缩包包含符号链接，已拒绝")
        is_dir = info.is_dir() or name.endswith("/") or file_type == stat.S_IFDIR
        # Python zipfile.writestr / 部分压缩工具只写权限位（如 0o600），不带文件类型位；
        # file_type == 0 视为普通文件，避免误拒常见 zip；显式非常规类型仍拒绝。
        if file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
            raise _zip_error("压缩包包含非常规文件类型，已拒绝")
        parts = _normalize_member(name, is_dir)
        if parts is None:
            continue
        norm = "/".join(parts)
        key = norm.casefold()
        if key in seen:
            raise _zip_error("压缩包包含重复路径（含大小写等价路径），已拒绝")
        seen.add(key)
        entries.append({"info": info, "norm": norm, "parts": parts, "is_dir": is_dir})
        if not is_dir:
            size = int(info.file_size or 0)
            if size < 0:
                raise _zip_error("压缩包条目大小非法")
            total += size
            if total > MAX_TOTAL_BYTES:
                raise _zip_error(f"压缩包解压后总体积超过上限（{MAX_TOTAL_BYTES} 字节）")
    if not entries:
        raise _zip_error("压缩包为空")
    return entries


def _plan_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """# 解析根目录并检测文件/目录冲突（内部）。Resolve archive root and path conflicts."""
    file_paths = {entry["norm"] for entry in entries if not entry["is_dir"]}
    for entry in entries:
        parts = entry["parts"]
        for index in range(1, len(parts)):
            if "/".join(parts[:index]) in file_paths:
                raise _zip_error("压缩包内文件与目录路径冲突，已拒绝")
    tops = {entry["parts"][0] for entry in entries}
    if "config.json" in file_paths:
        strip = ""
    else:
        if len(tops) != 1:
            raise _zip_error("压缩包需包含根目录 config.json 或唯一顶层目录")
        top = next(iter(tops))
        if f"{top}/config.json" not in file_paths:
            raise _zip_error("唯一顶层目录中缺少 config.json")
        strip = top + "/"
    plan: list[dict[str, Any]] = []
    for entry in entries:
        norm = entry["norm"]
        if strip:
            if norm == strip.rstrip("/"):
                continue
            if not norm.startswith(strip):
                raise _zip_error("压缩包包含顶层目录之外的文件")
            rel = norm[len(strip):]
        else:
            rel = norm
        if not rel:
            continue
        if rel == "config.json" and entry["is_dir"]:
            raise _zip_error("config.json 必须是文件")
        plan.append({**entry, "rel": rel, "rel_parts": rel.split("/")})
    if not any(not entry["is_dir"] and entry["rel"] == "config.json" for entry in plan):
        raise _zip_error("压缩包缺少 config.json")
    return plan


def _read_project_config(temp_dir: Path, project_id: str) -> dict[str, Any]:
    """# 读取并校验解压后的 config.json（内部）。Read and validate extracted config.json."""
    path = temp_dir / "config.json"
    if path.is_symlink() or not path.is_file():
        raise _zip_error("压缩包缺少根目录 config.json")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise _zip_error("无法读取 config.json") from exc
    if size > MAX_CONFIG_BYTES:
        raise _zip_error("config.json 超过大小上限")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _zip_error("config.json 不是有效的 UTF-8 文本") from exc
    try:
        config = json.loads(text)
    except ValueError as exc:
        raise _zip_error("config.json 不是合法 JSON") from exc
    if not isinstance(config, dict):
        raise _zip_error("config.json 必须是 JSON 对象")
    if "id" in config:
        config_id = config.get("id")
        if not isinstance(config_id, str) or config_id != project_id:
            raise _zip_error("config.json 中的 id 与项目 ID 不一致")
    return config


def _extract_archive(data: bytes, temp_dir: Path, project_id: str) -> dict[str, Any]:
    """
    # 校验 zip 并解压到临时目录 / Validate a zip and extract it into a temp dir

    拒绝 zip-slip/绝对路径/反斜杠/盘符/..、符号链接、非常规文件、加密条目、重复（含大小写
    等价）路径、文件/目录冲突、条目数/解压体积超限；支持根目录 config.json 或唯一顶层目录
    （自动剥离顶层目录）；校验 config.json id；只写普通文件（0644），不保留可执行位。
    Rejects zip-slip/absolute/backslash/drive/.. paths, symlinks, special files, encrypted entries,
    duplicate (case-insensitive) paths, file/dir conflicts and count/size overflow; supports a root
    config.json or a single top-level directory (stripped); validates config.json id; writes only
    regular files (0644) without executable bits.

    ## Args
    ```
    data (bytes): # zip 字节。Zip bytes.
    temp_dir (Path): # 新建的空临时目录。Fresh empty temp dir.
    project_id (str): # 目标项目 ID。Target project ID.
    ```

    ## Returns
    ```
    dict[str, Any]: # 校验后的 config.json 对象。Validated config.json object.
    ```

    ## Raises
    ```
    ProjectMarketError: # 400 H2-7003。400 H2-7003.
    ```
    """
    if not data or not data.startswith(b"PK"):
        raise _zip_error("下载内容不是有效的 zip 压缩包")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError) as exc:
        raise _zip_error("下载内容不是有效的 zip 压缩包") from exc
    try:
        with archive:
            entries = _read_members(archive)
            plan = _plan_entries(entries)
            temp_root = temp_dir.resolve()
            written = 0
            for entry in plan:
                target = temp_root.joinpath(*entry["rel_parts"])
                if temp_root not in target.parents:
                    raise _zip_error("压缩包路径越界，已拒绝")
                if entry["is_dir"]:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() or target.is_symlink():
                    raise _zip_error("压缩包包含冲突路径，已拒绝")
                try:
                    with archive.open(entry["info"], "r") as source, target.open("xb") as sink:
                        while True:
                            chunk = source.read(64 * 1024)
                            if not chunk:
                                break
                            written += len(chunk)
                            if written > MAX_TOTAL_BYTES:
                                raise _zip_error("压缩包解压后总体积超过上限")
                            sink.write(chunk)
                except ProjectMarketError:
                    raise
                except (
                    zipfile.BadZipFile,
                    RuntimeError,
                    OSError,
                    ValueError,
                    NotImplementedError,
                ) as exc:
                    raise _zip_error("压缩包条目损坏或无法解压") from exc
                os.chmod(target, 0o644)
            os.chmod(temp_dir, 0o755)
    except ProjectMarketError:
        raise
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        RuntimeError,
        OSError,
        ValueError,
        NotImplementedError,
    ) as exc:
        raise _zip_error("压缩包解析或解压失败") from exc
    return _read_project_config(temp_dir, project_id)


def _requirements_effective(path: Path) -> list[str]:
    """# 读取 requirements.txt 的有效依赖行（忽略空行/注释）。Read effective requirement lines."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    return lines


def _pip_output(proc: subprocess.CompletedProcess[str]) -> str:
    """# 合并并压缩 pip 输出（用于错误提示，最多 700 字符）。Compact pip output for errors."""
    raw = " ".join(part for part in (proc.stderr or "", proc.stdout or "") if part)
    return " ".join(raw.split())[-700:]


def _install_project_dependencies(
    ctx: Any, temp_dir: Path, project_id: str
) -> dict[str, Any]:
    """# 安装项目 requirements.txt 的依赖；无清单或空清单时跳过。Install project dependencies.

    使用运行 sys 的同一 Python 解释器的 pip，在临时项目目录内执行（支持相对路径引用）；
    失败抛出 502 H2-7106，由调用方清理临时目录。Runs pip of the same interpreter as sys
    inside the extracted temp dir; failure raises 502 H2-7106 and the caller cleans temp.
    """
    requirements = temp_dir / REQUIREMENTS_FILE
    if requirements.is_symlink() or not requirements.is_file():
        return {"installed": False, "requirements": "", "packages": 0}
    resolved = requirements.resolve()
    if temp_dir.resolve() not in resolved.parents:
        raise ProjectMarketError(400, H2_INVALID, "requirements.txt 路径越界，已拒绝")
    lines = _requirements_effective(requirements)
    if not lines:
        return {
            "installed": False,
            "requirements": REQUIREMENTS_FILE,
            "packages": 0,
            "skipped": "empty",
        }
    env = os.environ.copy()
    env["PIP_NO_INPUT"] = "1"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        "-r",
        str(requirements),
    ]
    try:
        proc = subprocess.run(
            command,
            cwd=str(temp_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PIP_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProjectMarketError(
            504, H2_UPSTREAM, "项目依赖安装超时，请稍后重试"
        ) from exc
    except OSError as exc:
        raise ProjectMarketError(
            502, H2_UPSTREAM, "无法启动 pip 安装项目依赖，请检查 Python/pip 环境"
        ) from exc
    if proc.returncode != 0:
        detail = _pip_output(proc)
        _log(
            ctx,
            "warning",
            "project dependency install failed",
            project_id=project_id,
            returncode=int(proc.returncode),
            detail=detail[:240],
        )
        raise ProjectMarketError(
            502,
            H2_UPSTREAM,
            "项目依赖安装失败（requirements.txt）：" + (detail or "pip 返回非零退出码"),
        )
    _log(
        ctx,
        "info",
        "project dependencies installed",
        project_id=project_id,
        requirements=REQUIREMENTS_FILE,
        packages=len(lines),
    )
    return {
        "installed": True,
        "requirements": REQUIREMENTS_FILE,
        "packages": len(lines),
    }


def install_project(
    ctx: Any,
    actor: Any,
    project_id: Any,
    *,
    item: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    # 安装官网项目到 project/<project_id>/ / Install a website project into project/<project_id>/

    校验 project_id 与目标目录（已安装/目录存在一律 409，不覆盖）；按列表条目校验 sha256，下载
    zip（超时/上游错误 502/504），校验并解压到 project/.market-* 临时目录，最后原子 rename；
    失败自动清理临时目录。不调用 reload（运行时会自动发现新项目）。
    Validates project_id and destination (installed/existing -> 409, never overwritten); verifies
    sha256 from the catalog item, downloads the zip (upstream errors 502/504), validates and
    extracts into project/.market-* and atomically renames; failures clean the temp dir. No reload
    is called (the runtime discovers new projects automatically).

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    actor (Any): # 操作者用户名（仅日志）。Operator username (logging only).
    project_id (Any): # 目标项目 ID（来自官网列表）。Target project ID (from upstream list).
    item (dict[str, Any] | None): # 已解析的官网条目；None 时实时拉取列表查找。Resolved item or None.
    ```

    ## Returns
    ```
    dict[str, Any]: # {ok, action, item_id, project_id, ..., installed, path, reload_required}。
    ```

    ## Raises
    ```
    ProjectMarketError: # 400/404/409/502/504。400/404/409/502/504.
    ```
    """
    target_id = _validate_project_id(project_id)
    project_root = _root(ctx) / "project"
    dest = project_root / target_id
    _ensure_installable(dest, target_id)
    base = base_url(ctx)
    record = item if item is not None else _find_remote_project(ctx, base, target_id)
    checked = _check_install_item(record, target_id)
    expected = _expected_sha(checked)
    data = _http_get(
        _download_url(base, checked["id"]),
        timeout=DOWNLOAD_TIMEOUT,
        limit=MAX_ZIP_BYTES,
        accept="application/zip, application/octet-stream, */*",
        purpose="项目压缩包下载",
    )
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ProjectMarketError(502, H2_UPSTREAM, "项目压缩包 sha256 校验失败，已拒绝安装")
    with _INSTALL_LOCK:
        _ensure_installable(dest, target_id)
        project_root.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(prefix=".market-", dir=project_root))
        moved = False
        try:
            config = _extract_archive(data, temp_dir, target_id)
            dependencies = _install_project_dependencies(ctx, temp_dir, target_id)
            _ensure_installable(dest, target_id)
            os.rename(temp_dir, dest)
            moved = True
        finally:
            if not moved:
                shutil.rmtree(temp_dir, ignore_errors=True)
    version = _config_version(config) or checked["version"]
    _log(
        ctx,
        "info",
        "project market installed",
        actor=str(actor or ""),
        project_id=target_id,
        item_id=checked["id"],
        version=version,
    )
    return {
        "ok": True,
        "action": "install",
        "item_id": checked["id"],
        "project_id": target_id,
        "name": checked["name"],
        "version": checked["version"],
        "installed": True,
        "installed_version": version,
        "local_version": version,
        "path": f"project/{target_id}",
        "reload_required": False,
        "dependencies": dependencies,
        "message": f"已安装项目 {target_id}"
        + ("，并已安装 requirements.txt 依赖" if dependencies.get("installed") else "")
        + "；运行时会自动发现新项目（包内 enabled=false，默认不自动启动，启用后才会运行）。",
    }


def install_item(ctx: Any, actor: Any, item_id: Any) -> dict[str, Any]:
    """
    # 按官网条目 id 安装项目 / Install a project by upstream catalog item id

    实时拉取列表按 id 查找条目，校验其 project_id（命名规则、非保留、非 sys 等）后调用
    install_project；条目不存在 404 H2-7111。
    Fetches the live list, finds the item by id, validates its project_id (naming rule, not
    reserved) and calls install_project; missing item -> 404 H2-7111.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    actor (Any): # 操作者用户名（仅日志）。Operator username (logging only).
    item_id (Any): # 官网目录条目 id。Upstream catalog item id.
    ```

    ## Returns
    ```
    dict[str, Any]: # install_project 的安装结果。Install result from install_project.
    ```

    ## Raises
    ```
    ProjectMarketError: # 400/404/409/502/504。400/404/409/502/504.
    ```
    """
    target = item_id.strip() if isinstance(item_id, str) else ""
    if not target or len(target) > 200:
        raise ProjectMarketError(400, H2_INVALID, "缺少有效的项目目录条目 id")
    base = base_url(ctx)
    data = _fetch_projects(ctx, base)
    match: dict[str, Any] | None = None
    for raw in data.get("items") or []:
        item = _project_item(raw)
        if item is not None and item["id"] == target:
            match = item
            break
    if match is None:
        raise ProjectMarketError(404, H2_NOT_FOUND, f"官网未找到审批通过的项目条目：{target}")
    project_id = _validate_project_id(match["project_id"])
    return install_project(ctx, actor, project_id, item=match)



def _ensure_updatable(dest: Path, project_id: str) -> None:
    """# 检查目标为已安装项目（更新专用；内部）。Ensure an installed project exists for update."""
    if not os.path.lexists(dest):
        raise ProjectMarketError(
            409, H2_CONFLICT, "项目未安装：project/" + project_id + "（无法更新）"
        )
    config_path = dest / "config.json"
    if config_path.is_symlink() or not config_path.is_file():
        raise ProjectMarketError(
            409,
            H2_CONFLICT,
            "目标目录不是已安装项目：project/" + project_id + "（缺少 config.json，无法更新）",
        )


def _prune_update_backups(backup_parent: Path, project_id: str, keep: int = 3) -> None:
    """# 保留最近若干次更新备份（内部）。Keep the newest few update backups."""
    prefix = project_id + "-update-"
    try:
        candidates = sorted(
            p for p in backup_parent.iterdir() if p.is_dir() and p.name.startswith(prefix)
        )
    except OSError:
        return
    for old in candidates[:-keep]:
        shutil.rmtree(old, ignore_errors=True)


def _restore_update_tree(
    dest: Path, temp_dir: Path, backup_dir: Path, *, moved_old: bool, swapped: bool
) -> None:
    """# 更新失败时尽力回滚运行数据与旧版本（内部）。Best-effort rollback on update failure."""
    if os.path.lexists(dest) and not swapped:
        shutil.rmtree(dest, ignore_errors=True)
    for name in UPDATE_PRESERVED_DIRS:
        preserved = temp_dir / name
        old_slot = backup_dir / name
        if os.path.lexists(preserved) and not os.path.lexists(old_slot):
            try:
                shutil.move(str(preserved), str(old_slot))
            except OSError:
                pass
    if moved_old and os.path.lexists(backup_dir) and not os.path.lexists(dest):
        try:
            os.rename(backup_dir, dest)
        except OSError:
            pass


def update_project(
    ctx: Any,
    actor: Any,
    project_id: Any,
    *,
    item: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    # 更新已安装项目（保留运行数据 + 旧版备份） / Update an installed project safely

    仅允许更新已安装项目（目标目录存在 config.json）；校验官网条目 project_id、sha256 与 zip 结构，
    下载并解压到临时目录、安装 requirements 依赖；在安装锁内将旧目录原子改名为
    project/.backups/<id>-update-<ts> 备份，保留原项目的 data/、.h2/、models/、logs/ 运行数据到
    新目录，再把新目录原子换入；失败时回滚旧版本。不调用 runtime reload（运行中的项目请重启生效）。
    Update requires an installed project (config.json present); validates the catalog item/sha256
    and archive, installs requirements, backs up the old tree under project/.backups/, moves runtime
    data (data/, .h2/, models/, logs/) into the new tree, then atomically swaps; rolls back on
    failure. No runtime reload is issued (restart a running project to apply the new version).
    """
    target_id = _validate_project_id(project_id)
    project_root = _root(ctx) / "project"
    dest = project_root / target_id
    _ensure_updatable(dest, target_id)
    base = base_url(ctx)
    record = item if item is not None else _find_remote_project(ctx, base, target_id)
    checked = _check_install_item(record, target_id)
    expected = _expected_sha(checked)
    data = _http_get(
        _download_url(base, checked["id"]),
        timeout=DOWNLOAD_TIMEOUT,
        limit=MAX_ZIP_BYTES,
        accept="application/zip, application/octet-stream, */*",
        purpose="项目压缩包下载",
    )
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ProjectMarketError(502, H2_UPSTREAM, "项目压缩包 sha256 校验失败，已拒绝更新")
    old_state = installed_state(ctx, target_id)
    old_version = old_state.get("installed_version")
    with _INSTALL_LOCK:
        _ensure_updatable(dest, target_id)
        old_state = installed_state(ctx, target_id)
        old_version = old_state.get("installed_version") or old_version
        project_root.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(prefix=".market-update-", dir=project_root))
        backup_parent = project_root / ".backups"
        backup_parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base_name = target_id + "-update-" + stamp + "-" + str(os.getpid())
        backup_dir = backup_parent / base_name
        suffix = 1
        while os.path.lexists(backup_dir):
            suffix += 1
            backup_dir = backup_parent / (base_name + "-" + str(suffix))
        moved_old = False
        swapped = False
        try:
            config = _extract_archive(data, temp_dir, target_id)
            dependencies = _install_project_dependencies(ctx, temp_dir, target_id)
            os.rename(dest, backup_dir)
            moved_old = True
            try:
                for name in UPDATE_PRESERVED_DIRS:
                    old_item = backup_dir / name
                    if not os.path.lexists(old_item):
                        continue
                    new_item = temp_dir / name
                    if os.path.lexists(new_item):
                        if new_item.is_dir() and not new_item.is_symlink():
                            shutil.rmtree(new_item)
                        else:
                            new_item.unlink()
                    shutil.move(str(old_item), str(new_item))
                os.rename(temp_dir, dest)
                swapped = True
            except Exception:
                _restore_update_tree(
                    dest, temp_dir, backup_dir, moved_old=moved_old, swapped=swapped
                )
                raise
        except ProjectMarketError:
            if not swapped:
                shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        except Exception as exc:
            if not swapped:
                shutil.rmtree(temp_dir, ignore_errors=True)
            raise ProjectMarketError(
                500, "H2-7005", "项目更新失败，已保留原版本：" + str(exc)[:240]
            ) from exc
        finally:
            if swapped:
                shutil.rmtree(temp_dir, ignore_errors=True)
        _prune_update_backups(backup_parent, target_id)
    version = _config_version(config) or checked["version"]
    backup_rel = "project/.backups/" + backup_dir.name
    _log(
        ctx,
        "info",
        "project market updated",
        actor=str(actor or ""),
        project_id=target_id,
        item_id=checked["id"],
        old_version=old_version or "",
        version=version,
        backup=backup_rel,
    )
    return {
        "ok": True,
        "action": "update",
        "item_id": checked["id"],
        "project_id": target_id,
        "name": checked["name"],
        "version": checked["version"],
        "previous_version": old_version,
        "installed": True,
        "installed_version": version,
        "local_version": version,
        "path": "project/" + target_id,
        "backup": backup_rel,
        "reload_required": True,
        "dependencies": dependencies,
        "message": (
            "已更新项目 " + target_id + "（" + str(old_version or "?") + " → " + str(version) + "）；"
            "运行数据（data/.h2/models/logs）已保留，旧版本代码备份于 " + backup_rel + "。"
            "如项目正在运行，请重启项目使新版本生效；未运行可忽略。"
        ),
    }


def update_item(ctx: Any, actor: Any, item_id: Any) -> dict[str, Any]:
    """# 按官网条目 id 更新已安装项目 / Update an installed project by catalog item id"""
    target = item_id.strip() if isinstance(item_id, str) else ""
    if not target or len(target) > 200:
        raise ProjectMarketError(400, H2_INVALID, "缺少有效的项目目录条目 id")
    base = base_url(ctx)
    data = _fetch_projects(ctx, base)
    match: dict[str, Any] | None = None
    for raw in data.get("items") or []:
        item = _project_item(raw)
        if item is not None and item["id"] == target:
            match = item
            break
    if match is None:
        raise ProjectMarketError(404, H2_NOT_FOUND, "官网未找到审批通过的项目条目：" + target)
    project_id = _validate_project_id(match["project_id"])
    return update_project(ctx, actor, project_id, item=match)


class ProjectMarketService:
    """
    # 项目市场服务（实例包装）/ Project market service (instance wrapper)

    零参构造，可经 ctx.module.load("sys/admin/project_market", class_name="ProjectMarketService",
    singleton=True) 单例加载；方法委托模块级函数，逻辑与状态均无实例缓存。
    Zero-arg constructible and loadable as a singleton via ctx.module.load(...); methods delegate to
    the module-level functions; no per-instance state or cache.
    """

    def base_url(self, ctx: Any) -> str:
        """# 解析官网 API 基地址。Resolve the website API base URL."""
        return base_url(ctx)

    def list_projects(self, ctx: Any) -> dict[str, Any]:
        """# 列出官网项目并合并本机状态。List website projects with local install state."""
        return list_projects(ctx)

    def refresh_projects(self, ctx: Any) -> dict[str, Any]:
        """# 刷新项目列表。Refresh the project list."""
        return refresh_projects(ctx)

    def readme_item(self, ctx: Any, item_id: Any) -> dict[str, Any]:
        """# 代理读取官网项目 README。Proxy-read a project README."""
        return readme_item(ctx, item_id)

    def install_project(
        self,
        ctx: Any,
        actor: Any,
        project_id: Any,
        *,
        item: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """# 安装指定 project_id 的项目。Install the project for project_id."""
        return install_project(ctx, actor, project_id, item=item)

    def install_item(self, ctx: Any, actor: Any, item_id: Any) -> dict[str, Any]:
        """# 按官网条目 id 安装项目。Install a project by catalog item id."""
        return install_item(ctx, actor, item_id)

    def update_project(
        self,
        ctx: Any,
        actor: Any,
        project_id: Any,
        *,
        item: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """# 更新已安装项目（保留运行数据、备份旧版）。Update an installed project safely."""
        return update_project(ctx, actor, project_id, item=item)

    def update_item(self, ctx: Any, actor: Any, item_id: Any) -> dict[str, Any]:
        """# 按官网条目 id 更新已安装项目。Update an installed project by catalog id."""
        return update_item(ctx, actor, item_id)


__all__: list[str] = [
    "DEFAULT_BASE_URL",
    "ENV_BASE_URL",
    "MAX_FILES",
    "MAX_README_BYTES",
    "MAX_TOTAL_BYTES",
    "MAX_ZIP_BYTES",
    "ProjectMarketError",
    "ProjectMarketService",
    "README_TIMEOUT",
    "RESERVED_PROJECT_IDS",
    "base_url",
    "install_item",
    "install_project",
    "installed_state",
    "is_newer_version",
    "list_projects",
    "readme_item",
    "refresh_projects",
    "update_item",
    "update_project",
]
