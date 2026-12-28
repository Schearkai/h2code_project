"""
# SSE 测试流 / SSE test stream

GET /events（50502）：按 query 产出 count 个 SSE 事件（interval_ms 间隔、topic 标签）；页面用 EventSource
直连 50502。事件为 JSON data；count 1..50，interval_ms 50..5000，默认 10 个 / 500ms。
GET /events (50502): yields count SSE events (interval_ms delay, topic label); the page uses
EventSource directly against 50502. Events are JSON data; count 1..50, interval 50..5000ms.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

from h2code.error import H2Error


def _int_query(request: Any, name: str, default: int, low: int, high: int) -> int:
    """# 读取并夹取整数 query 参数（内部）。Read and clamp an integer query param (internal)."""
    raw = request.query.get(name) if isinstance(request.query, dict) else None
    try:
        value = int(raw) if raw not in (None, "") else default
    except TypeError, ValueError:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"bad query {name}"}
        ) from None
    return max(low, min(high, value))


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /events（SSE）。Handle GET /events (SSE)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    count = _int_query(request, "count", 10, 1, 50)
    interval_ms = _int_query(request, "interval_ms", 500, 50, 5000)
    raw_topic = request.query.get("topic") if isinstance(request.query, dict) else None
    topic = (str(raw_topic).strip() or "demo/sse")[:64]
    project = str(getattr(ctx, "project_id", "example"))
    started = time.time()

    async def stream() -> AsyncIterator[dict[str, Any]]:
        for seq in range(1, count + 1):
            yield {
                "seq": seq,
                "total": count,
                "topic": topic,
                "message": f"SSE event {seq}/{count}",
                "project": project,
                "server_time": time.time(),
                "elapsed_ms": round((time.time() - started) * 1000, 1),
            }
            if seq < count:
                await asyncio.sleep(interval_ms / 1000.0)

    return stream()
