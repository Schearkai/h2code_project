"""
# UI 图标 / UI icons

读取共享 SVG 图标目录并按名称生成内联图标；找不到时回退到默认图标。
Loads shared SVG icons and renders inline icon markup with a fallback.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .base import SafeHtml, esc

ICON_DIR = Path(__file__).resolve().parent.parent.parent / "http" / "static" / "icons"
FALLBACK_ICON = "file"


def _icon_files() -> frozenset[str]:
    """# 共享图标文件名集合（内部；每次读取目录，新增 SVG 无需重启/重新加载）。Shared icon file stems (fresh)."""
    try:
        return frozenset(path.stem for path in ICON_DIR.glob("*.svg") if path.is_file())
    except OSError:
        return frozenset()


def icon_names() -> list[str]:
    """# 共享图标名（排序）。Sorted shared icon names."""
    return sorted(_icon_files())


def icon(name: Any, *, size: str = "", label: str | None = None, extra: str = "") -> str:
    """
    # 内联 SVG 图标 / Inline SVG icon

    ## Args
    ```
    name (Any): # 图标名；缺失/非法回退 file。Icon name; falls back to file.
    size (str): # 可选尺寸 sm/lg/xl。Optional size sm/lg/xl.
    label (str | None): # 可访问名称；None 为装饰性 aria-hidden。Accessible label; None = decorative.

    ## Returns
    ```
    str: # <svg class="icon ..."> HTML。Inline SVG icon HTML.
    ```
    """
    raw = str(name or "").strip().lower()
    safe = raw if re.fullmatch(r"[a-z0-9-]+", raw or "") and raw in _icon_files() else FALLBACK_ICON
    classes = ["icon", f"icon-{safe}"]
    if size in {"sm", "lg", "xl"}:
        classes.append(f"icon-{size}")
    if extra:
        classes.extend(part for part in extra.split() if part)
    attrs = f' role="img" aria-label="{esc(label)}"' if label else ' aria-hidden="true"'
    try:
        text = (ICON_DIR / f"{safe}.svg").read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    body = text.replace('stroke="#000"', 'stroke="currentColor"').replace(
        'fill="#000"', 'fill="currentColor"'
    )
    if body.startswith("<svg "):
        return SafeHtml(body.replace("<svg ", f'<svg class="{" ".join(classes)}"{attrs} ', 1))
    return SafeHtml(f'<span class="{" ".join(classes)}"{attrs}></span>')
