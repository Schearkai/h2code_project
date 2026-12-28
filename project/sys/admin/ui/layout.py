"""
# UI 布局框与弹窗 / UI layout frames and dialogs

先定“框”再放内容：stack/row/grid/actions 负责排布，modal 负责弹窗框，auth_frame 负责登录框，script 负责脚本。
页面只选择布局并传入内容/表单/按钮，不写 div/class 结构。
Frame-first layout: stack/row/grid/actions arrange content, modal frames dialogs, auth_frame frames
login, script emits deferred script tags. Pages pass content/forms/buttons, never divs/classes.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import SafeHtml, esc, render_content, render_slot
from .icons import icon

_GAPS = {"sm", "md", "lg", "xl"}
_ALIGNS = {"start", "center", "end", "between"}


def _children(items: tuple[Any, ...]) -> list[Any]:
    """# 展开子项列表（内部）。Flatten child items (internal)."""
    flat: list[Any] = []
    for item in items:
        if isinstance(item, (list, tuple)):
            flat.extend(_children(tuple(item)))
        elif item is not None:
            flat.append(item)
    return flat


def actions(
    *items: Any,
    align: str = "start",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 按钮/操作区（按钮放里面）。Action row for buttons/links."""
    flat = _children(items)
    if not flat:
        return SafeHtml("")
    classes = ["ui-actions", f"ui-actions-{align if align in _ALIGNS else 'start'}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(f'<div class="{" ".join(classes)}"{extra}>{render_slot(flat)}</div>')


def stack(
    *children: Any,
    gap: str = "md",
    id: str = "",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 纵向堆叠框（页面/卡片内容骨架）。Vertical stack frame."""
    classes = ["ui-stack", f"ui-gap-{gap if gap in _GAPS else 'md'}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    id_attr = f' id="{esc(id)}"' if id else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<div class="{" ".join(classes)}"{id_attr}{extra}>{render_slot(_children(children))}</div>'
    )


def row(
    *children: Any,
    gap: str = "sm",
    align: str = "center",
    wrap: bool = True,
    id: str = "",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 横向排列框（图标+文本、头像组、工具条）。Horizontal row frame."""
    classes = [
        "ui-row",
        f"ui-gap-{gap if gap in _GAPS else 'sm'}",
        f"ui-row-{align if align in _ALIGNS else 'center'}",
    ]
    if not wrap:
        classes.append("ui-row-nowrap")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<div class="{" ".join(classes)}"{extra}>{render_slot(_children(children))}</div>'
    )


def grid(
    *children: Any,
    columns: int | str = 2,
    gap: str = "lg",
    id: str = "",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 网格框（2/3/4 列或 auto）。Grid frame."""
    col = str(columns)
    safe_col = col if col in {"2", "3", "4", "auto"} else "2"
    classes = ["ui-grid", f"ui-grid-{safe_col}", f"ui-gap-{gap if gap in _GAPS else 'lg'}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<div class="{" ".join(classes)}"{extra}>{render_slot(_children(children))}</div>'
    )


def modal(
    dialog_id: str,
    title: str,
    *,
    size: str = "",
    body: Any = None,
    form: Any = None,
    actions: Any = None,
    title_attrs: str = "",
    title_id: str = "",
    head_extra: Any = "",
    close_label: str = "关闭",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 弹窗框：标题+关闭按钮，然后插入 body+actions 或 form。Modal frame with body or form slot."""
    classes = ["modal"]
    if size == "sm":
        classes.append("modal-sm")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    safe_title_id = title_id or f"{dialog_id}-title"
    title_extra = f" {title_attrs.strip()}" if title_attrs.strip() else ""
    close_btn = (
        f'<button class="icon-btn" type="button" data-modal-close '
        f'aria-label="{esc(close_label)}">{icon("close")}</button>'
    )
    head = (
        f'<div class="modal-head"><strong class="modal-title" '
        f'id="{esc(safe_title_id)}"{title_extra}>'
        f"{esc(title)}</strong>{close_btn}{render_slot(head_extra)}</div>"
    )
    if form is not None:
        content = render_slot(form)
    else:
        content = f'<div class="modal-body">{render_slot(body)}</div>'
        if actions:
            content += f'<div class="modal-foot">{render_slot(actions)}</div>'
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<dialog class="{" ".join(classes)}" id="{esc(dialog_id)}" '
        f'aria-labelledby="{esc(safe_title_id)}"{extra}>{head}{content}</dialog>'
    )


def auth_frame(
    title: str,
    subtitle: str = "",
    *,
    brand: str = "H2",
    brand_name: str = "",
    hint: Any = None,
    form: Any = None,
    footer: Any = None,
    scripts: Any = None,
    title_id: str = "auth-title",
    class_name: str = "",
) -> SafeHtml:
    """# 登录/认证框（品牌+标题+副标题+hint+表单+页脚+脚本）。Auth frame with form slot."""
    classes = ["auth-card"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    sub = f'<p class="auth-sub">{esc(subtitle)}</p>' if subtitle else ""
    return SafeHtml(
        f'<div class="auth-wrap"><section class="{" ".join(classes)}" '
        f'aria-labelledby="{esc(title_id)}">'
        '<div class="auth-head"><div class="auth-logo">'
        f'<span class="brand-mark" aria-hidden="true">{esc(brand)}</span>'
        f'<span class="brand-name">{esc(brand_name)}</span></div>'
        f'<h1 class="auth-title" id="{esc(title_id)}">{esc(title)}</h1>{sub}</div>'
        f"{render_slot(hint)}{render_slot(form)}{render_slot(footer)}"
        f"</section></div>{render_slot(scripts)}"
    )


def stylesheet(href: str) -> SafeHtml:
    """# 样式表链接（页面按需加载 CSS）。Stylesheet link."""
    return SafeHtml(f'<link rel="stylesheet" href="{esc(href)}">')


def output(content: Any = "", *, attrs: str = "", class_name: str = "") -> SafeHtml:
    """# 输出框（pre，JS 可更新 textContent；如协议结果）。Output pre box."""
    classes = ["ui-output"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(f'<pre class="{" ".join(classes)}"{extra}>{render_content(content)}</pre>')


def log_view(
    *,
    attrs: str = "",
    class_name: str = "",
    empty: str = "",
    tag: str = "div",
) -> SafeHtml:
    """# JS 填充的内容区（日志/设备/列表容器；可带 data-empty）。JS-filled log/list container."""
    safe_tag = tag if tag in {"div", "section", "ul", "ol"} else "div"
    classes = ["ui-log"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    if empty:
        extra += f' data-empty="{esc(empty)}"'
    return SafeHtml(f'<{safe_tag} class="{" ".join(classes)}"{extra}></{safe_tag}>')


def icon_templates(
    mapping: Mapping[str, str],
    *,
    prefix: str = "tpl",
    class_name: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 隐藏图标模板（JS 动态节点用）。Hidden icon templates for dynamic JS nodes."""
    classes = list(class_name.split()) if class_name.strip() else []
    class_attr = f' class="{" ".join(classes)}"' if classes else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    rows = "".join(
        f'<template id="{esc(prefix)}-{esc(key)}">{icon(name)}</template>'
        for key, name in mapping.items()
    )
    return SafeHtml(f"<div{class_attr} hidden{extra}>{rows}</div>")


def disclosure(
    title: str,
    body: Any = None,
    *,
    open: bool = False,
    class_name: str = "",
    body_class: str = "",
    attrs: str = "",
) -> SafeHtml:
    """# 折叠面板（FAQ 等；details/summary）。Disclosure/FAQ item using details/summary."""
    classes = ["ui-disclosure"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    open_attr = " open" if open else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    body_classes = body_class.strip() or "ui-disclosure-body"
    return SafeHtml(
        f'<details class="{" ".join(classes)}"{open_attr}{extra}>'
        f"<summary>{esc(title)}</summary>"
        f'<div class="{esc(body_classes)}">{render_slot(body)}</div></details>'
    )


def page_body(*children: Any, class_name: str = "") -> SafeHtml:
    """# 页面内容框（共享壳内 .page；404 等自定义壳入口用）。Page content frame inside the shared shell."""
    classes = ["page"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    return SafeHtml(f'<div class="{" ".join(classes)}">{render_slot(_children(children))}</div>')


def script(src: str) -> SafeHtml:
    """# 延迟脚本标签（页面 JS 资源）。Deferred script tag."""
    return SafeHtml(f'<script defer src="{esc(src)}"></script>')


def scripts(*srcs: str) -> SafeHtml:
    """# 多个延迟脚本。Multiple deferred script tags."""
    return SafeHtml("".join(f'<script defer src="{esc(src)}"></script>' for src in srcs))
