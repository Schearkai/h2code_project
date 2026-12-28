"""
# UI 代码块 / UI code blocks

代码块展示（带标签与复制按钮，复制逻辑由共享 ui.js 处理）。
Code block with label and copy button; copy behavior is handled by shared ui.js.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from .base import SafeHtml, esc
from .icons import icon


def code_block(code: str, *, label: str = "") -> str:
    """# 代码块（带可选复制按钮）。Code block with optional copy button."""
    label_html = f'<span class="code-label">{esc(label)}</span>' if label else ""
    copy_btn = (
        f'<button class="btn btn-ghost btn-sm code-copy" type="button" data-copy="{esc(code)}">'
        f"{icon('copy')}复制</button>"
    )
    return SafeHtml(
        f'<div class="code-block"><div class="code-head">{label_html}{copy_btn}</div>'
        f"<pre><code>{esc(code)}</code></pre></div>"
    )
