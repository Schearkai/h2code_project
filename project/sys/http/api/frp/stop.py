"""
# FRP 停止 API / FRP stop API

POST /api/frp/stop：仅 system 角色 + 同源 JSON 守卫；停止 FRP 客户端并等待线程退出（幂等；停止超时
409 H2-7114）。未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/stop: system role + same-origin JSON guard; stops the client and joins the thread
(idempotent; stop timeout 409 H2-7114). 401; non-system/cross-origin 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/stop（仅 system）。Handle POST /api/frp/stop (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.stop(ctx, request)
