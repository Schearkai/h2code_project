"""
# WS 测试：服务端推送 / WS test: server push

WS /push（50503）：连接后每 0.5s 推送一条 JSON，共 8 条后关闭；页面直接连接。
WS /push (50503): pushes one JSON message every 0.5s, 8 messages total, then closes; page connects
directly.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from h2code.error import H2Error


def _content(seq: int, total: int) -> dict[str, Any]:
    """# 生成一条推送。Build one push payload."""
    return {
        "type": "push",
        "seq": seq,
        "total": total,
        "message": "服务端推送 / server push",
        "time": time.time(),
        "server": "example",
    }


async def handler(ctx: Any, ws: Any) -> None:
    """# 处理 WS /push。Handle WS /push."""
    total = 8
    try:
        for seq in range(1, total + 1):
            await ws.send(_content(seq, total))
            if seq < total:
                await asyncio.sleep(0.5)
        await ws.close(1000, "push done")
    except ConnectionError, OSError, asyncio.CancelledError, H2Error:
        # 客户端中途关闭（读 1 帧即断开）属正常断连；WsServer 在关闭后 send 会抛 H2-7009，不应记为 ERROR。
        pass
