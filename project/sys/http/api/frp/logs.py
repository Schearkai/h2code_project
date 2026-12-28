"""
# FRP 日志读取 API / FRP logs read API

GET /api/frp/logs?limit=：仅 system 角色；返回最近 FRP 运行时日志，limit 默认 20、夹取 1..500；日志由
运行时脱敏且不包含 token。未登录 401；非 system 403 H2-7108。
GET /api/frp/logs?limit=: system only; recent FRP runtime logs, limit defaults to 20 and is clamped
to 1..500; logs are sanitized by the runtime and never contain the token. 401/403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/frp/logs（仅 system）。Handle GET /api/frp/logs (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.logs(ctx, request)
