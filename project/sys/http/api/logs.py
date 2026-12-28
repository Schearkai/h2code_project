"""
# 日志查询 API / Log query API

GET /api/logs?limit=&level=&project=：需登录；limit 夹取 1..500（默认 100），支持按级别/项目过滤，
按时间倒序返回。非法参数返回 H2-7003。
GET /api/logs?limit=&level=&project=: auth required; limit is clamped to 1..500 (default 100);
supports level/project filters, newest first. Invalid parameters return H2-7003.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/logs（需认证）。Handle GET /api/logs (auth required)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.logs(ctx, request)
