"""# 登录限流与退避 / Login throttling and backoff

在四项目共用的 AdminService.login 中使用：基于共享 ctx.temp 记录失败次数，按 (客户端 IP, 用户名)
做短时退避与临时锁定，并对单 IP 设总量上限；不写持久台账、不做全局账号锁定，重启即清零。
状态只在内存中，不改变登录成功路径；触发时返回 429 H2-7109 与 Retry-After。

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

from h2code.server import Response

ROOT = ["sys", "auth", "login_guard"]
ERROR_CODE = "H2-7109"
ERROR_MESSAGE = "Too many login attempts; please try again later"
NO_STORE = {"cache-control": "no-store"}
AUDIT_REL = Path("project/sys/data/security_audit.jsonl")
AUDIT_MAX_BYTES = 2_000_000


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    """# 读取环境变量里的正整数阈值。Read a positive integer threshold from env."""
    raw = str(os.environ.get(name, "") or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value >= minimum else default


def _limits() -> dict[str, int]:
    """# 当前限流参数（环境变量可调）。Current throttle limits (env overridable)."""
    window = _env_int("H2CODE_LOGIN_WINDOW_S", 900, 1)
    pair_limit = _env_int("H2CODE_LOGIN_PAIR_LIMIT", 5, 1)
    lock_at = max(pair_limit + 1, _env_int("H2CODE_LOGIN_PAIR_LOCK_AT", 8, 2))
    return {
        "window": window,
        "pair_limit": pair_limit,
        "pair_lock_at": lock_at,
        "pair_lock": _env_int("H2CODE_LOGIN_PAIR_LOCK_S", 600, 1),
        "ip_limit": _env_int("H2CODE_LOGIN_IP_LIMIT", 30, 1),
        "ip_lock": _env_int("H2CODE_LOGIN_IP_LOCK_S", 600, 1),
        "backoff": _env_int("H2CODE_LOGIN_BACKOFF_S", 60, 1),
        "backoff_max": _env_int("H2CODE_LOGIN_BACKOFF_MAX_S", 300, 1),
    }


def client_ip(request: Any) -> str:
    """# 取直连客户端 IP（不信任转发头）。Direct peer IP (proxy headers are not trusted)."""
    client = getattr(request, "client", None)
    if isinstance(client, (tuple, list)) and client:
        return str(client[0] or "unknown")
    return "unknown"


def _key(kind: str, value: str) -> str:
    """# 生成不可逆的限流 key（避免在 temp 暴露用户名）。Hash a throttle key."""
    return hashlib.sha256((kind + "\0" + value).encode("utf-8")).hexdigest()[:40]


def _pair_path(ip: str, username: str) -> list[str]:
    """# (IP, 用户名) 的 temp 路径。Temp path for an IP+username pair."""
    return ROOT + ["pair", _key("pair", ip + "\0" + username)]


def _ip_path(ip: str) -> list[str]:
    """# IP 的 temp 路径。Temp path for an IP."""
    return ROOT + ["ip", _key("ip", ip)]


def _load(ctx: Any, path: list[str]) -> dict[str, Any]:
    """# 读取限流记录（容错）。Read a throttle record safely."""
    try:
        raw = ctx.temp.get(path, {})
    except Exception:  # noqa: BLE001 - temp store may be unavailable
        raw = {}
    return dict(raw) if isinstance(raw, dict) else {}


def _save(ctx: Any, path: list[str], record: dict[str, Any]) -> None:
    """# 保存限流记录（容错）。Save a throttle record safely."""
    try:
        ctx.temp.set(path, record)
    except Exception:  # noqa: BLE001 - temp store may be unavailable
        pass


def _recent(values: Any, now: float, window: int) -> list[float]:
    """# 过滤窗口内的失败时间戳。Keep failure timestamps inside the window."""
    items = [float(v) for v in values] if isinstance(values, list) else []
    return sorted(v for v in items if now - float(v) < window)


def blocked_for(ctx: Any, ip: str, username: str, *, now: float | None = None) -> int:
    """# 还需等待的秒数；0 表示允许尝试。Seconds still blocked; 0 means allowed."""
    moment = time.time() if now is None else float(now)
    limits = _limits()
    ip_rec = _load(ctx, _ip_path(ip))
    locked = float(ip_rec.get("locked_until") or 0)
    if locked > moment:
        return max(1, int(math.ceil(locked - moment)))
    pair_rec = _load(ctx, _pair_path(ip, username))
    locked = float(pair_rec.get("locked_until") or 0)
    if locked > moment:
        return max(1, int(math.ceil(locked - moment)))
    fails = _recent(pair_rec.get("fails"), moment, limits["window"])
    if len(fails) >= limits["pair_limit"]:
        exponent = min(len(fails) - limits["pair_limit"], 8)
        backoff = min(limits["backoff"] * (2**exponent), limits["backoff_max"])
        remaining = fails[-1] + backoff - moment
        if remaining > 0:
            return max(1, int(math.ceil(remaining)))
    return 0


def record_failure(
    ctx: Any, ip: str, username: str, *, now: float | None = None
) -> dict[str, Any] | None:
    """# 记录一次失败；返回本次触发的锁定信息（若有）。Record one failure; return a new lock event."""
    moment = time.time() if now is None else float(now)
    limits = _limits()
    event: dict[str, Any] | None = None
    pair_path = _pair_path(ip, username)
    pair_rec = _load(ctx, pair_path)
    fails = _recent(pair_rec.get("fails"), moment, limits["window"])
    fails.append(moment)
    if len(fails) >= limits["pair_lock_at"]:
        _save(ctx, pair_path, {"fails": [], "locked_until": moment + limits["pair_lock"]})
        event = {"scope": "pair", "retry_after": limits["pair_lock"]}
    else:
        _save(ctx, pair_path, {"fails": fails, "locked_until": 0})
    ip_path = _ip_path(ip)
    ip_rec = _load(ctx, ip_path)
    ip_fails = _recent(ip_rec.get("fails"), moment, limits["window"])
    ip_fails.append(moment)
    if len(ip_fails) >= limits["ip_limit"]:
        _save(ctx, ip_path, {"fails": [], "locked_until": moment + limits["ip_lock"]})
        event = {"scope": "ip", "retry_after": limits["ip_lock"]}
    else:
        _save(ctx, ip_path, {"fails": ip_fails, "locked_until": 0})
    return event


def record_success(ctx: Any, ip: str, username: str) -> None:
    """# 登录成功：清除该 (IP, 用户名) 的失败记录。Clear pair state after a successful login."""
    try:
        ctx.temp.delete(_pair_path(ip, username))
    except Exception:  # noqa: BLE001 - temp store may be unavailable
        pass


def audit(ctx: Any, event: str, **fields: Any) -> None:
    """# 追加登录安全审计（JSONL，0600，2MB 轮转；写入失败不影响登录）。Append audit JSONL."""
    try:
        root = getattr(getattr(ctx, "data", None), "root", None)
        if not root:
            return
        path = Path(root) / AUDIT_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > AUDIT_MAX_BYTES:
            backup = path.with_suffix(".jsonl.1")
            try:
                backup.unlink()
            except OSError:
                pass
            path.rename(backup)
        record = {"ts": round(time.time(), 3), "event": str(event), **fields}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except Exception:  # noqa: BLE001 - audit must never break login
        pass


def blocked_response(retry_after: int) -> Response:
    """# 生成 429 限流响应（带 Retry-After，不暴露账号是否存在）。Build a 429 throttle response."""
    headers = dict(NO_STORE)
    headers["retry-after"] = str(max(1, int(retry_after)))
    payload = {
        "ok": False,
        "code": ERROR_CODE,
        "message": ERROR_MESSAGE,
        "retry_after": max(1, int(retry_after)),
    }
    return Response.json(payload, status=429, headers=headers)
