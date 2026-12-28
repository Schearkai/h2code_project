"""
# 账户页面 / Account page

GET /account：所有项目共用的账户页。所有人可见“我的资料”（用户名/权限/邮箱/手机号；邮箱手机号可改）
与“修改密码”（旧密码验证，轮换当前会话）；system/admin 额外可见用户管理：添加用户、用户列表
（重置密码/删除）、重置密码表单与删除确认框。权限规则由服务端 /api/users/* 强制（前端显隐仅体验）：
系统管理员最多 5 个（含内置 admin）；仅 admin 可创建/删除 system 用户，其余 system 用户与 admin
同权但不能删除内置 admin；system 可管理其他非 system 用户（不能删自己），admin 仅可管理
developer/user；developer/user 只看到自己的资料与改密。
GET /account: shared account page for all projects. Everyone sees own profile
(username/role/email/phone; email/phone editable) and change-password (old password, session
rotation). system/admin additionally see user management: add user, user list (reset
password/delete), reset-password form and a delete confirm dialog. Rules are enforced server-side
by /api/users/*: at most five system users including the built-in admin; only the built-in admin
may create/delete system users; other system users share admin privileges but cannot delete the
built-in admin; system may manage other non-system users (not self); admin only developer/user;
developer/user only see their own profile and password form.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "账户", "icon": "user", "order": 900, "roles": ["system", "admin"]}

_ROLE_DESCRIPTIONS = {
    "system": "系统管理员：最多 5 位（含内置 admin），最高权限，管理用户与系统页面",
    "admin": "管理员：管理 developer/user 与系统页面",
    "developer": "开发者：sys 后台无访问权限；可使用 example 示例项目",
    "user": "用户：sys 后台无访问权限；可使用 example 示例项目",
}


def _role_badge(ui: Any, role: str, label: str) -> Any:
    """# 角色徽章（保留 role-* 配色 class）。Role badge with role-* colour classes."""
    safe_role = role if role in {"system", "admin", "developer", "user"} else "user"
    return ui.badge(label, class_name=f"role-badge role-{safe_role}")


