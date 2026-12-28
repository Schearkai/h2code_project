"""
# TCP / STCP 运行时 / TCP and STCP runtime

TCP 与 STCP（TLS 1.3 强制）共用的请求处理：每个连接加载 <root>/index.py 的 handler(ctx, reader,
writer)；连接级热加载（新连接用新模块）；停止时关闭监听与活动连接。
Shared TCP/STCP (TLS 1.3 mandatory) runtime: each connection loads handler(ctx, reader, writer) from
<root>/index.py; per-connection hot reload (new connections use the new module); stop closes the
listener and active connections.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class TcpServerRuntime: # TCP/STCP 服务器运行时。TCP/STCP server runtime.
class StcpServerRuntime: # STCP（TLS 1.3）服务器运行时。STCP (TLS 1.3) server runtime.
```

## Examples
```
from h2code.server import TcpServer

# self.servers = [TcpServer("tcp", port=0, root="tcp")]
```
"""

from __future__ import annotations

import asyncio
import errno
import inspect
import ssl
from pathlib import Path

from h2code.error import H2Error, ModuleError, ServerError
from h2code.server.decl import _socket_reuse_address


class TcpServerRuntime:
    """
    # TCP 服务器运行时 / TCP server runtime

    ## Examples
    ```
    # 声明：TcpServer("tcp", port=0, root="tcp")；处理器：tcp/index.py
    ```
    """

    def __init__(self, ctx: object, decl: object, project_dir: object) -> None:
        """# 构造运行时。Construct the runtime."""
        self.ctx = ctx
        self.decl = decl
        self.project_dir = Path(project_dir)
        self.ref = f"{getattr(ctx, 'project_id', '')}/{decl.root}/index"
        self.kind = str(getattr(decl, "kind", "tcp"))
        self.host = str(decl.host)
        self.port = 0
        self._server: asyncio.AbstractServer | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[object]] = set()
        self._info: dict[str, object] = {}

    def info(self) -> dict[str, object]:
        """# 服务器信息。Server info."""
        return dict(self._info)

    def _ssl_context(self) -> ssl.SSLContext | None:
        """# 可选 TLS 上下文（STCP 覆盖）。Optional TLS context (overridden by STCP)."""
        return None

    async def start(self) -> dict[str, object]:
        """# 启动监听。Start listening."""
        try:
            ssl_context = self._ssl_context()
        except ServerError:
            raise
        except (OSError, ssl.SSLError) as exc:
            raise ServerError(
                "H2-7011", "TLS failure", context={"name": self.decl.name}, cause=exc
            ) from exc
        try:
            self._server = await asyncio.start_server(
                self._handle_client,
                host=self.host,
                port=int(self.decl.port),
                ssl=ssl_context,
                limit=65_536,
                reuse_address=_socket_reuse_address(),
            )
        except OSError as exc:
            code = "H2-7001" if exc.errno in {errno.EADDRINUSE, errno.EACCES} else "H2-7012"
            message = "Server port conflict" if code == "H2-7001" else "TCP failure"
            raise ServerError(
                code,
                message,
                context={"name": self.decl.name, "host": self.host, "port": int(self.decl.port)},
                cause=exc,
            ) from exc
        sockets = self._server.sockets or []
        self.port = int(sockets[0].getsockname()[1]) if sockets else int(self.decl.port)
        url = f"{self.kind}://{self.host}:{self.port}"
        self._info = {
            "name": self.decl.name,
            "kind": self.kind,
            "host": self.host,
            "port": self.port,
            "root": self.decl.root,
            "url": url,
        }
        self.ctx.log.info(
            f"server {self.decl.name} listening", kind=self.kind, host=self.host, port=self.port
        )
        return dict(self._info)

    async def stop(self) -> None:
        """# 停止监听并关闭活动连接。Stop listening and close active connections."""
        server = self._server
        self._server = None
        if server is None:
            return
        server.close()
        writers = list(self._writers)
        for writer in writers:
            try:
                writer.close()
            except OSError:
                pass
        current = asyncio.current_task()
        tasks = [task for task in self._tasks if task is not current]
        for task in tasks:
            task.cancel()
        try:
            await asyncio.wait_for(server.wait_closed(), timeout=2.0)
        except TimeoutError, OSError:
            pass
        if tasks:
            await asyncio.wait(tasks, timeout=1.0)
        for writer in writers:
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except TimeoutError, ConnectionError, OSError, asyncio.CancelledError:
                pass
        self._writers.clear()
        self._tasks.clear()
        self.ctx.log.info(f"server {self.decl.name} stopped", port=self.port)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """# 处理单连接（内部）。Handle one connection (internal)."""
        limit = int(getattr(self.decl, "max_connections", 128))
        if len(self._writers) >= limit:
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError:
                pass
            return
        self._writers.add(writer)
        current = asyncio.current_task()
        if current is not None:
            self._tasks.add(current)  # type: ignore[arg-type]
        try:
            try:
                module = self.ctx.module.load_module(self.ref)
            except ModuleError as exc:
                raise ServerError(
                    "H2-7012", "TCP failure", context={"ref": self.ref}, cause=exc
                ) from exc
            handler = getattr(module, "handler", None)
            if not callable(handler):
                raise ServerError(
                    "H2-7012", "TCP failure", context={"ref": self.ref, "reason": "handler missing"}
                )
            result = handler(self.ctx, reader, writer)
            if inspect.isawaitable(result):
                await result
        except H2Error as exc:
            self.ctx.log.error(
                f"tcp connection failed: {exc.code} {exc.message}", error=exc, ref=self.ref
            )
        except Exception as exc:  # noqa: BLE001 - connection boundary
            self.ctx.log.error("tcp connection failed", error=exc, ref=self.ref)
        finally:
            self._writers.discard(writer)
            if current is not None:
                self._tasks.discard(current)  # type: ignore[arg-type]
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass


class StcpServerRuntime(TcpServerRuntime):
    """
    # STCP 运行时 / STCP runtime

    处理器：stcp/index.py，签名 async def handler(ctx, reader, writer)；TLS 1.3 强制。
    Handler: stcp/index.py with async def handler(ctx, reader, writer); TLS 1.3 mandatory.
    """

    def _ssl_context(self) -> ssl.SSLContext:
        """# 加载证书并构造 TLS 1.3 上下文。Load certs and build a TLS 1.3 context."""
        cert_file = getattr(self.decl, "cert_file", None)
        key_file = getattr(self.decl, "key_file", None)
        if not cert_file or not key_file:
            raise ServerError(
                "H2-7011",
                "TLS failure",
                context={"name": self.decl.name, "reason": "cert/key required"},
            )
        base = self.project_dir.resolve()
        cert_path = (base / str(cert_file)).resolve()
        key_path = (base / str(key_file)).resolve()
        if not cert_path.is_relative_to(base) or not key_path.is_relative_to(base):
            raise ServerError(
                "H2-7011", "TLS failure", context={"reason": "cert path outside project"}
            )
        if not cert_path.is_file() or not key_path.is_file():
            raise ServerError("H2-7011", "TLS failure", context={"reason": "cert/key file missing"})
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        try:
            context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
        except (OSError, ssl.SSLError) as exc:
            raise ServerError(
                "H2-7011", "TLS failure", context={"reason": "load cert failed"}, cause=exc
            ) from exc
        return context


__all__: list[str] = ["StcpServerRuntime", "TcpServerRuntime"]
