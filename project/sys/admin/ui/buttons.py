"""
# UI 按钮 / UI buttons

统一按钮样式（primary/secondary/ghost/danger，尺寸、图标、链接按钮）。
Consistent button styles with variants, sizes, icons and link buttons.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from .base import SafeHtml, esc
from .icons import icon


def button(
    label: str,
    *,
    variant: str = "primary",
    size: str = "md",
    icon_name: str | None = None,
    href: str | None = None,
    attrs: str = "",
    class_name: str = "",
) -> str:
    """# 按钮或链接按钮 / Button or link button."""
    classes = ["btn", f"btn-{variant}", f"btn-{size}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    glyph = f"{icon(icon_name)} " if icon_name else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    if href is not None:
        return SafeHtml(
            f'<a class="{" ".join(classes)}" href="{esc(href)}"{extra}>{glyph}{esc(label)}</a>'
        )
    type_attr = "" if "type=" in attrs else ' type="button"'
    return SafeHtml(
        f'<button class="{" ".join(classes)}"{type_attr}{extra}>{glyph}{esc(label)}</button>'
    )


def form_button(
    label: str,
    action: str,
    *,
    variant: str = "primary",
    size: str = "md",
    icon_name: str | None = None,
    attrs: str = "",
    class_name: str = "",
    form_class: str = "logout-form",
) -> SafeHtml:
    """# 表单提交按钮（POST 动作，如退出登录）。Submit button inside a POST form."""
    classes = ["btn", f"btn-{variant}", f"btn-{size}"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    glyph = f"{icon(icon_name)} " if icon_name else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<form class="{esc(form_class)}" method="post" action="{esc(action)}">'
        f'<button class="{" ".join(classes)}" type="submit"{extra}>'
        f"{glyph}{esc(label)}</button></form>"
    )
