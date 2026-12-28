"""
# 示例角色页：管理页（system / admin） / Example role page: admin only

GET /admin：仅 system 与 admin 可见（PAGE.roles 精确匹配）。展示当前账号、角色/页面矩阵、管理入口
（sys 用户管理、example 账户）与权限校验说明；developer/user 菜单不显示，直接访问返回壳内 403。
GET /admin: visible only to system and admin (exact PAGE.roles match). Shows the current account,
the role/page matrix, admin entries (sys user management, example account) and access notes;
developer/user do not see it in the menu and get the in-shell 403 on direct access.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {
    "name": "管理页",
    "icon": "shield-check",
    "order": 50,
    "roles": ["system", "admin"],
}


def _content(ctx: Any, request: Any) -> str:
    """# 生成管理页内容。Build the admin role page content."""
    access = ctx.module.load_module("sys/admin/access")
    auth = ctx.module.load_module("sys/admin/auth")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    role_info = ctx.module.load_module("example/role_info")
    profile = access.page_state(ctx, request).get("profile") or {}
    user = str(profile.get("username") or "—")
    role = str(profile.get("role") or "user")
    role_label = str(profile.get("role_label") or auth.role_label(role))
    sys_base = frame.sys_base(ctx, request)
    sys_account = sys_base + "/account"
    header = ui.page_header(
        "管理页",
        subtitle="角色页面示例：仅 system / admin 可见；developer / user 看不到菜单，直接访问返回 403。",
        icon_name="shield-check",
        actions=[
            ui.button("sys 用户管理", size="sm", icon_name="user", href=sys_account),
            ui.button(
                "通信测试", variant="secondary", size="sm", icon_name="network", href="/comm"
            ),
        ],
    )
    intro = ui.alert(
        f'当前登录：{user}（{role_label}）。本页 PAGE.roles = ["system", "admin"]，'
        "按角色精确匹配：system 与 admin 可见；"
        "developer / user 的侧栏不会出现「管理页」，直接输入 /admin 会得到壳内 403（H2-7108）。",
        tone="info",
    )
    stats = ui.grid(
        ui.stat(
            "本页可见角色", "system / admin", hint="PAGE.roles 精确匹配", icon_name="shield-check"
        ),
        ui.stat("不可见角色", "developer / user", hint="菜单隐藏；直接访问 403", icon_name="lock"),
        ui.stat("当前账号", user, hint=role_label, icon_name="user"),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    matrix_card = ui.card(
        role_info.matrix(ui, "/admin"),
        title="角色与页面矩阵",
        subtitle="example 全部页面；颜色/菜单由 PAGE.roles 控制",
    )
    manage_card = ui.card(
        ui.prose(
            ui.list_items(
                [
                    [
                        ui.strong("sys 用户管理"),
                        "：",
                        ui.link("打开 sys 账户页", sys_account),
                        "（仅 system / admin）；在那里添加/删除用户、重置密码、分配 ",
                        ui.code("admin"),
                        " / ",
                        ui.code("developer"),
                        " / ",
                        ui.code("user"),
                        " 角色。",
                    ],
                    [
                        ui.strong("example 账户"),
                        "：",
                        ui.link("我的账户", "/account"),
                        " 可改自己的邮箱/手机号/密码。",
                    ],
                    [
                        ui.strong("角色页对"),
                        "：「管理页」给 system / admin；「开发者页」给 developer / user；"
                        "两边互相不可见，直接访问对方页面返回 403。",
                    ],
                    [
                        ui.strong("sys 后台"),
                        "：仅 system / admin；developer / user 登录 sys 只显示 403 无权限页。",
                    ],
                ]
            )
        ),
        title="管理入口",
        subtitle="用户、角色与账户",
    )
    note = ui.card(
        ui.prose(
            ui.text(
                [
                    "权限不是只靠前端隐藏：菜单裁剪由 ",
                    ui.code("sys/admin/pages.py"),
                    " 按 ",
                    ui.code("PAGE.roles"),
                    " 计算（父级无权则整棵子树隐藏），直接访问无权页面由 ",
                    ui.code("sys/admin/page.py"),
                    " 返回壳内 403 并显示所需/当前角色；URL 别名（如 ",
                    ui.code("/index"),
                    "）也会先归一到页面 key 再校验。测试见 ",
                    ui.code("tests/unit/test_example.py"),
                    " 与 ",
                    ui.code("test_sys_rbac.py"),
                    "。",
                ],
            )
        ),
        title="权限如何生效",
        subtitle="菜单裁剪 + 服务端 403",
    )
    return ui.stack(header, intro, stats, matrix_card, manage_card, note, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /admin。Handle GET /admin."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
