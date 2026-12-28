"""
# 项目市场 API / Project market API

GET /api/project_market：仅 system 角色；实时拉取官网审批通过项目并合并本机状态（installed、
installed_version/local_version、can_install、blocked_reason、install_path、latest_version、
update_available、has_readme、readme_url），顶层含 update_count；已安装项目按语义化版本比较远端
version，仅提示更新，不自动覆盖安装。POST /api/project_market：仅 system + 同源 JSON；
{"action":"refresh"} 重新拉取列表，{"action":"install","id":"<目录条目 id>"} 下载 zip、校验
sha256 与压缩包结构后安装到 project/<project_id>/（自动安装 requirements.txt 依赖；不覆盖已有项目；
有新版本时仍返回 409）；{"action":"update","id":"<目录条目 id>"} 更新已安装项目：下载新版本、
校验 sha256、安装依赖、保留 data/.h2/models/logs 运行数据、备份旧版到 project/.backups/ 后替换代码
（失败回滚；运行中的项目需重启生效），
{"action":"readme","id":"<目录条目 id>"} 由服务端代理官网 GET {base}/projects/readme?id=<id>
（固定路径 + 编码 id、限制超时/体积、不跟随跳转，校验 ok/kind/id/html/markdown）；上游 404/无
README -> 404 H2-7111，其他上游错误/超时/格式异常 -> 502/504 H2-7106，不泄漏上游细节。未登录
401；非 system/跨源 403 H2-7108；参数错误 400 H2-7003；已安装/目录冲突 409 H2-7112；全部响应
cache-control: no-store。
GET /api/project_market: system only; live-fetches approved website projects and merges local state
(installed, installed_version/local_version, can_install, blocked_reason, install_path,
latest_version, update_available, has_readme, readme_url) plus top-level update_count; installed
projects are compared by semver for update reminders; updates are explicit via action=update.
POST /api/project_market: system only + same-origin JSON; {"action":"refresh"} re-fetches the list;
{"action":"install","id":"<catalog id>"} downloads the zip, verifies sha256/archive and installs
into project/<project_id>/ (never overwriting; a newer website version still returns 409);
{"action":"update","id":"<catalog id>"} updates an installed project (downloads/verifies, preserves
data/.h2/models/logs, backs up the old tree under project/.backups/, swaps atomically and rolls back
on failure; restart a running project to apply);
{"action":"readme","id":"<catalog id>"} proxies GET {base}/projects/readme?id=<id> server-side
(fixed path + encoded id, timeout/body limits, no redirects, validates ok/kind/id/html/markdown);
upstream 404/no README -> 404 H2-7111, other upstream errors/timeouts/malformed -> 502/504 H2-7106
without leaking upstream details. 401 unauthenticated; 403 H2-7108 non-system/cross-origin; 400
H2-7003 bad request; 409 H2-7112 already installed/destination conflict; every response
cache-control: no-store.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
from typing import Any

from h2code.error import H2Error
from h2code.server import Response

_SERVICE_REF = "sys/admin/project_market"
_ACCESS_REF = "sys/admin/access"
_WEBGUARD_REF = "sys/admin/webguard"
_SYSTEM_ROLE = "system"
_JSON_HEADERS = {"cache-control": "no-store"}
_H2_FORBIDDEN = "H2-7108"
_H2_INVALID = "H2-7003"
_H2_INTERNAL = "H2-7005"
_MAX_ITEM_ID = 200
_STATUS_BY_CODE = {
    "H2-7003": 400,
    "H2-7006": 405,
    "H2-7102": 401,
    "H2-7105": 401,
    "H2-7106": 504,
    "H2-7108": 403,
    "H2-7111": 404,
    "H2-7112": 409,
}


def _json(payload: dict[str, Any], *, status: int = 200) -> Response:
    """# 构造不缓存的 JSON 响应（内部）。Build a non-cacheable JSON response (internal)."""
    return Response.json(payload, status=status, headers=_JSON_HEADERS)


def _fail(status: int, code: str, message: str) -> Response:
    """# 构造错误 JSON 响应（内部）。Build an error JSON response (internal)."""
    return _json({"ok": False, "code": code, "message": message}, status=status)


def _log(ctx: Any, level: str, message: str, **context: Any) -> None:
    """# 写日志（日志异常不影响请求；内部）。Log without masking request errors (internal)."""
    log = getattr(ctx, "log", None)
    if log is None:
        return
    try:
        method = getattr(log, level, None)
        if callable(method):
            method(message, **context)
    except Exception:  # noqa: BLE001 - logging must never break the request
        pass


def _market_error_class(ctx: Any) -> type[BaseException] | None:
    """# 读取服务模块的错误类型（内部）。Read the service error class (internal)."""
    try:
        module = ctx.module.load_module(_SERVICE_REF)
    except Exception:  # noqa: BLE001 - error mapping must not mask the original error
        return None
    candidate = getattr(module, "ProjectMarketError", None)
    return candidate if isinstance(candidate, type) else None


