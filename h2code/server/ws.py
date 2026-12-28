"""
# WebSocket 运行时 / WebSocket runtime

轻量 RFC6455：HTTP Upgrade 握手、文本/二进制帧、ping/pong、close；处理器模块位于声明 root 下
（/ → index，/chat → chat.py 或 chat/index.py），签名为 async def handler(ctx, ws)；修改处理器后
新连接生效。只支持未分片消息；客户端必须掩码。
Lightweight RFC6455: HTTP upgrade handshake, text/binary frames, ping/pong, close; handlers live
under the declared root (/ -> index, /chat -> chat.py or chat/index.py) with signature
async def handler(ctx, ws); handler edits apply to new connections. Unfragmented messages only;
clients must mask.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) WS_GUID (str): # RFC6455 GUID。WebSocket GUID.
```

## Classes
```
class WebSocket: # 服务端 WebSocket 连接。Server-side WebSocket connection.
class WsServerRuntime: # WebSocket 服务器运行时。WebSocket server runtime.
```
"""

from __future__ import annotations

import asyncio
import base64
import errno
import hashlib
import inspect
import json
import struct
from typing import Any
from urllib.parse import unquote, urlsplit

from h2code.error import H2Error, ModuleError, ServerError, wrap_exception
from h2code.server.decl import _socket_reuse_address
from h2code.server.model import http_status_for_code
from h2code.server.router import FileRouter

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_HANDSHAKE_TIMEOUT = 15.0


async def _read_upgrade_request(
    reader: asyncio.StreamReader,
) -> tuple[str, str, dict[str, str]]:
    """# 读取握手请求（内部）。Read an upgrade request (internal)."""
    try:
        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=_HANDSHAKE_TIMEOUT)
    except (TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError) as exc:
        raise ServerError(
            "H2-7009", "WebSocket failure", context={"reason": "bad handshake read"}
        ) from exc
    lines = raw.decode("latin-1").split("\r\n")
    if not lines or len(lines[0].split(" ")) != 3:
        raise ServerError("H2-7009", "WebSocket failure", context={"reason": "bad request line"})
    method, target, version = lines[0].split(" ")
    if version not in {"HTTP/1.1", "HTTP/1.0"}:
        raise ServerError("H2-7009", "WebSocket failure", context={"reason": "bad version"})
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    return method, target, headers


