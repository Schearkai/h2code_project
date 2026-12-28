"""
# 示例 UI 组件参考页 / Example UI kit page

GET /ui-kit：example 的 14 个分区集中展示布局、按钮、图片、表格、表单/高级控件、图标、导航、反馈/浮层、列表/时间线、
卡片与代码等组件样式与可复制代码；作为其他项目写内容时的样式参考。交互由公共 ui.js 的 data-* 约定
驱动，无内联脚本。
GET /ui-kit: 14 sections covering layout, buttons, images, tables, forms/advanced controls, icons,
navigation, feedback/overlays, lists/timeline, cards and code, with copyable snippets; a style
reference for other projects' content. Interactions use the shared ui.js data-* behaviour.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "UI 组件", "icon": "components", "order": 10}


def _colors(ui: Any) -> str:
    """# 色彩 token 展示。Color token swatches."""
    tokens = [
        ("--bg", "页面背景", "bg"),
        ("--surface", "卡片/表面", "surface"),
        ("--surface-2", "次级表面", "surface-2"),
        ("--text", "正文", "text"),
        ("--text-muted", "次要文本", "text-muted"),
        ("--border", "边框", "border"),
        ("--primary", "主色（黑/白）", "primary"),
        ("--success", "成功", "success"),
        ("--warning", "警告", "warning"),
        ("--danger", "危险", "danger"),
        ("--info", "信息", "info"),
        ("--chart-up", "K 线涨", "chart-up"),
        ("--chart-down", "K 线跌", "chart-down"),
    ]
    cells = "".join(
        '<div class="swatch"><div class="swatch-color sw-' + slug + '"></div>'
        '<div class="swatch-meta"><strong>'
        + ui.esc(label)
        + "</strong><code>"
        + ui.esc(name)
        + "</code></div></div>"
        for name, label, slug in tokens
    )
    return (
        '<div class="swatch-grid">'
        + cells
        + "</div>"
        + ui.code_block(
            ":root { --primary: #111214; --surface: #ffffff; --text: #111214; }\n"
            '[data-theme="dark"] { --primary: #f1f2f4; --surface: #151719; --text: #f1f2f4; }',
            label="tokens.css 片段（完整变量见 static/css/tokens.css）",
        )
    )


def _buttons(ui: Any) -> str:
    """# 按钮示例。Button examples."""
    row = (
        '<div class="demo-row">'
        + ui.button("主要按钮", variant="primary")
        + ui.button("次要按钮", variant="secondary")
        + ui.button("描边按钮", variant="outline")
        + ui.button("幽灵按钮", variant="ghost")
        + ui.button("危险按钮", variant="danger")
        + ui.button("禁用按钮", variant="primary", attrs="disabled")
        + ui.button("加载中", variant="secondary", attrs='class="is-loading"')
        + "</div>"
    )
    sizes = (
        '<div class="demo-row">'
        + ui.button("小按钮", size="sm")
        + ui.button("默认按钮")
        + ui.button("大按钮", size="lg")
        + ui.button("带图标", icon_name="plus")
        + ui.button("图标按钮", variant="secondary", icon_name="refresh", attrs='aria-label="刷新"')
        + '<div class="btn-group">'
        + ui.button("日", variant="secondary", size="sm")
        + ui.button("周", variant="primary", size="sm")
        + ui.button("月", variant="secondary", size="sm")
        + "</div></div>"
    )
    links = (
        '<div class="demo-row">'
        + ui.button("链接按钮", variant="ghost", href="/kline", icon_name="candlestick")
        + '<a class="btn-link" href="/account">账户页链接</a>'
        + "</div>"
    )
    code = (
        '<div class="demo-row">'
        '<button class="btn btn-primary" type="button">主要按钮</button>'
        '<button class="btn btn-secondary btn-sm" type="button">次要按钮</button>'
        '<button class="btn btn-ghost btn-sm" type="button"><span class="icon icon-refresh" '
        'aria-hidden="true"></span>刷新</button>'
        "</div>"
    )
    advanced = (
        '<div class="demo-label">块级、加载、危险描边与图标按钮</div>'
        '<div class="demo-row">'
        '<button class="btn btn-danger-outline" type="button">危险描边</button>'
        '<button class="btn btn-secondary" type="button" disabled>'
        '<span class="spinner" aria-hidden="true"></span>加载中…</button>'
        '<button class="btn btn-primary btn-icon" type="button" aria-label="新增">'
        + ui.icon("plus")
        + "</button>"
        '<button class="btn btn-secondary btn-icon" type="button" aria-label="设置">'
        + ui.icon("settings")
        + "</button>"
        "</div>"
        '<button class="btn btn-secondary btn-block" type="button">'
        + ui.icon("download")
        + "块级按钮（btn-block）</button>"
    )
    return (
        '<div class="demo-col">'
        + row
        + sizes
        + links
        + advanced
        + ui.code_block(code, label="按钮 HTML")
        + "</div>"
    )


