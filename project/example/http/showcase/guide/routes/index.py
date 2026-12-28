"""
# 三级菜单：三级「路由与菜单」 / Three-level menu: level 3 "Routes and menu"

GET /showcase/guide/routes：三级菜单示例的第三级页面；用对照表展示 example 的路由、页面文件、
菜单层级、别名与权限，解释目录即路由与 PAGE.sub。
GET /showcase/guide/routes: level 3 of the three-level menu example; maps routes to files, menu
levels, aliases and roles, explaining directory routing and PAGE.sub.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "路由与菜单", "icon": "grid", "order": 20}

_ROWS = (
    ("/", "index.py", "一级 · 首页", "菜单", "—"),
    ("/ui-kit", "ui-kit.py", "一级 · UI 组件", "菜单", "—"),
    ("/ui-form", "ui-form.py", "一级 · 表单示例", "菜单", "sys/admin/ui 表单案例"),
    ("/kline", "kline.py", "一级 · K 线", "菜单", "—"),
    ("/showcase", "showcase/index.py", "一级 · 示例", "菜单", "sub: guide"),
    (
        "/showcase/guide",
        "showcase/guide/index.py",
        "二级 · 接入指南",
        "菜单",
        "sub: steps,routes,faq",
    ),
    ("/showcase/guide/steps", ".../guide/steps/index.py", "三级 · 接入步骤", "菜单", "—"),
    ("/showcase/guide/routes", ".../guide/routes/index.py", "三级 · 路由与菜单", "菜单", "—"),
    ("/showcase/guide/faq", ".../guide/faq/index.py", "三级 · 常见问题", "菜单", "—"),
    (
        "/comm",
        "comm/index.py",
        "一级 · 通信测试",
        "菜单",
        "sub: api,ws,sse,tcp,udp,mqtt,iot",
    ),
    (
        "/comm/{api,ws,sse,tcp,udp,mqtt,iot}",
        "comm/*/index.py",
        "二级 · 通信测试",
        "菜单",
        "7 个测试页",
    ),
    ("/admin", "admin.py", "一级 · 管理页", "菜单", "roles: system,admin"),
    ("/developer", "developer.py", "一级 · 开发者页", "菜单", "roles: developer,user"),
    ("/login", "login.py", "—", "不进菜单", "本地登录页"),
    ("/logout", "logout.py", "—", "不进菜单", "清会话后回 /login"),
    ("/account", "account.py", "—", "菜单（order 900）", "侧栏 + 顶栏「账户」"),
    ("/404", "404.py", "—", "不进菜单", "共享壳 404；未知页面也渲染"),
)


def _content(ctx: Any, request: Any) -> str:
    """# 生成三级「路由与菜单」页内容。Build the level-3 routes page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "路由与菜单",
        subtitle="三级页面 · 路由 = 文件路径；菜单层级 = 目录 + PAGE.sub；/index 等别名自动归一。",
        icon_name="grid",
        actions=[
            ui.button(
                "常见问题",
                variant="secondary",
                size="sm",
                icon_name="info",
                href="/showcase/guide/faq",
            ),
        ],
    )
    intro = ui.alert(
        "本页是三级菜单的第三级（示例 → 接入指南 → 路由与菜单）。下表列出 example 全部页面与菜单关系；"
        "sys 自己的页面（首页/文件管理/DataManager/FRP 设置/账户）不在此菜单中。",
        tone="info",
    )
    rows = [
        [ui.code(route), ui.code(file), ui.esc(level), ui.esc(menu), ui.esc(note)]
        for route, file, level, menu, note in _ROWS
    ]
    table = ui.card(
        ui.table(["URL", "页面文件", "菜单层级", "菜单", "备注"], rows),
        title="路由 / 文件 / 菜单对照",
        subtitle="example 的全部页面",
    )
    rules = ui.grid(
        ui.card(
            ui.prose(
                ui.title("目录即路由", level=3, size="sm"),
                ui.list_items(
                    [
                        [
                            ui.code("http/foo.py"),
                            " → ",
                            ui.code("/foo"),
                            "；",
                            ui.code("http/foo/index.py"),
                            " → ",
                            ui.code("/foo"),
                            "。",
                        ],
                        [
                            ui.code("http/foo/bar.py"),
                            " → ",
                            ui.code("/foo/bar"),
                            "；若 ",
                            ui.code("foo/"),
                            " 下有 ",
                            ui.code("index.py"),
                            "，它是父页面。",
                        ],
                        [
                            "目录存在但没有 ",
                            ui.code("index.py"),
                            " 时，不回退到同名 ",
                            ui.code("foo.py"),
                            "。",
                        ],
                        [
                            "别名：",
                            ui.code("/showcase/index"),
                            "、",
                            ui.code("/showcase/guide/index"),
                            " 等归一到页面 key，权限与高亮一致。",
                        ],
                    ]
                ),
            ),
            title="规则",
            subtitle="URL 与目录一一对应",
        ),
        ui.card(
            ui.prose(
                ui.title("菜单与面包屑", level=3, size="sm"),
                ui.list_items(
                    [
                        [
                            ui.code("sub"),
                            " 列出子目录名；三级页面放在二级页面目录下即可。",
                        ],
                        [
                            ui.code("order"),
                            " 控制同层排序；",
                            ui.code("icon"),
                            " 使用 sys 共享图标名。",
                        ],
                        [
                            ui.code("roles"),
                            " 精确匹配：",
                            ui.code("/admin"),
                            " 仅 system/admin，",
                            ui.code("/developer"),
                            " 仅 developer/user；其他角色菜单隐藏、直接访问 403。",
                        ],
                        [
                            ui.code("menu: false"),
                            " 不进侧栏（登录/退出/404）；账户在 example 中进菜单（order 900）。",
                        ],
                        ["面包屑由当前页面轨迹生成：首页 / 示例 / 接入指南 / 路由与菜单。"],
                        [
                            "侧栏与面包屑在 ",
                            ui.code("sys/admin/menu.py"),
                            " 与 ",
                            ui.code("head.py"),
                            " 统一渲染。",
                        ],
                    ]
                ),
            ),
            title="菜单生成",
            subtitle="PAGE.sub + 目录",
        ),
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    code = (
        "# example 的菜单（PAGE 自动扫描，不需要注册表）\n"
        'PAGE = {"name": "示例", "icon": "list", "order": 30, "sub": ["guide"]}\n'
        "# guide/index.py\n"
        'PAGE = {"name": "接入指南", "icon": "info", "order": 10, '
        '"sub": ["steps", "routes", "faq"]}'
    )
    how = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    [
                        "新增三级页面：在 ",
                        ui.code("showcase/guide/"),
                        " 下建目录并写 ",
                        ui.code("index.py"),
                        "，再把目录名加入父页面的 ",
                        ui.code("sub"),
                        "；无需修改 sys。",
                    ],
                )
            ),
            ui.code_block(code, label="新增三级页面"),
            gap="sm",
        ),
        title="如何扩展",
        subtitle="只改 example 自己的页面",
    )
    return ui.stack(header, intro, table, rules, how, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /showcase/guide/routes。Handle GET /showcase/guide/routes."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
