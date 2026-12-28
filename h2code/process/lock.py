"""
# 单实例锁 / Single-instance lock

基于操作系统文件锁（POSIX flock / Windows msvcrt.locking）的跨平台单实例锁：锁文件常驻
run/h2code.lock，持有期间写 JSON 元数据（pid/instance_id/start_time）；进程退出或崩溃时内核
自动释放锁，避免“读 PID → 删陈旧锁”竞态。释放时清空内容（read 返回 None），不再删除文件。
Windows 的字节范围锁（msvcrt.locking）会阻塞其它进程读取被锁字节：因此 Windows 锁定第
`_LOCK_OFFSET=4096` 字节（元数据之后的区域），保持 0 字节起的 JSON 元数据可读，避免
`init.py status/stop` 在锁被持有时 read() 返回 None 而误判 STOPPED。
Cross-platform single-instance lock using OS file locks (POSIX flock / Windows msvcrt.locking):
run/h2code.lock stays on disk and holds JSON metadata while locked; the kernel releases the lock on
process exit/crash, avoiding stale-PID race windows. Release clears content (read() -> None) and
keeps the file.

Author: Schear.kai
Email: schear.kai@gmail.com

## Functions
```
def _pid_alive(pid) -> bool:
    # 判断 PID 是否存活（仅用于状态提示/兼容）。Whether a pid is alive (status hints/compat).
```

## Classes
```
class InstanceLock: # 单实例文件锁。Single-instance file lock.
```

## Examples
```
import tempfile
from pathlib import Path
from h2code.process.lock import InstanceLock

with tempfile.TemporaryDirectory() as tmp:
    lock = InstanceLock(Path(tmp))
    lock.acquire()
    lock.active()
    lock.release()
```
"""

from __future__ import annotations

import ctypes
import json
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from h2code.error import ProcessError

if os.name == "posix":
    import fcntl
else:  # pragma: no cover - exercised on Windows only
    import msvcrt

# Windows msvcrt.locking 为强制字节锁：锁 0 字节会挡住其它进程读取 JSON 元数据；锁到元数据之后。
_LOCK_OFFSET = 4096


def _lock_offset() -> int:
    """# Windows 锁偏移（元数据之后）；POSIX 用 flock 返回 0。Lock offset for Windows byte lock."""
    return _LOCK_OFFSET if os.name == "nt" else 0


def _pid_alive(pid: int) -> bool:
    """# 判断进程是否存活（跨平台辅助）。Return whether a pid is alive (cross-platform helper)."""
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


def _try_lock(fd: int) -> bool:
    """# 非阻塞获取文件排他锁（内部）。Try to take an exclusive file lock (internal)."""
    if os.name == "posix":
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError, OSError:
            return False
        return True
    os.lseek(fd, _lock_offset(), os.SEEK_SET)
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
    except OSError:
        return False
    return True


def _unlock_fd(fd: int) -> None:
    """# 释放文件锁（内部）。Release a file lock (internal)."""
    try:
        if os.name == "posix":
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:  # pragma: no cover - Windows only
            os.lseek(fd, _lock_offset(), os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined]
    except OSError:
        pass