def _images(ui: Any) -> str:
    """# 图片与头像示例。Image and avatar examples."""
    gallery = (
        '<div class="gallery">'
        + "".join(
            ui.image(
                f"/static/images/{name}",
                alt,
                class_name="img-rounded img-shadow",
                caption=f"{alt} · 本地 SVG 示例图",
            )
            for name, alt in (
                ("sample-pattern-1.svg", "灰阶抽象 1"),
                ("sample-pattern-2.svg", "布局样例 2"),
                ("sample-pattern-3.svg", "图表样例 3"),
            )
        )
        + "</div>"
    )
    avatars = (
        '<div class="avatar-row">'
        + ui.avatar("H2", size="lg")
        + ui.avatar("管", status=True)
        + ui.avatar("S", size="sm")
        + ui.avatar("", src="/static/images/sample-pattern-2.svg", alt="头像示例")
        + ui.image(
            "/static/images/sample-pattern-3.svg",
            "缩略图示例",
            plain=True,
            class_name="thumb",
        )
        + "</div>"
    )
    styles = (
        '<div class="demo-row">'
        + ui.image(
            "/static/images/sample-pattern-1.svg",
            "描边图片",
            class_name="img-bordered demo-img-bordered",
        )
        + ui.image(
            "/static/images/sample-pattern-2.svg",
            "圆形图片",
            class_name="img-circle demo-img-circle",
        )
        + ui.image(
            "/static/images/sample-pattern-3.svg",
            "封面图片",
            class_name="img-cover demo-img-cover",
        )
        + "</div>"
    )
    code = (
        '<img class="img img-rounded img-shadow" src="/static/images/sample.svg" alt="说明">\n'
        '<span class="avatar avatar-lg">H2</span>\n'
        '<span class="avatar-status"><span class="avatar">管</span></span>'
    )
    extra = (
        '<div class="demo-label">头像组与图片占位</div>'
        '<div class="hstack"><span class="avatar-stack">'
        + ui.avatar("H")
        + ui.avatar("2")
        + ui.avatar("管")
        + ui.avatar("演")
        + '</span><span class="img-placeholder">'
        + ui.icon("image")
        + "<span>图片占位</span></span></div>"
    )
    return (
        '<div class="demo-col">'
        + gallery
        + avatars
        + extra
        + styles
        + ui.code_block(code, label="图片 / 头像 / 缩略图")
        + "</div>"
    )


def _tables(ui: Any) -> str:
    """# 表格示例。Table examples."""
    rows = [
        ("demo", "运行中", "成功", "1,024", '<span class="badge badge-success">RUNNING</span>'),
        ("sys", "运行中", "成功", "5888", '<span class="badge badge-success">RUNNING</span>'),
        ("report", "已停止", "警告", "—", '<span class="badge badge-neutral">STOPPED</span>'),
        ("edge", "失败", "危险", "—", '<span class="badge badge-danger">FAILED</span>'),
    ]
    body = ""
    tone_map = {"成功": "success", "警告": "warning", "危险": "danger"}
    for name, state, tone, port, badge in rows:
        tone_class = tone_map.get(tone, "neutral")
        body += (
            "<tr>"
            f'<td><input type="checkbox" data-row-select aria-label="选择 {ui.esc(name)}"></td>'
            f'<td><span class="project-name">{ui.icon("folder")}'
            f"<span>{ui.esc(name)}</span></span></td>"
            f"<td>{badge}</td>"
            f'<td class="mono">{ui.esc(port)}</td>'
            f'<td><span class="badge badge-{tone_class}">{ui.esc(state)}</span></td>'
            '<td><div class="table-actions">'
            + ui.button("详情", variant="ghost", size="sm", icon_name="eye", href="/ui-kit")
            + ui.button("重载", variant="ghost", size="sm", icon_name="refresh", href="/ui-kit")
            + "</div></td></tr>"
        )
    table = (
        '<div class="table-wrap"><table class="table table-striped" data-table-sortable>'
        "<thead><tr>"
        '<th><input type="checkbox" data-select-all aria-label="全选"></th>'
        "<th data-sort-key>项目</th><th data-sort-key>状态</th><th data-sort-key>端口</th>"
        "<th data-sort-key>结果</th><th>操作</th></tr></thead>"
        f"<tbody>{body}</tbody></table></div>"
    )
    toolbar = (
        '<div class="table-toolbar">'
        '<div class="row"><span class="muted">共 4 条</span>'
        '<span class="badge badge-neutral">点击表头排序</span>'
        '<span class="badge badge-neutral">复选框选择</span></div>'
        '<div class="row">'
        '<input class="input demo-search-input" type="search" '
        'placeholder="搜索（示例）" aria-label="搜索示例">'
        + ui.button("导出", variant="secondary", size="sm", icon_name="download")
        + "</div></div>"
    )
    pagination = ui.pagination(1, 3)
    code = (
        '<div class="table-wrap"><table class="table" data-table-sortable>\n'
        "  <thead><tr><th data-sort-key>项目</th><th data-sort-key>状态</th></tr></thead>\n"
        "  <tbody><tr><td>demo</td><td>RUNNING</td></tr></tbody>\n"
        "</table></div>"
    )
    expandable = (
        '<div class="demo-label">可展开行（data-expand-row）</div>'
        '<div class="table-wrap"><table class="table table-bordered"><thead><tr>'
        '<th scope="col"></th><th scope="col">任务</th><th scope="col">状态</th>'
        "</tr></thead><tbody>"
        '<tr><td><button class="expand-btn" type="button" data-expand-row '
        'aria-expanded="false" aria-label="展开详情">' + ui.icon("chevron-down") + "</button></td>"
        '<td>同步 sys 页面配置</td><td><span class="badge badge-success">完成</span></td></tr>'
        '<tr class="row-detail" hidden><td colspan="3">详情：PAGE 由 ast 扫描，'
        "不执行页面代码；修改后下一次请求生效。</td></tr>"
        '<tr><td><button class="expand-btn" type="button" data-expand-row '
        'aria-expanded="false" aria-label="展开详情">' + ui.icon("chevron-down") + "</button></td>"
        '<td>接入 example 复用页面</td><td><span class="badge badge-info">进行中</span></td></tr>'
        '<tr class="row-detail" hidden><td colspan="3">详情：example 只写 PAGE + 内容，'
        "共享壳、静态资源与会话由 sys 提供。</td></tr>"
        "</tbody></table></div>"
    )
    states = (
        '<div class="demo-label">加载 / 错误 / 空状态</div>'
        '<div class="grid-3">'
        '<div class="demo-box"><div class="table-state"><span class="spinner"></span>'
        "正在加载…</div></div>"
        '<div class="demo-box"><div class="table-state">'
        + ui.icon("alert-circle")
        + '加载失败 <button class="btn btn-ghost btn-sm" type="button" data-toast="已重试（示例）">'
        "重试</button></div></div>"
        '<div class="demo-box"><div class="empty empty-compact">'
        + ui.icon("inbox")
        + '<span class="empty-title">暂无数据</span></div></div></div>'
    )
    return (
        '<div class="demo-col">'
        + toolbar
        + table
        + pagination
        + UI_EMPTY(ui)
        + expandable
        + states
        + ui.code_block(code, label="表格 HTML（data-table-sortable 启用排序）")
        + "</div>"
    )


