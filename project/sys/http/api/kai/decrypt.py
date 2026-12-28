"""
# KAI 批量解密 API / KAI batch decryption API

POST /api/kai/decrypt {paths}：仅 system + 同源 JSON；按已加密记录还原原始文件名，成功删除
.kai 并移除记录；未记录但以 .kai 结尾的文件按去掉 .kai 还原；逐文件返回结果，允许部分成功。
POST /api/kai/decrypt {paths}: system only + same-origin JSON; restores original names from
encrypted records, removes .kai and its record on success; unrecorded .kai files restore by
dropping .kai; per-file results allow partial success.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/kai"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/kai/decrypt（仅 system）。Handle POST /api/kai/decrypt (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="KaiService", singleton=True)
    return service.decrypt(ctx, request)
