"""
# 文件管理页面 / File manager page

GET /files：仅 system 权限；浏览 root 内的全部文件/目录（包含隐藏项），支持打开/编辑/保存文本文件、
新建文件/目录、重命名、删除文件/目录。代码编辑器使用本地 vendored CodeMirror 5 + Monokai 主题，
离线无 CDN；路径约束/权限由 /api/files/* 服务端强制。
GET /files: system-only file manager browsing every file/directory under root (hidden entries
included); open/edit/save text files, create files/directories, rename and delete. The code editor
is locally vendored CodeMirror 5 with the Monokai theme (offline); path safety and permissions are
enforced server-side by /api/files/*.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "文件管理", "icon": "files", "order": 40, "roles": ["system"]}

_CM = "/static/vendor/codemirror"


def _templates(ui: Any) -> str:
    """# 动态树节点使用的图标模板。Icon templates for dynamic tree nodes."""
    return ui.icon_templates(
        {
            "chevron": "chevron-right",
            "folder": "folder",
            "folder-open": "folder-open",
            "file": "file-text",
            "edit": "edit",
            "trash": "trash",
            "refresh": "refresh",
            "save": "save",
            "plus": "plus",
            "close": "close",
            "warning": "warning",
        },
        prefix="fm-tpl",
        class_name="fm-templates",
    )


def _assets(ui: Any) -> str:
    """# CodeMirror 本地样式与脚本（Monokai）。Local CodeMirror CSS/JS (Monokai)."""
    stylesheets = (
        f"{_CM}/codemirror.min.css",
        f"{_CM}/theme/monokai.min.css",
        f"{_CM}/addon/dialog/dialog.min.css",
        "/static/css/files.css",
    )
    modes = (
        "python/python.min.js",
        "javascript/javascript.min.js",
        "json/json.min.js",
        "css/css.min.js",
        "xml/xml.min.js",
        "htmlmixed/htmlmixed.min.js",
        "markdown/markdown.min.js",
        "yaml/yaml.min.js",
        "shell/shell.min.js",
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
        "/static/js/pages/files.js",
    )
    return "".join(ui.stylesheet(href) for href in stylesheets) + ui.scripts(*scripts)


def _dialogs(ui: Any) -> str:
    """# 新建/重命名与删除确认对话框。Create/rename and delete-confirm dialogs."""
    entry = ui.modal(
        "fm-entry-dialog",
        "新建",
        size="sm",
        title_attrs="data-fm-entry-title",
        form=ui.form(
            "fm-entry",
            data={"data-fm-entry-form": ""},
            body_class="modal-body",
            actions_class="modal-foot",
            submit_last=True,
            actions=ui.button("取消", variant="secondary", attrs="data-modal-close"),
            submit={"label": "创建", "attrs": "data-fm-entry-submit"},
            error={"attrs": "data-fm-entry-error"},
            fields=[
                {
                    "type": "custom",
                    "raw": True,
                    "html": ui.text(
                        ["位置：", ui.text("/", tag="span", mono=True, attrs="data-fm-entry-dir")],
                        size="sm",
                        tone="muted",
                        class_name="fm-dialog-hint",
                    ),
                },
                {
                    "name": "name",
                    "label": "名称",
                    "id": "fm-entry-name",
                    "placeholder": "文件或目录名称",
                    "required": True,
                    "autocomplete": "off",
                    "attrs": 'spellcheck="false"',
                    "label_attrs": "data-fm-entry-label",
                    "hint_attrs": "data-fm-entry-hint",
                },
            ],
        ),
    )
    delete = ui.modal(
        "fm-delete-dialog",
        "删除文件",
        size="sm",
        title_attrs="data-fm-delete-title",
        body=[
            ui.text(
                [
                    "确定删除 ",
                    ui.text(
                        "",
                        tag="span",
                        mono=True,
                        class_name="fm-delete-path",
                        attrs="data-fm-delete-path",
                    ),
                    " 吗？",
                ]
            ),
            ui.text("删除后无法恢复。", size="sm", tone="muted", attrs="data-fm-delete-hint"),
            ui.error_line(attrs="data-fm-delete-error"),
        ],
        actions=[
            ui.button("取消", variant="secondary", attrs="data-modal-close"),
            ui.button(
                "删除",
                variant="danger",
                icon_name="trash",
                attrs='type="button" data-fm-delete-confirm',
            ),
        ],
    )
    return entry + delete


