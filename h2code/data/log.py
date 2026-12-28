"""
# 日志写入器 / Log writer (ctx.log)

ctx.log 的后端，三处去向（对齐旧版语义）：
- 控制台：始终输出所有级别（DEBUG/INFO/WARNING/ERROR/CRITICAL），与 debug 无关；
- temp 环形缓存：temp['sys','log'] 始终保存所有级别，满 300 条裁剪为最后 150 条；
- SQLite：data['sys','log']（project/sys/data/log.sqlite3，单库单表）；debug 关闭（默认）只落
  WARNING/ERROR/CRITICAL，debug 开启落全部级别。debug 运行期由 temp['sys','debug'] 控制（缺省回退
  构造参数）；warning/error/critical 经 error 归一化并返回 info；info/debug 返回 None。
Backend of ctx.log with three destinations: console always echoes all levels; the temp ring always
keeps all levels (cap 300 -> last 150); SQLite persists WARNING+ by default and all levels in debug.
warning/error/critical are normalized by error and return info; info/debug return None.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) LEVELS (tuple[str, ...]): # 支持的日志级别。Supported log levels.
(variable) LEVEL_ICONS (dict[str, str]): # 级别到控制台图标。Level -> console icon.
(variable) TEMP_LOG_LIMIT (int): # temp 日志环触发裁剪的条数（300）。Ring trim threshold.
(variable) TEMP_LOG_KEEP (int): # 裁剪后保留的条数（150）。Rows kept after trim.
(variable) TRACEBACK_MAX_CHARS (int): # 错误堆栈日志最大字符数（8000）。Max traceback chars logged.
```

## Classes
```
class LogWriter: # 日志写入器（控制台 + SQLite）。Log writer (console + SQLite).
```

## Examples
```
from pathlib import Path
from h2code.data.log import LogWriter
from h2code.data.manager import DataManager

manager = DataManager(Path("./h2root"))
log = LogWriter(manager, project="init")
info = log.error("boom")
info["ok"]
# 返回: False
```
"""

from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
import traceback
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, TextIO

from h2code.data.manager import DataManager
from h2code.error import H2Error, redact_text, redact_value, wrap_exception


def _json_safe(value: Any) -> Any:
    """# 把任意值转为可 JSON 序列化副本（内部）。Convert any value into a JSON-safe copy (internal)."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return str(value)


def _truncate_traceback(text: str) -> str:
    """# 截断过长堆栈（保留头尾）。Truncate an overlong traceback (keep head and tail)."""
    if len(text) <= TRACEBACK_MAX_CHARS:
        return text
    head = TRACEBACK_MAX_CHARS // 3
    tail = TRACEBACK_MAX_CHARS - head - 80
    return text[:head] + "\n... [traceback truncated] ...\n" + text[-tail:]


_SECRET_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "credential",
    "csrf",
    "api_key",
    "apikey",
    "private",
    "master_key",
)


def _secret_values(value: Any, out: list[str]) -> None:
    """# 收集敏感字段的原始值用于日志正文擦除（内部）。Collect raw secret values for scrubbing."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            if any(part in str(key).lower() for part in _SECRET_PARTS):
                if isinstance(item, str) and len(item) >= 3:
                    out.append(item)
                elif isinstance(item, (int, float)) and not isinstance(item, bool):
                    out.append(str(item))
            else:
                _secret_values(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _secret_values(item, out)


def _scrub_secrets(text: str, secrets: list[str]) -> str:
    """# 用 context 中的敏感原值擦除日志正文（内部）。Scrub known secret values from text."""
    for secret in secrets:
        text = text.replace(secret, "[REDACTED]")
    return redact_text(text)


def _source_file(filename: str, root: Any) -> str:
    """# 堆栈文件优先转运行根相对路径。Render frame files relative to the runtime root."""
    name = str(filename or "")
    if not name or name.startswith("<"):
        return name
    root_text = str(root or "")
    if not root_text:
        return name
    try:
        relative = os.path.relpath(os.path.abspath(name), os.path.abspath(root_text))
    except ValueError:
        return name
    if relative in {".", ".."} or relative.startswith(".." + os.sep):
        return name
    return relative.replace(os.sep, "/")


def _location_fields(frames: list[Any], root: Any, source: str) -> dict[str, Any]:
    """# 由两帧生成出错点与上一调用帧字段。Build compact origin/caller fields."""
    if not frames:
        return {}
    origin = frames[-1]
    fields: dict[str, Any] = {
        "location_source": source,
        "error_file": _source_file(str(origin.filename), root),
        "error_line": int(origin.lineno),
        "error_function": str(origin.name),
    }
    if len(frames) >= 2:
        caller = frames[-2]
        fields["caller_file"] = _source_file(str(caller.filename), root)
        fields["caller_line"] = int(caller.lineno)
        fields["caller_function"] = str(caller.name)
    return fields