def UI_EMPTY(ui: Any) -> str:
    """# 空表格与紧凑表格示例（内部）。Empty/compact table examples (internal)."""
    return (
        '<div class="empty"><span class="icon icon-inbox" aria-hidden="true"></span>'
        '<span class="empty-title">暂无数据</span>'
        '<span class="empty-hint">可使用 .empty 结构展示空状态；表格内置 .table-empty。</span></div>'
    )


def _forms(ui: Any) -> str:
    """# 表单与选择框示例。Form and select examples."""
    advanced = (
        '<div class="field"><span class="field-label">开关</span>'
        '<label class="switch"><input type="checkbox" checked><span class="switch-track"></span>'
        "<span>启用通知</span></label></div>"
        '<div class="field"><span class="field-label">复选 / 单选</span><div class="row">'
        '<label class="check"><input type="checkbox" checked>'
        '<span class="check-text">复选项 A</span></label>'
        '<label class="check"><input type="checkbox">'
        '<span class="check-text">复选项 B</span></label>'
        '<label class="check"><input type="radio" name="demo-radio" checked>'
        '<span class="check-text">单选 1</span></label>'
        '<label class="check"><input type="radio" name="demo-radio">'
        '<span class="check-text">单选 2</span></label>'
        "</div></div>"
        '<div class="field span-2"><label class="field-label" for="demo-search">输入组</label>'
        '<div class="input-group"><span class="input-affix">'
        + ui.icon("search")
        + "</span>"
        + ui.input(id="demo-search", name="q", placeholder="搜索关键词…")
        + "</div></div>"
    )
    form = ui.form(
        "demo",
        {},
        "grid",
        data={"data-demo-form": ""},
        fields=[
            {
                "name": "name",
                "label": "文本",
                "id": "demo-name",
                "placeholder": "请输入名称",
                "hint": "普通输入框，支持 required/minlength。",
                "required": True,
            },
            {
                "name": "email",
                "label": "邮箱",
                "type": "email",
                "id": "demo-email",
                "placeholder": "name@example.com",
                "hint": "type=email 由浏览器校验。",
            },
            {
                "name": "password",
                "label": "密码",
                "type": "password",
                "id": "demo-password",
                "placeholder": "至少 8 位",
                "autocomplete": "new-password",
                "minlength": 8,
                "required": True,
                "hint": "点击右侧眼睛切换可见性。",
            },
            {
                "name": "type",
                "label": "选择框",
                "type": "select",
                "id": "demo-select",
                "options": [
                    ("demo", "示例项目"),
                    ("sys", "系统后台"),
                    ("report", "报表服务"),
                ],
                "value": "demo",
                "hint": "原生 select 样式；自定义下拉见下方。",
            },
            {
                "name": "note",
                "label": "多行文本",
                "type": "textarea",
                "id": "demo-note",
                "placeholder": "写点什么…",
                "rows": 3,
                "span": 2,
                "hint": "textarea.input.textarea",
            },
            {"name": "advanced", "type": "custom", "raw": True, "html": advanced},
            {
                "name": "error",
                "label": "错误状态",
                "id": "demo-error",
                "value": "bad value",
                "attrs": 'aria-invalid="true"',
                "error": "请输入合法值（示例错误提示）。",
                "required": True,
            },
            {
                "name": "disabled",
                "label": "禁用",
                "id": "demo-disabled",
                "value": "不可编辑",
                "disabled": True,
                "hint": "disabled 状态：不可编辑、不提交。",
            },
            {
                "name": "readonly",
                "label": "只读",
                "id": "demo-readonly",
                "value": "只读内容",
                "readonly": True,
                "hint": "readonly 状态：可复制、会提交。",
            },
        ],
        submit={"label": "提交校验", "icon_name": "check"},
        actions=ui.button("重置", variant="secondary", attrs='type="reset"'),
    )
    selects = (
        '<div class="demo-grid">'
        + ui.card(
            ui.field(
                "原生多选",
                ui.select(
                    id="demo-multi",
                    name="multi",
                    options=[("a", "选项 A"), ("b", "选项 B"), ("c", "选项 C")],
                    attrs="multiple size=3",
                ),
                for_id="demo-multi",
                hint="select[multiple] 原生控件。",
            ),
            title="选择框",
            subtitle="原生 select（单选/多选）",
        )
        + ui.card(
            '<div class="row">'
            '<div class="dropdown" data-dropdown>'
            '<button class="btn btn-secondary" type="button" data-dropdown-toggle '
            'aria-expanded="false">'
            + ui.icon("filter")
            + '选择操作<span class="icon icon-chevron-down" aria-hidden="true"></span></button>'
            '<div class="dropdown-menu" role="menu">'
            '<button class="dropdown-item" type="button" role="menuitem">'
            + ui.icon("check")
            + "启用</button>"
            '<button class="dropdown-item" type="button" role="menuitem">'
            + ui.icon("pause")
            + "暂停</button>"
            '<div class="divider"></div>'
            '<button class="dropdown-item is-danger" type="button" role="menuitem">'
            + ui.icon("trash")
            + "删除</button>"
            "</div></div>"
            '<span class="muted">自定义下拉菜单（data-dropdown）</span></div>',
            title="下拉菜单",
            subtitle="点击展开，点击外部/Esc 关闭",
        )
        + "</div>"
    )
    code = (
        '<label class="field-label" for="name">名称</label>\n'
        '<input class="input" id="name" name="name" type="text" placeholder="请输入">\n'
        '<div class="form-actions"><button class="btn btn-primary" type="submit">保存</button></div>'
    )
    return (
        '<div class="demo-col">'
        + form
        + selects
        + ui.code_block(code, label="表单 HTML")
        + "</div>"
    )


