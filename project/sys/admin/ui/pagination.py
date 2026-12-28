"""
# UI 分页 / UI pagination

统一分页导航：复用 .pagination/.page-btn 样式；支持链接模式（base_url + query，服务端分页）与按钮模式
（无 base_url，输出 data-page 供 JS 驱动），带首页/末页、当前页、省略号、上一页/下一页与页码信息。
Unified pagination: link mode (base_url + query) and button mode (data-page for JS), with
first/last, current page, ellipsis, prev/next and page summary.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import SafeHtml, esc


def _page_href(base_url: str, query: Mapping[str, Any], page: int) -> str:
    """# 生成分页链接（内部）。Build a page href (internal)."""
    params: list[str] = []
    for key, value in query.items():
        if value is not None and str(value) != "":
            params.append(f"{key}={esc(value)}")
    params.append(f"page={page}")
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}{'&'.join(params)}"


def pagination(
    page: int,
    total_pages: int,
    *,
    base_url: str = "",
    query: Mapping[str, Any] | None = None,
    aria_label: str = "分页",
    show_info: bool = True,
    attrs: str = "",
) -> str:
    """# 生成分页导航。Render pagination navigation.

    Args:
        page: 当前页（1 起）。Current page (1-based).
        total_pages: 总页数。Total pages.
        base_url: 提供时输出链接（服务端分页）；留空输出 data-page 按钮。Provide for links, omit for JS buttons.
        query: 链接保留的查询参数。Query parameters kept in links.
        aria_label: nav 的无障碍标签。Accessible label for nav.
        show_info: 是否显示“第 x / y 页”。Whether to show the page summary.
        attrs: 追加到 nav 的原始属性。Raw nav attributes.

    Returns:
        str: 分页 nav 的 HTML。Pagination nav HTML.
    """
    pages = max(1, int(total_pages or 1))
    current = min(max(1, int(page or 1)), pages)
    query_map = dict(query or {})
    extra = f" {attrs.strip()}" if attrs.strip() else ""

    def item(
        label: str,
        target: int | None,
        *,
        active: bool = False,
        disabled: bool = False,
        aria: str = "",
    ) -> str:
        classes = ["page-btn"]
        if active:
            classes.append("is-active")
        if disabled:
            classes.append("is-disabled")
        aria_bits = f' aria-label="{esc(aria)}"' if aria else ""
        if active:
            aria_bits += ' aria-current="page"'
        joined = " ".join(classes)
        if base_url and not disabled and target is not None:
            href = esc(_page_href(base_url, query_map, target))
            return f'<a class="{joined}" href="{href}"{aria_bits}>{label}</a>'
        if disabled or target is None:
            return f'<span class="{joined}" aria-disabled="true"{aria_bits}>{label}</span>'
        return (
            f'<button class="{joined}" type="button" data-page="{target}"{aria_bits}>'
            f"{label}</button>"
        )

    numbers: list[int] = list(range(1, pages + 1))
    if pages > 7:
        window = sorted({1, pages, current - 1, current, current + 1})
        window = [value for value in window if 1 <= value <= pages]
        numbers = []
        last = 0
        for value in window:
            if value - last > 1:
                numbers.append(-1)
            numbers.append(value)
            last = value
    parts: list[str] = [
        '<nav class="pagination" aria-label="' + esc(aria_label) + '"' + extra + ">"
    ]
    if show_info:
        parts.append(f'<span class="pagination-info">第 {current} / {pages} 页</span>')
    parts.append(item("‹", current - 1, disabled=current <= 1, aria="上一页"))
    for value in numbers:
        if value == -1:
            parts.append('<span class="page-ellipsis" aria-hidden="true">…</span>')
        else:
            parts.append(item(str(value), value, active=value == current))
    parts.append(item("›", current + 1, disabled=current >= pages, aria="下一页"))
    parts.append("</nav>")
    return SafeHtml("".join(parts))
