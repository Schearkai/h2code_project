"""
# 通信测试：一级页面 / Comm tests: overview

GET /comm：一级「通信测试」；展示真实协议服务端口、页面入口与架构说明（h2code/server 提供服务端，
example.py 启动，example 客户端 + 50501 页面发起测试；IoT 由 MQTT 桥接）。
GET /comm: level-1 comm test overview; lists real protocol server ports, page entries and the
architecture (h2code/server servers started by example.py; example clients + 50501 pages drive
tests;
IoT is bridged from MQTT).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {
    "name": "通信测试",
    "icon": "network",
    "order": 40,
    "sub": ["api", "ws", "sse", "tcp", "udp", "mqtt", "iot"],
}

_ITEMS = (
    (
        "api",
        "API 测试",
        "code",
        "页面直连 50502：方法/路径/Header/Body，查看状态/耗时/响应；含 SSE 流端点。",
    ),
    ("ws", "WS 测试", "message", "页面直连 50503：/echo 回显与 /push 服务端推送，实时日志。"),
    (
        "sse",
        "SSE 测试",
        "activity",
        "页面直连 50502 的 /events：EventSource 启停、事件流、数量/间隔/topic。",
    ),
    (
        "tcp",
        "TCP 测试",
        "server",
        "example TCP 客户端连 50504 行回显；50501 API 触发，展示 RTT/原文。",
    ),
    ("udp", "UDP 测试", "send", "example UDP 客户端向 50505 发数据报并收 `udp:` 回包。"),
    ("mqtt", "MQTT 测试", "inbox", "example MQTT 客户端连 50506 broker：订阅+发布回显 / 仅发布。"),
    ("iot", "IoT 测试", "cpu", "ctx.iot 设备/主题/消息；MQTT broker 把连接与消息桥接到 IoT。"),
)


def _content(ctx: Any, request: Any) -> str:
    """# 生成通信测试总览内容。Build the comm overview content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    p = comm.ports(ctx)
    header = ui.page_header(
        "通信测试",
        subtitle="example 的协议测试台：真实服务端由 h2code/server 提供并由 example.py 启动，50501 页面发起测试。",
        icon_name="network",
        actions=[
            ui.button("API 测试", size="sm", icon_name="code", href="/comm/api"),
            ui.button(
                "MQTT 测试", variant="secondary", size="sm", icon_name="inbox", href="/comm/mqtt"
            ),
        ],
    )
    intro = ui.alert(
        "端口：API+SSE 50502、WS 50503、TCP 50504、UDP 50505、MQTT 50506；IoT 不占端口，由 MQTT broker "
        "桥接到 ctx.iot。API/WS/SSE 由页面直连（API 服务开启 CORS）；TCP/UDP/MQTT 由 example 客户端经 "
        "50501 后端测试 API 代连；STCP 与 TCP 同类，不单独设页面/端口。",
        tone="info",
    )
    cards = ui.grid(
        comm.port_card(ui, "API + SSE", p["api_test"], "ApiServer；页面直连；CORS 开启"),
        comm.port_card(ui, "WS", p["ws_test"], "WsServer；页面直接 WebSocket"),
        comm.port_card(ui, "TCP", p["tcp_test"], "TcpServer；example 客户端"),
        comm.port_card(ui, "UDP", p["udp_test"], "UdpServer；example 客户端"),
        comm.port_card(ui, "MQTT", p["mqtt"], "Broker；example 客户端 + IoT 桥接"),
        comm.port_card(ui, "IoT", 0, "无端口；ctx.iot（MQTT 桥接）", label="IoT"),
        columns="auto",
        gap="sm",
        class_name="comm-ports",
    )
    entries = ui.grid(
        *(
            ui.card(
                ui.prose(
                    ui.text(desc),
                    ui.actions(ui.button(f"打开{title}", size="sm", href=f"/comm/{key}")),
                ),
                title=title,
                subtitle=f"/comm/{key}",
            )
            for key, title, icon_name, desc in _ITEMS
        ),
        columns="auto",
        gap="md",
        class_name="demo-grid",
    )
    tree = (
        "h2code/server/                # 服务端（由 example.py 启动）\n"
        "├── http.py   ApiServer       -> 50502 API+SSE\n"
        "├── ws.py     WsServer        -> 50503 WS\n"
        "├── tcp.py    TcpServer       -> 50504 TCP\n"
        "├── udp.py    UdpServer       -> 50505 UDP\n"
        "├── mqtt.py   MqttServer      -> 50506 MQTT broker（桥接 ctx.iot）\n"
        "└── iot/hub.py ctx.iot        -> 进程内 IoT hub（无端口）\n\n"
        "project/example/              # 客户端模拟 + 50501 页面\n"
        "├── example.py               # 声明并启动以上服务端\n"
        "├── mqtt/client.py           # MQTT 客户端（连 50506）\n"
        "├── tcp/client.py            # TCP 客户端（连 50504）\n"
        "├── udp/client.py            # UDP 客户端（连 50505）\n"
        "├── iot/service.py           # ctx.iot 设备/消息/桥接视图\n"
        "├── comm_api/ comm_ws/ comm_tcp/ comm_udp/  # 服务端路由处理器\n"
        "└── http/comm/**             # 50501 测试界面（本页所在）"
    )
    architecture = ui.card(
        ui.stack(
            ui.prose(
                ui.text(
                    "页面测试的是真实协议服务端：API/WS/SSE 由浏览器直接连 50502/50503/50502；"
                    "TCP/UDP/MQTT 由于浏览器不能直接发原始协议，由 50501 后端 API 调用 example 里的客户端模块，"
                    "再连接本机服务端；IoT 页展示 ctx.iot，并接收 MQTT broker 桥接的设备与消息。"
                )
            ),
            ui.code_block(tree, label="服务端 / 客户端 / 页面分工"),
            gap="sm",
        ),
        title="架构与端口",
        subtitle="h2code/server 只放服务端；example 放客户端模拟与测试页面",
    )
    notes = ui.card(
        ui.prose(
            ui.list_items(
                [
                    "测试页均需 example 登录（与 sys 共用会话，四角色可访问）；",
                    "协议测试端口开放、无认证，仅用于联调演示，请勿暴露到不可信网络；",
                    "API 测试页只请求 example 自己的 50502 测试端点（预置 + 自定义 path/method/headers/body）；",
                    "Mqtt broker 支持 MQTT 3.1.1 QoS0 发布/订阅、+ / # 通配、PING、DISCONNECT；无认证/TLS；",
                    [
                        "IoT 不占端口；MQTT 连接注册为 ",
                        ui.code("mqtt:<client_id>"),
                        " 设备，发布消息写入 ctx.iot。",
                    ],
                ]
            )
        ),
        title="使用说明",
        subtitle="测试边界与安全提示",
    )
    return comm.shell(ctx, ui, "overview", header, intro, cards, entries, architecture, notes)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm。Handle GET /comm."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
