"""
# 错误基类与处理函数 / Error base and handling helpers

H2Error 统一携带 code/message/context/cause/timestamp；wrap_exception 把任意异常归一化为
H2Error；handle 返回结构化 info（供 API/调用方直接返回）。错误语义在这里，日志持久化在 data。
H2Error carries code/message/context/cause/timestamp; wrap_exception normalizes arbitrary
exceptions; handle returns structured info for API/callers. Error semantics live here; log
persistence lives in data.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class H2Error: # 带错误码与上下文的统一异常。Unified exception with code and context.
```

## Functions
```
def wrap_exception(exc, *, message=None, context=None) -> H2Error:
    # 把任意异常归一化为 H2Error。Normalize any exception into H2Error.
def handle(exc, *, message=None, context=None, level="ERROR") -> dict[str, Any]:
    # 归一化并返回 info 字典（不写日志）。Normalize and return info (no logging).
```

## Examples
```
from h2code.error.base import H2Error, handle

info = handle(H2Error("H2-2003", "bad value", context={"key": "admin"}))
(info["ok"], info["code"])
# 返回: (False, 'H2-2003')
```
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from h2code.error.codes import ERROR_CODES, get_error_code
from h2code.error.redact import redact_text


class H2Error(Exception):
    """
    # 统一错误异常 / Unified H2 error

    ## Attributes
    ```
    code (str): # 错误码（必须存在于 ERROR_CODES）。Error code (must exist in ERROR_CODES).
    message (str): # 错误消息；未给时用错误码的英文短句。Message; defaults to code English text.
    context (dict[str, Any]): # 错误上下文。Error context.
    cause (BaseException | None): # 原始异常。Original exception.
    trace_id (str): # 链路 ID；可为空。Trace id; may be empty.
    timestamp (str): # ISO 时间戳。ISO timestamp.
    ```

    ## Examples
    ```
    from h2code.error.base import H2Error

    err = H2Error("H2-3001", "Module not found: abc")
    err.code
    # 返回: 'H2-3001'
    ```
    """

    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        context: Mapping[str, Any] | None = None,
        cause: BaseException | None = None,
        trace_id: str | None = None,
    ) -> None:
        """
        # 构造错误 / Construct an error

        ## Args
        ```
        code (str): # 已登记的错误码。Registered error code.
        message (str | None): # 消息；None 用错误码英文短句。Message or None.
        context (Mapping[str, Any] | None): # 上下文。Context or None.
        cause (BaseException | None): # 原始异常。Cause or None.
        trace_id (str | None): # 链路 ID。Trace id or None.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```

        ## Raises
        ```
        ValueError: # 错误码未登记时抛出。Raised for an unknown code.
        ```
        """
        meta = get_error_code(code)
        if meta is None:
            raise ValueError(f"unknown error code: {code}")
        self.code = code
        self.message = message if message else meta.english
        self.context: dict[str, Any] = dict(context or {})
        self.cause = cause
        self.trace_id = trace_id or ""
        self.timestamp = datetime.now(UTC).isoformat(timespec="milliseconds")
        super().__init__(f"[{code}] {self.message}")

    def to_info(self, *, level: str = "ERROR") -> dict[str, Any]:
        """
        # 转为结构化信息 / Convert to structured info

        ## Args
        ```
        level (str): # 级别，默认 ERROR。Level, default ERROR.
        ```

        ## Returns
        ```
        dict[str, Any]: # {ok, level, code, message, context, timestamp}。Structured info.
        ```
        """
        return {
            "ok": False,
            "level": level,
            "code": self.code,
            "message": self.message,
            "context": dict(self.context),
            "timestamp": self.timestamp,
        }


def wrap_exception(
    exc: BaseException,
    *,
    message: str | None = None,
    context: Mapping[str, Any] | None = None,
) -> H2Error:
    """
    # 归一化任意异常 / Normalize any exception

    H2Error 原样（或带覆盖消息/上下文重建）；其它异常包装为 H2-9003，原始异常放在 cause。
    H2Error is kept (or rebuilt with overrides); other exceptions become H2-9003 with cause set.

    ## Args
    ```
    exc (BaseException): # 待归一化异常。Exception to normalize.
    message (str | None): # 覆盖消息。Override message.
    context (Mapping[str, Any] | None): # 追加上下文。Extra context.
    ```

    ## Returns
    ```
    H2Error: # 归一化后的错误。Normalized error.
    ```
    """
    extra = dict(context or {})
    if isinstance(exc, H2Error):
        if message is None and not extra:
            return exc
        merged = dict(exc.context)
        merged.update(extra)
        return H2Error(
            exc.code,
            message if message is not None else exc.message,
            context=merged,
            cause=exc.cause if exc.cause is not None else exc,
            trace_id=exc.trace_id or None,
        )
    payload = {"exception": type(exc).__name__, "message": redact_text(str(exc))[:500]}
    payload.update(extra)
    return H2Error(
        "H2-9003",
        message if message is not None else "Unexpected error",
        context=payload,
        cause=exc,
    )


def handle(
    exc: BaseException,
    *,
    message: str | None = None,
    context: Mapping[str, Any] | None = None,
    level: str = "ERROR",
) -> dict[str, Any]:
    """
    # 处理异常并返回 info / Handle an exception and return info

    纯处理：归一化为 H2Error 后转为 info 字典；不写日志（日志由 data/LogWriter 负责）。
    Pure handling: normalizes to H2Error and returns info; performs no logging (data/LogWriter
    does the writing).

    ## Args
    ```
    exc (BaseException): # 待处理异常。Exception to handle.
    message (str | None): # 覆盖消息。Override message.
    context (Mapping[str, Any] | None): # 追加上下文。Extra context.
    level (str): # info 级别，默认 ERROR。Info level, default ERROR.
    ```

    ## Returns
    ```
    dict[str, Any]: # {ok, level, code, message, context, timestamp}。Structured info.
    ```
    """
    return wrap_exception(exc, message=message, context=context).to_info(level=level)


__all__: list[str] = ["H2Error", "handle", "wrap_exception", "ERROR_CODES"]
