"""
# API 测试：JSON / API test: JSON

GET /json 返回示例 JSON；POST /json 回显请求 JSON 对象。
GET /json returns a sample JSON document; POST /json echoes the posted JSON object.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import time
from typing import Any

from h2code.error import H2Error


def _sample() -> dict[str, Any]:
    """# 示例 JSON。Sample JSON."""
    return {
        "ok": True,
        "sample": {
            "project": "example",
            "service": "api_test",
            "features": ["api", "ws", "sse", "tcp", "udp", "mqtt", "iot"],
            "port": 50502,
            "nested": {"enabled": True, "count": 3},
        },
        "server_time": time.time(),
    }


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET/POST /json。Handle GET/POST /json."""
    if request.method in {"GET", "HEAD"}:
        return _sample()
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    data = request.json()
    if not isinstance(data, (dict, list)):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "json body must be object/array"}
        )
    return {
        "ok": True,
        "echo": data,
        "type": type(data).__name__,
        "received_at": time.time(),
    }
