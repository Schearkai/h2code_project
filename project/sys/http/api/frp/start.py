"""
# FRP 启动 API / FRP start API

POST /api/frp/start：仅 system 角色 + 同源 JSON 守卫；按已存配置启动 FRP 客户端（未配置 409
H2-7113；启动失败 409 H2-7114；已运行则幂等返回状态）。未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/start: system role + same-origin JSON guard; starts the client from stored config
(not configured 409 H2-7113; start failure 409 H2-7114; already running is idempotent). 401; 403.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/start（仅 system）。Handle POST /api/frp/start (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.start(ctx, request)
