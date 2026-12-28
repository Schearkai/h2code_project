"""
# FRP 代理保存 API / FRP proxy save API

POST /api/frp/proxy/save {id?, name, type, localIP?, localPort, remotePort?, customDomains?,
enabled?}：仅 system 角色 + 同源 JSON 守卫；id 缺省为新增、存在为修改（不存在 404 H2-7111）；
http/https 需 1..8 个 customDomains，tcp/udp 需 remotePort；名称/远端端口/同类型域名冲突 409
H2-7112；非法 400 H2-7003；保存到 data["sys","frp"] 的 proxies 字段并自动应用；返回脱敏配置、
saved 代理、applied/applyError 与状态。未登录 401；非 system/跨源 403 H2-7108。
POST /api/frp/proxy/save: system role + same-origin JSON guard; without id creates, with id updates
(missing 404 H2-7111); http/https need 1..8 customDomains, tcp/udp need remotePort;
name/remote-port/same-type domain conflicts 409 H2-7112; invalid 400 H2-7003; stores in
data["sys","frp"] proxies and auto-applies. 401; non-system/cross-origin 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/frp"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/frp/proxy/save（仅 system）。Handle POST /api/frp/proxy/save."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FrpService", singleton=True)
    return service.save_proxy(ctx, request)
