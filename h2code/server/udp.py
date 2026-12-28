"""
# UDP 运行时 / UDP runtime

每个数据报加载 <root>/index.py 的 handler(ctx, data, addr)，返回 bytes/str 则回发到来源地址；
处理器异常只记录日志；停止时关闭 DatagramTransport。
For every datagram loads handler(ctx, data, addr) from <root>/index.py; a returned bytes/str is sent
back to the sender; handler errors are logged only; stop closes the DatagramTransport.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class UdpServerRuntime: # UDP 服务器运行时。UDP server runtime.
```
"""

from __future__ import annotations

import asyncio
import errno
import inspect
from typing import Any

from h2code.error import H2Error, ServerError


class UdpServerRuntime:
    """
    # UDP 服务器运行时 / UDP server runtime

    ## Examples
    ```
    # 声明：UdpServer("udp", port=0, root="udp")；处理器：udp/index.py
    ```
    """

    def __init__(self, ctx: object, decl: object, project_dir: object) -> None:
        """# 构造运行时。Construct the runtime."""
        self.ctx = ctx
        self.decl = decl
        self.project_dir = project_dir
        self.ref = f"{getattr(ctx, 'project_id', '')}/{decl.root}/index"
        self.host = str(decl.host)
        self.port = 0
        self._transport: asyncio.DatagramTransport | None = None
        self._info: dict[str, object] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def info(self) -> dict[str, object]:
        """# 服务器信息。Server info."""
        return dict(self._info)

    async def start(self) -> dict[str, object]:
        """# 启动 UDP 端点。Start the UDP endpoint."""
        loop = asyncio.get_running_loop()
        self._loop = loop
        try:
            transport, _protocol = await loop.create_datagram_endpoint(
                lambda: _UdpProtocol(self),
                local_addr=(self.host, int(self.decl.port)),
            )
        except OSError as exc:
            code = "H2-7001" if exc.errno in {errno.EADDRINUSE, errno.EACCES} else "H2-7013"
            message = "Server port conflict" if code == "H2-7001" else "UDP failure"
            raise ServerError(
                code,
                message,
                context={"name": self.decl.name, "host": self.host, "port": int(self.decl.port)},
                cause=exc,
            ) from exc
        self._transport = transport  # type: ignore[assignment]
        sockname = transport.get_extra_info("sockname")
        self.port = (
            int(sockname[1])
            if isinstance(sockname, tuple) and len(sockname) > 1
            else int(self.decl.port)
        )
        url = f"udp://{self.host}:{self.port}"
        self._info = {
            "name": self.decl.name,
            "kind": "udp",
            "host": self.host,
            "port": self.port,
            "root": self.decl.root,
            "url": url,
        }
        self.ctx.log.info(
            f"server {self.decl.name} listening", kind="udp", host=self.host, port=self.port
        )
        return dict(self._info)

    async def stop(self) -> None:
        """# 停止 UDP 端点。Stop the UDP endpoint."""
        transport = self._transport
        self._transport = None
        if transport is not None:
            transport.close()
            await asyncio.sleep(0)
        self.ctx.log.info(f"server {self.decl.name} stopped", port=self.port)

    async def _dispatch(self, data: bytes, addr: tuple[Any, ...]) -> None:
        """# 调用处理器并可选回发（内部）。Call the handler and optionally reply (internal)."""
        max_bytes = int(getattr(self.decl, "max_datagram_bytes", 65507))
        if len(data) > max_bytes:
            self.ctx.log.warning("udp datagram too large; dropped", size=len(data), limit=max_bytes)
            return
        try:
            module = self.ctx.module.load_module(self.ref)
        except Exception as exc:  # noqa: BLE001 - module boundary
            self.ctx.log.error("udp handler load failed", error=exc, ref=self.ref)
            return
        handler = getattr(module, "handler", None)
        if not callable(handler):
            self.ctx.log.error("udp handler missing", ref=self.ref)
            return
        try:
            result = handler(self.ctx, data, addr)
            if inspect.isawaitable(result):
                result = await result
            if self._transport is not None and isinstance(result, (bytes, bytearray)):
                self._transport.sendto(bytes(result), addr)
            elif self._transport is not None and isinstance(result, str):
                self._transport.sendto(result.encode("utf-8"), addr)
        except H2Error as exc:
            self.ctx.log.error(
                f"udp handler failed: {exc.code} {exc.message}", error=exc, ref=self.ref
            )
        except Exception as exc:  # noqa: BLE001 - datagram boundary
            self.ctx.log.error("udp handler failed", error=exc, ref=self.ref)


class _UdpProtocol(asyncio.DatagramProtocol):
    """# UDP 协议适配器 / UDP protocol adapter"""

    def __init__(self, runtime: UdpServerRuntime) -> None:
        self.runtime = runtime

    def datagram_received(self, data: bytes, addr: Any) -> None:
        """# 收到数据报。Datagram received."""
        try:
            asyncio.get_running_loop().create_task(self.runtime._dispatch(data, addr))
        except RuntimeError:
            pass

    def error_received(self, exc: Exception) -> None:
        """# 数据报错误。Datagram error."""
        self.runtime.ctx.log.warning("udp transport error", error=exc)


__all__: list[str] = ["UdpServerRuntime"]
