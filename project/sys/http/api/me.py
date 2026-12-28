"""
# 当前用户 API / Current user API

GET /api/me：需登录，返回当前会话用户名；未登录 H2-7102，会话过期 H2-7105。
GET /api/me: auth required; returns the current session user; H2-7102 when signed out and H2-7105
when the session has expired.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/me（需认证）。Handle GET /api/me (auth required)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.me(ctx, request)
