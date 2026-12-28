"""
# KAI 加密页面 / KAI encryption page

GET /kai：仅 system 权限；设置 KAI 密钥（data["sys","kai","pass"]，至少 4 字符、长度不限，
实际密钥 = 密钥 + 本机唯一 ID），在文件目录中勾选任意格式文件批量加密/解密，并查看或一键
解密 data["sys","kai","encrypted"] 中记录的已加密文件。加密成功后删除原文件并生成 .kai；
记录与口令由 /api/kai/* 服务端校验；成功操作后页面自动刷新。
GET /kai: system-only page to set the KAI key (data["sys","kai","pass"], min 4 chars, no upper
limit; effective key = key + machine id), batch encrypt/decrypt any file format in a file tree,
and review or one-click decrypt recorded files under data["sys","kai","encrypted"]. Encryption
removes the plaintext and writes .kai; /api/kai/* validate everything server-side; successful
operations reload the page.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from h2code.error import H2Error
from h2code.kai import MIN_PASSPHRASE_CHARS, get_machine_id, get_passphrase

PAGE = {"name": "KAI 加密", "icon": "lock", "order": 55, "roles": ["system"]}

_RECORDS_PATH = ("sys", "kai", "encrypted")


def _timestamp(value: Any) -> float:
    """# 安全转换记录时间戳。Coerce a record timestamp."""
    try:
        return float(value or 0)
    except TypeError, ValueError:
        return 0.0


def _records(ctx: Any) -> list[dict[str, Any]]:
    """# 读取并排序已加密记录。Read and sort encrypted-file records."""
    raw = ctx.data.get(_RECORDS_PATH, [])
    if not isinstance(raw, list):
        return []
    records: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        source = item.get("source")
        encrypted = item.get("encrypted")
        if not isinstance(source, str) or not source:
            continue
        if not isinstance(encrypted, str) or not encrypted:
            continue
        records.append(item)
    records.sort(key=lambda item: _timestamp(item.get("created_at")), reverse=True)
    return records


def _fmt_size(value: Any) -> str:
    """# 文件大小文本。Format a file size."""
    try:
        size = int(value or 0)
    except TypeError, ValueError:
        return "—"
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def _fmt_time(value: Any) -> str:
    """# 时间戳转本地时间文本。Format a timestamp."""
    stamp = _timestamp(value)
    if not stamp:
        return "—"
    try:
        return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M:%S")
    except OSError, OverflowError, ValueError:
        return "—"


def _templates(ui: Any) -> str:
    """# 动态树节点使用的图标模板。Icon templates for dynamic tree nodes."""
    return ui.icon_templates(
        {
            "chevron": "chevron-right",
            "folder": "folder",
            "file": "file-text",
            "lock": "lock",
            "key": "key",
        },
        prefix="kai-tpl",
        class_name="kai-templates",
    )


def _pass_card(ui: Any, configured: bool) -> str:
    """# KAI 密钥卡片：状态 + 口令表单。KAI key card: status plus passphrase form."""
    status = (
        ui.badge("已设置", tone="success") if configured else ui.badge("未设置", tone="warning")
    )
    info = ui.kv(
        [
            ("当前状态", status),
            ("密钥派生", "KAI 密钥 + 本机唯一 ID 摘要"),
        ]
    )
    form = ui.form(
        "kai-pass",
        {"pass": ""},
        "stack",
        card=False,
        data={"data-kai-pass-form": ""},
        fields=[
            {
                "name": "pass",
                "label": "KAI 密钥",
                "type": "password",
                "id": "kai-pass-input",
                "placeholder": f"至少 {MIN_PASSPHRASE_CHARS} 个字符",
                "autocomplete": "new-password",
                "minlength": MIN_PASSPHRASE_CHARS,
                "required": True,
                "toggle": True,
                "hint": "长度不限、最少 4 个字符；已设置时不回显，保存后立即生效。",
            }
        ],
        error={"attrs": "data-kai-pass-error"},
        submit={"label": "保存密钥", "icon_name": "save", "attrs": "data-kai-pass-submit"},
    )
    return ui.card(
        info,
        form=form,
        title="KAI 密钥",
        subtitle="加密密钥由「KAI 密钥 + 本机唯一 ID」派生；已有加密文件时须先全部解密才能更换。",
    )


