"""
# 重置用户密码 API / Reset user password API

POST /api/users/password {username, new_password}：需 system/admin；不能重置自己（走本人改密）；system
可重置其他任意用户（含 admin 与其他 system）；admin 仅可重置 developer/user；越权 403 H2-7108；
不存在 404 H2-7110；新密码策略 400 H2-7104。成功后撤销目标用户全部会话。
POST /api/users/password: requires system/admin; cannot target self; system may reset any other user
(admin/system included); admin only developer/user; forbidden 403, missing 404, policy 400; revokes
all target sessions.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/users/password（system/admin）。Handle POST /api/users/password."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.user_password(ctx, request)
