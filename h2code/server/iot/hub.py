"""
# IoT 设备与主题中心 / IoT device and topic hub

轻量进程内 IoT 中心：设备注册/注销、MQTT 风格主题通配（+ 单段、# 多段）订阅与发布；
ctx.iot 默认提供。MQTT broker 已桥接（设备/发布）；TCP/UDP/STCP 可后续桥接。
Lightweight in-process IoT hub: device registration/unregistration, MQTT-style topic wildcards
(+ single segment, # multi-segment) subscribe/publish; provided as ctx.iot. The MQTT broker
bridges into it (devices/publishes); TCP/UDP/STCP can bridge later.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class IotDevice: # 设备描述。Device descriptor.
class IotMessage: # IoT 消息。IoT message.
class IotHub: # 设备/订阅/发布中心。Device/subscription/publish hub.
```

## Examples
```
from h2code.server.iot import IotHub, IotDevice

hub = IotHub()
hub.register(IotDevice(id="dev1", name="Sensor 1"))
seen = []
hub.subscribe("demo/+/temp", lambda msg: seen.append(msg))
hub.publish("demo/dev1/temp", b"23.5", device_id="dev1")
len(seen)
# 返回: 1
```
"""

from __future__ import annotations

import asyncio
import inspect
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from h2code.error import H2Error


@dataclass(frozen=True, slots=True)
class IotDevice:
    """
    # IoT 设备 / IoT device

    ## Attributes
    ```
    id (str): # 设备 ID（唯一）。Device id (unique).
    name (str): # 显示名。Display name.
    kind (str): # 设备类型。Device kind.
    metadata (dict[str, Any]): # 元数据。Metadata.
    online (bool): # 是否在线。Online flag.
    ```
    """

    id: str
    name: str = ""
    kind: str = "device"
    metadata: Mapping[str, Any] = field(default_factory=dict)
    online: bool = True


@dataclass(frozen=True, slots=True)
class IotMessage:
    """
    # IoT 消息 / IoT message

    ## Attributes
    ```
    topic (str): # 主题。Topic.
    payload (bytes): # 负载。Payload.
    device_id (str | None): # 来源设备。Source device.
    timestamp (float): # 时间戳。Timestamp.
    ```
    """

    topic: str
    payload: bytes
    device_id: str | None = None
    timestamp: float = field(default_factory=time.time)


def topic_matches(pattern: str, topic: str) -> bool:
    """
    # 主题通配匹配 / Match a topic against a wildcard filter

    支持 +（单段）与 #（末尾多段，匹配零或多段）；空主题/过滤器不匹配。
    Supports + (one segment) and # (trailing multi-segment, zero or more); empty topics/filters do
    not match.

    ## Args
    ```
    pattern (str): # 订阅过滤器。Subscription filter.
    topic (str): # 发布主题。Published topic.
    ```

    ## Returns
    ```
    bool: # 是否匹配。Whether it matches.
    ```
    """
    if not pattern or not topic:
        return False
    if pattern == topic:
        return True
    p_parts = pattern.split("/")
    t_parts = topic.split("/")
    for index, part in enumerate(p_parts):
        if part == "#":
            return index == len(p_parts) - 1
        if index >= len(t_parts):
            return False
        if part != "+" and part != t_parts[index]:
            return False
    return len(p_parts) == len(t_parts)


