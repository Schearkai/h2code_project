"""
# 文件/目录删除 API / Delete API

POST /api/files/delete {path, recursive?}：仅 system 角色；符号链接只 unlink 链接本身（不跟随）；
普通文件 unlink；目录需 recursive 为真（否则 400 H2-7003）后递归删除（不跟随内部符号链接）。
root 路径 400 H2-7003；源不存在 404 H2-7111；父目录越界 403 H2-7108；未登录 401；非 system 403。
POST /api/files/delete {path, recursive?}: system only; symlinks unlink the link only (never
followed); regular files unlink; directories need a truthy recursive (else 400 H2-7003) and are
removed recursively without following inner symlinks. Root path 400 H2-7003; missing source 404
H2-7111; escaping parent 403 H2-7108; unauthenticated 401; non-system 403.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/files/delete（仅 system）。Handle POST /api/files/delete (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.delete_entry(ctx, request)
