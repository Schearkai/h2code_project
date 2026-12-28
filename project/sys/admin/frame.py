"""
# 跨项目公共地址与导航辅助 / Shared URL and navigation helpers

计算 sys 公共资源/登录地址（sys_base）：sys 自身用同源相对路径，其他项目用 sys 服务器在共享 temp
中登记的实际 URL（含端口 0 分配后的真实端口；回环/通配主机改写为当前请求主机名）；支持
settings.ui.sys_base 覆盖。另提供当前 URL、登录/退出/账户地址、安全 next 校验、品牌标题与本地资产探测。
Computes the shared sys base: same-origin relative paths for sys itself, otherwise the actual sys
server URL registered in shared temp (incl. OS-assigned ports; loopback/wildcard host rewritten to
the current request host). Supports the settings.ui.sys_base override. Also provides current URL,
login/logout/account URLs, safe next validation, brand title and local asset detection.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit, urlunsplit

DEFAULT_TITLE = "H2Code 系统后台"
DEFAULT_SYS_BASE = "http://127.0.0.1:5888"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "::", "::1"}
_RAW_BAD_RE = re.compile(r"[\x00-\x20\x7f-\x9f]")
_DECODED_BAD_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def project_id(ctx: Any) -> str:
    """# 当前项目 ID。Current project id."""
    value = getattr(ctx, "project_id", None)
    if isinstance(value, str) and value:
        return value
    config = getattr(ctx, "config", None)
    config_id = getattr(config, "id", None)
    return str(config_id or "")


def _fallback_base(ctx: Any) -> str:
    """# sys 未启动时的兜底公共地址（sys.py 默认端口，不再读 config；内部）。Fallback base URL."""
    return DEFAULT_SYS_BASE


def _request_hostname(request: Any) -> str:
    """# 当前请求 Host 的主机名（不含端口）（内部）。Request host name without port."""
    raw = str(getattr(request, "headers", {}).get("host", "") or "").strip()
    if not raw:
        return ""
    if raw.startswith("["):
        return raw[1:].split("]", 1)[0]
    return raw.rsplit(":", 1)[0]


def _rewrite_host(url: str, request: Any) -> str:
    """# 回环/通配主机改写为当前请求主机名（内部）。Rewrite loopback/wildcard host."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    request_host = _request_hostname(request)
    if request_host and host in LOOPBACK_HOSTS:
        netloc = request_host
        if parts.port:
            netloc = f"{request_host}:{parts.port}"
        return urlunsplit((parts.scheme or "http", netloc, "", "", ""))
    return urlunsplit((parts.scheme or "http", parts.netloc, "", "", ""))


def sys_base(ctx: Any, request: Any) -> str:
    """
    # sys 公共地址（sys 自身为空串） / Shared sys base (empty string for sys itself)

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    ```

    ## Returns
    ```
    str: # 无尾斜杠的基地址；sys 自身为 ""。Base URL without trailing slash; "" for sys.
    ```
    """
    if project_id(ctx) == "sys":
        return ""
    settings = getattr(ctx, "settings", None)
    ui = settings.get("ui") if isinstance(settings, dict) else None
    override = ui.get("sys_base") if isinstance(ui, dict) else None
    if isinstance(override, str) and override.strip():
        return override.strip().rstrip("/")
    url = ""
    try:
        raw = ctx.temp.get(["sys", "servers", "admin", "url"], "")
        if isinstance(raw, str):
            url = raw
    except Exception:  # noqa: BLE001 - shared state may be unavailable
        url = ""
    if not url:
        url = _fallback_base(ctx)
    return _rewrite_host(url, request).rstrip("/")


def local_auth(ctx: Any) -> bool:
    """# 当前项目是否启用本地登录/退出/账户页（settings.ui.local_auth；sys 恒为 False）。Local auth."""
    if project_id(ctx) == "sys":
        return False
    settings = getattr(ctx, "settings", None)
    ui = settings.get("ui") if isinstance(settings, dict) else None
    return isinstance(ui, dict) and ui.get("local_auth") is True


def asset(ctx: Any, request: Any, path: str) -> str:
    """# sys 共享静态资源 URL。Shared static asset URL."""
    base = sys_base(ctx, request)
    suffix = path if path.startswith("/") else "/" + path
    return base + suffix


def home_url(ctx: Any, request: Any) -> str:
    """# 站点首页 URL（本地登录项目为项目自身 /，否则为 sys 首页）。Site home URL."""
    if local_auth(ctx):
        return "/"
    base = sys_base(ctx, request)
    return base + "/" if base else "/"


def account_url(ctx: Any, request: Any) -> str:
    """# 账户页 URL（local_auth 项目用自身 /account，否则统一走 sys）。Account URL."""
    if local_auth(ctx):
        return "/account"
    base = sys_base(ctx, request)
    return base + "/account" if base else "/account"


def current_url(ctx: Any, request: Any) -> str:
    """
    # 当前页面完整 URL / Current page absolute URL

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    ```

    ## Returns
    ```
    str: # http://host/path?query（无 Host 时用相对路径）。Absolute URL or relative path.
    ```
    """
    target = str(getattr(request, "raw_target", "") or getattr(request, "path", "/"))
    if not target.startswith("/"):
        target = "/" + target
    host = str(getattr(request, "headers", {}).get("host", "") or "").strip()
    if not host:
        return target
    return f"http://{host}{target}"


def current_path(request: Any) -> str:
    """# 当前请求的站内相对路径（path + query，不含 Host）。Current relative request path."""
    target = str(getattr(request, "raw_target", "") or getattr(request, "path", "/") or "/")
    if not target.startswith("/"):
        target = "/" + target
    return target


