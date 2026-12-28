"""
# HTTP 请求/响应与返回归一化 / HTTP request/response and result normalization

Request 携带方法/路径/查询/头/体/Cookie；Response 表示状态/头/Cookie/体或流；normalize_handler_result
把处理器返回值归一为 Response（JSON、HTML、二进制、204、SSE 异步迭代、显式 Response），
API 服务器只接受 JSON/SSE。错误响应为 {ok:false, code, message}。
Request carries method/path/query/headers/body/cookies; Response models status/headers/cookies/body
or stream; normalize_handler_result coerces handler returns into Response (JSON, HTML, binary, 204,
SSE async iterator, explicit Response); API servers accept only JSON/SSE. Error responses are
{ok:false, code, message}.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) JSON_MEDIA_TYPE (str): # application/json; charset=utf-8。
(variable) HTML_MEDIA_TYPE (str): # text/html; charset=utf-8。
(variable) BINARY_MEDIA_TYPE (str): # application/octet-stream。
(variable) SSE_MEDIA_TYPE (str): # text/event-stream; charset=utf-8。
```

## Classes
```
class Request: # HTTP 请求。HTTP request.
class Response: # HTTP 响应。HTTP response.
class SseEvent: # SSE 事件。SSE event.
```

## Functions
```
def encode_sse(item) -> str:
    # 编码单个 SSE 事件。Encode one SSE event.
def normalize_handler_result(result, *, api_only=False) -> Response:
    # 归一化处理器返回值。Coerce a handler return into Response.
def http_status_for_code(code) -> int:
    # 错误码映射 HTTP 状态。Error code -> HTTP status.
```
"""

from __future__ import annotations

import inspect
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Any

from h2code.error import H2Error, ServerError, get_error_code

JSON_MEDIA_TYPE = "application/json; charset=utf-8"
HTML_MEDIA_TYPE = "text/html; charset=utf-8"
BINARY_MEDIA_TYPE = "application/octet-stream"
SSE_MEDIA_TYPE = "text/event-stream; charset=utf-8"

_STATUS_BY_CODE: dict[str, int] = {
    "H2-7003": 400,
    "H2-7004": 404,
    "H2-7006": 405,
    "H2-7007": 413,
    "H2-3001": 404,
    "H2-3005": 400,
    "H2-7101": 401,
    "H2-7102": 401,
    "H2-7105": 401,
    "H2-7103": 409,
    "H2-7104": 400,
    "H2-7106": 504,
    "H2-7107": 400,
}


def http_status_for_code(code: str) -> int:
    """
    # 错误码映射 HTTP 状态 / Map an error code to an HTTP status

    ## Args
    ```
    code (str): # 错误码。Error code.
    ```

    ## Returns
    ```
    int: # HTTP 状态码（默认 500）。HTTP status (default 500).
    ```
    """
    return _STATUS_BY_CODE.get(code, 500)


@dataclass(slots=True)
class Request:
    """
    # HTTP 请求 / HTTP request

    ## Attributes
    ```
    method (str): # 方法（大写）。Uppercase method.
    path (str): # URL 解码后的路径。Decoded URL path.
    raw_target (str): # 原始 request-target。Raw request target.
    query (dict[str, str]): # 查询参数（首个值）。Query params (first value).
    headers (dict[str, str]): # 小写头名。Lowercase header names.
    body (bytes): # 请求体。Request body.
    client (tuple[str, int] | None): # 对端地址。Peer address.
    cookies (dict[str, str]): # Cookie 映射。Cookie map.
    server_name (str): # 声明名。Declaration name.
    project_id (str): # 项目 ID。Project id.
    ```
    """

    method: str
    path: str
    raw_target: str
    query: dict[str, str]
    headers: dict[str, str]
    body: bytes
    client: tuple[Any, ...] | None = None
    cookies: dict[str, str] = field(default_factory=dict)
    server_name: str = ""
    project_id: str = ""

    def header(self, name: str, default: str | None = None) -> str | None:
        """# 读请求头（大小写不敏感）。Read a header (case-insensitive)."""
        return self.headers.get(name.lower(), default)

    def text(self, encoding: str = "utf-8") -> str:
        """# 以文本解码请求体。Decode the body as text."""
        try:
            return self.body.decode(encoding)
        except UnicodeDecodeError as exc:
            raise H2Error(
                "H2-7003", "Invalid HTTP request", context={"reason": "body is not valid text"}
            ) from exc

    def json(self) -> Any:
        """
        # 解析 JSON 请求体 / Parse a JSON body

        ## Returns
        ```
        Any: # JSON 值。JSON value.
        ```

        ## Raises
        ```
        H2Error: # 空体/非法 JSON（H2-7003）。Empty/invalid JSON (H2-7003).
        ```
        """
        if not self.body:
            raise H2Error("H2-7003", "Invalid HTTP request", context={"reason": "empty json body"})
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise H2Error(
                "H2-7003", "Invalid HTTP request", context={"reason": "invalid json"}
            ) from exc


