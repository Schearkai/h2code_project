"""
# 首次初始化 API / First-run setup API

POST /api/setup {username, password}：仅在无用户时创建管理员并自动登录；已有用户返回 H2-7103。
POST /api/setup {username, password}: creates the admin and signs in only while no users exist;
returns H2-7103 once initialized.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/setup。Handle POST /api/setup."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.setup(ctx, request)
