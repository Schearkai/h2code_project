"""
# 通信测试：IoT 测试页 / Comm tests: IoT test page

GET /comm/iot：展示 ctx.iot 设备与最近消息，支持注册/注销模拟设备、向主题发布；MQTT broker 会把连接与
消息桥接到同一 hub（mqtt:<client_id> 设备、主题消息）。页面自动/手动刷新。
GET /comm/iot: shows ctx.iot devices and recent messages; register/unregister simulated devices and
publish topics. The MQTT broker bridges connections/messages into the same hub; auto/manual refresh.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "IoT 测试", "icon": "cpu", "order": 70}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 IoT 测试页内容。Build the IoT test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    header = ui.page_header(
        "IoT 测试",
        subtitle="ctx.iot 设备/主题/消息，并桥接 MQTT broker：MQTT 连接成为设备、消息进入 hub。",
        icon_name="cpu",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "IoT 不占独立端口：设备注册/注销与主题发布走 50501 后端 API，操作的是进程内 ctx.iot"
        "（h2code/server/iot/hub.py）。MQTT 测试页发布的消息与连接会由 50506 broker 桥接进来；"
        "消息列表最多保留最近 50 条，进程重启后清空。",
        tone="info",
    )
    devices_card = ui.card(
        ui.stack(
            ui.row(
                ui.text(
                    ["设备 ", ui.strong("0", attrs="data-iot-device-count")],
                    tag="span",
                    size="sm",
                    tone="muted",
                ),
                ui.text(
                    ["最近消息 ", ui.strong("0", attrs="data-iot-message-count")],
                    tag="span",
                    size="sm",
                    tone="muted",
                ),
                comm.status(ui, "加载中…", "data-iot-status"),
                ui.button(
                    "刷新", variant="secondary", size="sm", attrs='type="button" data-iot-refresh'
                ),
                ui.check(
                    "自动刷新（1.5s）", checked=True, attrs="data-iot-auto", class_name="comm-note"
                ),
                class_name="comm-meta",
                gap="sm",
            ),
            ui.log_view(attrs="data-iot-devices", class_name="comm-device-list"),
            gap="sm",
        ),
        title="设备（ctx.iot）",
        subtitle="MQTT 连接会注册为 mqtt:<client_id>；断开后标记离线",
    )
    messages_card = ui.card(
        ui.log_view(attrs="data-iot-messages", class_name="comm-msg-list"),
        title="最近消息",
        subtitle="ctx.iot 主题消息（含 MQTT 桥接）",
    )
    register_fields = [
        {
            "name": "id",
            "label": "设备 ID",
            "id": "iot-id",
            "value": "sensor-1",
            "placeholder": "sensor-1",
            "autocomplete": "off",
            "mono": True,
        },
        {
            "name": "name",
            "label": "名称",
            "id": "iot-name",
            "value": "示例传感器",
            "placeholder": "示例传感器",
        },
        {
            "name": "kind",
            "label": "类型",
            "id": "iot-kind",
            "value": "sensor",
            "placeholder": "sensor",
        },
    ]
    register_card = ui.card(
        form=ui.form(
            "iot-register",
            fields=register_fields,
            data={"data-iot-form": "register"},
            class_name="comm-form",
            submit="注册 / 替换设备",
            actions_class="comm-actions",
            error=False,
        ),
        title="注册模拟设备",
        subtitle="写入 ctx.iot（同名 ID 会替换）",
    )
    publish_fields = [
        {
            "name": "topic",
            "label": "Topic",
            "id": "iot-topic",
            "value": "example/sensor/temp",
            "placeholder": "example/sensor/temp",
            "autocomplete": "off",
            "attrs": 'spellcheck="false"',
            "mono": True,
        },
        {
            "name": "device_id",
            "label": "Device ID（选填）",
            "id": "iot-device",
            "value": "sensor-1",
            "placeholder": "sensor-1",
            "autocomplete": "off",
            "mono": True,
        },
        {
            "name": "payload",
            "label": "Payload",
            "id": "iot-payload",
            "value": "23.5",
            "placeholder": "23.5",
            "autocomplete": "off",
            "mono": True,
        },
    ]
    publish_card = ui.card(
        form=ui.form(
            "iot-publish",
            fields=publish_fields,
            data={"data-iot-form": "publish"},
            class_name="comm-form",
            submit="发布到 ctx.iot",
            actions_class="comm-actions",
            error=False,
        ),
        title="发布主题消息",
        subtitle="直接写入 ctx.iot；MQTT 桥接消息来自 50506",
    )
    log_card = ui.card(
        ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无 IoT 操作日志"),
        title="操作日志",
        subtitle="刷新、注册、注销、发布与错误",
    )
    body = ui.grid(
        ui.stack(devices_card, messages_card, gap="md", class_name="comm-stack"),
        ui.stack(register_card, publish_card, log_card, gap="md", class_name="comm-stack"),
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "iot", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/iot。Handle GET /comm/iot."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
