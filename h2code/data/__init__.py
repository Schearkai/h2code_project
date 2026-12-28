"""
# 数据层 / Data package

SQLite DataManager、temp（Manager）、日志写入器与错误记录：ctx.data 持久库、
ctx.temp 临时数据、ctx.log 默认写 data['sys','log']。
SQLite DataManager, temp (Manager), log writer and error records: ctx.data persistence,
ctx.temp transient data, ctx.log writing data['sys','log'] by default.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class DataManager: # SQLite 持久库/日志库访问器。SQLite persistent/log access.
class LogWriter: # ctx.log 后端：控制台 + sys/log。ctx.log backend: console + sys/log.
class TempStore: # ctx.temp 后端：Manager/内存。ctx.temp backend: Manager/memory.
```

## Functions
```
（无公开模块级函数 / No public module-level functions）
```
"""

from h2code.data.log import LEVEL_ICONS, LEVELS, LogWriter
from h2code.data.manager import DataManager
from h2code.data.temp import TempStore

__all__: list[str] = ["LEVELS", "LEVEL_ICONS", "DataManager", "LogWriter", "TempStore"]
