"""
# HTTP 协议运行时 / HTTP protocol runtime

基于 asyncio.start_server 的轻量 HTTP/1.1 实现：每连接一请求、Connection: close；解析请求头/
Content-Length 请求体；调用 FileRouter；归一化返回值（JSON/HTML/二进制/204/SSE 流）；错误输出
{ok:false, code, message} 并写项目日志；支持 Cookie 读写与静态文件；可选 CORS（声明 cors=True，
默认关闭）为所有响应加 CORS 头并让 OPTIONS 预检直接返回 204。页面路由未命中（H2-7004）时，
若路由根下存在 404 模块（404.py/404.pyc/404.kai，经 ctx.module 解析），以 GET/HEAD 调用其 handler
并返回 HTML 404（状态强制 404）；缺失该模块、/api/*、/static/*、非 GET/HEAD 或 API 服务器仍输出 JSON。
Lightweight HTTP/1.1 on asyncio.start_server: one request per connection with Connection: close;
parses headers/Content-Length body; dispatches through FileRouter; normalizes returns (JSON/HTML/
binary/204/SSE); errors output {ok:false, code, message} and are logged; supports cookies/static;
optional CORS (declaration cors=True, off by default) adds CORS headers to every response and
answers OPTIONS preflight with 204. On a missing page route (H2-7004), an optional <root>/404
module (.py/.pyc/.kai, resolved through ctx.module) renders an HTML 404 (status forced to 404);
without it, for /api/*, /static/*, non-GET/HEAD or API servers, JSON 404 stays.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) MAX_HEADER_BYTES (int): # 请求头上限 64 KiB。Header limit.
(variable) REQUEST_TIMEOUT (float): # 读写超时秒。Read/write timeout seconds.
(variable) AUTH_FAILURE_LOG_INTERVAL (float): # 重复 401 日志去重窗口秒（默认 60）。
Dedupe window for repeated 401 logs.
```

## Classes
```
class HttpServerRuntime: # HTTP/API 服务器运行时。HTTP/API server runtime.
```
"""

from __future__ import annotations

import asyncio
import errno
import inspect
import time
from http.cookies import CookieError, SimpleCookie
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from h2code.error import H2Error, ModuleError, ServerError, wrap_exception
from h2code.server.decl import _socket_reuse_address
from h2code.server.model import (
    Request,
    Response,
    http_status_for_code,
    normalize_handler_result,
)
from h2code.server.router import FileRouter

MAX_HEADER_BYTES = 65_536
REQUEST_TIMEOUT = 15.0
AUTH_FAILURE_LOG_INTERVAL = 60.0


