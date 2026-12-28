"""
# 示例项目登录页 / Example login page

GET /login：example 自己的登录页（不跳 sys 登录）；使用 H2Code 账号登录，成功后回到安全 next 或
example 首页。表单由 ui.form("login", ...) 生成（data-auth-form / auth-error 等契约），走 example 的
/api/login、/api/state 与公共 login.js；账号/会话由 sys 认证模块提供（同一主机不同端口单点登录）。
menu:false 不进菜单。
GET /login: the example's own login page (no redirect to sys login); sign in with an H2Code account
and return to a safe next target or the example home. The form is rendered by ui.form("login", ...)
(data-auth-form / auth-error contract) and uses example's /api/login, /api/state and the shared
login.js; accounts/sessions come from the sys auth module (SSO on the same host). menu:false
keeps it out of the menu.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "登录", "icon": "login", "menu": False}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 example 登录表单内容。Build the example login form content."""
    access = ctx.module.load_module("sys/admin/access")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    next_raw = request.query.get("next") if isinstance(request.query, dict) else None
    target = frame.safe_next(next_raw, request, default="/")
    brand = frame.title(ctx)
    base = frame.sys_base(ctx, request)
    hint = None
    if state.get("default_login"):
        hint = ui.alert(
            "当前仍在使用默认账号 admin / admin；登录后请到「账户」修改密码。"
            "默认密码修改后此提示会消失。",
            tone="warning",
        )
    return ui.auth_frame(
        "登录示例",
        "登录 H2Code 示例应用。账号与 sys 共用，同一主机单点登录；"
        "登录后可访问 UI 组件、K 线演示与三级菜单示例。",
        brand_name=brand,
        hint=hint,
        form=ui.form("login", data={"data-next": target}, actions_class=""),
        scripts=ui.script(f"{base}/static/js/pages/login.js"),
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /login。Handle GET /login."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content, auth=False)
