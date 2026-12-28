"""
# 错误日志 API / Error log API

GET /api/errors：需登录，返回最近 100 条 ERROR/CRITICAL 日志（按时间倒序合并）。
GET /api/errors: auth required; returns the 100 most recent ERROR/CRITICAL rows merged newest first.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/errors（需认证）。Handle GET /api/errors (auth required)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.errors(ctx, request)
