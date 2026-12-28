"""
# 三级菜单：三级「常见问题」 / Three-level menu: level 3 "FAQ"

GET /showcase/guide/faq：三级菜单示例的第三级页面；回答 example 与 sys 的分工、本地登录/单点登录、
sys 的 developer/user 权限、共享壳/静态资源、端口、测试等问题。
GET /showcase/guide/faq: level 3 of the three-level menu example; answers questions about the
example/sys split, local login/SSO, developer/user access in sys, shared shell/assets, port, tests.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "常见问题", "icon": "info", "order": 30}

_ITEMS = (
    (
        "example 和 sys 是什么关系？",
        "两个独立项目/应用：各自 config、入口、端口、菜单与登录页；example 只写自己的页面内容，"
        "复用 sys 的壳（head/menu/tail/page/frame）、公共静态资源与账号体系。",
    ),
    (
        "为什么登录页在 example，而不是跳 sys？",
        "example 配置了 settings.ui.local_auth = true：登录/退出/账户 URL 指向 example 自己的"
        " /login、/logout、/account；登录页在 example 本地渲染，不跳转 sys。",
    ),
    (
        "为什么在 example 登录后，sys 也处于登录状态？",
        "同一主机不同端口共享 Cookie（Cookie 按主机名，不区分端口）；example 与 sys 使用同一套"
        "H2Code 账号/会话（sys/admin/auth 与 service）。因此是单点登录；如果部署到不同主机，"
        "Cookie 不共享，需要各自登录。",
    ),
    (
        "sys 里 developer/user 为什么看不到页面？",
        "sys 后台已收敛为管理应用：首页/文件管理/DataManager/FRP 设置仅 system 或 system+admin，"
        "账户页仅 system/admin。developer/user 登录 sys 后只显示无权限（403）页，没有可访问的后台"
        "页面；需要看示例请访问 example（50501）的开发者页、通信测试与本地账户页。",
    ),
    (
        "example 的页面权限是什么？",
        "默认页面四角色可访问；角色页精确匹配：/admin 仅 system / admin，/developer 仅 developer / "
        "user。其他角色侧栏不显示，直接访问返回 403；菜单裁剪与 403 由 sys/admin/pages.py 统一处理。",
    ),
    (
        "为什么我看不到管理页 / 开发者页？",
        "角色精确匹配：管理页 /admin 仅 system / admin，开发者页 /developer 仅 developer / user。"
        "admin 可在 sys 账户页创建 developer/user 账号；切换账号登录 example 后菜单会随角色变化。",
    ),
    (
        "为什么表单统一用 sys/admin/ui 的 ui.form？",
        "project/sys/admin/ui 集中提供组件与表单构建：页面只需传表单名称、默认内容与形式（或 fields 自定义字段、"
        "overrides 局部覆盖），由库统一生成 label/输入/提示/错误行/按钮/布局；案例见 /ui-form。"
        "sys/http 与 example/http 的表单/图片/分页已全部迁到 sys/admin/ui，页面不再手写表单 HTML。",
    ),
    (
        "头部/尾部/侧栏需要自己写吗？",
        "不需要。页面调用 sys/admin/page.render；头部、侧栏、底部、主题、图标、登录/退出/账户、"
        "403/404 与面包屑都由 sys 共享壳提供；example 只需提供 PAGE 与内容。",
    ),
    (
        "K 线为什么不在 sys 了？",
        "按需求把 UI 组件、K 线演示和三级菜单案例从 sys 搬到 example；sys 只保留后台管理。"
        "Lightweight Charts vendor、kline.css、math.js、kline.js 与示例图片都在 example 的 static/。",
    ),
    (
        "端口怎么改？",
        "默认监听 0.0.0.0:50501（example.py 常量 DEFAULT_HOST/DEFAULT_PORT）；临时可用环境变量"
        " H2CODE_EXAMPLE_HOST / H2CODE_EXAMPLE_PORT 覆盖（测试用 127.0.0.1 + 0）。sys 仍是 5888。",
    ),
    (
        "为什么 example 的某些路径返回 404？",
        "已注册页面（/、/ui-kit、/ui-form、/kline、/showcase/**、/comm/**、/admin、/developer、"
        "/login、/logout、/account、/404）正常；其他页面路径未命中时由共享壳 404 页"
        "（http/404.py）返回结果页：未登录主按钮「去登录」（回登录页并带 next=/），已登录主按钮"
        "「返回示例首页」+ 按钮「我的账户」。/api/*、/static/* 与非 GET/HEAD 的 404 仍是 JSON"
        "（H2-7004）。",
    ),
    (
        "如何运行测试？",
        "tests/unit/test_example.py 会复制 sys + example 到临时根，用 H2CODE_EXAMPLE_PORT=0"
        " 启动真实 init，验证本地登录、菜单/三级路由、UI 组件、K 线资源与 sys 移除页面；全量测试"
        " .venv/bin/python -m pytest tests/unit -q。",
    ),
)


def _content(ctx: Any, request: Any) -> str:
    """# 生成三级「常见问题」页内容。Build the level-3 FAQ page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "常见问题",
        subtitle="三级页面 · example 与 sys 的分工、登录、权限、资源与测试。",
        icon_name="info",
        actions=[
            ui.button(
                "接入步骤",
                variant="secondary",
                size="sm",
                icon_name="list",
                href="/showcase/guide/steps",
            ),
        ],
    )
    intro = ui.alert(
        "你在三级菜单的第三级（示例 → 接入指南 → 常见问题）。",
        tone="info",
    )
    items = [
        ui.disclosure(
            question,
            ui.text(answer),
            open=True,
            class_name="faq-item",
            body_class="faq-answer prose",
        )
        for question, answer in _ITEMS
    ]
    faq = ui.card(
        ui.stack(*items, gap="sm", class_name="faq-list"),
        title="FAQ",
        subtitle="12 个常见问题",
    )
    links = ui.card(
        ui.prose(
            ui.text(
                [
                    "继续阅读：",
                    ui.link("接入步骤", "/showcase/guide/steps"),
                    " · ",
                    ui.link("路由与菜单", "/showcase/guide/routes"),
                    " · ",
                    ui.link("返回示例", "/showcase"),
                    " · ",
                    ui.link("UI 组件", "/ui-kit"),
                    " · ",
                    ui.link("K 线", "/kline"),
                    " · ",
                    ui.link("我的账户", "/account"),
                ]
            )
        ),
        title="相关入口",
        subtitle="三级菜单与示例页面",
    )
    return ui.stack(header, intro, faq, links, gap="lg")


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /showcase/guide/faq。Handle GET /showcase/guide/faq."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