def _content(ctx: Any, request: Any) -> str:
    """# 生成文件管理页面内容。Build the file manager page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    root = str(ctx.paths.root)
    header = ui.page_header(
        "文件管理",
        subtitle="浏览 root 内的全部目录与文件（含隐藏项）；打开/编辑/保存文本文件、新建文件或目录、"
        "重命名、删除。代码编辑器使用本地 Monokai（离线 CodeMirror）。",
        icon_name="files",
        actions=[
            ui.button(
                "新建文件",
                variant="primary",
                size="sm",
                icon_name="file-plus",
                attrs='data-fm-create="file"',
            ),
            ui.button(
                "新建目录",
                variant="secondary",
                size="sm",
                icon_name="folder",
                attrs='data-fm-create="dir"',
            ),
            ui.button(
                "刷新",
                variant="ghost",
                size="sm",
                icon_name="refresh",
                attrs="data-fm-refresh",
            ),
        ],
    )
    rootbar = ui.row(
        ui.badge("ROOT", tone="accent"),
        ui.code(root, class_name="fm-root-path"),
        ui.text(
            [
                "所有操作仅限该目录内；隐藏文件/目录也会列出；修改 ",
                ui.code("h2code/"),
                " 或入口/config 后需 reload/重启才能生效。",
            ],
            tag="span",
            size="sm",
            tone="muted",
            class_name="fm-root-note",
        ),
        align="center",
        class_name="fm-rootbar",
    )
    tree_head = ui.row(
        ui.stack(
            ui.title("文件目录", level=2, size="sm", class_name="fm-pane-title"),
            ui.text(
                "目录按需加载；点目录名展开，点文件名打开；右侧行内按钮可重命名/删除。",
                size="sm",
                tone="muted",
                class_name="fm-pane-sub",
            ),
            gap="sm",
        ),
        align="start",
        class_name="fm-pane-head",
    )
    target = ui.row(
        ui.text(
            ["新建位置：", ui.text("/", tag="span", mono=True, attrs="data-fm-target")],
            tag="span",
            size="sm",
            tone="muted",
        ),
        ui.text(
            "（选中目录后即在其中新建；选中文件时在其所在目录新建）",
            tag="span",
            size="sm",
            tone="muted",
        ),
        align="center",
        class_name="fm-target",
    )
    tree = ui.log_view(
        attrs='id="fm-tree" data-fm-tree role="tree" aria-label="root 文件树"',
        class_name="fm-tree",
        empty="正在加载目录…",
    )
    tree_card = ui.card(
        [tree_head, target, tree],
        bare=True,
        class_name="fm-pane fm-tree-pane",
        attrs='aria-label="文件目录"',
    )
    file_path = ui.row(
        ui.text("", tag="span", class_name="fm-file-glyph", attrs="data-fm-file-icon"),
        ui.text("未选择文件", tag="span", mono=True, attrs="data-fm-current"),
        ui.text(
            ui.badge("未保存", tone="warning"),
            tag="span",
            attrs="data-fm-dirty hidden",
        ),
        gap="sm",
        class_name="fm-file-path",
    )
    file_meta = ui.stack(
        file_path,
        ui.text(
            "从左侧选择文件开始编辑",
            size="sm",
            tone="muted",
            class_name="fm-file-sub",
            attrs="data-fm-sub",
        ),
        gap="sm",
        class_name="fm-file-meta",
    )
    toolbar = ui.actions(
        ui.button("保存", size="sm", icon_name="save", attrs="data-fm-save disabled"),
        ui.button(
            "重命名",
            variant="secondary",
            size="sm",
            icon_name="edit",
            attrs="data-fm-rename-file disabled",
        ),
        ui.button(
            "删除",
            variant="danger",
            size="sm",
            icon_name="trash",
            attrs="data-fm-delete-file disabled",
        ),
        class_name="fm-toolbar",
    )
    editor_head = ui.row(
        file_meta,
        toolbar,
        align="start",
        class_name="fm-pane-head fm-editor-head",
    )
    empty = ui.stack(
        ui.icon("file-text"),
        ui.text("未打开文件", tag="div", weight="semibold", class_name="empty-title"),
        ui.text(
            "从左侧文件树选择一个文本文件；二进制或超过 256 KB 的文件只能查看信息，不能编辑。",
            tag="div",
            size="sm",
            tone="muted",
            class_name="empty-hint",
        ),
        gap="sm",
        class_name="fm-empty",
        attrs="data-fm-empty",
    )
    readonly = ui.log_view(attrs="data-fm-readonly hidden", class_name="fm-readonly")
    code_editor = ui.textarea(
        id="fm-code",
        name="code",
        class_name="fm-code",
        attrs='data-fm-code spellcheck="false" hidden',
    )
    editor_body = ui.stack(empty, readonly, code_editor, gap="sm", class_name="fm-editor-body")
    statusbar = ui.row(
        ui.text("就绪", tag="span", attrs="data-fm-status"),
        ui.row(
            ui.text("", tag="span", attrs="data-fm-language"),
            ui.text("", tag="span", mono=True, attrs="data-fm-meta"),
            gap="sm",
            class_name="fm-status-right",
        ),
        align="between",
        class_name="fm-statusbar",
    )
    editor_card = ui.card(
        [editor_head, editor_body, statusbar],
        bare=True,
        class_name="fm-pane fm-editor-pane",
        attrs='aria-label="文件编辑器"',
    )
    layout = ui.grid(tree_card, editor_card, columns=2, gap="lg", class_name="fm-layout")
    return _assets(ui) + ui.stack(
        header,
        rootbar,
        _templates(ui),
        layout,
        _dialogs(ui),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 /files 页面请求。Handle the /files page request."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
