"""
# 文件/目录重命名 API / Rename or move API

POST /api/files/rename {path, new_path}：仅 system 角色；源必须存在（悬空链接不存在），源与目标
父目录须解析在 root 内；目标已存在（含悬空链接）409 H2-7112；目标等于源、源为目录且目标在其内、
root 路径/名称非法 400 H2-7003；源或目标父目录缺失 404 H2-7111；越界 403 H2-7108；未登录 401。
POST /api/files/rename {path, new_path}: system only; the source must exist (dangling links do not)
and both parents must resolve inside root; existing target (dangling links included) 409 H2-7112;
target equal to source, inside a directory source, root path/invalid name 400 H2-7003; missing
source or target parent 404 H2-7111; escape 403 H2-7108; unauthenticated 401.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/files/rename（仅 system）。Handle POST /api/files/rename (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.rename_entry(ctx, request)