def _profile_card(ui: Any, profile: dict[str, Any], user: str, role: str, role_label: str) -> str:
    """# 我的资料卡：信息框 + 资料表单槽。Own profile card: info box + form slot."""
    email = str(profile.get("email") or "")
    phone = str(profile.get("phone") or "")
    role_value: list[Any] = [_role_badge(ui, role, role_label)]
    description = _ROLE_DESCRIPTIONS.get(role, "")
    if description:
        role_value.extend([" ", ui.text(description, tag="span", size="sm", tone="muted")])
    info = ui.kv(
        [
            ("用户名", ui.text(user, tag="span", mono=True)),
            ("权限", role_value),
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
        subtitle="当前登录：" + user + " · 账号密码在 sys 与接入项目间通用",
    )


def _add_user_card(
    ui: Any, auth: Any, assignable: tuple[str, ...], actor_role: str
) -> str:
    """# 添加用户表单卡。Add-user form card."""
    options = [(name, auth.ROLE_LABELS[name]) for name in assignable]
    if actor_role == "system" and "system" in assignable:
        role_hint = (
            f"system 总数最多 {auth.SYSTEM_USER_LIMIT} 个（含 admin）；"
            "可创建 system/admin/developer/user"
        )
        hint = (
            f"系统管理员最多 {auth.SYSTEM_USER_LIMIT} 个（含内置 admin）；"
            "仅 admin 可创建/删除 system 用户"
        )
    elif actor_role == "system":
        role_hint = "可创建 admin / developer / user；system 角色只能由默认 admin 管理"
        hint = (
            f"系统管理员最多 {auth.SYSTEM_USER_LIMIT} 个（含内置 admin）；"
            "仅默认 admin 可创建/删除 system 用户"
        )
    else:
        role_hint = "admin 仅可创建 developer / user。"
        hint = "创建后用户可立即登录；密码至少 8 位，邮箱与手机号选填"
    return ui.card(
        title="添加用户",
        subtitle=hint,
        form=ui.form(
            "user-add",
            {"role": "user"},
            "grid",
            card=False,
            overrides={"role": {"options": options, "hint": role_hint}},
        ),
    )


def _reset_password_card(ui: Any, auth: Any, targets: list[dict[str, Any]], role: str) -> str:
    """# 重置他人密码表单卡。Reset-other-user-password card."""
    if not targets:
        empty = (
            "当前没有可重置密码的用户（不能重置自己；system 账号只能本人改密）。"
            if role == "system"
            else "当前没有可重置密码的用户（admin 只能重置 developer / user）。"
        )
        return ui.card(
            ui.alert(empty, tone="info"),
            title="重置用户密码",
            subtitle="system 可重置其他非 system 用户；admin 仅可重置 developer / user",
        )
    options = [
        (item["username"], f"{item['username']}（{item['role_label']}）") for item in targets
    ]
    return ui.card(
        title="重置用户密码",
        subtitle="无需旧密码；表单目标已按当前权限过滤",
        form=ui.form(
            "user-reset",
            {"username": targets[0]["username"]},
            "stack",
            card=False,
            overrides={"username": {"options": options}},
        ),
    )


def _users_card(ui: Any, users: list[dict[str, Any]], actor: str, role: str, auth: Any) -> str:
    """# 用户列表卡（按权限显示操作）。User list card with permission-aware actions."""
    assignable = auth.assignable_roles(role, actor)
    rows: list[list[Any]] = []
    for item in users:
        username = str(item["username"])
        target_role = str(item["role"])
        actions: list[Any] = []
        if username != actor:
            can_manage = target_role in assignable and target_role != "system"
            can_delete_system = (
                role == "system"
                and actor == auth.DEFAULT_ADMIN_USERNAME
                and target_role == "system"
                and username != auth.DEFAULT_ADMIN_USERNAME
            )
            if can_manage:
                actions.append(
                    ui.button(
                        "修改密码",
                        variant="secondary",
                        size="sm",
                        icon_name="key",
                        attrs=f'data-user-pick="{ui.esc(username)}"',
                    )
                )
            if can_manage or can_delete_system:
                actions.append(
                    ui.button(
                        "删除",
                        variant="danger-outline",
                        size="sm",
                        icon_name="trash",
                        attrs=f'data-user-delete="{ui.esc(username)}"',
                    )
                )
        if username == actor:
            actions_html: Any = ui.actions(
                ui.button(
                    "修改密码",
                    variant="ghost",
                    size="sm",
                    icon_name="key",
                    href="#account-password",
                ),
                class_name="table-actions",
            )
        elif actions:
            actions_html = ui.actions(*actions, class_name="table-actions")
        else:
            actions_html = ui.text("—", tag="span", tone="muted")
        name_cell = ui.row(
            ui.icon("user"),
            ui.text(username, tag="span", class_name="project-name"),
            ui.badge("当前") if username == actor else None,
            class_name="user-cell",
        )
        rows.append(
            [
                name_cell,
                _role_badge(ui, target_role, str(item["role_label"])),
                ui.text(str(item["email"]) if item.get("email") else "—", tag="span", size="sm"),
                ui.text(str(item["phone"]) if item.get("phone") else "—", tag="span", size="sm"),
                actions_html,
            ]
        )
    table = ui.table(
        ["用户", "权限", "邮箱", "手机号", "操作"],
        rows,
        empty="暂无用户",
        attrs="data-users-table",
    )
    return ui.card(
        table,
        title="用户列表",
        subtitle=(
            f"系统管理员最多 {auth.SYSTEM_USER_LIMIT} 位（含内置 admin）；"
            "仅 admin 可增删 system 用户；system 与 admin 同权但不能删除内置 admin；不能删除自己"
        ),
    )


def _delete_dialog(ui: Any) -> str:
    """# 删除用户确认框（modal 框 + 文本 + 按钮槽）。Delete-user confirm modal."""
    return ui.modal(
        "user-delete-dialog",
        "删除用户",
        size="sm",
        title_id="user-delete-title",
        body=[
            ui.text(
                [
                    "确定删除用户 ",
                    ui.strong("", mono=True, attrs="data-delete-username"),
                    " 吗？",
                ]
            ),
            ui.text("该用户的所有会话会立即失效，操作不可撤销。", size="sm", tone="muted"),
            ui.error_line(attrs="data-delete-error"),
        ],
        actions=[
            ui.button("取消", variant="secondary", attrs="data-modal-close"),
            ui.button(
                "确认删除",
                variant="danger",
                icon_name="trash",
                attrs='type="button" data-user-delete-confirm',
            ),
        ],
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成账户页面内容。Build account page content."""
    access = ctx.module.load_module("sys/admin/access")
    auth = ctx.module.load_module("sys/admin/auth")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    user = str(profile.get("username") or state.get("user") or "—")
    role = str(profile.get("role") or "user")
    role_label = str(profile.get("role_label") or auth.role_label(role))
    manage = role in {"system", "admin"}
    header = ui.page_header(
        "账户",
        subtitle="管理我的资料与密码；system / admin 还可添加、删除用户并重置密码。",
        icon_name="user",
    )
    intro = ui.alert(
        "账户与登录由 sys 统一管理。sys 后台仅 system / admin 可访问；developer / user 登录后只看到"
        "无权限页（403），可使用 example 示例项目（50501）。用户管理表单只对 system/admin 显示且由服务端强制校验。",
        tone="info",
    )
    warning = None
    if profile.get("default_password"):
        warning = ui.alert(
            "当前仍在使用默认密码 admin，请立即在下方「修改密码」中更换；修改后登录页提示会消失。",
            tone="warning",
        )
    own = ui.grid(
        _profile_card(ui, profile, user, role, role_label),
        ui.stack(_password_card(ui, user), id="account-password"),
        columns=2,
    )
    management: Any = None
    if manage:
        users = auth.list_users(ctx)
        assignable = auth.assignable_roles(role, user)
        targets = [
            item
            for item in users
            if item["username"] != user
            and item["role"] in assignable
            and item["role"] != "system"
        ]
        if role == "system":
            rules = (
                f"权限 system：系统管理员最多 {auth.SYSTEM_USER_LIMIT} 个（含内置 admin）；"
                "仅 admin 可创建/删除 system 用户；system 可管理 admin/developer/user 账号并重置其密码，"
                "不能删除内置 admin 或自己；system 账号的密码只能本人通过「修改密码」更换。"
            )
        else:
            rules = (
                "权限 admin：仅可添加/删除 developer、user，并重置 developer/user 密码；"
                "不能操作 system/admin 或其他 admin。自己的密码请在「修改密码」中修改。"
            )
        management = ui.stack(
            ui.title("用户管理", level=2, size="lg", id="users"),
            ui.alert(rules, tone="warning"),
            ui.grid(
                _add_user_card(ui, auth, assignable, role),
                _reset_password_card(ui, auth, targets, role),
                columns=2,
            ),
            _users_card(ui, users, user, role, auth),
            _delete_dialog(ui),
            gap="md",
        )
    return ui.stack(
        header,
        intro,
        warning,
        own,
        management,
        ui.script("/static/js/pages/account.js"),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /account。Handle GET /account."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
