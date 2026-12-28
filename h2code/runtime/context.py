"""
# 项目上下文 / Project context

项目子进程内组装并传给入口：ctx.data / ctx.temp / ctx.log / ctx.module / ctx.thread /
ctx.errors / ctx.config / ctx.paths。入口契约：__init__(self, ctx, **kwargs)；
本模块不持有项目入口生命周期（由 worker/runner 负责）。
Assembled inside a project child process and passed to the entry: ctx.data / ctx.temp / ctx.log /
ctx.module / ctx.thread / ctx.errors / ctx.config / ctx.paths. Entry contract:
__init__(self, ctx, **kwargs); project entry lifecycle is owned by worker/runner, not here.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ContextPaths: # 项目路径集合。Project path set.
class ErrorHandler: # ctx.errors：异常归一化+写日志+返回 info。Error normalization/log/info.
class ProjectContext: # 项目上下文。Project context.
```

## Examples
```
from pathlib import Path
from h2code.runtime.context import ProjectContext

# 通常由 worker 构造；测试可配合 DataManager/LogWriter/ModuleLoader/TempStore 使用。
```
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from h2code.data import DataManager, LogWriter, TempStore
from h2code.error import redact_value, wrap_exception
from h2code.module import ModuleLoader
from h2code.runtime.config import ProjectConfig
from h2code.server.iot import IotHub
from h2code.thread import ThreadManager


@dataclass(frozen=True, slots=True)
class ContextPaths:
    """
    # 项目路径集合 / Project path set

    ## Attributes
    ```
    root (Path): # 运行根。Runtime root.
    project_dir (Path): # project/<id>/。Project directory.
    data_dir (Path): # project/<id>/data/。Data directory.
    ```
    """

    root: Path
    project_dir: Path
    data_dir: Path


class ErrorHandler:
    """
    # 上下文错误处理 / Context error handler

    调用 error.handle 归一化异常，再写入 ctx.log，返回 info 字典；不吞掉调用方后续逻辑。
    Normalizes through error.handle, writes ctx.log, and returns info; does not swallow caller
    control flow.

    ## Examples
    ```
    from h2code.runtime.context import ErrorHandler

    # info = ErrorHandler(ctx).handle(ValueError("x"))
    ```
    """

    def __init__(self, ctx: ProjectContext) -> None:
        """# 构造错误处理器。Construct the error handler."""
        self._ctx = ctx

    def handle(
        self,
        exc: BaseException,
        *,
        message: str | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        # 处理异常并记录 / Handle an exception and log it

        ## Args
        ```
        exc (BaseException): # 异常。Exception.
        message (str | None): # 覆盖消息。Override message.
        context (Mapping[str, Any] | None): # 附加上下文。Extra context.
        ```

        ## Returns
        ```
        dict[str, Any]: # 结构化 info。Structured info.
        ```
        """
        err = wrap_exception(exc, message=message, context=context)
        info = err.to_info(level="ERROR")
        info["context"] = redact_value(info["context"])
        self._ctx.log.error(err.message, error=err)
        return info


class ProjectContext:
    """
    # 项目上下文 / Project context

    ## Attributes
    ```
    root (Path): # 运行根。Runtime root.
    project_id (str): # 项目 ID。Project id.
    config (ProjectConfig): # 项目配置。Project config.
    project (ProjectConfig): # 项目配置别名。Alias of config.
    settings (dict[str, Any]): # settings。Settings.
    paths (ContextPaths): # 路径集合。Paths.
    data (DataManager): # 持久数据。Persistent data.
    temp (TempStore): # 临时数据。Temp data.
    log (LogWriter): # 项目日志（写 sys/log）。Project logger.
    module (ModuleLoader): # 模块加载器。Module loader.
    thread (ThreadManager): # 线程管理器。Thread manager.
    errors (ErrorHandler): # 错误处理。Error handler.
    servers (list[dict[str, Any]]): # 已启动服务器信息（runner 写入）。Started server info (runner-set).
    server_manager (Any): # 服务器管理器（runner 写入）。Server manager (runner-set).
    iot (IotHub): # 进程内 IoT 设备/主题中心。In-process IoT hub.
    debug (bool): # 是否 debug 模式（init --debug/H2CODE_DEBUG；ctx.temp['sys','debug']）。
        # Whether debug mode is enabled.
    ```

    ## Examples
    ```
    from h2code.runtime.context import ProjectContext

    ctx = ProjectContext(root=root, config=config, data=data, temp=temp, log=log, module=module)
    ctx.data.set(["demo", "state", "ok"], True)
    ```
    """

    def __init__(
        self,
        *,
        root: str | Path,
        config: ProjectConfig,
        data: DataManager,
        temp: TempStore,
        log: LogWriter,
        module: ModuleLoader,
        thread: ThreadManager | None = None,
    ) -> None:
        """
        # 构造项目上下文 / Construct the project context

        ## Args
        ```
        root (str | Path): # 运行根。Runtime root.
        config (ProjectConfig): # 项目配置。Project config.
        data (DataManager): # 数据管理器。Data manager.
        temp (TempStore): # 临时存储。Temp store.
        log (LogWriter): # 日志写入器。Log writer.
        module (ModuleLoader): # 模块加载器。Module loader.
        thread (ThreadManager | None): # 线程管理器；None 自动创建。Thread manager.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.root = Path(root).resolve()
        self.project_id = config.id
        self.config = config
        self.project = config
        self.settings = dict(config.settings)
        project_dir = self.root / "project" / config.id
        self.paths = ContextPaths(
            root=self.root,
            project_dir=project_dir,
            data_dir=project_dir / "data",
        )
        self.project_dir = self.paths.project_dir
        self.data_dir = self.paths.data_dir
        self.data = data
        self.temp = temp
        self.log = log
        self.module = module
        self.thread = thread if thread is not None else ThreadManager()
        self.errors = ErrorHandler(self)
        self.servers: list[dict[str, Any]] = []
        self.server_manager: Any = None
        self.iot = IotHub(log=self.log)
        self.debug = bool(temp.get(["sys", "debug"], False))
        self._closed = False
        self._lock = threading.RLock()

    def close(self, *, timeout: float = 1.0) -> None:
        """
        # 结束上下文资源 / Close context resources

        停止线程（置停止事件+join，最多 timeout 秒）；不关闭共享 data/temp。幂等。
        Stops threads (stop_event + join, bounded by timeout seconds); does not close shared
        data/temp. Idempotent.

        ## Args
        ```
        timeout (float): # 每线程 join 超时秒；默认 1.0。Per-thread join timeout; default 1.0.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self.thread.stop_all(timeout=timeout)


__all__: list[str] = ["ContextPaths", "ErrorHandler", "ProjectContext"]
