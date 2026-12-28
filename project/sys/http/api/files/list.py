"""
# 文件列表 API / File list API

GET /api/files/list?path=<rel>：仅 system 角色；列出 root 内指定目录（含隐藏项），目录优先、名称
不区分大小写排序，最多返回 2000 项。未登录 401；非 system 403 H2-7108；路径越界或 root 外符号
链接 403；不存在 404 H2-7111；非目录 400 H2-7003。
GET /api/files/list?path=<rel>: system only; lists a directory under root (hidden entries
included), directories first then case-insensitive name, at most 2000 entries. Unauthenticated 401;
non-system 403 H2-7108; escape/external symlink 403; missing 404 H2-7111; not a directory 400.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/files/list（仅 system）。Handle GET /api/files/list (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.list_entries(ctx, request)
