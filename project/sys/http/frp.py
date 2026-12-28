"""
# FRP 设置页面 / FRP settings page

GET /frp：仅 system 权限；配置 FRP 客户端（纯 Python 实现）的服务器地址/端口/认证 Token/TLS，以及
HTTP、HTTPS、TCP、UDP 代理的新增、修改与删除；保存后自动生效并随 sys 启动；页面显示运行状态、
代理注册状态、最近日志与启动/停止/重载控制。数据保存于 DataManager data["sys","frp"]
（project/sys/data/frp.sqlite3）；Token 不回显；权限/校验由 /api/frp/* 服务端强制。
GET /frp: system-only settings page for the pure-Python FRP client: server address/port/auth
token/TLS plus HTTP, HTTPS, TCP, UDP proxy add/edit/delete; saves auto-apply and the client starts
with sys; shows state, proxy registration, recent logs and start/stop/reload controls. Data lives in
DataManager data["sys","frp"] (project/sys/data/frp.sqlite3); the token is never echoed; validation
and permissions are enforced by /api/frp/*.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "FRP 设置", "icon": "network", "order": 60, "roles": ["system"]}


def _templates(ui: Any) -> str:
    """# 动态行/按钮使用的图标模板。Icon templates for dynamic rows/buttons."""
    return ui.icon_templates(
        {
            "edit": "edit",
            "trash": "trash",
            "plus": "plus",
            "refresh": "refresh",
            "play": "play",
            "stop": "stop",
            "reload": "refresh",
            "warning": "warning",
            "info": "info",
            "network": "network",
            "server": "server",
            "key": "key",
            "close": "close",
            "lock": "lock",
        },
        prefix="frp-tpl",
        class_name="frp-templates",
    )


def _dialogs(ui: Any) -> str:
    """# 代理编辑与删除确认对话框。Proxy edit and delete-confirm dialogs."""
    proxy = ui.modal(
        "frp-proxy-dialog",
        "新增代理",
        title_attrs="data-frp-proxy-title",
        form=ui.form(
            "frp-proxy",
            {"type": "http", "local-ip": "127.0.0.1"},
            "grid",
            data={"data-frp-proxy-form": ""},
            body_class="modal-body",
            actions_class="modal-foot",
            submit_last=True,
            actions=ui.button("取消", variant="secondary", attrs="data-modal-close"),
            submit={"label": "保存并应用", "attrs": "data-frp-proxy-submit"},
            error={"attrs": "data-frp-proxy-error"},
            fields=[
                {
                    "name": "id",
                    "type": "hidden",
                    "id": "frp-proxy-id",
                    "attrs": "data-frp-proxy-id",
                },
                {
                    "name": "name",
                    "label": "名称",
                    "id": "frp-proxy-name",
                    "placeholder": "例如 web / ssh / game",
                    "hint": "1..64 位字母、数字、_ . : -；全局唯一。",
                    "required": True,
                    "autocomplete": "off",
                    "attrs": 'data-frp-proxy-name spellcheck="false"',
                },
                {
                    "name": "type",
                    "label": "类型",
                    "type": "select",
                    "id": "frp-proxy-type",
                    "attrs": "data-frp-proxy-type",
                    "options": [
                        ("http", "HTTP"),
                        ("https", "HTTPS"),
                        ("tcp", "TCP"),
                        ("udp", "UDP"),
                    ],
                    "hint": "HTTP/HTTPS 按域名；TCP/UDP 按远端端口。",
                },
                {
                    "name": "local-ip",
                    "label": "本地 IP",
                    "id": "frp-proxy-local-ip",
                    "placeholder": "127.0.0.1",
                    "hint": "本机被穿透服务监听的地址，通常 127.0.0.1。",
                    "autocomplete": "off",
                    "attrs": 'data-frp-proxy-local-ip spellcheck="false"',
                },
                {
                    "name": "local-port",
                    "label": "本地端口",
                    "type": "number",
                    "id": "frp-proxy-local-port",
                    "min": 1,
                    "max": 65535,
                    "step": 1,
                    "placeholder": "例如 5001",
                    "required": True,
                    "attrs": "data-frp-proxy-local-port",
                },
                {
                    "name": "remote-port",
                    "label": "远端端口（TCP/UDP）",
                    "type": "number",
                    "id": "frp-proxy-remote-port",
                    "min": 1,
                    "max": 65535,
                    "step": 1,
                    "placeholder": "frps 上暴露的端口，例如 22666",
                    "hint": "TCP/UDP 必填；与其它 TCP/UDP 代理的远端端口不能重复。",
                    "wrapper_attrs": 'data-frp-field="remotePort"',
                    "attrs": "data-frp-proxy-remote-port",
                },
                {
                    "name": "domains",
                    "label": "自定义域名（HTTP/HTTPS）",
                    "type": "textarea",
                    "id": "frp-proxy-domains",
                    "rows": 3,
                    "span": 2,
                    "class_name": "frp-textarea",
                    "wrapper_attrs": 'data-frp-field="customDomains"',
                    "placeholder": "web.example.com\n*.example.com",
                    "hint": "每行一个（也可用逗号分隔），1..8 个；支持 *.example.com；"
                    "同一域名可同时用于 HTTP 与 HTTPS，同类型内不可重复。",
                    "attrs": 'data-frp-proxy-domains spellcheck="false"',
                },
                {
                    "name": "enabled",
                    "type": "checkbox",
                    "bare": True,
                    "check_class": "frp-check",
                    "text": "启用该代理（保存后立即注册；取消勾选只保存不注册）",
                    "attrs": "data-frp-proxy-enabled",
                    "checked": True,
                },
            ],
        ),
    )
    delete = ui.modal(
        "frp-delete-dialog",
        "删除代理",
        size="sm",
        body=[
            ui.text(
                [
                    "确定删除代理 ",
                    ui.text("", tag="span", mono=True, attrs="data-frp-delete-name"),
                    " 吗？",
                ]
            ),
            ui.text(
                "删除后保存配置并自动重载 FRP 客户端；该代理会立即从 frps 注销。",
                size="sm",
                tone="muted",
            ),
            ui.error_line(attrs="data-frp-delete-error"),
        ],
        actions=[
            ui.button("取消", variant="secondary", attrs="data-modal-close"),
            ui.button(
                "删除",
                variant="danger",
                icon_name="trash",
                attrs='type="button" data-frp-delete-confirm',
            ),
        ],
    )
    return proxy + delete


