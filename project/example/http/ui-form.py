"""
# 表单示例页面 / Form demo page

GET /ui-form：project/sys/admin/ui 的声明式表单案例。页面通过 ctx.module.load_module("sys/admin/ui") 调用
ui.form(name, defaults, style, ...)，按表单名称/默认内容/表单形式生成统一表单；展示 profile/password/
user-add 预设、自定义字段、inline 与 auth 形式，并配调用代码。profile/password/user-add 复用
account.js，可直接保存（真实写接口）；反馈/查询/登录块仅样式演示。
GET /ui-form: declarative form case for project/sys/admin/ui. Loads the package through ctx.module
and calls ui.form(name, defaults, style, ...) to render forms from a name, default values and a
style. Shows
profile/password/user-add presets, custom fields, inline and auth styles with call snippets.
profile/password/user-add reuse account.js and are wired to the real APIs; feedback/search/login
blocks are style demos only.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "表单示例", "icon": "form", "order": 15}


def _pair(ui: Any, code: str, rendered: str, *, label: str, subtitle: str = "") -> str:
    """# 左代码右渲染的双栏块。Two-column code + rendered block."""
    code_card = ui.card(
        ui.code_block(code, label=label),
        title="调用代码",
        subtitle=subtitle or "ctx.module.load_module('sys/admin/ui') 后一行生成",
    )
    return ui.grid(code_card, rendered, columns=2)