def login_url(ctx: Any, request: Any, target: str | None = None) -> str:
    """# 登录页 URL（next 仅站内相对路径；local_auth 用项目自身 /login）。Login URL."""
    base = "" if local_auth(ctx) else sys_base(ctx, request)
    page = base + "/login" if base else "/login"
    candidate = target if target is not None else current_path(request)
    destination = safe_next(candidate, request, default="/")
    return page + "?next=" + quote(destination, safe="")


def logout_url(ctx: Any, request: Any) -> str:
    """# 退出页 URL（不再携带 next；local_auth 项目用项目自身 /logout）。Logout URL."""
    base = "" if local_auth(ctx) else sys_base(ctx, request)
    return base + "/logout" if base else "/logout"


def safe_next(raw: Any, request: Any = None, *, default: str = "/") -> str:
    """
    # 校验登录/退出后的回跳地址 / Validate post-login redirect target

    只接受站内相对路径：以单个 / 开头，拒绝 //、反斜杠、空白与 C0/C1 控制字符（含解码后），
    拒绝任何绝对 URL（包括同 Host 或其它端口）；否则返回 default。
    Accepts only same-site relative paths starting with a single slash; rejects protocol-relative
    paths, backslashes, whitespace/control characters (raw or percent-decoded) and all absolute
    URLs (including same-host or other ports); otherwise returns default.

    ## Args
    ```
    raw (Any): # 待校验的 next 值。Raw next value.
    request (Any): # 兼容旧调用签名，不参与判断。Kept for compatibility; unused.
    default (str): # 不合法时的回退。Fallback when rejected.

    ## Returns
    ```
    str: # 安全目标或 default。Safe target or default.
    ```
    """
    del request
    if not isinstance(raw, str):
        return default
    value = raw
    if not value or not value.startswith("/") or value.startswith("//"):
        return default
    if _RAW_BAD_RE.search(value):
        return default
    candidates = [value]
    decoded = value
    for _ in range(2):
        decoded = unquote(decoded)
        candidates.append(decoded)
    for index, candidate in enumerate(candidates):
        bad = _RAW_BAD_RE if index == 0 else _DECODED_BAD_RE
        if bad.search(candidate) or "\\" in candidate:
            return default
        if not candidate.startswith("/") or candidate.startswith("//"):
            return default
        try:
            parts = urlsplit(candidate)
        except ValueError:
            return default
        if parts.scheme or parts.netloc:
            return default
    return value


def title(ctx: Any) -> str:
    """# 站点品牌标题（默认 H2Code 系统后台，可 settings.ui.title 覆盖）。Brand title."""
    settings = getattr(ctx, "settings", None)
    ui = settings.get("ui") if isinstance(settings, dict) else None
    custom = ui.get("title") if isinstance(ui, dict) else None
    if isinstance(custom, str) and custom.strip():
        return custom.strip()
    return DEFAULT_TITLE


def local_asset(ctx: Any, relative: str) -> bool:
    """# 当前项目是否存在本地静态资源（http/static/<relative>）。Whether local asset exists."""
    try:
        root = Path(ctx.paths.project_dir) / "http" / "static"
        return (root / relative).is_file()
    except OSError, AttributeError:
        return False


def shared_icon_dir() -> Path:
    """# sys 共享图标目录。Shared icon directory."""
    return Path(__file__).resolve().parent.parent / "http" / "static" / "icons"
