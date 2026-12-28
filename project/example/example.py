"""
# 示例项目入口 / Example project entry

example 是独立项目（默认 HTTP 0.0.0.0:50501），承载 UI 组件、K 线、三级菜单、本地登录与通信测试；
50502 API+SSE、50503 WS、50504 TCP、50505 UDP、50506 MQTT：真实服务端均由 h2code/server 提供并由
本入口启动；example 只放客户端模拟（mqtt/tcp/udp/iot）与 50501 测试界面。壳/样式/脚本/图标复用
sys，账号与 sys 共用（同一主机单点登录）。地址可用 H2CODE_EXAMPLE_HOST 与各 *_PORT 环境变量覆盖
（测试用 127.0.0.1 + 端口 0）。IoT 无独立端口：MQTT broker 把连接/消息桥接到 ctx.iot。
example is a standalone project (default HTTP 0.0.0.0:50501) with UI kit, K-line, three-level menu,
local login and comm tests. 50502 API+SSE, 50503 WS, 50504 TCP, 50505 UDP and 50506 MQTT are real
servers implemented in h2code/server and started by this entry; example holds only client simulators
(mqtt/tcp/udp/iot) and the 50501 test UI. Shell/assets/icons are reused from sys and accounts are
shared (SSO on the same host). Bind/ports can be overridden via H2CODE_EXAMPLE_HOST and the per-port
env vars (tests use 127.0.0.1 + port 0). IoT has no dedicated port: the MQTT broker bridges
connections/messages into ctx.iot.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import os
from typing import Any

from h2code.server import (
    ApiServer,
    HttpServer,
    MqttServer,
    TcpServer,
    UdpServer,
    WsServer,
)

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 50501
DEFAULT_API_PORT = 50502
DEFAULT_WS_PORT = 50503
DEFAULT_TCP_PORT = 50504
DEFAULT_UDP_PORT = 50505
DEFAULT_MQTT_PORT = 50506

_SERVICE_ENV: dict[str, tuple[str, int]] = {
    "api": ("H2CODE_EXAMPLE_API_PORT", DEFAULT_API_PORT),
    "ws": ("H2CODE_EXAMPLE_WS_PORT", DEFAULT_WS_PORT),
    "tcp": ("H2CODE_EXAMPLE_TCP_PORT", DEFAULT_TCP_PORT),
    "udp": ("H2CODE_EXAMPLE_UDP_PORT", DEFAULT_UDP_PORT),
    "mqtt": ("H2CODE_EXAMPLE_MQTT_PORT", DEFAULT_MQTT_PORT),
}


def _port_from_env(env_name: str, default: int) -> int:
    """# 解析单个端口环境变量（0..65535）。Parse one port env var (0..65535)."""
    raw = os.environ.get(env_name, str(default)).strip()
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be an integer 0..65535") from exc
    if not 0 <= port <= 65535:
        raise ValueError(f"{env_name} must be an integer 0..65535")
    return port


def _binding() -> tuple[str, int]:
    """# 解析 example UI 监听地址（默认 0.0.0.0:50501）。Resolve UI binding."""
    host = os.environ.get("H2CODE_EXAMPLE_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST
    return host, _port_from_env("H2CODE_EXAMPLE_PORT", DEFAULT_PORT)


def _service_bindings() -> dict[str, int]:
    """# 解析通信服务端口（默认 50502~50506）。Resolve comm service ports."""
    return {name: _port_from_env(env, default) for name, (env, default) in _SERVICE_ENV.items()}


class Example:
    """# 示例项目入口 / Example project entry（默认 0.0.0.0:50501 + 通信服务 50502~50506）。"""

    def __init__(self, ctx: Any, **kwargs: Any) -> None:
        """# 激活入口（声明服务器）。Activate entry (declare servers)."""
        self.ctx = ctx
        self.args = dict(kwargs)
        host, port = _binding()
        services = _service_bindings()
        self.servers: list[Any] = [
            HttpServer("http", host=host, port=port, root="http", static="/static/"),
            ApiServer("api_test", host=host, port=services["api"], root="comm_api", cors=True),
            WsServer("ws_test", host=host, port=services["ws"], root="comm_ws"),
            TcpServer("tcp_test", host=host, port=services["tcp"], root="comm_tcp"),
            UdpServer("udp_test", host=host, port=services["udp"], root="comm_udp"),
            MqttServer("mqtt", host=host, port=services["mqtt"], max_connections=64),
        ]

    def on_start(self) -> None:
        """# 启动钩子：订阅 ctx.iot（含 MQTT 桥接）并记录端口。Start hook: subscribe IoT and log ports."""
        host, port = _binding()
        services = _service_bindings()
        self.ctx.log.info("example on_start", host=host, port=port, services=services)
        try:
            service = self.ctx.module.load(
                "example/iot/service", class_name="IotTestService", singleton=True
            )
            service.ensure(self.ctx)
        except Exception as exc:  # noqa: BLE001 - IoT bridge is best-effort at startup
            self.ctx.log.warning("example iot service init failed", error=exc)

    def on_stop(self) -> None:
        """# 停止钩子。Stop hook."""
        self.ctx.log.info("example on_stop")
