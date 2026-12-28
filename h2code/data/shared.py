"""
# 跨进程共享状态 / Cross-process shared state

init 启动一个自定义 SyncManager；主进程与各项目子进程共享两块内存状态：
data（主进程/运行时共享数据，如 data["main"] 主进程状态）与 temp（ctx.temp，显式路径的临时数据）。
子进程通过地址 + authkey 连接；两块状态都只在内存，init 结束后消失。
init starts a custom SyncManager; the main process and project children share two in-memory states:
data (runtime-shared data such as data["main"] main state) and temp (ctx.temp, explicit-path temp
data). Children connect with address + authkey; both states are memory-only and vanish after init.
Manager 服务进程内置父进程看门狗：init 被强杀（SIGKILL/崩溃）时服务进程与 resource_tracker 会在
约 0.5 秒内自行退出，不留下孤儿 Python 进程。
The manager server runs a parent watchdog: if init is hard-killed (SIGKILL/crash), the server and
its resource_tracker exit on their own within ~0.5s, leaving no orphan Python processes.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) DATA_NAME (str): # 共享 data 映射名 "data"。Shared data mapping name.
(variable) TEMP_NAME (str): # 共享 temp 映射名 "main"。Shared temp mapping name.
```

## Classes
```
class RuntimeManager: # 带 data/temp 映射获取方法的 SyncManager。SyncManager with mapping getters.
class SharedState: # Manager + data + temp 组合。Manager + data + temp bundle.
```

## Functions
```
def start_shared_state() -> SharedState:
    # 启动 Manager 并创建 data/temp。Start manager and data/temp.
def connect_state_from_env(env=None) -> SharedState:
    # 从环境变量连接共享状态。Connect shared state from env vars.
def manager_env(shared) -> dict[str, str]:
    # 生成传给子进程的地址/authkey 环境变量。Env vars for child processes.
```

## Examples
```
from h2code.data.shared import start_shared_state

shared = start_shared_state()
shared.data["main"] = False
shared.temp.set(["sys", "pid"], 123)
shared.manager.shutdown()
```
"""

from __future__ import annotations

import ctypes
import json
import multiprocessing
import os
import sys
import threading
import time
from dataclasses import dataclass
from multiprocessing.managers import DictProxy, SyncManager
from typing import Any

from h2code.data.temp import TempStore
from h2code.error import DataError

DATA_NAME = "data"
TEMP_NAME = "main"
PARENT_WATCH_INTERVAL = 0.5
_DATA_STORES: dict[str, dict[str, Any]] = {}
_TEMP_STORES: dict[str, dict[tuple[str, ...], Any]] = {}


def _pid_alive(pid: int) -> bool:
    """# 判断 PID 是否存活（父进程看门狗用）。Whether a pid is alive for the parent watchdog."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            code = ctypes.c_ulong()
            try:
                kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            finally:
                kernel32.CloseHandle(handle)
            return code.value == 259
        except Exception:  # noqa: BLE001 - platform probe failure
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _parent_gone(parent_pid: int) -> bool:
    """# 父进程是否已退出（POSIX reparent 或 PID 探测）。Whether the parent process is gone."""
    if parent_pid <= 1:
        return True
    if os.name == "posix" and os.getppid() != parent_pid:
        return True
    return not _pid_alive(parent_pid)


def _watch_parent_in_manager(parent_pid: int) -> None:
    """
    # Manager 服务进程父进程看门狗（服务进程初始化器）/ Parent watchdog inside the manager server.

    在 Manager 服务进程内起守护线程：父进程（init）退出或被 SIGKILL 后 os._exit(0)，让
    resource_tracker 随管道关闭退出，避免硬杀 runtime 留下孤儿 multiprocessing 进程。
    Starts a daemon thread inside the manager server: once the parent (init) exits or is SIGKILLed,
    os._exit(0) lets the resource_tracker exit with the closed pipe, so a hard-killed runtime leaves
    no orphan multiprocessing processes.

    ## Args
    ```
    parent_pid (int): # 启动 Manager 的父进程 PID。Parent pid that started the manager.
    ```

    ## Returns
    ```
    None: # 无返回值（初始化器立即返回，看门狗线程常驻）。No return value (initializer returns).
    ```
    """

    def _loop() -> None:
        """# 轮询父进程存活；消失即退出。Poll parent liveness and exit once it is gone."""
        while not _parent_gone(parent_pid):
            time.sleep(PARENT_WATCH_INTERVAL)
        os._exit(0)

    threading.Thread(target=_loop, name="h2code-manager-parent-watch", daemon=True).start()


def _get_data_mapping(name: str) -> dict[str, Any]:
    """# 返回服务端共享 data 映射（在 Manager 服务进程内执行）。Return server data mapping."""
    return _DATA_STORES.setdefault(name, {})


