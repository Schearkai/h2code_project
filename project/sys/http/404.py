"""
# 404 页面 / 404 page

页面路由未命中时由核心 HTTP 运行时调用（<root>/404.py 约定）：GET/HEAD 返回共享壳内 404 结果页
（HTTP 404，no-store，含请求路径、H2-7004、返回可用页面/去登录/我的账户）；直接访问 /404 也由本页
处理。未登录与已登录都渲染同一壳（菜单按角色过滤）；/api/* 与 /static/* 的 404 仍为 JSON。
Called by the core HTTP runtime on a missing page route (<root>/404.py convention): GET/HEAD returns
the shared-shell 404 result page (HTTP 404, no-store, requested path, H2-7004, landing/login/account
actions); direct GET /404 is served here too. Signed-in and signed-out visitors both get the shell
(menu filtered by role); /api/* and /static/* 404s stay JSON.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error
from h2code.server import Response

PAGE = {"name": "页面不存在", "icon": "search", "menu": False}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 404 结果页内容。Build the 404 result page content."""
    access = ctx.module.load_module("sys/admin/access")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    path = str(getattr(request, "path", "/") or "/")
    pages = ctx.module.load_module("sys/admin/pages")
    secondary: list[Any] = []
    logout_primary = False
    if state.get("user"):
        role = state.get("role")
        primary = access.landing_path(ctx, request, role)
        if pages.can_access_path(ctx, primary, role):
            primary_label = "返回可用页面"
            secondary.append(
                ui.button(
                    "我的账户",
                    variant="secondary",
                    icon_name="user",
                    href=frame.account_url(ctx, request),
                )
            )
            hint = "或从左侧菜单重新进入。"
        else:
            primary = frame.logout_url(ctx, request)
            primary_label = "切换账号"
            logout_primary = True
            hint = "当前账号在 sys 后台没有可访问页面，请切换账号。"
    else:
        primary = frame.login_url(ctx, request, target="/")
        primary_label = "去登录"
        hint = "或登录后再从菜单进入。"
    if logout_primary:
        primary_action: Any = ui.form_button(primary_label, primary, icon_name="home")
    else:
        primary_action = ui.button(primary_label, icon_name="home", href=primary)
    return ui.stack(
        ui.page_header(
            "页面不存在",
            subtitle="你访问的地址不存在，或页面已被移动/移除。",
            icon_name="search",
        ),
        ui.result(
            tone="danger",
            icon_name="search",
            title="404 · 页面不存在",
            description=[
                "没有找到页面 ",
                ui.code(path),
                "。请检查地址是否拼写正确，",
                hint,
            ],
            code="H2-7004",
            actions=[primary_action, *secondary],
        ),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 404 页面（直接 /404 或核心未命中路由调用）。Render the 404 page."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    ui = ctx.module.load_module("sys/admin/ui")
    body = _content(ctx, request)
    head = ctx.module.load_module("sys/admin/head").render(ctx, request, page=PAGE)
    menu = ctx.module.load_module("sys/admin/menu").render(ctx, request, page=PAGE)
    tail = ctx.module.load_module("sys/admin/tail").render(ctx, request, page=PAGE)
    return Response.html(
        head + menu + ui.page_body(body) + tail,
        status=404,
        headers={"cache-control": "no-store"},
    )
