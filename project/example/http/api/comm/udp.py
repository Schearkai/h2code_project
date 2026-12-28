"""
# 通信测试 API：UDP / Comm test API: UDP

POST /api/comm/udp {message, timeout_ms}：校验登录后调用 example 的 UDP 客户端向本机 UDP 测试服务
（50505）发数据报并返回回包/RTT；错误以 {ok:false,error} 返回。
POST /api/comm/udp: after login, runs example's UDP client against the local UDP test server
(50505), sends a datagram and returns reply/RTT; failures return {ok:false,error}.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_PORTS = "example/service_ports"
_CLIENT = "example/udp/client"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/udp。Handle POST /api/comm/udp."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    message = helpers.message_text(data, field="message", default="hello udp")
    timeout = helpers.timeout_seconds(data)
    ports = ctx.module.load_module(_PORTS)
    port = ports.server_port(ctx, "udp_test")
    client = ctx.module.load_module(_CLIENT)
    result = await client.echo(helpers.LOOPBACK, port, message, timeout=timeout)
    result["user"] = user
    result["transport"] = "udp"
    result["server"] = "udp_test"
    return result
