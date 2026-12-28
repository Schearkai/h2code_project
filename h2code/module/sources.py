"""
# 模块源码/字节码执行 / Module source and bytecode execution

在独立 ModuleType 中执行 .py 源码或 .pyc 字节码（校验解释器 magic）；不写 sys.modules；
失败映射 H2-3002（加载）/H2-3004（执行）。.kai 先由 KAI 解密为源码，再复用这里的执行逻辑。
Executes .py source or .pyc bytecode (validating interpreter magic) in a dedicated ModuleType;
never writes sys.modules; failures map to H2-3002 (load) / H2-3004 (execution). .kai is decrypted
to source by KAI and reuses this execution path.

Author: Schear.kai
Email: schear.kai@gmail.com

## Functions
```
def exec_source(source, *, path, module_name) -> ModuleType:
    # 编译并执行源码。Compile and execute source.
def exec_pyc(data, *, path, module_name) -> ModuleType:
    # 校验 magic 并执行字节码。Validate magic and execute bytecode.
```

## Examples
```
from pathlib import Path
from h2code.module.sources import exec_source

module = exec_source("class A:\n    pass\n", path=Path("a.py"), module_name="a")
module.A.__name__
# 返回: 'A'
```
"""

from __future__ import annotations

import importlib.util
import marshal
import sys
from pathlib import Path
from types import CodeType, ModuleType

from h2code.error import ModuleError


def _exec_code(code: CodeType, *, path: Path, module_name: str) -> ModuleType:
    """# 执行代码对象（内部）。Execute a code object (internal)."""
    module = ModuleType(module_name)
    module.__dict__["__file__"] = str(path)
    module.__dict__["__package__"] = ""
    try:
        exec(code, module.__dict__)
    except Exception as exc:  # noqa: BLE001 - surface module execution failures
        raise ModuleError(
            "H2-3004",
            "Module execution failed",
            context={"file": path.name, "error": type(exc).__name__},
            cause=exc,
        ) from exc
    return module


def exec_source(source: str, *, path: Path, module_name: str) -> ModuleType:
    """
    # 编译并执行源码 / Compile and execute source

    ## Args
    ```
    source (str): # Python 源码。Python source.
    path (Path): # 模块文件路径（用于 __file__/错误上下文）。Module path.
    module_name (str): # 模块名。Module name.
    ```

    ## Returns
    ```
    ModuleType: # 执行后的模块。Executed module.
    ```

    ## Raises
    ```
    ModuleError: # 编译/执行失败（H2-3004）。Compile/exec failure (H2-3004).
    ```
    """
    try:
        code = compile(source, str(path), "exec")
    except SyntaxError as exc:
        raise ModuleError(
            "H2-3004",
            "Module execution failed",
            context={"file": path.name, "line": exc.lineno, "error": "SyntaxError"},
            cause=exc,
        ) from exc
    return _exec_code(code, path=path, module_name=module_name)


def exec_pyc(data: bytes, *, path: Path, module_name: str) -> ModuleType:
    """
    # 校验并执行字节码 / Validate and execute bytecode

    ## Args
    ```
    data (bytes): # .pyc 字节。 .pyc bytes.
    path (Path): # 模块文件路径。Module path.
    module_name (str): # 模块名。Module name.
    ```

    ## Returns
    ```
    ModuleType: # 执行后的模块。Executed module.
    ```

    ## Raises
    ```
    ModuleError: # magic 不匹配/字节码非法/执行失败（H2-3002/3004）。Bad pyc/exec failure.
    ```
    """
    if not isinstance(data, bytes) or len(data) < 16:
        raise ModuleError(
            "H2-3002", "Module load failed", context={"file": path.name, "reason": "truncated pyc"}
        )
    if data[:4] != importlib.util.MAGIC_NUMBER:
        raise ModuleError(
            "H2-3002",
            "Module load failed",
            context={"file": path.name, "reason": "pyc magic mismatch"},
        )
    try:
        code = marshal.loads(data[16:])
    except (EOFError, TypeError, ValueError) as exc:
        raise ModuleError(
            "H2-3002",
            "Module load failed",
            context={"file": path.name, "reason": "bad pyc"},
            cause=exc,
        ) from exc
    if not isinstance(code, CodeType):
        raise ModuleError(
            "H2-3002",
            "Module load failed",
            context={"file": path.name, "reason": "not code object"},
        )
    return _exec_code(code, path=path, module_name=module_name)


def exec_package_source(
    source: str, *, path: Path, module_name: str, package_dir: Path
) -> ModuleType:
    """# 以包上下文执行入口（支持相对导入）。Execute package entry with package context."""
    try:
        code = compile(source, str(path), "exec")
    except SyntaxError as exc:
        raise ModuleError(
            "H2-3004",
            "Module execution failed",
            context={"file": path.name, "line": exc.lineno, "error": "SyntaxError"},
            cause=exc,
        ) from exc
    module = ModuleType(module_name)
    module.__dict__["__file__"] = str(path)
    module.__dict__["__package__"] = module_name
    module.__dict__["__path__"] = [str(package_dir)]
    module.__dict__["__spec__"] = None
    sys.modules[module_name] = module
    try:
        exec(code, module.__dict__)
    except Exception as exc:  # noqa: BLE001 - surface package execution failures
        sys.modules.pop(module_name, None)
        raise ModuleError(
            "H2-3004",
            "Module execution failed",
            context={"file": path.name, "error": type(exc).__name__},
            cause=exc,
        ) from exc
    return module


__all__: list[str] = ["exec_package_source", "exec_pyc", "exec_source"]
