"""
# 更新个人资料 API / Update profile API

POST /api/account/profile {email, phone}：需登录；更新当前用户自己的可选邮箱/手机号（留空表示清除），
返回更新后的公开资料；不修改用户名与权限。
POST /api/account/profile {email, phone}: auth required; updates the current user's optional email
and phone (empty clears them) and returns the public profile; username and role are unchanged.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/account/profile（需认证）。Handle POST /api/account/profile (auth)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.profile_update(ctx, request)
