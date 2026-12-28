"""
# 三级菜单：二级「接入指南」 / Three-level menu: level 2 "Integration guide"

GET /showcase/guide：三级菜单示例的二级页面；子菜单为「接入步骤」「路由与菜单」「常见问题」三个
三级页。内容说明如何写页面、复用壳与接入登录/静态资源。
GET /showcase/guide: level 2 of the three-level menu example; its children are three level-3
pages (steps, routes, FAQ). Explains how to write pages, reuse the shell and wire auth/assets.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {
    "name": "接入指南",
    "icon": "info",
    "order": 10,
    "sub": ["steps", "routes", "faq"],
}


def _content(ctx: Any, request: Any) -> str:
    """# 生成二级「接入指南」页内容。Build the level-2 guide page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "接入指南",
        subtitle="二级页面：写 PAGE + 内容，调用 sys/admin/page.render 即可复用整套壳。",
        icon_name="info",
        actions=[
            ui.button("接入步骤", size="sm", icon_name="list", href="/showcase/guide/steps"),
        ],
    )
    intro = ui.alert(
        "你在三级菜单的第二级。下面三个页面是第三级：接入步骤（步骤与代码）、路由与菜单（对照表）、"
        "常见问题（分工/登录/资源/测试）。",
        tone="info",
    )
    children = ui.grid(
        ui.card(
            ui.prose(
                ui.text(
                    "从 config.json、入口、PAGE、内容到登录/资源/测试的六步清单，"
                    "附最小代码片段与文件表。"
                ),
                ui.actions(ui.button("查看步骤", size="sm", href="/showcase/guide/steps")),
            ),
            title="三级 · 接入步骤",
            subtitle="/showcase/guide/steps",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    "路由、页面文件、菜单层级、面包屑与 URL 别名的一览表；"
                    "包括本地登录/退出等非菜单页面（账户同时进菜单）。"
                ),
                ui.actions(ui.button("查看对照表", size="sm", href="/showcase/guide/routes")),
            ),
            title="三级 · 路由与菜单",
            subtitle="/showcase/guide/routes",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    "example 与 sys 的分工、本地登录与单点登录、为什么 sys 中 "
                    "developer/user 只见无权限页、静态资源与测试等常见问题。"
                ),
                ui.actions(ui.button("查看 FAQ", size="sm", href="/showcase/guide/faq")),
            ),
            title="三级 · 常见问题",
            subtitle="/showcase/guide/faq",
        ),
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    code = (
        '"""\n'
        "# 示例页面 / Example page\n"
        "Author: Schear.kai\n"
        '"""\n'
        'PAGE = {"name": "接入步骤", "icon": "list", "order": 10}\n\n'
        "async def handler(ctx, request):\n"
        '    page = ctx.module.load_module("sys/admin/page")\n'
        "    return page.render(ctx, request, PAGE, _content)"
    )
    minimal = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    [
                        "页面文件只需要声明 ",
                        ui.code("PAGE"),
                        " 与一个 handler；内容可以用函数生成。"
                        "菜单、面包屑、壳、主题、图标、登录跳转与 403/404 都由共享模块处理。",
                    ],
                ),
                ui.list_items(
                    [
                        [
                            "一级：",
                            ui.code("http/foo.py"),
                            " 或 ",
                            ui.code("http/foo/index.py"),
                            "；",
                        ],
                        [
                            "二级/三级：父页面写 ",
                            ui.code("sub"),
                            "，子页面放同名目录；",
                        ],
                        [
                            "不进菜单：",
                            ui.code("menu: False"),
                            "（登录/退出/404）；账户在 example 中进菜单（order 900）；",
                        ],
                        [
                            "排序：",
                            ui.code("order"),
                            "；图标：",
                            ui.code("icon"),
                            "（sys 图标名）。",
                        ],
                    ]
                ),
            ),
            ui.code_block(code, label="最小页面"),
            gap="sm",
        ),
        title="只写内容",
        subtitle="壳由 sys 提供，菜单由本目录决定",
    )
    reuse = ui.grid(
        ui.card(
            ui.prose(
                ui.text(
                    [
                        ui.strong("头部/尾部"),
                        "：",
                        ui.code("sys/admin/head.py"),
                        " 输出 ",
                        ui.code("<head>"),
                        "、顶栏、侧栏与壳开场；",
                        ui.code("tail.py"),
                        " 收尾；",
                        ui.code("page.render"),
                        " 负责鉴权、403/404 与拼装。example 没有复制这些文件。",
                    ],
                )
            ),
            title="复用方式",
            subtitle="不用复制 CSS/JS/壳",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    [
                        ui.strong("登录"),
                        "：example 的 ",
                        ui.code("settings.ui.local_auth"),
                        " 让登录/退出/账户 URL 指向本项目（",
                        ui.code("/login"),
                        "、",
                        ui.code("/logout"),
                        "、",
                        ui.code("/account"),
                        "）；账户数据与 sys 共用，同一主机单点登录。",
                    ],
                )
            ),
            title="本地登录",
            subtitle="登录页在 example，不跳 sys",
        ),
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    return ui.stack(header, intro, children, minimal, reuse, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /showcase/guide。Handle GET /showcase/guide."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
