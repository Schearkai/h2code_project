"""
# 通信测试：API 测试页 / Comm tests: API test page

GET /comm/api：浏览器直连 example 的 50502 API 测试服务；支持方法/路径/Header/Body、预置端点、
状态码/耗时/响应展示与请求日志。
GET /comm/api: browser talks directly to example's 50502 API test server; supports method/path/
headers/body, presets, status/latency/response and a request log.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "API 测试", "icon": "code", "order": 10}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 API 测试页内容。Build the API test page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    comm = ctx.module.load_module("example/comm/ui")
    p = comm.ports(ctx)
    api_port = p["api_test"]
    header = ui.page_header(
        "API 测试",
        subtitle="页面直连 50502 API 测试服务：方法、路径、Header、Body 与响应/耗时/日志。",
        icon_name="code",
        actions=[
            ui.button(
                "通信测试总览", variant="secondary", size="sm", icon_name="network", href="/comm"
            )
        ],
    )
    intro = ui.alert(
        "页面直接请求 example 的 API 服务（50502，CORS 已开启）；预置端点：GET /hello、/time、/json、"
        "/headers，POST /echo，SSE /events。目标地址由当前主机名 + 实际端口 {api_port} 组成；"
        "只访问 example 自己的测试服务，不代理任意外部 URL。",
        tone="info",
    )
    presets = ui.row(
        *(
            ui.button(
                label,
                variant="secondary",
                size="sm",
                attrs=f'type="button" data-api-preset="{key}"',
            )
            for key, label in (
                ("hello", "GET /hello"),
                ("time", "GET /time"),
                ("json", "GET /json"),
                ("echo", "POST /echo"),
                ("headers", "GET /headers"),
            )
        ),
        class_name="comm-presets",
        gap="sm",
    )
    fields = [
        {
            "name": "method",
            "label": "方法",
            "type": "select",
            "id": "api-method",
            "options": [
                ("GET", "GET"),
                ("POST", "POST"),
                ("PUT", "PUT"),
                ("PATCH", "PATCH"),
                ("DELETE", "DELETE"),
                ("HEAD", "HEAD"),
            ],
            "value": "GET",
            "attrs": "data-api-method",
        },
        {
            "name": "path",
            "label": "路径（服务内）",
            "id": "api-path",
            "value": "/hello",
            "placeholder": "/hello",
            "autocomplete": "off",
            "attrs": 'data-api-path spellcheck="false"',
            "mono": True,
        },
        {"name": "presets", "type": "custom", "raw": True, "html": presets},
        {
            "name": "headers",
            "label": "请求 Header（JSON 对象）",
            "type": "textarea",
            "id": "api-headers",
            "value": '{\n  "X-Demo": "h2code"\n}',
            "rows": 3,
            "attrs": 'data-api-headers spellcheck="false"',
            "mono": True,
        },
        {
            "name": "body",
            "label": "请求 Body（仅非 GET/HEAD 发送）",
            "type": "textarea",
            "id": "api-body",
            "rows": 5,
            "placeholder": "POST /echo 可填 JSON",
            "attrs": 'data-api-body spellcheck="false"',
            "mono": True,
        },
    ]
    actions = comm.target(ui, "目标 ", ui.strong(f"http://<当前主机>:{api_port}")) + comm.status(
        ui, "等待发送", "data-api-status"
    )
    form = ui.form(
        "api",
        fields=fields,
        data={"data-comm-form": "api"},
        class_name="comm-form",
        submit="发送请求",
        actions=actions,
        actions_class="comm-actions",
        error=False,
    )
    result_card = ui.card(
        ui.stack(
            ui.row(
                ui.text("尚未发送请求", tag="span", size="sm", tone="muted"),
                class_name="comm-meta",
                attrs="data-api-meta",
                gap="sm",
            ),
            ui.output(
                "选择预置端点或填写路径后点击“发送请求”。",
                attrs="data-api-result",
                class_name="comm-result",
            ),
            gap="sm",
        ),
        title="响应",
        subtitle="状态码 / Content-Type / 耗时 / 响应原文",
    )
    log_card = ui.card(
        ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无请求日志"),
        title="请求日志",
        subtitle="发送与响应都会记录（最多保留 200 行）",
    )
    body = ui.grid(
        ui.card(form=form, title="请求", subtitle="直连 50502 · 自动处理 CORS 预检"),
        ui.stack(result_card, log_card, gap="md", class_name="comm-stack"),
        columns=2,
        gap="md",
        class_name="comm-grid",
    )
    return comm.shell(ctx, ui, "api", header, intro, body)


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /comm/api。Handle GET /comm/api."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
