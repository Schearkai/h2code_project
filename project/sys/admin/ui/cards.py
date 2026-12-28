"""
# UI 卡片与统计 / UI cards and stats

卡片是“框”：标题/副标题/右上操作 + 内容 + 可插入表单 + 页脚；页面只传内容组件和表单。
Cards are frames: title/subtitle/header actions + body + optional form slot + footer; pages pass
content components and forms, never layout HTML.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from .base import SafeHtml, esc, render_slot
from .icons import icon


def card(
    body: Any = None,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    actions: Any = None,
    form: Any = None,
    footer: Any = None,
    class_name: str = "",
    attrs: str = "",
    title_attrs: str = "",
    bare: bool = False,
) -> SafeHtml:
    """# 卡片框：内容 + 可选表单/页脚/标题操作。Card frame with optional form/footer/header actions."""
    classes = ["card"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    actions_html = ""
    if isinstance(actions, (list, tuple)):
        if actions:
            actions_html = f'<div class="ui-actions">{render_slot(actions)}</div>'
    elif actions:
        actions_html = render_slot(actions)
    head = ""
    if title is not None or subtitle or actions_html:
        sub = f'<p class="card-subtitle">{esc(subtitle)}</p>' if subtitle else ""
        title_extra = f" {title_attrs.strip()}" if title_attrs.strip() else ""
        title_html = f'<h2 class="card-title"{title_extra}>{esc(title)}</h2>' if title else ""
        head = f'<div class="card-head"><div>{title_html}{sub}</div>{actions_html}</div>'
    content = render_slot(body) + render_slot(form) + render_slot(footer)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    body_html = content if bare else f'<div class="card-body">{content}</div>'
    return SafeHtml(f'<section class="{" ".join(classes)}"{extra}>{head}{body_html}</section>')


def stat(
    label: str,
    value: Any,
    *,
    hint: str = "",
    icon_name: str | None = None,
    tone: str = "",
) -> SafeHtml:
    """# 统计卡片 / Stat card."""
    tone_class = f" stat-{tone}" if tone in {"success", "warning", "danger", "info"} else ""
    glyph = f'<span class="stat-icon">{icon(icon_name)}</span>' if icon_name else ""
    hint_html = f'<div class="stat-hint">{esc(hint)}</div>' if hint else ""
    return SafeHtml(
        f'<div class="stat-card{tone_class}"><div class="stat-top"><span class="stat-label">'
        f'{esc(label)}</span>{glyph}</div><div class="stat-value">{esc(value)}</div>'
        f"{hint_html}</div>"
    )
