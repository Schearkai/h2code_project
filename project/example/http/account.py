"""
# 示例项目账户页 / Example account page

GET /account：example 自己的账户页（资料/改密）；资料与改密表单用 ui.form 预设 profile/password 生成，
壳复用 sys，账号/会话由 sys 认证模块提供。用户管理仍只在 sys 后台（system/admin）；本页在侧栏菜单
（order 900）与顶栏「账户」均可见。
GET /account: example's own account page (profile/password); forms rendered by ui.form presets
profile/password, shell reused from sys, accounts/sessions come from the sys auth module. User
management stays in sys (system/admin); shown in the sidebar menu (order 900) and the topbar.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "账户", "icon": "user", "order": 900}


def _profile_card(ui: Any, profile: dict[str, Any], user: str, role_label: str) -> str:
    """# 我的资料卡：信息框 + 资料表单槽。Own profile card: info box + form slot."""
    email = str(profile.get("email") or "")
    phone = str(profile.get("phone") or "")
    info = ui.kv(
        [
            ("用户名", ui.text(user, tag="span", mono=True)),
            ("权限", role_label),
            ("邮箱", email or "—"),
            ("手机号", phone or "—"),
        ]
    )
    return ui.card(
        info,
        title="我的资料",
        subtitle="用户名与权限不可自行修改；邮箱、手机号选填且可自行更新",
        form=ui.form("profile", {"email": email, "phone": phone}, "grid", card=False),
    )


def _password_card(ui: Any, user: str) -> str:
    """# 修改密码卡：表单槽。Change-own-password card with form slot."""
    return ui.card(
        form=ui.form("password", {}, "stack", card=False),
        title="修改密码",
        subtitle="当前登录：" + user + " · 账号在 sys 与接入项目间通用",
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成 example 账户页内容。Build the example account page content."""
    access = ctx.module.load_module("sys/admin/access")
    auth = ctx.module.load_module("sys/admin/auth")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    user = str(profile.get("username") or state.get("user") or "—")
    role = str(profile.get("role") or "user")
    role_label = str(profile.get("role_label") or auth.role_label(role))
    base = frame.sys_base(ctx, request)
    header = ui.page_header(
        "我的账户",
        subtitle="管理我的资料与密码；用户管理在 sys 后台（system / admin 可见）。",
        icon_name="user",
        actions=[
            ui.button("返回示例首页", variant="secondary", size="sm", icon_name="home", href="/")
        ],
    )
    warning = None
    if profile.get("default_password"):
        warning = ui.alert(
            "当前仍在使用默认密码 admin，请立即在下方「修改密码」中更换；修改后登录页提示会消失。",
            tone="warning",
        )
    note = ui.alert(
        "example 是独立项目（默认 50501），与 sys 共用 H2Code 账号体系；本页只管理本人资料与密码，"
        "用户管理请到 sys 后台的「账户」。",
        tone="info",
    )
    return ui.stack(
        header,
        warning,
        note,
        ui.grid(
            _profile_card(ui, profile, user, role_label),
            ui.stack(_password_card(ui, user), id="account-password"),
            columns=2,
        ),
        ui.script(f"{base}/static/js/pages/account.js"),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /account。Handle GET /account."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