def _navigation(ui: Any) -> str:
    """# 导航、标签页、分页与提示示例。Navigation/tabs/pagination examples."""
    tabs = (
        "<div data-tabs>"
        '<div class="tabs" role="tablist" aria-label="标签页示例">'
        '<button class="tab is-active" type="button" role="tab" data-tab="overview" '
        'aria-selected="true">概览</button>'
        '<button class="tab" type="button" role="tab" data-tab="logs" '
        'aria-selected="false">日志</button>'
        '<button class="tab" type="button" role="tab" data-tab="settings" '
        'aria-selected="false">设置</button>'
        "</div>"
        '<div class="tab-panel is-active" data-tab-panel="overview" role="tabpanel">'
        '<p class="muted">标签页内容区：切换由 ui.js 的 data-tab / data-tab-panel 驱动。</p></div>'
        '<div class="tab-panel" data-tab-panel="logs" role="tabpanel" hidden>'
        '<p class="muted">日志面板示例。</p></div>'
        '<div class="tab-panel" data-tab-panel="settings" role="tabpanel" hidden>'
        '<p class="muted">设置面板示例。</p></div>'
        "</div>"
    )
    crumbs = (
        '<nav class="breadcrumbs demo-breadcrumbs" aria-label="面包屑示例">'
        '<a class="crumb" href="/">首页</a><span class="crumb-sep">/</span>'
        '<a class="crumb" href="/showcase">示例</a><span class="crumb-sep">/</span>'
        '<span class="crumb-current">关于</span></nav>'
    )
    tooltip = (
        '<span class="tip"><button class="btn btn-secondary btn-sm" type="button">悬停查看提示</button>'
        '<span class="tip-text" role="tooltip">这是一个纯 CSS tooltip；按钮/徽章/表格操作都可以搭配。</span></span>'
    )
    steps = (
        '<div class="demo-label">步骤条</div><div class="steps">'
        '<div class="step is-done"><span class="step-index">'
        + ui.icon("check")
        + '</span><div><div class="step-title">准备</div>'
        '<div class="step-desc">已完成</div></div></div>'
        '<div class="step is-active"><span class="step-index">2</span><div>'
        '<div class="step-title">配置</div><div class="step-desc">当前步骤</div></div></div>'
        '<div class="step"><span class="step-index">3</span><div>'
        '<div class="step-title">完成</div><div class="step-desc">待处理</div></div></div></div>'
    )
    menu = (
        '<div class="demo-label">横向菜单</div>'
        '<nav class="menu-h" aria-label="横向菜单示例">'
        '<a href="#navigation" class="is-active">概览</a><a href="#navigation">监控</a>'
        '<a href="#navigation">日志</a><a href="#navigation">设置</a></nav>'
    )
    pills = (
        '<div class="demo-label">胶囊标签页</div>'
        '<div data-tabs><div class="tabs tabs-pills" role="tablist">'
        '<button class="tab is-active" type="button" role="tab" data-tab="p1" '
        'aria-selected="true">全部</button>'
        '<button class="tab" type="button" role="tab" data-tab="p2" '
        'aria-selected="false">运行中</button>'
        '<button class="tab" type="button" role="tab" data-tab="p3" '
        'aria-selected="false">已停止</button></div>'
        '<div class="tab-panel is-active" data-tab-panel="p1">全部项目：2 个</div>'
        '<div class="tab-panel" data-tab-panel="p2">运行中：demo、sys</div>'
        '<div class="tab-panel" data-tab-panel="p3">已停止：暂无</div></div>'
    )
    return (
        '<div class="demo-col">'
        + tabs
        + steps
        + menu
        + pills
        + crumbs
        + '<div class="demo-row">'
        + tooltip
        + "</div>"
        + ui.code_block(
            '<div data-tabs><div class="tabs">…按钮 data-tab…</div>'
            '<div class="tab-panel" data-tab-panel="overview">…</div></div>',
            label="标签页结构",
        )
        + "</div>"
    )


