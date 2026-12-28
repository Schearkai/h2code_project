"""
# 会话状态 API / Session state API

GET /api/state：公开返回是否需要首次初始化、是否已登录及当前用户。
GET /api/state: public; returns whether first-run setup is needed, whether authenticated, and the
current user.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/state（公开）。Handle GET /api/state (public)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.state(ctx, request)
