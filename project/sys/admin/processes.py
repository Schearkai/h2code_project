"""
# 进程与线程监控服务 / Process and thread monitor service

ProcessService 零参构造，经 ctx.module.load("sys/admin/processes", class_name="ProcessService",
singleton=True) 单例加载；为 /processes 页面与 /api/processes、/api/processes/threads 提供只读快照。
除 h2code 进程与线程外，还枚举其 OS 后代并构造进程树（init 管理器为根 → 项目 worker/init 辅助 →
子/孙/曾孙/玄孙…；macOS libproc proc_listchildpids/KERN_PROCARGS2、Linux /proc；递归 ≤8 层/上限 128；
Windows 降级为空），子进程可查看 OS 线程。管理动作：项目 worker 重启（AdminService.reload）/停止/启动
（init 控制），项目子进程结束（连同后代，SIGTERM→必要时 SIGKILL）；拒绝 init 管理器、其辅助进程与主
worker；仅 system + 同源 JSON；僵尸子进程按已退出处理。
- 当前 sys worker：Python 线程名/状态/栈（threading + sys._current_frames）与 OS 线程状态（按平台）。
- init 管理器与各项目 worker：运行状态、PID、线程数/状态、内存、重启/崩溃；当前进程可读 Python 栈，
  其他进程只读 OS 线程（Linux /proc、macOS libproc）；平台/权限不支持时优雅降级。
- 只读、仅 system；不读环境变量、不执行外部命令、不接受任意 PID（只允许当前/运行状态中的 h2code
  进程）；线程数/栈深度/文本均有上限。
Zero-arg singleton via ctx.module.load(...); read-only process/thread snapshots for the
/processes page and APIs. Current sys worker exposes Python thread names/states/stacks plus OS
thread states; other
h2code processes expose runtime metadata and OS threads (Linux /proc, macOS libproc) with graceful
fallback. System-only; no env reads, no external commands, no arbitrary PIDs; bounded output.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import json
import os
import platform
import signal
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

try:  # 可选依赖：Windows 的 OS 进程/线程/子进程信息（Linux /proc、macOS libproc 原生实现）
    import psutil
except Exception:  # noqa: BLE001 - optional; process tree degrades to unavailable on Windows
    psutil = None

from h2code.error import H2Error
from h2code.server import Response

_ACCESS_REF = "sys/admin/access"
_AUTH_REF = "sys/admin/auth"
_SYSTEM_ROLE = "system"
_H2_FORBIDDEN = "H2-7108"
_H2_INVALID = "H2-7003"
_H2_NOT_FOUND = "H2-7111"
_MSG_PERMISSION_DENIED = "Permission denied"
_MSG_PROCESS_NOT_FOUND = "Process not found"
_MAX_STATUS_BYTES = 1024 * 1024
_MAX_ERROR_COUNT = 100
_MAX_CHILD_PROCESSES = 128
_MAX_CHILD_DEPTH = 8
_MAX_COMMAND = 300
_MAX_THREADS = 256
_MAX_STACK_FRAMES = 12
_MAX_TEXT = 240

_RUNTIME_STATES: dict[str, str] = {
    "RUNNING": "运行中",
    "STARTING": "启动中",
    "STOPPING": "停止中",
    "RESTARTING": "重启中",
    "FAILED": "失败",
    "STOPPED": "已停止",
    "DISABLED": "已禁用",
    "UNKNOWN": "未知",
}

_LINUX_STATES: dict[str, tuple[str, str]] = {
    "R": ("running", "运行中"),
    "S": ("sleeping", "可中断睡眠"),
    "D": ("uninterruptible", "不可中断睡眠"),
    "Z": ("zombie", "僵尸"),
    "T": ("stopped", "已停止"),
    "t": ("stopped", "已停止"),
    "I": ("idle", "空闲"),
    "X": ("dead", "已退出"),
    "x": ("dead", "已退出"),
    "W": ("paging", "换页"),
    "P": ("parked", "暂停"),
}

_DARWIN_RUN_STATES: dict[int, tuple[str, str]] = {
    1: ("running", "运行中"),
    2: ("stopped", "已停止"),
    3: ("waiting", "等待/阻塞"),
    4: ("uninterruptible", "不可中断等待"),
    5: ("halted", "已终止"),
}

_DARWIN_TASKINFO = 4
_DARWIN_THREADINFO = 5
_DARWIN_LISTTHREADS = 6


class _DarwinTaskInfo(ctypes.Structure):
    """# macOS proc_taskinfo 结构（libproc）。macOS proc_taskinfo layout."""

    _fields_ = [
        ("pti_virtual_size", ctypes.c_uint64),
        ("pti_resident_size", ctypes.c_uint64),
        ("pti_total_user", ctypes.c_uint64),
        ("pti_total_system", ctypes.c_uint64),
        ("pti_threads_user", ctypes.c_uint64),
        ("pti_threads_system", ctypes.c_uint64),
        ("pti_policy", ctypes.c_int32),
        ("pti_faults", ctypes.c_int32),
        ("pti_pageins", ctypes.c_int32),
        ("pti_cow_faults", ctypes.c_int32),
        ("pti_messages_sent", ctypes.c_int32),
        ("pti_messages_received", ctypes.c_int32),
        ("pti_syscalls_mach", ctypes.c_int32),
        ("pti_syscalls_unix", ctypes.c_int32),
        ("pti_csw", ctypes.c_int32),
        ("pti_threadnum", ctypes.c_int32),
        ("pti_numrunning", ctypes.c_int32),
        ("pti_priority", ctypes.c_int32),
    ]


class _DarwinThreadInfo(ctypes.Structure):
    """# macOS proc_threadinfo 结构（libproc）。macOS proc_threadinfo layout."""

    _fields_ = [
        ("pth_user_time", ctypes.c_uint64),
        ("pth_system_time", ctypes.c_uint64),
        ("pth_cpu_usage", ctypes.c_int32),
        ("pth_policy", ctypes.c_int32),
        ("pth_run_state", ctypes.c_int32),
        ("pth_flags", ctypes.c_int32),
        ("pth_sleep_time", ctypes.c_int32),
        ("pth_curpri", ctypes.c_int32),
        ("pth_priority", ctypes.c_int32),
        ("pth_maxpriority", ctypes.c_int32),
        ("pth_name", ctypes.c_char * 64),
    ]


def _int(value: Any, default: int | None = None) -> int | None:
    """# 安全转 int（排除 bool 与非法值）。Safe int conversion (never bool)."""
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except TypeError, ValueError:
        return default


def _warn(ctx: Any, message: str, **context: Any) -> None:
    """# 记录监控警告（不抛异常）。Log a monitor warning (never raises)."""
    try:
        ctx.log.warning(message, **context)
    except Exception:  # noqa: BLE001 - logging boundary
        pass


def _read_text(path: Path, limit: int = _MAX_STATUS_BYTES) -> str | None:
    """# 有界读取 UTF-8 文本（失败/超限返回 None）。Bounded UTF-8 read (None on failure)."""
    try:
        if path.stat().st_size > limit:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _display_path(filename: str, root: Path) -> str:
    """# 帧文件显示路径（root 内相对、其余仅文件名）。Frame path relative to root or basename."""
    try:
        path = Path(filename)
        if path.is_absolute():
            try:
                return path.relative_to(root).as_posix()
            except ValueError:
                return path.name
        return path.as_posix()
    except OSError, ValueError:
        return str(filename)[:_MAX_TEXT]


def _pid_alive(pid: int) -> bool:
    """# 检查进程是否存活（POSIX/Windows 尽力而为）。Check whether a PID is alive (best effort)."""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return int(code.value) == 259
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 - OS boundary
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


