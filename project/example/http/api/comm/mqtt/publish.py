"""
# 通信测试 API：MQTT 发布 / Comm test API: MQTT publish

POST /api/comm/mqtt/publish {topic, payload, timeout_ms}：由 example 的 MQTT 客户端连接 broker（50506）
发布一条 QoS0 消息后断开；broker 会桥接到 ctx.iot（可在 IoT 页看到）。
POST /api/comm/mqtt/publish: example's MQTT client connects to the broker (50506), publishes one
QoS0 message and disconnects; the broker bridges it into ctx.iot (visible on the IoT page).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_PORTS = "example/service_ports"
_CLIENT = "example/mqtt/client"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/mqtt/publish。Handle POST /api/comm/mqtt/publish."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    topic = helpers.mqtt_topic(data)
    payload = helpers.message_text(data, field="payload", default="hello mqtt", max_len=4096)
    timeout = helpers.timeout_seconds(data, default=5.0)
    ports = ctx.module.load_module(_PORTS)
    port = ports.server_port(ctx, "mqtt")
    client = ctx.module.load_module(_CLIENT)
    result = await client.publish_once(helpers.LOOPBACK, port, topic, payload, timeout=timeout)
    result["user"] = user
    result["server"] = "mqtt"
    result["mode"] = "publish"
    return result
