"""
# 文件路由 / File routing

把 HTTP URL 映射到项目路由根下的无扩展名模块 ref（经 ModuleLoader 解析 .py→.pyc→.kai），
按内容指纹在每次请求时重载（修改 handler 下一次请求生效）；也负责 /static/ 静态文件。
映射：/ → <root>/index；/foo → <root>/foo/index（目录存在，缺 index 不回退）否则 <root>/foo；
/foo/bar → <root>/foo/bar(.py)；/static/... → <root>/static/...；隐藏段/越界/.py 直连拒绝。
Maps HTTP URLs to extensionless module refs under the route root (resolved .py→.pyc→.kai via
ModuleLoader), reloading by content fingerprint on every request (handler edits take effect on the
next request); also serves /static/. Mapping: / -> <root>/index; /foo -> <root>/foo/index when the
directory exists (missing index never falls back) else <root>/foo; /foo/bar -> <root>/foo/bar(.py);
/static/... -> <root>/static/...; hidden/traversal/.py requests are rejected.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class FileRouter: # 声明根的文件路由与处理器调度。File router and handler dispatch.
```

## Examples
```
from pathlib import Path
from h2code.server.router import FileRouter

# router = FileRouter(ctx, "demo", "http")
# ref = router.resolve_ref("/api/hello")  # 返回 "demo/http/api/hello"
```
"""

from __future__ import annotations

import inspect
import mimetypes
from pathlib import Path
from typing import Any

from h2code.error import H2Error, ModuleError, ServerError
from h2code.server.model import HTML_MEDIA_TYPE, Request, Response


def _byte_range(value: str | None, size: int) -> tuple[int, int] | None | str:
    """# 解析单段 Range 请求头；None=不处理，invalid=416。Parse single byte range."""
    raw = str(value or "").strip()
    if not raw or not raw.lower().startswith("bytes="):
        return None
    spec = raw[6:].strip()
    if "," in spec or "-" not in spec:
        return None
    start_raw, end_raw = (part.strip() for part in spec.split("-", 1))
    try:
        if not start_raw:
            if not end_raw:
                return "invalid"
            suffix = int(end_raw)
            if suffix <= 0 or size <= 0:
                return "invalid"
            return max(0, size - suffix), size - 1
        start = int(start_raw)
        if start < 0 or start >= size:
            return "invalid"
        if not end_raw:
            return start, size - 1
        end = int(end_raw)
        if end < start:
            return "invalid"
        return start, min(end, size - 1)
    except ValueError:
        return "invalid"


_MAX_PATH_BYTES = 4096
_MAX_SEGMENTS = 64
_MAX_SEGMENT_BYTES = 255
_DYNAMIC_EXTENSIONS = (".py", ".pyc", ".kai")