def _card_head(ui: Any, title: Any, subtitle: str, *, extra: Any = None) -> Any:
    """# FRP 卡片头（标题/副标题/右侧操作）。FRP card head with title, subtitle and actions."""
    left = ui.stack(
        ui.title(title, level=2, size="sm", class_name="frp-card-title"),
        ui.text(subtitle, size="sm", tone="muted", class_name="frp-card-sub"),
        gap="sm",
    )
    return ui.row(left, extra, align="between", class_name="frp-card-head")


def _status_item(ui: Any, label: str, value: Any) -> Any:
    """# 运行状态键值项。Runtime status item."""
    return ui.stack(
        ui.text(label, tag="span", size="xs", tone="muted", class_name="frp-status-label"),
        value,
        gap="sm",
        class_name="frp-status-item",
    )


def _empty_inline(ui: Any, icon_name: str, title: str, hint: str, attrs: str) -> Any:
    """# 卡片内空状态（代理/日志）。Inline empty state for proxies/logs."""
    return ui.row(
        ui.icon(icon_name),
        ui.stack(
            ui.text(title, tag="div", weight="semibold", class_name="empty-title"),
            ui.text(hint, tag="div", size="sm", tone="muted", class_name="empty-hint"),
            gap="sm",
        ),
        gap="md",
        class_name="frp-empty-inline",
        attrs=attrs,
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成 FRP 设置页面内容。Build the FRP settings page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "FRP 设置",
        subtitle="配置纯 Python FRP 客户端：服务器地址/端口/认证 Token/TLS，以及 HTTP、HTTPS、TCP、UDP "
        "代理；保存后自动生效并随 sys 启动。仅 system 权限可见。",
        icon_name="network",
        actions=[
            ui.button(
                "刷新",
                variant="ghost",
                size="sm",
                icon_name="refresh",
                attrs="data-frp-refresh",
            )
        ],
    )
    note = ui.note(
        ui.text(
            [
                "配置保存在 ",
                ui.code('data["sys","frp"]'),
                "（",
                ui.code("project/sys/data/frp.sqlite3"),
                "）；Token 保存在本地 DB（0600）且不会回显，仅首次/更换时填写。保存后自动停止旧客户端并按新"
                "配置重连；",
                ui.code("sys"),
                " 启动时自动拉起已配置的 FRP 客户端。",
            ]
        ),
        ui.text(
            [
                "HTTP/HTTPS 按自定义域名路由（frps 的 vhost HTTP/HTTPS 端口）；TCP/UDP 按 frps 远端端口；"
                "本地服务请监听对应 ",
                ui.code("localIP:localPort"),
                "。TLS 开启且未配置 CA、未勾选证书校验时只加密不校验证书（同官方 frpc 默认，"
                "frps 默认自签名/随机证书也可连接）；如需校验请勾选使用系统 CA 或填写 CA 文件。"
                "TLS 关闭时登录/控制连接改为明文，仅建议在可信网络或 frps 未启用 TLS 时使用。",
            ]
        ),
        tone="info",
        class_name="frp-note",
    )
    status_title = ui.row(
        ui.text("", tag="span", class_name="frp-state-dot", attrs="data-frp-state-dot"),
        ui.strong("运行状态"),
        ui.text(
            "DISABLED",
            tag="span",
            size="xs",
            class_name="badge badge-neutral",
            attrs="data-frp-state",
        ),
        ui.text(
            "",
            tag="span",
            size="xs",
            tone="muted",
            class_name="badge badge-neutral",
            attrs="data-frp-state-hint hidden",
        ),
        gap="sm",
        class_name="frp-status-title",
    )
    status_actions = ui.actions(
        ui.button("启动", size="sm", icon_name="play", attrs="data-frp-start"),
        ui.button("停止", variant="secondary", size="sm", icon_name="stop", attrs="data-frp-stop"),
        ui.button(
            "重载", variant="secondary", size="sm", icon_name="refresh", attrs="data-frp-reload"
        ),
        class_name="frp-status-actions",
    )
    status_head = ui.row(
        status_title,
        status_actions,
        align="between",
        class_name="frp-status-head",
    )
    status_grid = ui.grid(
        _status_item(
            ui,
            "服务器",
            ui.text("未配置", tag="span", mono=True, attrs="data-frp-status-server"),
        ),
        _status_item(ui, "Run ID", ui.text("—", tag="span", mono=True, attrs="data-frp-run-id")),
        _status_item(
            ui, "Generation", ui.text("—", tag="span", mono=True, attrs="data-frp-generation")
        ),
        _status_item(ui, "代理", ui.text("—", tag="span", attrs="data-frp-status-proxies")),
        columns=4,
        gap="sm",
        class_name="frp-status-grid",
    )
    status = ui.card(
        [
            status_head,
            status_grid,
            ui.text(
                "",
                class_name="frp-last-error",
                attrs='role="alert" data-frp-last-error hidden',
            ),
        ],
        bare=True,
        class_name="frp-status-card",
        attrs='aria-label="FRP 运行状态"',
    )
    token_row = ui.row(
        ui.input(
            id="frp-token",
            name="token",
            type="password",
            placeholder="首次配置必填",
            attrs='data-frp-token autocomplete="new-password" spellcheck="false"',
        ),
        ui.button("显示", variant="secondary", size="sm", attrs="data-frp-token-toggle"),
        gap="sm",
        class_name="frp-token-row",
    )
    server_form = ui.form(
        "frp-server",
        data={"data-frp-server-form": ""},
        class_name="frp-form",
        actions_class="frp-form-actions",
        actions=ui.text(
            "尚未保存", tag="span", size="sm", tone="muted", attrs="data-frp-server-state"
        ),
        submit={
            "label": "保存服务器设置",
            "icon_name": "save",
            "attrs": "data-frp-server-save",
        },
        error={"attrs": "data-frp-server-error"},
        fields=[
            {
                "name": "server-addr",
                "label": "服务器地址",
                "id": "frp-server-addr",
                "placeholder": "例如 frps.example.com 或 127.0.0.1",
                "autocomplete": "off",
                "attrs": 'data-frp-server-addr spellcheck="false"',
                "hint": "frps 的域名或 IP（不含 scheme/路径）。",
                "required": True,
            },
            {
                "name": "server-port",
                "label": "服务器端口",
                "type": "number",
                "id": "frp-server-port",
                "min": 1,
                "max": 65535,
                "step": 1,
                "placeholder": "例如 7000",
                "attrs": "data-frp-server-port",
                "hint": "frps 的 bindPort（常见 7000/4000）。",
                "required": True,
            },
            {
                "type": "custom",
                "name": "token",
                "label": "认证 Token",
                "for_id": "frp-token",
                "hint": "Token 不回显；留空表示保持已存 Token。",
                "hint_attrs": "data-frp-token-hint",
                "html": token_row,
            },
            {
                "name": "tls",
                "type": "checkbox",
                "bare": True,
                "check_class": "frp-check",
                "text": "启用 TLS（推荐；frps 未启用 TLS 时关闭）",
                "attrs": "data-frp-tls",
                "checked": True,
            },
            {
                "name": "tls-name",
                "label": "TLS 服务器名（可选）",
                "id": "frp-tls-name",
                "placeholder": "默认使用服务器地址；用于 SNI/证书校验",
                "autocomplete": "off",
                "attrs": 'data-frp-tls-name spellcheck="false"',
            },
            {
                "name": "tls-verify",
                "type": "checkbox",
                "bare": True,
                "check_class": "frp-check",
                "text": "使用系统 CA 校验 frps 证书（默认关闭，与官方 frpc 默认一致）",
                "attrs": "data-frp-tls-verify",
                "hint": "未勾选且未填 CA 文件时只加密、不校验证书；frps 用自签名/随机证书时保持关闭即可。",
            },
            {
                "name": "tls-ca",
                "label": "TLS CA 证书文件（可选）",
                "id": "frp-tls-ca",
                "placeholder": "/path/to/frps-ca.pem",
                "autocomplete": "off",
                "attrs": 'data-frp-tls-ca spellcheck="false"',
                "hint": "绝对路径；填写后校验证书链与主机名（优先于系统 CA）。",
            },
        ],
    )
    server = ui.card(
        [
            _card_head(ui, "服务器设置", "frps 地址、端口、认证 Token 与 TLS；保存后自动应用。"),
            server_form,
        ],
        bare=True,
        class_name="frp-server-card",
        attrs='aria-label="FRP 服务器设置"',
    )
    proxies_head = _card_head(
        ui,
        [
            "代理 ",
            ui.text(
                "0",
                tag="span",
                size="xs",
                tone="muted",
                class_name="badge badge-neutral",
                attrs="data-frp-proxy-count",
            ),
        ],
        "HTTP / HTTPS 按域名，TCP / UDP 按远端端口；编辑或删除后自动重载。",
        extra=ui.button("新增代理", size="sm", icon_name="plus", attrs="data-frp-proxy-add"),
    )
    proxies_table = ui.table(
        ["类型", "名称", "本地目标", "远端 / 域名", "注册状态", "操作"],
        [],
        class_name="frp-table",
        tbody_attrs="data-frp-proxies",
        empty="",
    )
    proxies_empty = _empty_inline(
        ui,
        "network",
        "还没有代理",
        "点击「新增代理」配置 HTTP、HTTPS、TCP 或 UDP 穿透。",
        "data-frp-proxies-empty hidden",
    )
    proxies = ui.card(
        [proxies_head, proxies_table, proxies_empty],
        bare=True,
        class_name="frp-proxies-card",
        attrs='aria-label="FRP 代理"',
    )
    log_controls = ui.row(
        ui.text("每页", tag="span", size="xs", tone="muted", class_name="frp-log-label"),
        ui.select(
            id="frp-log-limit",
            name="limit",
            options=[
                ("20", "20"),
                ("50", "50"),
                ("100", "100"),
                ("200", "200"),
                ("500", "500"),
            ],
            selected="20",
            class_name="frp-log-select",
            attrs="data-frp-log-limit",
        ),
        gap="sm",
        class_name="frp-log-controls",
    )
    logs_head = _card_head(
        ui,
        "运行日志",
        "最近运行时事件（脱敏、不含 Token）；默认显示 20 条。",
        extra=log_controls,
    )
    logs_table = ui.table(
        ["时间", "级别", "事件", "消息"],
        [],
        class_name="frp-table frp-log-table",
        tbody_attrs="data-frp-logs",
        empty="",
    )
    logs_empty = _empty_inline(
        ui,
        "info",
        "暂无日志",
        "启动 FRP 客户端后，连接、注册、重连与错误事件会显示在这里。",
        "data-frp-logs-empty hidden",
    )
    logs_foot = ui.row(
        ui.text("—", tag="span", size="sm", tone="muted", attrs="data-frp-logs-meta"),
        align="end",
        class_name="frp-logs-foot",
    )
    logs = ui.card(
        [logs_head, logs_table, logs_empty, logs_foot],
        bare=True,
        class_name="frp-logs-card",
        attrs='aria-label="FRP 运行日志"',
    )
    return (
        ui.stylesheet("/static/css/frp.css")
        + ui.script("/static/js/pages/frp.js")
        + ui.stack(
            header,
            note,
            _templates(ui),
            status,
            ui.grid(server, proxies, columns=2, gap="lg", class_name="frp-layout"),
            logs,
            _dialogs(ui),
            gap="lg",
        )
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /frp。Handle GET /frp."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
