"""
# 三级菜单：三级「接入步骤」 / Three-level menu: level 3 "Integration steps"

GET /showcase/guide/steps：三级菜单示例的第三级页面；展示从 config/入口到页面、登录、静态资源与
测试的六步接入清单，附最小代码与文件表。
GET /showcase/guide/steps: level 3 of the three-level menu example; six steps from config/entry to
pages, login, assets and tests, with minimal code and a file table.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "接入步骤", "icon": "list", "order": 10}


def _content(ctx: Any, request: Any) -> str:
    """# 生成三级「接入步骤」页内容。Build the level-3 steps page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "接入步骤",
        subtitle="三级页面 · 从零写一个接入共享壳的页面：配置 → 入口 → PAGE → 内容 → 登录/资源 → 测试。",
        icon_name="list",
        actions=[
            ui.button(
                "路由与菜单",
                variant="secondary",
                size="sm",
                icon_name="grid",
                href="/showcase/guide/routes",
            ),
        ],
    )
    intro = ui.alert(
        "你在三级菜单的第三级（示例 → 接入指南 → 接入步骤）。以下六步在 example 中已实际落地；"
        "新增页面时按同样方式即可，不需要改 sys 的页面代码。",
        tone="info",
    )
    steps = ui.stack(
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("1. 写项目配置"),
                            "：",
                            ui.code("config.json"),
                            " 声明入口类与 ",
                            ui.code("settings.ui"),
                            "；",
                            ui.code("local_auth=true"),
                            " 让登录/退出/账户 URL 指向本项目。",
                        ],
                    )
                ),
                ui.code_block(
                    '{\n  "entry": {"module": "example", "class": "Example"},\n'
                    '  "settings": {"ui": {"title": "H2Code 示例", "local_auth": true}}\n}',
                    label="project/example/config.json（片段）",
                ),
                gap="sm",
            ),
            title="步骤 1 · 项目配置",
            subtitle="入口、标题与本地登录开关",
        ),
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("2. 声明 HTTP 入口"),
                            "：",
                            ui.code("example.py"),
                            " 只声明 ",
                            ui.code("HttpServer"),
                            " 与端口（默认 ",
                            ui.code("0.0.0.0:50501"),
                            "）；测试用 ",
                            ui.code("H2CODE_EXAMPLE_HOST/PORT"),
                            " 覆盖为 ",
                            ui.code("127.0.0.1"),
                            " 与 ",
                            ui.code("0"),
                            "。",
                        ],
                    )
                ),
                ui.code_block(
                    "self.servers = [\n"
                    '    HttpServer("http", host=host, port=port, root="http", static="/static/")\n'
                    "]",
                    label="project/example/example.py（片段）",
                ),
                gap="sm",
            ),
            title="步骤 2 · 入口与端口",
            subtitle="默认 50501；环境变量覆盖供测试",
        ),
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("3. 写页面文件"),
                            "：在 ",
                            ui.code("http/"),
                            " 下创建页面，声明 ",
                            ui.code("PAGE"),
                            "（name/icon/order/sub/menu/roles）并实现 ",
                            ui.code("handler"),
                            "；角色页示例：",
                            ui.code("/admin"),
                            "（system/admin）与 ",
                            ui.code("/developer"),
                            "（developer/user）；目录即路由，",
                            ui.code("sub"),
                            " 决定子菜单。",
                        ],
                    )
                ),
                ui.code_block(
                    'PAGE = {"name": "接入步骤", "icon": "list", "order": 10}\n\n'
                    "async def handler(ctx, request):\n"
                    '    page = ctx.module.load_module("sys/admin/page")\n'
                    "    return page.render(ctx, request, PAGE, _content)",
                    label="http/showcase/guide/steps/index.py（片段）",
                ),
                gap="sm",
            ),
            title="步骤 3 · PAGE 与内容",
            subtitle="只写自己的页面",
        ),
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("4. 复用壳与登录"),
                            "：",
                            ui.code("page.render"),
                            " 完成鉴权/403/拼装；头部、侧栏、底部、主题与图标来自 ",
                            ui.code("sys/admin"),
                            "。登录页、退出页与账户页放在本项目的 ",
                            ui.code("http/login.py"),
                            "、",
                            ui.code("logout.py"),
                            "、",
                            ui.code("account.py"),
                            "，API 委托给 ",
                            ui.code("sys/admin/service"),
                            "（共用账号/会话）。",
                        ],
                    )
                ),
                ui.code_block(
                    "# 登录页不走 auth 守卫；已登录会重定向到安全 next\n"
                    "return page.render(ctx, request, PAGE, _content, auth=False)\n\n"
                    "# 其他项目需要自己的登录时：settings.ui.local_auth = true",
                    label="本地登录与页面守卫",
                ),
                gap="sm",
            ),
            title="步骤 4 · 登录与共享壳",
            subtitle="登录在 example；账号由 H2Code 统一认证",
        ),
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("5. 静态资源"),
                            "：共享 CSS/JS/图标继续从 sys 加载；example 自己的 K 线 vendor、",
                            ui.code("kline.css"),
                            "、",
                            ui.code("math.js"),
                            "、",
                            ui.code("pages/kline.js"),
                            " 与示例图片放在 ",
                            ui.code("project/example/http/static/"),
                            "。",
                            ui.code("head.py"),
                            " 会自动加载项目本地的 ",
                            ui.code("css/project.css"),
                            " 与 ",
                            ui.code("css/kline.css"),
                            "。",
                        ],
                    )
                ),
                ui.code_block(
                    "project/example/http/static/\n"
                    "├── css/kline.css\n"
                    "├── js/math.js\n"
                    "├── js/pages/kline.js\n"
                    "├── vendor/lightweight-charts/  # Apache-2.0 + LICENSE\n"
                    "└── images/sample-pattern-*.svg",
                    label="example 本地静态资源",
                ),
                gap="sm",
            ),
            title="步骤 5 · 静态资源",
            subtitle="公共资源走 sys，示例资源放本地",
        ),
        ui.card(
            ui.stack(
                ui.prose(
                    ui.text(
                        [
                            ui.strong("6. 测试与验收"),
                            "：",
                            ui.code("tests/unit/test_example.py"),
                            " 覆盖本地登录页、登录/退出、UI 组件、K 线资源、三级菜单与别名、"
                            "sys 移除页面 404、sys 的 developer/user 仅 403 等；文档同步到 ",
                            ui.code("docs/project/EXAMPLE.md"),
                            "。",
                        ],
                    )
                ),
                ui.code_block(
                    "H2CODE_EXAMPLE_PORT=0 .venv/bin/python -m pytest "
                    "tests/unit/test_example.py -q\n"
                    ".venv/bin/python -m pytest tests/unit -q",
                    label="运行测试",
                ),
                gap="sm",
            ),
            title="步骤 6 · 测试与文档",
            subtitle="真实 init 端到端 + 静态门禁",
        ),
        gap="lg",
    )
    facts = ui.grid(
        ui.stat("默认端口", "50501", hint="0.0.0.0；test 用 0", icon_name="server"),
        ui.stat("登录页", "/login", hint="auth=False；本地渲染", icon_name="login"),
        ui.stat(
            "页面数",
            "23",
            hint="首页/UI/表单示例/K线/示例/通信测试/管理页/开发者页/登录/退出/账户/404/API",
            icon_name="files",
        ),
        ui.stat("壳复用", "sys/admin", hint="head/menu/tail/page/frame", icon_name="components"),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    return ui.stack(header, intro, facts, steps, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /showcase/guide/steps。Handle GET /showcase/guide/steps."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
