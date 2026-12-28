"""
# 三级菜单：一级「示例」 / Three-level menu: level 1 "Showcase"

GET /showcase：三级菜单示例的一级页面；子菜单「接入指南」为二级，其下三个页面为三级。内容展示
目录/PAGE/sub 如何生成菜单、面包屑与别名，并给出进入二级/三级的入口。
GET /showcase: level 1 of the three-level menu example; child "接入指南" is level 2 and its three
pages are level 3. Explains how folders/PAGE/sub build menus, breadcrumbs and aliases.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {
    "name": "示例",
    "icon": "list",
    "order": 30,
    "sub": ["guide"],
}


def _content(ctx: Any, request: Any) -> str:
    """# 生成一级「示例」页内容。Build the level-1 showcase page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "示例：三级菜单",
        subtitle="一级「示例」→ 二级「接入指南」→ 三级「接入步骤 / 路由与菜单 / 常见问题」。",
        icon_name="list",
        actions=[
            ui.button("进入接入指南", size="sm", icon_name="info", href="/showcase/guide"),
        ],
    )
    intro = ui.alert(
        "你现在在三级菜单的第一级。菜单不是手写配置：页面目录 + PAGE.sub 自动生成侧栏、面包屑与"
        "URL 别名；本页仅用 PAGE 声明与内容文件，复用 sys 的壳。",
        tone="info",
    )
    levels = ui.grid(
        ui.stat("一级", "示例", hint="/showcase · 本页", icon_name="folder"),
        ui.stat("二级", "接入指南", hint="/showcase/guide", icon_name="info"),
        ui.stat("三级", "3 个页面", hint="接入步骤 / 路由与菜单 / 常见问题", icon_name="layers"),
        ui.stat(
            "菜单来源", "PAGE + 目录", hint="example 自己的 http/；不含 sys 页面", icon_name="list"
        ),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    guide = ui.card(
        ui.prose(
            ui.text(
                "二级页面「接入指南」说明如何把一个页面接入共享壳，并提供三个三级页面入口；"
                "每个三级页面展示不同的信息形态（步骤、路由表、FAQ）。"
            ),
            ui.actions(
                ui.button("打开接入指南", size="sm", href="/showcase/guide"),
                ui.button("接入步骤", variant="secondary", size="sm", href="/showcase/guide/steps"),
                ui.button(
                    "路由与菜单", variant="secondary", size="sm", href="/showcase/guide/routes"
                ),
                ui.button("常见问题", variant="secondary", size="sm", href="/showcase/guide/faq"),
            ),
        ),
        title="二级：接入指南",
        subtitle="从目录结构到页面渲染",
    )
    tree = (
        "project/example/http/\n"
        "├── index.py                    # /               一级 · 首页\n"
        "├── ui-kit.py                   # /ui-kit         一级 · UI 组件\n"
        "├── kline.py                    # /kline          一级 · K 线\n"
        "└── showcase/\n"
        "    ├── index.py                # /showcase               一级 · 示例\n"
        "    └── guide/\n"
        "        ├── index.py            # /showcase/guide         二级 · 接入指南\n"
        "        ├── steps/index.py      # /showcase/guide/steps   三级 · 接入步骤\n"
        "        ├── routes/index.py     # /showcase/guide/routes  三级 · 路由与菜单\n"
        "        └── faq/index.py        # /showcase/guide/faq     三级 · 常见问题"
    )
    how = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    [
                        ui.code("PAGE.sub"),
                        " 列出子目录名；父页面必须是目录下的 ",
                        ui.code("index.py"),
                        "。子目录若无 ",
                        ui.code("index.py"),
                        "，其直接页面直接作为下一级。面包屑、侧栏层级与 ",
                        ui.code("/index"),
                        " 别名归一由 ",
                        ui.code("sys/admin/pages.py"),
                        " 统一处理。",
                    ],
                )
            ),
            ui.code_block(tree, label="三级菜单目录结构"),
            ui.code_block(
                'PAGE = {"name": "示例", "icon": "list", "order": 30, "sub": ["guide"]}\n'
                "# guide/index.py\n"
                'PAGE = {"name": "接入指南", "icon": "info", "order": 10, '
                '"sub": ["steps", "routes", "faq"]}',
                label="PAGE.sub 声明",
            ),
            gap="sm",
        ),
        title="菜单如何生成",
        subtitle="目录即路由，PAGE.sub 即层级",
    )
    next_links = ui.grid(
        ui.card(
            ui.prose(
                ui.text(
                    "每个三级页面都能看到不同的信息：步骤清单、路由/文件对照表、"
                    "常见问题与分工说明；可用来验证侧栏展开、面包屑、直接 URL 与别名访问。"
                )
            ),
            title="三级页面",
            subtitle="接入步骤 / 路由与菜单 / 常见问题",
        ),
        ui.card(
            ui.prose(
                ui.text(
                    [
                        "UI 组件与 K 线也在这个项目里：",
                        ui.link("UI 组件", "/ui-kit"),
                        " · ",
                        ui.link("K 线演示", "/kline"),
                        "。它们与三级菜单并列，均来自 example 自己的页面。",
                    ],
                )
            ),
            title="其他示例",
            subtitle="UI 组件与 K 线已从 sys 搬到这里",
        ),
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    return ui.stack(header, intro, levels, guide, how, next_links, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /showcase。Handle GET /showcase."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
