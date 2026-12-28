"""
# FRP 代理删除 API / FRP proxy delete API

POST /api/frp/proxy/delete {id}：仅 system 角色 + 同源 JSON 守卫；删除代理（不存在 404 H2-7111），
写回 data["sys","frp"] 的 proxies 字段并自动应用（剩余配置仍会重启客户端；无服务器配置时仅保存）。
返回脱敏配置、deleted、applied/applyError 与状态。未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/proxy/delete {id}: system role + same-origin JSON guard; deletes a proxy (missing 404
H2-7111), writes data["sys","frp"] proxies and auto-applies (remaining config restarts; with no
server settings it just saves). Unauthenticated 401; non-system/cross-origin 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/proxy/delete（仅 system）。Handle POST /api/frp/proxy/delete."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.delete_proxy(ctx, request)
