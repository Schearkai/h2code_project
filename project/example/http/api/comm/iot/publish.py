"""
# 通信测试 API：IoT 发布 / Comm test API: IoT publish

POST /api/comm/iot/publish {topic, payload, device_id}：向 ctx.iot 发布一条消息（模拟设备/传感器）；
返回最新状态。MQTT broker 的消息走同一 hub。
POST /api/comm/iot/publish: publishes one message into ctx.iot (simulated device/sensor) and returns
the latest state. MQTT broker messages go through the same hub.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_SERVICE = "example/iot/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/iot/publish。Handle POST /api/comm/iot/publish."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    topic = helpers.message_text(data, field="topic", default="example/sensor/temp", max_len=128)
    payload = helpers.message_text(data, field="payload", default="23.5", max_len=4096)
    device_id = data.get("device_id", "")
    service = ctx.module.load(_SERVICE, class_name="IotTestService", singleton=True)
    result = service.publish(ctx, topic, payload, device_id if device_id else None)
    result["user"] = user
    return result
