"""
# 示例登录 API / Example login API / Example login API

POST /api/login {username,password}：调用 sys 认证服务创建会话并下发 h2sid Cookie；失败 H2-7101。
POST /api/login: delegates to the sys auth service, creates a session and sets the h2sid cookie.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/login。Handle POST /api/login"""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return service.login(ctx, request)