def _feedback(ui: Any) -> str:
    """# 反馈、浮层、加载与空状态示例。Feedback/overlay examples."""
    alerts = (
        '<div class="demo-col">'
        + ui.alert(
            "普通信息提示：所有页面 API 返回 JSON，错误响应统一为 {ok:false, code, message}。",
            tone="info",
        )
        + ui.alert("成功提示：表单校验通过后的反馈。", tone="success")
        + ui.alert("警告提示：该操作不可撤销，请确认后再提交。", tone="warning")
        + ui.alert("错误提示：请求失败，请检查网络或服务状态。", tone="danger")
        + "</div>"
    )
    badges = (
        '<div class="demo-row">'
        + ui.badge("RUNNING", tone="success")
        + ui.badge("WARNING", tone="warning")
        + ui.badge("FAILED", tone="danger")
        + ui.badge("INFO", tone="info")
        + ui.badge("NEUTRAL")
        + ui.badge("ACCOUNT", tone="accent")
        + "</div>"
    )
    overlays = (
        '<div class="demo-row">'
        '<button class="btn btn-secondary" type="button" data-modal-open="#demo-modal">'
        + ui.icon("maximize")
        + "打开弹窗</button>"
        '<button class="btn btn-secondary" type="button" data-modal-open="#demo-drawer">'
        + ui.icon("panel-left")
        + "打开抽屉</button>"
        '<button class="btn btn-secondary" type="button" data-toast="这是一条成功提示" '
        'data-toast-tone="success">' + ui.icon("success") + "成功 Toast</button>"
        '<button class="btn btn-secondary" type="button" data-toast="这是一条错误提示" '
        'data-toast-tone="error">' + ui.icon("error") + "错误 Toast</button>"
        "</div>"
    )
    loading = (
        '<div class="demo-grid">' + '<div class="demo-box"><div class="demo-label">进度条</div>'
        '<div class="progress" role="progressbar" aria-valuenow="64" '
        'aria-valuemin="0" aria-valuemax="100">'
        '<div class="progress-bar progress-bar-64"></div></div></div>'
        + '<div class="demo-box"><div class="demo-label">加载中</div>'
        '<div class="row"><span class="spinner" aria-hidden="true"></span>'
        '<span class="muted">正在加载…</span></div></div>'
        + '<div class="demo-box"><div class="demo-label">骨架屏</div>'
        '<div class="skeleton skeleton-line skeleton-w72"></div>'
        '<div class="skeleton skeleton-line skeleton-w52 mt-2"></div></div>'
        + '<div class="demo-box"><div class="demo-label">空 / 错误状态</div>'
        + '<div class="empty empty-compact"><span class="icon icon-inbox" '
        'aria-hidden="true"></span><span class="empty-title">暂无数据</span></div></div>' + "</div>"
    )
    notices = (
        '<div class="demo-label">通知卡片（可关闭）</div><div class="notice-list">'
        '<div class="notice notice-success"><span class="notice-icon">'
        + ui.icon("check-circle")
        + '</span><div class="notice-main"><div class="notice-title">配置已保存</div>'
        '<div class="notice-desc">sys 的 PAGE 与主题配置已更新。</div></div>'
        '<button class="notice-close" type="button" data-dismiss aria-label="关闭通知">'
        + ui.icon("close")
        + "</button></div>"
        '<div class="notice notice-warning"><span class="notice-icon">'
        + ui.icon("warning")
        + '</span><div class="notice-main"><div class="notice-title">会话即将过期</div>'
        '<div class="notice-desc">8 小时后需要重新登录。</div></div>'
        '<button class="notice-close" type="button" data-dismiss aria-label="关闭通知">'
        + ui.icon("close")
        + "</button></div>"
        '<div class="notice notice-danger"><span class="notice-icon">'
        + ui.icon("alert-circle")
        + '</span><div class="notice-main"><div class="notice-title">项目重载失败</div>'
        '<div class="notice-desc">配置解析错误 H2-1002，请修复后重试。</div></div>'
        '<button class="notice-close" type="button" data-dismiss aria-label="关闭通知">'
        + ui.icon("close")
        + "</button></div></div>"
    )
    results = (
        '<div class="demo-label">结果页 / 状态页</div><div class="grid-3">'
        '<div class="result result-success"><span class="result-icon">'
        + ui.icon("check")
        + '</span><div class="result-title">操作成功</div>'
        '<div class="result-desc">配置已保存并生效，下一次请求将使用新的 PAGE。</div>'
        '<div class="result-actions">'
        + ui.button("返回首页", variant="secondary", size="sm", attrs='href="/"')
        + "</div></div>"
        '<div class="result"><span class="result-icon">'
        + ui.icon("lock")
        + '</span><div class="result-title">403</div>'
        '<div class="result-desc">没有权限访问该页面，请检查账户或登录状态。</div></div>'
        '<div class="result result-danger"><span class="result-icon">'
        + ui.icon("alert-circle")
        + '</span><div class="result-title">404</div>'
        '<div class="result-desc">页面不存在，或菜单已被移除。</div>'
        '<div class="result-code">H2-7004</div></div></div>'
    )
    rings = (
        '<div class="demo-label">环形进度与加载遮罩</div>'
        '<div class="hstack"><span class="ring ring-25"><span>25%</span></span>'
        '<span class="ring ring-50"><span>50%</span></span>'
        '<span class="ring ring-72"><span>72%</span></span>'
        '<span class="ring ring-90"><span>90%</span></span></div>'
        '<div class="loading-overlay"><span class="spinner"></span>加载中，请稍候…</div>'
    )
    confirm = (
        '<div class="hstack">'
        + ui.button(
            "打开确认框",
            variant="danger",
            icon_name="warning",
            attrs='data-modal-open="#demo-confirm"',
        )
        + '<span class="field-hint">原生 dialog + 危险操作确认</span></div>'
    )
    return (
        '<div class="demo-col">'
        + alerts
        + badges
        + overlays
        + loading
        + notices
        + results
        + rings
        + confirm
        + "</div>"
    )


def _cards(ui: Any) -> str:
    """# 卡片/统计/描述列表示例。Card/stat/kv examples."""
    stats = (
        '<div class="stat-grid">'
        + ui.stat("项目", "2 / 3", hint="运行中 / 全部", icon_name="folder")
        + ui.stat("最近错误", "0", hint="ERROR / CRITICAL", icon_name="error")
        + ui.stat("运行阶段", "RUNNING", hint="run/status.json", icon_name="activity")
        + ui.stat("主进程", "12345", hint="PID", icon_name="server")
        + "</div>"
    )
    card = ui.card(
        '<dl class="kv"><dt>键</dt><dd>值</dd><dt>命名空间</dt><dd class="mono">demo/settings</dd>'
        "<dt>说明</dt><dd>描述列表用于成对信息展示。</dd></dl>",
        title="卡片标题",
        subtitle="卡片副标题说明",
        actions=ui.button("操作", variant="secondary", size="sm", icon_name="external"),
    )
    return stats + card


def _code(ui: Any) -> str:
    """# 代码块与复制示例。Code block and copy examples."""
    snippet = (
        '<div class="alert alert-info">\n'
        '  <span class="icon icon-help" aria-hidden="true"></span>\n'
        "  <span>这是一段可复制的示例 HTML。</span>\n"
        "</div>"
    )
    inline = (
        '<div class="vstack">'
        '<p class="muted">行内代码示例：<code class="inline-code">ctx.module.load_module(...)</code>，'
        '快捷键 <kbd class="kbd">⌘</kbd> + <kbd class="kbd">K</kbd>。</p>'
        '<blockquote class="quote">引用块：页面只负责 PAGE 与内容，'
        "共享壳、认证、静态资源由 sys 提供；其他项目复用时不复制 CSS/JS/图标。</blockquote>"
        "</div>"
    )
    return (
        inline
        + ui.code_block(snippet, label="alert 结构（点击右上角复制）")
        + ui.code_block(
            '<button class="btn btn-primary" type="button">保存</button>\n'
            '<button class="btn btn-secondary" type="button">取消</button>',
            label="按钮结构",
        )
    )


