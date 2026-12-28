"""
# 进程监控 API（线程快照） / Process monitor API (thread snapshot)

GET /api/processes/threads?pid=<pid>：仅 system 角色；pid 必须是当前/运行状态中的 h2code 进程。
当前进程返回 Python 线程名/状态/栈 + OS 线程状态；其他进程返回 OS 线程（Linux /proc、macOS libproc），
平台不支持时 available=false 并说明。未登录 401；非 system 403 H2-7108；非法 pid 400 H2-7003；
未知 pid 404 H2-7111；响应 cache-control: no-store。
GET /api/processes/threads?pid=<pid>: system-only thread snapshot for a known h2code process.
Current process returns Python thread names/states/stacks plus OS thread state; other processes
return OS
threads (Linux /proc, macOS libproc) or available=false with a note. Unauthenticated 401; non-system
403 H2-7108; invalid pid 400 H2-7003; unknown pid 404 H2-7111; no-store.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/processes"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/processes/threads（仅 system）。Handle thread snapshot (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="ProcessService", singleton=True)
    return service.threads(ctx, request)
