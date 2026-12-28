"""
# 示例角色页：开发者页（developer / user） / Example role page: developer/user only

GET /developer：仅 developer 与 user 可见（PAGE.roles 精确匹配）。展示当前账号、角色/页面矩阵、
可用的示例/通信测试入口与账户入口；system/admin 菜单不显示，直接访问返回壳内 403。
GET /developer: visible only to developer and user (exact PAGE.roles match). Shows the current
account, role/page matrix, example/comm test entries and account entry; system/admin do not see it
in the menu and get the in-shell 403 on direct access.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {
    "name": "开发者页",
    "icon": "code",
    "order": 60,
    "roles": ["developer", "user"],
}


def _content(ctx: Any, request: Any) -> str:
    """# 生成开发者页内容。Build the developer/user role page content."""
    access = ctx.module.load_module("sys/admin/access")
    auth = ctx.module.load_module("sys/admin/auth")
    ui = ctx.module.load_module("sys/admin/ui")
    role_info = ctx.module.load_module("example/role_info")
    profile = access.page_state(ctx, request).get("profile") or {}
    user = str(profile.get("username") or "—")
    role = str(profile.get("role") or "user")
    role_label = str(profile.get("role_label") or auth.role_label(role))
    header = ui.page_header(
        "开发者页",
        subtitle="角色页面示例：仅 developer / user 可见；system / admin 看不到菜单，直接访问返回 403。",
        icon_name="code",
        actions=[
            ui.button("UI 组件", size="sm", icon_name="grid", href="/ui-kit"),
            ui.button(
                "通信测试", variant="secondary", size="sm", icon_name="network", href="/comm"
            ),
        ],
    )
    intro = ui.alert(
        f'当前登录：{user}（{role_label}）。本页 PAGE.roles = ["developer", "user"]；'
        "system / admin 的侧栏不会出现「开发者页」，直接输入 /developer 会得到壳内 403（H2-7108）。"
        "sys 后台仍只对 system / admin 开放，developer / user 在 sys 登录后只显示 403 无权限页；"
        "资料/改密请用 example 的 /account。",
        tone="info",
    )
    stats = ui.grid(
        ui.stat("本页可见角色", "developer / user", hint="PAGE.roles 精确匹配", icon_name="code"),
        ui.stat("不可见角色", "system / admin", hint="菜单隐藏；直接访问 403", icon_name="lock"),
        ui.stat("当前账号", user, hint=role_label, icon_name="user"),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    matrix_card = ui.card(
        role_info.matrix(ui, "/developer"),
        title="角色与页面矩阵",
        subtitle="example 全部页面；系统/管理页与开发者页按角色二选一",
    )
    links_card = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    "作为 developer / user，你可以在 example 中使用以下内容；"
                    "sys 后台页面（/files、/datamanager、/frp、/account 等）对你返回 403，这是预期行为。"
                )
            ),
            ui.grid(
                ui.card(
                    ui.prose(
                        ui.text("14 个分区组件、主题与图标参考，写页面时可直接复制。"),
                        ui.actions(ui.button("打开 UI 组件", size="sm", href="/ui-kit")),
                    ),
                    title="UI 组件",
                    subtitle="/ui-kit",
                ),
                ui.card(
                    ui.prose(
                        ui.text("接入步骤、路由与菜单、常见问题；学习如何只写内容复用 sys 壳。"),
                        ui.actions(ui.button("打开接入指南", size="sm", href="/showcase/guide")),
                    ),
                    title="三级菜单示例",
                    subtitle="/showcase/guide",
                ),
                ui.card(
                    ui.prose(
                        ui.text(
                            "API/WS/SSE 页面直连 50502/50503；TCP/UDP/MQTT 由 "
                            "example 客户端代连；IoT 展示 MQTT 桥接。"
                        ),
                        ui.actions(ui.button("打开通信测试", size="sm", href="/comm")),
                    ),
                    title="通信测试",
                    subtitle="/comm",
                ),
                ui.card(
                    ui.prose(
                        ui.text("修改自己的邮箱/手机号与密码；账号与 sys 共用（同主机单点登录）。"),
                        ui.actions(ui.button("我的账户", size="sm", href="/account")),
                    ),
                    title="账户",
                    subtitle="/account",
                ),
                columns="auto",
                gap="md",
                class_name="demo-grid",
            ),
            gap="md",
        ),
        title="可用的示例与测试",
        subtitle="developer / user 的 example 入口",
    )
    note = ui.card(
        ui.prose(
            ui.list_items(
                [
                    [
                        "需要新增/删除用户、重置密码或调整角色：请 system / admin 在 ",
                        ui.link("sys 账户页", "/account"),
                        " 操作；developer / user 无用户管理权限。",
                    ],
                    [
                        "权限由 ",
                        ui.code("PAGE.roles"),
                        " 精确匹配；菜单裁剪与 403 由 sys/admin/pages.py 与 page.py 统一处理，"
                        "前端隐藏不是唯一防线。",
                    ],
                    [
                        "若你要新增普通页面：参考本页（",
                        ui.code('PAGE.roles = ["developer", "user"]'),
                        "）与 ",
                        ui.link("接入步骤", "/showcase/guide/steps"),
                        "。",
                    ],
                ]
            )
        ),
        title="说明",
        subtitle="角色、用户管理与扩展",
    )
    return ui.stack(header, intro, stats, matrix_card, links_card, note, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /developer。Handle GET /developer."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
