"""
# API 测试：时间 / API test: time

GET /time（50502）：返回 epoch 秒与 UTC ISO 时间。
GET /time (50502): returns epoch seconds and UTC ISO time.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from h2code.error import H2Error


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /time。Handle GET /time."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    now = datetime.now(UTC)
    return {
        "ok": True,
        "epoch": now.timestamp(),
        "utc": now.isoformat(),
        "zone": "UTC",
        "project": str(getattr(ctx, "project_id", "example")),
    }
