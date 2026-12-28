"""
# 删除用户 API / Delete user API

POST /api/users/delete {username}：需 system/admin；不能删自己；admin 仅能删除 developer/user；system
可删除其他用户但保护最后一个 system；不存在 404 H2-7110；越权 403 H2-7108。删除会撤销目标会话。
POST /api/users/delete: requires system/admin; cannot delete self; admin only developer/user;
system may delete others but the last system is protected; missing 404, forbidden 403; revokes
target sessions.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/users/delete（system/admin）。Handle POST /api/users/delete."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.user_delete(ctx, request)
