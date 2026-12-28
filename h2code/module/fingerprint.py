"""
# 模块文件指纹 / Module file fingerprint

对实际选中的模块文件（.py/.pyc/.kai）计算 mtime_ns + size + sha256；内容变化即产生新指纹。
Computes mtime_ns + size + sha256 for the selected module file (.py/.pyc/.kai); content changes
produce a new fingerprint.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class Fingerprint: # 不可变模块文件指纹。Immutable module-file fingerprint.
```

## Functions
```
def compute(path, kind) -> Fingerprint:
    # 计算文件指纹。Compute a file fingerprint.
```

## Examples
```
import tempfile
from pathlib import Path
from h2code.module.fingerprint import compute

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")
    fp = compute(path, "py")
(fp.kind, fp.size)
# 返回: ('py', 6)
```
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from h2code.error import ModuleError


@dataclass(frozen=True, slots=True)
class Fingerprint:
    """
    # 模块文件指纹 / Module file fingerprint

    ## Attributes
    ```
    path (Path): # 文件路径。File path.
    kind (str): # py/pyc/kai。Source kind.
    mtime_ns (int): # 修改时间（纳秒）。Modification time in ns.
    size (int): # 字节数。Byte size.
    sha256 (str): # 内容 SHA-256。Content SHA-256.
    ```
    """

    path: Path
    kind: str
    mtime_ns: int
    size: int
    sha256: str


def compute(path: Path, kind: str) -> Fingerprint:
    """
    # 计算文件指纹 / Compute a file fingerprint

    ## Args
    ```
    path (Path): # 模块文件。Module file.
    kind (str): # py/pyc/kai。Source kind.
    ```

    ## Returns
    ```
    Fingerprint: # 指纹。Fingerprint.
    ```

    ## Raises
    ```
    ModuleError: # 文件不可读（H2-3002）。Unreadable file (H2-3002).
    ```
    """
    try:
        data = path.read_bytes()
        stat = path.stat()
    except OSError as exc:
        raise ModuleError(
            "H2-3002", "Module load failed", context={"file": path.name}, cause=exc
        ) from exc
    return Fingerprint(
        path=path,
        kind=kind,
        mtime_ns=int(stat.st_mtime_ns),
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def compute_package(directory: Path) -> Fingerprint:
    """# 计算目录包指纹（全部 .py 聚合）。Compute a package fingerprint over all .py files."""
    files = sorted(path for path in directory.rglob("*.py") if path.is_file())
    if not files:
        raise ModuleError("H2-3001", "Module not found", context={"dir": directory.name})
    digest = hashlib.sha256()
    size = 0
    mtime_ns = 0
    for path in files:
        try:
            data = path.read_bytes()
            stat = path.stat()
        except OSError as exc:
            raise ModuleError(
                "H2-3002", "Module load failed", context={"file": path.name}, cause=exc
            ) from exc
        relative = path.relative_to(directory).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(data).digest())
        size += len(data)
        mtime_ns = max(mtime_ns, int(stat.st_mtime_ns))
    return Fingerprint(
        path=directory / "__init__.py",
        kind="py",
        mtime_ns=mtime_ns,
        size=size,
        sha256=digest.hexdigest(),
    )


__all__: list[str] = ["Fingerprint", "compute", "compute_package"]