class InstanceLock:
    """
    # 单实例文件锁 / Single-instance file lock

    ## Attributes
    ```
    path (Path): # run/h2code.lock 路径。Lock file path.
    instance_id (str): # 本次实例 ID。Instance id for this holder.
    ```

    ## Examples
    ```
    import tempfile
    from pathlib import Path
    from h2code.process.lock import InstanceLock

    with tempfile.TemporaryDirectory() as tmp:
        lock = InstanceLock(Path(tmp))
        lock.acquire()
        lock.read()["pid"]
    ```
    """

    def __init__(self, root: str | Path, *, instance_id: str | None = None) -> None:
        """
        # 构造实例锁 / Construct the instance lock

        ## Args
        ```
        root (str | Path): # 运行根。Runtime root.
        instance_id (str | None): # 可选实例 ID；None 自动生成。Optional id or None.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.root = Path(root).resolve()
        self.path = self.root / "run" / "h2code.lock"
        self.instance_id = instance_id or f"rt-{secrets.token_hex(8)}"
        self._held = False
        self._fd: int | None = None

    def read(self) -> dict[str, Any] | None:
        """
        # 读取锁信息 / Read lock info

        ## Returns
        ```
        dict[str, Any] | None: # 锁内容；不存在/空/损坏为 None。Lock payload or None.
        ```
        """
        try:
            text = self.path.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if not text:
            return None
        try:
            raw = json.loads(text)
        except ValueError:
            return None
        if not isinstance(raw, dict):
            return None
        pid = raw.get("pid")
        instance = raw.get("instance_id")
        if isinstance(pid, bool) or not isinstance(pid, int) or not isinstance(instance, str):
            return None
        return raw

    def active(self) -> bool:
        """
        # 是否有存活实例持有锁 / Whether a live instance holds the lock

        本实例已持有则 True；否则尝试非阻塞获取 OS 文件锁：成功说明无人持有（立即释放），
        失败说明有存活进程持有。只读探测，不修改锁文件。
        True when this instance holds it; otherwise probes the OS lock non-blockingly: success means
        nobody holds it (immediately released), failure means a live holder exists. Read-only probe.

        ## Returns
        ```
        bool: # 是否有存活持有者。Whether a live holder exists.
        ```
        """
        if self._held:
            return True
        existing = self.read()
        if existing is not None and existing.get("pid") == os.getpid():
            return True
        try:
            fd = os.open(str(self.path), os.O_RDWR)
        except OSError:
            return False
        try:
            if os.name == "nt":  # pragma: no cover - Windows only
                try:
                    if os.fstat(fd).st_size == 0:
                        return False
                except OSError:
                    return False
            if _try_lock(fd):
                _unlock_fd(fd)
                return False
            return True
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    def acquire(self) -> bool:
        """
        # 获取实例锁 / Acquire the instance lock

        通过 OS 文件锁保证互斥；成功写入本进程 pid/instance_id/start_time。失败（已被存活进程
        持有，或同进程内另一实例持有）返回 False。
        Mutual exclusion is enforced by the OS file lock; on success writes this process's
        pid/instance_id/start_time. Returns False when a live holder (or another instance in the
        same process) already owns it.

        ## Returns
        ```
        bool: # 是否成功持有。Whether acquired.
        ```
        """
        if self._held and self._fd is not None:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_RDWR, 0o600)
        except OSError as exc:
            raise ProcessError(
                "H2-6001", "Process failure", context={"lock": str(self.path)}, cause=exc
            ) from exc
        try:
            if os.name == "nt":  # pragma: no cover - Windows only
                try:
                    if os.fstat(fd).st_size == 0:
                        os.write(fd, b" ")
                except OSError:
                    pass
            if not _try_lock(fd):
                os.close(fd)
                return False
            existing = self.read()
            if (
                existing is not None
                and existing.get("pid") == os.getpid()
                and existing.get("instance_id") != self.instance_id
            ):
                _unlock_fd(fd)
                os.close(fd)
                return False
            payload = {
                "pid": os.getpid(),
                "instance_id": self.instance_id,
                "start_time": time.time(),
            }
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, data)
            os.fsync(fd)
        except OSError as exc:
            _unlock_fd(fd)
            try:
                os.close(fd)
            except OSError:
                pass
            raise ProcessError(
                "H2-6001", "Process failure", context={"lock": str(self.path)}, cause=exc
            ) from exc
        self._fd = fd
        self._held = True
        return True

    def release(self) -> None:
        """
        # 释放实例锁 / Release the instance lock

        清空锁内容并释放 OS 锁；只操作本实例持有的锁；幂等；文件保留但 read() 返回 None。
        Clears content and releases the OS lock; only for this instance's lock; idempotent; the file
        stays on disk but read() returns None.

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        fd = self._fd
        self._fd = None
        self._held = False
        if fd is None:
            return
        current = self.read()
        try:
            if current is None or current.get("instance_id") == self.instance_id:
                os.lseek(fd, 0, os.SEEK_SET)
                os.ftruncate(fd, 0)
                os.fsync(fd)
        except OSError:
            pass
        _unlock_fd(fd)
        try:
            os.close(fd)
        except OSError:
            pass

    def owned(self) -> bool:
        """# 当前进程是否持有锁。Whether this instance holds the lock."""
        current = self.read()
        return bool(
            self._held and current is not None and current.get("instance_id") == self.instance_id
        )


__all__: list[str] = ["InstanceLock", "_pid_alive"]
