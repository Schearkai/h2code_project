"""
# 服务器 / Server package

声明式服务器：HttpServer / ApiServer / WsServer（P4，可选 CORS）与 TCP/UDP/MQTT broker/STCP/IoT
（P6）；文件路由（http/** 修改后下一次请求生效）、静态文件、Cookie、请求/响应模型、SSE、
ServerManager。
Declarative servers: HttpServer / ApiServer / WsServer (P4, optional CORS) and
TCP/UDP/MQTT broker/STCP/IoT (P6); file routing (http/** edits apply on the next request), static
files, cookies, request/response models, SSE and ServerManager.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class HttpServer: # HTTP 服务器声明。HTTP server declaration.
class ApiServer: # JSON/SSE API 服务器声明。API server declaration.
class WsServer: # WebSocket 服务器声明。WebSocket server declaration.
class TcpServer: # TCP 服务器声明。TCP server declaration.
class UdpServer: # UDP 服务器声明。UDP server declaration.
class StcpServer: # STCP（TLS 1.3）服务器声明。STCP server declaration.
class MqttServer: # MQTT broker 服务器声明。MQTT broker server declaration.
class IotHub: # 进程内 IoT 中心。In-process IoT hub.
class IotDevice: # IoT 设备描述。IoT device descriptor.
class IotMessage: # IoT 消息。IoT message.
class ServerManager: # 服务器生命周期管理。Server lifecycle manager.
class Request: # HTTP 请求。HTTP request.
class Response: # HTTP 响应。HTTP response.
class SseEvent: # SSE 事件。SSE event.
```

## Functions
```
（无公开模块级函数 / No public module-level functions）
```
"""

from h2code.server.decl import (
    ApiServer,
    HttpServer,
    MqttServer,
    ServerDeclaration,
    StcpServer,
    TcpServer,
    UdpServer,
    WsServer,
)
from h2code.server.iot import IotDevice, IotHub, IotMessage
from h2code.server.manager import ServerManager
from h2code.server.model import Request, Response, SseEvent
from h2code.server.router import FileRouter

__all__: list[str] = [
    "ApiServer",
    "FileRouter",
    "HttpServer",
    "IotDevice",
    "IotHub",
    "IotMessage",
    "MqttServer",
    "Request",
    "Response",
    "ServerDeclaration",
    "ServerManager",
    "SseEvent",
    "StcpServer",
    "TcpServer",
    "UdpServer",
    "WsServer",
]
