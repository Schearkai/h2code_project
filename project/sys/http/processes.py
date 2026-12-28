"""
# 进程监控页面 / Process monitor page

GET /processes：仅 system 权限；以进程树展示 h2code 进程：init 管理器为根（主进程），子节点为
项目 worker（sys/example/h2agent 等）与 init 辅助子进程；worker 的 OS 后代递归展开（子进程/孙进程/
曾孙/玄孙…，≤8 层/上限 128）；每行可展开/折叠、查看线程；进程表含累计重启（sys 观测）、崩溃、
最近错误条数（近 100 条 ERROR/CRITICAL 按项目/init 归组）。进程管理：项目 worker 可重启/停止/启动
（sys 不可从自身监控停止）；项目 worker 的后代可结束（含其后代）；init 管理器/辅助进程不可结束。
线程详情：当前进程可读 Python 线程栈，其他进程/子进程仅 OS 线程；线程栈展开与滚动位置在 3s 自动
刷新后保留。数据来自 /api/processes、/api/processes/threads 与 POST /api/processes/action；
页面 JS 每 3 秒自动刷新（可暂停/手动刷新）。
GET /processes: system-only read-only monitor of h2code processes and threads. Current sys worker
shows Python thread names/states/stacks plus OS states; other processes show OS threads where the
platform allows (Linux /proc, macOS libproc); Python stacks are current-process only. Data comes
from /api/processes and /api/processes/threads?pid=; JS auto-refreshes every 3s (pausable/manual),
read-only.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "进程监控", "icon": "activity", "order": 70, "roles": ["system"]}


def _assets(ui: Any) -> str:
    """# 页面样式与脚本。Page stylesheet and script."""
    return ui.stylesheet("/static/css/processes.css") + ui.script("/static/js/pages/processes.js")


def _summary_card(ui: Any, label: str, stat: str, hint: str = "") -> str:
    """# 概览卡片（JS 用 data-proc-stat 填充）。Summary card filled by JS."""
    return ui.card(
        ui.stack(
            ui.text(label, size="xs", tone="muted"),
            ui.text("—", size="lg", weight="semibold", attrs=f'data-proc-stat="{stat}"'),
            ui.text(hint, size="xs", tone="muted", attrs=f'data-proc-stat="{stat}-hint"'),
            gap="sm",
        ),
        bare=True,
        class_name="proc-summary",
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成进程监控页面内容。Build the process monitor page."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "进程监控",
        subtitle=(
            "init 管理器 → 项目 worker → 子进程/孙进程/曾孙/玄孙… 一目了然；可展开/折叠、查看线程、"
            "重启/停止/启动项目、结束项目子进程。"
        ),
        icon_name="activity",
        actions=[
            ui.button(
                "刷新",
                variant="secondary",
                size="sm",
                icon_name="refresh",
                attrs="data-proc-refresh",
            )
        ],
    )
    note = ui.note(
        "只读、仅 system。当前进程的 Python 线程状态由线程栈顶推断，OS 状态来自系统"
        "（Linux /proc、macOS libproc）；其他项目 worker 无法读取 Python 线程名/栈，只显示 OS 线程与运行信息。"
        "重启为 sys 观测累计（按 worker 启动变化，手动重载/热重载/崩溃/整体重启；跨 worker 保留；"
        "首次观测时当前 runtime 启动后已重启过的项目记 1）；崩溃为 supervisor 连续崩溃计数（稳定/重载后清零）；"
        "最近错误为近 100 条 ERROR/CRITICAL 按项目（init 归 init 管理器）的条数，悬停可看最近错误码。"
        "进程树以 init 管理器为根：子节点为 3 个项目 worker 与 init 辅助子进程，worker 的 OS 后代递归展开"
        "（Linux /proc、macOS libproc、Windows psutil；≤8 层、上限 128）；"
        "管理动作仅 system：项目 worker 可重启/停止/启动（sys 不可停止自身；启动可显式拉起 enabled=false 的项目，"
        "不修改配置，手动停止或 runtime 重启后仍按禁用处理），项目子进程可结束（含其后代），"
        "init 管理器与辅助进程不可结束；线程栈展开与滚动位置在 3s 自动刷新后保留。"
        "新增/变更的线程会在下一次刷新出现；不会读取环境变量，也不执行外部命令。",
        tone="muted",
        class_name="proc-note",
    )
    summary = ui.grid(
        _summary_card(ui, "当前 worker", "self-pid", "线程/父进程"),
        _summary_card(ui, "init 管理器", "manager-pid", "运行阶段/线程"),
        _summary_card(ui, "进程树节点", "process-count", "worker/在线/后代"),
        _summary_card(ui, "当前进程线程", "thread-count", "Python/OS"),
        columns=4,
        gap="md",
        class_name="proc-summary-grid",
    )
    toolbar = ui.row(
        ui.check(
            "自动刷新（3 秒）",
            checked=True,
            id="proc-auto",
            attrs="data-proc-auto",
        ),
        ui.text("最近更新：—", size="xs", tone="muted", attrs="data-proc-updated"),
        align="between",
        class_name="proc-toolbar",
    )
    processes = ui.card(
        ui.table(
            [
                "进程 / 角色",
                "PID",
                "状态",
                "线程",
                "内存",
                "运行时长",
                "重启 / 崩溃",
                "最近错误",
                "操作",
            ],
            [],
            empty="加载中…",
            attrs='data-proc-table aria-label="进程树"',
            tbody_attrs="data-proc-rows",
        ),
        title="进程树",
        subtitle=(
            "init 管理器 → 项目 worker → 子进程/孙进程/曾孙/玄孙…；点左侧箭头展开/折叠；"
            "重启为累计观测、崩溃为连续崩溃、最近错误按近 100 条 ERROR/CRITICAL 统计；"
            "「线程」切换下方详情；项目 worker 可重启/停止/启动，项目子进程可结束（附确认）。"
        ),
        class_name="proc-panel proc-tree-panel",
    )
    threads = ui.card(
        ui.stack(
            ui.row(
                ui.text("线程详情", size="md", weight="semibold"),
                ui.text("—", size="xs", tone="muted", attrs="data-proc-thread-meta"),
                align="between",
                class_name="proc-thread-head",
            ),
            ui.text(
                "正在加载进程与线程信息…",
                size="sm",
                tone="muted",
                attrs="data-proc-thread-hint",
            ),
            ui.error_line(attrs="data-proc-thread-error"),
            ui.table(
                ["线程", "状态", "类型 / 守护", "栈顶 / 栈"],
                [],
                empty="—",
                attrs='data-proc-thread-table aria-label="进程线程列表"',
                tbody_attrs="data-proc-thread-rows",
            ),
            gap="sm",
            class_name="proc-thread-body",
        ),
        class_name="proc-panel",
    )
    return _assets(ui) + ui.stack(
        header,
        note,
        summary,
        toolbar,
        ui.error_line(attrs="data-proc-error"),
        processes,
        threads,
        gap="lg",
        class_name="proc-page",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 /processes 页面请求。Handle the /processes page."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page_mod = ctx.module.load_module("sys/admin/page")
    return page_mod.render(ctx, request, PAGE, _content)
