"""
# 错误子类 / Error subclasses

按模块划分的 H2Error 子类：ConfigError/DataError/ModuleError/ProjectError/ThreadError/
ProcessError/ServerError/KaiError/LifecycleError。构造与 H2Error 一致。
Module-oriented H2Error subclasses: ConfigError/DataError/ModuleError/ProjectError/ThreadError/
ProcessError/ServerError/KaiError/LifecycleError. Construction matches H2Error.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ConfigError: # 配置错误（H2-1xxx）。Configuration error.
class DataError: # 数据错误（H2-2xxx）。Data error.
class ModuleError: # 模块错误（H2-3xxx）。Module error.
class ProjectError: # 项目错误（H2-4xxx）。Project error.
class ThreadError: # 线程错误（H2-5xxx）。Thread error.
class ProcessError: # 进程错误（H2-6xxx）。Process error.
class ServerError: # 服务器错误（H2-7xxx）。Server error.
class KaiError: # KAI 错误（H2-8xxx）。KAI error.
class LifecycleError: # 生命周期错误（H2-9xxx）。Lifecycle error.
```
"""

from __future__ import annotations

from h2code.error.base import H2Error


class ConfigError(H2Error):
    """# 配置错误（H2-1xxx）。Configuration error (H2-1xxx)."""


class DataError(H2Error):
    """# 数据错误（H2-2xxx）。Data error (H2-2xxx)."""


class ModuleError(H2Error):
    """# 模块错误（H2-3xxx）。Module error (H2-3xxx)."""


class ProjectError(H2Error):
    """# 项目错误（H2-4xxx）。Project error (H2-4xxx)."""


class ThreadError(H2Error):
    """# 线程错误（H2-5xxx）。Thread error (H2-5xxx)."""


class ProcessError(H2Error):
    """# 进程错误（H2-6xxx）。Process error (H2-6xxx)."""


class ServerError(H2Error):
    """# 服务器错误（H2-7xxx）。Server error (H2-7xxx)."""


class KaiError(H2Error):
    """# KAI 错误（H2-8xxx）。KAI error (H2-8xxx)."""


class LifecycleError(H2Error):
    """# 生命周期错误（H2-9xxx）。Lifecycle error (H2-9xxx)."""


__all__: list[str] = [
    "ConfigError",
    "DataError",
    "KaiError",
    "LifecycleError",
    "ModuleError",
    "ProcessError",
    "ProjectError",
    "ServerError",
    "ThreadError",
]
