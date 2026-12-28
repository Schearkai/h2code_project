"""
# UI 基础类型与渲染 / UI base types and rendering

SafeHtml 标记组件输出；内容渲染器对普通字符串转义、对 SafeHtml 原样输出。结构槽 render_slot 兼容
过渡期直接传入的受信任 HTML。页面通过组件拼装内容，不再自己拼布局 HTML 与 class。
SafeHtml marks component output; content rendering escapes plain strings and keeps SafeHtml raw.
render_slot accepts trusted legacy HTML during migration. Pages compose components, not HTML.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import html
from typing import Any


class SafeHtml(str):
    """# 受信任的组件 HTML。Trusted component HTML."""


def raw(value: Any = "") -> SafeHtml:
    """# 显式标记受信任原始 HTML（仅组件/特例使用）。Mark trusted raw HTML."""
    return SafeHtml("" if value is None else str(value))


def esc(value: Any) -> SafeHtml:
    """# HTML 转义（文本与属性）。HTML-escape text and attributes."""
    return SafeHtml(html.escape("" if value is None else str(value), quote=True))


def render_content(value: Any) -> str:
    """# 渲染内容：普通字符串转义，SafeHtml 原样，列表递归。Render content."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "".join(render_content(item) for item in value)
    if isinstance(value, SafeHtml):
        return str(value)
    return html.escape(str(value), quote=True)


def render_slot(value: Any) -> str:
    """# 渲染结构槽：SafeHtml/受信任字符串原样，列表递归。Render structural slot."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "".join(render_slot(item) for item in value)
    if isinstance(value, str):
        return str(value)
    return html.escape(str(value), quote=True)
