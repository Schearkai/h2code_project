"""
# 设置 KAI 口令 API / Set KAI passphrase API

POST /api/kai/pass {pass}：仅 system；口令至少 4 个字符、长度不限，存
data["sys","kai","pass"]；已有加密记录时改口令返回 409（需先全部解密）。需同源 JSON。
POST /api/kai/pass {pass}: system only; min 4 chars, no upper limit, stored at
data["sys","kai","pass"]; changing it while encrypted records exist returns 409 (decrypt first).
Requires same-origin JSON.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/kai"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/kai/pass（仅 system）。Handle POST /api/kai/pass (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="KaiService", singleton=True)
    return service.set_pass(ctx, request)
