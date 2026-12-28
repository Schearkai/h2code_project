"""
# 服务器声明 / Server declarations

入口在 __init__ 中把 self.servers 设为声明序列；框架在 on_start 后按声明顺序启动。端口 0 表示
系统分配；5888 仅保留给 sys 项目。P4 提供 HttpServer/ApiServer/WsServer；P6 扩展其余协议。
The entry sets self.servers in __init__ to a sequence of declarations; the framework starts them
after on_start in declaration order. Port 0 means OS-assigned; 5888 is reserved for sys. P4
provides HttpServer/ApiServer/WsServer; P6 extends the other protocols.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ServerDeclaration: # 服务器声明基类。Base server declaration.
class HttpServer: # HTTP 文件路由服务器声明。HTTP file-routed server declaration.
class ApiServer: # JSON/SSE API 服务器声明。JSON/SSE API server declaration.
class WsServer: # WebSocket 文件路由服务器声明。WebSocket file-routed server declaration.
class TcpServer: # TCP 服务器声明。TCP server declaration.
class UdpServer: # UDP 服务器声明。UDP server declaration.
class StcpServer: # STCP（TLS 1.3）服务器声明。STCP server declaration.
class MqttServer: # MQTT broker 服务器声明。MQTT broker server declaration.
```

## Examples
```
from h2code.server import HttpServer

server = HttpServer("http", port=0, root="http", static="/static/")
server.kind
# 返回: 'http'
```
"""

from __future__ import annotations

import os
import platform
import re
import sys
from dataclasses import dataclass
from functools import lru_cache

from h2code.error import ServerError

_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


@lru_cache(maxsize=1)
def _socket_reuse_address() -> bool:
    """# 监听 socket 是否启用 SO_REUSEADDR；WSL1 关闭以检测端口冲突。SO_REUSEADDR switch.

    WSL1 的 SO_REUSEADDR 是 Windows 语义，会让同端口重复监听成功；关闭后才能按预期报 H2-7001。
    Windows 默认本来就是关闭的，macOS/Linux 保持开启；非 Linux 不触发 platform 探测。WSL1 inherits
    Windows SO_REUSEADDR semantics where duplicate listeners succeed; disable it there to report
    H2-7001 as expected; non-Linux avoids platform probing.
    """
    if os.name == "nt":
        return False
    if not sys.platform.startswith("linux"):
        return True
    try:
        release = platform.release().lower()
    except OSError:
        return True
    if "microsoft" in release and "wsl2" not in release:
        return False
    return True


def _validate_name(name: object) -> None:
    """# 校验服务器名（内部）。Validate a server name (internal)."""
    if not isinstance(name, str) or not name or not _NAME_RE.fullmatch(name):
        raise ServerError("H2-7008", "Invalid server declaration", context={"name": str(name)[:40]})


def _validate_root(root: object, *, field: str = "root") -> str:
    """# 校验声明根（相对、无越界）（内部）。Validate a declared root (internal)."""
    if not isinstance(root, str) or not root:
        raise ServerError("H2-7008", "Invalid server declaration", context={"field": field})
    if root.startswith("/") or "\\" in root or "\x00" in root:
        raise ServerError("H2-7008", "Invalid server declaration", context={"field": field})
    parts = root.rstrip("/").split("/")
    if any(part in {"", ".", ".."} or part.startswith(".") for part in parts):
        raise ServerError("H2-7008", "Invalid server declaration", context={"field": field})
    return root.rstrip("/")


