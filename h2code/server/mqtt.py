"""
# MQTT 代理运行时 / MQTT broker runtime

最小 MQTT 3.1.1 broker（服务端）：监听 host:port（port=0 由系统分配），强制 max_connections；
处理 CONNECT/CONNACK（接受空 client id 与协议 3.1.1）、SUBSCRIBE/SUBACK（QoS0 授予，支持 + / #
通配）、PUBLISH（QoS0 与入站 QoS1 PUBACK；出站一律 QoS0）、UNSUBSCRIBE/UNSUBACK、PINGREQ/PINGRESP
与 DISCONNECT；重复 client id 替换旧连接；校验主题；畸形包只关闭当前客户端。连接/断开与每次路由
的 PUBLISH 桥接到 ctx.iot（设备 id 为 mqtt:<client_id>），桥接异常不影响 MQTT。不做认证/TLS/
保留消息/QoS2。
Minimal MQTT 3.1.1 broker (server): listens on host:port (port 0 is OS-assigned) and enforces
max_connections; handles CONNECT/CONNACK (empty client id and protocol 3.1.1 accepted),
SUBSCRIBE/SUBACK (QoS0 grants with + / # wildcards), PUBLISH (QoS0 and inbound QoS1 with PUBACK;
outbound delivery always QoS0), UNSUBSCRIBE/UNSUBACK, PINGREQ/PINGRESP and DISCONNECT; duplicate
client ids replace the old connection; validates topics; malformed packets close only the current
client. Connect/disconnect and each routed PUBLISH bridge into ctx.iot (device id
mqtt:<client_id>); bridge failures never break MQTT. No auth/TLS/retained messages/QoS2.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class MqttServerRuntime: # MQTT broker 运行时。MQTT broker runtime.
```
"""

from __future__ import annotations

import asyncio
import errno
from dataclasses import dataclass, field

from h2code.error import ServerError
from h2code.server.decl import _socket_reuse_address
from h2code.server.iot import IotDevice, topic_matches

_MAX_PACKET_BYTES = 1_048_576
_CONNECT_TIMEOUT = 10.0
_CONNECT_FLAG_RESERVED = 0x01
_CONNECT_FLAG_WILL = 0x04
_CONNECT_FLAG_WILL_QOS_MASK = 0x18
_CONNECT_FLAG_WILL_RETAIN = 0x20
_CONNECT_FLAG_PASSWORD = 0x40
_CONNECT_FLAG_USERNAME = 0x80


class _ProtocolError(Exception):
    """# MQTT 协议错误（内部）；仅关闭当前客户端。MQTT protocol error (internal); closes client."""

    def __init__(self, reason: str) -> None:
        """# 记录原因。Record the reason."""
        super().__init__(reason)
        self.reason = reason


class _ConnectRefused(Exception):
    """# CONNECT 被拒绝（内部）；发送 CONNACK 后关闭。CONNECT refused (internal); sends CONNACK."""

    def __init__(self, code: int, reason: str) -> None:
        """# 记录返回码与原因。Record return code and reason."""
        super().__init__(reason)
        self.code = code
        self.reason = reason


@dataclass(slots=True)
class _Client:
    """# 已连接客户端状态（内部）。Connected client state (internal)."""

    client_id: str
    writer: asyncio.StreamWriter
    keepalive: int = 0
    subscriptions: set[str] = field(default_factory=set)


def _encode_length(length: int) -> bytes:
    """# 编码 MQTT remaining length（内部）。Encode MQTT remaining length (internal)."""
    out = bytearray()
    while True:
        digit = length % 128
        length //= 128
        if length > 0:
            digit |= 0x80
        out.append(digit)
        if length == 0:
            return bytes(out)


def _encode_text(text: str) -> bytes:
    """# 编码 MQTT UTF-8 字符串（内部）。Encode an MQTT UTF-8 string (internal)."""
    data = text.encode("utf-8")
    return len(data).to_bytes(2, "big") + data


def _decode_binary(data: bytes, offset: int) -> tuple[bytes, int]:
    """# 解码 MQTT 二进制字段（内部）。Decode an MQTT binary field (internal)."""
    if offset + 2 > len(data):
        raise _ProtocolError("truncated field length")
    size = int.from_bytes(data[offset : offset + 2], "big")
    end = offset + 2 + size
    if end > len(data):
        raise _ProtocolError("truncated field")
    return data[offset + 2 : end], end