def _tree_card(ui: Any, can_operate: bool) -> str:
    """# 文件目录卡片：可勾选树 + 加密/解密按钮。File tree card with checkboxes and actions."""
    disabled = "" if can_operate else " disabled"
    toolbar = ui.row(
        ui.check("全选可见文件", attrs="data-kai-select-all"),
        ui.text(
            "已选 0 项",
            tag="span",
            size="sm",
            tone="muted",
            attrs="data-kai-selected-count",
        ),
        ui.row(
            ui.button(
                "刷新",
                variant="ghost",
                size="sm",
                icon_name="refresh",
                attrs="data-kai-refresh",
            ),
            ui.button(
                "加密所选",
                icon_name="lock",
                attrs=f"data-kai-encrypt{disabled}",
            ),
            ui.button(
                "解密所选",
                variant="secondary",
                icon_name="key",
                attrs=f"data-kai-decrypt{disabled}",
            ),
            gap="sm",
            class_name="kai-toolbar-actions",
        ),
        align="between",
        class_name="kai-toolbar",
    )
    tree = ui.log_view(class_name="kai-tree", attrs="data-kai-tree")
    result = ui.log_view(class_name="kai-result", attrs="data-kai-result hidden")
    return ui.card(
        ui.stack(toolbar, tree, result, gap="sm"),
        title="文件目录",
        subtitle=(
            "勾选任意格式文件批量加密/解密（.py 加密为同名 .kai，其它为 name.kai）；"
            "每次请求最多 500 个，页面自动分批。"
        ),
    )


def _records_card(ui: Any, records: list[dict[str, Any]], can_operate: bool) -> str:
    """# 已加密记录卡片：勾选 + 一键解密。Encrypted records card with one-click decrypt."""
    title = f"已加密文件（{len(records)}）"
    if not records:
        return ui.card(
            ui.alert("暂无已加密文件。加密成功后，原始路径与密文路径会记录在这里。", tone="info"),
            title=title,
            subtitle='记录保存在 data["sys","kai","encrypted"]。',
        )
    rows: list[list[Any]] = []
    for item in records:
        source = str(item.get("source") or "")
        encrypted = str(item.get("encrypted") or "")
        rows.append(
            [
                ui.check(
                    "",
                    value=encrypted,
                    attrs='data-kai-record aria-label="选择此加密文件"',
                ),
                ui.text(source, tag="span", mono=True, size="sm"),
                ui.text(encrypted, tag="span", mono=True, size="sm"),
                ui.text(_fmt_size(item.get("size")), tag="span", size="sm", tone="muted"),
                ui.text(_fmt_time(item.get("created_at")), tag="span", size="sm", tone="muted"),
            ]
        )
    disabled = "" if can_operate else " disabled"
    toolbar = ui.row(
        ui.check("全选", attrs="data-kai-record-all"),
        ui.button(
            "一键解密",
            icon_name="key",
            attrs=f"data-kai-record-decrypt{disabled}",
        ),
        align="between",
        class_name="kai-toolbar",
    )
    table = ui.table(
        ["", "原始文件", "加密文件", "大小", "加密时间"],
        rows,
        attrs="data-kai-records-table",
    )
    return ui.card(
        ui.stack(toolbar, table, gap="sm"),
        title=title,
        subtitle="勾选记录后一键解密会还原原始文件并移除对应 .kai 与记录。",
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成 KAI 页面内容。Build the KAI page content."""
    del request
    ui = ctx.module.load_module("sys/admin/ui")
    configured = get_passphrase(ctx.data) is not None
    machine_ok = get_machine_id() is not None
    can_operate = configured and machine_ok
    records = _records(ctx)
    header = ui.page_header(
        "KAI 加密",
        subtitle="配置 KAI 密钥，批量加密/解密本地文件；.kai 模块加载时自动解密到内存。",
        icon_name="lock",
    )
    warning = ui.alert(
        "KAI 加密绑定本机：密钥 = 你设置的 KAI 密钥 + 本机唯一 ID 摘要。加密会删除原始文件并生成"
        " .kai；迁移电脑前必须先一键解密，否则 .kai 无法还原。密钥丢失后密文无法解密，请妥善保管。",
        tone="warning",
    )
    machine_alert: Any = None
    if not machine_ok:
        machine_alert = ui.alert(
            "无法读取本机唯一 ID，加密与解密暂不可用；请在受支持的平台（Windows / macOS / Linux）"
            " 上以正常权限运行。",
            tone="danger",
        )
    return ui.stack(
        ui.stylesheet("/static/css/kai.css"),
        header,
        warning,
        machine_alert,
        _pass_card(ui, configured),
        _tree_card(ui, can_operate),
        _records_card(ui, records, can_operate),
        _templates(ui),
        ui.script("/static/js/pages/kai.js"),
        gap="lg",
        attrs=f'data-kai-root data-kai-can-operate="{"1" if can_operate else "0"}"',
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /kai（仅 system）。Handle GET /kai (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
