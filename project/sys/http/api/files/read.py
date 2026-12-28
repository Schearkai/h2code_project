"""
# 文件读取 API / File read API

GET /api/files/read?path=<rel>：仅 system 角色；读取 root 内文本文件（或指向 root 内文件的符号
链接）。超 256 KiB 返回 too_large、含 NUL 或非 UTF-8 返回 binary（均 content=null）；外部符号链接
403 H2-7108；不存在 404 H2-7111；目录/非常规文件 400 H2-7003；未登录 401。
GET /api/files/read?path=<rel>: system only; reads a text file under root (or a symlink resolving
to one). Over 256 KiB -> too_large, NUL/non-UTF-8 -> binary (both content=null); external symlink
403 H2-7108; missing 404 H2-7111; directory/non-regular 400 H2-7003; unauthenticated 401.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /api/files/read（仅 system）。Handle GET /api/files/read (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.read_file(ctx, request)
