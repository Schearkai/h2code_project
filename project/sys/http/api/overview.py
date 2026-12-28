"""
# 运行总览 API / Runtime overview API

GET /api/overview：需登录，返回运行时 phase/instance/pid、项目快照与状态计数、最近错误数。项目条目
含状态/PID/servers/error 以及累计重启 restarts（sys 观测）、最近错误数 errors 与最近一条 last_error。
GET /api/overview: auth required; returns runtime phase/instance/pid, project snapshots, state
counts and the recent-error count. Project rows include state/pid/servers/error plus observed
cumulative restarts, per-project recent error count (errors) and last_error.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/overview（需认证）。Handle GET /api/overview (auth required)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.overview(ctx, request)
