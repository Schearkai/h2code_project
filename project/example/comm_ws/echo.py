"""
# WS 测试：回显 / WS test: echo

WS /echo（50503）：收到文本消息后原样回显为 JSON；二进制消息返回字节数。页面直接连接。
WS /echo (50503): echoes text messages as JSON; binary messages return byte length. Page connects
directly.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import time
from typing import Any


async def handler(ctx: Any, ws: Any) -> None:
    """# 处理 WS /echo。Handle WS /echo."""
    seq = 0
    async for message in ws:
        seq += 1
        if isinstance(message, bytes):
            reply: dict[str, Any] = {
                "type": "echo",
                "seq": seq,
                "binary_bytes": len(message),
                "time": time.time(),
                "server": "example",
            }
        else:
            reply = {
                "type": "echo",
                "seq": seq,
                "echo": message,
                "time": time.time(),
                "server": "example",
            }
        await ws.send(reply)
