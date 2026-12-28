"""
# 登录页面 / Login page

GET /login：同壳（左菜单 + 右内容），menu:false 不进菜单；默认管理员 admin/admin 在首次运行时自动
创建，不再提供初始化表单；表单通过现有 /api/state 与 /api/login 控制；成功后按角色回到安全 next
或第一个可访问页面。默认密码未修改时在登录页提示。
GET /login: same shell (left menu + right content), menu:false so it stays out of the menu. The
default admin admin/admin is auto-seeded on first run, so there is no setup form; the form uses the
existing /api/state and /api/login APIs and, after sign-in, returns to a safe next target or the
first accessible page for the role. A hint is shown while the default password is unchanged.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "登录", "icon": "login", "menu": False}


def _content(ctx: Any, request: Any) -> str:
    """# 生成登录表单内容。Build the login form content."""
    access = ctx.module.load_module("sys/admin/access")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    next_raw = request.query.get("next") if isinstance(request.query, dict) else None
    target = frame.safe_next(next_raw, request, default="/")
    brand = frame.title(ctx)
    hint = None
    if state.get("default_login"):
        hint = ui.alert(
            "首次使用默认账号 admin / admin；登录后请到「账户」修改密码。默认密码修改后此提示会消失。",
            tone="warning",
        )
    return ui.auth_frame(
        "登录",
        "使用账号密码登录。账号在 sys 与所有接入项目间通用；不同权限可访问的页面不同。",
        brand_name=brand,
        hint=hint,
        form=ui.form("login", data={"data-next": target}, actions_class=""),
        scripts=ui.script("/static/js/pages/login.js"),
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /login。Handle GET /login."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content, auth=False)
