"""
# 添加用户 API / Add user API

POST /api/users/add {username, password, role, email?, phone?}：需 system/admin；system 可创建任意角色，
admin 仅可创建 developer/user；用户名重复 409 H2-7109；角色越权 403 H2-7108；字段非法
400 H2-7003/H2-7104。成功返回公开用户资料。
POST /api/users/add: requires system/admin; system may create any role, admin only developer/user;
duplicate -> 409 H2-7109, role escalation -> 403 H2-7108, invalid fields -> 400.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/users/add（system/admin）。Handle POST /api/users/add (system/admin)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.user_add(ctx, request)
