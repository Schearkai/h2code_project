"""
# 修改密码 API / Change password API

POST /api/account/password {old, new}：需登录；校验旧密码（错误 H2-7101）与新密码策略
（H2-7104），更新哈希、撤销该用户其它会话、轮换当前会话并下发新 Cookie。
POST /api/account/password {old, new}: auth required; verifies the old password (H2-7101) and new
policy (H2-7104), updates the hash, revokes the user's other sessions, rotates the current session
and sets a new cookie.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/account/password（需认证）。Handle POST /api/account/password (auth)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.change_password(ctx, request)