def _layout(ui: Any) -> str:
    """# 布局、栅格与工具栏示例。Layout, grid and toolbar examples."""
    cells = "".join(
        f'<div class="demo-box"><div class="demo-label">栅格 {index}</div>'
        '<div class="skeleton skeleton-line"></div></div>'
        for index in range(1, 5)
    )
    return (
        '<div class="demo-col">'
        '<div class="demo-label">4 列栅格（&lt;900 自动 2 列，&lt;560 单列）</div>'
        f'<div class="grid-4">{cells}</div>'
        '<div class="demo-label">2 列布局与跨列</div>'
        '<div class="grid-2">'
        '<div class="demo-box span-2"><div class="demo-label">span-2 跨两列</div>'
        '<div class="hstack"><span class="badge">标签</span>'
        '<span class="badge badge-info">信息</span>'
        '<span class="badge badge-success">完成</span></div></div>'
        '<div class="demo-box"><div class="demo-label">左栏</div>'
        '<div class="muted small">与右栏等宽，窄屏自动堆叠。</div></div>'
        '<div class="demo-box"><div class="demo-label">右栏</div>'
        '<div class="muted small">grid-2 / grid-3 / grid-4 可组合。</div></div>'
        "</div>"
        '<div class="demo-label">工具栏：搜索 + 筛选 + 操作</div>'
        '<div class="toolbar">'
        '<div class="input-group"><span class="input-affix">'
        + ui.icon("search")
        + '</span><input class="input" type="search" placeholder="搜索项目…" aria-label="搜索"></div>'
        + ui.button("筛选", variant="secondary", size="sm", icon_name="filter")
        + '<span class="badge">2 项</span>'
        + ui.button("刷新", variant="secondary", size="sm", icon_name="refresh")
        + ui.button("新建", size="sm", icon_name="plus")
        + "</div>"
        + ui.code_block('<div class="toolbar">…input + button + badge…</div>', label="工具栏结构")
        + "</div>"
    )


def _advanced_forms(ui: Any) -> str:
    """# 高级表单控件：日期/滑块/上传/标签/强度/多选。Advanced form controls."""
    basics = (
        '<div class="demo-box"><div class="demo-label">日期、时间与数字</div>'
        '<div class="form-grid">'
        '<div class="field"><label class="field-label" for="ui-date">日期</label>'
        '<input class="input" id="ui-date" type="date" value="2026-12-19"></div>'
        '<div class="field"><label class="field-label" for="ui-time">时间</label>'
        '<input class="input" id="ui-time" type="time" value="09:30"></div>'
        '<div class="field"><label class="field-label" for="ui-num">数字</label>'
        '<input class="input" id="ui-num" type="number" min="0" max="100" value="42"></div>'
        '<div class="field"><label class="field-label" for="ui-range">滑块（range）</label>'
        '<input class="range" id="ui-range" type="range" min="0" max="100" value="60"></div>'
        "</div></div>"
    )
    upload = (
        '<div class="demo-box"><div class="demo-label">文件上传与颜色</div><div class="vstack">'
        '<label class="dropzone" for="ui-file">'
        + ui.icon("upload")
        + "<span>点击选择文件，或把文件拖到这里</span>"
        '<span class="file-name" data-file-name>尚未选择文件</span>'
        '<input id="ui-file" type="file" multiple data-file-input></label>'
        '<div class="field"><label class="field-label" for="ui-color">颜色选择</label>'
        '<div class="hstack"><input class="color-picker" id="ui-color" type="color" '
        'value="#111214" aria-label="颜色">'
        '<span class="field-hint">input[type=color] 样式化</span></div></div>'
        '<fieldset class="fieldset"><legend>单选组（fieldset）</legend><div class="row">'
        '<label class="check"><input type="radio" name="ui-plan" checked>'
        '<span class="check-text">标准</span></label>'
        '<label class="check"><input type="radio" name="ui-plan">'
        '<span class="check-text">专业</span></label>'
        "</div></fieldset></div></div>"
    )
    tags = (
        '<div class="demo-box"><div class="demo-label">标签与密码强度</div><div class="vstack">'
        '<div class="field"><span class="field-label">标签（可移除）</span>'
        '<div class="chip-list"><span class="chip">生产'
        '<button class="chip-remove" type="button" data-dismiss aria-label="移除 生产">'
        + ui.icon("close")
        + "</button></span>"
        '<span class="chip">只读</span><span class="chip">H2</span></div></div>'
        '<div class="field"><label class="field-label" for="ui-strength">密码强度（输入试试）</label>'
        '<input class="input" id="ui-strength" type="password" data-strength="#ui-meter" '
        'placeholder="至少 8 位，混合大小写与符号">'
        '<div class="password-meter" id="ui-meter" role="progressbar" aria-label="密码强度" '
        'aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span></span></div></div>'
        '<div class="field has-success"><label class="field-label" for="ui-ok">校验通过</label>'
        '<input class="input" id="ui-ok" type="text" value="h2code" aria-describedby="ui-ok-hint">'
        '<p class="field-hint" id="ui-ok-hint">' + ui.icon("check-circle") + " 用户名可用</p></div>"
        "</div></div>"
    )
    options = "".join(
        f'<label class="multiselect-option"><input type="checkbox" data-multiselect-option '
        f'data-label="{label}">{label}</label>'
        for label in ("查看概览", "管理项目", "查看日志", "修改配置")
    )
    multi = (
        '<div class="demo-box"><div class="demo-label">多选下拉（data-multiselect）</div>'
        '<div class="multiselect" data-multiselect data-placeholder="请选择权限">'
        '<div class="dropdown" data-dropdown>'
        '<button class="btn btn-secondary" type="button" data-dropdown-toggle '
        'aria-expanded="false"><span data-multiselect-summary>请选择权限</span>'
        + ui.icon("chevron-down")
        + "</button>"
        '<div class="dropdown-menu">' + options + "</div></div>"
        '<div class="field-hint">勾选后按钮文本实时更新；点击外部关闭。</div>'
        "</div></div>"
    )
    return '<div class="grid-2">' + basics + upload + tags + multi + "</div>"


