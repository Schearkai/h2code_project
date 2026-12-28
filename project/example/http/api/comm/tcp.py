"""
# 通信测试 API：TCP / Comm test API: TCP

POST /api/comm/tcp {message, timeout_ms}：校验登录后调用 example 的 TCP 客户端连本机 TCP 测试服务
（50504），发送一行并返回回显/RTT；错误以 {ok:false,error} 返回。
POST /api/comm/tcp: after login, runs example's TCP client against the local TCP test server
(50504), sends one line, returns echo/RTT; failures return {ok:false,error}.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_PORTS = "example/service_ports"
_CLIENT = "example/tcp/client"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/tcp。Handle POST /api/comm/tcp."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    message = helpers.message_text(data, field="message", default="hello tcp")
    timeout = helpers.timeout_seconds(data)
    ports = ctx.module.load_module(_PORTS)
    port = ports.server_port(ctx, "tcp_test")
    client = ctx.module.load_module(_CLIENT)
    result = await client.echo(helpers.LOOPBACK, port, message, timeout=timeout)
    result["user"] = user
    result["transport"] = "tcp"
    result["server"] = "tcp_test"
    return result