def _libproc() -> Any:
    """# 加载 macOS libproc（失败/非 macOS 返回 None）。Load macOS libproc (None when unavailable)."""
    if sys.platform != "darwin":
        return None
    try:
        name = ctypes.util.find_library("proc") or "/usr/lib/libproc.dylib"
        lib = ctypes.CDLL(name)
        lib.proc_pidinfo.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint64,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        lib.proc_pidinfo.restype = ctypes.c_int
        return lib
    except Exception:  # noqa: BLE001 - OS capability boundary
        return None


def _darwin_process(pid: int) -> dict[str, Any] | None:
    """# macOS 进程信息（libproc taskinfo）。macOS process info via libproc taskinfo."""
    lib = _libproc()
    if lib is None:
        return None
    try:
        info = _DarwinTaskInfo()
        ret = lib.proc_pidinfo(pid, _DARWIN_TASKINFO, 0, ctypes.byref(info), ctypes.sizeof(info))
    except Exception:  # noqa: BLE001 - libproc boundary
        return None
    if ret <= 0:
        return None
    return {
        "source": "darwin-libproc",
        "threads": int(info.pti_threadnum),
        "running_threads": int(info.pti_numrunning),
        "rss_bytes": int(info.pti_resident_size),
        "state_raw": None,
        "name": None,
    }


