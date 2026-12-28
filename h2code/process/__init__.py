"""
# 进程与锁 / Process package

项目子进程管理、runner、退出分类/退避、跨平台进程树清理与单实例锁。
Project child process management, runner, exit classification/backoff, cross-platform tree cleanup
and single-instance lock.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class InstanceLock: # 单实例 PID 锁。Single-instance PID lock.
class ProjectSupervisor: # 单项目进程监督。Per-project process supervision.
class RuntimeSupervisor: # 多项目运行时监督。Runtime-wide supervision.
```

## Functions
```
（无公开模块级函数 / No public module-level functions）
```
"""

from h2code.process.lock import InstanceLock
from h2code.process.manager import STATES, ProjectSupervisor, RuntimeSupervisor

__all__: list[str] = ["STATES", "InstanceLock", "ProjectSupervisor", "RuntimeSupervisor"]
