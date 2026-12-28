"""
# 页面组合与鉴权 / Page composition and auth guard

Page.render 统一完成：页面守卫（未初始化/未登录 → 302 sys 登录，带安全 next；登录页已登录 →
302 目标）、内容生成（页面文件提供字符串或回调）、Head + Menu + Tail 拼接与 Response.html。
模型：所有页面文件只负责自己的 PAGE 与内容；壳/鉴权/公共资源由 sys 提供，其他项目可直接复用。
Page.render performs the page guard (setup/sign-in redirect to sys login with safe next; signed-in
login page redirect), content generation (string or callback from the page file), Head + Menu +
Tail composition and Response.html. Page files own PAGE and content; shell/auth/assets are shared.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from h2code.server import Response

NO_STORE = {"cache-control": "no-store"}


def _redirect(location: str) -> Response:
    """# 302 重定向（不缓存）（内部）。302 redirect without caching (internal)."""
    return Response(status=302, headers={"location": location, "cache-control": "no-store"})


def _forbidden_body(
    ctx: Any,
    info: Any,
    trail: tuple[Any, ...],
    profile: dict[str, Any],
    landing: str,
    logout: str,
    *,
    show_landing: bool = True,
) -> str:
    """# 403 内容：壳内无权限提示 + 返回可用页面（无可用页面时只给切换账号）。403 page body."""
    ui = ctx.module.load_module("sys/admin/ui")
    pages_mod = ctx.module.load_module("sys/admin/pages")
    required = pages_mod.effective_roles(trail)
    required_text = "、".join(pages_mod.ROLE_LABELS.get(role, role) for role in required)
    role = str(profile.get("role") or "user")
    role_text = pages_mod.ROLE_LABELS.get(role, role)
    no_access = "当前账号在 sys 后台没有可访问页面，请切换账号。" if not show_landing else ""
    landing_action = (
        f'<a class="btn btn-primary" href="{ui.esc(landing)}">{ui.icon("home")}返回可用页面</a>'
        if show_landing
        else ""
    )
    return (
        ui.page_header(
            "无权限访问",
            subtitle="当前账号没有访问该页面的权限。"
            if show_landing
            else "当前账号没有可访问的后台页面。",
            icon_name="lock",
        )
        + '<div class="result result-danger">'
        '<span class="result-icon">' + ui.icon("lock") + "</span>"
        '<div class="result-title">403 · 无权限</div>'
        f'<div class="result-desc">页面「{ui.esc(info.name)}」仅允许：{ui.esc(required_text)}；'
        f"当前登录账号权限为：{ui.esc(role_text)}（{ui.esc(str(profile.get('username') or ''))}）。"
        f"{no_access}</div>"
        '<div class="result-code">H2-7108</div>'
        '<div class="result-actions">'
        + landing_action
        + ui.form_button("切换账号", logout, variant="secondary", icon_name="logout")
        + "</div></div>"
    )


def render(
    ctx: Any,
    request: Any,
    page: Any,
    content: str | Callable[[Any, Any], str],
    *,
    auth: bool = True,
) -> Response:
    """
    # 渲染完整页面 / Render a complete page

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    page (Any): # 页面 PAGE 元数据 dict。Page PAGE metadata dict.
    content (str | Callable[[Any, Any], str]): # 内容 HTML 或回调 content(ctx, request)。
        # Content HTML or content(ctx, request) callback.
    auth (bool): # 是否需要登录（login 页为 False）。Whether sign-in is required.

    ## Returns
    ```
    Response: # HTML 响应或 302 重定向。HTML response or 302 redirect.
    ```
    """
    access = ctx.module.load_module("sys/admin/access")
    frame = ctx.module.load_module("sys/admin/frame")
    pages_mod = ctx.module.load_module("sys/admin/pages")
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    role = profile.get("role")
    if auth:
        if state["needs_setup"] or state["user"] is None:
            return _redirect(frame.login_url(ctx, request))
        scan = pages_mod.scan(ctx, warn=False)
        info = pages_mod.resolve(ctx, request.path, page, warn=False)
        trail = scan.trails.get(info.key, (info,))
        if not pages_mod.can_access(trail, role):
            landing = access.landing_path(ctx, request, role)
            logout = frame.logout_url(ctx, request)
            body = _forbidden_body(
                ctx,
                info,
                trail,
                profile,
                landing,
                logout,
                show_landing=bool(
                    landing
                    and landing != request.path
                    and pages_mod.can_access_path(ctx, landing, role)
                ),
            )
            head = ctx.module.load_module("sys/admin/head").render(ctx, request, page=page)
            menu = ctx.module.load_module("sys/admin/menu").render(ctx, request, page=page)
            tail = ctx.module.load_module("sys/admin/tail").render(ctx, request, page=page)
            return Response.html(
                head + menu + '<div class="page">' + body + "</div>" + tail,
                status=403,
                headers=NO_STORE,
            )
    else:
        next_raw = request.query.get("next") if isinstance(request.query, dict) else None
        target = frame.safe_next(next_raw, request, default="/")
        if state["user"] is not None:
            if target == "/" or target.startswith("/"):
                if not pages_mod.can_access_path(ctx, target, role):
                    target = access.landing_path(ctx, request, role)
            return _redirect(target)
    body = content(ctx, request) if callable(content) else str(content)
    head = ctx.module.load_module("sys/admin/head").render(ctx, request, page=page)
    menu = ctx.module.load_module("sys/admin/menu").render(ctx, request, page=page)
    tail = ctx.module.load_module("sys/admin/tail").render(ctx, request, page=page)
    return Response.html(
        head + menu + '<div class="page">' + body + "</div>" + tail, headers=NO_STORE
    )
