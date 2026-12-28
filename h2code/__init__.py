"""
# h2code 框架包 / h2code framework package

h2code 运行时与项目框架：error、data、kai、module、process、runtime、server、thread；
init.py 只是薄入口，运行时业务在 runtime 子包（config/context 也在 runtime 内）。server 提供
HTTP/API/WS/TCP/UDP/STCP 服务端、MQTT 3.1.1 broker、IoT hub 与可选 CORS。
h2code runtime and project framework: error, data, kai, module, process, runtime, server and
thread; init.py is a thin launcher and runtime business lives in the runtime subpackage
(including config/context). server provides HTTP/API/WS/TCP/UDP/STCP servers, an MQTT 3.1.1
broker, the IoT hub and optional CORS.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) __version__ (str): # 框架版本。Framework version.
```

## Classes
```
class H2Error: # 统一错误基类。Unified error base.
class DataManager: # SQLite 数据管理器。SQLite data manager.
class LogWriter: # 日志写入器。Log writer.
class TempStore: # 临时数据存储。Temporary store.
class InstanceLock: # 单实例锁。Single-instance lock.
```

## Functions
```
def handle(exc, *, message=None, context=None, level="ERROR") -> dict[str, Any]:
    # 处理异常并返回 info。Handle an exception and return info.
```
"""

__version__ = "0.5.1"

from h2code.data import LEVELS, DataManager, LogWriter, TempStore
from h2code.error import (
    ERROR_CODES,
    ConfigError,
    DataError,
    ErrorCode,
    H2Error,
    KaiError,
    LifecycleError,
    ModuleError,
    ProcessError,
    ProjectError,
    ServerError,
    ThreadError,
    handle,
    wrap_exception,
)
from h2code.kai import (
    decrypt_bytes,
    decrypt_file,
    decrypt_text,
    encrypt_bytes,
    encrypt_file,
    encrypt_text,
)
from h2code.module import ModuleLoader
from h2code.process import InstanceLock, ProjectSupervisor, RuntimeSupervisor
from h2code.runtime.config import ProjectConfig, load_project_config  # noqa: E402
from h2code.runtime.context import ProjectContext  # noqa: E402
from h2code.server import (
    ApiServer,
    HttpServer,
    IotDevice,
    IotHub,
    IotMessage,
    MqttServer,
    Request,
    Response,
    ServerManager,
    SseEvent,
    StcpServer,
    TcpServer,
    UdpServer,
    WsServer,
)
from h2code.thread import ThreadManager

__all__: list[str] = [
    "ERROR_CODES",
    "LEVELS",
    "ApiServer",
    "HttpServer",
    "IotDevice",
    "IotHub",
    "IotMessage",
    "MqttServer",
    "Request",
    "Response",
    "ServerManager",
    "SseEvent",
    "StcpServer",
    "TcpServer",
    "UdpServer",
    "WsServer",
    "ConfigError",
    "DataError",
    "DataManager",
    "ErrorCode",
    "H2Error",
    "InstanceLock",
    "KaiError",
    "LifecycleError",
    "LogWriter",
    "ModuleError",
    "ModuleLoader",
    "ProcessError",
    "ProjectConfig",
    "ProjectContext",
    "ProjectError",
    "ProjectSupervisor",
    "RuntimeSupervisor",
    "ServerError",
    "TempStore",
    "ThreadError",
    "ThreadManager",
    "__version__",
    "decrypt_bytes",
    "decrypt_file",
    "decrypt_text",
    "encrypt_bytes",
    "encrypt_file",
    "encrypt_text",
    "handle",
    "load_project_config",
    "wrap_exception",
]
