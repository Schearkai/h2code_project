"""
# 示例 UDP 客户端 / Example UDP client

example 的 UDP 客户端模拟器：向 example.py 启动的 UdpServer（50505）发送一个数据报并等待回包。
浏览器不能直接发原始 UDP，因此由 50501 后端的测试 API 调用本模块。
UDP client simulator for example: sends one datagram to the UdpServer started by example.py (50505)
and waits for the reply. Browsers cannot open raw UDP; 50501 backend test APIs call it.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import time
from typing import Any


class _UdpClient(asyncio.DatagramProtocol):
    """# 测试用 UDP 客户端协议。UDP client protocol for tests."""

    def __init__(self) -> None:
        """# 创建响应 future。Create the response future."""
        self.future: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

    def datagram_received(self, data: bytes, addr: Any) -> None:
        """# 收到数据报。Datagram received."""
        if not self.future.done():
            self.future.set_result(data)


async def echo(
    host: str,
    port: int,
    message: str,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """# 发送一个 UDP 数据报并接收回包。Send one UDP datagram and receive the reply."""
    started = time.monotonic()
    transport = None
    try:
        loop = asyncio.get_running_loop()
        protocol = _UdpClient()
        transport, _ = await asyncio.wait_for(
            loop.create_datagram_endpoint(lambda: protocol, remote_addr=(host, int(port))),
            timeout=timeout,
        )
        transport.sendto(message.encode("utf-8"))
        response = await asyncio.wait_for(protocol.future, timeout=timeout)
        return {
            "ok": True,
            "target": {"host": host, "port": int(port)},
            "sent": message,
            "received": response.decode("utf-8", errors="replace"),
            "rtt_ms": round((time.monotonic() - started) * 1000, 2),
        }
    except Exception as exc:  # noqa: BLE001 - test endpoint returns failure detail
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "target": {"host": host, "port": int(port)},
            "sent": message,
            "rtt_ms": round((time.monotonic() - started) * 1000, 2),
        }
    finally:
        if transport is not None:
            transport.close()
