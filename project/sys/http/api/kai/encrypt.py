"""
# KAI 批量加密 API / KAI batch encryption API

POST /api/kai/encrypt {paths}：仅 system + 同源 JSON；批量加密 root 内任意格式的普通文件，
成功后删除原文件、生成 .kai 并把原始/密文路径记入 data["sys","kai","encrypted"]；逐文件返回
结果，允许部分成功。符号链接、.kai、root 外路径会被拒绝。
POST /api/kai/encrypt {paths}: system only + same-origin JSON; batch-encrypts any regular file
format under root, removes the plaintext, writes .kai and records original/cipher paths under
data["sys","kai","encrypted"]; per-file results allow partial success. Symlinks, .kai and
paths outside root are rejected.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/kai"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/kai/encrypt（仅 system）。Handle POST /api/kai/encrypt (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="KaiService", singleton=True)
    return service.encrypt(ctx, request)
