"""
# 线程管理器 / Thread manager

具名线程的启动、查询与停止（通过 stop_event + join）；不强制杀线程；重复名称报 H2-5001。
Starts, queries and stops named threads (stop_event + join); never force-kills threads; duplicate
names raise H2-5001.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ManagedThread: # 具名线程与停止事件。Named thread with stop event.
class ThreadManager: # 线程管理器。Thread manager.
```

## Examples
```
from h2code.thread import ThreadManager

manager = ThreadManager()
handle = manager.run("demo", lambda: None)
handle.thread.join(2)
manager.stop_all()
```
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from h2code.error import ThreadError


@dataclass(slots=True)
class ManagedThread:
    """
    # 具名线程记录 / Named thread record

    ## Attributes
    ```
    name (str): # 线程名。Thread name.
    thread (threading.Thread): # 线程对象。Thread object.
    stop_event (threading.Event): # 停止事件。Stop event.
    ```
    """

    name: str
    thread: threading.Thread
    stop_event: threading.Event = field(default_factory=threading.Event)


class ThreadManager:
    """
    # 线程管理器 / Thread manager

    ## Examples
    ```
    from h2code.thread import ThreadManager

    manager = ThreadManager()
    manager.run("demo", lambda: None).thread.join(2)
    manager.count()
    # 返回: 1
    ```
    """

    def __init__(self, *, default_timeout: float = 5.0) -> None:
        """
        # 构造线程管理器 / Construct the thread manager

        ## Args
        ```
        default_timeout (float): # 默认 join 超时秒。Default join timeout seconds.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.default_timeout = default_timeout
        self._threads: dict[str, ManagedThread] = {}
        self._lock = threading.RLock()

    def run(
        self,
        name: str,
        target: Callable[..., Any],
        *,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        daemon: bool = True,
    ) -> ManagedThread:
        """
        # 启动具名线程 / Start a named thread

        ## Args
        ```
        name (str): # 唯一线程名。Unique thread name.
        target (Callable[..., Any]): # 线程函数。Thread target.
        args (tuple[Any, ...]): # 位置参数。Positional args.
        kwargs (dict[str, Any] | None): # 关键字参数。Keyword args.
        daemon (bool): # 是否守护线程。Daemon flag.
        ```

        ## Returns
        ```
        ManagedThread: # 线程记录。Thread record.
        ```

        ## Raises
        ```
        ThreadError: # 名称重复或启动失败（H2-5001）。Duplicate name/start failure (H2-5001).
        ```
        """
        if not isinstance(name, str) or not name:
            raise ThreadError("H2-5001", "Thread failure", context={"reason": "empty thread name"})
        if not callable(target):
            raise ThreadError(
                "H2-5001", "Thread failure", context={"name": name, "reason": "target"}
            )
        with self._lock:
            existing = self._threads.get(name)
            if existing is not None and existing.thread.is_alive():
                raise ThreadError(
                    "H2-5001", "Thread failure", context={"name": name, "reason": "duplicate"}
                )
            stop_event = threading.Event()
            call_kwargs = dict(kwargs or {})
            thread = threading.Thread(
                target=target,
                args=args,
                kwargs=call_kwargs,
                name=name,
                daemon=daemon,
            )
            handle = ManagedThread(name=name, thread=thread, stop_event=stop_event)
            self._threads[name] = handle
            try:
                thread.start()
            except RuntimeError as exc:
                self._threads.pop(name, None)
                raise ThreadError(
                    "H2-5001", "Thread failure", context={"name": name}, cause=exc
                ) from exc
            return handle

    def event(self, name: str) -> threading.Event:
        """
        # 获取线程停止事件 / Get a thread stop event

        ## Args
        ```
        name (str): # 线程名。Thread name.
        ```

        ## Returns
        ```
        threading.Event: # 停止事件。Stop event.
        ```

        ## Raises
        ```
        ThreadError: # 线程不存在（H2-5001）。Unknown thread (H2-5001).
        ```
        """
        with self._lock:
            handle = self._threads.get(name)
        if handle is None:
            raise ThreadError(
                "H2-5001", "Thread failure", context={"name": name, "reason": "unknown"}
            )
        return handle.stop_event

    def get(self, name: str) -> ManagedThread | None:
        """# 获取线程记录。Get a thread record."""
        with self._lock:
            return self._threads.get(name)

    def names(self) -> list[str]:
        """# 列出线程名。List thread names."""
        with self._lock:
            return sorted(self._threads)

    def is_alive(self, name: str) -> bool:
        """# 线程是否存活。Whether a thread is alive."""
        handle = self.get(name)
        return bool(handle is not None and handle.thread.is_alive())

    def count(self) -> int:
        """# 线程记录数。Number of thread records."""
        with self._lock:
            return len(self._threads)

    def stop(self, name: str, timeout: float | None = None) -> bool:
        """
        # 停止单个线程 / Stop one thread

        置停止事件并 join；返回线程是否已结束（超时则 False）。不强制杀线程。
        Sets the stop event and joins; returns whether the thread ended (False on timeout). Never
        force-kills a thread.

        ## Args
        ```
        name (str): # 线程名。Thread name.
        timeout (float | None): # join 超时；None 用默认。Join timeout or default.
        ```

        ## Returns
        ```
        bool: # 是否已结束。Whether ended.
        ```
        """
        handle = self.get(name)
        if handle is None:
            return False
        handle.stop_event.set()
        handle.thread.join(self.default_timeout if timeout is None else timeout)
        return not handle.thread.is_alive()

    def stop_all(self, timeout: float | None = None) -> dict[str, bool]:
        """
        # 停止全部线程 / Stop all threads

        ## Args
        ```
        timeout (float | None): # 每个线程 join 超时。Per-thread join timeout.
        ```

        ## Returns
        ```
        dict[str, bool]: # 线程名 -> 是否结束。Name -> whether ended.
        ```
        """
        return {name: self.stop(name, timeout) for name in self.names()}


__all__: list[str] = ["ManagedThread", "ThreadManager"]
