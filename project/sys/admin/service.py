"""
# 系统后台服务 / System admin service

AdminService 零参构造，经 ctx.module.load("sys/admin/service", class_name="AdminService",
singleton=True) 单例加载；承载全部后台逻辑：会话校验、状态/总览/项目/日志/错误查询、控制文件
重载（等待响应与最终状态）、修改密码。handler 只负责路由方法校验并转发到这里的同名方法。
AdminService is zero-arg constructible and loaded as a singleton via ctx.module.load(...); it holds
all admin logic: session checks, state/overview/projects/logs/errors queries, control-file reload
(waiting for response and final state) and password change. Handlers only enforce routing methods
and forward to the like-named methods here.

重载机制 / Reload mechanism:
- 单项目：原子写 run/control/sys-<uuid>.json（{"id","action":"reload","project","created_at"}），
  等待 init 写 run/control/responses/<id>.json 并删除请求文件；再等待项目进入重载后的终态。
- all：因为 init 处理 project=all 会同时重载 sys 自身（当前进程会在请求中途被停止，响应无法送达），
  这里对除 sys 外的每个项目各发一个控制请求（同样经 init 控制队列），聚合 results 后先返回响应，
  再延迟提交 sys 自身的重载请求；响应中 sys 项标记 restarting=true。会话存于 Manager temp，
  因此后台自重启后仍保持登录。
- Single project: atomically writes run/control/sys-<uuid>.json, waits for init's response file and
  then for the post-reload final state. "all": because init's project=all reload also restarts sys
  itself (the current admin process would be stopped mid-request and could never receive the
  response), one control request per non-sys project is sent instead, results are aggregated, the
  response is returned, and the sys self-reload request is submitted shortly afterwards; the sys
  entry is marked restarting=true. Sessions live in Manager temp and survive the self-restart.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) AUTH_REF (str): # 认证模块引用 sys/admin/auth。Auth module ref.
(variable) CONTROL_TIMEOUT (float): # 控制请求默认等待秒数 20。Default control timeout seconds.
(variable) LOG_LIMIT_MAX (int): # 日志条数上限 500。Hard log limit upper bound.
```

## Classes
```
class AdminService: # 系统后台服务（认证后的全部 API 逻辑）。System admin service.
```
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from h2code.error import H2Error
from h2code.server import Response

AUTH_REF = "sys/admin/auth"
CONTROL_TIMEOUT = 20.0
CONTROL_POLL = 0.05
SELF_RELOAD_DELAY = 0.25
LOG_LIMIT = 100
LOG_LIMIT_MAX = 500
ERROR_LIMIT = 100
PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_TERMINAL_STATES = frozenset({"RUNNING", "FAILED", "DISABLED", "STOPPED"})
_STATE_KEYS: tuple[str, ...] = (
    "running",
    "starting",
    "stopping",
    "restarting",
    "failed",
    "disabled",
    "stopped",
    "unknown",
)


def _is_int(value: Any) -> bool:
    """# 是否为非布尔整数（内部）。Whether value is a non-bool integer (internal)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _as_int(value: Any, default: int = 0) -> int:
    """# 安全转整数（内部）。Convert to int safely (internal)."""
    return value if _is_int(value) else default


def _read_json(path: Path) -> Any:
    """# 读取 JSON 文件（内部；失败返回 None）。Read a JSON file (None on failure, internal)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return raw


def _remove_quietly(path: Path) -> None:
    """# 删除文件（忽略缺失；内部）。Remove a file, ignoring absence (internal)."""
    try:
        path.unlink()
    except OSError:
        pass


def _setting_int(ctx: Any, key: str, default: int, *, low: int, high: int) -> int:
    """# 读取整型项目设置并夹取范围（内部）。Read an int project setting, clamped (internal)."""
    settings = getattr(ctx, "settings", None)
    raw = settings.get(key, default) if isinstance(settings, dict) else default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raw = default
    return max(low, min(int(raw), high))


def _control_timeout(ctx: Any) -> float:
    """# 控制请求等待秒数（内部）。Control-request timeout seconds (internal)."""
    return float(_setting_int(ctx, "control_timeout_seconds", int(CONTROL_TIMEOUT), low=1, high=30))


def _log_limit_max(ctx: Any) -> int:
    """# 日志条数上限（内部，硬上限 500）。Log limit cap (internal, hard max 500)."""
    return _setting_int(ctx, "log_limit_max", LOG_LIMIT_MAX, low=1, high=LOG_LIMIT_MAX)


def _log_limit_default(ctx: Any) -> int:
    """# 默认日志条数（内部）。Default log limit (internal)."""
    return _setting_int(ctx, "log_limit_default", LOG_LIMIT, low=1, high=_log_limit_max(ctx))


def _error_limit(ctx: Any) -> int:
    """# 错误列表条数（内部，硬上限 100）。Error-list limit (internal, hard max 100)."""
    return _setting_int(ctx, "error_limit", ERROR_LIMIT, low=1, high=ERROR_LIMIT)


def _read_runtime(ctx: Any) -> dict[str, Any]:
    """# 读取 run/status.json（内部）。Read run/status.json (internal)."""
    raw = _read_json(Path(ctx.root) / "run" / "status.json")
    return raw if isinstance(raw, dict) else {}


def _runtime_summary(raw: dict[str, Any]) -> dict[str, Any]:
    """# 运行时概要（内部）。Runtime summary (internal)."""
    return {
        "phase": str(raw.get("phase") or "UNKNOWN"),
        "instance_id": raw.get("instance_id"),
        "pid": raw.get("pid") if _is_int(raw.get("pid")) else None,
        "started_at": raw.get("started_at"),
        "updated_at": raw.get("updated_at"),
        "status_available": bool(raw),
    }


