"""
# 通信测试：MQTT 测试页 / Comm tests: MQTT test page

GET /comm/mqtt：example MQTT 客户端连接 50506 broker（h2code/server 的 MQTT 服务端），做订阅+发布回显或
仅发布；broker 同时把消息桥接到 ctx.iot（IoT 页可见）。
GET /comm/mqtt: example's MQTT client connects to the 50506 broker (h2code/server MQTT server) for
subscribe+publish roundtrip or publish-only; the broker bridges messages into ctx.iot (IoT page).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "MQTT 测试", "icon": "inbox", "order": 60}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 MQTT 测试页内容。Build the MQTT test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    mqtt_port = comm.ports(ctx)["mqtt"]
    header = ui.page_header(
        "MQTT 测试",
        subtitle="example 客户端连 50506 MQTT 服务端（broker）：订阅+发布回显 / 仅发布，消息同时桥接 IoT。",
        icon_name="inbox",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "h2code/server/mqtt.py 是 MQTT 服务端（broker，监听 50506）；example 的客户端在 "
        "project/example/mqtt/。页面调用 50501 后端测试 API：订阅+发布回显会验证 SUBSCRIBE/PUBLISH/回投，"
        "仅发布则验证 PUBLISH；broker 会把连接注册为 mqtt:<client_id> 设备并将消息写入 ctx.iot，"
        "可在「IoT 测试」页看到桥接结果。",
        tone="info",
    )
    fields = [
        {
            "name": "topic",
            "label": "Topic",
            "id": "mqtt-topic",
            "value": "example/demo",
            "placeholder": "example/demo",
            "autocomplete": "off",
            "attrs": 'data-mqtt-topic spellcheck="false"',
            "mono": True,
        },
        {
            "name": "timeout",
            "label": "超时 ms",
            "id": "mqtt-timeout",
            "type": "number",
            "value": 5000,
            "min": 100,
            "max": 10000,
            "step": 100,
            "attrs": "data-mqtt-timeout",
        },
        {
            "name": "payload",
            "label": "Payload",
            "id": "mqtt-payload",
            "type": "textarea",
            "value": "hello mqtt",
            "placeholder": "hello mqtt",
            "rows": 4,
            "attrs": 'data-mqtt-payload spellcheck="false"',
            "mono": True,
        },
    ]
    actions = (
        ui.button(
            "订阅 + 发布 + 接收",
            attrs='type="button" data-mqtt-action="roundtrip"',
        )
        + ui.button(
            "仅发布",
            variant="secondary",
            attrs='type="button" data-mqtt-action="publish"',
        )
        + comm.target(
            ui,
            "Broker ",
            ui.strong(f"127.0.0.1:{mqtt_port}", attrs="data-mqtt-target"),
        )
        + comm.status(ui, "等待操作", "data-mqtt-status")
    )
    note = comm.note(
        ui,
        "链路：50501 页面 → ",
        ui.code("/api/comm/mqtt/*"),
        " → ",
        ui.code("project/example/mqtt/client.py"),
        " → 50506 broker（",
        ui.code("h2code/server/mqtt.py"),
        "）→ 订阅者 / ctx.iot。支持 QoS0 订阅与发布、+ / # 通配；无认证/TLS/retained。",
    )
    form = ui.form(
        "mqtt",
        fields=fields,
        class_name="comm-form",
        submit=False,
        actions=actions,
        actions_class="comm-actions",
        error=False,
        after=note,
    )
    result_card = ui.card(
        ui.output("尚未执行 MQTT 测试。", attrs="data-mqtt-result", class_name="comm-result"),
        title="结果",
        subtitle="步骤 / 回显 / 目标",
    )
    log_card = ui.card(
        ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无 MQTT 日志"),
        title="日志",
        subtitle="客户端步骤、回显与错误",
    )
    body = ui.grid(
        ui.card(form=form, title="MQTT 发布/订阅", subtitle="example 客户端连 50506"),
        ui.stack(result_card, log_card, gap="md", class_name="comm-stack"),
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "mqtt", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/mqtt。Handle GET /comm/mqtt."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
