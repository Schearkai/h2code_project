"""
# 统一退出页面 / Central logout page

所有项目未自建退出页时的公共退出入口；逻辑由 sys/admin/logout 共享。menu:false 不进菜单。
GET shows a confirmation page only; POST clears the session, clears h2sid and redirects to /login.
No next parameter is propagated. menu:false keeps it out of the menu.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.server import Response

PAGE = {"name": "退出", "icon": "logout", "menu": False}


async def handler(ctx: Any, request: Any) -> Response:
    """# 处理 GET/POST /logout：GET 确认页、POST 退出。Handle GET/POST /logout."""
    logout = ctx.module.load_module("sys/admin/logout")
    return logout.handle(ctx, request, back_href="/")
