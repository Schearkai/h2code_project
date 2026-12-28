"""
# 示例通信服务端口解析 / Example comm service port lookup

从运行期 temp（ServerManager 写入的实际端口）读取 example 各协议服务的端口；测试用端口 0 时
也能得到真实端口。读不到时回退到默认端口（50502~50506）。
Reads actual protocol server ports from runtime temp (written by ServerManager), so tests using
port 0 still resolve real ports; falls back to defaults (50502-50506) when unavailable.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

DEFAULT_API_PORT = 50502
DEFAULT_WS_PORT = 50503
DEFAULT_TCP_PORT = 50504
DEFAULT_UDP_PORT = 50505
DEFAULT_MQTT_PORT = 50506

DEFAULT_PORTS: dict[str, int] = {
    "api_test": DEFAULT_API_PORT,
    "ws_test": DEFAULT_WS_PORT,
    "tcp_test": DEFAULT_TCP_PORT,
    "udp_test": DEFAULT_UDP_PORT,
    "mqtt": DEFAULT_MQTT_PORT,
}


def server_port(ctx: Any, name: str) -> int:
    """# 读取实际端口（临时根 -> ServerManager 写入的端口 -> 默认值）。Resolve actual port."""
    default = DEFAULT_PORTS.get(name, 0)
    project = str(getattr(ctx, "project_id", "example") or "example")
    try:
        value = ctx.temp.get([project, "servers", name, "port"])
    except Exception:  # noqa: BLE001 - temp missing/format change falls back to default
        value = None
    try:
        port = int(value)
    except TypeError, ValueError:
        return default
    return port if 0 < port <= 65535 else default


def all_ports(ctx: Any) -> dict[str, int]:
    """# 返回全部通信服务端口。Return all comm service ports."""
    return {name: server_port(ctx, name) for name in DEFAULT_PORTS}


__all__: list[str] = [
    "DEFAULT_API_PORT",
    "DEFAULT_MQTT_PORT",
    "DEFAULT_PORTS",
    "DEFAULT_TCP_PORT",
    "DEFAULT_UDP_PORT",
    "DEFAULT_WS_PORT",
    "all_ports",
    "server_port",
]
