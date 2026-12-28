"""
# IoT 中心 / IoT package

进程内 IoT 设备/主题中心：ctx.iot；+ / # 主题通配、设备注册、同步/异步订阅。
In-process IoT device/topic hub: ctx.iot; + / # topic wildcards, device registry, sync/async
subscriptions.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class IotDevice: # 设备描述。Device descriptor.
class IotMessage: # IoT 消息。IoT message.
class IotHub: # 设备/订阅/发布中心。Device/subscription/publish hub.
```

## Functions
```
def topic_matches(pattern, topic) -> bool:
    # 匹配主题通配过滤器。Match a topic wildcard filter.
```

## Examples
```
from h2code.server.iot import IotHub, IotDevice

hub = IotHub()
hub.register(IotDevice(id="dev1"))
hub.publish("demo/dev1/temp", b"23")
```
"""

from h2code.server.iot.hub import IotDevice, IotHub, IotMessage, topic_matches

__all__: list[str] = ["IotDevice", "IotHub", "IotMessage", "topic_matches"]
