"""
# 通信测试：UDP 测试页 / Comm tests: UDP test page

GET /comm/udp：页面调用 50501 的 /api/comm/udp，由 example UDP 客户端向 50505 UdpServer 发数据报并收
回包（udp:<原文>）。
GET /comm/udp: page calls 50501 /api/comm/udp; example's UDP client sends a datagram to the 50505
UdpServer and returns the reply (udp:<data>).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "UDP 测试", "icon": "send", "order": 50}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 UDP 测试页内容。Build the UDP test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    p = comm.ports(ctx)
    udp_port = p["udp_test"]
    header = ui.page_header(
        "UDP 测试",
        subtitle="example UDP 客户端向 50505 发一个数据报并读取回包：验证无连接协议的往返。",
        icon_name="send",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "浏览器不能直接发原始 UDP，因此页面调用 50501 的测试 API，由 example 的 UDP 客户端向本机 "
        "50505（UdpServer）发送一个数据报并等待回包；服务端返回 udp:<原文>。",
        tone="info",
    )
    fields = [
        {
            "name": "message",
            "label": "数据报内容（服务端回显 udp:<原文>）",
            "id": "udp-message",
            "value": "hello udp",
            "placeholder": "hello udp",
            "autocomplete": "off",
            "mono": True,
            "attrs": "data-comm-message",
        },
        {
            "name": "timeout",
            "label": "超时 ms",
            "id": "udp-timeout",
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
        ui.code("/api/comm/udp"),
        " → ",
        ui.code("project/example/udp/client.py"),
        " → 50505 UdpServer（",
        ui.code("project/example/comm_udp/index.py"),
        "）。",
    )
    actions = comm.target(
        ui, f"127.0.0.1:{udp_port}", attrs=f'data-comm-target="127.0.0.1:{udp_port}"'
    ) + comm.status(ui, "等待发送", "data-comm-status")
    form = ui.form(
        "udp",
        fields=fields,
        data={"data-comm-form": "udp"},
        class_name="comm-form",
        submit="发送 UDP 数据报",
        actions=actions,
        actions_class="comm-actions",
        error=False,
        after=note,
    )
    result_card = ui.card(
        ui.output("尚未发送 UDP 数据报。", attrs="data-comm-result", class_name="comm-result"),
        title="结果",
        subtitle="回包 / RTT / 目标",
    )
    log_card = ui.card(
        ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无 UDP 日志"),
        title="日志",
        subtitle="发送、回包与错误",
    )
    body = ui.grid(
        ui.card(form=form, title="UDP 回显", subtitle="example 客户端代发 50505"),
        ui.stack(result_card, log_card, gap="md", class_name="comm-stack"),
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "udp", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/udp。Handle GET /comm/udp."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
