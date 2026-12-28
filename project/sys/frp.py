"""
# FRP 客户端服务 / FRP client service

project/sys/frp.py：由 sys 入口与 /api/frp/* 经 ctx.module.load("sys/frp", class_name="FrpService",
singleton=True) 加载的单例。负责：在 DataManager data["sys","frp"]（project/sys/data/frp.sqlite3）
的 server/proxies 字段中保存服务器（地址/端口/Token/TLS）与 HTTP、HTTPS、TCP、UDP 代理；把配置
写入 0600 控制文件并启动受管线程运行 sys/frp/runtime.py 的纯 Python frp 客户端；提供状态/日志/
启动/停止/重载；保存后自动应用并随 sys 启动（auto_start）/停止（shutdown）。Token 只存 DB 与内存，
GET/状态/日志/运行时文件绝不返回 token；页面与 API 仅 system 可访问，写操作受同源 JSON 守卫保护。
Loadable singleton for the sys entry and /api/frp/* via ctx.module.load("sys/frp", class_name=
"FrpService", singleton=True). Persists server settings (address/port/token/TLS) and HTTP, HTTPS,
TCP, UDP proxies in DataManager data["sys","frp"] (project/sys/data/frp.sqlite3, fields server and
proxies); writes a 0600 control file and runs the pure-Python FRP client from sys/frp/runtime.py in
a managed thread; exposes status/logs/start/stop/reload; auto-applies after saves and starts/stops
with sys (auto_start/shutdown). The token lives only in the DB and memory and is never returned by
GET/status/logs/runtime files. Page/API are system-only; mutations require the same-origin JSON
guard. **Provenance/secondary development**: the protocol runtime is a project-owned pure-Python
implementation (classic V1 wire; handshake version 0.52.0; upstream protocol reference fatedier/frp
v0.72.1; historically validated against frps 0.41.0/0.52.0/0.62.0/0.67.0/0.72.1; tests only
connect to a supplied remote frps address) for the user's secondary development — see
sys/frp/README.md (full contract; §12 secondary development) before modifying.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from h2code.server.model import Response

_SERVICE_REF = "sys/frp"
_CONFIG_REF = "sys/frp/config"
_RUNTIME_REF = "sys/frp/runtime"
_ACCESS_REF = "sys/admin/access"
_AUTH_REF = "sys/admin/auth"
_GUARD_REF = "sys/admin/webguard"
_SYSTEM_ROLE = "system"
_NO_STORE = {"cache-control": "no-store"}

H2_INVALID = "H2-7003"
H2_FORBIDDEN = "H2-7108"
H2_NOT_FOUND = "H2-7111"
H2_CONFLICT = "H2-7112"
H2_NOT_CONFIGURED = "H2-7113"
H2_RUNTIME = "H2-7114"
DEFAULT_LOG_LIMIT = 20
MAX_LOG_LIMIT = 500
STOP_TIMEOUT = 8.0


def _write_private(path: Path, data: bytes) -> None:
    """# 以 0600 原子写入私有文件（目录 0700）。Atomically write a 0600 private file (dir 0700)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, data)
        try:
            os.fsync(descriptor)
        except OSError:
            pass
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class FrpService:
    """
    # FRP 客户端服务 / FRP client service

    ## Examples
    ```python
    service = ctx.module.load("sys/frp", class_name="FrpService", singleton=True)
    # sys 入口：service.auto_start(ctx) / service.shutdown(ctx)
    # API 处理器：service.save_server(ctx, request) 等
    ```
    """

    def __init__(self) -> None:
        """# 构造服务（不启动线程、不读写 DB）。Construct the service (no thread/DB IO)."""
        self._lock = threading.RLock()
        self._runner: Any = None
        self._generation = 0
        self._runtime_path: Path | None = None
        self._control_path: Path | None = None
        self._started_at: float | None = None
        self._state = "DISABLED"
        self._last_error: str | None = None

    # -- hot-reload state bridge -----------------------------------------
    _STATE_ATTR = "_h2_frp_service_state"

    def _state_snapshot(self) -> dict[str, Any]:
        """# 当前运行状态快照（供热加载继承）。Snapshot of runner state for hot-reload adoption."""
        return {
            "lock": self._lock,
            "runner": self._runner,
            "generation": self._generation,
            "runtime_path": self._runtime_path,
            "control_path": self._control_path,
            "started_at": self._started_at,
            "state": self._state,
            "last_error": self._last_error,
        }

    def _attach(self, ctx: Any) -> None:
        """# 继承旧实例的运行器状态（ctx 在 worker 内稳定）；首次调用则登记。Adopt state across hot reload."""
        state = getattr(ctx, self._STATE_ATTR, None)
        if not isinstance(state, dict):
            setattr(ctx, self._STATE_ATTR, self._state_snapshot())
            return
        lock = state.get("lock")
        if lock is not None:
            self._lock = lock
        self._runner = state.get("runner")
        self._generation = int(state.get("generation") or 0)
        self._runtime_path = state.get("runtime_path")
        self._control_path = state.get("control_path")
        self._started_at = state.get("started_at")
        self._state = str(state.get("state") or "DISABLED")
        self._last_error = state.get("last_error")

    def _sync(self, ctx: Any) -> None:
        """# 把当前状态同步回 ctx（新实例下一次请求可继承）。Publish state for hot-reload adoption."""
        state = getattr(ctx, self._STATE_ATTR, None)
        snapshot = self._state_snapshot()
        if isinstance(state, dict):
            state.update(snapshot)
        else:
            setattr(ctx, self._STATE_ATTR, snapshot)

    # -- modules / DB ----------------------------------------------------

    def _config_mod(self, ctx: Any) -> Any:
        """# 加载配置校验模块。Load the config helper module."""
        return ctx.module.load_module(_CONFIG_REF)

    def _runtime_mod(self, ctx: Any) -> Any:
        """# 加载协议运行时模块。Load the protocol runtime module."""
        return ctx.module.load_module(_RUNTIME_REF)

    def _load_server(self, ctx: Any) -> dict[str, Any] | None:
        """# 读取已存服务器设置（含 token）。Read the stored server settings (with token)."""
        raw = ctx.data.get(["sys", "frp", "server"], None)
        return dict(raw) if isinstance(raw, dict) else None

    def _load_proxies(self, ctx: Any) -> list[dict[str, Any]]:
        """# 读取已存代理列表。Read the stored proxy list."""
        raw = ctx.data.get(["sys", "frp", "proxies"], [])
        if not isinstance(raw, list):
            return []
        return [dict(item) for item in raw if isinstance(item, dict)]

    def _frp_dir(self, ctx: Any) -> Path:
        """# FRP 运行时/控制文件目录（data/frp，0700）。FRP private runtime dir."""
        directory = Path(ctx.paths.data_dir) / "frp"
        directory.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(directory, 0o700)
        except OSError:
            pass
        return directory

    def _read_runtime(self) -> dict[str, Any]:
        """# 读取最近一次运行时状态文件；缺失/损坏返回空。Read the latest runtime file safely."""
        if self._runtime_path is None:
            return {}
        try:
            raw = self._runtime_path.read_text(encoding="utf-8")
            value = json.loads(raw)
        except OSError, ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    # -- HTTP helpers ----------------------------------------------------

    def _json(self, payload: dict[str, Any]) -> Response:
        """# 不缓存的成功 JSON。Non-cacheable success JSON."""
        return Response.json({"ok": True, **payload}, headers=_NO_STORE)

    def _fail(
        self,
        ctx: Any,
        status: int,
        code: str,
        message: str,
        *,
        action: str,
    ) -> Response:
        """# 记录 warning 并返回不缓存的项目错误 JSON。Log and return a non-cacheable error."""
        try:
            ctx.log.warning(
                "frp request failed", action=action, status=status, code=code, detail=message
            )
        except Exception:  # noqa: BLE001 - logging must not break responses
            pass
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers=_NO_STORE,
        )

    def _require_system(
        self, ctx: Any, request: Any, *, action: str, mutate: bool
    ) -> Response | None:
        """# 要求 system 角色；写操作额外校验 JSON/同源守卫。Require system (+ mutation guard)."""
        access = ctx.module.load_module(_ACCESS_REF)
        user, _token = access.require_api(ctx, request)
        auth = ctx.module.load_module(_AUTH_REF)
        profile = auth.get_user(ctx, user)
        role = profile.get("role") if isinstance(profile, dict) else None
        if role != _SYSTEM_ROLE:
            return self._fail(ctx, 403, H2_FORBIDDEN, "Permission denied", action=action)
        if mutate:
            guard = ctx.module.load_module(_GUARD_REF)
            rejected = guard.check_mutation(request)
            if rejected is not None:
                return self._fail(ctx, rejected[0], rejected[1], rejected[2], action=action)
        return None

    def _body_object(
        self, ctx: Any, request: Any, *, action: str
    ) -> tuple[dict[str, Any] | None, Response | None]:
        """# 解析 JSON 对象请求体；失败返回 400。Parse a JSON object body; return 400 on failure."""
        try:
            payload = request.json()
        except Exception as exc:  # noqa: BLE001 - malformed/empty JSON body
            message = getattr(exc, "message", None) or "Request body must be a JSON object"
            return None, self._fail(ctx, 400, H2_INVALID, str(message), action=action)
        if not isinstance(payload, dict):
            return None, self._fail(
                ctx, 400, H2_INVALID, "Request body must be a JSON object", action=action
            )
        return payload, None

    # -- config payloads -------------------------------------------------

    def _config_payload_locked(self, ctx: Any) -> dict[str, Any]:
        """# 脱敏配置 + 代理 + 摘要（持锁调用）。Redacted config/proxies/summary (caller holds lock)."""
        cfg = self._config_mod(ctx)
        server = self._load_server(ctx)
        raw_proxies = self._load_proxies(ctx)
        try:
            proxies = cfg.validate_proxies(raw_proxies) if raw_proxies else []
        except Exception:  # noqa: BLE001 - show raw stored entries if validation fails
            proxies = [dict(item) for item in raw_proxies if isinstance(item, dict)]
        return {
            "server": cfg.redact_server(server),
            "proxies": proxies,
            "summary": cfg.status_summary(server, proxies),
        }

    def _status_locked(self, ctx: Any, *, limit: int | None = None) -> dict[str, Any]:
        """# 计算运行状态/代理状态/日志（持锁调用）。Compute status/proxy states/logs (caller holds)."""
        cfg = self._config_mod(ctx)
        server = self._load_server(ctx)
        raw_proxies = self._load_proxies(ctx)
        try:
            configured = cfg.validate_proxies(raw_proxies) if raw_proxies else []
        except Exception:  # noqa: BLE001 - tolerate corrupt stored proxies in status
            configured = [dict(item) for item in raw_proxies if isinstance(item, dict)]
        runtime = self._read_runtime()
        rt_status = runtime.get("status") if isinstance(runtime.get("status"), dict) else {}
        rt_proxies = rt_status.get("proxies") if isinstance(rt_status.get("proxies"), dict) else {}
        logs = runtime.get("logs") if isinstance(runtime.get("logs"), list) else []
        log_entries = [dict(item) for item in logs if isinstance(item, dict)]
        runner_alive = bool(self._runner is not None and self._runner.is_alive())
        state = "DISABLED"
        last_error = self._last_error
        if not server:
            state = "DISABLED"
            last_error = None
        elif runner_alive:
            state = str(rt_status.get("state") or "CONNECTING")
            last_error = rt_status.get("lastError") or self._last_error
        elif self._state == "DISABLED":
            state = "DISABLED"
        elif self._state == "FAILED":
            state = "FAILED"
            last_error = self._last_error or rt_status.get("lastError")
        else:
            rt_state = rt_status.get("state")
            if rt_state == "FAILED":
                state = "FAILED"
                last_error = rt_status.get("lastError") or self._last_error
            elif self._runner is not None:
                state = "FAILED"
                last_error = self._last_error or "FRP client exited unexpectedly"
            else:
                state = "DISABLED"
        runtime_proxy_states = dict(rt_proxies) if server else {}
        proxy_status: dict[str, Any] = {}
        for item in configured:
            name = str(item.get("name", ""))
            if not name:
                continue
            enabled = bool(item.get("enabled", True))
            raw_rt = runtime_proxy_states.get(name)
            if isinstance(raw_rt, dict):
                entry = dict(raw_rt)
            else:
                entry = {
                    "state": "DISABLED"
                    if not enabled
                    else ("PENDING" if runner_alive else "DISABLED"),
                    "remotePort": item.get("remotePort"),
                    "customDomains": list(item.get("customDomains", []) or []),
                    "lastError": None,
                }
            entry["name"] = name
            entry["type"] = item.get("type")
            entry["enabled"] = enabled
            if item.get("remotePort") is not None and entry.get("remotePort") is None:
                entry["remotePort"] = item.get("remotePort")
            if item.get("customDomains") and not entry.get("customDomains"):
                entry["customDomains"] = list(item.get("customDomains", []))
            proxy_status[name] = entry
        selected_logs = log_entries[-limit:] if limit is not None else log_entries
        generation = (
            runtime.get("generation")
            if isinstance(runtime.get("generation"), int)
            else self._generation
        )
        return {
            "state": state,
            "running": runner_alive,
            "configured": bool(server),
            "generation": generation,
            "runId": rt_status.get("runId") or runtime.get("runId"),
            "serverVersion": rt_status.get("serverVersion"),
            "clientVersion": rt_status.get("clientVersion") or "0.52.0",
            "protocol": rt_status.get("protocol") or "classic-v1",
            "lastError": str(last_error)[:300] if last_error else None,
            "updatedAt": rt_status.get("updatedAt") or time.time(),
            "startedAt": self._started_at,
            "reconnectAttempts": rt_status.get("reconnectAttempts", 0),
            "circuitOpen": bool(rt_status.get("circuitOpen", False)),
            "proxies": proxy_status,
            "logs": selected_logs,
            "logTotal": len(log_entries),
            "summary": cfg.status_summary(server, configured),
        }

    def _publish_temp_locked(self, ctx: Any) -> None:
        """# 把有界状态投影到共享 temp（不含 token/日志）。Publish bounded status to temp."""
        try:
            status = self._status_locked(ctx)
            ctx.temp.set(
                ["sys", "frp"],
                {
                    "state": status["state"],
                    "runId": status.get("runId"),
                    "lastError": status.get("lastError"),
                    "updatedAt": time.time(),
                    "summary": status.get("summary"),
                    "proxies": status.get("proxies", {}),
                },
            )
        except Exception:  # noqa: BLE001 - temp projection is best effort
            pass

    # -- runtime lifecycle -----------------------------------------------

    def _stop_locked(self, *, timeout: float = STOP_TIMEOUT) -> tuple[bool, str | None]:
        """# 停止当前运行器（持锁调用）。Stop the current runner (caller holds lock)."""
        runner = self._runner
        if runner is None:
            return True, None
        try:
            stopped = bool(runner.stop(timeout))
        except Exception as exc:  # noqa: BLE001 - runner stop boundary
            return False, f"FRP client stop failed: {type(exc).__name__}"
        if not stopped:
            return False, "FRP client did not stop in time"
        self._runner = None
        return True, None

    def _start_locked(
        self, ctx: Any, server: dict[str, Any], proxies: list[dict[str, Any]]
    ) -> None:
        """# 写入控制文件并启动受管线程（持锁调用）。Write control and start the runner."""
        cfg = self._config_mod(ctx)
        runtime_mod = self._runtime_mod(ctx)
        directory = self._frp_dir(ctx)
        for old in directory.glob("control-g*.json"):
            try:
                old.unlink()
            except OSError:
                pass
        for old in directory.glob("runtime-g*.json"):
            try:
                old.unlink()
            except OSError:
                pass
        self._generation += 1
        generation = self._generation
        run_id = f"frp-g{generation}-{secrets.token_hex(4)}"
        control_path = directory / f"control-g{generation}.json"
        runtime_path = directory / f"runtime-g{generation}.json"
        payload = {
            "schemaVersion": 1,
            "generation": generation,
            "runId": run_id,
            "updatedAt": time.time(),
            "config": cfg.control_config(server, proxies),
        }
        encoded = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        _write_private(control_path, encoded)
        runner = runtime_mod.ThreadClientRunner(
            runtime_path=str(runtime_path),
            generation=generation,
            run_id=run_id,
            auth_token=server["token"],
        )
        self._runner = runner
        self._control_path = control_path
        self._runtime_path = runtime_path
        self._started_at = time.time()
        self._state = "STARTING"
        self._last_error = None
        runner.start()
        self._sync(ctx)

    def _apply_locked(self, ctx: Any) -> dict[str, Any]:
        """# 停止旧运行器并按 DB 配置重新启动（持锁调用）。Stop/restart from DB config."""
        self._state = "DISABLED"
        stopped, stop_error = self._stop_locked()
        if not stopped:
            self._state = "FAILED"
            self._last_error = stop_error or "FRP client stop failed"
            self._publish_temp_locked(ctx)
            self._sync(ctx)
            return {"applied": False, "error": self._last_error}
        server = self._load_server(ctx)
        if not server:
            self._runner = None
            self._runtime_path = None
            self._control_path = None
            self._state = "DISABLED"
            self._last_error = None
            self._publish_temp_locked(ctx)
            self._sync(ctx)
            return {"applied": False, "error": "FRP server is not configured"}
        proxies_raw = self._load_proxies(ctx)
        try:
            cfg = self._config_mod(ctx)
            server_norm = cfg.normalize_server(server)
            proxies_norm = cfg.validate_proxies(proxies_raw) if proxies_raw else []
            self._start_locked(ctx, server_norm, proxies_norm)
        except Exception as exc:  # noqa: BLE001 - config/start boundary
            message = (
                getattr(exc, "message", None) or f"failed to start FRP client: {type(exc).__name__}"
            )
            self._state = "FAILED"
            self._last_error = str(message)
            self._publish_temp_locked(ctx)
            self._sync(ctx)
            try:
                ctx.log.warning("frp start failed", error=self._last_error)
            except Exception:  # noqa: BLE001
                pass
            return {"applied": False, "error": self._last_error}
        self._publish_temp_locked(ctx)
        self._last_error = None
        self._sync(ctx)
        try:
            ctx.log.info(
                "frp client starting",
                generation=self._generation,
                server=server_norm["serverAddr"],
                port=server_norm["serverPort"],
                proxies=len(proxies_norm),
            )
        except Exception:  # noqa: BLE001
            pass
        return {"applied": True, "error": None}

    # -- hooks -----------------------------------------------------------

    def auto_start(self, ctx: Any) -> None:
        """# sys 启动时自动启动已配置的 FRP 客户端；失败不阻断 sys。Auto-start with sys."""
        self._attach(ctx)
        with self._lock:
            try:
                server = self._load_server(ctx)
                if not server:
                    self._state = "DISABLED"
                    self._publish_temp_locked(ctx)
                    self._sync(ctx)
                    return
                result = self._apply_locked(ctx)
                if not result.get("applied"):
                    try:
                        ctx.log.warning("frp auto start failed", error=result.get("error"))
                    except Exception:  # noqa: BLE001
                        pass
            except Exception as exc:  # noqa: BLE001 - never block sys startup
                self._state = "FAILED"
                self._last_error = f"frp auto start failed: {type(exc).__name__}"
                self._sync(ctx)
                try:
                    ctx.log.warning("frp auto start failed", error=self._last_error)
                except Exception:  # noqa: BLE001
                    pass

    def shutdown(self, ctx: Any) -> None:
        """# sys 停止时优雅停止 FRP 线程。Gracefully stop the FRP thread on sys shutdown."""
        self._attach(ctx)
        with self._lock:
            try:
                stopped, error = self._stop_locked(timeout=5.0)
                self._runner = None
                self._state = "DISABLED"
                self._last_error = None if stopped else error
                self._sync(ctx)
                if not stopped:
                    try:
                        ctx.log.warning("frp shutdown stop failed", error=error)
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001 - shutdown must not raise
                pass

    # -- API: reads ------------------------------------------------------

    def config(self, ctx: Any, request: Any) -> Response:
        """# GET /api/frp/config：脱敏服务器/代理配置（仅 system）。Redacted config (system)."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="config", mutate=False)
        if denied is not None:
            return denied
        with self._lock:
            payload = self._config_payload_locked(ctx)
        return self._json(payload)

    def status(self, ctx: Any, request: Any) -> Response:
        """# GET /api/frp/status：状态、代理注册状态与最近日志（仅 system）。Status + logs."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="status", mutate=False)
        if denied is not None:
            return denied
        with self._lock:
            payload = self._status_locked(ctx)
            self._publish_temp_locked(ctx)
        return self._json(payload)

    def logs(self, ctx: Any, request: Any) -> Response:
        """# GET /api/frp/logs?limit=：最近日志（默认 20，1..500）。Recent logs (default 20)."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="logs", mutate=False)
        if denied is not None:
            return denied
        query = getattr(request, "query", {}) or {}
        limit = self._parse_limit(query.get("limit"))
        with self._lock:
            payload = self._status_locked(ctx, limit=limit)
        return self._json(
            {"logs": payload["logs"], "logTotal": payload["logTotal"], "limit": limit}
        )

    def _parse_limit(self, raw: Any) -> int:
        """# 解析日志 limit（默认 20，夹取 1..500）。Parse limit (default 20, clamped 1..500)."""
        if raw is None or raw == "":
            return DEFAULT_LOG_LIMIT
        if isinstance(raw, bool):
            return DEFAULT_LOG_LIMIT
        try:
            value = int(str(raw))
        except TypeError, ValueError:
            return DEFAULT_LOG_LIMIT
        return max(1, min(MAX_LOG_LIMIT, value))

    # -- API: mutations --------------------------------------------------

    def save_server(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/server：校验并保存服务器设置，自动应用。Save server, auto-apply."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="server.save", mutate=True)
        if denied is not None:
            return denied
        body, error = self._body_object(ctx, request, action="server.save")
        if error is not None:
            return error
        assert body is not None
        with self._lock:
            cfg = self._config_mod(ctx)
            existing = self._load_server(ctx)
            try:
                server = cfg.normalize_server(body, existing=existing)
            except cfg.ConfigError as exc:
                return self._fail(ctx, exc.status, exc.code, exc.message, action="server.save")
            try:
                ctx.data.set(["sys", "frp", "server"], server)
            except Exception as exc:  # noqa: BLE001 - storage boundary
                return self._fail(
                    ctx,
                    500,
                    H2_RUNTIME,
                    f"failed to store FRP server: {type(exc).__name__}",
                    action="server.save",
                )
            result = self._apply_locked(ctx)
            payload = self._config_payload_locked(ctx)
            status = self._status_locked(ctx)
        return self._json(
            {
                **payload,
                "applied": bool(result.get("applied")),
                "applyError": result.get("error"),
                "status": status,
            }
        )

    def save_proxy(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/proxy：新增或修改 HTTP/HTTPS/TCP/UDP 代理，自动应用。Save proxy."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="proxy.save", mutate=True)
        if denied is not None:
            return denied
        body, error = self._body_object(ctx, request, action="proxy.save")
        if error is not None:
            return error
        assert body is not None
        with self._lock:
            cfg = self._config_mod(ctx)
            proxies = self._load_proxies(ctx)
            raw_id = body.get("id")
            existing_id: str | None = None
            index: int | None = None
            if raw_id is not None and raw_id != "":
                if not isinstance(raw_id, str):
                    return self._fail(ctx, 400, H2_INVALID, "Invalid proxy id", action="proxy.save")
                index = next(
                    (i for i, item in enumerate(proxies) if item.get("id") == raw_id), None
                )
                if index is None:
                    return self._fail(
                        ctx, 404, H2_NOT_FOUND, "Proxy not found", action="proxy.save"
                    )
                existing_id = raw_id
                peers = [item for i, item in enumerate(proxies) if i != index]
            else:
                if len(proxies) >= int(cfg.MAX_PROXIES):
                    return self._fail(
                        ctx,
                        400,
                        H2_INVALID,
                        f"at most {cfg.MAX_PROXIES} proxies are allowed",
                        action="proxy.save",
                    )
                peers = proxies
            try:
                proxy = cfg.normalize_proxy(body, existing_id=existing_id, others=peers)
            except cfg.ConfigError as exc:
                return self._fail(ctx, exc.status, exc.code, exc.message, action="proxy.save")
            if existing_id is not None and index is not None:
                proxy["id"] = existing_id
                proxies[index] = proxy
            else:
                proxy["id"] = cfg.new_proxy_id(proxies)
                proxies.append(proxy)
            try:
                ctx.data.set(["sys", "frp", "proxies"], proxies)
            except Exception as exc:  # noqa: BLE001 - storage boundary
                return self._fail(
                    ctx,
                    500,
                    H2_RUNTIME,
                    f"failed to store FRP proxies: {type(exc).__name__}",
                    action="proxy.save",
                )
            result = self._apply_locked(ctx)
            payload = self._config_payload_locked(ctx)
            status = self._status_locked(ctx)
        return self._json(
            {
                **payload,
                "saved": proxy,
                "applied": bool(result.get("applied")),
                "applyError": result.get("error"),
                "status": status,
            }
        )

    def delete_proxy(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/proxy/delete：删除代理，自动应用。Delete proxy, auto-apply."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="proxy.delete", mutate=True)
        if denied is not None:
            return denied
        body, error = self._body_object(ctx, request, action="proxy.delete")
        if error is not None:
            return error
        assert body is not None
        proxy_id = body.get("id")
        if not isinstance(proxy_id, str) or not proxy_id:
            return self._fail(ctx, 400, H2_INVALID, "Proxy id is required", action="proxy.delete")
        with self._lock:
            proxies = self._load_proxies(ctx)
            index = next((i for i, item in enumerate(proxies) if item.get("id") == proxy_id), None)
            if index is None:
                return self._fail(ctx, 404, H2_NOT_FOUND, "Proxy not found", action="proxy.delete")
            removed = proxies.pop(index)
            try:
                ctx.data.set(["sys", "frp", "proxies"], proxies)
            except Exception as exc:  # noqa: BLE001 - storage boundary
                return self._fail(
                    ctx,
                    500,
                    H2_RUNTIME,
                    f"failed to store FRP proxies: {type(exc).__name__}",
                    action="proxy.delete",
                )
            result = self._apply_locked(ctx)
            payload = self._config_payload_locked(ctx)
            status = self._status_locked(ctx)
        return self._json(
            {
                **payload,
                "deleted": removed.get("id"),
                "applied": bool(result.get("applied")),
                "applyError": result.get("error"),
                "status": status,
            }
        )

    def start(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/start：启动 FRP 客户端（未配置 409 H2-7113）。Start the client."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="start", mutate=True)
        if denied is not None:
            return denied
        with self._lock:
            server = self._load_server(ctx)
            if not server:
                return self._fail(
                    ctx, 409, H2_NOT_CONFIGURED, "FRP server is not configured", action="start"
                )
            if self._runner is not None and self._runner.is_alive():
                status = self._status_locked(ctx)
                return self._json({"applied": True, "alreadyRunning": True, "status": status})
            result = self._apply_locked(ctx)
            if not result.get("applied"):
                return self._fail(
                    ctx,
                    409,
                    H2_RUNTIME,
                    str(result.get("error") or "failed to start FRP client"),
                    action="start",
                )
            status = self._status_locked(ctx)
        return self._json({"applied": True, "alreadyRunning": False, "status": status})

    def stop(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/stop：停止 FRP 客户端（幂等）。Stop the client (idempotent)."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="stop", mutate=True)
        if denied is not None:
            return denied
        with self._lock:
            stopped, error = self._stop_locked()
            if not stopped:
                self._state = "FAILED"
                self._last_error = error or "FRP client stop failed"
                self._publish_temp_locked(ctx)
                self._sync(ctx)
                return self._fail(ctx, 409, H2_RUNTIME, self._last_error, action="stop")
            self._runner = None
            self._state = "DISABLED"
            self._last_error = None
            self._publish_temp_locked(ctx)
            self._sync(ctx)
            status = self._status_locked(ctx)
            try:
                ctx.log.info("frp client stopped")
            except Exception:  # noqa: BLE001
                pass
        return self._json({"applied": True, "status": status})

    def reload(self, ctx: Any, request: Any) -> Response:
        """# POST /api/frp/reload：按 DB 配置停止并重启（未配置 409 H2-7113）。Reload."""
        self._attach(ctx)
        denied = self._require_system(ctx, request, action="reload", mutate=True)
        if denied is not None:
            return denied
        with self._lock:
            server = self._load_server(ctx)
            if not server:
                return self._fail(
                    ctx, 409, H2_NOT_CONFIGURED, "FRP server is not configured", action="reload"
                )
            result = self._apply_locked(ctx)
            if not result.get("applied"):
                return self._fail(
                    ctx,
                    409,
                    H2_RUNTIME,
                    str(result.get("error") or "failed to reload FRP client"),
                    action="reload",
                )
            status = self._status_locked(ctx)
            try:
                ctx.log.info("frp client reloaded", generation=self._generation)
            except Exception:  # noqa: BLE001
                pass
        return self._json({"applied": True, "status": status})
