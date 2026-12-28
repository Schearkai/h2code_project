"""
# FRP 状态读取 API / FRP status read API

GET /api/frp/status：仅 system 角色；返回运行状态（DISABLED/CONNECTING/ONLINE/RECONNECTING/DEGRADED/
FAILED）、generation/runId/lastError、各代理注册状态与最近日志（最多 500 条，脱敏、不含 token）。
未登录 401；非 system 403 H2-7108。
GET /api/frp/status: system only; returns state, generation/runId/lastError, per-proxy registration
state and recent sanitized logs (at most 500, never the token). Unauthenticated 401; non-system 403.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/frp/status（仅 system）。Handle GET /api/frp/status (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.status(ctx, request)
