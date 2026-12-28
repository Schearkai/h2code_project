"""
# 示例 TCP 客户端 / Example TCP client

example 的 TCP 客户端模拟器：连接 example.py 启动的 TcpServer（50504），发送一行文本并读取回显。
浏览器不能直接发原始 TCP，因此由 50501 后端的测试 API 调用本模块。
TCP client simulator for example: connects to the TcpServer started by example.py (50504), sends
one text line and reads the echo. Browsers cannot open raw TCP; 50501 backend test APIs call it.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import time
from typing import Any


async def echo(
    host: str,
    port: int,
    message: str,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """# 连接 TCP 服务端、发送一行并读取回显。Connect, send one line and read the echo."""
    started = time.monotonic()
    writer: asyncio.StreamWriter | None = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, int(port)), timeout)
        payload = message if message.endswith("\n") else message + "\n"
        writer.write(payload.encode("utf-8"))
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=timeout)
        if not line:
            raise ConnectionError("TCP 服务端未返回数据")
        return {
            "ok": True,
            "target": {"host": host, "port": int(port)},
            "sent": message,
            "received": line.decode("utf-8", errors="replace").rstrip("\r\n"),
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
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass
