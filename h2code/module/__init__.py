"""
# 模块加载 / Module package

无扩展名 ref 的 ModuleLoader（.py→.pyc→.kai，存在即选中、失败不降级）、内容指纹缓存与热加载。
ModuleLoader for extensionless refs (.py->.pyc->.kai, existence-based selection, no fallback),
content fingerprint cache and hot reload.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class Fingerprint: # 模块文件指纹。Module file fingerprint.
class ResolvedModule: # 解析后的模块文件。Resolved module file.
class ModuleLoader: # 无扩展名模块加载器。Extensionless module loader.
```

## Functions
```
（无公开模块级函数 / No public module-level functions）
```
"""

from h2code.module.fingerprint import Fingerprint, compute
from h2code.module.loader import ModuleLoader, ResolvedModule
from h2code.module.sources import exec_pyc, exec_source

__all__: list[str] = [
    "Fingerprint",
    "ModuleLoader",
    "ResolvedModule",
    "compute",
    "exec_pyc",
    "exec_source",
]