@dataclass(frozen=True, slots=True)
class ServerDeclaration:
    """
    # 服务器声明基类 / Base server declaration

    ## Attributes
    ```
    name (str): # 声明名（项目内唯一）。Declaration name (unique per project).
    host (str): # 监听地址。Bind address.
    port (int): # 端口；0=系统分配。Port; 0=OS-assigned.
    kind (str): # 协议类型。Protocol kind.
    ```
    """

    name: str
    host: str = "127.0.0.1"
    port: int = 0
    kind: str = "server"

    def __post_init__(self) -> None:
        """# 校验基础字段。Validate base fields."""
        _validate_name(self.name)
        if not isinstance(self.host, str) or not self.host.strip():
            raise ServerError("H2-7008", "Invalid server declaration", context={"field": "host"})
        if (
            isinstance(self.port, bool)
            or not isinstance(self.port, int)
            or not 0 <= self.port <= 65535
        ):
            raise ServerError("H2-7008", "Invalid server declaration", context={"field": "port"})
        if not isinstance(self.kind, str) or not self.kind:
            raise ServerError("H2-7008", "Invalid server declaration", context={"field": "kind"})


@dataclass(frozen=True, slots=True)
class HttpServer(ServerDeclaration):
    """
    # HTTP 服务器声明 / HTTP server declaration

    ## Attributes
    ```
    root (str): # 项目内路由根目录（相对、无扩展名映射）。Project-relative route root.
    static (str | None): # 静态 URL 前缀；None 关闭。Static URL prefix or None.
    api_only (bool): # 是否只允许 JSON/SSE。JSON/SSE-only when True.
    max_body_bytes (int): # 请求体上限。Max request body bytes.
    cors (bool): # 是否启用 CORS（默认关闭）。Whether CORS is enabled (off by default).
    ```
    """

    root: str = "http"
    static: str | None = "/static/"
    api_only: bool = False
    max_body_bytes: int = 1_048_576
    cors: bool = False
    kind: str = "http"

    def __post_init__(self) -> None:
        """# 校验 HTTP 字段。Validate HTTP fields."""
        super().__post_init__()
        _validate_root(self.root)
        if self.static is not None:
            if (
                not isinstance(self.static, str)
                or not self.static.startswith("/")
                or not self.static.endswith("/")
            ):
                raise ServerError(
                    "H2-7008", "Invalid server declaration", context={"field": "static"}
                )
            if ".." in self.static or "\\" in self.static:
                raise ServerError(
                    "H2-7008", "Invalid server declaration", context={"field": "static"}
                )
        if not isinstance(self.api_only, bool):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "api_only"}
            )
        if (
            isinstance(self.max_body_bytes, bool)
            or not isinstance(self.max_body_bytes, int)
            or self.max_body_bytes <= 0
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_body_bytes"}
            )
        if not isinstance(self.cors, bool):
            raise ServerError("H2-7008", "Invalid server declaration", context={"field": "cors"})


@dataclass(frozen=True, slots=True)
class ApiServer(HttpServer):
    """
    # API 服务器声明 / API server declaration

    JSON/SSE-only 的 HttpServer；默认 root="api"、无静态目录。
    JSON/SSE-only HttpServer; defaults root="api" and no static directory.
    """

    root: str = "api"
    static: str | None = None
    api_only: bool = True
    kind: str = "api"


@dataclass(frozen=True, slots=True)
class WsServer(ServerDeclaration):
    """
    # WebSocket 服务器声明 / WebSocket server declaration

    ## Attributes
    ```
    root (str): # 项目内 ws 路由根。Project-relative ws route root.
    max_frame_bytes (int): # 单帧上限。Max frame bytes.
    ```
    """

    root: str = "ws"
    max_frame_bytes: int = 1_048_576
    kind: str = "ws"

    def __post_init__(self) -> None:
        """# 校验 WebSocket 字段。Validate WebSocket fields."""
        super().__post_init__()
        _validate_root(self.root)
        if (
            isinstance(self.max_frame_bytes, bool)
            or not isinstance(self.max_frame_bytes, int)
            or self.max_frame_bytes <= 0
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_frame_bytes"}
            )


