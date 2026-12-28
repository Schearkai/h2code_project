"""
# DataManager 信息浏览页面 / DataManager info browser page

GET /datamanager：仅 system 权限；在线浏览/修改 DataManager 的 data（各项目 data/*.sqlite3 的 kv
字段与 sys/log 日志行）与 temp（Manager 共享内存条目）。顶部显示项目数/data 数据库数/temp 条目数；
项目可展开查看数据库与 temp；kv 字段与 temp 值使用本地 CodeMirror Monokai JSON 编辑器，日志可筛选、
编辑字段、删除行。所有写入走 DataManager/temp 语义或受控 SQLite 事务，服务端强制 system 权限。
GET /datamanager: system-only browser/editor for DataManager data (kv fields and sys/log rows in
project data/*.sqlite3) and Manager shared temp. Shows project/database/temp counts; projects expand
to their databases and temp entries; kv/temp values use a local CodeMirror Monokai JSON editor;
logs can be filtered, edited (allowed columns) and deleted. Writes go through DataManager/temp or
controlled SQLite transactions; permissions are enforced server-side.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "DataManager", "icon": "database", "order": 50, "roles": ["system"]}

_CM = "/static/vendor/codemirror"


def _templates(ui: Any) -> str:
    """# 动态节点图标模板。Icon templates for dynamic nodes."""
    return ui.icon_templates(
        {
            "chevron": "chevron-right",
            "database": "database",
            "key": "key",
            "list": "list",
            "edit": "edit",
            "trash": "trash",
            "plus": "plus",
            "refresh": "refresh",
            "save": "save",
            "close": "close",
            "warning": "warning",
            "folder": "folder-open",
            "log": "file-text",
            "back": "chevron-left",
        },
        prefix="dm-tpl",
        class_name="dm-templates",
    )


def _assets(ui: Any) -> str:
    """# CodeMirror 本地样式与脚本（Monokai）。Local CodeMirror CSS/JS (Monokai)."""
    stylesheets = (
        f"{_CM}/codemirror.min.css",
        f"{_CM}/theme/monokai.min.css",
        f"{_CM}/addon/dialog/dialog.min.css",
        "/static/css/datamanager.css",
    )
    modes = (
        "javascript/javascript.min.js",
        "json/json.min.js",
        "python/python.min.js",
    )
    addons = (
        "addon/edit/matchbrackets.min.js",
        "addon/edit/closebrackets.min.js",
        "addon/search/searchcursor.min.js",
        "addon/search/search.min.js",
        "addon/dialog/dialog.min.js",
        "addon/selection/active-line.min.js",
    )
    scripts = (
        f"{_CM}/codemirror.min.js",
        *(f"{_CM}/mode/{mode}" for mode in modes),
        *(f"{_CM}/{addon}" for addon in addons),
        "/static/js/editor.js",
        "/static/js/pages/datamanager.js",
    )
    return "".join(ui.stylesheet(href) for href in stylesheets) + ui.scripts(*scripts)


def _dialogs(ui: Any) -> str:
    """# 删除确认与日志编辑对话框。Delete-confirm and log-edit dialogs."""
    confirm = ui.modal(
        "dm-confirm-dialog",
        "确认操作",
        size="sm",
        title_attrs="data-dm-confirm-title",
        body=[
            ui.text("确定继续吗？", attrs="data-dm-confirm-text"),
            ui.text("", size="sm", tone="muted", attrs="data-dm-confirm-hint"),
            ui.error_line(attrs="data-dm-confirm-error"),
        ],
        actions=[
            ui.button("取消", variant="secondary", attrs="data-modal-close"),
            ui.button(
                "确认",
                variant="danger",
                icon_name="trash",
                attrs='type="button" data-dm-confirm-ok',
            ),
        ],
    )
    log_meta = ui.text(
        [
            "日志 #",
            ui.text("", tag="span", mono=True, attrs="data-dm-log-id"),
            " · ",
            ui.text("", tag="span", attrs="data-dm-log-ts"),
            "（可编辑级别/项目/编码/消息/上下文；时间、pid、线程、trace 只读）",
        ],
        size="sm",
        tone="muted",
        class_name="dm-log-meta",
    )
    log_form = ui.form(
        "dm-log",
        {},
        "grid",
        data={"data-dm-log-form": ""},
        body_class="modal-body",
        actions_class="modal-foot",
        submit_last=True,
        actions=ui.button("取消", variant="secondary", attrs="data-modal-close"),
        submit={"label": "保存", "icon_name": "save", "attrs": "data-dm-log-submit"},
        error={"attrs": "data-dm-log-error"},
        fields=[
            {"name": "meta", "type": "custom", "raw": True, "html": log_meta},
            {
                "name": "level",
                "label": "级别",
                "type": "select",
                "id": "dm-log-level",
                "options": [
                    ("DEBUG", "DEBUG"),
                    ("INFO", "INFO"),
                    ("WARNING", "WARNING"),
                    ("ERROR", "ERROR"),
                    ("CRITICAL", "CRITICAL"),
                ],
            },
            {
                "name": "project",
                "label": "项目",
                "id": "dm-log-project",
                "placeholder": "sys / example",
            },
            {
                "name": "code",
                "label": "错误码",
                "id": "dm-log-code",
                "placeholder": "H2-xxxx 或留空",
            },
            {
                "name": "message",
                "label": "消息",
                "type": "textarea",
                "id": "dm-log-message",
                "rows": 3,
                "span": 2,
                "class_name": "dm-textarea",
                "attrs": 'spellcheck="false"',
            },
            {
                "name": "context",
                "label": "上下文（JSON 文本，原样保存）",
                "type": "textarea",
                "id": "dm-log-context",
                "rows": 4,
                "span": 2,
                "class_name": "dm-textarea dm-textarea-code",
                "attrs": 'spellcheck="false"',
                "hint": "留空或保持 JSON 文本；不会自动校验/重排。",
            },
        ],
    )
    log_dialog = ui.modal("dm-log-dialog", "编辑日志行", form=log_form)
    return confirm + log_dialog


