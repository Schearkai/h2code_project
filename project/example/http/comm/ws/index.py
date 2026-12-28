"""
# 通信测试：WS 测试页 / Comm tests: WebSocket test page

GET /comm/ws：浏览器直接连接 50503 WsServer：/echo 回显与 /push 服务端推送；展示连接状态与收发日志。
GET /comm/ws: browser connects directly to the 50503 WsServer for /echo and /push; shows state and
logs.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "WS 测试", "icon": "message", "order": 20}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 WS 测试页内容。Build the WS test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    p = comm.ports(ctx)
    ws_port = p["ws_test"]
    header = ui.page_header(
        "WS 测试",
        subtitle="页面直接 WebSocket 连接 50503：连接、发送、接收、断开与实时日志。",
        icon_name="message",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "页面用浏览器 WebSocket 直连 50503（不需要 CORS）；/echo 原样返回 JSON 回显，/push 每 0.5 秒"
        "推送一条消息共 8 条后关闭。可先连 /echo 发消息，再切 /push 看服务端推送。",
        tone="info",
    )
    fields = [
        {
            "name": "path",
            "label": "路径",
            "type": "select",
            "id": "ws-path",
            "options": [("/echo", "/echo（回显）"), ("/push", "/push（服务端推送）")],
            "value": "/echo",
            "attrs": "data-ws-path",
        },
        {
            "name": "message",
            "label": "消息（文本，可 JSON）",
            "id": "ws-message",
            "value": "hello ws",
            "placeholder": "hello ws",
            "autocomplete": "off",
            "attrs": "data-ws-message",
            "mono": True,
        },
    ]
    actions = (
        ui.button("连接", attrs='type="button" data-ws-connect')
        + ui.button("发送", variant="secondary", attrs='type="button" data-ws-send')
        + ui.button("断开", variant="ghost", attrs='type="button" data-ws-disconnect')
        + comm.target(
            ui,
            "目标 ",
            ui.strong(f"ws://<当前主机>:{ws_port}/echo", attrs="data-ws-target"),
        )
        + comm.status(ui, "未连接", "data-ws-status")
    )
    note = comm.note(
        ui,
        "直连 50503；服务端处理器位于 ",
        ui.code("project/example/comm_ws/"),
        "，由 h2code/server 的 WsServer 提供。",
    )
    form = ui.form(
        "ws",
        fields=fields,
        class_name="comm-form",
        submit=False,
        actions=actions,
        actions_class="comm-actions",
        error=False,
        after=note,
    )
    log_card = ui.card(
        ui.log_view(
            attrs="data-comm-log",
            class_name="comm-log",
            empty="暂无 WS 日志；点击“连接”开始",
        ),
        title="WS 日志",
        subtitle="连接/发送/接收/关闭事件",
    )
    body = ui.grid(
        ui.card(form=form, title="连接与消息", subtitle="浏览器直连 50503"),
        log_card,
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "ws", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/ws。Handle GET /comm/ws."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