class IotHub:
    """
    # IoT 中心 / IoT hub

    ## Attributes
    ```
    log (Any): # 可选日志器。Optional logger.
    ```

    ## Examples
    ```
    from h2code.server.iot import IotHub, IotDevice

    hub = IotHub()
    hub.register(IotDevice(id="dev1"))
    hub.publish("demo/dev1/temp", b"23")
    ```
    """

    def __init__(self, *, log: Any | None = None) -> None:
        """# 构造 IoT 中心。Construct the IoT hub."""
        self.log = log
        self._lock = threading.RLock()
        self._devices: dict[str, IotDevice] = {}
        self._subscriptions: list[tuple[int, str, Callable[[IotMessage], Any]]] = []
        self._next_id = 1

    def register(self, device: IotDevice) -> IotDevice:
        """
        # 注册设备 / Register a device

        ## Args
        ```
        device (IotDevice): # 设备。Device.
        ```

        ## Returns
        ```
        IotDevice: # 已注册设备。Registered device.
        ```

        ## Raises
        ```
        H2Error: # 设备非法/重复（H2-7014）。Invalid/duplicate device (H2-7014).
        ```
        """
        if (
            not isinstance(device, IotDevice)
            or not isinstance(device.id, str)
            or not device.id.strip()
        ):
            raise H2Error("H2-7014", "IoT failure", context={"reason": "invalid device"})
        with self._lock:
            if device.id in self._devices:
                raise H2Error(
                    "H2-7014",
                    "IoT failure",
                    context={"reason": "duplicate device", "id": device.id},
                )
            self._devices[device.id] = device
        return device

    def unregister(self, device_id: str) -> bool:
        """# 注销设备。Unregister a device."""
        with self._lock:
            return self._devices.pop(device_id, None) is not None

    def get(self, device_id: str) -> IotDevice | None:
        """# 查询设备。Get a device."""
        with self._lock:
            return self._devices.get(device_id)

    def devices(self) -> list[IotDevice]:
        """# 列出设备（按 ID 排序）。List devices sorted by id."""
        with self._lock:
            return [self._devices[key] for key in sorted(self._devices)]

    def subscribe(self, pattern: str, handler: Callable[[IotMessage], Any]) -> int:
        """
        # 订阅主题 / Subscribe to a topic filter

        ## Args
        ```
        pattern (str): # 主题过滤器（+ / #）。Topic filter.
        handler (Callable[[IotMessage], Any]): # 回调（可 async）。Callback (may be async).
        ```

        ## Returns
        ```
        int: # 订阅 ID。Subscription id.
        ```

        ## Raises
        ```
        H2Error: # 过滤器/回调非法（H2-7014）。Invalid filter/handler (H2-7014).
        ```
        """
        if not isinstance(pattern, str) or not pattern or not callable(handler):
            raise H2Error("H2-7014", "IoT failure", context={"reason": "invalid subscription"})
        with self._lock:
            subscription_id = self._next_id
            self._next_id += 1
            self._subscriptions.append((subscription_id, pattern, handler))
        return subscription_id

    def unsubscribe(self, subscription_id: int) -> bool:
        """# 取消订阅。Unsubscribe."""
        with self._lock:
            before = len(self._subscriptions)
            self._subscriptions = [
                item for item in self._subscriptions if item[0] != subscription_id
            ]
            return len(self._subscriptions) != before

    def publish(
        self, topic: str, payload: bytes | str, *, device_id: str | None = None
    ) -> IotMessage:
        """
        # 发布消息 / Publish a message

        同步调用匹配的订阅回调；async 回调投递到当前事件循环（无循环则忽略）；回调异常记日志但不
        中断其他订阅。
        Invokes matching subscribers synchronously; async callbacks are scheduled on the running
        loop (ignored when no loop); callback errors are logged without stopping other subscribers.

        ## Args
        ```
        topic (str): # 主题。Topic.
        payload (bytes | str): # 负载。Payload.
        device_id (str | None): # 来源设备。Source device.
        ```

        ## Returns
        ```
        IotMessage: # 消息。Message.
        ```

        ## Raises
        ```
        H2Error: # 主题非法（H2-7014）。Invalid topic (H2-7014).
        ```
        """
        if not isinstance(topic, str) or not topic or any(part == "" for part in topic.split("/")):
            raise H2Error("H2-7014", "IoT failure", context={"reason": "invalid topic"})
        if isinstance(payload, str):
            data = payload.encode("utf-8")
        elif isinstance(payload, bytes):
            data = payload
        else:
            raise H2Error(
                "H2-7014", "IoT failure", context={"reason": "payload must be bytes or str"}
            )
        message = IotMessage(topic=topic, payload=data, device_id=device_id)
        with self._lock:
            subscribers = [(pattern, handler) for _, pattern, handler in self._subscriptions]
        for pattern, handler in subscribers:
            if not topic_matches(pattern, topic):
                continue
            try:
                result = handler(message)
                if inspect.isawaitable(result):
                    try:
                        asyncio.get_running_loop().create_task(result)
                    except RuntimeError:
                        pass
            except Exception as exc:  # noqa: BLE001 - subscriber boundary
                if self.log is not None:
                    self.log.error("iot subscriber failed", error=exc, topic=topic)
        return message

    def snapshot(self) -> dict[str, Any]:
        """# 诊断快照。Diagnostic snapshot."""
        with self._lock:
            return {
                "devices": len(self._devices),
                "subscriptions": len(self._subscriptions),
                "device_ids": sorted(self._devices),
            }


__all__: list[str] = ["IotDevice", "IotHub", "IotMessage", "topic_matches"]