def _stat_tile(ui: Any, label: str, key: str, hint: str) -> Any:
    """# 统计格（数值由 JS 更新）。Stat tile whose value is filled by JS."""
    return ui.stack(
        ui.text(label, tag="span", size="xs", tone="muted", class_name="dm-stat-label"),
        ui.strong("—", class_name="dm-stat-value", attrs=f'data-dm-count="{key}"'),
        ui.text(hint, tag="span", size="xs", tone="subtle", class_name="dm-stat-hint"),
        gap="sm",
        class_name="dm-stat",
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成 DataManager 信息浏览页面内容。Build the DataManager info browser content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "DataManager 信息浏览",
        subtitle="在线浏览 / 修改 DataManager 的 data（SQLite 持久库）与 temp（Manager 共享内存）。"
        "修改立即作用于运行中的项目，请谨慎操作；仅 system 权限可见。",
        icon_name="database",
        actions=[
            ui.button(
                "刷新",
                variant="ghost",
                size="sm",
                icon_name="refresh",
                attrs="data-dm-refresh",
            )
        ],
    )
    note = ui.note(
        ui.text(
            [
                ui.strong("data"),
                "：项目持久库（",
                ui.code("project/<id>/data/*.sqlite3"),
                "）。可编辑 kv 字段的 JSON 值（保存走 DataManager，保留 JSON 校验与 ",
                ui.code("updated_at"),
                "）；",
                ui.code("sys/log"),
                " 可筛选、编辑允许列、删除行。",
                ui.code("auth"),
                " 库含用户与密码哈希，改错可能导致无法登录。",
            ]
        ),
        ui.text(
            [
                ui.strong("temp"),
                "：Manager 共享内存（会话、日志环、服务器地址、debug 等），不落盘、重启清空；修改/删除会"
                "立即影响运行中的项目（例如删除会话会直接登出、改动日志环会影响日志页）。",
            ]
        ),
        tone="info",
        class_name="dm-note",
    )
    stats = ui.grid(
        _stat_tile(ui, "项目", "projects", "project/ 下的项目"),
        _stat_tile(ui, "data 数据库", "dbs", "data/*.sqlite3"),
        _stat_tile(ui, "temp 条目", "temp", "Manager 共享内存"),
        columns=3,
        gap="sm",
        class_name="dm-stats",
    )
    nav_head = ui.stack(
        ui.title("项目与数据", level=2, size="sm", class_name="dm-card-title"),
        ui.text(
            "点击项目展开/收起；点击数据库或 temp 条目打开；编辑区支持 JSON 与日志行。",
            size="sm",
            tone="muted",
            class_name="dm-nav-sub",
        ),
        gap="sm",
        class_name="dm-nav-head",
    )
    projects = ui.log_view(
        attrs="data-dm-projects",
        class_name="dm-projects",
        empty="正在读取 DataManager…",
    )
    nav = ui.card(
        [nav_head, projects],
        bare=True,
        class_name="dm-nav-card",
        attrs='aria-label="项目、数据库与 temp"',
    )
    pane_title = ui.row(
        ui.text("", tag="span", size="xs", class_name="badge", attrs="data-dm-kind hidden"),
        ui.text(
            "未选择",
            tag="span",
            mono=True,
            class_name="dm-pane-path",
            attrs="data-dm-current",
        ),
        ui.text(
            "未保存",
            tag="span",
            size="xs",
            tone="warning",
            class_name="badge badge-warning",
            attrs="data-dm-dirty hidden",
        ),
        gap="sm",
        class_name="dm-pane-title-wrap",
    )
    toolbar = ui.row(class_name="dm-toolbar", attrs="data-dm-toolbar")
    pane_head = ui.row(pane_title, toolbar, align="between", class_name="dm-pane-head")
    empty = ui.empty_state(
        "选择左侧数据库或 temp 条目",
        description="项目 → data（kv 字段 / 日志行）或 temp 条目；KV 值与 temp 值使用本地 "
        "Monokai JSON 编辑器；日志行支持筛选、编辑与删除。",
        icon_name="database",
        class_name="dm-empty",
    )
    pane_body = ui.stack(empty, gap="sm", class_name="dm-pane-body", attrs="data-dm-body")
    statusbar = ui.row(
        ui.text("就绪", tag="span", attrs="data-dm-status"),
        ui.row(
            ui.text("", tag="span", attrs="data-dm-meta"),
            gap="sm",
            class_name="dm-status-right",
        ),
        align="between",
        class_name="dm-statusbar",
    )
    pane = ui.card(
        [pane_head, pane_body, statusbar],
        bare=True,
        class_name="dm-pane-card",
        attrs='aria-label="DataManager 编辑区"',
    )
    layout = ui.grid(nav, pane, columns=2, gap="lg", class_name="dm-layout")
    return _assets(ui) + ui.stack(
        header,
        note,
        stats,
        _templates(ui),
        layout,
        _dialogs(ui),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 /datamanager 页面请求。Handle the /datamanager page request."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
