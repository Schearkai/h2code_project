"""
# UI 图片与头像 / UI images and avatars

图片、图注与头像的统一渲染；样式复用 components.css 的 .img/.avatar/.gallery-item。
Consistent image, caption and avatar rendering using existing .img/.avatar/.gallery-item CSS.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from .base import SafeHtml, esc


def image(
    src: str,
    alt: str = "",
    *,
    caption: str = "",
    class_name: str = "",
    attrs: str = "",
    fallback: bool = True,
    plain: bool = False,
) -> str:
    """# 图片组件（可带图注/回退/无 .img 基类）。Image component with caption/fallback/plain mode."""
    base = "" if plain else "img"
    classes = (base + (" " + class_name.strip() if class_name.strip() else "")).strip()
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    fallback_attr = " data-fallback" if fallback else ""
    tag = f'<img class="{esc(classes)}" src="{esc(src)}" alt="{esc(alt)}"{fallback_attr}{extra}>'
    if caption:
        return SafeHtml(
            f'<figure class="gallery-item">{tag}'
            f'<figcaption class="field-hint">{esc(caption)}</figcaption></figure>'
        )
    return SafeHtml(tag)


def avatar(
    label: str = "",
    *,
    src: str = "",
    alt: str = "",
    size: str = "md",
    status: bool = False,
    class_name: str = "",
) -> str:
    """# 头像组件（文字、图片、尺寸与在线状态）。Avatar with label/image, size and status."""
    classes = ["avatar"]
    if size in {"sm", "lg"}:
        classes.append(f"avatar-{size}")
    if class_name.strip():
        classes.extend(class_name.split())
    if src:
        inner = f'<img src="{esc(src)}" alt="{esc(alt or label)}" data-fallback>'
    else:
        inner = esc(str(label or "?")[:2])
    avatar_html = f'<span class="{esc(" ".join(classes))}">{inner}</span>'
    if status:
        return SafeHtml(f'<span class="avatar-status">{avatar_html}</span>')
    return SafeHtml(avatar_html)
