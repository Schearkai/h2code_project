"""
# 示例 MQTT 客户端 / Example MQTT client

example 项目的 MQTT 3.1.1 客户端模拟器：连接 example.py 启动的 h2code MQTT broker（50506），
完成 CONNECT/CONNACK、SUBSCRIBE/SUBACK、PUBLISH（QoS0）、接收服务端下发的 PUBLISH、DISCONNECT。
原 h2code/server/mqtt.py 的客户端已迁到这里；h2code/server 只保留 MQTT broker 服务端。
MQTT 3.1.1 client simulator for example: connects to the h2code MQTT broker started by example.py
(50506), does CONNECT/CONNACK, SUBSCRIBE/SUBACK, PUBLISH (QoS0), receives server PUBLISH, and
DISCONNECTs. The old client moved here from h2code/server/mqtt.py; h2code/server keeps only the
broker server.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import secrets
import time
from typing import Any

HANDSHAKE_TIMEOUT = 5.0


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
    payload = await reader.readexactly(length) if length else b""
    return first, payload


async def _write_packet(writer: asyncio.StreamWriter, header: int, payload: bytes) -> None:
    """# 写一个 MQTT 包（内部）。Write one MQTT packet (internal)."""
    writer.write(bytes([header]) + _encode_length(len(payload)) + payload)
    await writer.drain()


class MqttClient:
    """# 最小 MQTT 3.1.1 客户端（供 example 测试页/API 使用）。Minimal MQTT 3.1.1 client."""

    def __init__(
        self,
        host: str,
        port: int,
        client_id: str,
        *,
        keepalive: int = 30,
        timeout: float = HANDSHAKE_TIMEOUT,
    ) -> None:
        """# 构造客户端。Construct the client."""
        self.host = host
        self.port = int(port)
        self.client_id = client_id
        self.keepalive = keepalive
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self) -> None:
        """# 建立连接并发送 CONNECT，等待 CONNACK。Connect and wait for CONNACK."""
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port, limit=65_536), timeout=self.timeout
        )
        self._reader, self._writer = reader, writer
        flags = 0x02
        variable = _encode_text("MQTT") + bytes([4, flags]) + self.keepalive.to_bytes(2, "big")
        await _write_packet(writer, 0x10, variable + _encode_text(self.client_id))
        header, body = await asyncio.wait_for(_read_packet(reader), timeout=self.timeout)
        if (header & 0xF0) != 0x20 or len(body) < 2:
            raise ConnectionError("MQTT CONNACK 无效")
        if body[1] != 0:
            raise ConnectionError(f"MQTT 连接被拒绝（code={body[1]}）")

    async def subscribe(self, topics: tuple[str, ...] | list[str]) -> None:
        """# 订阅 topics（QoS0）并等待 SUBACK。Subscribe topics (QoS0) and wait for SUBACK."""
        if self._writer is None or self._reader is None:
            raise ConnectionError("MQTT 客户端尚未连接")
        packet = bytearray(b"\x00\x01")
        for topic in topics:
            packet.extend(_encode_text(str(topic)))
            packet.append(0)
        await _write_packet(self._writer, 0x82, bytes(packet))
        header, body = await asyncio.wait_for(_read_packet(self._reader), timeout=self.timeout)
        if (header & 0xF0) != 0x90 or len(body) < 3:
            raise ConnectionError("MQTT SUBACK 无效")
        if any(code == 0x80 for code in body[2:]):
            raise ConnectionError("MQTT 订阅被拒绝")

    async def publish(self, topic: str, payload: bytes | str) -> None:
        """# 发布 QoS0 消息。Publish a QoS0 message."""
        if self._writer is None:
            raise ConnectionError("MQTT 客户端尚未连接")
        data = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        body = _encode_text(topic) + data
        await _write_packet(self._writer, 0x30, body)

    async def read_publish(self, timeout: float = 3.0) -> tuple[str, bytes] | None:
        """# 等待一条服务端 PUBLISH；超时返回 None。Wait for one server PUBLISH; None on timeout."""
        reader = self._reader
        if reader is None:
            raise ConnectionError("MQTT 客户端尚未连接")
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                header, payload = await asyncio.wait_for(_read_packet(reader), timeout=remaining)
            except TimeoutError:
                return None
            packet_type = header & 0xF0
            if packet_type != 0x30 or len(payload) < 2:
                continue
            topic_len = int.from_bytes(payload[:2], "big")
            if len(payload) < 2 + topic_len:
                continue
            topic = payload[2 : 2 + topic_len].decode("utf-8", errors="replace")
            index = 2 + topic_len
            qos = (header >> 1) & 0x03
            if qos > 0 and len(payload) >= index + 2:
                index += 2
            return topic, payload[index:]

    async def disconnect(self) -> None:
        """# 发送 DISCONNECT 并关闭连接。Send DISCONNECT and close."""
        writer = self._writer
        if writer is not None:
            try:
                await _write_packet(writer, 0xE0, b"")
            except ConnectionError, OSError:
                pass
        await self.close()

    async def close(self) -> None:
        """# 幂等关闭底层连接。Idempotent close of the underlying connection."""
        writer = self._writer
        self._reader = None
        self._writer = None
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass


