"""
# 示例 IoT 测试服务 / Example IoT test service

包装 ctx.iot（h2code/server/iot/hub.py 的进程内 hub）：记录最近消息、提供设备注册/注销与主题发布；
MQTT broker 在连接/发布时会桥接到同一个 ctx.iot，所以 MQTT 页面的消息会出现在 IoT 页面。
零参构造，经 ctx.module.load 单例加载；每方法显式接收 ctx。
Wraps ctx.iot (in-process hub from h2code/server/iot/hub.py): keeps recent messages and exposes
device register/unregister and topic publish. The MQTT broker bridges CONNECT/PUBLISH into the
same ctx.iot, so MQTT messages show up on the IoT page. Zero-arg constructible; loaded as a
singleton via ctx.module.load; methods take ctx explicitly.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import threading
import time
from typing import Any

from h2code.error import H2Error
from h2code.server import IotDevice

_MAX_MESSAGES = 50


def _clean_text(value: Any, *, field: str, max_len: int = 4096) -> str:
    """# 校验并清理文本字段（内部）。Validate and clean a text field (internal)."""
    if not isinstance(value, str):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"{field} must be string"}
        )
    text = value.strip()
    if not text or len(text) > max_len:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"bad {field}", "field": field}
        )
    return text


class IotTestService:
    """# example IoT 测试服务（设备/主题/最近消息）。Example IoT test service."""

    def __init__(self) -> None:
        """# 构造服务。Construct the service."""
        self._lock = threading.RLock()
        self._iot: Any | None = None
        self._subscription: int | None = None
        self._messages: list[dict[str, Any]] = []

    def ensure(self, ctx: Any) -> Any:
        """# 确保已订阅 ctx.iot 的 # 主题并返回 hub。Ensure subscribed to ctx.iot '#'."""
        hub = getattr(ctx, "iot", None)
        if hub is None:
            raise H2Error("H2-7014", "IoT failure", context={"reason": "ctx.iot unavailable"})
        with self._lock:
            if self._iot is not hub:
                # Hot reload: a new service instance replaces the previous ctx.iot subscription
                # instead of stacking duplicate subscribers; the old instance receives no more
                # messages after the swap (ctx is stable across module reloads in one worker).
                previous = getattr(ctx, "_example_iot_subscription", None)
                if isinstance(previous, int):
                    hub.unsubscribe(previous)
                self._iot = hub
                self._messages = []
                self._subscription = hub.subscribe("#", self._on_message)
                ctx._example_iot_subscription = self._subscription
        return hub

    def _on_message(self, message: Any) -> None:
        """# 记录 IoT 消息（含 MQTT 桥接）。Record an IoT message (including MQTT bridge)."""
        payload = message.payload
        try:
            text = payload.decode("utf-8") if isinstance(payload, bytes) else str(payload)
        except UnicodeDecodeError:
            text = "<binary>"
        item = {
            "topic": str(message.topic),
            "payload": text,
            "device_id": message.device_id,
            "timestamp": float(getattr(message, "timestamp", time.time())),
        }
        with self._lock:
            self._messages.append(item)
            if len(self._messages) > _MAX_MESSAGES:
                del self._messages[: len(self._messages) - _MAX_MESSAGES]

    def state(self, ctx: Any) -> dict[str, Any]:
        """# 返回设备与最近消息。Return devices and recent messages."""
        hub = self.ensure(ctx)
        devices = [
            {
                "id": item.id,
                "name": item.name,
                "kind": item.kind,
                "online": bool(item.online),
                "metadata": dict(item.metadata),
            }
            for item in hub.devices()
        ]
        with self._lock:
            messages = list(self._messages)
        return {
            "ok": True,
            "devices": devices,
            "messages": messages,
            "counts": {"devices": len(devices), "messages": len(messages)},
            "source": "ctx.iot (MQTT bridge included)",
        }

    def register(
        self, ctx: Any, device_id: Any, name: Any = "", kind: Any = "sensor"
    ) -> dict[str, Any]:
        """# 注册/替换模拟设备。Register or replace a simulated device."""
        hub = self.ensure(ctx)
        clean_id = _clean_text(device_id, field="id", max_len=64)
        if any(ch in clean_id for ch in " /+#\x00"):
            raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad device id"})
        clean_name = str(name).strip()[:64] if name not in (None, "") else clean_id
        clean_kind = str(kind).strip()[:32] if kind not in (None, "") else "sensor"
        if hub.get(clean_id) is not None:
            hub.unregister(clean_id)
        hub.register(IotDevice(id=clean_id, name=clean_name, kind=clean_kind, online=True))
        return self.state(ctx)

    def unregister(self, ctx: Any, device_id: Any) -> dict[str, Any]:
        """# 注销设备。Unregister a device."""
        hub = self.ensure(ctx)
        clean_id = _clean_text(device_id, field="id", max_len=64)
        hub.unregister(clean_id)
        return self.state(ctx)

    def publish(self, ctx: Any, topic: Any, payload: Any, device_id: Any = None) -> dict[str, Any]:
        """# 发布一条 IoT 消息（写入 ctx.iot）。Publish one IoT message into ctx.iot."""
        hub = self.ensure(ctx)
        clean_topic = _clean_text(topic, field="topic", max_len=128)
        if any(part == "" for part in clean_topic.split("/")):
            raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad topic"})
        clean_payload = _clean_text(payload, field="payload")
        clean_device = None
        if device_id not in (None, ""):
            clean_device = _clean_text(device_id, field="device_id", max_len=64)
        hub.publish(clean_topic, clean_payload, device_id=clean_device)
        return self.state(ctx)
