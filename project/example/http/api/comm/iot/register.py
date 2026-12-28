"""
# 通信测试 API：IoT 注册设备 / Comm test API: IoT register

POST /api/comm/iot/register {id, name, kind}：注册/替换一个模拟 IoT 设备；返回最新状态。
POST /api/comm/iot/register: registers/replaces a simulated IoT device; returns the latest state.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_HELPERS = "example/comm/helpers"
_SERVICE = "example/iot/service"


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 POST /api/comm/iot/register。Handle POST /api/comm/iot/register."""
    helpers = ctx.module.load_module(_HELPERS)
    user = helpers.require_user(ctx, request)
    data = helpers.read_json(request)
    service = ctx.module.load(_SERVICE, class_name="IotTestService", singleton=True)
    result = service.register(
        ctx, data.get("id", ""), data.get("name", ""), data.get("kind", "sensor")
    )
    result["user"] = user
    return result
