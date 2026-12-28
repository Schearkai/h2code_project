"""
# 通信测试：SSE 测试页 / Comm tests: SSE test page

GET /comm/sse：浏览器 EventSource 直连 50502 的 /events；可设数量、间隔、topic，启停并查看事件流。
GET /comm/sse: browser EventSource connects directly to 50502 /events; configurable count/interval/
topic, start/stop and live event log.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "SSE 测试", "icon": "activity", "order": 30}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 SSE 测试页内容。Build the SSE test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    api_port = comm.ports(ctx)["api_test"]
    header = ui.page_header(
        "SSE 测试",
        subtitle="页面直接用 EventSource 连接 50502 的 /events：启停流式事件并查看实时日志。",
        icon_name="activity",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "SSE 与 API 共用 50502 API 服务（CORS 已开启）；页面直连若从 50501 发起，浏览器会按 CORS 规则"
        "接收流。默认 5 个事件、间隔 500ms；count 范围 1..50、interval_ms 范围 50..5000。",
        tone="info",
    )
    fields = [
        {
            "name": "path",
            "label": "路径",
            "id": "sse-path",
            "value": "/events",
            "placeholder": "/events",
            "autocomplete": "off",
            "attrs": 'data-sse-path spellcheck="false"',
            "mono": True,
        },
        {
            "name": "topic",
            "label": "Topic 标签",
            "id": "sse-topic",
            "value": "demo/sse",
            "placeholder": "demo/sse",
            "autocomplete": "off",
            "attrs": "data-sse-topic",
            "mono": True,
        },
        {
            "name": "count",
            "label": "事件数量（1..50）",
            "id": "sse-count",
            "type": "number",
            "value": 5,
            "min": 1,
            "max": 50,
            "attrs": "data-sse-count",
        },
        {
            "name": "interval",
            "label": "间隔 ms（50..5000）",
            "id": "sse-interval",
            "type": "number",
            "value": 500,
            "min": 50,
            "max": 5000,
            "step": 50,
            "attrs": "data-sse-interval",
        },
    ]
    actions = (
        ui.button("开始接收", attrs='type="button" data-sse-start')
        + ui.button("停止", variant="secondary", attrs='type="button" data-sse-stop')
        + comm.target(
            ui,
            "目标 ",
            ui.strong(
                f"http://<当前主机>:{api_port}/events",
                attrs="data-sse-target",
            ),
        )
        + comm.status(ui, "未开始", "data-sse-status")
    )
    note = comm.note(
        ui,
        "直连 50502；SSE 处理器位于 ",
        ui.code("project/example/comm_api/events.py"),
        "，与 API 测试服务同端口。",
    )
    form = ui.form(
        "sse",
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
            empty="暂无 SSE 事件；点击“开始接收”",
        ),
        title="事件流",
        subtitle="EventSource 接收到的 JSON 事件",
    )
    body = ui.grid(
        ui.card(form=form, title="SSE 参数", subtitle="浏览器直连 50502"),
        log_card,
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "sse", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/sse。Handle GET /comm/sse."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