def _exception_location(error: Any, root: Any) -> dict[str, Any]:
    """# 提取异常抛出点及其上一调用帧；非异常对象返回空。Extract exception origin/caller."""
    tb = getattr(error, "__traceback__", None) if isinstance(error, BaseException) else None
    if tb is None:
        return {}
    return _location_fields(traceback.extract_tb(tb), root, "traceback")


def _log_call_location(root: Any) -> dict[str, Any]:
    """# 无异常日志的调用点及其上一帧（跳过日志模块内部帧）。Log call-site location."""
    here = os.path.abspath(__file__)
    frames = [
        frame
        for frame in traceback.extract_stack()
        if os.path.abspath(frame.filename) != here
    ]
    return _location_fields(frames, root, "log_call")


def _error_detail(
    error: Any,
    *,
    include_traceback: bool = True,
    context: Mapping[str, Any] | None = None,
    root: Any = None,
) -> dict[str, Any]:
    """# 提取异常明细（类型/消息/原因/堆栈/位置，敏感值擦除）。Extract structured exception detail."""
    secrets: list[str] = []
    _secret_values(context or {}, secrets)
    secrets = sorted({item for item in secrets if item}, key=len, reverse=True)
    if not isinstance(error, BaseException):
        detail: dict[str, Any] = {"error_type": type(error).__name__}
        text = _scrub_secrets(str(error), secrets)[:1000]
        if text:
            detail["error_message"] = text
        return detail
    detail = {"error_type": type(error).__name__}
    text = str(error)
    if text:
        detail["error_message"] = _scrub_secrets(text, secrets)[:1000]
    cause = (
        getattr(error, "cause", None)
        or getattr(error, "__cause__", None)
        or getattr(error, "__context__", None)
    )
    if cause is not None:
        detail["cause_type"] = type(cause).__name__
        cause_text = str(cause)
        if cause_text:
            detail["cause_message"] = _scrub_secrets(cause_text, secrets)[:1000]
    for key, value in _exception_location(error, root).items():
        detail.setdefault(key, value)
    tb = getattr(error, "__traceback__", None)
    if include_traceback and tb is not None:
        try:
            raw = "".join(traceback.format_exception(type(error), error, tb))
        except Exception:  # noqa: BLE001 - logging detail must never fail
            raw = ""
        if raw:
            detail["traceback"] = _truncate_traceback(_scrub_secrets(raw, secrets))
    return detail


TRACEBACK_MAX_CHARS = 8000
LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
# temp 环形缓存（所有级别，默认 300 条触发裁剪为最后 150 条；与旧版 sys_log/log 对齐）。
TEMP_LOG_LIMIT = 300
TEMP_LOG_KEEP = 150
LEVEL_ICONS: dict[str, str] = {
    "DEBUG": "🔍",
    "INFO": "📖",
    "WARNING": "⚠️",
    "ERROR": "❌",
    "CRITICAL": "💀",
}


