"""
# UI 表格 / UI tables

统一表格渲染：转义单元格、斑马纹/紧凑等样式与空状态。
Consistent table rendering with escaped cells, styles and empty state support.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .base import SafeHtml, esc


def table(
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    *,
    class_name: str = "",
    attrs: str = "",
    empty: str = "暂无数据",
    tbody_attrs: str = "",
) -> str:
    """# 表格（单元格为受信任 HTML；tbody_attrs 用于 JS 动态行容器 data-*）。Table with trusted HTML cells."""
    classes = ["table"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    head_parts: list[str] = []
    for cell in headers:
        if isinstance(cell, (tuple, list)) and len(cell) >= 2:
            head_parts.append(f"<th {str(cell[1]).strip()}>{esc(cell[0])}</th>")
        else:
            head_parts.append(f"<th>{esc(cell)}</th>")
    head = "".join(head_parts)
    body_rows = ["<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows]
    if not body_rows:
        body_rows = [
            f'<tr><td class="table-empty" colspan="{max(1, len(headers))}">{esc(empty)}</td></tr>'
        ]
    tbody_extra = f" {tbody_attrs.strip()}" if tbody_attrs.strip() else ""
    return SafeHtml(
        f'<div class="table-wrap"><table class="{" ".join(classes)}"{extra}><thead><tr>{head}</tr>'
        f"</thead><tbody{tbody_extra}>{''.join(body_rows)}</tbody></table></div>"
    )
