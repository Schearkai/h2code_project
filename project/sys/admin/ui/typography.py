"""
# UI 内容与字号 / UI typography and content

内容组件：标题、正文、行内代码、强调、链接、键值列表、列表、富文本容器与分隔线。
字号/颜色/字重由组件参数决定，页面只传内容，不写标签和 class。
Content components: titles, text, inline code, strong, links, key-value lists, lists, prose and
dividers. Sizes/tones/weights are component arguments; pages pass content, never tags or CSS.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from .base import SafeHtml, esc, render_content, render_slot
from .icons import icon

_TONES = {"muted", "subtle", "danger", "success", "warning", "info"}
_WEIGHTS = {"medium", "semibold"}
_SIZES = {"xs", "sm", "md", "lg"}
_TITLE_SIZES = {"sm", "md", "lg", "xl"}
_TAGS = {"p", "span", "div"}


def title(
    value: Any,
    *,
    level: int = 2,
    size: str = "md",
    tone: str = "",
    class_name: str = "",
    id: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 标题（字号/语气由参数决定）。Heading with component-owned size/tone."""
    tag = f"h{min(max(int(level), 1), 6)}"
    classes = ["ui-title", f"ui-title-{size if size in _TITLE_SIZES else 'md'}"]
    if tone in _TONES:
        classes.append(f"ui-title-{tone}")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    id_attr = f' id="{esc(id)}"' if id else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<{tag} class="{" ".join(classes)}"{id_attr}{extra}>{render_content(value)}</{tag}>'
    )


def text(
    value: Any,
    *,
    tag: str = "p",
    size: str = "md",
    tone: str = "",
    weight: str = "",
    mono: bool = False,
    class_name: str = "",
    attrs: str = "",
    id: str = "",
) -> SafeHtml:
    """# 文本段落/行内文本（字号、语气、字重、等宽由参数决定）。Text with component-owned style."""
    safe_tag = tag if tag in _TAGS else "p"
    classes = ["ui-text", f"ui-text-{size if size in _SIZES else 'md'}"]
    if tone in _TONES:
        classes.append(f"ui-text-{tone}")
    if weight in _WEIGHTS:
        classes.append(f"ui-text-{weight}")
    if mono:
        classes.append("mono")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    id_attr = f' id="{esc(id)}"' if id else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<{safe_tag} class="{" ".join(classes)}"{id_attr}{extra}>'
        f"{render_content(value)}</{safe_tag}>"
    )


def strong(
    value: Any = "",
    *,
    mono: bool = False,
    class_name: str = "",
    attrs: str = "",
    id: str = "",
) -> SafeHtml:
    """# 强调文本（可带 data-* 钩子，如弹窗里的动态占位）。Strong inline content."""
    classes = ["ui-strong"]
    if mono:
        classes.append("mono")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    id_attr = f' id="{esc(id)}"' if id else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<strong class="{" ".join(classes)}"{id_attr}{extra}>{render_content(value)}</strong>'
    )


def code(value: Any, *, class_name: str = "") -> SafeHtml:
    """# 行内代码。Inline code."""
    classes = ["inline-code"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    return SafeHtml(f'<code class="{" ".join(classes)}">{esc(value)}</code>')


def link(
    label: Any,
    href: str,
    *,
    icon_name: str | None = None,
    class_name: str = "",
    attrs: str = "",
    external: bool = False,
) -> SafeHtml:
    """# 文本链接（可带图标）。Inline link with optional icon."""
    classes = ["ui-link"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    glyph = f"{icon(icon_name)} " if icon_name else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    if external:
        extra += ' target="_blank" rel="noopener noreferrer"'
    return SafeHtml(
        f'<a class="{" ".join(classes)}" href="{esc(href)}"{extra}>{glyph}{esc(label)}</a>'
    )


def kv(items: Iterable[Sequence[Any]], *, class_name: str = "", attrs: str = "") -> SafeHtml:
    """# 键值信息框（dl.kv；值可为组件/文本）。Key-value box (dl.kv; values may be components)."""
    classes = ["kv"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    rows: list[str] = []
    for item in items:
        pair = list(item)
        label = pair[0] if pair else ""
        value = pair[1] if len(pair) > 1 else ""
        rows.append(f"<dt>{esc(label)}</dt><dd>{render_content(value)}</dd>")
    return SafeHtml(f'<dl class="{" ".join(classes)}"{extra}>{"".join(rows)}</dl>')


def list_items(
    items: Iterable[Any],
    *,
    ordered: bool = False,
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 列表（内容组件/文本）。List of content components or text."""
    tag = "ol" if ordered else "ul"
    classes = ["ui-list"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    rows = "".join(f"<li>{render_content(item)}</li>" for item in items)
    return SafeHtml(f'<{tag} class="{" ".join(classes)}"{extra}>{rows}</{tag}>')


def prose(*children: Any, class_name: str = "", attrs: str = "") -> SafeHtml:
    """# 富文本容器（子项应为 text/title/list/code_block 等内容组件）。Prose container of content components."""
    classes = ["prose"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(f'<div class="{" ".join(classes)}"{extra}>{render_slot(children)}</div>')


def divider(*, class_name: str = "") -> SafeHtml:
    """# 分隔线。Divider."""
    classes = ["ui-divider"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    return SafeHtml(f'<hr class="{" ".join(classes)}">')
