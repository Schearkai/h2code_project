"""
# 文件保存 API / File save API

POST /api/files/save {path, content, sha256?}：仅 system 角色；原子保存已存在文本文件（sha256
不一致 409 H2-7112 "File changed on disk"）；保留原文件权限；符号链接写入其 root 内目标并保留链接。
不存在 404 H2-7111；外部符号链接 403 H2-7108；内容/既有文件非文本或超 256 KiB 400 H2-7003；
未登录 401；非 system 403。
POST /api/files/save {path, content, sha256?}: system only; atomically saves an existing text file
(sha256 mismatch 409 H2-7112); preserves the original mode; symlinks write through inside root and
stay links. Missing 404 H2-7111; external symlink 403 H2-7108; binary/too-large existing file or
content 400 H2-7003; unauthenticated 401; non-system 403.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SERVICE_REF = "sys/admin/files"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/files/save（仅 system）。Handle POST /api/files/save (system only)."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    service = ctx.module.load(_SERVICE_REF, class_name="FileService", singleton=True)
    return service.save_file(ctx, request)
