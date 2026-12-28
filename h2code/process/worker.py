"""
# 项目子进程入口 / Project child-process runner

由 init 通过 `python -m h2code.process.worker --root ... --project ...` 启动；组装 ctx、加载入口
类（__init__(ctx, **kwargs)）、收集 self.servers、调用 on_start、写 RUNNING 状态、等待
SIGTERM/SIGINT（Windows 另含 SIGBREAK：由管理器 CTRL_BREAK_EVENT 触发的优雅停止），随后停止并
调用 on_stop。P3 只收集服务器声明；P4 起统一启停服务器。
Started by init as `python -m h2code.process.worker --root ... --project ...`; builds ctx, loads
the entry class (__init__(ctx, **kwargs)), collects self.servers, calls on_start, writes RUNNING,
waits for SIGTERM/SIGINT (plus SIGBREAK on Windows for manager-driven CTRL_BREAK_EVENT graceful
stop), then stops and calls on_stop. P3 only collects server declarations;
from P4 servers are started/stopped by the runner.

Author: Schear.kai
Email: schear.kai@gmail.com

## Functions
```
def main(argv=None) -> int:
    # 子进程入口。Child-process entry.
```

## Examples
```
# python -m h2code.process.worker --root /path/to/root --project demo --instance-id rt-1
```
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

from h2code.data import DataManager, LogWriter
from h2code.data.shared import connect_state_from_env
from h2code.error import H2Error, ProjectError, redact_text, wrap_exception
from h2code.kai import DataKeyProvider
from h2code.module import ModuleLoader
from h2code.process.fileio import write_text_atomic
from h2code.process.lock import _pid_alive
from h2code.runtime.config import load_project_config
from h2code.runtime.context import ProjectContext
from h2code.server import ServerManager
from h2code.thread import ThreadManager


def _exc_detail(exc: BaseException, limit: int = 500) -> str:
    """# 异常摘要（单行脱敏，用于启动失败诊断）。Single-line redacted exception detail."""
    text = redact_text(str(exc)).strip().replace("\r", " ").replace("\n", " ")
    return text[:limit]


def _status_path(root: Path, project_id: str) -> Path:
    """# 项目状态文件路径（内部）。Project status file path (internal)."""
    return root / "run" / "projects" / f"{project_id}.json"


def _write_status(root: Path, project_id: str, payload: dict[str, Any]) -> None:
    """# 原子写项目状态（内部；失败不影响主流程）。Atomically write project status (best effort)."""
    target = _status_path(root, project_id)
    try:
        write_text_atomic(target, json.dumps(payload, ensure_ascii=False, indent=2))
    except OSError:
        pass


def _watch_parent(stop_event: threading.Event) -> None:
    """# 监听父进程存活：init 退出（含 kill -9 / 调试停止）时触发停止（内部）。Watch parent liveness (internal).

    不再依赖 stdin EOF / 缓冲对象：调试器启用 subProcess 接管子进程时 stdin 可能立即 EOF，
    会把正常 worker 误停；改按父 PID 存活 + POSIX reparent 判断，kill -9 init 同样可感知。
    Does not rely on stdin EOF: debugger subprocess attachment may make stdin EOF immediately and
    would stop healthy workers; uses parent PID liveness + POSIX reparenting, so kill -9 init also
    triggers a stop.
    """
    parent_pid = os.getppid()
    if parent_pid <= 1:
        stop_event.set()
        return
    while not stop_event.is_set():
        if os.name == "posix" and os.getppid() != parent_pid:
            break
        if not _pid_alive(parent_pid):
            break
        stop_event.wait(0.5)
    stop_event.set()


