"""
# 线程管理 / Thread package

具名线程管理：ThreadManager/ManagedThread；通过 stop_event + join 停止，不强制杀线程。
Named thread management: ThreadManager/ManagedThread; stops via stop_event + join, never
force-kills.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ManagedThread: # 具名线程与停止事件。Named thread with stop event.
class ThreadManager: # 线程管理器。Thread manager.
```

## Functions
```
（无公开模块级函数 / No public module-level functions）
```
"""

from h2code.thread.manager import ManagedThread, ThreadManager

__all__: list[str] = ["ManagedThread", "ThreadManager"]
