"""
# API 测试：回显 / API test: echo

GET/POST/PUT/PATCH/DELETE /echo：回显方法、查询串、请求头与请求体（JSON 可解析时同时给出解析结果）。
GET/POST/PUT/PATCH/DELETE /echo: echoes method, query, headers and body (plus parsed JSON when
valid).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import json
import time
from typing import Any

from h2code.error import H2Error

_ALLOWED = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
_SENSITIVE = {"cookie", "authorization"}


def _headers(request: Any) -> dict[str, str]:
    """# 回显请求头（脱敏 Cookie/Authorization）。Echo headers (redact Cookie/Authorization)."""
    out: dict[str, str] = {}
    for name, value in sorted(request.headers.items()):
        out[name] = "[redacted]" if name.lower() in _SENSITIVE else str(value)
    return out


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 /echo。Handle /echo."""
    if request.method not in _ALLOWED:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    text = request.body.decode("utf-8", errors="replace") if request.body else ""
    parsed: Any = None
    valid_json = False
    if text:
        try:
            parsed = json.loads(text)
            valid_json = True
        except ValueError:
            valid_json = False
    return {
        "ok": True,
        "method": request.method,
        "path": request.path,
        "query": dict(request.query),
        "headers": _headers(request),
        "content_type": request.header("content-type") or "",
        "byte_len": len(request.body),
        "body": text,
        "valid_json": valid_json,
        "json": parsed,
        "received_at": time.time(),
        "project": str(getattr(ctx, "project_id", "example")),
    }