def _project_entries(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """# 整理项目概览列表（内部）。Build the project summary list (internal)."""
    projects = raw.get("projects")
    if not isinstance(projects, dict):
        return []
    entries: list[dict[str, Any]] = []
    for project_id in sorted(projects):
        item = projects[project_id]
        if not isinstance(project_id, str) or not isinstance(item, dict):
            continue
        servers = item.get("servers")
        entry = item.get("entry")
        entries.append(
            {
                "id": project_id,
                "state": str(item.get("state", "UNKNOWN")),
                "pid": item.get("pid") if _is_int(item.get("pid")) else None,
                "restarts": _as_int(item.get("restarts")),
                "crashes": _as_int(item.get("crashes")),
                "desired": bool(item.get("desired", False)),
                "entry": entry if isinstance(entry, dict) else None,
                "servers": (
                    [server for server in servers if isinstance(server, dict)]
                    if isinstance(servers, list)
                    else []
                ),
                "started_at": item.get("started_at"),
                "updated_at": item.get("updated_at"),
                "exit_code": item.get("exit_code") if _is_int(item.get("exit_code")) else None,
                "error": item.get("error") if isinstance(item.get("error"), dict) else None,
            }
        )
    return entries


def _state_counts(projects: list[dict[str, Any]]) -> dict[str, int]:
    """# 按状态统计项目数量（内部）。Count projects by state (internal)."""
    counts: dict[str, int] = {"projects": len(projects)}
    for key in _STATE_KEYS:
        counts[key] = 0
    for item in projects:
        state = str(item.get("state", "UNKNOWN")).lower()
        key = state if state in counts and state != "projects" else "unknown"
        counts[key] += 1
    return counts


def _project_item(ctx: Any, project: str) -> dict[str, Any] | None:
    """# 读取项目当前状态项（内部）。Read one project's status item (internal)."""
    projects = _read_runtime(ctx).get("projects")
    if not isinstance(projects, dict):
        return None
    item = projects.get(project)
    return item if isinstance(item, dict) else None


def _project_pid(ctx: Any, project: str) -> int | None:
    """# 读取项目当前 PID（内部）。Read one project's current PID (internal)."""
    item = _project_item(ctx, project)
    pid = item.get("pid") if item is not None else None
    return pid if _is_int(pid) else None


def _project_state(ctx: Any, project: str) -> str | None:
    """# 读取项目当前状态名（内部）。Read one project's current state name (internal)."""
    item = _project_item(ctx, project)
    state = item.get("state") if item is not None else None
    return str(state) if state else None


def _cookie_value(request: Any, name: str) -> str | None:
    """# 读取请求 Cookie 值（内部）。Read a cookie value from the request (internal)."""
    cookies = getattr(request, "cookies", None)
    if not isinstance(cookies, dict):
        return None
    value = cookies.get(name)
    return value if isinstance(value, str) and value else None


def _json_object(request: Any) -> dict[str, Any]:
    """# 解析 JSON 对象请求体（内部；非法/H2-7003）。Parse a JSON object body (H2-7003 on error)."""
    body = request.json()
    if not isinstance(body, dict):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "JSON body must be an object"}
        )
    return body


def _parse_limit(raw: Any, *, default: int, maximum: int) -> int:
    """# 解析并夹取日志条数（1..maximum；内部）。Parse/clamp the log limit (internal)."""
    if raw is None or raw == "":
        return default
    if not isinstance(raw, str):
        raise H2Error("H2-7003", "Invalid limit", context={"field": "limit"})
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise H2Error("H2-7003", "Invalid limit", context={"field": "limit"}) from exc
    return max(1, min(value, maximum))


def _parse_level(raw: Any) -> str | None:
    """# 解析日志级别过滤（内部）。Parse the log-level filter (internal)."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise H2Error("H2-7003", "Invalid log level", context={"field": "level"})
    text = raw.strip().upper()
    if text in {"", "ALL"}:
        return None
    if text not in LOG_LEVELS:
        raise H2Error("H2-7003", "Invalid log level", context={"field": "level"})
    return text


def _parse_project(raw: Any) -> str | None:
    """# 解析项目过滤（内部）。Parse the project filter (internal)."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise H2Error("H2-7003", "Invalid project filter", context={"field": "project"})
    text = raw.strip()
    if text in {"", "all", "ALL"}:
        return None
    if len(text) > 64 or text in {".", ".."} or not PROJECT_NAME_RE.fullmatch(text):
        raise H2Error("H2-7003", "Invalid project filter", context={"field": "project"})
    return text


def _valid_project_target(project: str) -> bool:
    """# 校验重载目标项目 ID 形状（内部）。Validate a reload target id (internal)."""
    return (
        bool(project)
        and len(project) <= 64
        and project not in {".", ".."}
        and bool(PROJECT_NAME_RE.fullmatch(project))
    )


def _control_request(project: str, created_at: float) -> tuple[str, dict[str, Any]]:
    """# 构造控制请求体（内部）。Build a control request payload (internal)."""
    request_id = f"sys-{uuid.uuid4().hex}"
    body = {"id": request_id, "action": "reload", "project": project, "created_at": created_at}
    return request_id, body


