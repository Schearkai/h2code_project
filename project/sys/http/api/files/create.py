"""
# 文件/目录新建 API / File or directory create API

POST /api/files/create {path, kind:"file"|"dir", content?}：仅 system 角色；父目录须为 root 内已
存在目录；目标已存在（含悬空链接）409 H2-7112；父目录缺失 404 H2-7111；root 路径/名称非法/内容
超 256 KiB 400 H2-7003；未登录 401；非 system 403 H2-7108。
POST /api/files/create {path, kind:"file"|"dir", content?}: system only; the parent must be an
existing directory inside root; an existing target (dangling links included) 409 H2-7112; missing
parent 404 H2-7111; root path/invalid name/content over 256 KiB 400 H2-7003; unauthenticated 401;
non-system 403 H2-7108.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/files/create（仅 system）。Handle POST /api/files/create (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.create_entry(ctx, request)
