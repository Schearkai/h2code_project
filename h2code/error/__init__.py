"""
# 错误体系 / Error package

统一错误基类、子类、错误码表、脱敏与异常归一化。错误语义在这里；日志落盘在 data。
Unified error base/subclasses, error code table, redaction and normalization. Error semantics
live here; log persistence lives in data.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class H2Error: # 统一错误异常。Unified error exception.
class ConfigError: # 配置错误。Configuration error.
class DataError: # 数据错误。Data error.
class ModuleError: # 模块错误。Module error.
class ProjectError: # 项目错误。Project error.
class ThreadError: # 线程错误。Thread error.
class ProcessError: # 进程错误。Process error.
class ServerError: # 服务器错误。Server error.
class KaiError: # KAI 错误。KAI error.
class LifecycleError: # 生命周期错误。Lifecycle error.
```

## Functions
```
def handle(exc, *, message=None, context=None, level="ERROR") -> dict[str, Any]:
    # 处理异常并返回 info。Handle an exception and return info.
def wrap_exception(exc, *, message=None, context=None) -> H2Error:
    # 归一化异常。Normalize an exception.
def redact_text(text) -> str:
    # 脱敏文本。Redact text.
def redact_value(value) -> Any:
    # 递归脱敏数据。Recursively redact data.
```
"""

from h2code.error.base import ERROR_CODES, H2Error, handle, wrap_exception
from h2code.error.codes import ErrorCode, get_error_code
from h2code.error.redact import REDACTED, redact_text, redact_value
from h2code.error.types import (
    ConfigError,
    DataError,
    KaiError,
    LifecycleError,
    ModuleError,
    ProcessError,
    ProjectError,
    ServerError,
    ThreadError,
)

__all__: list[str] = [
    "ERROR_CODES",
    "REDACTED",
    "ConfigError",
    "DataError",
    "ErrorCode",
    "H2Error",
    "KaiError",
    "LifecycleError",
    "ModuleError",
    "ProcessError",
    "ProjectError",
    "ServerError",
    "ThreadError",
    "get_error_code",
    "handle",
    "redact_text",
    "redact_value",
    "wrap_exception",
]
