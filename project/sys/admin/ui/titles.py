"""
# UI 标题与分区 / UI titles and sections

页面主标题（图标/副标题/操作区）与 UI Kit 分区；操作区可传按钮列表。
Page header (icon/subtitle/actions) and UI-kit sections; actions accept a list of buttons.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from .base import SafeHtml, esc, render_content, render_slot
from .icons import icon


def page_header(
    title: str,
    *,
    subtitle: Any = "",
    actions: Any = None,
    icon_name: str | None = None,
) -> SafeHtml:
    """# 页面标题框（标题/副标题/图标/操作按钮）。Page header frame with actions slot."""
    glyph = f'<span class="page-header-icon">{icon(icon_name)}</span>' if icon_name else ""
    sub = f'<p class="page-subtitle">{render_content(subtitle)}</p>' if subtitle else ""
    actions_html = ""
    if actions:
        actions_html = f'<div class="page-actions">{render_slot(actions)}</div>'
    return SafeHtml(
        f'<header class="page-header"><div class="page-heading">{glyph}<div>'
        f"<h1>{esc(title)}</h1>{sub}</div></div>{actions_html}</header>"
    )


def section(title: str, body: Any, *, description: str = "", id: str = "") -> SafeHtml:
    """# UI 区块（UI Kit 用；内容可为组件列表）。Section block for the UI kit."""
    anchor = f' id="{esc(id)}"' if id else ""
    desc = f'<p class="section-desc">{esc(description)}</p>' if description else ""
    return SafeHtml(
        f'<section class="ui-section"{anchor}><div class="ui-section-head"><h2>{esc(title)}</h2>'
        f'{desc}</div><div class="ui-section-body">{render_slot(body)}</div></section>'
    )
