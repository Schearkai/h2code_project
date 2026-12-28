"""
# 通信测试页面公共片段 / Comm test page helpers

读取实际端口并输出测试页外壳（样式、端口 data-*、stack 容器与 comm.js 脚本）；另提供目标/状态/备注等
comm 域组件。页面只组合 ui.* 组件，不写布局 HTML。
Reads actual ports and renders the test-page shell (stylesheet, data-*-port attributes, stack frame
and comm.js script), plus comm note/target/status helpers; pages compose ui.* components only.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


def ports(ctx: Any) -> dict[str, int]:
    """# 返回实际服务端口（含测试端口 0 解析）。Return actual service ports."""
    service_ports = ctx.module.load_module("example/service_ports")
    return service_ports.all_ports(ctx)


def shell(ctx: Any, ui: Any, page: str, *children: Any) -> Any:
    """# 通信测试页外壳：样式 + 端口 data + stack + 脚本。Comm page shell."""
    p = ports(ctx)
    attrs = (
        f'data-comm-page="{page}"'
        f' data-api-port="{p["api_test"]}" data-ws-port="{p["ws_test"]}"'
        f' data-sse-port="{p["api_test"]}" data-tcp-port="{p["tcp_test"]}"'
        f' data-udp-port="{p["udp_test"]}" data-mqtt-port="{p["mqtt"]}"'
    )
    return (
        ui.stylesheet("/static/css/comm.css")
        + ui.stack(*children, class_name="comm", attrs=attrs, gap="lg")
        + ui.script("/static/js/pages/comm.js")
    )


def target(ui: Any, *children: Any, attrs: str = "") -> Any:
    """# 目标标签（comm-target；可带 data-* 钩子）。Target badge."""
    return ui.text(list(children), tag="span", class_name="comm-target", attrs=attrs)


def status(ui: Any, label: str, attrs: str) -> Any:
    """# 状态标签（comm-status；className 由 comm.js 更新）。Status badge."""
    return ui.text(label, tag="span", class_name="comm-status", attrs=attrs)


def note(ui: Any, *children: Any) -> Any:
    """# 链路/说明提示（comm-note）。Comm note."""
    return ui.note(*children, tone="muted", icon_name=None, class_name="comm-note")


def port_card(ui: Any, name: str, port: int, note: str, *, label: str = "") -> Any:
    """# 端口卡片（stack + text 组件）。Port card built from stack/text components."""
    title = label or name
    return ui.stack(
        ui.text(title, tag="span", size="sm", tone="muted", class_name="comm-port-name"),
        ui.text(
            port,
            tag="span",
            size="lg",
            weight="semibold",
            mono=True,
            class_name="comm-port-value",
        ),
        ui.text(note, tag="span", size="xs", tone="subtle", class_name="comm-port-desc"),
        gap="sm",
        class_name="comm-port",
    )
