"""
# UDP 测试：数据报回显 / UDP test: datagram echo

UDP 50505：收到数据报后返回 `udp:<原文>`；由 example 的 UDP 客户端（50501 后端 API 触发）发送。
UDP 50505: replies `udp:<data>` to each datagram; sent by example's UDP client via 50501 backend
API.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


async def handler(ctx: Any, data: bytes, addr: Any) -> bytes:
    """# 回显 UDP 数据报。Echo an UDP datagram."""
    ctx.log.info("comm udp received", size=len(data))
    return b"udp:" + data
