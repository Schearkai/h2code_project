"""
# 登录 API / Login API

POST /api/login {username, password}：校验成功创建会话并下发 h2sid Cookie；失败统一 H2-7101。
POST /api/login {username, password}: creates a session and sets the h2sid cookie; failures return
a uniform H2-7101.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/login。Handle POST /api/login."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.login(ctx, request)
