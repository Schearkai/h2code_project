"""
# 统一 UI 组件库 / Unified UI component library

project/sys/admin/ui/ 按“框 → 内容 → 控件/槽位”分层：
- layout：stack/row/grid/actions/modal/auth_frame/script（先定布局与框）
- typography：title/text/strong/code/link/kv/list_items/prose/divider（内容与字号/语气）
- states：result/empty_state（结果框/空状态，含操作区）
- cards/titles/feedback：card（可插 form/footer/actions）、page_header/section、alert/badge/error_line
- forms：ui.form(name, defaults, style, ...) 预设/自定义字段与弹窗/comm 扩展键
- images/pagination/tables/code/buttons/icons：图片头像、分页、表格、代码块、按钮、图标
页面通过 ctx.module.load_module("sys/admin/ui") 取 ui，只组合组件与内容，不写布局 HTML/class。
Layered UI library: frames (layout) -> content (typography/states) -> controls/slots. Pages compose
components and pass forms/buttons into slots; they never hand-write layout HTML or CSS classes.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from .base import SafeHtml, esc, raw
from .buttons import button, form_button
from .cards import card, stat
from .code import code_block
from .feedback import alert, badge, error_line, note
from .forms import (
    FORM_PRESETS,
    FORM_STYLES,
    check,
    field,
    form,
    form_presets,
    input,
    select,
    textarea,
)
from .icons import icon, icon_names
from .images import avatar, image
from .layout import (
    actions,
    auth_frame,
    disclosure,
    grid,
    icon_templates,
    log_view,
    modal,
    output,
    page_body,
    row,
    script,
    scripts,
    stack,
    stylesheet,
)
from .pagination import pagination
from .states import empty_state, result
from .tables import table
from .titles import page_header, section
from .typography import code, divider, kv, link, list_items, prose, strong, text, title

__all__: list[str] = [
    "FORM_PRESETS",
    "FORM_STYLES",
    "SafeHtml",
    "actions",
    "alert",
    "auth_frame",
    "avatar",
    "badge",
    "button",
    "card",
    "check",
    "code",
    "code_block",
    "disclosure",
    "divider",
    "empty_state",
    "error_line",
    "esc",
    "field",
    "form",
    "form_button",
    "form_presets",
    "grid",
    "icon",
    "icon_names",
    "icon_templates",
    "image",
    "input",
    "kv",
    "link",
    "list_items",
    "log_view",
    "modal",
    "note",
    "output",
    "page_body",
    "page_header",
    "pagination",
    "prose",
    "raw",
    "result",
    "row",
    "script",
    "scripts",
    "section",
    "select",
    "stack",
    "stat",
    "stylesheet",
    "strong",
    "table",
    "text",
    "textarea",
    "title",
]