class LogWriter:
    """
    # 日志写入器 / Log writer

    写入 data['sys','log'] + 控制台；warning/error/critical 返回 info；线程安全（控制台锁）。
    Writes data['sys','log'] + console; warning/error/critical return info; console lock.

    ## Examples
    ```
    from pathlib import Path
    from h2code.data.log import LogWriter
    from h2code.data.manager import DataManager

    log = LogWriter(DataManager(Path("./h2root")), project="init")
    log.info("ready")
    # 返回: None
    ```
    """

    def __init__(
        self,
        manager: DataManager,
        *,
        project: str = "init",
        stream: TextIO | None = None,
        console: bool = True,
        debug: bool = False,
    ) -> None:
        """
        # 构造日志写入器 / Construct the log writer

        ## Args
        ```
        manager (DataManager): # 数据管理器。Data manager.
        project (str): # 默认来源项目。Default source project.
        stream (TextIO | None): # 控制台输出流；None 用 stdout。Console stream or None.
        console (bool): # 是否输出控制台。Whether to echo to console.
        debug (bool): # 是否把 DEBUG/INFO 也落库（默认 False；运行期优先读 temp['sys','debug']；
            # 控制台与 temp 环形缓存始终记录所有级别）。
            # Whether DEBUG/INFO persist to SQLite (default False; runtime prefers
            # temp['sys','debug']; console + temp ring always keep all levels).
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self._manager = manager
        self._project = project
        self._stream = stream
        self._console = console
        self._debug = bool(debug)
        self._console_lock = threading.Lock()

    @property
    def project(self) -> str:
        """# 默认来源项目。Default source project."""
        return self._project

    def _debug_active(self) -> bool:
        """# 运行期 debug 开关：优先共享 temp，缺省回退构造参数。Runtime debug flag."""
        try:
            value = self._manager.temp.get(["sys", "debug"], None)
        except Exception:  # noqa: BLE001 - logging must never fail
            return self._debug
        if value is None:
            return self._debug
        return bool(value)

    def _render(
        self,
        level: str,
        message: str,
        *,
        code: str | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> str:
        """# 生成控制台行（内部）。Render a console line (internal)."""
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        icon = LEVEL_ICONS.get(level, "📖")
        line = f"{stamp} | {icon} [{level}] {message}"
        payload: dict[str, Any] = {}
        if code is not None:
            payload["code"] = code
        if context:
            payload.update(dict(context))
        if payload:
            try:
                line += " " + json.dumps(payload, ensure_ascii=False, sort_keys=True)
            except TypeError, ValueError:
                line += " " + str(payload)
        return line

    def _echo(self, line: str) -> None:
        """# 写控制台（内部，失败忽略）。Write console (internal; failures ignored)."""
        if not self._console:
            return
        stream = self._stream if self._stream is not None else sys.stdout
        with self._console_lock:
            try:
                stream.write(line + "\n")
                stream.flush()
            except UnicodeEncodeError:
                # Windows 重定向/GBK 控制台无法编码 emoji；降级 replace，保留中文与整行日志（不能整行丢）。
                encoding = getattr(stream, "encoding", None) or "utf-8"
                try:
                    safe = line.encode(encoding, errors="replace").decode(
                        encoding, errors="replace"
                    )
                    stream.write(safe + "\n")
                    stream.flush()
                except OSError, ValueError:
                    pass
            except OSError, ValueError:
                pass

    def _append(self, row: Mapping[str, Any]) -> None:
        """# 追加日志行（内部；日志失败不影响业务）。Append log row (internal; best effort)."""
        try:
            self._manager.append_log(row)
        except Exception:  # noqa: BLE001 - logging must never break business
            pass

    def _remember(self, row: Mapping[str, Any]) -> None:
        """# 追加到共享 temp 日志环（所有级别，独立于 debug/落库；内部）。Remember in temp ring (internal)."""
        try:
            temp = self._manager.temp
            history = temp.get(["sys", "log"], [])
            entries = list(history) if isinstance(history, list) else []
            entries.append(
                {
                    "ts": row.get("ts"),
                    "level": row.get("level"),
                    "project": row.get("project"),
                    "pid": row.get("pid"),
                    "thread": row.get("thread"),
                    "message": row.get("message"),
                    "context": row.get("context"),
                    "code": row.get("code"),
                    "trace_id": row.get("trace_id"),
                }
            )
            if len(entries) >= TEMP_LOG_LIMIT:
                entries = entries[-TEMP_LOG_KEEP:]
            temp.set(["sys", "log"], entries)
        except Exception:  # noqa: BLE001 - logging ring must never break business
            pass

    def _emit(
        self,
        level: str,
        message: str,
        *,
        error: BaseException | None = None,
        code: str | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """# 写入一条日志（内部）。Write one log record (internal)."""
        level_name = level.upper()
        if level_name not in LEVELS:
            raise ValueError(f"unknown log level: {level}")
        extra = dict(context or {})
        if error is not None and (
            level_name in {"ERROR", "CRITICAL"}
            or not isinstance(error, H2Error)
            or getattr(error, "cause", None) is not None
        ):
            for key, value in _error_detail(
                error, context=extra, root=self._manager.root
            ).items():
                extra.setdefault(key, value)
        if level_name in {"ERROR", "CRITICAL"} and "error_file" not in extra:
            for key, value in _log_call_location(self._manager.root).items():
                extra.setdefault(key, value)
        extra_redacted = _json_safe(redact_value(extra))
        now = time.time()
        row: dict[str, Any] = {
            "ts": now,
            "level": level_name,
            "project": self._project,
            "pid": os.getpid(),
            "thread": threading.current_thread().name,
            "message": redact_text(str(message)),
            "context": extra_redacted,
            "code": code,
            "trace_id": "",
        }
        info: dict[str, Any] | None = None
        if level_name in {"WARNING", "ERROR", "CRITICAL"}:
            if error is not None:
                err = wrap_exception(error, message=message or None, context=extra)
            elif code is not None:
                err = H2Error(code, message or None, context=extra)
            elif level_name in {"ERROR", "CRITICAL"}:
                err = H2Error("H2-9003", message or None, context=extra)
            else:
                err = None
            if err is not None:
                safe_context = _json_safe(redact_value(err.context))
                info = err.to_info(level=level_name)
                info["context"] = safe_context
                row["message"] = redact_text(err.message)
                row["context"] = safe_context
                row["code"] = err.code
                row["trace_id"] = err.trace_id
                self._echo(
                    self._render(level_name, row["message"], code=err.code, context=safe_context)
                )
            else:
                stamp = datetime.now(UTC).isoformat(timespec="milliseconds")
                info = {
                    "ok": False,
                    "level": level_name,
                    "code": None,
                    "message": str(message),
                    "context": extra_redacted,
                    "timestamp": stamp,
                }
                self._echo(self._render(level_name, row["message"], context=extra_redacted))
        else:
            self._echo(self._render(level_name, row["message"], code=code, context=extra_redacted))
        self._remember(row)
        if level_name in {"DEBUG", "INFO"} and not self._debug_active():
            return info
        row["context"] = json.dumps(row["context"], ensure_ascii=False, allow_nan=False)
        self._append(row)
        return info

    def debug(self, message: str, **context: object) -> None:
        """# 写 DEBUG 日志，返回 None。Write a DEBUG log; returns None."""
        self._emit("DEBUG", message, context=context)

    def info(self, message: str, **context: object) -> None:
        """# 写 INFO 日志，返回 None。Write an INFO log; returns None."""
        self._emit("INFO", message, context=context)

    def warning(
        self,
        message: str,
        *,
        error: BaseException | None = None,
        code: str | None = None,
        **context: object,
    ) -> dict[str, Any]:
        """
        # 写 WARNING 日志并返回 info / Write WARNING and return info

        ## Args
        ```
        message (str): # 消息。Message.
        error (BaseException | None): # 关联异常。Related exception.
        code (str | None): # 错误码。Error code.
        **context (object): # 附加上下文。Extra context.
        ```

        ## Returns
        ```
        dict[str, Any]: # 结构化 info。Structured info.
        ```
        """
        info = self._emit("WARNING", message, error=error, code=code, context=context)
        return info if info is not None else {}

    def error(
        self,
        message: str,
        *,
        error: BaseException | None = None,
        code: str | None = None,
        **context: object,
    ) -> dict[str, Any]:
        """
        # 写 ERROR 日志并返回 info / Write ERROR and return info

        ## Args
        ```
        message (str): # 消息。Message.
        error (BaseException | None): # 关联异常。Related exception.
        code (str | None): # 错误码。Error code.
        **context (object): # 附加上下文。Extra context.
        ```

        ## Returns
        ```
        dict[str, Any]: # 结构化 info。Structured info.
        ```
        """
        info = self._emit("ERROR", message, error=error, code=code, context=context)
        return info if info is not None else {}

    def critical(
        self,
        message: str,
        *,
        error: BaseException | None = None,
        code: str | None = None,
        **context: object,
    ) -> dict[str, Any]:
        """
        # 写 CRITICAL 日志并返回 info / Write CRITICAL and return info

        ## Args
        ```
        message (str): # 消息。Message.
        error (BaseException | None): # 关联异常。Related exception.
        code (str | None): # 错误码。Error code.
        **context (object): # 附加上下文。Extra context.
        ```

        ## Returns
        ```
        dict[str, Any]: # 结构化 info。Structured info.
        ```
        """
        info = self._emit("CRITICAL", message, error=error, code=code, context=context)
        return info if info is not None else {}

    def log(
        self,
        level: str,
        message: str,
        *,
        error: BaseException | None = None,
        code: str | None = None,
        **context: object,
    ) -> dict[str, Any] | None:
        """
        # 写指定级别日志 / Write a log at an explicit level

        ## Args
        ```
        level (str): # 级别名。Level name.
        message (str): # 消息。Message.
        error (BaseException | None): # 关联异常。Related exception.
        code (str | None): # 错误码。Error code.
        **context (object): # 附加上下文。Extra context.
        ```

        ## Returns
        ```
        dict[str, Any] | None: # warning/error/critical 返回 info；info/debug 返回 None。
            # Info for warning/error/critical; None for info/debug.
        ```
        """
        return self._emit(level, message, error=error, code=code, context=context)

    def tail(
        self,
        limit: int = 100,
        *,
        level: str | None = None,
        project: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        # 读取最近日志 / Read recent logs

        ## Args
        ```
        limit (int): # 最多条数。Max rows.
        level (str | None): # 级别过滤。Level filter.
        project (str | None): # 来源项目过滤。Project filter.
        ```

        ## Returns
        ```
        list[dict[str, Any]]: # 旧→新排列的最近日志。Recent rows, oldest to newest.
        ```
        """
        rows = self._manager.read_logs(limit=limit, level=level, project=project, newest_first=True)
        rows.reverse()
        return rows