_CORS_ALLOW_METHODS = "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS"
_CORS_DEFAULT_ALLOW_HEADERS = "Content-Type, Authorization, X-Requested-With"
_CORS_MAX_AGE = "600"
_CORS_ALLOW_HEADERS_LIMIT = 1024
_CORS_HEADER_KEYS = frozenset(
    {
        "access-control-allow-origin",
        "access-control-allow-methods",
        "access-control-allow-headers",
        "access-control-max-age",
    }
)
_REASONS: dict[int, str] = {
    200: "OK",
    201: "Created",
    204: "No Content",
    301: "Moved Permanently",
    302: "Found",
    304: "Not Modified",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    413: "Payload Too Large",
    504: "Gateway Timeout",
    422: "Unprocessable Entity",
    429: "Too Many Requests",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


def _safe_header(value: str) -> str:
    """# 清理头值中的 CR/LF（内部）。Strip CR/LF from a header value (internal)."""
    return str(value).replace("\r", " ").replace("\n", " ")


def _safe_cookie_name(name: str) -> bool:
    """# 校验 Cookie 名（内部）。Validate a cookie name (internal)."""
    return bool(name) and all(ch.isalnum() or ch in "_-" for ch in name)


def _cors_headers(request: Request | None) -> dict[str, str]:
    """# 构造 CORS 响应头（内部）。Build CORS response headers (internal)."""
    allow_headers = _CORS_DEFAULT_ALLOW_HEADERS
    if request is not None:
        requested = _safe_header(request.headers.get("access-control-request-headers", "")).strip()
        if requested:
            allow_headers = requested[:_CORS_ALLOW_HEADERS_LIMIT]
    return {
        "access-control-allow-origin": "*",
        "access-control-allow-methods": _CORS_ALLOW_METHODS,
        "access-control-allow-headers": allow_headers,
        "access-control-max-age": _CORS_MAX_AGE,
    }


class _AbortedConnection(Exception):
    """# 完整请求头到达前连接被关闭/超时：静默关闭，不返回 HTTP 错误（内部）。Idle/aborted connection."""


async def _read_request(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, decl: object, ctx: object
) -> Request:
    """# 读取并解析一个 HTTP 请求（内部）。Read/parse one HTTP request (internal)."""
    try:
        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=REQUEST_TIMEOUT)
    except asyncio.IncompleteReadError as exc:
        raise _AbortedConnection() from exc
    except asyncio.LimitOverrunError as exc:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "headers too large"}
        ) from exc
    except (TimeoutError, OSError) as exc:
        raise _AbortedConnection() from exc
    if len(raw) > MAX_HEADER_BYTES:
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "headers too large"})
    try:
        head_text = raw.decode("latin-1")
    except UnicodeDecodeError as exc:
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "bad header encoding"}
        ) from exc
    lines = head_text.split("\r\n")
    if not lines or not lines[0]:
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "missing request line"})
    parts = lines[0].split(" ")
    if len(parts) != 3:
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad request line"})
    method, target, version = parts
    if not method.isalpha() or method != method.upper():
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad method"})
    if version not in {"HTTP/1.1", "HTTP/1.0"}:
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "unsupported version"})
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line:
            continue
        if ":" not in line:
            raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad header line"})
        name, value = line.split(":", 1)
        name = name.strip().lower()
        if not name or any(ch.isspace() for ch in name):
            raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad header name"})
        cleaned = value.strip()
        if name == "content-length" and name in headers and headers[name] != cleaned:
            raise H2Error(
                "H2-7003", "Invalid HTTP request", context={"reason": "conflicting content-length"}
            )
        headers[name] = (
            f"{headers[name]}, {cleaned}"
            if name in headers and name != "content-length"
            else cleaned
        )
    transfer = headers.get("transfer-encoding", "")
    if transfer and transfer.lower() != "identity":
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "unsupported transfer encoding"}
        )
    length_raw = headers.get("content-length")
    length = 0
    if length_raw is not None:
        if not length_raw.isdigit():
            raise H2Error(
                "H2-7003", "Invalid HTTP request", context={"reason": "bad content-length"}
            )
        length = int(length_raw)
    max_body = int(getattr(decl, "max_body_bytes", 1_048_576))
    if length > max_body:
        raise H2Error("H2-7007", "Request too large", context={"limit": max_body})
    body = b""
    if length:
        try:
            body = await asyncio.wait_for(reader.readexactly(length), timeout=REQUEST_TIMEOUT)
        except (TimeoutError, asyncio.IncompleteReadError, OSError) as exc:
            raise H2Error(
                "H2-7003", "Invalid HTTP request", context={"reason": "incomplete body"}
            ) from exc
    split = urlsplit(target)
    path = unquote(split.path or "/")
    if not path.startswith("/"):
        raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "bad target"})
    query = {
        key: values[0]
        for key, values in parse_qs(split.query, keep_blank_values=True).items()
        if values
    }
    cookies: dict[str, str] = {}
    cookie_header = headers.get("cookie")
    if cookie_header:
        jar = SimpleCookie()
        try:
            jar.load(cookie_header)
        except CookieError:
            jar = SimpleCookie()
        for key, morsel in jar.items():
            cookies[key] = morsel.value
    peer = writer.get_extra_info("peername")
    client = tuple(peer) if isinstance(peer, tuple) else None
    return Request(
        method=method,
        path=path,
        raw_target=target,
        query=query,
        headers=headers,
        body=body,
        client=client,
        cookies=cookies,
        server_name=str(getattr(decl, "name", "")),
        project_id=str(getattr(ctx, "project_id", "")),
    )


