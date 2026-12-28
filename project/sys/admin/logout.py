"""# 退出登录流程 / Logout flow

GET /logout 只返回确认页，不改变会话；POST /logout（表单）与 POST /api/logout 才删除会话并清 Cookie。
POST 成功后 302 回站点根路径 `/`（未登录时由各项目根页自行转登录）；不依赖 JS、不再传播 next；POST 只接受同源请求。

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import html
from typing import Any

from h2code.error import H2Error
from h2code.server import Response

NO_STORE = {"cache-control": "no-store"}
TITLE = "退出登录"
BACK_LABEL = "返回"


def _page(back_href: str) -> str:
    """# 退出确认页 HTML。Logout confirmation page HTML."""
    back = html.escape(back_href or "/", quote=True)
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<meta name=\"robots\" content=\"noindex\">"
        f"<title>{TITLE} · H2Code</title><style>"
        "*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;"
        "padding:24px;background:#f4f2ee;color:#1d1c1a;font-family:-apple-system,"
        "BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB',"
        "'Microsoft YaHei',sans-serif}"
        ".card{width:min(460px,100%);background:#fffdf9;border:1px solid #d9d4cb;"
        "border-radius:18px;"
        "padding:34px 32px;box-shadow:0 18px 50px rgba(29,28,26,.08)}"
        ".brand{display:flex;align-items:center;gap:10px;font-weight:700;letter-spacing:-.01em;"
        "font-size:18px;margin-bottom:22px}.mark{display:grid;place-items:center;width:32px;"
        "height:32px;border-radius:9px;background:#1d1c1a;color:#fff;font-size:14px}"
        "h1{font-size:24px;letter-spacing:-.02em;margin:0 0 10px}"
        "p{color:#6a665f;line-height:1.7;font-size:14px;margin:0 0 24px}"
        ".actions{display:flex;gap:10px;flex-wrap:wrap}"
        "button,a.btn{display:inline-flex;align-items:center;justify-content:center;"
        "min-height:40px;padding:9px 18px;border-radius:10px;border:1px solid transparent;"
        "font:inherit;font-size:14px;font-weight:600;text-decoration:none;cursor:pointer}"
        "button{background:#1d1c1a;color:#fff}button:hover{background:#3a3733}"
        "a.btn{background:#fff;border-color:#d9d4cb;color:#1d1c1a}a.btn:hover{background:#f4f2ee}"
        "</style></head><body><main class=\"card\">"
        "<div class=\"brand\"><span class=\"mark\">H2</span><span>H2Code</span></div>"
        "<h1>确认退出登录？</h1>"
        "<p>退出后当前会话立即失效，需要重新输入账号密码才能进入后台。</p>"
        "<form method=\"post\" action=\"/logout\" class=\"actions\">"
        "<button type=\"submit\">退出登录</button>"
        f"<a class=\"btn\" href=\"{back}\">{BACK_LABEL}</a>"
        "</form></main></body></html>"
    )


def _redirect(location: str) -> Response:
    """# 无存储 302。No-store redirect."""
    return Response(status=302, headers={"location": location, **NO_STORE})


def handle(ctx: Any, request: Any, *, back_href: str = "/") -> Response:
    """# 处理 GET/HEAD/POST /logout；GET 仅确认页，POST 才退出。Handle logout flow."""
    method = str(getattr(request, "method", "GET")).upper()
    if method not in {"GET", "HEAD", "POST"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": method})
    access = ctx.module.load_module("sys/admin/access")
    auth = access.auth_module(ctx)
    state = access.page_state(ctx, request)
    if method in {"GET", "HEAD"}:
        if state.get("needs_setup") or state.get("user") is None:
            return _redirect("/login")
        return Response.html(_page(back_href), status=200, headers=dict(NO_STORE))
    webguard = ctx.module.load_module("sys/admin/webguard")
    rejected = webguard.check_same_origin(request)
    if rejected:
        return webguard.rejection_response(rejected)
    token = access.cookie_token(request, auth)
    if token:
        auth.delete_session(ctx, token)
        ctx.log.info(
            "admin logout", user=state.get("user"), client=getattr(request, "client", None)
        )
    response = _redirect("/")
    access.clear_session_cookie(response, auth)
    return response
