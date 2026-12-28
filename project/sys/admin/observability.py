"""
# 运行观测：累计重启与按项目错误统计 / Observed restarts and per-project errors

sys 侧只读观测（不修改 run/status.json，供首页项目表、/api/overview、/api/projects 与进程监控使用）：
- 重启：按 worker 标识 (pid, started_at) 变化累计；runtime (instance_id, started_at) 变化时视为整体重启，
  每个仍存在的项目 +1。状态持久化在 sys data ["sys", "restart_observer"]，跨 sys worker 热重载与
  runtime 重启保留。首次观测某项目时：若其 started_at 晚于 runtime.started_at + 10s，计为至少重启过 1 次
  （例如部署该功能前已手动/热重载过的 worker）；否则为 0。之后每次 pid/started_at 变化 +1。
- 错误：与首页“最近错误”/ /api/errors 同口径——最近 100 条 ERROR/CRITICAL，按 project 归组计数并保留
  最近一条（code/message/ts/level）。
- 由于 counts 来自“观测到的 worker 启动变化”，若同一 runtime 内连续多次重启而中间无人访问 sys（且进程
  监控未轮询），计数可能少于实际次数；常规页面刷新、进程监控 3s 自动刷新与手动重载后的刷新均能捕获。
  runtime/CLI 原生字段 run/status.json 的 restarts 仍为 supervisor 的崩溃自动重启计数，二者口径不同。

Read-only observability for sys pages/APIs. Restarts are counted from observed worker
(pid, started_at) changes plus runtime identity changes and persisted in sys data; cannot modify
run/status.json. Errors use the same recent-100 ERROR/CRITICAL window as /api/errors, grouped by
project.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import time
from typing import Any

RUNTIME_GRACE_SECONDS = 10.0
_OBS_KEY = ["sys", "restart_observer"]


def _float(value: Any) -> float | None:
    """# 安全转 float（排除 bool/非法值）。Safe float conversion (never bool)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _int(value: Any, default: int = 0) -> int:
    """# 安全转 int（排除 bool/非法值）。Safe int conversion (never bool)."""
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except TypeError, ValueError:
        return default


def recent_errors(ctx: Any, limit: int = 100) -> list[dict[str, Any]]:
    """# 最近 ERROR/CRITICAL（合并、倒序）。Merge recent ERROR/CRITICAL rows, newest first."""
    safe_limit = max(1, min(int(limit), 100))
    rows = ctx.data.read_logs(limit=safe_limit, level="ERROR", newest_first=True)
    rows += ctx.data.read_logs(limit=safe_limit, level="CRITICAL", newest_first=True)
    rows.sort(key=lambda item: (item.get("id", 0), item.get("ts", 0)), reverse=True)
    return rows[:safe_limit]


def error_summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """# 按项目归组最近错误计数与最近一条。Group recent errors by project with count and latest row."""
    summary: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        project = str(row.get("project") or "—")
        entry = summary.setdefault(project, {"count": 0, "last": None})
        entry["count"] += 1
        if entry["last"] is None:
            entry["last"] = {
                "code": row.get("code"),
                "message": row.get("message"),
                "ts": row.get("ts"),
                "level": row.get("level"),
            }
    return summary


def _load_state(ctx: Any) -> dict[str, Any]:
    """# 读取持久化观测状态（失败回退空）。Load persisted observer state (empty on failure)."""
    try:
        raw = ctx.data.get(_OBS_KEY, None)
    except Exception:  # noqa: BLE001 - observability must never break pages
        return {}
    if not isinstance(raw, dict) or raw.get("version") != 1:
        return {}
    projects = raw.get("projects")
    runtime = raw.get("runtime")
    return {
        "version": 1,
        "runtime": runtime if isinstance(runtime, dict) else {},
        "projects": projects if isinstance(projects, dict) else {},
        "updated_at": raw.get("updated_at"),
    }


def _save_state(ctx: Any, state: dict[str, Any]) -> None:
    """# 持久化观测状态（尽力而为）。Persist observer state (best effort)."""
    try:
        ctx.data.set(_OBS_KEY, state)
    except Exception:  # noqa: BLE001 - observability must never break pages
        pass


def observe_restarts(ctx: Any, status: Any) -> dict[str, dict[str, Any]]:
    """
    # 观测并累计项目重启次数 / Observe and accumulate worker restarts

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    status (Any): # run/status.json 内容。Parsed run/status.json.

    ## Returns
    ```
    dict[str, dict[str, Any]]: # {project_id: {restarts, pid, started_at, runtime_started_at}}。
    ```
    """
    source = status if isinstance(status, dict) else {}
    projects = source.get("projects") if isinstance(source.get("projects"), dict) else {}
    runtime = {
        "instance_id": source.get("instance_id"),
        "started_at": source.get("started_at"),
    }
    runtime_started = _float(runtime.get("started_at"))
    stored = _load_state(ctx)
    prev_runtime = stored.get("runtime") if isinstance(stored.get("runtime"), dict) else {}
    prev_projects = stored.get("projects") if isinstance(stored.get("projects"), dict) else {}
    runtime_changed = bool(prev_runtime) and (
        prev_runtime.get("instance_id") != runtime.get("instance_id")
        or prev_runtime.get("started_at") != runtime.get("started_at")
    )
    next_projects: dict[str, dict[str, Any]] = dict(prev_projects)
    observed: dict[str, dict[str, Any]] = {}
    changed = bool(stored) is False or runtime_changed
    for project_id in sorted(projects):
        info = projects[project_id]
        if not isinstance(project_id, str) or not isinstance(info, dict):
            continue
        pid = info.get("pid")
        started_at = info.get("started_at")
        previous = prev_projects.get(project_id)
        previous = previous if isinstance(previous, dict) else None
        if previous is None:
            started_value = _float(started_at)
            count = 0
            if (
                started_value is not None
                and runtime_started is not None
                and started_value > runtime_started + RUNTIME_GRACE_SECONDS
            ):
                count = 1
            changed = True
        else:
            count = _int(previous.get("restarts"), 0)
            if previous.get("pid") != pid or previous.get("started_at") != started_at:
                count += 1
                changed = True
            elif previous.get("runtime_instance_id") != runtime.get("instance_id"):
                # 同一 worker 身份不可能跨 runtime；防御性分支（不重复计数）。
                pass
        record = {
            "pid": pid,
            "started_at": started_at,
            "restarts": count,
            "runtime_instance_id": runtime.get("instance_id"),
            "runtime_started_at": runtime.get("started_at"),
        }
        next_projects[project_id] = record
        observed[project_id] = {
            "restarts": count,
            "pid": pid,
            "started_at": started_at,
            "runtime_started_at": runtime.get("started_at"),
        }
        if previous is not None and previous != record:
            changed = True
    # 记录当前出现过的项目（含已停止）；保留历史项目计数，便于再次启动时继续累计。
    next_state = {
        "version": 1,
        "runtime": runtime,
        "projects": next_projects,
        "updated_at": stored.get("updated_at"),
    }
    if changed:
        next_state["updated_at"] = time.time()
        _save_state(ctx, next_state)
    return observed