@dataclass(slots=True)
class Response:
    """
    # HTTP 响应 / HTTP response

    ## Attributes
    ```
    status (int): # 状态码。Status code.
    headers (dict[str, str]): # 响应头。Response headers.
    body (bytes): # 响应体。Response body.
    media_type (str | None): # Content-Type；None 用 headers 或省略。Media type.
    cookies (list[str]): # Set-Cookie 值列表。Set-Cookie values.
    stream (AsyncIterator[bytes] | None): # 流式响应体（SSE）。Streaming body.
    ```
    """

    status: int = 200
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    media_type: str | None = None
    cookies: list[str] = field(default_factory=list)
    stream: AsyncIterator[bytes] | None = None

    @classmethod
    def json(
        cls, data: Any, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> Response:
        """# JSON 响应。JSON response."""
        try:
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ServerError(
                "H2-7005",
                "Handler failure",
                context={"reason": "response is not JSON serializable"},
                cause=exc,
            ) from exc
        return cls(
            status=status, headers=dict(headers or {}), body=body, media_type=JSON_MEDIA_TYPE
        )

    @classmethod
    def html(
        cls, text: str, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> Response:
        """# HTML 响应。HTML response."""
        return cls(
            status=status,
            headers=dict(headers or {}),
            body=text.encode("utf-8"),
            media_type=HTML_MEDIA_TYPE,
        )

    @classmethod
    def text(
        cls, text: str, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> Response:
        """# 纯文本响应。Plain-text response."""
        return cls(
            status=status,
            headers=dict(headers or {}),
            body=text.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
        )

    @classmethod
    def binary(
        cls, data: bytes, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> Response:
        """# 二进制响应。Binary response."""
        return cls(
            status=status,
            headers=dict(headers or {}),
            body=data,
            media_type=BINARY_MEDIA_TYPE,
        )

    @classmethod
    def empty(cls, status: int = 204, *, headers: dict[str, str] | None = None) -> Response:
        """# 空响应。Empty response."""
        return cls(status=status, headers=dict(headers or {}), body=b"", media_type=None)

    @classmethod
    def redirect(cls, location: str, *, status: int = 302) -> Response:
        """# 重定向响应。Redirect response."""
        return cls(status=status, headers={"location": location}, body=b"", media_type=None)

    @classmethod
    def error(
        cls,
        code: str,
        *,
        status: int | None = None,
        message: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response:
        """# 错误响应（{ok:false, code, message}）。Error response."""
        meta = get_error_code(code)
        text = message if message is not None else (meta.english if meta is not None else "Error")
        payload = {"ok": False, "code": code, "message": text}
        return cls.json(
            payload,
            status=status if status is not None else http_status_for_code(code),
            headers=headers,
        )

    def set_cookie(
        self,
        name: str,
        value: str,
        *,
        max_age: int | None = None,
        path: str = "/",
        http_only: bool = True,
        same_site: str = "Lax",
        secure: bool = False,
    ) -> Response:
        """
        # 追加 Set-Cookie / Append a Set-Cookie header

        ## Args
        ```
        name (str): # Cookie 名。Cookie name.
        value (str): # Cookie 值。Cookie value.
        max_age (int | None): # 有效期秒。Max age seconds.
        path (str): # 路径。Path.
        http_only (bool): # HttpOnly。HttpOnly flag.
        same_site (str): # SameSite。SameSite value.
        secure (bool): # Secure。Secure flag.
        ```

        ## Returns
        ```
        Response: # 自身（便于链式调用）。Self for chaining.
        ```
        """
        cookie = SimpleCookie()
        cookie[name] = value
        morsel = cookie[name]
        morsel["path"] = path
        if max_age is not None:
            morsel["max-age"] = str(int(max_age))
        if http_only:
            morsel["httponly"] = True
        if same_site:
            morsel["samesite"] = same_site
        if secure:
            morsel["secure"] = True
        self.cookies.append(morsel.OutputString())
        return self


@dataclass(frozen=True, slots=True)
class SseEvent:
    """
    # SSE 事件 / SSE event

    ## Attributes
    ```
    data (Any): # 数据（str 原样；其他 JSON）。Data (str raw; else JSON).
    event (str | None): # 事件名。Event name.
    id (str | None): # 事件 ID。Event id.
    retry (int | None): # 重连毫秒。Retry milliseconds.
    ```
    """

    data: Any = ""
    event: str | None = None
    id: str | None = None
    retry: int | None = None


def _data_text(item: Any) -> str:
    """# 序列化 SSE data（内部）。Serialize SSE data (internal)."""
    if isinstance(item, str):
        return item
    if isinstance(item, bytes):
        return item.decode("utf-8", errors="replace")
    try:
        return json.dumps(item, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ServerError(
            "H2-7005",
            "Handler failure",
            context={"reason": "SSE data is not JSON serializable"},
            cause=exc,
        ) from exc


def encode_sse(item: Any) -> str:
    """
    # 编码 SSE 事件 / Encode an SSE event

    ## Args
    ```
    item (Any): # SseEvent/str/dict/list/标量。SseEvent/str/dict/list/scalar.
    ```

    ## Returns
    ```
    str: # SSE 文本块（以空行结束）。SSE block ending with a blank line.
    ```
    """
    if isinstance(item, SseEvent):
        lines: list[str] = []
        if item.event is not None:
            lines.append(f"event: {item.event}")
        if item.id is not None:
            lines.append(f"id: {item.id}")
        if item.retry is not None:
            lines.append(f"retry: {int(item.retry)}")
        text = _data_text(item.data)
        lines.extend(f"data: {line}" for line in text.splitlines() or [""])
        return "\n".join(lines) + "\n\n"
    text = _data_text(item)
    lines = [f"data: {line}" for line in text.splitlines() or [""]]
    return "\n".join(lines) + "\n\n"


def _is_async_iterable(value: Any) -> bool:
    """# 判断是否异步可迭代（内部）。Return whether value is async-iterable (internal)."""
    if isinstance(value, (str, bytes, dict, list, tuple)):
        return False
    if inspect.isasyncgen(value):
        return True
    return hasattr(value, "__aiter__")


async def _sse_bytes(source: AsyncIterator[Any]) -> AsyncIterator[bytes]:
    """# 把异步迭代项编码为 SSE 字节块（内部）。Encode async items into SSE bytes (internal)."""
    async for item in source:
        yield encode_sse(item).encode("utf-8")


def normalize_handler_result(result: Any, *, api_only: bool = False) -> Response:
    """
    # 归一化处理器返回值 / Coerce a handler return into Response

    dict/list/数字/布尔 → JSON；str → HTML（API 服务器拒绝）；bytes → 二进制（API 拒绝）；
    None → 204；Response 原样（API 校验 JSON/SSE）；异步迭代器 → SSE。
    dict/list/number/bool -> JSON; str -> HTML (API rejects); bytes -> binary (API rejects);
    None -> 204; Response as-is (API validates JSON/SSE); async iterator -> SSE.

    ## Args
    ```
    result (Any): # 处理器返回值。Handler return value.
    api_only (bool): # 是否 API 服务器。Whether API-only.
    ```

    ## Returns
    ```
    Response: # 归一化响应。Normalized response.
    ```

    ## Raises
    ```
    ServerError: # 返回类型非法（H2-7005）。Invalid return type (H2-7005).
    ```
    """
    if (
        isinstance(result, dict)
        and result.get("ok") is False
        and isinstance(result.get("code"), str)
    ):
        code = result["code"]
        if get_error_code(code) is not None:
            message = result.get("message") if isinstance(result.get("message"), str) else None
            return Response.error(code, status=http_status_for_code(code), message=message)
    if isinstance(result, Response):
        if api_only:
            media = result.media_type or result.headers.get("content-type", "")
            if (
                result.stream is None
                and media != JSON_MEDIA_TYPE
                and not media.startswith("application/json")
            ):
                raise ServerError(
                    "H2-7005",
                    "Handler failure",
                    context={"reason": "API server only accepts JSON/SSE"},
                )
        return result
    if _is_async_iterable(result):
        return Response(
            status=200,
            headers={"cache-control": "no-cache"},
            media_type=SSE_MEDIA_TYPE,
            stream=_sse_bytes(result),
        )
    if isinstance(result, (dict, list, bool, int, float)):
        return Response.json(result)
    if result is None:
        return Response.empty(204)
    if api_only:
        raise ServerError(
            "H2-7005", "Handler failure", context={"reason": "API server only accepts JSON/SSE"}
        )
    if isinstance(result, str):
        return Response.html(result)
    if isinstance(result, bytes):
        return Response.binary(result)
    raise ServerError(
        "H2-7005",
        "Handler failure",
        context={"reason": f"unsupported return type {type(result).__name__}"},
    )


__all__: list[str] = [
    "BINARY_MEDIA_TYPE",
    "HTML_MEDIA_TYPE",
    "JSON_MEDIA_TYPE",
    "SSE_MEDIA_TYPE",
    "Request",
    "Response",
    "SseEvent",
    "encode_sse",
    "http_status_for_code",
    "normalize_handler_result",
]