def _ignore_stop_signals() -> None:
    """# 收尾后忽略停止信号，避免收尾阶段被 SIGTERM 记为 -15（内部）。Ignore signals after teardown.

    主循环已决定停止并执行完 on_stop 后，init 的 stop_all 仍可能向进程组补发 SIGTERM；若信号落在解释器
    收尾阶段（默认处理器已恢复），worker 会被记为 -15 而非 0。收尾后忽略停止信号，保证优雅停止退出码 0。
    After the loop stopped and ran on_stop, init.stop_all may still SIGTERM the group; if that lands
    during interpreter finalization (default handler restored) the worker exits -15 instead of 0.
    Ignoring stop signals after teardown keeps the graceful-stop exit code at 0.
    """
    targets: list[int] = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGBREAK"):
        targets.append(signal.SIGBREAK)
    for sig in targets:
        try:
            signal.signal(sig, signal.SIG_IGN)
        except ValueError, OSError:
            pass


def _runtime_stopping(data: DataManager) -> bool:
    """# 主进程是否在停止；Manager 失联（runtime 被强杀）也视为停止（内部）。Whether stopping.

    Manager 服务进程随 init 被强杀而退出后，共享 data 代理会抛 ConnectionRefusedError/EOFError；
    此时 runtime 已不在，worker 必须走正常 on_stop 收尾，而不是把失联当运行错误。
    After init is hard-killed and the manager exits, the shared data proxy raises
    ConnectionRefusedError/EOFError; the runtime is gone, so the worker must run its normal
    on_stop teardown instead of treating the lost connection as a runtime failure.
    """
    try:
        return bool(data.main_state)
    except Exception:  # noqa: BLE001 - manager unreachable/lost means the runtime is gone
        return True


async def _maybe_await(value: Any) -> Any:
    """# 兼容同步/异步钩子（内部）。Support sync/async hooks (internal)."""
    if inspect.isawaitable(value):
        return await value
    return value