def _decode_string(data: bytes, offset: int) -> tuple[str, int]:
    """# 解码 MQTT UTF-8 字符串（内部）。Decode an MQTT UTF-8 string (internal)."""
    raw, end = _decode_binary(data, offset)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _ProtocolError("invalid utf-8 string") from exc
    if "\x00" in text:
        raise _ProtocolError("null character in string")
    return text, end


async def _read_packet(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    """# 读取一个 MQTT 包（内部）。Read one MQTT packet (internal)."""
    first = (await reader.readexactly(1))[0]
    multiplier = 1
    length = 0
    for _ in range(4):
        byte = (await reader.readexactly(1))[0]
        length += (byte & 0x7F) * multiplier
        if not byte & 0x80:
            break
        multiplier *= 128
    else:
        raise _ProtocolError("malformed remaining length")
    if length > _MAX_PACKET_BYTES:
        raise _ProtocolError("packet too large")
    payload = await reader.readexactly(length) if length else b""
    return first, payload


async def _write_packet(writer: asyncio.StreamWriter, header: int, payload: bytes) -> None:
    """# 写一个 MQTT 包（内部）。Write one MQTT packet (internal)."""
    writer.write(bytes([header]) + _encode_length(len(payload)) + payload)
    await writer.drain()


def _validate_topic_name(topic: str) -> None:
    """# 校验 PUBLISH 主题名（内部）。Validate a PUBLISH topic name (internal)."""
    if not topic or len(topic.encode("utf-8")) > 65_535:
        raise _ProtocolError("invalid topic name")
    if "+" in topic or "#" in topic or "\x00" in topic:
        raise _ProtocolError("invalid topic name")


def _validate_topic_filter(topic_filter: str) -> None:
    """# 校验订阅过滤器（内部）。Validate a subscription filter (internal)."""
    if not topic_filter or len(topic_filter.encode("utf-8")) > 65_535:
        raise _ProtocolError("invalid topic filter")
    if "\x00" in topic_filter:
        raise _ProtocolError("invalid topic filter")
    parts = topic_filter.split("/")
    for index, part in enumerate(parts):
        if "#" in part and (part != "#" or index != len(parts) - 1):
            raise _ProtocolError("invalid topic filter")
        if "+" in part and part != "+":
            raise _ProtocolError("invalid topic filter")


def _parse_connect(payload: bytes) -> tuple[str, int]:
    """# 解析 CONNECT（内部）。Parse CONNECT (internal)."""
    protocol, offset = _decode_string(payload, 0)
    if offset + 4 > len(payload):
        raise _ProtocolError("truncated connect header")
    level = payload[offset]
    flags = payload[offset + 1]
    keepalive = int.from_bytes(payload[offset + 2 : offset + 4], "big")
    offset += 4
    if protocol != "MQTT" or level != 4:
        raise _ConnectRefused(1, "unsupported protocol")
    if flags & _CONNECT_FLAG_RESERVED:
        raise _ProtocolError("reserved connect flag")
    will_flag = bool(flags & _CONNECT_FLAG_WILL)
    will_qos = (flags & _CONNECT_FLAG_WILL_QOS_MASK) >> 3
    will_retain = bool(flags & _CONNECT_FLAG_WILL_RETAIN)
    if will_flag:
        if will_qos == 3:
            raise _ProtocolError("invalid will qos")
    elif will_qos != 0 or will_retain:
        raise _ProtocolError("invalid will flags")
    has_username = bool(flags & _CONNECT_FLAG_USERNAME)
    has_password = bool(flags & _CONNECT_FLAG_PASSWORD)
    if has_password and not has_username:
        raise _ProtocolError("password without username")
    client_id, offset = _decode_string(payload, offset)
    if will_flag:
        _will_topic, offset = _decode_string(payload, offset)
        _will_message, offset = _decode_binary(payload, offset)
    if has_username:
        _username, offset = _decode_string(payload, offset)
    if has_password:
        _password, offset = _decode_binary(payload, offset)
    if offset != len(payload):
        raise _ProtocolError("trailing connect payload")
    return client_id, keepalive


class MqttServerRuntime:
    """
    # MQTT broker 运行时 / MQTT broker runtime

    ## Examples
    ```
    # 声明：MqttServer("mqtt", host="127.0.0.1", port=1883, max_connections=128)
    ```
    """

    def __init__(self, ctx: object, decl: object, project_dir: object) -> None:
        """# 构造运行时。Construct the runtime."""
        self.ctx = ctx
        self.decl = decl
        self.project_dir = project_dir
        self.host = str(decl.host)
        self.port = 0
        self.max_connections = int(getattr(decl, "max_connections", 128))
        self._server: asyncio.AbstractServer | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[object]] = set()
        self._sessions: dict[str, _Client] = {}
        self._known_devices: set[str] = set()
        self._next_client_seq = 0
        self._stopping = False
        self._info: dict[str, object] = {}

    def info(self) -> dict[str, object]:
        """# 服务器信息（connections 为实时连接数）。Server info (live connection count)."""
        info = dict(self._info)
        if info:
            info["connections"] = len(self._sessions)
        return info

    async def start(self) -> dict[str, object]:
        """# 启动监听。Start listening."""
        try:
            self._server = await asyncio.start_server(
                self._handle_client,
                host=self.host,
                port=int(self.decl.port),
                limit=_MAX_PACKET_BYTES + 1024,
                reuse_address=_socket_reuse_address(),
            )
        except OSError as exc:
            code = "H2-7001" if exc.errno in {errno.EADDRINUSE, errno.EACCES} else "H2-7010"
            message = "Server port conflict" if code == "H2-7001" else "MQTT failure"
            raise ServerError(
                code,
                message,
                context={"name": self.decl.name, "host": self.host, "port": int(self.decl.port)},
                cause=exc,
            ) from exc
        sockets = self._server.sockets or []
        self.port = int(sockets[0].getsockname()[1]) if sockets else int(self.decl.port)
        self._stopping = False
        url = f"mqtt://{self.host}:{self.port}"
        self._info = {
            "name": self.decl.name,
            "kind": "mqtt",
            "host": self.host,
            "port": self.port,
            "url": url,
            "max_connections": self.max_connections,
            "connections": 0,
        }
        self.ctx.log.info(
            f"server {self.decl.name} listening",
            kind="mqtt",
            host=self.host,
            port=self.port,
            url=url,
        )
        return self.info()

    async def stop(self) -> None:
        """# 停止监听并优雅关闭所有客户端。Stop listening and close all clients gracefully."""
        self._stopping = True
        server = self._server
        self._server = None
        if server is None:
            return
        server.close()
        for session in list(self._sessions.values()):
            self._release_session(session)
            self._close_writer(session.writer)
        for writer in list(self._writers):
            self._close_writer(writer)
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
        for session in list(self._sessions.values()):
            self._release_session(session)
        self._unregister_devices()
        self.ctx.log.info(f"server {self.decl.name} stopped", port=self.port)

    def _close_writer(self, writer: asyncio.StreamWriter) -> None:
        """# 关闭写端（忽略已关闭错误）。Close a writer, ignoring close errors."""
        try:
            writer.close()
        except OSError:
            pass

    def _next_anonymous_id(self) -> str:
        """# 为空 client id 生成唯一 id。Generate a unique id for an empty client id."""
        while True:
            self._next_client_seq += 1
            candidate = f"auto-{self._next_client_seq}"
            if candidate not in self._sessions:
                return candidate

    def _release_session(self, session: _Client) -> None:
        """# 释放会话并标记设备离线（仅当前会话）。Release a session and mark device offline."""
        if self._sessions.get(session.client_id) is not session:
            return
        self._sessions.pop(session.client_id, None)
        self._mark_device(session.client_id, online=False)

    def _mark_device(self, client_id: str, *, online: bool) -> None:
        """# 桥接设备上线/离线到 ctx.iot（异常不落地）。Bridge device state to ctx.iot (guarded)."""
        iot = getattr(self.ctx, "iot", None)
        if iot is None:
            return
        device_id = f"mqtt:{client_id}"
        try:
            iot.unregister(device_id)
            iot.register(IotDevice(id=device_id, name=client_id, kind="mqtt", online=online))
            self._known_devices.add(device_id)
        except Exception as exc:  # noqa: BLE001 - IoT bridge must never break MQTT
            self.ctx.log.warning("mqtt iot bridge failed", error=exc, client_id=client_id)

    def _unregister_devices(self) -> None:
        """# 停止时注销本 broker 注册的设备（异常不落地）。Unregister broker devices (guarded)."""
        iot = getattr(self.ctx, "iot", None)
        device_ids = list(self._known_devices)
        self._known_devices.clear()
        if iot is None:
            return
        for device_id in device_ids:
            try:
                iot.unregister(device_id)
            except Exception as exc:  # noqa: BLE001 - IoT bridge must never break MQTT
                self.ctx.log.warning("mqtt iot cleanup failed", error=exc, device_id=device_id)

    def _publish_iot(self, client_id: str, topic: str, payload: bytes) -> None:
        """# 把路由的 PUBLISH 桥接到 ctx.iot（异常不落地）。Bridge a PUBLISH to ctx.iot (guarded)."""
        iot = getattr(self.ctx, "iot", None)
        if iot is None:
            return
        try:
            iot.publish(topic, payload, device_id=f"mqtt:{client_id}")
        except Exception as exc:  # noqa: BLE001 - IoT bridge must never break MQTT
            self.ctx.log.warning("mqtt iot publish failed", error=exc, topic=topic)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """# 处理单个 MQTT 连接。Handle one MQTT connection."""
        if len(self._writers) >= self.max_connections:
            self.ctx.log.warning(
                "mqtt connection rejected", reason="max_connections", limit=self.max_connections
            )
            self._close_writer(writer)
            try:
                await writer.wait_closed()
            except ConnectionError, OSError:
                pass
            return
        current = asyncio.current_task()
        self._writers.add(writer)
        if current is not None:
            self._tasks.add(current)  # type: ignore[arg-type]
        session: _Client | None = None
        try:
            try:
                header, payload = await asyncio.wait_for(
                    _read_packet(reader), timeout=_CONNECT_TIMEOUT
                )
            except TimeoutError as exc:
                raise _ProtocolError("connect timeout") from exc
            if header != 0x10:
                raise _ProtocolError("CONNECT required")
            client_id, keepalive = _parse_connect(payload)
            if not client_id:
                client_id = self._next_anonymous_id()
            old = self._sessions.get(client_id)
            if old is not None:
                self._sessions.pop(client_id, None)
                self._close_writer(old.writer)
            session = _Client(client_id=client_id, writer=writer, keepalive=keepalive)
            self._sessions[client_id] = session
            self._mark_device(client_id, online=True)
            await _write_packet(writer, 0x20, b"\x00\x00")
            await self._read_loop(reader, writer, session)
        except _ConnectRefused as exc:
            self.ctx.log.warning("mqtt connect refused", reason=exc.reason)
            try:
                await _write_packet(writer, 0x20, bytes([0, exc.code]))
            except ConnectionError, OSError:
                pass
        except _ProtocolError as exc:
            self.ctx.log.warning("mqtt protocol error", reason=exc.reason)
        except asyncio.CancelledError:
            raise
        except asyncio.IncompleteReadError, ConnectionError, OSError:
            pass
        except Exception as exc:  # noqa: BLE001 - connection boundary
            self.ctx.log.error("mqtt connection failed", error=exc)
        finally:
            if session is not None:
                self._release_session(session)
            self._writers.discard(writer)
            if current is not None:
                self._tasks.discard(current)  # type: ignore[arg-type]
            self._close_writer(writer)
            try:
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass

    async def _read_loop(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, session: _Client
    ) -> None:
        """# MQTT 包读取/分发循环。MQTT packet read/dispatch loop."""
        while not self._stopping:
            header, payload = await _read_packet(reader)
            packet_type = header & 0xF0
            if packet_type == 0x30:
                await self._handle_publish(session, header, payload)
            elif header == 0x82:
                await self._handle_subscribe(session, payload)
            elif header == 0xA2:
                await self._handle_unsubscribe(session, payload)
            elif header == 0xC0:
                if payload:
                    raise _ProtocolError("PINGREQ with payload")
                await _write_packet(writer, 0xD0, b"")
            elif header == 0xE0:
                if payload:
                    raise _ProtocolError("DISCONNECT with payload")
                return
            elif header == 0x10:
                raise _ProtocolError("duplicate CONNECT")
            else:
                raise _ProtocolError(f"unsupported packet type 0x{packet_type:02x}")

    async def _handle_publish(self, session: _Client, header: int, payload: bytes) -> None:
        """# 处理入站 PUBLISH（QoS0/QoS1）。Handle an inbound PUBLISH (QoS0/QoS1)."""
        qos = (header >> 1) & 0x03
        if qos not in {0, 1}:
            raise _ProtocolError("unsupported qos")
        topic, offset = _decode_string(payload, 0)
        _validate_topic_name(topic)
        packet_id = b""
        if qos == 1:
            if offset + 2 > len(payload):
                raise _ProtocolError("missing packet id")
            packet_id = payload[offset : offset + 2]
            if packet_id == b"\x00\x00":
                raise _ProtocolError("invalid packet id")
            offset += 2
        message = payload[offset:]
        if qos == 1:
            try:
                await _write_packet(session.writer, 0x40, packet_id)
            except (ConnectionError, OSError) as exc:
                self.ctx.log.warning("mqtt puback failed", error=exc, topic=topic)
        self._publish_iot(session.client_id, topic, message)
        await self._route(topic, message)

    async def _handle_subscribe(self, session: _Client, payload: bytes) -> None:
        """# 处理 SUBSCRIBE（QoS0 授予）并回复 SUBACK。Handle SUBSCRIBE (QoS0 grants) and reply SUBACK."""
        if len(payload) < 2:
            raise _ProtocolError("missing packet id")
        packet_id = payload[:2]
        if packet_id == b"\x00\x00":
            raise _ProtocolError("invalid packet id")
        offset = 2
        filters: list[str] = []
        while offset < len(payload):
            topic_filter, offset = _decode_string(payload, offset)
            _validate_topic_filter(topic_filter)
            if offset >= len(payload):
                raise _ProtocolError("missing requested qos")
            requested = payload[offset]
            offset += 1
            if requested > 2:
                raise _ProtocolError("invalid requested qos")
            filters.append(topic_filter)
        if not filters:
            raise _ProtocolError("empty subscribe")
        for topic_filter in filters:
            session.subscriptions.add(topic_filter)
        await _write_packet(session.writer, 0x90, packet_id + bytes(len(filters)))

    async def _handle_unsubscribe(self, session: _Client, payload: bytes) -> None:
        """# 处理 UNSUBSCRIBE 并回复 UNSUBACK。Handle UNSUBSCRIBE and reply UNSUBACK."""
        if len(payload) < 2:
            raise _ProtocolError("missing packet id")
        packet_id = payload[:2]
        if packet_id == b"\x00\x00":
            raise _ProtocolError("invalid packet id")
        offset = 2
        filters: list[str] = []
        while offset < len(payload):
            topic_filter, offset = _decode_string(payload, offset)
            _validate_topic_filter(topic_filter)
            filters.append(topic_filter)
        if not filters:
            raise _ProtocolError("empty unsubscribe")
        for topic_filter in filters:
            session.subscriptions.discard(topic_filter)
        await _write_packet(session.writer, 0xB0, packet_id)

    async def _route(self, topic: str, payload: bytes) -> None:
        """# 向匹配订阅的客户端投递 QoS0 PUBLISH。Deliver a QoS0 PUBLISH to matching subscribers."""
        body = _encode_text(topic) + payload
        for session in list(self._sessions.values()):
            if not any(topic_matches(pattern, topic) for pattern in session.subscriptions):
                continue
            try:
                await _write_packet(session.writer, 0x30, body)
            except Exception as exc:  # noqa: BLE001 - delivery boundary
                self.ctx.log.warning("mqtt delivery failed", error=exc, topic=topic)
                self._close_writer(session.writer)


__all__: list[str] = ["MqttServerRuntime"]
