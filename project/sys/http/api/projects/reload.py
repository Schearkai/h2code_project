"""
# 项目重载 API / Project reload API

POST /api/projects/reload {project}：需登录；经 run/control 控制文件请求 init 重载指定项目或 all。
控制超时/无法提交返回 504 H2-7106；参数非法 H2-7107；未知项目在响应中返回 ok=false H2-4001。
POST /api/projects/reload {project}: auth required; asks init to reload one project or all through
run/control files. Control timeout/submit failure -> 504 H2-7106; bad parameter -> H2-7107; an
unknown project is reported in the response as ok=false with H2-4001.

all 语义见 admin/service.py：除 sys 外逐项目发控制请求，响应返回后再调度 sys 自重载，避免
init 的 project=all 在请求中途停掉当前后台进程导致响应丢失。
See admin/service.py for "all": one control request per non-sys project, then the sys self-reload is
scheduled after the response so init's project=all never kills the admin mid-request.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/projects/reload（需认证）。Handle POST /api/projects/reload (auth)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    guard = ctx.module.load_module("sys/admin/webguard")
    rejected = guard.check_legacy_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    service = ctx.module.load(_SERVICE_REF, class_name="AdminService", singleton=True)
    return await service.reload(ctx, request)
