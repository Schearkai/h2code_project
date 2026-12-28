"""
# 写操作请求守卫 / Mutation request guard

对新增的破坏性写接口（文件管理、DataManager mutate）校验 Content-Type 必须为 application/json，
并在存在 Origin / Sec-Fetch-Site 时要求与 Host 同源（含端口）。浏览器跨站/跨端口页面的简单
POST（text/plain 等）会在 Content-Type 校验处被拒；跨源 JSON 请求会触发 CORS 预检而失败。
未带 Origin 的本地命令行/测试请求（Content-Type: application/json）仍允许。不替代独立 CSRF token，
也不覆盖既有历史 POST API。返回 (HTTP 状态, 错误码, 英文短消息) 或 None。
Guards new destructive write endpoints (file manager, DataManager mutate): Content-Type must be
application/json, and a present Origin / Sec-Fetch-Site must match Host (including port). Simple
cross-site/cross-port browser POSTs (text/plain etc.) fail the Content-Type check; cross-origin JSON
requests would require a CORS preflight that the server does not grant. Local CLI/test requests
without Origin but with JSON Content-Type remain allowed. This is not a full CSRF token and does not
retrofit the older POST APIs. Returns (HTTP status, error code, English short message) or None.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from h2code.server import Response

JSON_MEDIA_TYPE = "application/json"
SAFE_FETCH_SITES = frozenset({"same-origin", "none"})
H2_INVALID = "H2-7003"
H2_FORBIDDEN = "H2-7108"
MSG_JSON_ONLY = "Content-Type must be application/json"
MSG_CROSS_ORIGIN = "Cross-origin request rejected"


def check_same_origin(request: Any) -> tuple[int, str, str] | None:
    """
    # 仅校验同源（不限制 Content-Type；供表单 POST 如 /logout 使用）。Same-origin check only.

    存在 Origin 时必须与 Host 完全一致（拒绝 null）；存在 Sec-Fetch-Site 时仅允许
    same-origin/none；无 Origin 的本地/CLI 请求允许。不校验 JSON，不用于其它写接口。
    A present Origin must match Host (null rejected); Sec-Fetch-Site must be same-origin/none;
    no-Origin local/CLI requests are allowed. JSON is not required; not a general mutation guard.
    """
    method = str(getattr(request, "method", "")).upper()
    if method in {"GET", "HEAD", "OPTIONS"}:
        return None
    origin = str(request.header("origin", "") or "").strip()
    host = str(request.header("host", "") or "").strip()
    if origin:
        if origin.lower() == "null":
            return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
        try:
            origin_host = urlsplit(origin).netloc
        except ValueError:
            return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
        if not origin_host or not host or origin_host.lower() != host.lower():
            return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
    site = str(request.header("sec-fetch-site", "") or "").strip().lower()
    if site and site not in SAFE_FETCH_SITES:
        return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
    return None


def check_legacy_mutation(request: Any) -> tuple[int, str, str] | None:
    """
    # 校验历史 POST API 的同源与 JSON 约束 / Validate legacy POST APIs against CSRF.

    历史 POST（login/logout/setup/users/account/projects reload）同样必须拒绝跨源/跨端口请求：
    存在 Origin 时必须与 Host 完全一致（拒绝 null）；存在 Sec-Fetch-Site 时仅允许 same-origin/none；
    带请求体或 Content-Type 时必须为 application/json（阻止 text/plain / 表单 CSRF）。
    无 Origin 且无体的本地调用（如 logout）与无 Origin 的 JSON CLI/测试请求仍允许。
    Legacy POSTs must reject cross-origin/cross-port requests; JSON is required whenever a body or
    content type is present; bodyless no-Origin logout remains allowed.
    """
    rejected = check_same_origin(request)
    if rejected:
        return rejected
    raw_type = str(request.header("content-type", "") or "")
    media_type = raw_type.split(";", 1)[0].strip().lower()
    length = str(request.header("content-length", "") or "").strip()
    has_body = (length not in {"", "0"}) or bool(media_type)
    if has_body and media_type != JSON_MEDIA_TYPE:
        return (400, H2_INVALID, MSG_JSON_ONLY)
    return None


def check_mutation(request: Any) -> tuple[int, str, str] | None:
    """
    # 校验写请求的 Content-Type 与同源信息 / Validate a mutation request's content type and origin

    ## Args
    ```
    request (Any): # 当前请求（需要 header() 方法）。Current request (needs header()).
    ```

    ## Returns
    ```
    (tuple[int, str, str] | None): # 拒绝时 (status, code, message)，否则 None。Rejection tuple or None.
    ```
    """
    raw_type = str(request.header("content-type", "") or "")
    media_type = raw_type.split(";", 1)[0].strip().lower()
    if media_type != JSON_MEDIA_TYPE:
        return (400, H2_INVALID, MSG_JSON_ONLY)
    origin = str(request.header("origin", "") or "").strip()
    host = str(request.header("host", "") or "").strip()
    if origin:
        try:
            origin_host = urlsplit(origin).netloc
        except ValueError:
            return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
        if not host or origin_host.lower() != host.lower():
            return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
    site = str(request.header("sec-fetch-site", "") or "").strip().lower()
    if site and site not in SAFE_FETCH_SITES:
        return (403, H2_FORBIDDEN, MSG_CROSS_ORIGIN)
    return None


def rejection_response(rejected: tuple[int, str, str]) -> Any:
    """# 将守卫拒绝结果转为 JSON Response（handler 直接返回，避免被 router 包成 H2-7005）。Build rejection."""
    status, code, message = rejected
    return Response.json(
        {"ok": False, "code": code, "message": message},
        status=status,
        headers={"cache-control": "no-store"},
    )
