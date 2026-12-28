"""
# UI 状态块 / UI state blocks

结果框与空状态：由组件拥有外框、图标、标题、说明、错误码和操作区；页面只传内容与按钮。
Result and empty-state blocks: the component owns frame, icon, title, description, code and actions;
pages provide content and buttons only.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from .base import SafeHtml, esc, render_content, render_slot
from .icons import icon


def result(
    *,
    title: str,
    description: Any = "",
    tone: str = "neutral",
    icon_name: str | None = None,
    code: str = "",
    actions: Any = None,
    class_name: str = "",
) -> SafeHtml:
    """# 结果框（404/成功/警告/空结果）。Result panel for 404/success/warning/empty states."""
    tone_class = f" result-{tone}" if tone in {"success", "danger", "warning", "info"} else ""
    extra = f" {class_name.strip()}" if class_name.strip() else ""
    glyph = f'<span class="result-icon">{icon(icon_name)}</span>' if icon_name else ""
    desc = f'<div class="result-desc">{render_content(description)}</div>' if description else ""
    code_html = f'<div class="result-code">{esc(code)}</div>' if code else ""
    actions_html = ""
    if actions:
        actions_html = f'<div class="result-actions">{render_slot(actions)}</div>'
    return SafeHtml(
        f'<div class="result{tone_class}{extra}">{glyph}'
        f'<div class="result-title">{esc(title)}</div>{desc}{code_html}{actions_html}</div>'
    )


def empty_state(
    title: str,
    *,
    description: Any = "",
    icon_name: str = "inbox",
    actions: Any = None,
    compact: bool = False,
    class_name: str = "",
) -> SafeHtml:
    """# 空状态（可带操作按钮）。Empty state with optional actions."""
    classes = ["empty"]
    if compact:
        classes.append("empty-compact")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    desc = f'<span class="empty-hint">{render_content(description)}</span>' if description else ""
    actions_html = (
        f'<div class="ui-actions ui-actions-center">{render_slot(actions)}</div>' if actions else ""
    )
    return SafeHtml(
        f'<div class="{" ".join(classes)}">{icon(icon_name)}'
        f'<span class="empty-title">{esc(title)}</span>{desc}{actions_html}</div>'
    )
