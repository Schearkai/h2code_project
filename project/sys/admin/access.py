"""
# 共享会话访问与鉴权 / Shared session access and authorization

sys 与其他项目共用的会话/鉴权辅助：读取 h2sid Cookie、校验 sys 会话（共享 temp）、判断是否
需要初始化、页面守卫与 API 守卫（错误语义与现有 /api/* 一致：H2-7102/H2-7105）。不新增认证协议，
不修改 auth.py 的存储路径与 TTL。
Session/auth helpers shared by sys and other projects: read the h2sid cookie, validate the sys
session (shared temp), detect first-run setup, and provide page/API guards (same H2-7102/H2-7105
semantics as existing APIs). No new auth protocol; auth.py storage paths and TTL stay unchanged.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

AUTH_REF = "sys/admin/auth"


def auth_module(ctx: Any) -> Any:
    """# 加载认证模块（按内容指纹热加载）。Load the auth module by content fingerprint."""
    return ctx.module.load_module(AUTH_REF)


def cookie_token(request: Any, auth: Any | None = None) -> str | None:
    """# 读取会话 cookie 值。Read the session cookie value."""
    name = getattr(auth, "COOKIE_NAME", "h2sid") if auth is not None else "h2sid"
    cookies = getattr(request, "cookies", None)
    if not isinstance(cookies, dict):
        return None
    value = cookies.get(name)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def page_state(ctx: Any, request: Any) -> dict[str, Any]:
    """
    # 当前页面会话状态 / Current page session state

    ## Args
    ```
    ctx (Any): # 项目上下文（共享 data/temp）。Project context (shared data/temp).
    request (Any): # 当前请求。Current request.
    ```

    ## Returns
    ```
    dict[str, Any]: # {needs_setup, user, reason}；user 未登录为 None。Session state.
    ```
    """
    auth = auth_module(ctx)
    token = cookie_token(request, auth)
    user: str | None = None
    reason = "missing"
    if token:
        user, reason = auth.session_state(ctx, token)
    profile: dict[str, Any] | None = None
    if user is not None:
        profile = auth.get_user(ctx, user)
        if profile is None:
            if token:
                auth.delete_session(ctx, token)
            user = None
            reason = "missing"
    return {
        "needs_setup": bool(auth.needs_setup(ctx)),
        "user": user,
        "role": profile["role"] if profile else None,
        "profile": profile,
        "default_login": bool(auth.default_login_active(ctx)),
        "reason": reason,
    }


def current_user(ctx: Any, request: Any) -> str | None:
    """# 当前登录用户（未登录 None）。Current signed-in user (None when signed out)."""
    return page_state(ctx, request)["user"]


def current_profile(ctx: Any, request: Any) -> dict[str, Any] | None:
    """# 当前登录用户的公开资料（含 role/email/phone）。Current signed-in public profile."""
    return page_state(ctx, request)["profile"]


def landing_path(ctx: Any, request: Any, role: str | None) -> str:
    """# 当前角色登录后的落地地址（本项目的可访问菜单页；否则账户页）。Landing URL for a role."""
    pages_mod = ctx.module.load_module("sys/admin/pages")
    path = pages_mod.first_accessible(ctx, role)
    if path:
        return path
    frame = ctx.module.load_module("sys/admin/frame")
    return frame.account_url(ctx, request)


def can_access_path(ctx: Any, path: Any, role: str | None) -> bool:
    """# 当前角色能否访问本项目某个 URL。Whether role may access a local project URL."""
    pages_mod = ctx.module.load_module("sys/admin/pages")
    return pages_mod.can_access_path(ctx, path, role)


def require_api(ctx: Any, request: Any) -> tuple[str, str]:
    """
    # API 守卫：要求登录（H2-7102/H2-7105） / API guard requiring a session

    其他项目的 API handler 可复用：返回 (user, token)，未登录/过期抛 H2Error，与 sys API 一致。
    Other projects' API handlers can reuse this: returns (user, token) or raises H2Error exactly
    like the sys APIs.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    ```

    ## Returns
    ```
    tuple[str, str]: # (用户名, 会话 token)。(username, session token).

    ## Raises
    ```
    H2Error: # H2-7102 未登录；H2-7105 会话过期。H2-7102 when missing; H2-7105 when expired.
    ```
    """
    auth = auth_module(ctx)
    token = cookie_token(request, auth)
    if not token:
        raise H2Error(
            "H2-7102",
            "Authentication required",
            context={"reason": "no session cookie", "cookie": auth.COOKIE_NAME},
        )
    user, reason = auth.session_state(ctx, token)
    if user is None:
        if reason == "expired":
            raise H2Error(
                "H2-7105",
                "Session expired",
                context={"reason": "session expired", "session_reason": "expired"},
            )
        raise H2Error(
            "H2-7102",
            "Authentication required",
            context={
                "reason": "session missing (signed out or runtime restarted)",
                "session_reason": str(reason),
            },
        )
    return user, token


def clear_session_cookie(response: Any, auth: Any) -> None:
    """# 清除会话 Cookie（退出/无效会话）。Clear the session cookie (logout/invalid)."""
    response.set_cookie(
        auth.COOKIE_NAME,
        "",
        max_age=0,
        path="/",
        http_only=True,
        same_site="Lax",
    )