@dataclass(frozen=True, slots=True)
class TcpServer(ServerDeclaration):
    """
    # TCP 服务器声明 / TCP server declaration

    处理器：<root>/index.py 的 handler(ctx, reader, writer)；新连接生效热加载。
    Handler: handler(ctx, reader, writer) in <root>/index.py; hot reload on new connections.
    """

    root: str = "tcp"
    max_connections: int = 128
    kind: str = "tcp"

    def __post_init__(self) -> None:
        """# 校验 TCP 字段。Validate TCP fields."""
        super().__post_init__()
        _validate_root(self.root)
        if (
            isinstance(self.max_connections, bool)
            or not isinstance(self.max_connections, int)
            or self.max_connections <= 0
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_connections"}
            )


@dataclass(frozen=True, slots=True)
class UdpServer(ServerDeclaration):
    """
    # UDP 服务器声明 / UDP server declaration

    处理器：<root>/index.py 的 handler(ctx, data, addr)；返回 bytes/str 回发。
    Handler: handler(ctx, data, addr) in <root>/index.py; returns bytes/str as reply.
    """

    root: str = "udp"
    max_datagram_bytes: int = 65507
    kind: str = "udp"

    def __post_init__(self) -> None:
        """# 校验 UDP 字段。Validate UDP fields."""
        super().__post_init__()
        _validate_root(self.root)
        if (
            isinstance(self.max_datagram_bytes, bool)
            or not isinstance(self.max_datagram_bytes, int)
            or not 1 <= self.max_datagram_bytes <= 65507
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_datagram_bytes"}
            )


@dataclass(frozen=True, slots=True)
class StcpServer(ServerDeclaration):
    """
    # STCP 服务器声明 / STCP server declaration

    TLS 1.3 强制；证书/私钥为项目内相对路径；处理器：stcp/index.py。
    TLS 1.3 mandatory; cert/key are project-relative paths; handler: stcp/index.py.
    """

    root: str = "stcp"
    cert_file: str | None = None
    key_file: str | None = None
    max_connections: int = 128
    kind: str = "stcp"

    def __post_init__(self) -> None:
        """# 校验 STCP 字段。Validate STCP fields."""
        super().__post_init__()
        _validate_root(self.root)
        for field_name in ("cert_file", "key_file"):
            value = getattr(self, field_name)
            if (
                not isinstance(value, str)
                or not value
                or value.startswith("/")
                or ".." in value
                or "\\" in value
            ):
                raise ServerError(
                    "H2-7008", "Invalid server declaration", context={"field": field_name}
                )
        if (
            isinstance(self.max_connections, bool)
            or not isinstance(self.max_connections, int)
            or self.max_connections <= 0
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_connections"}
            )


@dataclass(frozen=True, slots=True)
class MqttServer(ServerDeclaration):
    """
    # MQTT 代理服务器声明 / MQTT broker server declaration

    监听 host:port（默认 127.0.0.1:1883）；MQTT 3.1.1 broker（无认证/TLS/保留消息/QoS2）；
    连接与 PUBLISH 桥接到 ctx.iot（设备 id 为 mqtt:<client_id>）。
    Listens on host:port (default 127.0.0.1:1883); MQTT 3.1.1 broker (no auth/TLS/retained/QoS2);
    connections and PUBLISH bridge into ctx.iot (device id mqtt:<client_id>).
    """

    host: str = "127.0.0.1"
    port: int = 1883
    max_connections: int = 128
    kind: str = "mqtt"

    def __post_init__(self) -> None:
        """# 校验 MQTT 字段。Validate MQTT fields."""
        super().__post_init__()
        if (
            isinstance(self.max_connections, bool)
            or not isinstance(self.max_connections, int)
            or self.max_connections <= 0
        ):
            raise ServerError(
                "H2-7008", "Invalid server declaration", context={"field": "max_connections"}
            )


__all__: list[str] = [
    "ApiServer",
    "HttpServer",
    "MqttServer",
    "ServerDeclaration",
    "StcpServer",
    "TcpServer",
    "UdpServer",
    "WsServer",
]