class WebSocket:
    """
    # 服务端 WebSocket 连接 / Server-side WebSocket connection

    ## Examples
    ```
    async def handler(ctx, ws):
        async for message in ws:
            await ws.send({"echo": message})
    ```
    """

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        max_frame_bytes: int = 1_048_576,
    ) -> None:
        """# 构造连接。Construct a connection."""
        self._reader = reader
        self._writer = writer
        self._max_frame_bytes = int(max_frame_bytes)
        self._closed = False
        self._writer_closed = False
        self._close_sent = False

    async def _read_exact(self, count: int) -> bytes:
        """# 精确读取（内部）。Read exactly count bytes (internal)."""
        return await self._reader.readexactly(count)

    async def _read_frame(self) -> tuple[bool, int, bytes] | None:
        """# 读取一帧（内部）。Read one frame (internal)."""
        try:
            head = await self._read_exact(2)
        except asyncio.IncompleteReadError, ConnectionError, OSError:
            return None
        first, second = head[0], head[1]
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        try:
            if length == 126:
                length = struct.unpack("!H", await self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await self._read_exact(8))[0]
            if length > self._max_frame_bytes:
                await self.close(1009, "frame too large")
                return None
            if not masked:
                await self.close(1002, "client frames must be masked")
                return None
            mask = await self._read_exact(4)
            payload = bytearray(await self._read_exact(length))
        except asyncio.IncompleteReadError, ConnectionError, OSError:
            return None
        for index in range(len(payload)):
            payload[index] ^= mask[index % 4]
        return fin, opcode, bytes(payload)

    async def _send_frame(self, opcode: int, payload: bytes) -> None:
        """# 发送一帧（内部）。Send one frame (internal)."""
        if self._writer_closed:
            raise ServerError(
                "H2-7009", "WebSocket failure", context={"reason": "connection closed"}
            )
        header = bytearray([0x80 | opcode])
        size = len(payload)
        if size < 126:
            header.append(size)
        elif size < 65536:
            header.append(126)
            header.extend(struct.pack("!H", size))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", size))
        try:
            self._writer.write(bytes(header) + payload)
            await self._writer.drain()
        except (ConnectionError, OSError) as exc:
            raise ServerError("H2-7009", "WebSocket failure", cause=exc) from exc

    async def send(self, message: Any) -> None:
        """
        # 发送消息 / Send a message

        str → 文本帧；bytes → 二进制帧；其他 → JSON 文本帧。
        str -> text frame; bytes -> binary frame; otherwise -> JSON text frame.

        ## Args
        ```
        message (Any): # 消息。Message.
        ```
        """
        if self._closed:
            raise ServerError(
                "H2-7009", "WebSocket failure", context={"reason": "connection closed"}
            )
        if isinstance(message, str):
            await self._send_frame(0x1, message.encode("utf-8"))
        elif isinstance(message, (bytes, bytearray)):
            await self._send_frame(0x2, bytes(message))
        else:
            try:
                text = json.dumps(message, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ServerError(
                    "H2-7009", "WebSocket failure", context={"reason": "message not JSON"}
                ) from exc
            await self._send_frame(0x1, text.encode("utf-8"))

    async def recv(self) -> str | bytes | None:
        """
        # 接收消息 / Receive a message

        ## Returns
        ```
        str | bytes | None: # 消息；关闭返回 None。Message; None on close.
        ```
        """
        if self._closed:
            return None
        while True:
            frame = await self._read_frame()
            if frame is None:
                self._closed = True
                return None
            fin, opcode, payload = frame
            if opcode == 0x8:
                self._closed = True
                self._close_sent = True
                try:
                    await self._send_frame(0x8, payload[:2] if payload else b"")
                except ServerError:
                    pass
                return None
            if opcode == 0x9:
                try:
                    await self._send_frame(0xA, payload)
                except ServerError:
                    return None
                continue
            if opcode == 0xA:
                continue
            if opcode not in {0x1, 0x2}:
                await self.close(1002, "unsupported opcode")
                return None
            if not fin:
                await self.close(1003, "fragmented messages unsupported")
                return None
            if opcode == 0x1:
                try:
                    return payload.decode("utf-8")
                except UnicodeDecodeError:
                    await self.close(1007, "invalid utf-8")
                    return None
            return payload

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """
        # 关闭连接 / Close the connection

        ## Args
        ```
        code (int): # 关闭码。Close code.
        reason (str): # 关闭原因。Reason.
        ```
        """
        if not self._close_sent and not self._writer_closed:
            self._close_sent = True
            try:
                payload = struct.pack("!H", int(code)) + reason.encode("utf-8")[:123]
                await self._send_frame(0x8, payload)
            except ServerError:
                pass
        self._closed = True
        if not self._writer_closed:
            self._writer_closed = True
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass

    def __aiter__(self) -> WebSocket:
        """# 异步迭代自身。Return self as async iterator."""
        return self

    async def __anext__(self) -> str | bytes:
        """# 迭代下一条消息。Iterate next message."""
        message = await self.recv()
        if message is None:
            raise StopAsyncIteration
        return message


class WsServerRuntime:
    """
    # WebSocket 服务器运行时 / WebSocket server runtime

    ## Examples
    ```
    # 声明：WsServer("ws", port=0, root="ws")
    ```
    """

    def __init__(self, ctx: object, decl: object, project_dir: object) -> None:
        """# 构造运行时。Construct the runtime."""
        self.ctx = ctx
        self.decl = decl
        self.project_dir = project_dir
        self.router = FileRouter(
            ctx,
            str(getattr(ctx, "project_id", "")),
            str(decl.root),
            static_prefix=None,
        )
        self._server: asyncio.AbstractServer | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[object]] = set()
        self.port = 0
        self.host = str(decl.host)
        self._info: dict[str, object] = {}

    def info(self) -> dict[str, object]:
        """# 服务器信息。Server info."""
        return dict(self._info)

    async def start(self) -> dict[str, object]:
        """# 启动监听。Start listening."""
        try:
            self._server = await asyncio.start_server(
                self._handle_client,
                host=self.host,
                port=int(self.decl.port),
                reuse_address=_socket_reuse_address(),
            )
        except OSError as exc:
            code = "H2-7001" if exc.errno in {errno.EADDRINUSE, errno.EACCES} else "H2-7002"
            message = "Server port conflict" if code == "H2-7001" else "Server failure"
            raise ServerError(
                code,
                message,
                context={"name": self.decl.name, "host": self.host, "port": int(self.decl.port)},
                cause=exc,
            ) from exc
        sockets = self._server.sockets or []
        self.port = int(sockets[0].getsockname()[1]) if sockets else int(self.decl.port)
        url = f"ws://{self.host}:{self.port}"
        self._info = {
            "name": self.decl.name,
            "kind": "ws",
            "host": self.host,
            "port": self.port,
            "root": self.decl.root,
            "url": url,
        }
        self.ctx.log.info(
            f"server {self.decl.name} listening", kind="ws", host=self.host, port=self.port, url=url
        )
        return dict(self._info)

    async def stop(self) -> None:
        """# 停止监听。Stop listening."""
        server = self._server
        self._server = None
        if server is None:
            return
        server.close()
        for writer in list(self._writers):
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
        for writer in list(self._writers):
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except TimeoutError, ConnectionError, OSError:
                pass
        self._writers.clear()
        self._tasks.clear()
        self.ctx.log.info(f"server {self.decl.name} stopped", port=self.port)

    async def _send_http_error(self, writer: asyncio.StreamWriter, exc: BaseException) -> None:
        """# 握手前发送 HTTP 错误（内部）。Send an HTTP error before upgrade (internal)."""
        err = exc if isinstance(exc, H2Error) else wrap_exception(exc)
        status = http_status_for_code(err.code)
        reason = {400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}.get(
            status, "Error"
        )
        body = json.dumps(
            {"ok": False, "code": err.code, "message": err.message}, ensure_ascii=False
        ).encode()
        try:
            writer.write(
                f"HTTP/1.1 {status} {reason}\r\ncontent-type: application/json; charset=utf-8\r\n"
                f"content-length: {len(body)}\r\nconnection: close\r\n\r\n".encode("latin-1")
                + body
            )
            await writer.drain()
        except ConnectionError, OSError:
            pass

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """# 处理 WS 连接（内部）。Handle one WS connection (internal)."""
        upgraded = False
        current = asyncio.current_task()
        if current is not None:
            self._tasks.add(current)  # type: ignore[arg-type]
        self._writers.add(writer)
        try:
            method, target, headers = await _read_upgrade_request(reader)
            if method != "GET":
                raise ServerError(
                    "H2-7009", "WebSocket failure", context={"reason": "method must be GET"}
                )
            if headers.get("upgrade", "").lower() != "websocket":
                raise ServerError(
                    "H2-7009", "WebSocket failure", context={"reason": "missing upgrade"}
                )
            if "upgrade" not in headers.get("connection", "").lower():
                raise ServerError(
                    "H2-7009", "WebSocket failure", context={"reason": "missing connection upgrade"}
                )
            key = headers.get("sec-websocket-key")
            if not key:
                raise ServerError("H2-7009", "WebSocket failure", context={"reason": "missing key"})
            split = urlsplit(target)
            path = unquote(split.path or "/")
            ref = self.router.resolve_ref(path)
            try:
                module = self.ctx.module.load_module(ref)
            except ModuleError as exc:
                if exc.code in {"H2-3001", "H2-3005"}:
                    raise ServerError(
                        "H2-7004", "Route not found", context={"ref": ref}, cause=exc
                    ) from exc
                raise ServerError(
                    "H2-7005", "Handler failure", context={"ref": ref}, cause=exc
                ) from exc
            except Exception as exc:  # noqa: BLE001 - module boundary
                raise ServerError(
                    "H2-7005", "Handler failure", context={"ref": ref}, cause=exc
                ) from exc
            handler = getattr(module, "handler", None)
            if not callable(handler):
                raise ServerError(
                    "H2-7005", "Handler failure", context={"ref": ref, "reason": "handler missing"}
                )
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode(
                "ascii"
            )
            writer.write(
                "HTTP/1.1 101 Switching Protocols\r\n"
                "upgrade: websocket\r\n"
                "connection: Upgrade\r\n"
                f"sec-websocket-accept: {accept}\r\n\r\n".encode("latin-1")
            )
            await writer.drain()
            upgraded = True
            ws = WebSocket(
                reader,
                writer,
                max_frame_bytes=int(getattr(self.decl, "max_frame_bytes", 1_048_576)),
            )
            try:
                result = handler(self.ctx, ws)
                if inspect.isawaitable(result):
                    await result
            except Exception as exc:  # noqa: BLE001 - handler boundary
                self.ctx.log.error("websocket handler failed", error=exc, ref=ref)
                await ws.close(1011, "handler error")
                return
            await ws.close(1000)
        except ServerError as exc:
            self.ctx.log.warning(f"websocket handshake failed: {exc.code} {exc.message}", error=exc)
            if not upgraded:
                await self._send_http_error(writer, exc)
        except Exception as exc:  # noqa: BLE001 - WS boundary
            self.ctx.log.error("websocket connection failed", error=exc)
            if not upgraded:
                await self._send_http_error(writer, exc)
        finally:
            if current is not None:
                self._tasks.discard(current)  # type: ignore[arg-type]
            self._writers.discard(writer)
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass


__all__: list[str] = ["WS_GUID", "WebSocket", "WsServerRuntime"]