def _apply_final_state(payload: dict[str, Any], final: dict[str, Any] | None) -> dict[str, Any]:
    """# 用最终项目快照更新控制响应（内部）。Apply a final snapshot to a control response."""
    if not isinstance(final, dict):
        return payload
    state = str(final.get("state", payload.get("state", "UNKNOWN")))
    payload["state"] = state
    error = final.get("error")
    payload["error"] = error if isinstance(error, dict) else None
    if state == "FAILED":
        payload["ok"] = False
        if isinstance(error, dict):
            payload["code"] = str(error.get("code") or "H2-4002")
            payload["message"] = str(error.get("message") or "Project start failed")
        else:
            payload["code"] = "H2-4002"
            payload["message"] = "Project start failed"
    else:
        payload.pop("code", None)
        payload.pop("message", None)
    return payload


class AdminService:
    """
    # 系统后台服务 / System admin service

    零参构造，可经 ctx.module.load 单例加载；所有方法显式接收 ctx 与 request，不持有项目上下文。
    修改 backend 文件后，下一次请求按内容指纹重新加载新实例（handler 每次按 ref 加载）。
    Zero-arg constructible for singleton loading through ctx.module.load; every method takes ctx
    and request explicitly and holds no project context. After editing backend files, the next
    request loads a new instance by content fingerprint (handlers resolve the ref each request).

    ## Examples
    ```
    service = ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)
    return service.state(ctx, request)
    ```
    """

    def __init__(self) -> None:
        """# 构造服务对象：仅初始化锁与后台任务集合。Construct: lock and background task set."""
        self._reload_lock: asyncio.Lock | None = None
        self._tasks: set[asyncio.Task[Any]] = set()

    # -- infrastructure -------------------------------------------------

    def _auth(self, ctx: Any) -> Any:
        """# 加载认证模块（内部；按指纹热加载）。Load the auth module by ref (internal)."""
        return ctx.module.load_module(AUTH_REF)

    def _lock(self) -> asyncio.Lock:
        """# 惰性构造重载串行锁（内部）。Lazily build the reload serialization lock (internal)."""
        if self._reload_lock is None:
            self._reload_lock = asyncio.Lock()
        return self._reload_lock

    def _json(self, payload: dict[str, Any]) -> Response:
        """# 构造不缓存的 JSON 响应（内部）。Build a non-cacheable JSON response (internal)."""
        return Response.json(payload, headers={"cache-control": "no-store"})

    def _with_session(self, auth: Any, payload: dict[str, Any], token: str) -> Response:
        """# 构造带会话 Cookie 的响应（内部）。Build a response with the session cookie (internal)."""
        response = self._json(payload)
        response.set_cookie(
            auth.COOKIE_NAME,
            token,
            max_age=auth.SESSION_TTL,
            path="/",
            http_only=True,
            same_site="Lax",
            secure=False,
        )
        return response

    def _require_user(self, ctx: Any, request: Any) -> tuple[str, str]:
        """# 校验会话并要求登录（内部；401 H2-7102/H2-7105）。Require an authenticated session."""
        auth = self._auth(ctx)
        token = _cookie_value(request, auth.COOKIE_NAME)
        if not token:
            raise H2Error(
                "H2-7102",
                "Authentication required",
                context={"reason": "no session cookie", "cookie": auth.COOKIE_NAME},
            )
        user, reason = auth.session_state(ctx, token)
        if user is None:
            if reason == "expired":
                raise H2Error(
                    "H2-7105",
                    "Session expired",
                    context={"reason": "session expired", "session_reason": "expired"},
                )
            raise H2Error(
                "H2-7102",
                "Authentication required",
                context={
                    "reason": "session missing (signed out or runtime restarted)",
                    "session_reason": str(reason),
                },
            )
        return user, token

    def _actor(self, ctx: Any, request: Any) -> tuple[str, str, dict[str, Any]]:
        """# 认证并读取当前用户公开资料（内部）。Authenticate and load the actor profile (internal)."""
        user, token = self._require_user(ctx, request)
        auth = self._auth(ctx)
        profile = auth.get_user(ctx, user)
        if not isinstance(profile, dict):
            raise H2Error(
                "H2-7102",
                "Authentication required",
                context={"reason": "user profile missing", "user": user},
            )
        return user, token, profile

    def _fail(self, ctx: Any, status: int, code: str, message: str) -> Response:
        """# 构造业务错误响应（项目级 403/404/409；内部）。Build a project-level error response."""
        try:
            ctx.log.warning("admin request failed", code=code, message=message, status=status)
        except Exception:  # noqa: BLE001 - logging must not mask the response
            pass
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers={"cache-control": "no-store"},
        )

    def _operator(
        self, ctx: Any, request: Any
    ) -> tuple[tuple[str, str, dict[str, Any]] | None, Response | None]:
        """# 要求 system/admin 角色（内部）。Require a system/admin operator (internal)."""
        actor = self._actor(ctx, request)
        if actor[2].get("role") not in ("system", "admin"):
            return None, self._fail(
                ctx, 403, "H2-7108", "Permission denied: system or admin role required"
            )
        return actor, None

    def _redirect_after_login(self, ctx: Any, request: Any, role: str, next_raw: Any) -> str:
        """# 登录后的安全跳转：目标无权限则去落地页（内部）。Safe post-login redirect."""
        access = ctx.module.load_module("sys/admin/access")
        frame = ctx.module.load_module("sys/admin/frame")
        target = frame.safe_next(next_raw, request, default="/")
        if (target == "/" or target.startswith("/")) and not access.can_access_path(
            ctx, target, role
        ):
            target = access.landing_path(ctx, request, role)
        return target

    def _recent_errors(self, ctx: Any) -> list[dict[str, Any]]:
        """# 合并 ERROR/CRITICAL 最近记录（内部）。Merge recent ERROR/CRITICAL rows (internal)."""
        obs = ctx.module.load_module("sys/admin/observability")
        return obs.recent_errors(ctx, limit=_error_limit(ctx))

    def _enrich_projects(
        self, ctx: Any, raw: dict[str, Any], projects: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """# 给项目条目补充累计重启与按项目错误计数（内部）。Attach observed restarts and errors."""
        obs = ctx.module.load_module("sys/admin/observability")
        observed = obs.observe_restarts(ctx, raw)
        errors = self._recent_errors(ctx)
        summary = obs.error_summary(errors)
        for entry in projects:
            project_id = entry.get("id")
            observed_entry = observed.get(project_id) if isinstance(project_id, str) else None
            if isinstance(observed_entry, dict) and isinstance(observed_entry.get("restarts"), int):
                entry["restarts"] = observed_entry["restarts"]
            error_entry = summary.get(project_id) if isinstance(project_id, str) else None
            entry["errors"] = (
                int(error_entry.get("count") or 0) if isinstance(error_entry, dict) else 0
            )
            entry["last_error"] = error_entry.get("last") if isinstance(error_entry, dict) else None
        return errors

    # -- endpoints ------------------------------------------------------

    def state(self, ctx: Any, request: Any) -> Response:
        """
        # GET /api/state：公开会话状态 / Public session state

        返回 {ok, needsSetup, authenticated, user?}；携带无效/过期 Cookie 时清除之。
        Returns {ok, needsSetup, authenticated, user?}; invalid/expired cookies are cleared.
        """
        auth = self._auth(ctx)
        token = _cookie_value(request, auth.COOKIE_NAME)
        user: str | None = None
        if token:
            user, _reason = auth.session_state(ctx, token)
        profile = auth.get_user(ctx, user) if user is not None else None
        if user is not None and profile is None:
            user = None
        payload: dict[str, Any] = {
            "ok": True,
            "needsSetup": auth.needs_setup(ctx),
            "authenticated": user is not None,
            "defaultLogin": bool(auth.default_login_active(ctx)),
        }
        if user is not None and profile is not None:
            payload["user"] = user
            payload["role"] = profile["role"]
            payload["profile"] = profile
        response = self._json(payload)
        if token and user is None:
            response.set_cookie(
                auth.COOKIE_NAME, "", max_age=0, path="/", http_only=True, same_site="Lax"
            )
        return response

    def setup(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/setup：首次初始化 / First-run setup

        仅在无用户时可用（否则 H2-7103）；成功创建管理员并自动登录（下发 h2sid Cookie）。
        Only available while no users exist (else H2-7103); creates the admin and signs in (h2sid).
        """
        auth = self._auth(ctx)
        auth.ensure_default_admin(ctx)
        return self._fail(
            ctx,
            409,
            "H2-7103",
            "Setup already completed; default admin is admin / admin",
        )

    def login(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/login：登录 / Sign in

        校验失败统一 H2-7101（不区分用户不存在/密码错误）；成功创建会话并下发 Cookie。
        Uniform H2-7101 on failure; creates a session and sets the cookie on success.
        """
        auth = self._auth(ctx)
        body = _json_object(request)
        username_raw = body.get("username")
        password_raw = body.get("password")
        if not isinstance(username_raw, str) or not isinstance(password_raw, str):
            raise H2Error(
                "H2-7003",
                "Invalid HTTP request",
                context={"reason": "username and password must be strings"},
            )
        guard = ctx.module.load_module("sys/admin/login_guard")
        client_ip = guard.client_ip(request)
        ident = str(username_raw).strip().lower()
        wait = guard.blocked_for(ctx, client_ip, ident)
        if wait > 0:
            ctx.log.warning(
                "admin login throttled",
                username=username_raw.strip()[:64],
                client=client_ip,
                retry_after=wait,
            )
            guard.audit(
                ctx,
                "login_blocked",
                user=username_raw.strip()[:64],
                client=client_ip,
                retry_after=wait,
            )
            return guard.blocked_response(wait)
        username = auth.authenticate(ctx, username_raw, password_raw)
        if username is None:
            lock = guard.record_failure(ctx, client_ip, ident)
            ctx.log.warning(
                "admin login failed", username=username_raw.strip()[:64], client=client_ip
            )
            guard.audit(
                ctx,
                "login_failed",
                user=username_raw.strip()[:64],
                client=client_ip,
                locked=bool(lock),
            )
            if lock:
                ctx.log.warning(
                    "admin login locked",
                    username=username_raw.strip()[:64],
                    client=client_ip,
                    scope=lock.get("scope"),
                    retry_after=lock.get("retry_after"),
                )
                guard.audit(
                    ctx,
                    "login_locked",
                    user=username_raw.strip()[:64],
                    client=client_ip,
                    scope=lock.get("scope"),
                    retry_after=lock.get("retry_after"),
                )
            raise H2Error("H2-7101", "Invalid credentials", context={"client": client_ip})
        guard.record_success(ctx, client_ip, ident)
        profile = auth.get_user(ctx, username) or {}
        role = str(profile.get("role") or "user")
        redirect = self._redirect_after_login(ctx, request, role, body.get("next"))
        token = auth.create_session(ctx, username)
        ctx.log.info("admin login", user=username, role=role, client=client_ip)
        guard.audit(ctx, "login_succeeded", user=username, role=role, client=client_ip)
        return self._with_session(
            auth,
            {
                "ok": True,
                "user": username,
                "authenticated": True,
                "role": role,
                "profile": profile,
                "redirect": redirect,
            },
            token,
        )

    def logout(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/logout：退出登录 / Sign out

        幂等：删除当前会话（若有）并清除 Cookie；未登录也返回成功。
        Idempotent: deletes the current session (if any) and clears the cookie; succeeds even when
        signed out.
        """
        auth = self._auth(ctx)
        token = _cookie_value(request, auth.COOKIE_NAME)
        if token:
            user, _reason = auth.session_state(ctx, token)
            auth.delete_session(ctx, token)
            if user is not None:
                ctx.log.info("admin logout", user=user)
        response = self._json({"ok": True, "authenticated": False})
        response.set_cookie(
            auth.COOKIE_NAME, "", max_age=0, path="/", http_only=True, same_site="Lax"
        )
        return response

    def me(self, ctx: Any, request: Any) -> Response:
        """# GET /api/me：当前用户（需认证）。Current user (auth required)."""
        user, _token, profile = self._actor(ctx, request)
        return self._json({"ok": True, "user": user, **profile})

    def overview(self, ctx: Any, request: Any) -> Response:
        """
        # GET /api/overview：运行时与项目概况（需认证） / Runtime overview (auth required)

        返回 {ok, runtime:{phase, instance_id, pid, started_at, updated_at, status_available},
        projects:[...], counts:{projects, running, ..., errors}}；errors 为最近错误条数。
        Returns runtime summary, sanitized project snapshots and counts; counts.errors is the
        number of recent ERROR/CRITICAL rows.
        """
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        _user, _token, _profile = actor
        raw = _read_runtime(ctx)
        projects = _project_entries(raw)
        counts = _state_counts(projects)
        errors = self._enrich_projects(ctx, raw, projects)
        counts["errors"] = len(errors)
        return self._json(
            {
                "ok": True,
                "runtime": _runtime_summary(raw),
                "projects": projects,
                "counts": counts,
            }
        )

    def projects(self, ctx: Any, request: Any) -> Response:
        """# GET /api/projects：项目列表（需认证）。Project list (auth required)."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        _user, _token, _profile = actor
        raw = _read_runtime(ctx)
        projects = _project_entries(raw)
        self._enrich_projects(ctx, raw, projects)
        return self._json(
            {
                "ok": True,
                "phase": str(raw.get("phase") or "UNKNOWN"),
                "projects": projects,
                "counts": _state_counts(projects),
            }
        )

    def logs(self, ctx: Any, request: Any) -> Response:
        """
        # GET /api/logs：日志查询（需认证） / Log query (auth required)

        查询参数 limit（夹取 1..500，默认 100）、level（DEBUG..CRITICAL）、project（项目 ID）；
        优先读 temp 最近日志环（所有级别，默认 300/150 裁剪），无匹配时回退 SQLite 已落库日志（debug 关闭时
        仅 WARNING/ERROR/CRITICAL）；按时间倒序。非法参数 H2-7003。
        Query params: limit (clamped 1..500, default 100), level, project; prefers the recent temp
        log ring (all levels) and falls back to persisted SQLite rows; newest first. Invalid params
        -> H2-7003.
        """
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        _user, _token, _profile = actor
        query = getattr(request, "query", None)
        query = query if isinstance(query, dict) else {}
        limit = _parse_limit(
            query.get("limit"), default=_log_limit_default(ctx), maximum=_log_limit_max(ctx)
        )
        level = _parse_level(query.get("level"))
        project = _parse_project(query.get("project"))
        rows = ctx.data.read_recent_logs(
            limit=limit, level=level, project=project, newest_first=True
        )
        if not rows:
            rows = ctx.data.read_logs(limit=limit, level=level, project=project, newest_first=True)
        return self._json(
            {
                "ok": True,
                "logs": rows,
                "count": len(rows),
                "limit": limit,
                "filters": {"level": level, "project": project},
            }
        )

    def errors(self, ctx: Any, request: Any) -> Response:
        """# GET /api/errors：最近 ERROR/CRITICAL（需认证，最多 100 条）。Recent errors (auth)."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        _user, _token, _profile = actor
        rows = self._recent_errors(ctx)
        return self._json({"ok": True, "errors": rows, "count": len(rows)})

    async def system_control(self, ctx: Any, request: Any) -> Response:
        """# GET/POST /api/system/control：运行期 debug 与系统级开机守护。Runtime debug and boot service."""
        _actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        control = ctx.module.load_module("sys/admin/autostart")
        debug = bool(ctx.temp.get(["sys", "debug"], False))
        if request.method in {"GET", "HEAD"}:
            service = await asyncio.to_thread(control.status, ctx.root)
            return self._json({"ok": True, "debug": debug, "service": service})
        if request.method != "POST":
            raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
        try:
            body = request.json()
        except Exception:  # noqa: BLE001 - malformed JSON is a client error
            return self._fail(ctx, 400, "H2-7003", "请求体不是合法 JSON")
        if not isinstance(body, dict):
            return self._fail(ctx, 400, "H2-7003", "请求体必须是 JSON 对象")
        action = str(body.get("action") or "")
        message = ""
        if action == "set_debug":
            enabled = body.get("enabled")
            if not isinstance(enabled, bool):
                return self._fail(ctx, 400, "H2-7003", "enabled 必须是布尔值")
            ctx.temp.set(["sys", "debug"], enabled)
            debug = enabled
            message = "调试模式已开启" if enabled else "调试模式已关闭"
            service = await asyncio.to_thread(control.status, ctx.root)
        elif action in {"install_service", "uninstall_service"}:
            try:
                if action == "install_service":
                    service = await asyncio.to_thread(control.install, ctx.root)
                else:
                    service = await asyncio.to_thread(control.uninstall, ctx.root)
            except control.ServiceError as exc:
                return self._fail(ctx, 400, "H2-7003", str(exc)[:500])
            if not isinstance(service, dict):
                service = await asyncio.to_thread(control.status, ctx.root)
            message = str(service.pop("message", "") or "")
            debug = bool(ctx.temp.get(["sys", "debug"], False))
        else:
            return self._fail(ctx, 400, "H2-7003", "未知的系统控制动作")
        try:
            ctx.log.info(
                "system control",
                action=action,
                debug=debug,
                service_installed=bool(service.get("installed")),
            )
        except Exception:  # noqa: BLE001 - logging must never mask control result
            pass
        return self._json(
            {"ok": True, "debug": debug, "service": service, "message": message}
        )

    async def reload(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/projects/reload：重载项目（需认证） / Reload projects (auth required)

        请求体 {"project": "<id>" | "all"}；非法字段/形状 H2-7107。控制请求超时或无法提交 H2-7106
        （HTTP 504）。单项目返回控制响应并等待重载后终态；all 见模块文档（fan-out + 响应后自重启）。
        Body {"project": "<id>" | "all"}; invalid fields/shape -> H2-7107, control timeout/submit
        failure -> H2-7106 (504). Single project returns the control response enriched with the
        final state; "all" is described in the module docstring (fan-out + post-response
        self-restart).
        """
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        user, _token, _profile = actor
        body = _json_object(request)
        raw_project = body.get("project")
        if not isinstance(raw_project, str):
            raise H2Error("H2-7107", "Invalid control request", context={"field": "project"})
        project = raw_project.strip()
        if project == "*":
            project = "all"
        if project != "all" and not _valid_project_target(project):
            raise H2Error("H2-7107", "Invalid control request", context={"field": "project"})
        async with self._lock():
            if project == "all":
                payload = await self._reload_all(ctx, user)
            else:
                payload = await self._reload_one(ctx, project, user)
        return self._json(payload)

    def change_password(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/account/password：修改密码（需认证） / Change password (auth required)

        请求体 {"old","new"}；旧密码错误 H2-7101，新密码策略 H2-7104；成功后撤销该用户其它会话、
        轮换当前会话并下发新 Cookie（旧 Cookie 失效）。返回 {ok, user, sessions_revoked}。
        Body {"old","new"}; wrong old password -> H2-7101, new policy -> H2-7104; revokes other
        sessions of the user, rotates the current session and sets a new cookie (old cookie becomes
        invalid). Returns {ok, user, sessions_revoked}.
        """
        user, token = self._require_user(ctx, request)
        auth = self._auth(ctx)
        body = _json_object(request)
        old_password = body.get("old")
        new_password = body.get("new")
        if not isinstance(old_password, str) or not isinstance(new_password, str):
            raise H2Error(
                "H2-7003",
                "Invalid HTTP request",
                context={"reason": "old and new passwords must be strings"},
            )
        try:
            new_token, revoked = auth.change_password(ctx, user, old_password, new_password, token)
        except H2Error as exc:
            if exc.code == "H2-7101":
                ctx.log.warning("password change failed", user=user, reason="invalid old password")
            raise
        profile = auth.get_user(ctx, user) or {}
        ctx.log.info("password changed", user=user, sessions_revoked=revoked)
        return self._with_session(
            auth,
            {
                "ok": True,
                "user": user,
                "profile": profile,
                "sessions_revoked": revoked,
            },
            new_token,
        )

    # -- user management -------------------------------------------------

    def profile_update(self, ctx: Any, request: Any) -> Response:
        """# POST /api/account/profile：更新自己的邮箱/手机号（需认证）。Update own email/phone."""
        user, _token, profile = self._actor(ctx, request)
        auth = self._auth(ctx)
        body = _json_object(request)
        email = body.get("email", profile.get("email", ""))
        phone = body.get("phone", profile.get("phone", ""))
        updated = auth.update_profile(ctx, user, email, phone)
        ctx.log.info("profile updated", user=user)
        return self._json({"ok": True, "user": user, **updated})

    def users_list(self, ctx: Any, request: Any) -> Response:
        """# GET /api/users：用户列表（需 system/admin）。User list (system/admin only)."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        auth = self._auth(ctx)
        user, _token, profile = actor
        return self._json(
            {
                "ok": True,
                "users": auth.list_users(ctx),
                "actor": profile,
                "assignable_roles": list(auth.assignable_roles(profile["role"], user)),
                "roles": [{"name": name, "label": auth.ROLE_LABELS[name]} for name in auth.ROLES],
            }
        )

    def user_add(self, ctx: Any, request: Any) -> Response:
        """# POST /api/users/add：添加用户（system 任意角色；admin 仅 developer/user）。Add a user."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        auth = self._auth(ctx)
        actor_name, _token, profile = actor
        body = _json_object(request)
        role = auth.validate_role(body.get("role"))
        if role not in auth.assignable_roles(profile["role"], actor_name):
            return self._fail(ctx, 403, "H2-7108", "Permission denied: role cannot be assigned")
        username = auth.validate_username(body.get("username"))
        if auth.get_user(ctx, username) is not None:
            return self._fail(ctx, 409, "H2-7109", "User already exists")
        created = auth.create_user(
            ctx,
            username,
            body.get("password"),
            role,
            body.get("email"),
            body.get("phone"),
        )
        ctx.log.info("user created", actor=actor_name, user=username, role=role)
        return self._json({"ok": True, "user": created})

    def user_delete(self, ctx: Any, request: Any) -> Response:
        """# POST /api/users/delete：删除用户（受角色/自身/最后 system 限制）。Delete a user."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        auth = self._auth(ctx)
        actor_name, _token, profile = actor
        body = _json_object(request)
        username = body.get("username")
        if not isinstance(username, str) or not username.strip():
            raise H2Error("H2-7003", "Invalid username", context={"field": "username"})
        username = username.strip()
        target = auth.get_user(ctx, username)
        if target is None:
            return self._fail(ctx, 404, "H2-7110", "User not found")
        if username == actor_name:
            return self._fail(ctx, 403, "H2-7108", "Cannot delete the current account")
        target_role = str(target.get("role") or "user")
        if profile["role"] == "admin" and target_role not in ("developer", "user"):
            return self._fail(
                ctx, 403, "H2-7108", "Permission denied: admin can only delete developer/user"
            )
        if target_role == "system":
            if username == auth.DEFAULT_ADMIN_USERNAME:
                return self._fail(
                    ctx, 403, "H2-7108", "The built-in admin account cannot be deleted"
                )
            if actor_name != auth.DEFAULT_ADMIN_USERNAME:
                return self._fail(
                    ctx, 403, "H2-7108", "Only the built-in admin can delete system users"
                )
        revoked = auth.delete_user(ctx, username)
        if revoked is None:
            return self._fail(ctx, 404, "H2-7110", "User not found")
        ctx.log.info("user deleted", actor=actor_name, user=username)
        return self._json({"ok": True, "deleted": username, "sessions_revoked": revoked})

    def user_password(self, ctx: Any, request: Any) -> Response:
        """# POST /api/users/password：重置他人密码（system 全部；admin 仅 dev/user）。Reset password."""
        actor, denied = self._operator(ctx, request)
        if denied is not None:
            return denied
        auth = self._auth(ctx)
        actor_name, _token, profile = actor
        body = _json_object(request)
        username = body.get("username")
        if not isinstance(username, str) or not username.strip():
            raise H2Error("H2-7003", "Invalid username", context={"field": "username"})
        username = username.strip()
        target = auth.get_user(ctx, username)
        if target is None:
            return self._fail(ctx, 404, "H2-7110", "User not found")
        if username == actor_name:
            return self._fail(
                ctx, 403, "H2-7108", "Use the own password form to change your password"
            )
        if target["role"] == "system":
            return self._fail(
                ctx,
                403,
                "H2-7108",
                "The built-in admin password can only be changed by admin itself",
            )
        if profile["role"] == "admin" and target["role"] not in ("developer", "user"):
            return self._fail(
                ctx, 403, "H2-7108", "Permission denied: admin can only reset developer/user"
            )
        revoked = auth.reset_password(ctx, username, body.get("new_password"))
        ctx.log.info("password reset by admin", actor=actor_name, user=username)
        return self._json(
            {"ok": True, "user": username, "sessions_revoked": revoked, "password_reset": True}
        )

    # -- reload control -------------------------------------------------

    def _write_control(self, ctx: Any, body: dict[str, Any]) -> tuple[Path, Path]:
        """# 原子写控制请求文件（内部）。Atomically write a control request file (internal)."""
        request_id = str(body["id"])
        project = str(body.get("project", ""))
        control_dir = Path(ctx.root) / "run" / "control"
        request_path = control_dir / f"{request_id}.json"
        response_path = control_dir / "responses" / f"{request_id}.json"
        try:
            control_dir.mkdir(parents=True, exist_ok=True)
            temp = control_dir / f".{request_id}.tmp-{os.getpid()}"
            temp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, request_path)
        except OSError as exc:
            raise H2Error(
                "H2-7106",
                "Control request failed",
                context={"project": project, "reason": "submit failed"},
            ) from exc
        return request_path, response_path

    async def _reload_one(self, ctx: Any, project: str, user: str) -> dict[str, Any]:
        """# 重载单个项目（内部）。Reload one project (internal)."""
        timeout = _control_timeout(ctx)
        submitted_at = time.time()
        old_pid = _project_pid(ctx, project)
        request_id, body = _control_request(project, submitted_at)
        if project == str(ctx.project_id):
            ctx.log.info(
                "reload requested",
                project=project,
                user=user,
                request_id=request_id,
                self_restart=True,
            )
            self._schedule_self_reload(ctx, project, body)
            return {
                "ok": True,
                "action": "reload",
                "project": project,
                "state": _project_state(ctx, project) or "RUNNING",
                "error": None,
                "restarting": True,
                "id": request_id,
            }
        request_path, response_path = self._write_control(ctx, body)
        ctx.log.info("reload requested", project=project, user=user, request_id=request_id)
        deadline = time.monotonic() + timeout
        payload = await self._await_response(project, request_path, response_path, deadline)
        ctx.log.info(
            "reload response received",
            project=project,
            ok=bool(payload.get("ok")),
            state=payload.get("state"),
        )
        if payload.get("ok") and str(payload.get("state", "")) not in _TERMINAL_STATES:
            final = await self._await_final_state(ctx, project, old_pid, submitted_at, deadline)
            payload = _apply_final_state(payload, final)
        ctx.log.info(
            "reload finished",
            project=project,
            ok=bool(payload.get("ok")),
            state=payload.get("state"),
        )
        return payload

    async def _reload_all(self, ctx: Any, user: str) -> dict[str, Any]:
        """# 重载全部项目（内部；自身在响应后重载）。Reload all projects (internal)."""
        timeout = _control_timeout(ctx)
        submitted_at = time.time()
        raw = _read_runtime(ctx)
        projects = raw.get("projects")
        if not isinstance(projects, dict) or not projects:
            raise H2Error(
                "H2-7106",
                "Control request failed",
                context={"project": "all", "reason": "runtime status unavailable"},
            )
        all_ids = sorted(project_id for project_id in projects if isinstance(project_id, str))
        self_id = str(ctx.project_id)
        targets = [project_id for project_id in all_ids if project_id != self_id]
        old_pids = {project_id: _project_pid(ctx, project_id) for project_id in targets}
        requests: dict[str, tuple[Path, Path]] = {}
        for project_id in targets:
            _request_id, body = _control_request(project_id, submitted_at)
            requests[project_id] = self._write_control(ctx, body)
        ctx.log.info(
            "reload requested",
            project="all",
            user=user,
            targets=targets,
            self_restart=self_id in all_ids,
        )
        deadline = time.monotonic() + timeout
        pending = dict(requests)
        results: dict[str, Any] = {}
        while pending:
            for project_id in list(pending):
                _request_path, response_path = pending[project_id]
                if not response_path.is_file():
                    continue
                raw_response = _read_json(response_path)
                if isinstance(raw_response, dict):
                    _remove_quietly(response_path)
                    results[project_id] = raw_response
                    del pending[project_id]
            if not pending:
                break
            if time.monotonic() >= deadline:
                for _request_path, response_path in pending.values():
                    _remove_quietly(_request_path)
                    _remove_quietly(response_path)
                raise H2Error(
                    "H2-7106",
                    "Control request failed",
                    context={"project": "all", "reason": "timeout", "pending": sorted(pending)},
                )
            await asyncio.sleep(CONTROL_POLL)
        for project_id in targets:
            payload = results.get(project_id)
            if not isinstance(payload, dict):
                continue
            if payload.get("ok") and str(payload.get("state", "")) not in _TERMINAL_STATES:
                final = await self._await_final_state(
                    ctx, project_id, old_pids.get(project_id), submitted_at, deadline
                )
                results[project_id] = _apply_final_state(payload, final)
        self_present = self_id in all_ids
        if self_present:
            self_request_id, self_body = _control_request(self_id, time.time())
            results[self_id] = {
                "ok": True,
                "action": "reload",
                "project": self_id,
                "state": _project_state(ctx, self_id) or "RUNNING",
                "error": None,
                "restarting": True,
                "id": self_request_id,
            }
            self._schedule_self_reload(ctx, self_id, self_body)
        all_ok = bool(results) and all(
            isinstance(item, dict) and bool(item.get("ok")) for item in results.values()
        )
        ctx.log.info(
            "reload all finished",
            user=user,
            ok=all_ok,
            results=sorted(results),
            self_restart=self_present,
        )
        return {
            "ok": all_ok,
            "action": "reload",
            "project": "all",
            "results": results,
            "restarting": [self_id] if self_present else [],
        }

    def _schedule_self_reload(self, ctx: Any, project: str, body: dict[str, Any]) -> None:
        """# 响应后延迟提交自身重载请求（内部）。Submit the admin self-reload after responding."""
        request_id = str(body.get("id", ""))

        async def _submit() -> None:
            """# 延迟写控制请求（内部）。Write the self-reload control request after a delay."""
            await asyncio.sleep(SELF_RELOAD_DELAY)
            try:
                self._write_control(ctx, body)
                ctx.log.info("self reload submitted", project=project, request_id=request_id)
            except H2Error as exc:
                ctx.log.error("self reload submit failed", error=exc, project=project)

        task = asyncio.create_task(_submit())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _await_response(
        self,
        project: str,
        request_path: Path,
        response_path: Path,
        deadline: float,
    ) -> dict[str, Any]:
        """# 等待控制响应（内部；超时清理并抛 H2-7106）。Wait for a control response (internal)."""
        while True:
            if response_path.is_file():
                raw = _read_json(response_path)
                if isinstance(raw, dict):
                    _remove_quietly(response_path)
                    return raw
            if time.monotonic() >= deadline:
                _remove_quietly(request_path)
                _remove_quietly(response_path)
                raise H2Error(
                    "H2-7106",
                    "Control request failed",
                    context={"project": project, "reason": "timeout"},
                )
            await asyncio.sleep(CONTROL_POLL)

    async def _await_final_state(
        self,
        ctx: Any,
        project: str,
        old_pid: int | None,
        submitted_at: float,
        deadline: float,
    ) -> dict[str, Any] | None:
        """# 等待重载后的项目终态（内部）。Wait for the post-reload final state (internal)."""
        last: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            item = _project_item(ctx, project)
            if item is not None:
                state = str(item.get("state", ""))
                updated = item.get("updated_at")
                fresh = (
                    isinstance(updated, (int, float))
                    and not isinstance(updated, bool)
                    and float(updated) >= submitted_at
                )
                pid = item.get("pid")
                if fresh:
                    if state == "RUNNING" and _is_int(pid) and pid != old_pid:
                        return item
                    if state in {"FAILED", "DISABLED", "STOPPED"}:
                        return item
                    last = item
            await asyncio.sleep(CONTROL_POLL)
        return last
