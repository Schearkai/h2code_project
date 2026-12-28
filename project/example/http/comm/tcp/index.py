"""
# 通信测试：TCP 测试页 / Comm tests: TCP test page

GET /comm/tcp：浏览器不能直接发原始 TCP；页面调用 50501 的 /api/comm/tcp，由 example TCP 客户端连接
50504 TcpServer 发送一行并回显。
GET /comm/tcp: browsers cannot open raw TCP; the page calls 50501 /api/comm/tcp and example's TCP
client connects to the 50504 TcpServer, sends one line and returns the echo.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "TCP 测试", "icon": "server", "order": 40}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 TCP 测试页内容。Build the TCP test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    p = comm.ports(ctx)
    tcp_port = p["tcp_test"]
    header = ui.page_header(
        "TCP 测试",
        subtitle="example TCP 客户端连接 50504 行回显服务：发送一行、读取回显、查看 RTT/日志。",
        icon_name="server",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "浏览器不能直接发原始 TCP，因此页面调用 50501 的测试 API，由 example 的 TCP 客户端连本机 "
        "50504（TcpServer）发送一行并读取回显。STCP 与 TCP 同属流式传输，按约定不单独设页面/端口。",
        tone="info",
    )
    fields = [
        {
            "name": "message",
            "label": "消息（一行；服务端回显 tcp:<原文>）",
            "id": "tcp-message",
            "value": "hello tcp",
            "placeholder": "hello tcp",
            "autocomplete": "off",
            "mono": True,
            "attrs": "data-comm-message",
        },
        {
            "name": "timeout",
            "label": "超时 ms",
            "id": "tcp-timeout",
            "type": "number",
            "value": 3000,
            "min": 100,
            "max": 10000,
            "step": 100,
            "attrs": "data-comm-timeout",
        },
    ]
    note = comm.note(
        ui,
        "链路：50501 页面 → ",
        ui.code("/api/comm/tcp"),
        " → ",
        ui.code("project/example/tcp/client.py"),
        " → 50504 TcpServer（",
        ui.code("project/example/comm_tcp/index.py"),
        "）。",
    )
    actions = comm.target(
        ui, f"127.0.0.1:{tcp_port}", attrs=f'data-comm-target="127.0.0.1:{tcp_port}"'
    ) + comm.status(ui, "等待发送", "data-comm-status")
    form = ui.form(
        "tcp",
        fields=fields,
        data={"data-comm-form": "tcp"},
        class_name="comm-form",
        submit="发送 TCP 消息",
        actions=actions,
        actions_class="comm-actions",
        error=False,
        after=note,
    )
    result_card = ui.card(
        ui.output("尚未发送 TCP 消息。", attrs="data-comm-result", class_name="comm-result"),
        title="结果",
        subtitle="回显原文 / RTT / 目标",
    )
    log_card = ui.card(
        ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无 TCP 日志"),
        title="日志",
        subtitle="发送、回显与错误",
    )
    body = ui.grid(
        ui.card(form=form, title="TCP 回显", subtitle="example 客户端代连 50504"),
        ui.stack(result_card, log_card, gap="md", class_name="comm-stack"),
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "tcp", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/tcp。Handle GET /comm/tcp."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
