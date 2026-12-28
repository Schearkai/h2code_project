"""
# 示例项目首页 / Example project home

GET /：example 首页。介绍独立项目（默认 0.0.0.0:50501、本地登录、复用 sys 壳）并提供 UI 组件、K 线、
三级菜单与账户入口。
GET /: example home introducing the standalone project (default 0.0.0.0:50501, local login,
sys shell reuse) with entries to UI kit, K-line, three-level menu and account.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "首页", "icon": "home", "order": 0}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 example 首页内容。Build the example home content."""
    access = ctx.module.load_module("sys/admin/access")
    ui = ctx.module.load_module("sys/admin/ui")
    profile = access.current_profile(ctx, request) or {}
    user = str(profile.get("username") or "—")
    role = str(profile.get("role_label") or "—")
    role_key = str(profile.get("role") or "user")
    header = ui.page_header(
        "H2Code 示例项目",
        subtitle="独立示例应用：UI 组件、K 线、三级菜单、通信测试与角色页面；复用 sys 壳与 H2Code 账号。",
        icon_name="components",
        actions=[
            ui.button("UI 组件", size="sm", icon_name="grid", href="/ui-kit"),
            ui.button(
                "K 线演示", variant="secondary", size="sm", icon_name="candlestick", href="/kline"
            ),
            ui.button(
                "三级菜单", variant="secondary", size="sm", icon_name="list", href="/showcase"
            ),
        ],
    )
    notice = ui.alert(
        f"当前登录：{user}（{role}）。example 与 sys 是两个独立项目/应用：各自的入口、端口、菜单和"
        "登录页；账号与 H2Code 统一认证共用（同一主机单点登录）。sys 后台不再包含 UI 组件、K 线与"
        "三级菜单示例。角色页按账号角色显示：管理页（system / admin）或开发者页（developer / user）。",
        tone="info",
    )
    stats = ui.grid(
        ui.stat(
            "HTTP 默认端口",
            "50501",
            hint="0.0.0.0:50501；H2CODE_EXAMPLE_PORT 可覆盖",
            icon_name="server",
        ),
        ui.stat("登录页", "/login", hint="example 本地登录页，不跳转 sys", icon_name="login"),
        ui.stat(
            "一级菜单",
            "8",
            hint="首页 / UI 组件 / 表单示例 / K 线 / 示例 / 通信测试 / 管理页或开发者页 / 账户",
            icon_name="menu",
        ),
        ui.stat("三级菜单深度", "3 层", hint="示例 → 接入指南 → 3 个三级页", icon_name="layers"),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    if role_key in {"system", "admin"}:
        role_card = ui.card(
            ui.prose(
                ui.text(
                    "角色页面示例：仅 system / admin 可见，展示角色/页面矩阵与管理入口；"
                    "developer / user 看不到该页，直接访问返回 403。"
                ),
                ui.actions(ui.button("打开管理页", size="sm", href="/admin")),
            ),
            title="管理页",
            subtitle="system / admin 可见",
        )
    else:
        role_card = ui.card(
            ui.prose(
                ui.text(
                    "角色页面示例：仅 developer / user 可见，展示可用示例与通信测试入口；"
                    "system / admin 看不到该页，直接访问返回 403。"
                ),
                ui.actions(ui.button("打开开发者页", size="sm", href="/developer")),
            ),
            title="开发者页",
            subtitle="developer / user 可见",
        )
    cards = ui.grid(
        ui.card(
            ui.prose(
                ui.text(
                    "14 个分区的组件参考：色彩、按钮、表单、表格、图标、导航、反馈、"
                    "列表、卡片与代码片段；交互由公共 ui.js 驱动。"
                ),
                ui.actions(ui.button("打开 UI 组件", size="sm", href="/ui-kit")),
            ),
            title="UI 组件",
            subtitle="组件与样式参考（从 sys 搬到 example）",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    "本地 Lightweight Charts 4.2.2：随机示例数据、K 线/成交量、"
                    "MA/EMA/BOLL/MACD/RSI、十字光标、缩放平移与亮暗主题。"
                ),
                ui.actions(ui.button("打开 K 线", size="sm", href="/kline")),
            ),
            title="K 线演示",
            subtitle="vendor 与指标脚本在 example 本地",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    [
                        "三级菜单案例：",
                        ui.code("示例 → 接入指南 → 接入步骤 / 路由与菜单 / 常见问题"),
                        "；菜单、面包屑、别名与权限全部来自页面目录与 ",
                        ui.code("PAGE"),
                        "。",
                    ],
                ),
                ui.actions(ui.button("打开示例", size="sm", href="/showcase")),
            ),
            title="三级菜单",
            subtitle="自己写的示例内容，展示多层信息",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    [
                        "统一 UI 库 ",
                        ui.code("sys/admin/ui"),
                        " 的声明式表单案例：",
                        ui.code("ui.form(name, defaults, style)"),
                        " 生成预设/自定义表单，附调用代码并可直接保存资料。",
                    ],
                ),
                ui.actions(ui.button("打开表单示例", size="sm", href="/ui-form")),
            ),
            title="表单示例",
            subtitle="sys/admin/ui 声明式表单案例",
        ),
        role_card,
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    code = (
        "# project/example/http/index.py\n"
        'PAGE = {"name": "首页", "icon": "home", "order": 0}\n\n'
        "async def handler(ctx, request):\n"
        '    page = ctx.module.load_module("sys/admin/page")\n'
        "    return page.render(ctx, request, PAGE, _content)"
    )
    reuse = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    [
                        "example 只写自己的 ",
                        ui.code("PAGE"),
                        " 与内容，并调用 ",
                        ui.code("sys/admin/page.render"),
                        "：顶栏、侧栏、主题、图标、登录/退出/账户页与 403/404 都由 sys 的共享壳提供；"
                        "菜单只来自 example 自己的 ",
                        ui.code("http/"),
                        "。",
                    ],
                ),
                ui.list_items(
                    [
                        [
                            "登录页在 example：",
                            ui.code("/login"),
                            "（",
                            ui.code("settings.ui.local_auth = true"),
                            "）。",
                        ],
                        [
                            "账户页在 example：",
                            ui.code("/account"),
                            "（侧栏 order 900 + 顶栏）；用户管理仍在 sys 后台。",
                        ],
                        [
                            "角色页：",
                            ui.code("/admin"),
                            "（system / admin）与 ",
                            ui.code("/developer"),
                            "（developer / user）演示 ",
                            ui.code("PAGE.roles"),
                            " 精确匹配、菜单裁剪与 403。",
                        ],
                        [
                            "公共 CSS/JS/图标从 sys 地址加载；K 线 vendor、kline.css、math.js、kline.js 与示例图片"
                            "在 example 自己的 ",
                            ui.code("static/"),
                            "。",
                        ],
                        [
                            "sys 侧已移除 ",
                            ui.code("/ui-kit"),
                            "、",
                            ui.code("/kline"),
                            "、",
                            ui.code("/system"),
                            " 及其资源；sys 仅保留后台管理页面。",
                        ],
                    ]
                ),
            ),
            ui.code_block(code, label="示例页面最小写法"),
            gap="sm",
        ),
        title="复用 sys 壳",
        subtitle="头部 + 侧栏 + 尾部 + 登录体系",
    )
    return ui.stack(header, notice, stats, cards, reuse, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /。Handle GET /."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
