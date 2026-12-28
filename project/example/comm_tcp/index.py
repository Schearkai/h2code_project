"""
# TCP 测试：行回显 / TCP test: line echo

TCP 50504：每条以换行结束的文本行回显为 `tcp:<原文>\n`；quit 断开。由 example 的 TCP 客户端（50501
后端 API 触发）连接。STCP 与 TCP 同类，不单独设测试页/端口。
TCP 50504: echoes each newline-terminated line as `tcp:<text>\n`; quit closes. Connected by
example's TCP client (triggered by 50501 backend API). STCP is the same family and gets no
separate page/port.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


async def handler(ctx: Any, reader: Any, writer: Any) -> None:
    """# 处理一条 TCP 连接。Handle one TCP connection."""
    try:
        while True:
            line = await reader.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="replace").rstrip("\r\n")
            if text == "quit":
                break
            writer.write(("tcp:" + text + "\n").encode("utf-8"))
            await writer.drain()
    except ConnectionError, OSError:
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except ConnectionError, OSError:
            pass
