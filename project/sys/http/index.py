"""
# 后台首页 / Admin dashboard page

GET /：概览卡片（运行阶段、项目/运行数、最近错误、实例）、项目表（状态/PID/累计重启/服务器/
最近错误条数，单项目与全部 Reload）、最近错误与最近日志、快捷入口；数据由现有 AdminService 的
overview/projects/logs/errors 方法提供，交互走现有 /api/projects/reload。项目错误数来自最近 100 条
ERROR/CRITICAL 分项目计数，累计重启来自 sys 观测（见 sys/admin/observability.py）。
GET /: overview cards (phase, projects/running, recent errors, instance), project table (state,
PID, restarts, servers, error; single and reload-all), recent errors/logs and quick links. Data
comes from the existing AdminService overview/projects/logs/errors methods; actions use the
existing /api/projects/reload endpoint.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from h2code.error import H2Error

PAGE = {"name": "首页", "icon": "home", "order": 0, "roles": ["system", "admin"]}

_STATES: dict[str, tuple[str, str]] = {
    "RUNNING": ("运行中", "success"),
    "STARTING": ("启动中", "info"),
    "STOPPING": ("停止中", "warning"),
    "RESTARTING": ("重启中", "warning"),
    "FAILED": ("失败", "danger"),
    "STOPPED": ("已停止", "neutral"),
    "DISABLED": ("已禁用", "neutral"),
    "UNKNOWN": ("未知", "neutral"),
}


def _json(response: Any) -> dict[str, Any]:
    """# 读取 AdminService 的 JSON 响应体。Read an AdminService JSON response body."""
    body = getattr(response, "body", b"{}")
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else str(body))
    except ValueError, UnicodeDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _fmt_time(value: Any) -> str:
    """# 时间戳转本地时间文本。Format a timestamp for display."""
    try:
        return datetime.fromtimestamp(float(value)).strftime("%m-%d %H:%M:%S")
    except TypeError, ValueError, OSError:
        return "—"


def _status_badge(ui: Any, state: Any) -> Any:
    """# 项目状态徽章。Project state badge."""
    key = str(state or "UNKNOWN").upper()
    label, tone = _STATES.get(key, (key, "neutral"))
    return ui.badge(label, tone=tone)


def _server_text(servers: Any) -> str:
    """# 服务器列表文本。Format server list text."""
    if not isinstance(servers, list) or not servers:
        return "—"
    parts: list[str] = []
    for item in servers:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "server")
        name = str(item.get("name") or "")
        port = item.get("port")
        label = f"{kind}:{port}" if port is not None else kind
        if name:
            label = f"{name} · {label}"
        parts.append(label)
    return " / ".join(parts) or "—"


def _dot(ui: Any) -> Any:
    """# 元信息分隔圆点。Meta separator dot."""
    return ui.text("", tag="span", class_name="dot", attrs='aria-hidden="true"')


def _time_cell(ui: Any, value: Any) -> Any:
    """# 等宽时间单元格。Monospace time cell."""
    return ui.text(_fmt_time(value), tag="span", mono=True, class_name="nowrap")


def _log_context(row: Any) -> dict[str, Any]:
    """# 读取日志行 context（兼容 JSON 字符串）。Read a log row context safely."""
    if not isinstance(row, dict):
        return {}
    value = row.get("context")
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _location_text(file_value: Any, line: Any, function: Any) -> str:
    """# 生成 file:line · function 形式的定位文本。Build compact source location text."""
    name = str(file_value or "").strip()
    if not name:
        return ""
    if isinstance(line, int) and not isinstance(line, bool):
        name += ":" + str(line)
    elif isinstance(line, str) and line.strip():
        name += ":" + line.strip()
    function_name = str(function or "").strip()
    return name + (" · " + function_name if function_name else "")


def _log_location(ui: Any, row: Any) -> Any:
    """# 渲染日志位置、上一调用帧与完整堆栈。Render location/caller and traceback details."""
    context = _log_context(row)
    place = _location_text(
        context.get("error_file"), context.get("error_line"), context.get("error_function")
    )
    if not place:
        return ui.text("—", tag="span", tone="subtle")
    parts: list[Any] = [
        ui.text(place, tag="div", size="xs", mono=True, class_name="cell-wrap")
    ]
    caller = _location_text(
        context.get("caller_file"), context.get("caller_line"), context.get("caller_function")
    )
    if caller:
        parts.append(
            ui.text(
                "← " + caller,
                tag="div",
                size="xs",
                tone="subtle",
                mono=True,
                class_name="cell-wrap",
            )
        )
    trace = context.get("traceback")
    if isinstance(trace, str) and trace.strip():
        parts.append(ui.disclosure("完整堆栈", ui.code_block(trace)))
    return ui.stack(*parts, gap="sm", class_name="log-location")


def _system_control_card(ui: Any) -> Any:
    """# 首页系统控制卡：运行期调试开关与系统级开机守护注册。System control card."""
    debug_state = ui.text("检查中…", tag="span", size="sm", tone="muted", id="system-debug-state")
    debug_button = ui.button(
        "检查中…",
        variant="secondary",
        size="sm",
        attrs='id="system-debug-button" data-system-action="debug" disabled',
    )
    service_state = ui.text(
        "检查中…", tag="span", size="sm", tone="muted", id="system-service-state"
    )
    service_button = ui.button(
        "检查中…",
        variant="secondary",
        size="sm",
        attrs='id="system-service-button" data-system-action="service" disabled',
    )
    return ui.card(
        ui.stack(
            ui.row(
                ui.text("调试模式", tag="span", weight="medium"),
                debug_state,
                debug_button,
                class_name="system-control-row",
            ),
            ui.row(
                ui.text("开机守护", tag="span", weight="medium"),
                service_state,
                service_button,
                class_name="system-control-row",
            ),
            gap="sm",
        ),
        title="系统控制",
        subtitle=(
            "调试模式立即生效，重启后恢复 init 默认；开机守护只写系统自启配置"
            "（下次开机生效），不停止当前实例。macOS 注册/卸载会请求管理员授权。"
        ),
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成首页内容。Build the dashboard content."""
    service = ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)
    ui = ctx.module.load_module("sys/admin/ui")
    frame = ctx.module.load_module("sys/admin/frame")
    overview = _json(service.overview(ctx, request))
    logs_payload = _json(service.logs(ctx, request))
    errors_payload = _json(service.errors(ctx, request))
    runtime = overview.get("runtime") if isinstance(overview.get("runtime"), dict) else {}
    projects = overview.get("projects") if isinstance(overview.get("projects"), list) else []
    counts = overview.get("counts") if isinstance(overview.get("counts"), dict) else {}
    phase = str(runtime.get("phase") or "UNKNOWN")
    logs = logs_payload.get("logs") if isinstance(logs_payload.get("logs"), list) else []
    errors = errors_payload.get("errors") if isinstance(errors_payload.get("errors"), list) else []

    error_rows: list[list[Any]] = []
    for row in errors[:8]:
        if not isinstance(row, dict):
            continue
        error_rows.append(
            [
                _time_cell(ui, row.get("ts")),
                ui.badge(str(row.get("level") or "ERROR"), tone="danger"),
                ui.text(str(row.get("project") or "—"), tag="span", mono=True),
                ui.text(str(row.get("code") or "—"), tag="span", mono=True),
                _log_location(ui, row),
                ui.text(str(row.get("message") or ""), tag="span", class_name="cell-wrap"),
            ]
        )
    log_rows: list[list[Any]] = []
    for row in logs[:10]:
        if not isinstance(row, dict):
            continue
        level = str(row.get("level") or "INFO")
        tone = {"WARNING": "warning", "ERROR": "danger", "CRITICAL": "danger"}.get(level, "neutral")
        log_rows.append(
            [
                _time_cell(ui, row.get("ts")),
                ui.badge(level, tone=tone),
                ui.text(str(row.get("project") or "—"), tag="span", mono=True),
                _log_location(ui, row),
                ui.text(str(row.get("message") or ""), tag="span", class_name="cell-wrap"),
            ]
        )

    project_rows: list[list[Any]] = []
    for item in projects:
        if not isinstance(item, dict):
            continue
        pid = item.get("pid")
        error = item.get("error")
        restarts = item.get("restarts") if item.get("restarts") is not None else 0
        error_count = item.get("errors") if isinstance(item.get("errors"), int) else 0
        last_error = item.get("last_error") if isinstance(item.get("last_error"), dict) else {}
        error_text = "0"
        if isinstance(error, dict):
            error_text = f"{error.get('code') or 'H2-9003'} {error.get('message') or ''}".strip()
            if error_count:
                error_text = f"{error_count} 条 · {error_text}"
        elif error_count:
            last_code = str(last_error.get("code") or "").strip()
            error_text = f"{error_count} 条" + (f" · {last_code}" if last_code else "")
        actions: Any = ""
        if item.get("state") != "DISABLED":
            actions = ui.actions(
                ui.button(
                    "重载",
                    variant="secondary",
                    size="sm",
                    icon_name="refresh",
                    attrs=f'data-reload-project="{ui.esc(item.get("id") or "")}"',
                ),
                class_name="table-actions",
            )
        name_cell: Any = ui.row(
            ui.icon("folder"),
            ui.text(str(item.get("id") or "—"), tag="span"),
            class_name="project-name",
        )
        name_cell = name_cell + ui.text(
            str(item.get("entry") or ""),
            tag="div",
            size="xs",
            tone="subtle",
            class_name="project-meta",
        )
        project_rows.append(
            [
                name_cell,
                _status_badge(ui, item.get("state")),
                ui.text(str(pid if pid is not None else "—"), tag="span", mono=True),
                ui.text(str(restarts), tag="span", mono=True),
                ui.text(
                    _server_text(item.get("servers")),
                    tag="span",
                    mono=True,
                    class_name="cell-wrap",
                ),
                ui.text(error_text, tag="span", class_name="cell-wrap"),
                actions,
            ]
        )

    running = counts.get("running", 0)
    total = counts.get("projects", len(projects))
    error_count = counts.get("errors", len(errors))
    cards = ui.grid(
        ui.stat(
            "运行阶段",
            phase,
            hint=f"实例 {runtime.get('instance_id') or '—'}",
            icon_name="activity",
        ),
        ui.stat("项目", f"{running} / {total}", hint="运行中 / 全部项目", icon_name="folder"),
        ui.stat(
            "最近错误",
            error_count,
            hint="ERROR / CRITICAL（最近 100 条）",
            icon_name="error",
            tone="danger" if error_count else "",
        ),
        ui.stat("主进程 PID", runtime.get("pid") or "—", hint="runtime 主循环", icon_name="server"),
        columns=4,
        gap="lg",
        class_name="stat-grid",
    )
    phase_note: Any = None
    if phase != "RUNNING":
        phase_note = ui.alert(
            f"当前运行阶段为 {phase}；状态来自 run/status.json，可能尚未就绪或刚发生重载。",
            tone="warning",
        )

    header = ui.page_header(
        "首页",
        subtitle="H2Code 系统后台概览：项目运行状态、最近错误与日志。数据来自现有 AdminService 与 /api。",
        icon_name="home",
        actions=[
            ui.button(
                "全部重载",
                variant="primary",
                size="sm",
                icon_name="refresh",
                attrs="data-reload-all",
            )
        ],
    )
    meta = ui.row(
        ui.icon("info"),
        ui.text(f"运行时 {phase}", tag="span", size="sm", tone="muted"),
        _dot(ui),
        ui.text(f"PID {runtime.get('pid') or '—'}", tag="span", size="sm", tone="muted"),
        _dot(ui),
        ui.text(
            f"实例 {runtime.get('instance_id') or '—'}",
            tag="span",
            size="sm",
            tone="muted",
        ),
        _dot(ui),
        ui.text(f"sys 入口 {frame.home_url(ctx, request)}", tag="span", size="sm", tone="muted"),
        align="center",
        class_name="dashboard-meta",
    )
    projects_card = ui.card(
        ui.table(
            [
                ("项目", "data-sort-key"),
                ("状态", "data-sort-key"),
                ("PID", "data-sort-key"),
                ("重启", "data-sort-key"),
                ("服务器", "data-sort-key"),
                ("最近错误", "data-sort-key"),
                "操作",
            ],
            project_rows,
            empty="暂无项目",
            attrs="data-table-sortable",
        ),
        title="项目",
        subtitle=(
            "单项目重载会等待终态；全部重载由 sys 分发并在响应后自重启。"
            "重启为运行期累计观测（跨 worker 保留）；最近错误按近 100 条 ERROR/CRITICAL "
            "分项目统计（全局含 init/历史项目）。"
        ),
        actions=[ui.button("刷新", variant="ghost", size="sm", icon_name="refresh", href="/")],
    )
    errors_card = ui.card(
        ui.table(
            [
                ("时间", "data-sort-key"),
                ("级别", "data-sort-key"),
                ("项目", "data-sort-key"),
                ("代码", "data-sort-key"),
                ("位置", "data-sort-key"),
                ("消息", "data-sort-key"),
            ],
            error_rows,
            empty="暂无错误",
            attrs="data-table-sortable",
        ),
        title="最近错误",
        subtitle="最近 ERROR/CRITICAL（最多 8 条；位置与完整堆栈内置，不依赖 debug）",
    )
    logs_card = ui.card(
        ui.table(
            [
                ("时间", "data-sort-key"),
                ("级别", "data-sort-key"),
                ("项目", "data-sort-key"),
                ("位置", "data-sort-key"),
                ("消息", "data-sort-key"),
            ],
            log_rows,
            empty="暂无日志",
            attrs="data-table-sortable",
        ),
        title="最近日志",
        subtitle="temp 最近日志环优先（所有级别），回退 SQLite 已落库日志",
    )
    access = ctx.module.load_module("sys/admin/access")
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    warning: Any = None
    if profile.get("default_password"):
        warning = ui.alert(
            "当前仍在使用默认密码 admin，请尽快到「账户」修改密码。",
            tone="warning",
        )
    return ui.stack(
        header,
        warning,
        phase_note,
        cards,
        meta,
        _system_control_card(ui),
        ui.stack(
            projects_card,
            ui.stack(errors_card, logs_card, gap="lg", class_name="dashboard-grid"),
            gap="lg",
        ),
        ui.script("/static/js/pages/dashboard.js"),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /。Handle GET /."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