class FileRouter:
    """
    # 文件路由器 / File router

    ## Attributes
    ```
    root_dir (Path): # 声明根目录。Route root directory.
    ref_prefix (str): # 模块 ref 前缀（project/root）。Module ref prefix.
    ```

    ## Examples
    ```
    # router = FileRouter(ctx, "demo", "http", static_prefix="/static/")
    # ref = router.resolve_ref("/hello")  # 'demo/http/hello'
    ```
    """

    def __init__(
        self,
        ctx: Any,
        project_id: str,
        root_rel: str,
        *,
        static_prefix: str | None = "/static/",
        api_only: bool = False,
    ) -> None:
        """
        # 构造文件路由器 / Construct the file router

        ## Args
        ```
        ctx (Any): # 项目上下文（需要 ctx.module/project_dir/project_id）。Project context.
        project_id (str): # 项目 ID。Project id.
        root_rel (str): # 路由根相对路径（如 http）。Route root relative path.
        static_prefix (str | None): # 静态前缀；None 关闭。Static prefix or None.
        api_only (bool): # 是否 API 只允许 JSON/SSE。API-only flag.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.ctx = ctx
        self.project_id = project_id
        self.root_rel = root_rel.strip("/")
        self.root_dir = Path(ctx.project_dir) / self.root_rel
        self.ref_prefix = f"{project_id}/{self.root_rel}"
        self.static_prefix = static_prefix
        self.api_only = api_only
        self.static_dir = self.root_dir / "static"

    def _segments(self, path: str, *, allow_extensions: bool = False) -> list[str]:
        """# 校验并拆分 URL 路径（内部）。Validate/split a URL path (internal)."""
        if not isinstance(path, str) or not path.startswith("/"):
            raise ServerError(
                "H2-7003", "Invalid HTTP request", context={"reason": "path must start with /"}
            )
        if len(path.encode("utf-8")) > _MAX_PATH_BYTES:
            raise ServerError(
                "H2-7003", "Invalid HTTP request", context={"reason": "path too long"}
            )
        if "\\" in path or "\x00" in path:
            raise ServerError(
                "H2-7003", "Invalid HTTP request", context={"reason": "bad path characters"}
            )
        raw = path.split("/")[1:]
        if raw and raw[-1] == "":
            raw = raw[:-1]
        if any(part == "" for part in raw):
            raise ServerError(
                "H2-7003", "Invalid HTTP request", context={"reason": "empty path segment"}
            )
        if len(raw) > _MAX_SEGMENTS:
            raise ServerError(
                "H2-7003", "Invalid HTTP request", context={"reason": "too many segments"}
            )
        for part in raw:
            if part in {".", ".."} or part.startswith(".") or part == "__pycache__":
                raise ServerError(
                    "H2-7004", "Route not found", context={"reason": "hidden or traversal segment"}
                )
            if len(part.encode("utf-8")) > _MAX_SEGMENT_BYTES:
                raise ServerError(
                    "H2-7003", "Invalid HTTP request", context={"reason": "segment too long"}
                )
        if not allow_extensions and raw and raw[-1].lower().endswith(_DYNAMIC_EXTENSIONS):
            raise ServerError(
                "H2-7004", "Route not found", context={"reason": "source extension not routable"}
            )
        return raw

    def resolve_ref(self, path: str) -> str:
        """
        # 解析 URL 到模块 ref / Resolve a URL to a module ref

        ## Args
        ```
        path (str): # URL 解码后的路径。Decoded URL path.
        ```

        ## Returns
        ```
        str: # 无扩展名模块 ref。Extensionless module ref.
        ```

        ## Raises
        ```
        ServerError: # 非法路径（H2-7003）或不可路由（H2-7004）。Bad/unroutable path.
        ```
        """
        segments = self._segments(path)
        if not segments:
            return f"{self.ref_prefix}/index"
        candidate_dir = self.root_dir.joinpath(*segments)
        if candidate_dir.is_dir():
            return f"{self.ref_prefix}/{'/'.join(segments)}/index"
        return f"{self.ref_prefix}/{'/'.join(segments)}"

    async def _static(self, request: Request) -> Response:
        """# 处理静态文件请求（内部）。Handle a static-file request (internal)."""
        if self.static_prefix is None or not request.path.startswith(self.static_prefix):
            raise ServerError("H2-7004", "Route not found")
        if request.method not in {"GET", "HEAD"}:
            raise ServerError("H2-7006", "Method not allowed", context={"method": request.method})
        relative_raw = request.path[len(self.static_prefix) :]
        segments = self._segments("/" + relative_raw, allow_extensions=True)
        if not segments:
            raise ServerError("H2-7004", "Route not found")
        base = self.static_dir.resolve()
        target = base.joinpath(*segments)
        try:
            resolved = target.resolve()
        except OSError as exc:
            raise ServerError("H2-7004", "Route not found") from exc
        if not resolved.is_relative_to(base) or not resolved.is_file():
            raise ServerError("H2-7004", "Route not found")
        try:
            data = resolved.read_bytes()
            stat = resolved.stat()
        except OSError as exc:
            raise ServerError("H2-7004", "Route not found") from exc
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        media_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        if media_type.startswith("text/") or media_type in {
            "application/javascript",
            "application/json",
        }:
            media_type += "; charset=utf-8"
        headers = {"etag": etag, "cache-control": "no-cache", "accept-ranges": "bytes"}
        if request.header("if-none-match") == etag:
            return Response(status=304, headers=headers, body=b"", media_type=None)
        span = _byte_range(request.header("range"), len(data))
        if span == "invalid":
            return Response(
                status=416,
                headers={
                    "accept-ranges": "bytes",
                    "content-range": "bytes */" + str(len(data)),
                    "etag": etag,
                    "cache-control": "no-cache",
                },
                body=b"",
                media_type=None,
            )
        if span is not None:
            start, end = span
            headers["content-range"] = "bytes " + str(start) + "-" + str(end) + "/" + str(len(data))
            return Response(
                status=206, headers=headers, body=data[start : end + 1], media_type=media_type
            )
        return Response(status=200, headers=headers, body=data, media_type=media_type)

    async def dispatch(self, request: Request) -> Any:
        """
        # 调度请求到处理器 / Dispatch a request to its handler

        返回处理器原始返回值（由 HTTP 运行时归一化）；静态文件返回 Response。
        Returns the raw handler result (normalized by the HTTP runtime); static files return a
        Response.

        ## Args
        ```
        request (Request): # 请求。Request.
        ```

        ## Returns
        ```
        Any: # 处理器返回值或静态 Response。Handler return or static Response.
        ```

        ## Raises
        ```
        ServerError: # 路由/方法/处理器错误（H2-7xxx）。Route/method/handler errors.
        ```
        """
        if self.static_prefix is not None and request.path.startswith(self.static_prefix):
            return await self._static(request)
        ref = self.resolve_ref(request.path)
        try:
            module = self.ctx.module.load_module(ref)
        except ModuleError as exc:
            if exc.code in {"H2-3001", "H2-3005"}:
                raise ServerError("H2-7004", "Route not found", context={"ref": ref}) from exc
            raise ServerError(
                "H2-7005", "Handler failure", context={"ref": ref}, cause=exc
            ) from exc
        handler = getattr(module, "handler", None)
        if not callable(handler):
            raise ServerError(
                "H2-7005", "Handler failure", context={"ref": ref, "reason": "handler missing"}
            )
        try:
            result = handler(self.ctx, request)
            if inspect.isawaitable(result):
                result = await result
        except H2Error:
            raise
        except Exception as exc:  # noqa: BLE001 - handler boundary
            raise ServerError(
                "H2-7005",
                "Handler failure",
                context={"ref": ref, "error": type(exc).__name__},
                cause=exc,
            ) from exc
        return result


__all__: list[str] = ["FileRouter", "HTML_MEDIA_TYPE"]
