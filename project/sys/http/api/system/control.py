"""
# 系统控制 API / System control API

GET /api/system/control：读取运行期 debug 开关与系统级开机守护状态。
POST /api/system/control：{action:"set_debug",enabled:bool} 改 temp['sys','debug']；
{action:"install_service"|"uninstall_service"} 注册/取消注册开机守护（只写自启配置，不停止当前 init）。
需要 system/admin 角色；POST 走同源校验。

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET/POST /api/system/control。Handle system control API."""
    if request.method not in {"GET", "HEAD", "POST"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    if request.method == "POST":
        guard = ctx.module.load_module("sys/admin/webguard")
        rejected = guard.check_legacy_mutation(request)
        if rejected is not None:
            return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return await service.system_control(ctx, request)
