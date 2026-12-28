"""
# DataManager 信息浏览 overview API / DataManager overview API

GET/HEAD /api/datamanager/overview：仅 system 角色；DataManager data（kv/日志/其他表）与 temp
的浏览/修改；项目/data/temp 校验、日志受控事务与 kv 的 DataManager 语义收口在
DataManagerService；未登录 401 H2-7102/7105、越权 403 H2-7108、缺失 404 H2-7111、冲突
409 H2-7112、非法 400 H2-7003。
GET/HEAD /api/datamanager/overview: system role only; browse/edit DataManager data (kv, logs,
other tables) and temp; validation, controlled log transactions and kv semantics live in
DataManagerService; errors 401, 403 H2-7108, 404 H2-7111, 409 H2-7112, 400 H2-7003.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/datamanager"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET/HEAD /api/datamanager/overview（仅 system）。Handle overview API (system)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="DataManagerService", singleton=True)
    return service.overview(ctx, request)