def _data_display(ui: Any) -> str:
    """# 列表、时间线、折叠与树形示例。List, timeline, collapse and tree examples."""
    rows = (
        ("管", "管理员登录", "127.0.0.1 · 会话 8 小时", "刚刚"),
        ("系", "项目 sys 启动", "admin · 5888", "2 分钟前"),
        ("演", "项目 demo 重启", "http · 自动端口", "5 分钟前"),
    )
    items = "".join(
        f'<div class="list-item">{ui.avatar(initial)}'
        f'<div class="list-main"><div class="list-title">{title}</div>'
        f'<div class="list-desc">{desc}</div></div>'
        f'<span class="list-meta">{meta}</span></div>'
        for initial, title, desc, meta in rows
    )
    listing = '<div class="list">' + items + "</div>"
    timeline = (
        '<div class="timeline">'
        '<div class="timeline-item is-active"><span class="timeline-dot" aria-hidden="true"></span>'
        '<div class="timeline-time">12-19 00:08</div>'
        '<div class="timeline-title">加载页面</div>'
        '<div class="timeline-desc">读取 PAGE 元数据并渲染共享壳。</div></div>'
        '<div class="timeline-item"><span class="timeline-dot" aria-hidden="true"></span>'
        '<div class="timeline-time">12-19 00:07</div>'
        '<div class="timeline-title">校验会话</div>'
        '<div class="timeline-desc">cookie h2sid 命中共享 temp 会话。</div></div>'
        '<div class="timeline-item"><span class="timeline-dot" aria-hidden="true"></span>'
        '<div class="timeline-time">12-19 00:06</div>'
        '<div class="timeline-title">runtime 启动</div>'
        '<div class="timeline-desc">demo 与 sys 进入 RUNNING。</div></div>'
        "</div>"
    )
    collapse = (
        '<details class="collapse" open><summary>默认展开的折叠项</summary>'
        '<div class="collapse-body">原生 details/summary，无需 JS；适合说明、FAQ 与筛选分组。</div>'
        "</details>"
        '<details class="collapse"><summary>默认收起的折叠项</summary>'
        '<div class="collapse-body">展开状态由浏览器维护，可通过 open 属性控制初始状态。</div>'
        "</details>"
        '<details class="collapse"><summary>带图标的折叠项</summary>'
        '<div class="collapse-body">内容区支持任意 HTML，例如表格、表单或说明文字。</div>'
        "</details>"
    )
    tree = (
        '<div class="tree"><details open><summary>' + ui.icon("folder-open") + " sys</summary>"
        "<details open><summary>" + ui.icon("folder-open") + " http</summary>"
        '<div class="tree-leaf">' + ui.icon("file-text") + " index.py</div>"
        '<div class="tree-leaf">' + ui.icon("file-text") + " kline.py</div>"
        "</details>"
        '<div class="tree-leaf">' + ui.icon("file-text") + " admin/pages.py</div>"
        "</details>"
        "<details><summary>" + ui.icon("folder") + " demo</summary>"
        "<details><summary>" + ui.icon("folder-open") + " http</summary>"
        '<div class="tree-leaf">' + ui.icon("file-text") + " admin/index.py</div>"
        "</details></details></div>"
    )
    return (
        '<div class="vstack">'
        '<div class="grid-2">'
        '<div><div class="demo-label">列表</div>' + listing + "</div>"
        '<div><div class="demo-label">时间线</div>' + timeline + "</div>"
        "</div>"
        '<div class="grid-2">'
        '<div><div class="demo-label">折叠面板</div>' + collapse + "</div>"
        '<div><div class="demo-label">树形结构</div>' + tree + "</div>"
        "</div>"
        "</div>"
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成 UI Kit 页面内容。Build UI kit page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "UI 组件",
        subtitle="14 个分区：色彩/字体/布局/按钮/图片/表格/表单/高级控件/图标/导航/反馈/数据展示/卡片/代码；可直接复制 HTML/class 到页面内容。",
        icon_name="components",
        actions='<a class="btn btn-secondary btn-sm" href="/kline">'
        + ui.icon("candlestick")
        + 'K 线示例</a><a class="btn btn-secondary btn-sm" href="/showcase">&nbsp;'
        + ui.icon("settings")
        + "三级菜单</a>",
    )
    sections = [
        (
            "colors",
            "色彩与主题",
            "黑白灰为骨架，语义色只用于状态/提示/K 线；右上角切换跟随系统/亮色/暗色。",
            _colors(ui),
        ),
        (
            "type",
            "字体与层级",
            "系统字体栈；正文 14px、标题 18/26px；4px 间距基准；圆角 6/8/12/16。",
            '<div class="type-demo"><div class="h1">标题 H1 · 26px</div>'
            '<div class="h2">标题 H2 · 18px</div>'
            '<div class="h3">标题 H3 · 15px</div>'
            '<div class="body">正文 body · 14px，用于页面说明与表格内容。</div>'
            '<div class="small">辅助 small · 12px muted，用于 hint/figcaption。</div></div>'
            '<div class="elevation-grid"><div class="elevation-item shadow-sm">shadow-sm</div>'
            '<div class="elevation-item shadow">shadow</div>'
            '<div class="elevation-item shadow-lg">shadow-lg</div></div>',
        ),
        (
            "layout",
            "布局与栅格",
            "4/2 列栅格、跨列、工具栏、输入组与分组；窄屏自动堆叠为单列。",
            _layout(ui),
        ),
        (
            "buttons",
            "按钮",
            "primary 为黑白主按钮；secondary/outline/ghost/danger；支持尺寸、图标、禁用、loading、块级与描边。",
            _buttons(ui),
        ),
        (
            "images",
            "图片",
            "图片、头像、头像组、缩略图、图库、占位与 figure 说明；示例图均为本地 SVG，无外链。",
            _images(ui),
        ),
        (
            "tables",
            "表格",
            "支持排序、复选框选择、操作列、斑马纹、空状态、分页、横向滚动、可展开行与加载/错误状态。",
            _tables(ui),
        ),
        (
            "forms",
            "表单与选择框",
            "输入框、密码可见性、选择框、下拉菜单、复选/单选、开关、校验态与表单演示。",
            _forms(ui),
        ),
        (
            "advanced-forms",
            "高级表单控件",
            "日期/时间、数字、滑块、颜色、文件上传、标签、密码强度、多选下拉与 fieldset。",
            _advanced_forms(ui),
        ),
        (
            "icons",
            "图标",
            "约 135 个本地线性图标（24 网格 / 1.75px / 圆角），内联 SVG 随 currentColor 与主题变化。",
            '<div class="icon-sizes">'
            + "".join(
                f'<div class="icon-size-item">{ui.icon(name)}<span>{label}</span></div>'
                for name, label in (
                    ("home", "16 / sm"),
                    ("candlestick", "20 / 默认"),
                    ("components", "24 / lg"),
                )
            )
            + "</div>"
            + '<div class="icon-gallery">'
            + "".join(
                f'<div class="icon-cell">{ui.icon(name)}<code>{ui.esc(name)}</code></div>'
                for name in ui.icon_names()
                if name not in {"logo", "favicon"}
            )
            + "</div>"
            + ui.code_block(
                '<span class="icon icon-home" aria-hidden="true"></span>', label="图标用法"
            ),
        ),
        (
            "navigation",
            "导航与标签页",
            "标签页、胶囊标签、步骤条、横向菜单、面包屑、下拉菜单、分页与 tooltip；侧栏导航由当前项目 PAGE 自动生成。",
            _navigation(ui),
        ),
        (
            "feedback",
            "反馈与浮层",
            "alert、badge、toast、通知卡片、确认框、modal、drawer、tooltip、进度环、骨架、空状态与结果页；支持 data-* 驱动。",
            _feedback(ui),
        ),
        (
            "data-display",
            "列表、时间线与折叠",
            "列表、时间线、折叠面板、树形结构与头像组；适合详情、动态与导航信息。",
            _data_display(ui),
        ),
        ("cards", "卡片与统计", "卡片、统计块、描述列表；首页与系统页共用。", _cards(ui)),
        (
            "code",
            "代码与复制",
            "行内代码、kbd、引用块与带复制按钮的代码块（data-copy）；用于文档页/参考页。",
            _code(ui),
        ),
    ]
    nav = (
        '<nav class="ui-kit-nav" aria-label="本页目录">'
        + "".join(f'<a href="#{anchor}">{ui.esc(title)}</a>' for anchor, title, _, _ in sections)
        + "</nav>"
    )
    body = "".join(
        ui.section(title, content, description=desc, id=anchor)
        for anchor, title, desc, content in sections
    )
    dialogs = (
        '<dialog class="modal" id="demo-modal" aria-labelledby="demo-modal-title">'
        '<div class="modal-head"><strong class="modal-title" id="demo-modal-title">弹窗示例</strong>'
        '<button class="icon-btn" type="button" data-modal-close aria-label="关闭">'
        + ui.icon("close")
        + "</button></div>"
        '<div class="modal-body"><p class="muted">原生 dialog + showModal；Esc、点击遮罩或关闭按钮可关闭，'
        "焦点由浏览器约束在弹窗内。</p></div>"
        '<div class="modal-foot">'
        + ui.button("取消", variant="secondary", attrs="data-modal-close")
        + ui.button("确认", icon_name="check", attrs="data-modal-close")
        + "</div></dialog>"
        '<dialog class="drawer" id="demo-drawer" aria-labelledby="demo-drawer-title">'
        '<div class="modal-head"><strong class="modal-title" id="demo-drawer-title">抽屉示例</strong>'
        '<button class="icon-btn" type="button" data-modal-close aria-label="关闭">'
        + ui.icon("close")
        + "</button></div>"
        '<div class="modal-body"><p class="muted">右侧抽屉适合放置筛选、详情与设置表单；内容为演示。</p>'
        '<div class="field mt-4"><label class="field-label" for="drawer-name">名称</label>'
        '<input class="input" id="drawer-name" type="text" placeholder="抽屉内表单"></div></div>'
        '<div class="modal-foot">'
        + ui.button("关闭", variant="secondary", attrs="data-modal-close")
        + ui.button("保存", icon_name="check", attrs="data-modal-close")
        + "</div></dialog>"
        '<dialog class="modal modal-sm" id="demo-confirm" aria-labelledby="demo-confirm-title">'
        '<div class="modal-head"><strong class="modal-title" id="demo-confirm-title">确认操作</strong>'
        '<button class="icon-btn" type="button" data-modal-close aria-label="关闭">'
        + ui.icon("close")
        + "</button></div>"
        '<div class="modal-body"><p class="muted">危险操作确认框示例：确定要重载全部项目吗？'
        "示例项目不会重载 sys；这里仅演示确认框样式。</p></div>"
        '<div class="modal-foot">'
        + ui.button("取消", variant="secondary", attrs="data-modal-close")
        + ui.button("确认重载", variant="danger", icon_name="refresh", attrs="data-modal-close")
        + "</div></dialog>"
    )
    return header + nav + '<div class="stack">' + body + "</div>" + dialogs


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /ui-kit。Handle GET /ui-kit."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
