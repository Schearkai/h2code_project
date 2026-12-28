"""
# 通信测试 API：MQTT 发布+订阅回显 / Comm test API: MQTT roundtrip

POST /api/comm/mqtt/roundtrip {topic, payload, timeout_ms}：校验登录后由 example 的 MQTT 客户端订阅
topic、发布 payload 并等待 broker（50506）回投，返回收到的消息与步骤日志；broker 同时桥接到 ctx.iot。
POST /api/comm/mqtt/roundtrip: after login, example's MQTT client subscribes to topic, publishes
payload, waits for the broker (50506) to deliver it back; returns received message/steps. Broker
also
bridges to ctx.iot.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_PORTS = "example/service_ports"
_CLIENT = "example/mqtt/client"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/mqtt/roundtrip。Handle POST /api/comm/mqtt/roundtrip."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    topic = helpers.mqtt_topic(data)
    payload = helpers.message_text(data, field="payload", default="hello mqtt", max_len=4096)
    timeout = helpers.timeout_seconds(data, default=5.0)
    ports = ctx.module.load_module(_PORTS)
    port = ports.server_port(ctx, "mqtt")
    client = ctx.module.load_module(_CLIENT)
    result = await client.roundtrip(helpers.LOOPBACK, port, topic, payload, timeout=timeout)
    result["user"] = user
    result["server"] = "mqtt"
    result["mode"] = "roundtrip"
    return result
