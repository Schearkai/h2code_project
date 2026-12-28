"""
# 进程管理动作 API / Process management action API

POST /api/processes/action：仅 system + 同源 JSON；请求体：
- {"action":"restart","project":"<id>"}：项目 worker 重启（委托 /api/projects/reload；sys 自重载）；
- {"action":"stop"|"start","project":"<id>"}：经 init 控制停止/启动项目（sys 不可从自身监控停止）；
- {"action":"kill","pid":<pid>}：结束项目 worker 的后代子进程（SIGTERM→必要时 SIGKILL）；不允许结束
  init 管理器、其辅助进程、主 worker 或非后代进程。
响应 {ok, action, project/pid, ...}；非法参数 400 H2-7003；未找到 404 H2-7111；拒绝 400 H2-7003；
未登录 401；非 system/跨源 403 H2-7108；控制超时 504 H2-7106；响应 cache-control: no-store。
POST /api/processes/action: system-only + same-origin JSON. restart project worker (delegates to
/api/projects/reload), stop/start project via init control (sys cannot be stopped from itself), or
kill a descendant of a project worker (SIGTERM then SIGKILL). Refuses init manager/helpers/main
workers/non-descendants. Cache-control: no-store.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/processes"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/processes/action（仅 system）。Handle process action (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="ProcessService", singleton=True)
    return await service.action(ctx, request)
