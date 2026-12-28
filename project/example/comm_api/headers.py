"""
# API 测试：请求头 / API test: headers

GET /headers（50502）：回显请求头（Cookie/Authorization 脱敏），用于验证自定义 Header。
GET /headers (50502): echoes request headers (Cookie/Authorization redacted) for custom-header
tests.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

_SENSITIVE = {"cookie", "authorization"}


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /headers。Handle GET /headers."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    out: dict[str, str] = {}
    for name, value in sorted(request.headers.items()):
        out[name] = "[redacted]" if name.lower() in _SENSITIVE else str(value)
    return {
        "ok": True,
        "headers": out,
        "count": len(out),
        "client": list(request.client) if request.client else None,
        "project": str(getattr(ctx, "project_id", "example")),
    }