async def _run_project(root: Path, project_id: str, instance_id: str) -> int:
    """
    # 运行一个项目 / Run one project

    ## Args
    ```
    root (Path): # 运行根。Runtime root.
    project_id (str): # 项目 ID。Project id.
    instance_id (str): # init 实例 ID。Init instance id.
    ```

    ## Returns
    ```
    int: # 0 正常停止，1 启动/运行失败。0 normal stop, 1 startup/runtime failure.
    ```
    """
    state = connect_state_from_env()
    data = DataManager(root=root, data=state.data, temp=state.temp)
    debug = bool(data.temp.get(["sys", "debug"], False))
    log = LogWriter(data, project=project_id, debug=debug)
    started_at = time.time()
    stop_event = threading.Event()
    threading.Thread(
        target=_watch_parent, args=(stop_event,), name="h2code-parent-watch", daemon=True
    ).start()

    def mark(state: str, **extra: Any) -> None:
        payload: dict[str, Any] = {
            "id": project_id,
            "state": state,
            "pid": os.getpid(),
            "instance_id": instance_id,
            "started_at": started_at,
            "updated_at": time.time(),
            **extra,
        }
        _write_status(root, project_id, payload)

    def _on_signal(signum: int, frame: Any) -> None:
        del signum, frame
        stop_event.set()

    stop_signals = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGBREAK"):  # Windows: CTRL_BREAK_EVENT graceful stop from the manager
        stop_signals.append(signal.SIGBREAK)
    for sig in stop_signals:
        try:
            signal.signal(sig, _on_signal)
        except ValueError, OSError:
            pass

    context: ProjectContext | None = None
    thread_manager: ThreadManager | None = None
    server_manager: ServerManager | None = None
    try:
        mark("STARTING")
        project_config = load_project_config(root / "project" / project_id)
        temp = data.temp
        module = ModuleLoader(root, kai_key_provider=DataKeyProvider(data))
        thread_manager = ThreadManager()
        context = ProjectContext(
            root=root,
            config=project_config,
            data=data,
            temp=temp,
            log=log,
            module=module,
            thread=thread_manager,
        )
        ref = f"{project_id}/{project_config.entry_module}"
        entry_class = module.load_class(ref, class_name=project_config.entry_class)
        try:
            entry = entry_class(context, **project_config.entry_args)
        except Exception as exc:  # noqa: BLE001 - entry constructor boundary
            raise ProjectError(
                "H2-4002",
                "Project start failed",
                context={
                    "stage": "constructor",
                    "ref": ref,
                    "class": project_config.entry_class,
                    "error": type(exc).__name__,
                    "message": _exc_detail(exc),
                },
                cause=exc,
            ) from exc
        declared = getattr(entry, "servers", ())
        if declared is None:
            declared = ()
        if isinstance(declared, (list, tuple)):
            servers = list(declared)
        else:
            raise ProjectError(
                "H2-4002",
                "Project start failed",
                context={"reason": "entry.servers must be a list or tuple"},
            )
        log.info(
            f"project {project_id} entry loaded",
            entry=ref,
            servers=len(servers),
            instance_id=instance_id,
        )
        on_start = getattr(entry, "on_start", None)
        if callable(on_start):
            try:
                await _maybe_await(on_start())
            except H2Error:
                raise
            except Exception as exc:  # noqa: BLE001 - startup boundary: keep actionable detail
                raise ProjectError(
                    "H2-4002",
                    "Project start failed",
                    context={
                        "stage": "on_start",
                        "error": type(exc).__name__,
                        "message": _exc_detail(exc),
                    },
                    cause=exc,
                ) from exc
        server_manager = ServerManager(context, servers)
        context.server_manager = server_manager
        try:
            server_infos = await server_manager.start()
        except H2Error:
            raise
        except Exception as exc:  # noqa: BLE001 - startup boundary: keep actionable detail
            raise ProjectError(
                "H2-4002",
                "Project start failed",
                context={
                    "stage": "server_start",
                    "error": type(exc).__name__,
                    "message": _exc_detail(exc),
                },
                cause=exc,
            ) from exc
        context.servers = server_infos
        mark(
            "RUNNING",
            entry={"module": project_config.entry_module, "class": project_config.entry_class},
            servers=server_infos,
        )
        log.info(f"project {project_id} started", pid=os.getpid(), servers=len(server_infos))
        while not stop_event.is_set() and not _runtime_stopping(data):
            await asyncio.sleep(0.1)
        log.info(f"project {project_id} stopping")
        mark(
            "STOPPING",
            entry={"module": project_config.entry_module, "class": project_config.entry_class},
        )
        if server_manager is not None:
            try:
                await asyncio.wait_for(server_manager.stop(), timeout=2.5)
            except Exception as exc:  # noqa: BLE001 - stop is best effort (bounded)
                log.error("server stop failed or timed out", error=exc)
        on_stop = getattr(entry, "on_stop", None)
        if callable(on_stop):
            try:
                await asyncio.wait_for(_maybe_await(on_stop()), timeout=2.0)
            except Exception as exc:  # noqa: BLE001 - stop is best effort (bounded)
                log.error("project on_stop failed or timed out", error=exc)
        if thread_manager is not None:
            thread_manager.stop_all(timeout=0.5)
        if context is not None:
            context.close(timeout=0.5)
        mark("STOPPED")
        log.info(f"project {project_id} stopped")
        return 0
    except Exception as exc:  # noqa: BLE001 - worker failure boundary
        err = wrap_exception(exc)
        log.error(err.message, error=err)
        mark("FAILED", error={"code": err.code, "message": err.message, "context": err.context})
        return 1
    finally:
        data.save()
        data.close()
        _ignore_stop_signals()


def main(argv: list[str] | None = None) -> int:
    """
    # 子进程 CLI / Child-process CLI

    ## Args
    ```
    argv (list[str] | None): # 参数；None 用 sys.argv[1:]。Args or None.
    ```

    ## Returns
    ```
    int: # 退出码。Exit code.
    ```
    """
    parser = argparse.ArgumentParser(prog="h2code.process.worker")
    parser.add_argument("--root", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--instance-id", required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    root = Path(args.root).resolve()
    try:
        return asyncio.run(_run_project(root, args.project, args.instance_id))
    except Exception as exc:  # noqa: BLE001 - last-resort CLI boundary
        sys.stderr.write(f"h2code worker fatal: {type(exc).__name__}: {exc}\n")
        sys.stderr.flush()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
