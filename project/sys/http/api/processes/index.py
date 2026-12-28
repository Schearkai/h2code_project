"""
# 进程监控 API（概览） / Process monitor API (overview)

GET /api/processes：仅 system 角色；返回当前 sys worker、init 管理器与各项目 worker 的只读快照
（PID/角色/运行状态/线程计数/内存/累计重启/崩溃/最近错误条数与最近错误/启动时间/OS 能力），
并返回 children（非主表 OS 后代扁平列表）、tree（完整进程树：init 管理器为根 → 项目 worker/init 辅助
→ 子/孙/曾孙/玄孙…，含已停止项目节点；节点含 key/depth/parent_pid/subtree/命令行/线程/内存/错误）、
summary.childCount/childrenSource/treeCount 与 capabilities.childProcesses。管理动作走
POST /api/processes/action（restart/stop/start/kill）。累计重启来自 sys 观测（跨 worker/runtime 保留），
最近错误为近 100 条 ERROR/CRITICAL 按项目/init 归组。未登录 401；非 system 403 H2-7108；
响应 cache-control: no-store；不读取环境变量、不执行外部命令。
GET /api/processes: system-only read-only snapshot of the current sys worker, init manager and
project workers (pid/role/state/thread counts/memory/restarts/uptime/OS capability). Unauthenticated
401;
non-system 403 H2-7108; no-store; no env reads, no external commands.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/processes"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/processes（仅 system）。Handle GET /api/processes (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="ProcessService", singleton=True)
    return service.overview(ctx, request)