def _darwin_threads(pid: int) -> list[dict[str, Any]]:
    """# macOS 线程列表（libproc listthreads + threadinfo）。macOS thread list via libproc."""
    lib = _libproc()
    if lib is None:
        return []
    try:
        buf = (ctypes.c_uint64 * 1024)()
        size = lib.proc_pidinfo(pid, _DARWIN_LISTTHREADS, 0, buf, ctypes.sizeof(buf))
        if size <= 0:
            return []
        tids = list(buf)[: min(size // 8, _MAX_THREADS)]
        rows: list[dict[str, Any]] = []
        for tid in tids:
            info = _DarwinThreadInfo()
            ret = lib.proc_pidinfo(
                pid, _DARWIN_THREADINFO, tid, ctypes.byref(info), ctypes.sizeof(info)
            )
            if ret <= 0:
                continue
            code, label = _DARWIN_RUN_STATES.get(int(info.pth_run_state), ("unknown", "未知"))
            raw_name = bytes(info.pth_name).split(b"\x00", 1)[0]
            name = raw_name.decode("utf-8", errors="replace").strip()[:_MAX_TEXT]
            rows.append(
                {
                    "tid": int(tid),
                    "name": name,
                    "os_state": code,
                    "os_state_label": label,
                    "os_state_raw": int(info.pth_run_state),
                }
            )
        return rows
    except Exception:  # noqa: BLE001 - libproc boundary
        return []


def _linux_process(pid: int) -> dict[str, Any] | None:
    """# Linux 进程信息（/proc/<pid>/status）。Linux process info via procfs."""
    base = Path("/proc") / str(pid)
    text = _read_text(base / "status")
    if text is None:
        return None
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    rss_kb = _int((fields.get("VmRSS") or "").split()[0] if fields.get("VmRSS") else None, 0)
    state_raw = (fields.get("State") or "").split()[0] if fields.get("State") else ""
    return {
        "source": "linux-proc",
        "threads": _int(fields.get("Threads")),
        "running_threads": None,
        "rss_bytes": (rss_kb or 0) * 1024,
        "state_raw": state_raw,
        "name": fields.get("Name"),
    }


def _linux_threads(pid: int) -> list[dict[str, Any]]:
    """# Linux 线程列表（/proc/<pid>/task/*/stat）。Linux thread list via procfs."""
    task_dir = Path("/proc") / str(pid) / "task"
    try:
        tids = sorted(int(entry.name) for entry in task_dir.iterdir() if entry.name.isdigit())
    except OSError:
        return []
    rows: list[dict[str, Any]] = []
    for tid in tids[:_MAX_THREADS]:
        stat = _read_text(task_dir / str(tid) / "stat")
        if stat is None:
            continue
        open_at = stat.find("(")
        close_at = stat.rfind(")")
        if open_at < 0 or close_at <= open_at:
            continue
        comm = stat[open_at + 1 : close_at]
        rest = stat[close_at + 2 :].split()
        if len(rest) < 13:
            continue
        raw = rest[0]
        code, label = _LINUX_STATES.get(raw, ("unknown", "未知"))
        rows.append(
            {
                "tid": tid,
                "name": comm[:_MAX_TEXT],
                "os_state": code,
                "os_state_label": label,
                "os_state_raw": raw,
            }
        )
    return rows


def _psutil_module() -> Any:
    """# 取得可选 psutil 模块（Windows 后端；未安装返回 None）。Return optional psutil."""
    return psutil


def _windows_process(pid: int) -> dict[str, Any] | None:
    """# Windows 进程信息（psutil：线程数/内存/状态）。Windows process info via psutil."""
    module = _psutil_module()
    if module is None:
        return None
    try:
        proc = module.Process(pid)
        with proc.oneshot():
            threads = proc.num_threads()
            rss = proc.memory_info().rss
            name = proc.name()
            status = proc.status()
    except Exception:  # noqa: BLE001 - process gone/access denied
        return None
    return {
        "source": "windows-psutil",
        "threads": int(threads),
        "running_threads": None,
        "rss_bytes": int(rss),
        "state_raw": str(status),
        "name": str(name),
    }


def _windows_threads(pid: int) -> list[dict[str, Any]]:
    """# Windows OS 线程列表（psutil；无名称/状态，仅 TID）。Windows OS threads via psutil."""
    module = _psutil_module()
    if module is None:
        return []
    try:
        threads = module.Process(pid).threads()
    except Exception:  # noqa: BLE001 - process gone/access denied
        return []
    rows: list[dict[str, Any]] = []
    for item in threads[:_MAX_THREADS]:
        rows.append(
            {
                "tid": int(item[0]),
                "name": "",
                "os_state": "unknown",
                "os_state_label": "未知",
                "os_state_raw": None,
            }
        )
    return rows


def _windows_argv(pid: int) -> list[str]:
    """# Windows 命令行参数（psutil；失败回退 exe）。Windows argv via psutil."""
    module = _psutil_module()
    if module is None:
        return []
    try:
        proc = module.Process(pid)
        args = [str(item) for item in proc.cmdline()]
        if args:
            return args
        exe = proc.exe()
        return [str(exe)] if exe else []
    except Exception:  # noqa: BLE001 - process gone/access denied
        return []


def _windows_child_pids(parent_pid: int) -> list[int]:
    """# Windows 直接子进程 PID（psutil children）。Windows direct child PIDs."""
    module = _psutil_module()
    if module is None:
        return []
    try:
        children = module.Process(parent_pid).children(recursive=False)
    except Exception:  # noqa: BLE001 - process gone/access denied
        return []
    return sorted(int(child.pid) for child in children)[: _MAX_CHILD_PROCESSES * 2]


def _safe_os_process(pid: int) -> dict[str, Any] | None:
    """# 读取 OS 进程信息（平台分派，异常降级）。Read OS process info; fall back to None."""
    try:
        if sys.platform == "linux":
            return _linux_process(pid)
        if sys.platform == "darwin":
            return _darwin_process(pid)
        if sys.platform == "win32":
            return _windows_process(pid)
    except Exception:  # noqa: BLE001 - OS boundary
        return None
    return None


def _safe_os_threads(pid: int) -> list[dict[str, Any]]:
    """# 读取 OS 线程列表（平台分派，异常降级）。Read OS thread rows; fall back to []."""
    try:
        if sys.platform == "linux":
            return _linux_threads(pid)
        if sys.platform == "darwin":
            return _darwin_threads(pid)
        if sys.platform == "win32":
            return _windows_threads(pid)
    except Exception:  # noqa: BLE001 - OS boundary
        return []
    return []


def _darwin_child_pids(parent_pid: int) -> list[int]:
    """# macOS 直接子进程 PID（libproc proc_listchildpids）。macOS direct child PIDs."""
    lib = _libproc()
    if lib is None or not hasattr(lib, "proc_listchildpids"):
        return []
    try:
        lib.proc_listchildpids.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        lib.proc_listchildpids.restype = ctypes.c_int
        buf = (ctypes.c_int * 1024)()
        count = int(lib.proc_listchildpids(parent_pid, buf, ctypes.sizeof(buf)))
        if count <= 0:
            return []
        limit = min(count, 1024, _MAX_CHILD_PROCESSES * 2)
        return sorted({int(buf[index]) for index in range(limit) if int(buf[index]) > 0})
    except Exception:  # noqa: BLE001 - libproc boundary
        return []


def _darwin_pidpath(pid: int) -> str:
    """# macOS 可执行文件路径（libproc proc_pidpath）。macOS executable path."""
    lib = _libproc()
    if lib is None or not hasattr(lib, "proc_pidpath"):
        return ""
    try:
        lib.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        lib.proc_pidpath.restype = ctypes.c_int
        buf = ctypes.create_string_buffer(4096)
        size = int(lib.proc_pidpath(pid, buf, 4096))
        if size <= 0:
            return ""
        return buf.value.decode("utf-8", errors="replace")[:_MAX_COMMAND]
    except Exception:  # noqa: BLE001 - libproc boundary
        return ""


def _darwin_argv(pid: int) -> list[str]:
    """# macOS 命令行参数（sysctl KERN_PROCARGS2，失败返回 []）。macOS argv via sysctl."""
    try:
        libc = ctypes.CDLL(
            ctypes.util.find_library("c") or "/usr/lib/libSystem.B.dylib", use_errno=True
        )
        control_kern, kern_argmax, kern_procargs2 = 1, 8, 49
        argmax = ctypes.c_int(0)
        size = ctypes.c_size_t(ctypes.sizeof(argmax))
        mib2 = (ctypes.c_int * 2)(control_kern, kern_argmax)
        if libc.sysctl(mib2, 2, ctypes.byref(argmax), ctypes.byref(size), None, 0) != 0:
            return []
        buffer_size = min(max(int(argmax.value), 4096), 1024 * 1024)
        buf = ctypes.create_string_buffer(buffer_size)
        size = ctypes.c_size_t(buffer_size)
        mib3 = (ctypes.c_int * 3)(control_kern, kern_procargs2, int(pid))
        if libc.sysctl(mib3, 3, buf, ctypes.byref(size), None, 0) != 0:
            return []
        raw = buf.raw[: size.value]
        if len(raw) < 4:
            return []
        argc = int.from_bytes(raw[:4], "little")
        rest = raw[4:]
        first_nul = rest.find(b"\x00")
        if first_nul < 0:
            return []
        rest = rest[first_nul + 1 :]
        while rest.startswith(b"\x00"):
            rest = rest[1:]
        args: list[str] = []
        for _ in range(min(argc, 64)):
            end = rest.find(b"\x00")
            if end < 0:
                break
            part = rest[:end]
            if part:
                args.append(part.decode("utf-8", errors="replace"))
            rest = rest[end + 1 :]
        return args
    except Exception:  # noqa: BLE001 - sysctl boundary
        return []


def _linux_stat_ppid(pid: int) -> int | None:
    """# Linux /proc/<pid>/stat 的 ppid。Linux parent pid from procfs stat."""
    stat = _read_text(Path("/proc") / str(pid) / "stat")
    if stat is None:
        return None
    close_at = stat.rfind(")")
    if close_at < 0:
        return None
    rest = stat[close_at + 2 :].split()
    if len(rest) < 2:
        return None
    return _int(rest[1])


def _linux_child_pids(parent_pid: int) -> list[int]:
    """# Linux 直接子进程 PID（/proc/*/stat ppid）。Linux direct child PIDs via procfs."""
    proc = Path("/proc")
    try:
        entries = list(proc.iterdir())
    except OSError:
        return []
    children: list[int] = []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        child_pid = int(entry.name)
        if child_pid == parent_pid:
            continue
        if _linux_stat_ppid(child_pid) == parent_pid:
            children.append(child_pid)
        if len(children) >= _MAX_CHILD_PROCESSES * 2:
            break
    return sorted(children)


def _linux_argv(pid: int) -> list[str]:
    """# Linux /proc/<pid>/cmdline 参数。Linux argv via procfs cmdline."""
    try:
        raw = (Path("/proc") / str(pid) / "cmdline").read_bytes()[:4096]
    except OSError:
        return []
    return [part.decode("utf-8", errors="replace") for part in raw.split(b"\x00") if part]


def _child_pids(parent_pid: int) -> list[int]:
    """# 直接子进程 PID（平台分派）。Direct child PIDs by platform."""
    try:
        if sys.platform == "darwin":
            return _darwin_child_pids(parent_pid)
        if sys.platform == "linux":
            return _linux_child_pids(parent_pid)
        if sys.platform == "win32":
            return _windows_child_pids(parent_pid)
    except Exception:  # noqa: BLE001 - OS boundary
        return []
    return []


def _child_gone(pid: int) -> bool:
    """# 子进程是否已退出/僵尸（Linux Z、macOS taskinfo 失败）。Whether a child is gone/zombie."""
    if not _pid_alive(pid):
        return True
    try:
        if sys.platform == "linux":
            stat = _read_text(Path("/proc") / str(pid) / "stat")
            if stat is None:
                return True
            close_at = stat.rfind(")")
            rest = stat[close_at + 2 :].split() if close_at >= 0 else []
            if rest and rest[0] in {"Z", "X", "x"}:
                return True
        elif sys.platform == "darwin":
            # 僵尸进程的 taskinfo 返回 0；同用户后代可据此判断已退出。
            if _safe_os_process(pid) is None:
                return True
    except Exception:  # noqa: BLE001 - OS boundary
        return True
    return False


def _terminate_child(pid: int, grace: float = 1.5) -> dict[str, Any]:
    """# 停止子进程（POSIX SIGTERM→SIGKILL；Windows psutil terminate→kill；不杀进程组）。
    Terminate one child process (POSIX SIGTERM->SIGKILL; Windows psutil terminate->kill)."""
    if _child_gone(pid):
        return {"exited": True, "signal": None, "forced": False, "already": True}
    if sys.platform == "win32":
        module = _psutil_module()
        if module is None:
            return {"exited": False, "signal": None, "forced": False, "unsupported": True}
        timeout_error = getattr(module, "TimeoutExpired", TimeoutError)
        try:
            proc = module.Process(pid)
        except module.NoSuchProcess:
            return {"exited": True, "signal": None, "forced": False, "already": True}
        except Exception as exc:  # noqa: BLE001 - access denied etc.
            return {"exited": False, "signal": None, "forced": False, "error": type(exc).__name__}
        try:
            proc.terminate()
            proc.wait(timeout=max(0.1, grace))
            return {"exited": True, "signal": "terminate", "forced": False}
        except module.NoSuchProcess:
            return {"exited": True, "signal": "terminate", "forced": False, "already": True}
        except timeout_error:
            pass
        except Exception as exc:  # noqa: BLE001 - access denied etc.
            return {
                "exited": False,
                "signal": "terminate",
                "forced": False,
                "error": type(exc).__name__,
            }
        try:
            proc.kill()
            proc.wait(timeout=2.0)
            return {"exited": True, "signal": "kill", "forced": True}
        except module.NoSuchProcess:
            return {"exited": True, "signal": "terminate", "forced": False}
        except Exception as exc:  # noqa: BLE001 - access denied etc.
            return {
                "exited": not _child_gone(pid),
                "signal": "kill",
                "forced": True,
                "error": type(exc).__name__,
            }
    if os.name != "posix":
        return {"exited": False, "signal": None, "forced": False, "unsupported": True}
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return {"exited": True, "signal": "SIGTERM", "forced": False, "already": True}
    except OSError as exc:
        return {"exited": False, "signal": "SIGTERM", "forced": False, "error": type(exc).__name__}
    deadline = time.monotonic() + max(0.1, grace)
    while time.monotonic() < deadline:
        if _child_gone(pid):
            return {"exited": True, "signal": "SIGTERM", "forced": False}
        time.sleep(0.05)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return {"exited": True, "signal": "SIGTERM", "forced": False}
    except OSError as exc:
        return {"exited": False, "signal": "SIGKILL", "forced": True, "error": type(exc).__name__}
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if _child_gone(pid):
            return {"exited": True, "signal": "SIGKILL", "forced": True}
        time.sleep(0.05)
    return {"exited": _child_gone(pid), "signal": "SIGKILL", "forced": True}


def _children_source() -> str:
    """# 子进程能力来源（darwin-libproc/linux-proc/windows-psutil/unavailable）。Child capability."""
    if sys.platform == "darwin":
        return "darwin-libproc"
    if sys.platform == "linux":
        return "linux-proc"
    if sys.platform == "win32" and _psutil_module() is not None:
        return "windows-psutil"
    return "unavailable"


def _process_command(pid: int) -> tuple[str, str]:
    """# 子进程显示名与命令行（有界；失败回退）。Child display name and command line."""
    args: list[str] = []
    path = ""
    try:
        if sys.platform == "darwin":
            args = _darwin_argv(pid)
            path = _darwin_pidpath(pid)
        elif sys.platform == "linux":
            args = _linux_argv(pid)
            path = args[0] if args else ""
        elif sys.platform == "win32":
            args = _windows_argv(pid)
            path = args[0] if args else ""
    except Exception:  # noqa: BLE001 - OS boundary
        args = []
        path = ""
    if not args and path:
        args = [path]
    raw_name = args[0] if args else (path or f"pid {pid}")
    name = Path(raw_name).name or raw_name
    display_args = list(args)
    if display_args:
        display_args[0] = name
    command = " ".join(display_args).strip() or path or name
    return name[:_MAX_TEXT], command[:_MAX_COMMAND]


def _stack_frames(frame: Any, root: Path) -> list[dict[str, Any]]:
    """# 遍历 Python 栈（栈顶在前，有界）。Walk Python frames (top first, bounded)."""
    rows: list[dict[str, Any]] = []
    current = frame
    while current is not None and len(rows) < _MAX_STACK_FRAMES:
        code = current.f_code
        rows.append(
            {
                "file": _display_path(str(code.co_filename), root),
                "line": int(current.f_lineno),
                "function": str(code.co_name),
            }
        )
        current = current.f_back
    return rows


def _classify_python_state(
    thread: threading.Thread, top: dict[str, Any] | None, is_current: bool
) -> tuple[str, str]:
    """# 由栈顶推断 Python 线程状态（不冒充 OS 状态）。Infer Python thread state from top frame."""
    if not thread.is_alive():
        return "stopped", "已停止"
    if is_current:
        return "running", "运行中（当前请求）"
    if top is None:
        return "running", "运行中"
    file = str(top["file"]).rsplit("/", 1)[-1]
    function = str(top["function"])
    if file == "time.py" and function == "sleep":
        return "sleeping", "休眠"
    if file in {"threading.py", "queue.py"} or function in {
        "wait",
        "join",
        "_wait_for_tstate_lock",
        "acquire",
        "_acquire_restore",
    }:
        return "waiting", "等待锁/线程"
    if file in {
        "selectors.py",
        "select.py",
        "socket.py",
        "base_events.py",
        "proactor_events.py",
    } or (function in {"select", "poll", "epoll", "run_forever", "_run_once", "accept", "recv"}):
        return "waiting", "等待 I/O/事件循环"
    return "running", "运行中"


def _python_thread_rows(root: Path) -> list[dict[str, Any]]:
    """# 当前进程 Python 线程（名/状态/栈）。Current-process Python threads (name/state/stack)."""
    frames = sys._current_frames()
    current = threading.current_thread()
    rows: list[dict[str, Any]] = []
    for thread in threading.enumerate():
        frame = frames.get(thread.ident)
        stack = _stack_frames(frame, root)
        is_current = thread is current
        if is_current:
            without_collector = [
                item for item in stack if item["file"] != "project/sys/admin/processes.py"
            ]
            if without_collector:
                stack = without_collector
        top = stack[0] if stack else None
        state, label = _classify_python_state(thread, top, is_current)
        rows.append(
            {
                "kind": "python",
                "name": str(thread.name)[:_MAX_TEXT],
                "tid": thread.native_id,
                "ident": thread.ident,
                "daemon": bool(thread.daemon),
                "alive": bool(thread.is_alive()),
                "is_current": is_current,
                "state": state,
                "state_label": label,
                "top_frame": top,
                "stack": stack,
                "os_tid": None,
                "os_state": None,
                "os_state_label": None,
                "os_state_raw": None,
                "os_name": "",
                "note": "",
            }
        )
    rows.sort(key=lambda row: (0 if row["is_current"] else 1, str(row["name"]).lower()))
    return rows


def _os_only_row(os_row: dict[str, Any]) -> dict[str, Any]:
    """# 构造 OS-only 线程行（无 Python 对象/栈）。Build an OS-only thread row."""
    name = str(os_row.get("name") or "").strip()[:_MAX_TEXT] or f"OS 线程 {os_row.get('tid')}"
    return {
        "kind": "os",
        "name": name,
        "tid": os_row.get("tid"),
        "ident": None,
        "daemon": None,
        "alive": True,
        "is_current": False,
        "state": str(os_row.get("os_state") or "unknown"),
        "state_label": str(os_row.get("os_state_label") or "未知"),
        "top_frame": None,
        "stack": [],
        "os_tid": os_row.get("tid"),
        "os_state": os_row.get("os_state"),
        "os_state_label": os_row.get("os_state_label"),
        "os_state_raw": os_row.get("os_state_raw"),
        "os_name": str(os_row.get("name") or ""),
        "note": "OS 线程（无 Python 线程对象/栈）",
    }


def _merge_python_os_threads(
    py_rows: list[dict[str, Any]], os_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """# 合并 Python 线程与 OS 线程（native_id 或名称/主线程配对）。Merge Python and OS threads."""
    merged: list[dict[str, Any]] = [dict(row) for row in py_rows]
    if not os_rows:
        return merged
    used: set[int] = set()

    def pair(py_row: dict[str, Any], os_row: dict[str, Any]) -> None:
        tid = _int(os_row.get("tid"))
        if tid is None:
            return
        py_row["os_tid"] = tid
        py_row["os_state"] = os_row.get("os_state")
        py_row["os_state_label"] = os_row.get("os_state_label")
        py_row["os_state_raw"] = os_row.get("os_state_raw")
        py_row["os_name"] = str(os_row.get("name") or "")
        used.add(tid)

    for py_row in merged:
        tid = _int(py_row.get("tid"))
        if tid is None or tid in used:
            continue
        for os_row in os_rows:
            if _int(os_row.get("tid")) == tid:
                pair(py_row, os_row)
                break
    for py_row in merged:
        if py_row.get("os_tid") is not None:
            continue
        name = str(py_row.get("name") or "").strip()
        if not name:
            continue
        for os_row in os_rows:
            os_tid = _int(os_row.get("tid"))
            if os_tid is None or os_tid in used:
                continue
            if str(os_row.get("name") or "").strip() == name:
                pair(py_row, os_row)
                break
    unmatched_os = [
        row
        for row in os_rows
        if (_int(row.get("tid")) is not None and _int(row.get("tid")) not in used)
    ]
    main_threads = [
        row for row in merged if row.get("name") == "MainThread" and row.get("os_tid") is None
    ]
    empty_os = [row for row in unmatched_os if not str(row.get("name") or "").strip()]
    if len(main_threads) == 1 and len(empty_os) == 1:
        pair(main_threads[0], empty_os[0])
    for os_row in os_rows:
        os_tid = _int(os_row.get("tid"))
        if os_tid is None or os_tid in used:
            continue
        merged.append(_os_only_row(os_row))
    return merged


def _read_status(root: Path) -> dict[str, Any]:
    """# 读取 run/status.json（失败/非法返回空 dict）。Read run/status.json safely."""
    text = _read_text(root / "run" / "status.json")
    if text is None:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _platform_info(root: Path) -> dict[str, Any]:
    """# 平台与运行时能力信息。Platform and capability info."""
    detail = "none"
    if sys.platform == "linux":
        detail = "linux-proc"
    elif sys.platform == "darwin":
        detail = "darwin-libproc" if _libproc() is not None else "none"
    elif sys.platform == "win32":
        detail = "windows-psutil" if _psutil_module() is not None else "none"
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "osDetail": detail,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "rootAvailable": (root / "run" / "status.json").is_file(),
    }


def _state_label(state: str, alive: bool) -> str:
    """# 运行状态中文标签（不可达 worker 标为已退出）。Runtime state label."""
    if not alive and state in {"RUNNING", "STARTING", "RESTARTING"}:
        return "已退出"
    return _RUNTIME_STATES.get(state, state or "未知")


def _format_bytes(value: int | None) -> str:
    """# 服务层格式化的内存文本（页面主要用 bytes 自行格式化）。Unused-safe bytes text."""
    if value is None or value < 0:
        return "—"
    if value >= 1024 * 1024 * 1024:
        return f"{value / (1024 * 1024 * 1024):.2f} GB"
    if value >= 1024 * 1024:
        return f"{value / (1024 * 1024):.1f} MB"
    return f"{value / 1024:.0f} KB"


class ProcessService:
    """# 进程/线程监控服务（只读，仅 system）。Process/thread monitor service (read-only, system)."""

    def _require_system(self, ctx: Any, request: Any, *, action: str) -> Response | None:
        """# 要求已登录且角色为 system（内部）。Require signed-in system role (internal)."""
        access = ctx.module.load_module(_ACCESS_REF)
        user, _token = access.require_api(ctx, request)
        auth = ctx.module.load_module(_AUTH_REF)
        profile = auth.get_user(ctx, user)
        role = profile.get("role") if isinstance(profile, dict) else None
        if role != _SYSTEM_ROLE:
            return self._fail(ctx, 403, _H2_FORBIDDEN, _MSG_PERMISSION_DENIED, action=action)
        return None

    def _json(self, payload: dict[str, Any]) -> Response:
        """# 构造不缓存的 JSON 响应（内部）。Build a no-store JSON response."""
        return Response.json(payload, headers={"cache-control": "no-store"})

    def _fail(self, ctx: Any, status: int, code: str, message: str, *, action: str) -> Response:
        """# 记录警告并返回错误 JSON（内部）。Log a warning and return an error response."""
        _warn(ctx, "processes request failed", action=action, status=status, code=code)
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers={"cache-control": "no-store"},
        )

    def _entry(
        self,
        *,
        pid: int,
        role: str,
        project: str | None,
        name: str,
        label: str,
        state: str,
        is_current: bool,
        started_at: Any = None,
        restarts: Any = None,
        crashes: Any = None,
        errors: Any = None,
        last_error: dict[str, Any] | None = None,
        servers: Any = None,
        ppid: int | None = None,
        alive: bool | None = None,
        os_info: dict[str, Any] | None = None,
        os_threads: list[dict[str, Any]] | None = None,
        python_threads: int | None = None,
    ) -> dict[str, Any]:
        """# 构造单个进程条目（含 OS 能力探测与线程计数）。Build one process entry."""
        if alive is None:
            alive = _pid_alive(pid)
        if os_info is None and alive:
            os_info = _safe_os_process(pid)
        if os_threads is None and alive:
            os_threads = _safe_os_threads(pid)
        os_thread_count = _int(os_info.get("threads")) if isinstance(os_info, dict) else None
        if os_thread_count is None and os_threads:
            os_thread_count = len(os_threads)
        running_threads = (
            _int(os_info.get("running_threads")) if isinstance(os_info, dict) else None
        )
        if running_threads is None and os_threads:
            running_threads = sum(1 for row in os_threads if row.get("os_state") == "running")
        if os_thread_count is not None and python_threads is not None:
            threads_source = "os+python"
        elif os_thread_count is not None:
            threads_source = "os"
        elif python_threads is not None:
            threads_source = "python"
        else:
            threads_source = "none"
        thread_count = os_thread_count if os_thread_count is not None else python_threads
        memory_bytes = _int(os_info.get("rss_bytes")) if isinstance(os_info, dict) else None
        started_value: float | None = None
        uptime_seconds: float | None = None
        try:
            started_value = float(started_at) if started_at is not None else None
        except TypeError, ValueError:
            started_value = None
        if started_value is not None:
            uptime_seconds = max(0.0, time.time() - started_value)
        state_text = _state_label(state, alive)
        return {
            "pid": pid,
            "ppid": ppid,
            "role": role,
            "project": project,
            "name": name[:_MAX_TEXT],
            "label": label[:_MAX_TEXT],
            "is_current": bool(is_current),
            "state": state,
            "state_label": state_text,
            "alive": bool(alive),
            "threads": thread_count,
            "threads_source": threads_source,
            "python_threads": python_threads,
            "os_threads": os_thread_count,
            "running_threads": running_threads,
            "memory_bytes": memory_bytes,
            "memory_text": _format_bytes(memory_bytes),
            "started_at": started_value,
            "uptime_seconds": uptime_seconds,
            "restarts": _int(restarts),
            "crashes": _int(crashes),
            "errors": _int(errors),
            "last_error": last_error if isinstance(last_error, dict) else None,
            "servers": _int(servers),
            "children": 0,
            "python_stacks": bool(is_current),
            "os_info": isinstance(os_info, dict),
            "os_threads_available": bool(os_threads),
        }

    def _collect(self, ctx: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """# 收集 h2code 进程列表（当前 worker、init 管理器、项目 worker）。Collect h2code processes."""
        root = Path(ctx.paths.root)
        status = _read_status(root)
        projects = status.get("projects") if isinstance(status.get("projects"), dict) else {}
        self_pid = os.getpid()
        manager_pid = _int(status.get("pid"))
        entries: list[dict[str, Any]] = []
        obs = ctx.module.load_module("sys/admin/observability")
        observed = obs.observe_restarts(ctx, status)
        error_summary = obs.error_summary(obs.recent_errors(ctx, limit=_MAX_ERROR_COUNT))

        def _observed_restarts(project_id: str) -> Any:
            item = observed.get(project_id)
            return item.get("restarts") if isinstance(item, dict) else None

        def _project_errors(project_id: str) -> tuple[int, dict[str, Any] | None]:
            item = error_summary.get(project_id)
            if not isinstance(item, dict):
                return 0, None
            last = item.get("last")
            return _int(item.get("count")) or 0, last if isinstance(last, dict) else None

        runtime_self = projects.get(ctx.project_id) if isinstance(projects, dict) else None
        runtime_self = runtime_self if isinstance(runtime_self, dict) else {}
        if _int(runtime_self.get("pid")) != self_pid:
            runtime_self = {}
        self_os = _safe_os_process(self_pid)
        self_os_threads = _safe_os_threads(self_pid)
        self_project = str(ctx.project_id)
        self_restarts = _observed_restarts(self_project)
        self_errors, self_last_error = _project_errors(self_project)
        entries.append(
            self._entry(
                pid=self_pid,
                role="worker",
                project=str(ctx.project_id),
                name=f"{ctx.project_id} worker",
                label=f"{ctx.project_id} worker（当前）",
                state=str(runtime_self.get("state") or "RUNNING").upper(),
                is_current=True,
                started_at=runtime_self.get("started_at"),
                restarts=(
                    self_restarts if self_restarts is not None else runtime_self.get("restarts")
                ),
                crashes=runtime_self.get("crashes"),
                errors=self_errors,
                last_error=self_last_error,
                servers=len(runtime_self.get("servers") or []),
                ppid=os.getppid(),
                alive=True,
                os_info=self_os,
                os_threads=self_os_threads,
                python_threads=threading.active_count(),
            )
        )
        if manager_pid and manager_pid > 0 and manager_pid != self_pid:
            entries.append(
                self._entry(
                    pid=manager_pid,
                    role="manager",
                    project=None,
                    name="init 管理器",
                    label="init 管理器",
                    state=str(status.get("phase") or "UNKNOWN").upper(),
                    is_current=False,
                    started_at=status.get("started_at"),
                    errors=_project_errors("init")[0],
                    last_error=_project_errors("init")[1],
                )
            )
        for project_id, info in sorted(projects.items()):
            if not isinstance(info, dict):
                continue
            pid = _int(info.get("pid"))
            if pid is None or pid <= 0 or pid == self_pid or pid == manager_pid:
                continue
            alive = _pid_alive(pid)
            project_key = str(project_id)
            observed_restarts = _observed_restarts(project_key)
            project_errors, project_last_error = _project_errors(project_key)
            entries.append(
                self._entry(
                    pid=pid,
                    role="worker",
                    project=project_key,
                    name=f"{project_id} worker",
                    label=f"{project_id} worker",
                    state=str(info.get("state") or "UNKNOWN").upper(),
                    is_current=False,
                    started_at=info.get("started_at"),
                    restarts=(
                        observed_restarts if observed_restarts is not None else info.get("restarts")
                    ),
                    crashes=info.get("crashes"),
                    errors=project_errors,
                    last_error=project_last_error,
                    servers=len(info.get("servers") or []),
                    ppid=manager_pid if manager_pid and manager_pid > 0 else None,
                    alive=alive,
                )
            )
        return entries, status

    def _child_entry(
        self,
        pid: int,
        *,
        parent_pid: int,
        parent_label: str,
        parent_role: str,
        project: str | None,
        depth: int,
    ) -> dict[str, Any] | None:
        """# 构造子进程条目（OS 信息 + 命令行）。Build a child-process entry from OS data."""
        if _child_gone(pid):
            return None
        name, command = _process_command(pid)
        record = self._entry(
            pid=pid,
            role="child",
            project=project,
            name=name,
            label=name,
            state="RUNNING",
            is_current=False,
            ppid=parent_pid,
            alive=True,
        )
        record.update(
            {
                "command": command,
                "parent_pid": parent_pid,
                "parent_label": parent_label,
                "parent_role": parent_role,
                "parent_project": project,
                "depth": depth,
            }
        )
        return record

    def _collect_children(self, entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
        """# 收集 h2code 进程的 OS 子进程（排除已列出的进程；有界递归）。Collect OS children."""
        source = _children_source()
        if source == "unavailable":
            return [], source
        known = {int(entry["pid"]) for entry in entries if _int(entry.get("pid")) is not None}
        seen = set(known)
        children: list[dict[str, Any]] = []

        def walk(
            parent_pid: int,
            parent_label: str,
            parent_role: str,
            project: str | None,
            depth: int,
        ) -> None:
            if depth > _MAX_CHILD_DEPTH or len(children) >= _MAX_CHILD_PROCESSES:
                return
            for child_pid in _child_pids(parent_pid):
                if child_pid in seen:
                    continue
                seen.add(child_pid)
                record = self._child_entry(
                    child_pid,
                    parent_pid=parent_pid,
                    parent_label=parent_label,
                    parent_role=parent_role,
                    project=project,
                    depth=depth,
                )
                if record is None:
                    continue
                children.append(record)
                walk(
                    child_pid,
                    f"{record.get('name') or 'child'} ({child_pid})",
                    "child",
                    project,
                    depth + 1,
                )

        for entry in entries:
            pid = _int(entry.get("pid"))
            if pid is None or pid <= 0:
                continue
            role = str(entry.get("role") or "worker")
            project = entry.get("project") if role == "worker" else None
            label = str(entry.get("label") or entry.get("name") or pid)
            walk(pid, label, role, project, 1)
        return children, source

    def _current_threads(self, root: Path) -> tuple[list[dict[str, Any]], bool, bool, int | None]:
        """# 当前进程线程（Python + OS 合并）。Current-process threads merged with OS rows."""
        pid = os.getpid()
        py_rows = _python_thread_rows(root)
        os_rows = _safe_os_threads(pid)
        merged = _merge_python_os_threads(py_rows, os_rows)
        truncated = len(merged) > _MAX_THREADS
        if truncated:
            merged = merged[:_MAX_THREADS]
        return merged, bool(os_rows), truncated, len(os_rows) if os_rows else None

    def _other_threads(self, pid: int, alive: bool) -> list[dict[str, Any]]:
        """# 其他进程 OS 线程行（无法读取其 Python 栈）。OS-only thread rows for other processes."""
        if not alive:
            return []
        os_rows = _safe_os_threads(pid)
        rows = [_os_only_row(row) for row in os_rows[:_MAX_THREADS]]
        return rows

    def overview(self, ctx: Any, request: Any) -> Response:
        """# GET /api/processes：h2code 进程概览与线程计数（仅 system）。Process overview (system)."""
        denied = self._require_system(ctx, request, action="processes.overview")
        if denied is not None:
            return denied
        root = Path(ctx.paths.root)
        try:
            entries, status = self._collect(ctx)
            children, children_source = self._collect_children(entries)
            child_counts: dict[int, int] = {}
            for child in children:
                parent_pid = _int(child.get("parent_pid"))
                if parent_pid is not None and child.get("depth") == 1:
                    child_counts[parent_pid] = child_counts.get(parent_pid, 0) + 1
            for entry in entries:
                entry["children"] = child_counts.get(_int(entry.get("pid")) or 0, 0)
            nodes: dict[int, dict[str, Any]] = {}
            for entry in entries:
                pid_value = _int(entry.get("pid"))
                if pid_value is None:
                    continue
                node = dict(entry)
                node["subtree"] = []
                node["key"] = f"pid:{pid_value}"
                if node.get("parent_pid") is None:
                    node["parent_pid"] = node.get("ppid")
                nodes[pid_value] = node
            for child in children:
                pid_value = _int(child.get("pid"))
                if pid_value is None or pid_value in nodes:
                    continue
                node = dict(child)
                node["subtree"] = []
                node["key"] = f"pid:{pid_value}"
                nodes[pid_value] = node
            roots: list[dict[str, Any]] = []
            for node in nodes.values():
                parent_pid = _int(node.get("parent_pid"))
                if parent_pid is None:
                    parent_pid = _int(node.get("ppid"))
                parent = nodes.get(parent_pid) if parent_pid is not None else None
                if parent is not None and parent is not node:
                    parent["subtree"].append(node)
                else:
                    roots.append(node)
            # 已停止/失败的项目（无 PID）仍挂到 init 管理器下，便于在树中看到并「启动」。
            manager_node = next(
                (node for node in nodes.values() if node.get("role") == "manager"), None
            )
            manager_pid_value = _int(status.get("pid"))
            status_projects = (
                status.get("projects") if isinstance(status.get("projects"), dict) else {}
            )
            obs = ctx.module.load_module("sys/admin/observability")
            observed = obs.observe_restarts(ctx, status)
            error_summary = obs.error_summary(obs.recent_errors(ctx, limit=_MAX_ERROR_COUNT))
            stopped_nodes: list[dict[str, Any]] = []
            for project_id, info in sorted(status_projects.items()):
                if not isinstance(project_id, str) or not isinstance(info, dict):
                    continue
                pid_value = _int(info.get("pid"))
                if pid_value is not None and pid_value in nodes:
                    continue
                state = str(info.get("state") or "STOPPED").upper()
                obs_entry = observed.get(project_id)
                obs_entry = obs_entry if isinstance(obs_entry, dict) else {}
                err_entry = error_summary.get(project_id)
                err_entry = err_entry if isinstance(err_entry, dict) else {}
                last = err_entry.get("last")
                node = {
                    "pid": None,
                    "ppid": manager_pid_value,
                    "parent_pid": manager_pid_value,
                    "role": "worker",
                    "project": project_id,
                    "name": f"{project_id} worker",
                    "label": f"{project_id} worker",
                    "is_current": False,
                    "state": state,
                    "state_label": _RUNTIME_STATES.get(state, state),
                    "alive": False,
                    "threads": None,
                    "threads_source": "none",
                    "python_threads": None,
                    "os_threads": None,
                    "running_threads": None,
                    "memory_bytes": None,
                    "memory_text": "—",
                    "started_at": None,
                    "uptime_seconds": None,
                    "restarts": obs_entry.get("restarts", info.get("restarts")),
                    "crashes": _int(info.get("crashes")),
                    "errors": _int(err_entry.get("count")) or 0,
                    "last_error": last if isinstance(last, dict) else None,
                    "servers": len(info.get("servers") or []),
                    "children": 0,
                    "subtree": [],
                    "key": f"project:{project_id}",
                    "python_stacks": False,
                    "os_info": False,
                    "os_threads_available": False,
                    "stopped": True,
                }
                stopped_nodes.append(node)
                if manager_node is not None:
                    manager_node["subtree"].append(node)
                else:
                    roots.append(node)
            if manager_node is not None:
                roots = [manager_node] + [node for node in roots if node is not manager_node]

            def _sort_tree(items: list[dict[str, Any]]) -> None:
                items.sort(
                    key=lambda item: (
                        0
                        if item.get("role") == "manager"
                        else 1
                        if item.get("role") == "worker"
                        else 2,
                        str(item.get("project") or ""),
                        _int(item.get("pid")) or 0,
                    )
                )
                for item in items:
                    _sort_tree(item["subtree"])

            def _set_depth(items: list[dict[str, Any]], depth: int) -> None:
                for item in items:
                    item["depth"] = depth
                    _set_depth(item["subtree"], depth + 1)

            _sort_tree(roots)
            _set_depth(roots, 1)
            platform_info = _platform_info(root)
            current = entries[0] if entries else {}
            workers = [entry for entry in entries if entry["role"] == "worker"]
            manager = next((entry for entry in entries if entry["role"] == "manager"), None)
            os_detail = platform_info["osDetail"]
            payload = {
                "ok": True,
                "generatedAt": time.time(),
                "platform": platform_info,
                "runtime": {
                    "phase": str(status.get("phase") or "UNKNOWN"),
                    "instanceId": status.get("instance_id"),
                    "startedAt": status.get("started_at"),
                    "statusAvailable": bool(status),
                },
                "summary": {
                    "processCount": len(entries),
                    "workerCount": len(workers),
                    "runningWorkers": sum(1 for entry in workers if entry["alive"]),
                    "selfPid": current.get("pid"),
                    "selfPpid": current.get("ppid"),
                    "managerPid": manager.get("pid") if manager else None,
                    "pythonThreads": current.get("python_threads"),
                    "osThreads": current.get("os_threads"),
                    "osThreadsAvailable": bool(current.get("os_threads_available")),
                    "osDetail": os_detail,
                    "childCount": len(children),
                    "childrenSource": children_source,
                    "treeCount": len(nodes) + len(stopped_nodes),
                },
                "capabilities": {
                    "osProcessInfo": os_detail != "none",
                    "osThreads": os_detail != "none",
                    "childProcesses": children_source,
                    "pythonStacks": "current-process",
                    "otherPythonStacks": False,
                    "note": (
                        "当前 sys worker 可读 Python 线程名/状态/栈；其他进程与子进程仅 OS 线程"
                        "（Linux /proc、macOS libproc）；无法读取其他进程的 Python 线程名/栈。"
                        "子进程通过 Linux /proc、macOS libproc 或 Windows psutil 发现，仅覆盖已知 h2code 进程的后代。"
                    ),
                },
                "processes": entries,
                "children": children,
                "tree": roots,
                "notes": [
                    "只读快照；仅 system 可访问。",
                    "Python 状态由线程栈顶推断；OS 状态来自系统（Linux /proc、macOS libproc）。",
                    "进程树：init 管理器为根（主进程），其子节点为项目 worker（sys/example/h2agent 等）"
                    "与 init 的辅助子进程；worker 的 OS 后代递归展开（≤8 层、上限 128），不扫描无关 OS 进程。",
                    "管理动作：仅 system；项目 worker 可重启/停止/启动（sys 不可从自身进程监控停止）；"
                    "项目 worker 的子进程可结束（POSIX SIGTERM→SIGKILL；Windows terminate→kill）；"
                    "init 管理器与其辅助进程不可结束。",
                    "Windows 通过 psutil 枚举后代（childrenSource=windows-psutil）；"
                    "未安装 psutil 时降级 unavailable。",
                ],
            }
            return self._json(payload)
        except Exception as exc:  # noqa: BLE001 - monitor boundary
            _warn(ctx, "processes overview failed", error=type(exc).__name__)
            return self._fail(
                ctx, 500, "H2-7005", "Process monitor failed", action="processes.overview"
            )

    async def _project_control(self, ctx: Any, action: str, project: str) -> dict[str, Any]:
        """# 向 init 管理器提交 stop/start 控制请求并等待响应。Submit a control request."""
        request_id = f"process-{uuid.uuid4().hex}"
        control_dir = Path(ctx.root) / "run" / "control"
        request_path = control_dir / f"{request_id}.json"
        response_path = control_dir / "responses" / f"{request_id}.json"
        body = {
            "id": request_id,
            "action": action,
            "project": project,
            "created_at": time.time(),
        }
        try:
            control_dir.mkdir(parents=True, exist_ok=True)
            temp = control_dir / f".{request_id}.tmp-{os.getpid()}"
            temp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, request_path)
        except OSError as exc:
            raise H2Error("H2-7106", "Control request failed") from exc
        deadline = time.monotonic() + 20.0
        payload: dict[str, Any] | None = None
        try:
            while time.monotonic() < deadline:
                if response_path.is_file():
                    text = _read_text(response_path)
                    response_path.unlink(missing_ok=True)
                    request_path.unlink(missing_ok=True)
                    data = json.loads(text) if text else None
                    payload = data if isinstance(data, dict) else None
                    break
                await asyncio.sleep(0.1)
        finally:
            request_path.unlink(missing_ok=True)
            response_path.unlink(missing_ok=True)
        if payload is None:
            raise H2Error(
                "H2-7106",
                "Control request timeout",
                context={"action": action, "project": project},
            )
        return payload

    async def action(self, ctx: Any, request: Any) -> Response:
        """
        # POST /api/processes/action：进程管理动作（仅 system + 同源 JSON）。
        # restart: 委托 /api/projects/reload（项目 worker 重启；sys 自重载）；stop/start: init 控制；
        # kill: 结束项目 worker 的后代子进程（不允许 init 管理器/其辅助进程/主 worker）。
        Process management actions: restart project worker (via AdminService.reload), stop/start
        project via init control, or kill a descendant of a project worker. System-only and
        same-origin guarded.
        """
        denied = self._require_system(ctx, request, action="processes.action")
        if denied is not None:
            return denied
        guard = ctx.module.load_module("sys/admin/webguard")
        rejected = guard.check_mutation(request)
        if rejected is not None:
            return self._fail(ctx, rejected[0], rejected[1], rejected[2], action="processes.action")
        try:
            body = request.json()
        except Exception:  # noqa: BLE001 - malformed JSON
            return self._fail(
                ctx,
                400,
                _H2_INVALID,
                "Request body must be a JSON object",
                action="processes.action",
            )
        if not isinstance(body, dict):
            return self._fail(
                ctx,
                400,
                _H2_INVALID,
                "Request body must be a JSON object",
                action="processes.action",
            )
        action = str(body.get("action") or "").strip().lower()
        if action == "restart":
            service = ctx.module.load(
                "sys/admin/service", class_name="AdminService", singleton=True
            )
            return await service.reload(ctx, request)
        if action in {"stop", "start"}:
            project = body.get("project")
            if not isinstance(project, str) or not project.strip():
                return self._fail(
                    ctx, 400, _H2_INVALID, "Invalid project", action="processes.action"
                )
            project = project.strip()
            status = _read_status(Path(ctx.root))
            projects = status.get("projects") if isinstance(status.get("projects"), dict) else {}
            if project not in projects:
                return self._fail(
                    ctx, 404, _H2_NOT_FOUND, _MSG_PROCESS_NOT_FOUND, action="processes.action"
                )
            if action == "stop" and project == str(ctx.project_id):
                return self._fail(
                    ctx,
                    400,
                    _H2_INVALID,
                    "Cannot stop the sys project from its own process monitor",
                    action="processes.action",
                )
            profile = ctx.module.load_module("sys/admin/access").current_profile(ctx, request) or {}
            actor = str(profile.get("username") or "system")
            try:
                payload = await self._project_control(ctx, action, project)
            except H2Error as exc:
                return self._fail(
                    ctx,
                    504 if exc.code == "H2-7106" else 500,
                    exc.code,
                    exc.message,
                    action="processes.action",
                )
            payload["action"] = action
            payload["project"] = project
            ctx.log.warning(
                "process action",
                action=action,
                project=project,
                actor=actor,
                ok=bool(payload.get("ok")),
                state=payload.get("state"),
            )
            return self._json(payload)
        if action == "kill":
            raw_pid = body.get("pid")
            if isinstance(raw_pid, bool):
                raw_pid = None
            try:
                pid = int(str(raw_pid).strip()) if raw_pid is not None else 0
            except TypeError, ValueError:
                pid = 0
            if pid <= 0:
                return self._fail(
                    ctx, 400, _H2_INVALID, "Invalid process id", action="processes.action"
                )
            entries, _status = self._collect(ctx)
            main_pids = {_int(entry.get("pid")) for entry in entries}
            if pid in main_pids:
                return self._fail(
                    ctx,
                    400,
                    _H2_INVALID,
                    "Refusing to kill a main h2code process",
                    action="processes.action",
                )
            children, _source = self._collect_children(entries)
            child = next((item for item in children if item.get("pid") == pid), None)
            if child is None:
                return self._fail(
                    ctx, 404, _H2_NOT_FOUND, _MSG_PROCESS_NOT_FOUND, action="processes.action"
                )
            if child.get("project") is None or child.get("parent_role") == "manager":
                return self._fail(
                    ctx,
                    400,
                    _H2_INVALID,
                    "Refusing to kill an init helper process",
                    action="processes.action",
                )
            profile = ctx.module.load_module("sys/admin/access").current_profile(ctx, request) or {}
            actor = str(profile.get("username") or "system")
            by_parent: dict[int, list[int]] = {}
            for item in children:
                parent_value = _int(item.get("parent_pid"))
                child_value = _int(item.get("pid"))
                if parent_value is not None and child_value is not None:
                    by_parent.setdefault(parent_value, []).append(child_value)
            targets: list[int] = []

            def _collect_targets(target_pid: int) -> None:
                for descendant in by_parent.get(target_pid, []):
                    _collect_targets(descendant)
                targets.append(target_pid)

            _collect_targets(pid)
            killed: list[dict[str, Any]] = []
            all_exited = True
            for target_pid in targets:
                result = _terminate_child(target_pid)
                killed.append(
                    {
                        "pid": target_pid,
                        "exited": bool(result.get("exited")),
                        "signal": result.get("signal"),
                        "forced": bool(result.get("forced")),
                    }
                )
                all_exited = all_exited and bool(result.get("exited"))
            ctx.log.warning(
                "process action",
                action="kill",
                pid=pid,
                project=child.get("project"),
                actor=actor,
                killed_pids=targets,
                exited=all_exited,
            )
            if not all_exited:
                return self._fail(
                    ctx, 500, "H2-7005", "Failed to terminate process", action="processes.action"
                )
            return self._json(
                {
                    "ok": True,
                    "action": "kill",
                    "pid": pid,
                    "project": child.get("project"),
                    "exited": True,
                    "killed_pids": targets,
                    "killed": killed,
                }
            )
        return self._fail(
            ctx, 400, _H2_INVALID, "Invalid process action", action="processes.action"
        )

    def threads(self, ctx: Any, request: Any) -> Response:
        """# GET /api/processes/threads?pid=：指定 h2code 进程的线程快照（仅 system）。Threads."""
        denied = self._require_system(ctx, request, action="processes.threads")
        if denied is not None:
            return denied
        query = getattr(request, "query", None)
        raw = query.get("pid") if isinstance(query, dict) else None
        if isinstance(raw, bool) or raw is None:
            return self._fail(
                ctx, 400, _H2_INVALID, "Invalid process id", action="processes.threads"
            )
        try:
            pid = int(str(raw).strip())
        except TypeError, ValueError:
            return self._fail(
                ctx, 400, _H2_INVALID, "Invalid process id", action="processes.threads"
            )
        if pid <= 0:
            return self._fail(
                ctx, 400, _H2_INVALID, "Invalid process id", action="processes.threads"
            )
        root = Path(ctx.paths.root)
        try:
            entries, _status = self._collect(ctx)
            entry = next((item for item in entries if item["pid"] == pid), None)
            if entry is None:
                children, _source = self._collect_children(entries)
                entry = next((item for item in children if item["pid"] == pid), None)
            if entry is None:
                return self._fail(
                    ctx, 404, _H2_NOT_FOUND, _MSG_PROCESS_NOT_FOUND, action="processes.threads"
                )
            is_current = pid == os.getpid()
            if is_current:
                rows, os_available, truncated, os_count = self._current_threads(root)
                python_count = sum(1 for row in rows if row["kind"] == "python")
                source = "python+os" if os_available else "python"
                available = True
                note = (
                    "当前进程：Python 线程名/状态/栈来自 threading + sys._current_frames；"
                    "OS 状态来自系统；Python 状态由栈顶推断，OS 状态以系统为准。"
                )
                if not os_available:
                    note = "当前进程：仅 Python 线程名/状态/栈（平台/权限无法读取 OS 线程状态）。"
            else:
                rows = self._other_threads(pid, bool(entry["alive"]))
                python_count = None
                os_count = len(rows) if rows else None
                truncated = False
                available = bool(rows)
                source = "os" if rows else "none"
                if rows:
                    prefix = "子进程" if entry.get("role") == "child" else "其他进程"
                    note = (
                        prefix + "：仅显示 OS 线程（Linux /proc、macOS libproc）；"
                        "无法读取该进程的 Python 线程名/栈。"
                    )
                elif not entry["alive"]:
                    note = "进程已退出，无法读取线程。"
                else:
                    note = (
                        "平台/权限暂不支持读取该进程的 OS 线程列表；"
                        "仍可查看其运行状态与线程计数（若平台提供）。"
                    )
            payload = {
                "ok": True,
                "generatedAt": time.time(),
                "pid": pid,
                "isCurrent": is_current,
                "process": entry,
                "available": available,
                "source": source,
                "threadCount": entry.get("threads")
                if entry.get("threads") is not None
                else len(rows),
                "pythonThreadCount": python_count,
                "osThreadCount": os_count,
                "truncated": truncated,
                "threads": rows,
                "note": note,
            }
            return self._json(payload)
        except Exception as exc:  # noqa: BLE001 - monitor boundary
            _warn(ctx, "processes threads failed", pid=pid, error=type(exc).__name__)
            return self._fail(
                ctx, 500, "H2-7005", "Process monitor failed", action="processes.threads"
            )
