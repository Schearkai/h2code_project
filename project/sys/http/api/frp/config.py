"""
# FRP 配置读取 API / FRP config read API

GET /api/frp/config：仅 system 角色；返回脱敏服务器设置（不含 token，仅 tokenSet）、HTTP/HTTPS/TCP/UDP
代理列表与配置摘要。未登录 401；非 system 403 H2-7108。
GET /api/frp/config: system only; returns redacted server settings (no token, tokenSet only), the
HTTP/HTTPS/TCP/UDP proxy list and a config summary. Unauthenticated 401; non-system 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/frp/config（仅 system）。Handle GET /api/frp/config (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.config(ctx, request)
