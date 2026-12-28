"""
# API 测试：问候 / API test: hello

GET /hello（50502）：返回固定问候、项目/服务信息与服务器时间。
GET /hello (50502): fixed greeting plus project/server info and server time.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import time
from typing import Any

from h2code.error import H2Error


def _content(ctx: Any, request: Any) -> dict[str, Any]:
    """# 生成 hello 响应。Build the hello response."""
    return {
        "ok": True,
        "message": "hello from example API",
        "project": str(getattr(ctx, "project_id", "example")),
        "server": str(getattr(request, "server_name", "api_test")),
        "method": request.method,
        "path": request.path,
        "query": dict(request.query),
        "time": time.time(),
    }


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /hello。Handle GET /hello."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    return _content(ctx, request)