def _get_temp_mapping(name: str) -> dict[tuple[str, ...], Any]:
    """# 返回服务端共享 temp 映射（在 Manager 服务进程内执行）。Return server temp mapping."""
    return _TEMP_STORES.setdefault(name, {})


class RuntimeManager(SyncManager):
    """# 运行时 Manager / Runtime manager"""


RuntimeManager.register("get_data_mapping", callable=_get_data_mapping, proxytype=DictProxy)
RuntimeManager.register("get_temp_mapping", callable=_get_temp_mapping, proxytype=DictProxy)


@dataclass(slots=True)
class SharedState:
    """
    # 共享状态句柄 / Shared state handle

    ## Attributes
    ```
    manager (RuntimeManager): # Manager 客户端。Manager client.
    data (MutableMapping[str, Any]): # 共享 data 映射（主进程状态等）。Shared data mapping.
    temp (TempStore): # 共享 temp 读写器。Shared temp store.
    ```
    """

    manager: RuntimeManager
    data: Any
    temp: TempStore


def _encode_address(address: Any) -> str:
    """# 编码 Manager 地址（内部）。Encode manager address (internal)."""
    return json.dumps(list(address) if isinstance(address, tuple) else address)


def _decode_address(raw: str) -> Any:
    """# 解码 Manager 地址（内部）。Decode manager address (internal)."""
    value = json.loads(raw)
    if isinstance(value, list):
        return tuple(value)
    return value


def manager_env(shared: SharedState) -> dict[str, str]:
    """
    # 生成子进程环境变量 / Build child-process env vars

    ## Args
    ```
    shared (SharedState): # 共享状态句柄。Shared state handle.
    ```

    ## Returns
    ```
    dict[str, str]: # H2CODE_MANAGER_ADDRESS / H2CODE_MANAGER_AUTHKEY。Manager env vars.
    ```
    """
    authkey = shared.manager._authkey  # noqa: SLF001 - authkey is required to connect workers
    if authkey is None:
        raise DataError(
            "H2-9001", "Runtime lifecycle error", context={"reason": "manager has no authkey"}
        )
    return {
        "H2CODE_MANAGER_ADDRESS": _encode_address(shared.manager.address),
        "H2CODE_MANAGER_AUTHKEY": authkey.hex(),
    }


def start_shared_state() -> SharedState:
    """
    # 启动共享状态 / Start shared state

    ## Returns
    ```
    SharedState: # 已启动的 Manager、data 与 temp。Started manager, data and temp.
    ```
    """
    # Python 3.14 on POSIX defaults to forkserver; WSL1 fails to rebuild AF_UNIX sockets from fds.
    # Use spawn explicitly (already the Windows/macOS default) so Linux/WSL1 behave consistently.
    manager = RuntimeManager(ctx=multiprocessing.get_context("spawn"))
    manager.start(initializer=_watch_parent_in_manager, initargs=(os.getpid(),))
    data = manager.get_data_mapping(DATA_NAME)
    temp = TempStore(manager.get_temp_mapping(TEMP_NAME))
    return SharedState(manager=manager, data=data, temp=temp)


def connect_state_from_env(env: dict[str, str] | None = None) -> SharedState:
    """
    # 从环境变量连接共享状态 / Connect shared state from env

    ## Args
    ```
    env (dict[str, str] | None): # 环境；None 用 os.environ。Env or None.
    ```

    ## Returns
    ```
    SharedState: # 已连接的 Manager、data 与 temp。Connected manager, data and temp.
    ```

    ## Raises
    ```
    DataError: # 环境变量缺失/连接失败（H2-9001）。Missing env or connect failure (H2-9001).
    ```
    """
    source = os.environ if env is None else env
    raw_address = source.get("H2CODE_MANAGER_ADDRESS")
    raw_key = source.get("H2CODE_MANAGER_AUTHKEY")
    if not raw_address or not raw_key:
        raise DataError(
            "H2-9001",
            "Runtime lifecycle error",
            context={"reason": "shared state manager env missing"},
        )
    try:
        authkey = bytes.fromhex(raw_key)
        address = _decode_address(raw_address)
        manager = RuntimeManager(address=address, authkey=authkey)
        manager.connect()
        data = manager.get_data_mapping(DATA_NAME)
        temp = TempStore(manager.get_temp_mapping(TEMP_NAME))
        return SharedState(manager=manager, data=data, temp=temp)
    except DataError:
        raise
    except Exception as exc:  # noqa: BLE001 - connection boundary
        raise DataError(
            "H2-9001",
            "Runtime lifecycle error",
            context={"reason": "shared state connect failed"},
            cause=exc,
        ) from exc


__all__: list[str] = [
    "DATA_NAME",
    "TEMP_NAME",
    "RuntimeManager",
    "SharedState",
    "connect_state_from_env",
    "manager_env",
    "start_shared_state",
]
