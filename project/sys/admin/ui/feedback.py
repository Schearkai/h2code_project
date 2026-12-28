"""
# UI 提示与徽标 / UI feedback and badges

提示条、状态徽标与弹窗/表单错误行；统一 info/success/warning/danger 语气。
Alert bars, status badges and error lines with consistent tones.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from .base import SafeHtml, esc, render_content
from .icons import icon


def badge(label: Any, *, tone: str = "neutral", class_name: str = "") -> SafeHtml:
    """# 状态徽章 / Status badge."""
    safe_tone = (
        tone if tone in {"neutral", "success", "warning", "danger", "info", "accent"} else "neutral"
    )
    extra = f" {class_name.strip()}" if class_name.strip() else ""
    return SafeHtml(f'<span class="badge badge-{safe_tone}{extra}">{esc(label)}</span>')


def alert(message: str, *, tone: str = "info", title: str | None = None) -> SafeHtml:
    """# 提示条 / Alert banner."""
    safe_tone = tone if tone in {"info", "success", "warning", "danger"} else "info"
    icon_name = {"info": "help", "success": "success", "warning": "warning", "danger": "error"}[
        safe_tone
    ]
    title_html = f'<strong class="alert-title">{esc(title)}</strong>' if title else ""
    return SafeHtml(
        f'<div class="alert alert-{safe_tone}" role="status">{icon(icon_name)}<div>'
        f"{title_html}<span>{esc(message)}</span></div></div>"
    )


def note(
    *children: Any,
    tone: str = "info",
    icon_name: str | None = "info",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 富文本提示框（说明/链路/注意事项）。Rich callout note."""
    safe_tone = tone if tone in {"info", "muted", "warning", "danger", "success"} else "info"
    classes = ["ui-note", f"ui-note-{safe_tone}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    glyph = f'<span class="ui-note-icon">{icon(icon_name)}</span>' if icon_name else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<div class="{" ".join(classes)}"{extra}>{glyph}'
        f'<div class="ui-note-body">{render_content(list(children))}</div></div>'
    )


def error_line(*, id: str = "", attrs: str = "") -> SafeHtml:
    """# 错误提示行（弹窗/非表单场景；表单内错误行由 ui.form 生成）。Inline error line."""
    id_attr = f' id="{esc(id)}"' if id else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<p class="auth-error" role="alert"{id_attr} data-form-error hidden{extra}></p>'
    )
