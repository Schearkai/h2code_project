"""
# 用户列表 API / User list API

GET /api/users：需 system 或 admin 角色；返回用户公开列表（用户名/权限/邮箱/手机号/默认密码标记，
不含密码哈希）、当前操作者资料及可分配角色；其他角色 403 H2-7108。
GET /api/users: requires system or admin; returns public users (no password hashes), the actor
profile and assignable roles; other roles get 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/users（system/admin）。Handle GET /api/users (system/admin)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.users_list(ctx, request)
