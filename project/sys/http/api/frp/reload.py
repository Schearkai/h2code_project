"""
# FRP 重载 API / FRP reload API

POST /api/frp/reload：仅 system 角色 + 同源 JSON 守卫；按已存配置停止并重启 FRP 客户端（未配置 409
H2-7113；启动失败 409 H2-7114）。未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/reload: system role + same-origin JSON guard; stops and restarts the client from
stored config (not configured 409 H2-7113; start failure 409 H2-7114). 401; 403.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/reload（仅 system）。Handle POST /api/frp/reload (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.reload(ctx, request)
