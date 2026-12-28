"""
# FRP 服务器设置保存 API / FRP server settings save API

POST /api/frp/server {serverAddr, serverPort, token?, tls?, tlsVerify?, tlsCa?, tlsServerName?}：
仅 system 角色 + 同源 JSON
守卫；校验后保存到 data["sys","frp"]（project/sys/data/frp.sqlite3 的 server 字段），并自动应用
（停止旧客户端、按新配置启动）。token 留空/缺省表示保留已存 token；首次必须提供。返回脱敏配置、
applied/applyError 与状态；配置非法 400 H2-7003；未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/server: system role + same-origin JSON guard; validates and stores server settings in
data["sys","frp"] (field server of frp.sqlite3), then auto-applies (restart the client). An
empty/missing token keeps the stored token; first setup requires one. Returns redacted config,
applied/applyError and status; invalid 400 H2-7003; 401; non-system/cross-origin 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/server（仅 system）。Handle POST /api/frp/server (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.save_server(ctx, request)
