"""
# 通信测试 API：IoT 状态 / Comm test API: IoT state

GET /api/comm/iot/state：校验登录后返回 ctx.iot 设备与最近消息（含 MQTT broker 桥接的消息）。
GET /api/comm/iot/state: after login returns ctx.iot devices and recent messages (MQTT bridge
included).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_HELPERS = "example/comm/helpers"
_SERVICE = "example/iot/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/comm/iot/state。Handle GET /api/comm/iot/state."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    service = ctx.module.load(_SERVICE, class_name="IotTestService", singleton=True)
    result = service.state(ctx)
    result["user"] = user
    return result