def _error_response(
    ctx: Any,
    exc: BaseException,
    *,
    action: str,
    item_id: str | None = None,
) -> Response:
    """# 将服务/上游/意外异常映射为错误 JSON（内部）。Map service/upstream/unknown errors."""
    error_cls = _market_error_class(ctx)
    if error_cls is not None and isinstance(exc, error_cls):
        status = int(getattr(exc, "status", 500) or 500)
        code = str(getattr(exc, "code", _H2_INTERNAL) or _H2_INTERNAL)
        message = str(getattr(exc, "message", "项目市场请求失败") or "项目市场请求失败")
        if status >= 500:
            _log(
                ctx,
                "warning",
                "project market upstream error",
                action=action,
                status=status,
                code=code,
                detail=message[:240],
                item_id=item_id or "",
            )
        return _fail(status, code, message)
    if isinstance(exc, H2Error):
        status = _STATUS_BY_CODE.get(exc.code, 500)
        return _fail(status, exc.code, "项目市场请求失败")
    _log(
        ctx,
        "error",
        "project market request failed",
        action=action,
        error=type(exc).__name__,
        detail=str(exc)[:240],
        item_id=item_id or "",
    )
    return _fail(500, _H2_INTERNAL, "项目市场请求失败")


async def _list_payload(ctx: Any, service: Any, *, refresh: bool = False) -> Response:
    """# 拉取列表响应（内部）。Build the list response (internal)."""
    try:
        if refresh:
            payload = await asyncio.to_thread(service.refresh_projects, ctx)
        else:
            payload = await asyncio.to_thread(service.list_projects, ctx)
    except Exception as exc:  # noqa: BLE001 - upstream/unknown errors become JSON
        return _error_response(ctx, exc, action="refresh" if refresh else "list")
    return _json(payload)


async def _readme_payload(ctx: Any, service: Any, body: dict[str, Any]) -> Response:
    """# 代理读取 README 响应（内部）。Build the README proxy response (internal)."""
    raw_id = body.get("id")
    item_id = raw_id.strip() if isinstance(raw_id, str) else ""
    if not item_id or len(item_id) > _MAX_ITEM_ID:
        return _fail(400, _H2_INVALID, "缺少有效的项目目录条目 id")
    try:
        payload = await asyncio.to_thread(service.readme_item, ctx, item_id)
    except Exception as exc:  # noqa: BLE001 - upstream/unknown errors become JSON
        return _error_response(ctx, exc, action="readme", item_id=item_id)
    return _json(payload)


def _read_body(request: Any) -> dict[str, Any] | None:
    """# 解析 POST JSON 对象体；失败返回 None（内部）。Parse a JSON object body or None."""
    try:
        body = request.json()
    except H2Error:
        return None
    return body if isinstance(body, dict) else None


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 /api/project_market（仅 system）。Handle /api/project_market (system only)."""
    if request.method not in {"GET", "HEAD", "POST"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    access = ctx.module.load_module(_ACCESS_REF)
    user, _token = access.require_api(ctx, request)
    profile = access.current_profile(ctx, request) or {}
    role = profile.get("role") if isinstance(profile, dict) else None
    if role != _SYSTEM_ROLE:
        return _fail(403, _H2_FORBIDDEN, "Permission denied")
    service = ctx.module.load(_SERVICE_REF, class_name="ProjectMarketService", singleton=True)
    if request.method in {"GET", "HEAD"}:
        return await _list_payload(ctx, service)
    guard = ctx.module.load_module(_WEBGUARD_REF)
    rejected = guard.check_mutation(request)
    if rejected is not None:
        return guard.rejection_response(rejected)
    body = _read_body(request)
    if body is None:
        return _fail(400, _H2_INVALID, "请求体必须为合法的 JSON 对象")
    action = body.get("action")
    if action == "refresh":
        return await _list_payload(ctx, service, refresh=True)
    if action == "readme":
        return await _readme_payload(ctx, service, body)
    if action not in {"install", "update"}:
        return _fail(400, _H2_INVALID, "不支持的操作（仅支持 install / update / refresh / readme）")
    raw_id = body.get("id")
    item_id = raw_id.strip() if isinstance(raw_id, str) else ""
    if not item_id or len(item_id) > _MAX_ITEM_ID:
        return _fail(400, _H2_INVALID, "缺少有效的项目目录条目 id")
    try:
        if action == "update":
            payload = await asyncio.to_thread(service.update_item, ctx, user, item_id)
        else:
            payload = await asyncio.to_thread(service.install_item, ctx, user, item_id)
    except Exception as exc:  # noqa: BLE001 - upstream/unknown errors become JSON
        return _error_response(ctx, exc, action=action, item_id=item_id)
    return _json(payload)