def _client_id(prefix: str) -> str:
    """# 生成唯一客户端 ID。Generate a unique client id."""
    return f"example-{prefix}-{secrets.token_hex(3)}"


async def publish_once(
    host: str,
    port: int,
    topic: str,
    payload: str,
    *,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """# 连接 broker、发布一条 QoS0 消息并断开。Connect, publish one QoS0 message, disconnect."""
    client_id = _client_id("pub")
    client = MqttClient(host, port, client_id, timeout=timeout)
    started = time.monotonic()
    steps: list[str] = []
    try:
        await client.connect()
        steps.append("CONNECT/CONNACK")
        await client.publish(topic, payload)
        steps.append(f"PUBLISH {topic}")
        await client.disconnect()
        steps.append("DISCONNECT")
        return {
            "ok": True,
            "target": {"host": host, "port": int(port)},
            "client_id": client_id,
            "topic": topic,
            "payload": payload,
            "steps": steps,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }
    except Exception as exc:  # noqa: BLE001 - test endpoint returns failure detail
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "target": {"host": host, "port": int(port)},
            "client_id": client_id,
            "topic": topic,
            "steps": steps,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }
    finally:
        await client.close()


async def roundtrip(
    host: str,
    port: int,
    topic: str,
    payload: str,
    *,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """# 订阅并发布，验证 broker 把消息回投给订阅者。Subscribe + publish + receive."""
    sub_id = _client_id("sub")
    pub_id = _client_id("pub")
    subscriber = MqttClient(host, port, sub_id, timeout=timeout)
    publisher = MqttClient(host, port, pub_id, timeout=timeout)
    started = time.monotonic()
    steps: list[str] = []
    received: dict[str, Any] | None = None
    try:
        await subscriber.connect()
        steps.append(f"SUBSCRIBER {sub_id} CONNECT/CONNACK")
        await subscriber.subscribe([topic])
        steps.append(f"SUBSCRIBE {topic} / SUBACK")
        await publisher.connect()
        steps.append(f"PUBLISHER {pub_id} CONNECT/CONNACK")
        await publisher.publish(topic, payload)
        steps.append(f"PUBLISH {topic} ({len(payload.encode('utf-8'))} bytes)")
        await publisher.disconnect()
        steps.append("PUBLISHER DISCONNECT")
        message = await subscriber.read_publish(timeout=timeout)
        if message is None:
            raise TimeoutError("等待订阅消息超时")
        recv_topic, recv_payload = message
        steps.append(f"SUBSCRIBER RECEIVED {recv_topic}")
        received = {
            "topic": recv_topic,
            "payload": recv_payload.decode("utf-8", errors="replace"),
        }
        await subscriber.disconnect()
        steps.append("SUBSCRIBER DISCONNECT")
        matched = recv_topic == topic and received["payload"] == payload
        return {
            "ok": matched,
            "error": None if matched else "收到的消息与发布内容不一致",
            "target": {"host": host, "port": int(port)},
            "topic": topic,
            "payload": payload,
            "received": received,
            "subscriber_client_id": sub_id,
            "publisher_client_id": pub_id,
            "steps": steps,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }
    except Exception as exc:  # noqa: BLE001 - test endpoint returns failure detail
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "target": {"host": host, "port": int(port)},
            "topic": topic,
            "payload": payload,
            "received": received,
            "subscriber_client_id": sub_id,
            "publisher_client_id": pub_id,
            "steps": steps,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }
    finally:
        await subscriber.close()
        await publisher.close()
