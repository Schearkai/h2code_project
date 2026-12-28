"""
# 示例通信测试 API 辅助 / Example comm test API helpers

50501 后端测试 API 共用：登录校验、JSON 读取与字段校验；客户端连接本机 example 协议服务。
Shared by 50501 backend test APIs: login guard, JSON reading and field validation; clients connect
to the local example protocol servers.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

LOOPBACK = "127.0.0.1"


def require_user(ctx: Any, request: Any) -> str:
    """# 要求 example 登录（与 sys 共用会话）。Require an example login (shared sys session)."""
    access = ctx.module.load_module("sys/admin/access")
    user, _token = access.require_api(ctx, request)
    return str(user)


def require_post(request: Any) -> None:
    """# 仅允许 POST。Allow POST only."""
    if request.method != "POST":
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})


def read_json(request: Any) -> dict[str, Any]:
    """# 读取 JSON 对象请求体。Read a JSON object body."""
    require_post(request)
    data = request.json()
    if not isinstance(data, dict):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "json body must be object"}
        )
    return data


def message_text(
    data: dict[str, Any],
    *,
    field: str = "message",
    default: str = "",
    max_len: int = 4096,
) -> str:
    """# 读取/校验文本字段。Read and validate a text field."""
    raw = data.get(field, default)
    if not isinstance(raw, str):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"{field} must be string"}
        )
    if not raw.strip() or len(raw) > max_len:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"bad {field}", "field": field}
        )
    return raw


def timeout_seconds(data: dict[str, Any], *, default: float = 3.0) -> float:
    """# 读取超时（毫秒 -> 秒，范围 0.1~10s）。Read timeout in seconds (0.1-10s)."""
    raw = data.get("timeout_ms", int(default * 1000))
    try:
        millis = int(raw)
    except TypeError, ValueError:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "timeout_ms must be integer"}
        ) from None
    return max(0.1, min(10.0, millis / 1000.0))


def mqtt_topic(data: dict[str, Any], *, field: str = "topic") -> str:
    """# 校验 MQTT 发布主题（不允许通配符/空段）。Validate an MQTT publish topic."""
    raw = data.get(field, "example/demo")
    if not isinstance(raw, str):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"{field} must be string"}
        )
    topic = raw.strip()
    if (
        not topic
        or len(topic) > 128
        or "+" in topic
        or "#" in topic
        or any(part == "" for part in topic.split("/"))
    ):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": f"bad {field}", "field": field}
        )
    return topic