async def _write_response(
    writer: asyncio.StreamWriter,
    response: Response,
    request: Request | None,
    *,
    cors: bool = False,
) -> None:
    """# 写 HTTP 响应（内部）。Write an HTTP response (internal)."""
    status = int(response.status)
    if not 100 <= status <= 599:
        status = 500
    reason = _REASONS.get(status, "OK")
    headers: dict[str, str] = {}
    for name, value in response.headers.items():
        clean_name = str(name).strip()
        if not clean_name or any(ch.isspace() for ch in clean_name):
            continue
        headers[clean_name] = _safe_header(value)
    if cors:
        for name in [key for key in headers if key.lower() in _CORS_HEADER_KEYS]:
            del headers[name]
        headers.update(_cors_headers(request))
    if response.media_type and not any(name.lower() == "content-type" for name in headers):
        headers["content-type"] = response.media_type
    if "connection" not in {name.lower() for name in headers}:
        headers["connection"] = "close"
    no_body = status in {204, 304}
    streaming = response.stream is not None and not no_body
    if (
        not streaming
        and not no_body
        and not any(name.lower() == "content-length" for name in headers)
    ):
        headers["content-length"] = str(len(response.body))
    chunks: list[bytes] = [f"HTTP/1.1 {status} {reason}\r\n".encode("latin-1")]
    for name, value in headers.items():
        chunks.append(f"{name}: {value}\r\n".encode("latin-1"))
    for cookie in response.cookies:
        chunks.append(f"set-cookie: {_safe_header(cookie)}\r\n".encode("latin-1"))
    chunks.append(b"\r\n")
    writer.write(b"".join(chunks))
    await writer.drain()
    if no_body:
        return
    is_head = request is not None and request.method == "HEAD"
    if is_head:
        return
    if streaming and response.stream is not None:
        async for chunk in response.stream:
            if chunk:
                writer.write(chunk)
                await writer.drain()
        return
    if response.body:
        writer.write(response.body)
        await writer.drain()


