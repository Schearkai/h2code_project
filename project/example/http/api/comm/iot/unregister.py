"""
# 通信测试 API：IoT 注销设备 / Comm test API: IoT unregister

POST /api/comm/iot/unregister {id}：注销模拟 IoT 设备；返回最新状态。
POST /api/comm/iot/unregister: unregisters a simulated IoT device; returns the latest state.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_SERVICE = "example/iot/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/iot/unregister。Handle POST /api/comm/iot/unregister."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    service = ctx.module.load(_SERVICE, class_name="IotTestService", singleton=True)
    result = service.unregister(ctx, data.get("id", ""))
    result["user"] = user
    return result
