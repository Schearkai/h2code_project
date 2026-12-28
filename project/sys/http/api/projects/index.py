"""
# 项目列表 API / Project list API

GET /api/projects：需登录，返回项目快照（状态/PID/累计重启/服务器/启动错误/最近错误条数与最近错误）
与状态计数；累计重启来自 sys 观测，errors 为近 100 条 ERROR/CRITICAL 中该项目条数。
GET /api/projects: auth required; returns project snapshots (state/pid/observed cumulative
restarts/servers/startup error/recent error count and last_error) and state counts.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/projects（需认证）。Handle GET /api/projects (auth required)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.projects(ctx, request)