class HttpServerRuntime:
    """
    # HTTP/API 服务器运行时 / HTTP/API server runtime

    ## Attributes
    ```
    port (int): # 实际监听端口。Actual listening port.
    fun (int): # 无。None.
    ```
    """

    auth_failure_log_interval: float = AUTH_FAILURE_LOG_INTERVAL

    def __init__(self, ctx: object, decl: object, project_dir: object) -> None:
        """
        # 构造运行时 / Construct the runtime

        ## Args
        ```
        ctx (object): # 项目上下文。Project context.
        decl (object): # HttpServer/ApiServer 声明。Declaration.
        project_dir (object): # 项目目录。Project directory.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.ctx = ctx
        self.decl = decl
        self.project_dir = project_dir
        self.router = FileRouter(
            ctx,
            str(getattr(ctx, "project_id", "")),
            str(decl.root),
            static_prefix=getattr(decl, "static", "/static/"),
            api_only=bool(getattr(decl, "api_only", False)),
        )
        self._server: asyncio.AbstractServer | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[object]] = set()
        self.port: int = 0
        self.host: str = str(decl.host)
        self._cors = bool(getattr(decl, "cors", False))
        self._info: dict[str, object] = {}
        self._auth_failure_logs: dict[tuple[str, str], tuple[float, int]] = {}

    def info(self) -> dict[str, object]:
        """# 服务器信息。Server info."""
        return dict(self._info)

    async def start(self) -> dict[str, object]:
        """
        # 启动监听 / Start listening

        ## Returns
        ```
        dict[str, object]: # 服务器信息（name/kind/host/port/url/root/static）。Server info.
        ```

        ## Raises
        ```
        ServerError: # 端口冲突（H2-7001）或启动失败（H2-7002）。Port conflict/start failure.
        ```
        """
        try:
            self._server = await asyncio.start_server(
                self._handle_client,
                host=self.host,
                port=int(self.decl.port),
                limit=MAX_HEADER_BYTES + 1024,
                reuse_address=_socket_reuse_address(),
            )
        except OSError as exc:
            code = "H2-7001" if exc.errno in {errno.EADDRINUSE, errno.EACCES} else "H2-7002"
            message = "Server port conflict" if code == "H2-7001" else "Server failure"
            raise ServerError(
                code,
                message,
                context={"name": self.decl.name, "host": self.host, "port": int(self.decl.port)},
                cause=exc,
            ) from exc
        sockets = self._server.sockets or []
        actual_port = int(sockets[0].getsockname()[1]) if sockets else int(self.decl.port)
        self.port = actual_port
        scheme = "http"
        url = f"{scheme}://{self.host}:{actual_port}"
        kind = str(self.decl.kind)
        self._info = {
            "name": self.decl.name,
            "kind": kind,
            "host": self.host,
            "port": actual_port,
            "root": self.decl.root,
            "static": getattr(self.decl, "static", None),
            "url": url,
        }
        self.ctx.log.info(
            f"server {self.decl.name} listening",
            kind=kind,
            host=self.host,
            port=actual_port,
            url=url,
        )
        return dict(self._info)

    async def stop(self) -> None:
        """# 停止监听 / Stop listening

        ## Returns
        ```
        None: # 无返回值；幂等。No return value; idempotent.
        ```
        """
        server = self._server
        self._server = None
        if server is None:
            return
        server.close()
        for writer in list(self._writers):
            try:
                writer.close()
            except OSError:
                pass
        current = asyncio.current_task()
        tasks = [task for task in self._tasks if task is not current]
        for task in tasks:
            task.cancel()
        try:
            await asyncio.wait_for(server.wait_closed(), timeout=2.0)
        except TimeoutError, OSError:
            pass
        if tasks:
            await asyncio.wait(tasks, timeout=1.0)
        for writer in list(self._writers):
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except TimeoutError, ConnectionError, OSError:
                pass
        self._writers.clear()
        self._tasks.clear()
        self.ctx.log.info(f"server {self.decl.name} stopped", port=self.port)

    async def _custom_not_found(self, request: Request) -> Response | None:
        """# 可选自定义 404：<root>/404 模块（内部）。Optional custom 404 module (internal)."""
        if bool(getattr(self.decl, "api_only", False)):
            return None
        if request.method not in {"GET", "HEAD"}:
            return None
        path = request.path or "/"
        if path.startswith("/api/") or path.startswith("/static/"):
            return None
        root = str(getattr(self.decl, "root", "http")).strip("/")
        if not root:
            return None
        project_id = str(getattr(self.ctx, "project_id", ""))
        ref = f"{project_id}/{root}/404" if project_id else f"{root}/404"
        try:
            self.ctx.module.resolve(ref)
        except ModuleError:
            return None
        except Exception as exc:  # noqa: BLE001 - 404 page must never break the 404 path
            self.ctx.log.warning("custom 404 page failed", error=exc, path=path)
            return None
        try:
            module = self.ctx.module.load_module(ref)
            handler = getattr(module, "handler", None)
            if not callable(handler):
                raise ServerError(
                    "H2-7005",
                    "Handler failure",
                    context={"reason": "404 module has no callable handler"},
                )
            result = handler(self.ctx, request)
            if inspect.isawaitable(result):
                result = await result
            response = normalize_handler_result(result, api_only=False)
        except Exception as exc:  # noqa: BLE001 - 404 page must never break the 404 path
            self.ctx.log.warning("custom 404 page failed", error=exc, path=path)
            return None
        if response.status == 200:
            response.status = 404
        if not any(key.lower() == "cache-control" for key in response.headers):
            response.headers["cache-control"] = "no-store"
        return response

    def _error_context(
        self,
        exc: BaseException,
        err: H2Error,
        request: Request,
        status: int,
        started: float | None,
    ) -> dict[str, Any]:
        """# 组装 HTTP 错误日志上下文（内部）。Build detailed HTTP error log context."""
        context: dict[str, Any] = {
            "method": request.method,
            "path": request.path,
            "status": status,
        }
        if request.query:
            context["query"] = {
                str(key): str(value)[:200] for key, value in list(request.query.items())[:12]
            }
        client = getattr(request, "client", None)
        if isinstance(client, (tuple, list)) and client:
            context["client"] = ":".join(str(part) for part in client[:2])
        elif client:
            context["client"] = str(client)
        server = getattr(request, "server_name", "") or str(getattr(self.decl, "name", ""))
        if server:
            context["server"] = server
        project = getattr(request, "project_id", "") or str(getattr(self.ctx, "project_id", ""))
        if project:
            context["project"] = project
        if started is not None:
            context["duration_ms"] = round((time.monotonic() - started) * 1000, 1)
        agent = request.header("user-agent")
        if agent:
            context["user_agent"] = agent[:200]
        referer = request.header("referer")
        if referer:
            context["referer"] = referer[:300]
        for key, value in dict(getattr(err, "context", {}) or {}).items():
            # 避免与 LogWriter 的 message/error/code 参数重名。Avoid clashing with LogWriter kwargs.
            safe_key = f"handler_{key}" if key in {"message", "error", "code"} else str(key)
            context.setdefault(safe_key, value)
        context.setdefault("error_type", type(exc).__name__)
        text = str(exc).strip()
        if text:
            context.setdefault("error_message", text[:1000])
        cause = getattr(err, "cause", None)
        if cause is not None:
            context.setdefault("cause_type", type(cause).__name__)
            cause_text = str(cause).strip()
            if cause_text:
                context.setdefault("cause_message", cause_text[:1000])
        return context

    def _suppress_auth_log(self, request: Request, context: dict[str, Any]) -> bool:
        """# 限流重复 401 日志（内部）。Rate-limit repeated 401 logs per method+path."""
        key = (request.method, request.path)
        now = time.monotonic()
        interval = float(self.auth_failure_log_interval)
        previous = self._auth_failure_logs.get(key)
        if previous is not None and interval > 0 and now - previous[0] < interval:
            self._auth_failure_logs[key] = (previous[0], previous[1] + 1)
            return True
        suppressed = previous[1] if previous is not None else 0
        if suppressed:
            context["suppressed"] = suppressed
            context["dedupe_window_s"] = interval
        self._auth_failure_logs[key] = (now, 0)
        return False

    def _error_response(
        self, exc: BaseException, request: Request | None, *, started: float | None = None
    ) -> Response:
        """# 生成错误响应并写详细日志（内部）。Build error response and detailed log (internal)."""
        err = exc if isinstance(exc, H2Error) else wrap_exception(exc)
        status = http_status_for_code(err.code)
        log = self.ctx.log
        if request is not None:
            context = self._error_context(exc, err, request, status, started)
            message = f"http request failed: {err.code} {err.message}"
            cause = getattr(err, "cause", None)
            if status >= 500 or cause is not None:
                detail_exc = cause if cause is not None else exc
                detail = str(detail_exc).strip().replace("\n", " ")[:200]
                if detail:
                    message += f" ({type(detail_exc).__name__}: {detail})"
            if status == 401 and self._suppress_auth_log(request, context):
                return Response.error(err.code, status=status, message=err.message)
            if status >= 500:
                log.error(message, error=exc, **context)
            else:
                log.warning(message, error=exc, **context)
        else:
            context = {"status": status}
            for key, value in dict(getattr(err, "context", {}) or {}).items():
                context.setdefault(key, value)
            log.warning(
                f"http request rejected: {err.code} {err.message}",
                error=exc,
                code=err.code,
                **context,
            )
        return Response.error(err.code, status=status, message=err.message)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """# 处理单连接（内部）。Handle one connection (internal)."""
        request: Request | None = None
        started = time.monotonic()
        cors = self._cors
        current = asyncio.current_task()
        if current is not None:
            self._tasks.add(current)  # type: ignore[arg-type]
        self._writers.add(writer)
        try:
            try:
                request = await _read_request(reader, writer, self.decl, self.ctx)
            except _AbortedConnection:
                return
            except Exception as exc:  # noqa: BLE001 - HTTP boundary
                response = self._error_response(exc, None, started=started)
                try:
                    await _write_response(writer, response, None, cors=cors)
                except ConnectionError, OSError:
                    pass
                return
            if cors and request.method == "OPTIONS":
                try:
                    await _write_response(writer, Response.empty(204), request, cors=True)
                except ConnectionError, OSError:
                    pass
                return
            try:
                result = await self.router.dispatch(request)
                response = normalize_handler_result(result, api_only=bool(self.decl.api_only))
            except Exception as exc:  # noqa: BLE001 - route/handler boundary
                response = self._error_response(exc, request, started=started)
                if getattr(exc, "code", None) == "H2-7004":
                    custom = await self._custom_not_found(request)
                    if custom is not None:
                        response = custom
            try:
                await _write_response(writer, response, request, cors=cors)
            except ConnectionError, OSError, asyncio.IncompleteReadError:
                pass
            except Exception as exc:  # noqa: BLE001 - stream write boundary
                self.ctx.log.error("http response write failed", error=exc, path=request.path)
        finally:
            if current is not None:
                self._tasks.discard(current)  # type: ignore[arg-type]
            self._writers.discard(writer)
            try:
                writer.close()
                await writer.wait_closed()
            except ConnectionError, OSError, asyncio.CancelledError:
                pass


__all__: list[str] = ["MAX_HEADER_BYTES", "REQUEST_TIMEOUT", "HttpServerRuntime"]