def _content(ctx: Any, request: Any) -> str:
    """# 生成表单示例页内容。Build the form demo page content."""
    access = ctx.module.load_module("sys/admin/access")
    auth = ctx.module.load_module("sys/admin/auth")
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    user = str(profile.get("username") or state.get("user") or "—")
    role = str(profile.get("role") or "user")
    role_label = str(profile.get("role_label") or "—")
    email = str(profile.get("email") or "")
    phone = str(profile.get("phone") or "")
    base = frame.sys_base(ctx, request)
    header = ui.page_header(
        "表单示例",
        subtitle="project/sys/admin/ui 案例：ui.form(表单名称, 默认内容, 表单形式) 生成统一表单；本页附调用代码。",
        icon_name="form",
        actions=[
            ui.button("UI 组件", variant="secondary", size="sm", icon_name="grid", href="/ui-kit"),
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
        f"当前登录：{user}（{role_label}）。页面先执行 "
        "ui = ctx.module.load_module('sys/admin/ui')，再用 ui.form(...) 声明式生成表单；字段、标签、提示、"
        "错误行、按钮与布局都由 sys/admin/ui 统一输出。profile / password / user-add 三个预设接入了 "
        "account.js，可直接保存（写入真实接口）；反馈、查询、登录块为表单形式演示，按钮不提交。",
        tone="info",
    )
    profile_code = (
        'ui = ctx.module.load_module("sys/admin/ui")\n'
        'ui.form("profile", {"email": "admin@example.com", "phone": ""}, "grid")'
    )
    profile_form = ui.form(
        "profile",
        {"email": email or "admin@example.com", "phone": phone},
        "grid",
    )
    password_code = (
        'ui.form("password", style=' + '"stack",\n'
        '         subtitle="当前登录：admin · 账号密码在 sys 与接入项目间通用")'
    )
    password_form = ui.form(
        "password",
        {},
        "stack",
        subtitle=f"当前登录：{user} · 账号密码在 sys 与接入项目间通用",
    )
    if role in {"system", "admin"}:
        assignable = auth.assignable_roles(role, user)
        role_options = [(name, auth.ROLE_LABELS[name]) for name in assignable]
        if "system" in assignable:
            role_hint = (
                f"system 用户最多 {auth.SYSTEM_USER_LIMIT} 个（含内置 admin）；"
                "仅 admin 可创建/删除 system 用户"
            )
        elif role == "system":
            role_hint = (
                f"system 用户最多 {auth.SYSTEM_USER_LIMIT} 个（含内置 admin）；"
                "仅默认 admin 可创建/删除 system 用户"
            )
        else:
            role_hint = "admin 仅可创建 developer / user。"
        add_code = (
            'ui.form("user-add", {"role": "user"}, "grid",\n'
            '         overrides={"role": {"options": ROLE_OPTIONS}})  # 按当前角色过滤可选权限'
        )
        add_form = ui.form(
            "user-add",
            {"role": "user"},
            "grid",
            overrides={"role": {"options": role_options, "hint": role_hint}},
        )
    else:
        add_code = (
            'ui.form("user-add", {"role": "user"}, "grid")  # 仅 system / admin 页面显示\n'
            "# developer / user 不显示添加用户表单（接口同样拒绝 /api/users/add）"
        )
        add_form = ui.alert(
            f"当前账号为 {role_label}：添加用户表单仅 system / admin 可见；developer / user 的 sys 后台"
            "与用户管理接口均为 403。下方自定义字段、查询与登录样式对所有角色可见。",
            tone="info",
        )
    feedback_code = (
        'ui.form("feedback", {"kind": "bug", "agree": True}, "grid",\n'
        '         title="自定义字段（反馈表单）", fields=[\n'
        '             {"name": "name", "label": "姓名", "required": True},\n'
        '             {"name": "kind", "label": "类型", "type": "select",\n'
        '              "options": [("bug", "问题"), ("idea", "建议")]},\n'
        '             {"name": "content", "label": "内容", "type": "textarea",\n'
        '              "rows": 5, "span": 2, "required": True},\n'
        '             {"name": "agree", "type": "checkbox", "label": "同意（演示）"},\n'
        '         ], submit=False, actions=ui.button("演示按钮", attrs="type=button"))'
    )
    feedback_form = ui.form(
        "feedback",
        {"kind": "bug", "agree": True},
        "grid",
        title="自定义字段（反馈表单）",
        subtitle="text / select / textarea / checkbox / hidden；span=2 跨两列；fields 自定义",
        fields=[
            {"name": "name", "label": "姓名", "required": True, "placeholder": "你的称呼"},
            {
                "name": "kind",
                "label": "类型",
                "type": "select",
                "options": [("bug", "问题"), ("idea", "建议"), ("other", "其他")],
                "required": True,
            },
            {
                "name": "content",
                "label": "内容",
                "type": "textarea",
                "rows": 5,
                "span": 2,
                "placeholder": "请描述你遇到的问题或建议",
                "hint": "最多 2000 字；此处仅演示渲染。",
                "maxlength": 2000,
                "required": True,
            },
            {
                "name": "agree",
                "type": "checkbox",
                "label": "我已了解这是演示表单",
                "span": 2,
            },
            {"name": "source", "type": "hidden", "value": "ui-form"},
        ],
        submit=False,
        actions=ui.button("演示按钮", variant="secondary", attrs='type="button"'),
    )
    search_code = (
        'ui.form("quick-search", {"keyword": "示例", "scope": "all"}, "inline",\n'
        '         title="内联表单", fields=[...], submit={"label": "查询（演示）", "attrs": "type=button"})'
    )
    search_form = ui.form(
        "quick-search",
        {"keyword": "示例", "scope": "all"},
        "inline",
        title='内联表单（style="inline"）',
        subtitle="搜索/筛选：字段与按钮同一行，窄屏自动换行；inline 样式新增在 components.css",
        fields=[
            {"name": "keyword", "label": "关键词", "placeholder": "输入关键词"},
            {
                "name": "scope",
                "label": "范围",
                "type": "select",
                "options": [("all", "全部"), ("pages", "页面"), ("docs", "文档")],
            },
        ],
        submit={"label": "查询（演示）", "icon_name": "search", "attrs": 'type="button"'},
    )
    login_code = (
        'ui.form("login", {"username": "admin"}, "auth",\n'
        '         title="登录表单样式", data={"data-next": "/"},\n'
        '         submit={"label": "登录（样式演示）", "icon_name": "login",\n'
        '                 "size": "lg", "class_name": "w-full", "attrs": "type=button"})'
    )
    login_form = ui.form(
        "login",
        {"username": "admin"},
        "auth",
        title="登录表单样式（login 预设 · auth 形式）",
        subtitle="预设 login 自带 auth 字段、错误行与 data-auth-form；真实登录页仍包 auth-card/标题/脚本",
        data={"data-next": "/"},
        submit={
            "label": "登录（样式演示）",
            "icon_name": "login",
            "size": "lg",
            "class_name": "w-full",
            "attrs": 'type="button"',
        },
    )
    media_code = """ui.image("/static/images/sample-pattern-2.svg", "示例图片",
         class_name="img-rounded", caption="ui.image：图片 + 图注")
ui.avatar("管", size="lg")  # 或 src="/static/images/sample-pattern-3.svg"
ui.pagination(2, 5, base_url="/ui-form", query={"tab": "list"})"""
    media_form = ui.card(
        ui.stack(
            ui.row(
                ui.avatar("管", size="lg"),
                ui.avatar("H2"),
                ui.avatar("S", src="/static/images/sample-pattern-3.svg", alt="头像"),
            ),
            ui.image(
                "/static/images/sample-pattern-2.svg",
                "示例图片",
                class_name="img-rounded",
                caption="ui.image：图片 + 图注；ui.avatar：文字或图片头像",
            ),
            ui.pagination(2, 5, base_url="/ui-form", query={"tab": "list"}),
            gap="md",
        ),
        title="标题 / 图片 / 分页组件",
        subtitle=(
            "ui.page_header（页头已用）· ui.image / ui.avatar · "
            "ui.pagination（链接模式；无 base_url 时输出 data-page 按钮）"
        ),
    )
    note = ui.card(
        ui.stack(
            ui.text(
                [
                    ui.strong("本页是统一 UI 库的示例参考页，同一 API 已用于生产页面。"),
                    "sys 与 example 的登录、账户、comm、files、frp、datamanager 表单，以及图片/头像与"
                    "日志分页均已迁到 ",
                    ui.code("sys/admin/ui"),
                    "；表单用 ",
                    ui.code("ui.form(...)"),
                    " 统一生成。布局层（框）用 ",
                    ui.code(
                        "ui.stack / ui.row / ui.grid / ui.actions / "
                        "ui.card / ui.modal / ui.auth_frame"
                    ),
                    "，内容层（字号/语气）用 ",
                    ui.code("ui.title / ui.text / ui.code / ui.kv / ui.result"),
                    "，表单与按钮放进槽位（",
                    ui.code("form="),
                    " / ",
                    ui.code("actions="),
                    "）。",
                ]
            ),
            ui.list_items(
                [
                    [
                        "模块：",
                        ui.code("base/icons/buttons/cards/feedback/titles/images/tables/code/"),
                        ui.code("pagination/forms/layout/typography/states"),
                        " + 入口 ",
                        ui.code("__init__.py"),
                        "；页面只 import 入口。",
                    ],
                    [
                        "预设：",
                        ui.code("login"),
                        "、",
                        ui.code("profile"),
                        "、",
                        ui.code("password"),
                        "、",
                        ui.code("user-add"),
                        "、",
                        ui.code("user-reset"),
                        "；自定义：",
                        ui.code("fields"),
                        " + ",
                        ui.code("overrides"),
                        "。",
                    ],
                    [
                        "形式：",
                        ui.code("stack"),
                        "（默认）、",
                        ui.code("grid"),
                        "（两列 + span=2）、",
                        ui.code("inline"),
                        "、",
                        ui.code("auth"),
                        "；传 ",
                        ui.code("title"),
                        "/",
                        ui.code("subtitle"),
                        " 自动包 ",
                        ui.code("ui.card"),
                        "。",
                    ],
                    [
                        "当前分层重构：sys / example 全部业务页面已改用 layout + typography + "
                        "states/result/modal 等分层组件，页面源码不再出现布局 HTML；",
                        ui.code("ui-kit.py"),
                        " 作为组件目录保留 raw HTML/class 示例；详见 ",
                        ui.code("project/sys/admin/ui/README.md"),
                        "。",
                    ],
                ]
            ),
            gap="md",
        ),
        title="迁移状态与分层设计",
        subtitle="sys/admin/ui 表单与组件",
    )
    script = ui.script(f"{base}/static/js/pages/account.js")
    return ui.stack(
        header,
        intro,
        _pair(ui, profile_code, profile_form, label="预设表单 · profile"),
        _pair(ui, password_code, password_form, label="预设表单 · password"),
        _pair(ui, add_code, add_form, label="预设表单 · user-add"),
        _pair(ui, feedback_code, feedback_form, label="自定义字段 · feedback"),
        _pair(ui, search_code, search_form, label="表单形式 · inline"),
        _pair(ui, login_code, login_form, label="表单形式 · auth"),
        _pair(ui, media_code, media_form, label="标题 / 图片 / 分页"),
        note,
        script,
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /ui-form。Handle GET /ui-form."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
