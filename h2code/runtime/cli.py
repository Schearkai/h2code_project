"""
# h2code 运行时 / h2code runtime

init.py 的薄入口调用 h2code.runtime.cli.main；运行时业务都在这里：单实例锁 → 共享 data/temp Manager →
DataManager（data/temp/root）→ 日志 → 注册项目监控 → 循环监听 project/、激活符合条件且未激活的
项目 → 崩溃重启/手动 stop → 主进程状态置 True → 停止子进程 → 保存 DataManager 文件 → 释放锁。
The thin init.py calls h2code.runtime.cli.main; runtime business lives in this module:
single-instance lock -> shared data/temp Manager -> DataManager(data/temp/root) -> log ->
project supervision -> loop watching project/ and activating eligible inactive projects ->
crash restart/manual stop -> set main state True -> stop children -> save DataManager files ->
release lock.

根目录默认是仓库根，可用 H2CODE_ROOT 覆盖。Root defaults to the repository root; H2CODE_ROOT
overrides it.

Author: Schear.kai
Email: schear.kai@gmail.com

## Functions
```
def main(argv=None) -> int:
    # CLI 入口：run/version/status/stop/reload。CLI entry.
```
"""

from __future__ import annotations

import json
import os
import secrets
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

from h2code import __version__
from h2code.data import DataManager, LogWriter, TempStore
from h2code.data.shared import SharedState, start_shared_state
from h2code.error import H2Error, ProcessError
from h2code.process import InstanceLock, RuntimeSupervisor
from h2code.process.fileio import write_text_atomic


def _out(text: str) -> None:
    """# 写标准输出。Write stdout."""
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _err(text: str) -> None:
    """# 写标准错误。Write stderr."""
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


def _usage() -> str:
    """# 返回用法文本。Return usage text."""
    return "usage: init.py [run] [--debug] | version | status | stop | reload <project|all>"


def _debug_requested(args: list[str]) -> bool:
    """# 是否请求 debug 模式（--debug 或 H2CODE_DEBUG=1/true/yes/on）。Whether debug mode is requested."""
    if "--debug" in args:
        return True
    return os.environ.get("H2CODE_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}


def _root() -> Path:
    """# 解析运行根。Resolve runtime root."""
    raw = os.environ.get("H2CODE_ROOT")
    return Path(raw).resolve() if raw else Path(__file__).resolve().parents[2]


def _load_status(root: Path) -> dict[str, Any]:
    """# 读取 run/status.json（内部）。Read run/status.json (internal)."""
    path = root / "run" / "status.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return raw if isinstance(raw, dict) else {}


def _status() -> int:
    """
    # 查询运行状态 / Query runtime status

    ## Returns
    ```
    int: # 0=运行中，3=已停止。0=running, 3=stopped.
    ```
    """
    root = _root()
    lock = InstanceLock(root)
    info = lock.read()
    payload = _load_status(root)
    if info is not None and lock.active() and payload.get("phase") == "RUNNING":
        _out(f"h2code runtime: RUNNING {info.get('instance_id', '')} (pid={info.get('pid')})")
        projects = payload.get("projects")
        if isinstance(projects, dict) and projects:
            for project_id in sorted(projects):
                item = projects[project_id]
                if not isinstance(item, dict):
                    continue
                state = item.get("state", "UNKNOWN")
                pid = item.get("pid")
                restarts = item.get("restarts", 0)
                extra = (
                    f"pid={pid}, restarts={restarts}" if pid is not None else f"restarts={restarts}"
                )
                _out(f"  {project_id}: {state} ({extra})")
                error = item.get("error")
                if isinstance(error, dict):
                    _out(f"    error: {error.get('code', '')} {error.get('message', '')}")
        else:
            _out("  projects: (none)")
        return 0
    _out("h2code runtime: STOPPED")
    return 3


def _request_stop_control(root: Path, lock: InstanceLock, instance_id: str) -> bool:
    """# Windows：写 run/control stop_runtime 请求并等待响应/锁释放。Request graceful stop."""
    request_id = f"stop-{secrets.token_hex(8)}"
    control_dir = root / "run" / "control"
    request_path = control_dir / f"{request_id}.json"
    response_path = control_dir / "responses" / f"{request_id}.json"
    try:
        control_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(
            request_path,
            json.dumps(
                {
                    "id": request_id,
                    "action": "stop_runtime",
                    "project": "all",
                    "created_at": time.time(),
                },
                ensure_ascii=False,
            ),
        )
    except OSError:
        return False
    deadline = time.monotonic() + 6.0
    while time.monotonic() < deadline:
        if response_path.is_file():
            try:
                raw = json.loads(response_path.read_text(encoding="utf-8"))
            except OSError, ValueError:
                raw = None
            try:
                response_path.unlink(missing_ok=True)
            except OSError:
                pass
            if isinstance(raw, dict) and raw.get("ok"):
                return True
            return False
        current = lock.read()
        if current is None or current.get("instance_id") != instance_id or not lock.active():
            return True
        time.sleep(0.05)
    return False


def _stop() -> int:
    """
    # 请求停止运行中的实例 / Request the running instance to stop

    ## Returns
    ```
    int: # 0=已请求/已停止，5=无法停止。0=requested/stopped, 5=cannot stop.
    ```
    """
    root = _root()
    lock = InstanceLock(root)
    info = lock.read()
    if info is None or not lock.active():
        _out("h2code runtime: STOPPED")
        return 0
    pid = int(info["pid"])
    instance_id = str(info.get("instance_id", ""))
    if os.name == "nt":
        # Windows 无 POSIX SIGTERM 语义：先发 run/control stop_runtime 让 init 优雅停止；
        # 控制请求失败/超时才回退硬终止（os.kill → TerminateProcess）。
        graceful = _request_stop_control(root, lock, instance_id)
        if not graceful:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                _out("h2code runtime: STOPPED")
                return 0
            except OSError as exc:
                _err(f"h2code: H2-6001 cannot stop pid {pid}: {type(exc).__name__}")
                return 5
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            _out("h2code runtime: STOPPED")
            return 0
        except OSError as exc:
            _err(f"h2code: H2-6001 cannot signal pid {pid}: {type(exc).__name__}")
            return 5
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        current = lock.read()
        # Windows 的 os.kill(SIGTERM) 是硬终止 init，锁文件元数据会残留；锁已释放（active=False）
        # 同样说明实例已停，不能只等元数据清空（否则误报 15s 超时）。
        if current is None or current.get("instance_id") != instance_id or not lock.active():
            _out(f"h2code runtime: STOPPED {instance_id}")
            return 0
        time.sleep(0.1)
    _err(f"h2code: H2-6001 instance {instance_id} did not stop within 15s")
    return 5


def _wait_project_state(
    root: Path, project: str, timeout: float = 10.0
) -> tuple[str, dict[str, Any]] | None:
    """# 等待项目进入终态（内部）。Wait until a project reaches a terminal state (internal)."""
    # reload 期间项目会先 STOPPED/STARTING 再 RUNNING/FAILED；STOPPED 只是中间态，不能当重载终态。
    terminal = {"RUNNING", "FAILED", "DISABLED"}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        payload = _load_status(root)
        projects = payload.get("projects")
        item = projects.get(project) if isinstance(projects, dict) else None
        if isinstance(item, dict) and item.get("state") in terminal:
            return str(item.get("state")), item
        time.sleep(0.05)
    return None


def _reload(project: str) -> int:
    """
    # 手动重载项目 / Manually reload a project

    通过 run/control 请求 init 执行 reload；等待响应，并等待项目进入终态后报告状态。
    Sends a run/control reload request to init, waits for the response and the project terminal
    state, then reports it.

    ## Args
    ```
    project (str): # 项目 ID 或 all/*。Project id or all/*.
    ```

    ## Returns
    ```
    int: # 0=重载成功，2=失败/未运行。0=reloaded, 2=failed/not running.
    ```
    """
    root = _root()
    lock = InstanceLock(root)
    info = lock.read()
    if info is None or not lock.active():
        _err("h2code: H2-9002 Runtime not running")
        return 2
    request_id = f"req-{secrets.token_hex(8)}"
    control_dir = root / "run" / "control"
    responses_dir = control_dir / "responses"
    request_path = control_dir / f"{request_id}.json"
    response_path = responses_dir / f"{request_id}.json"
    try:
        control_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(
            request_path,
            json.dumps(
                {
                    "id": request_id,
                    "action": "reload",
                    "project": project,
                    "created_at": time.time(),
                },
                ensure_ascii=False,
            ),
        )
    except OSError as exc:
        _err(f"h2code: H2-6001 cannot submit reload request: {type(exc).__name__}")
        return 2
    deadline = time.monotonic() + 25.0
    payload: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        if response_path.is_file():
            try:
                raw = json.loads(response_path.read_text(encoding="utf-8"))
            except OSError, ValueError:
                raw = None
            if isinstance(raw, dict):
                payload = raw
                break
        current = lock.read()
        if (
            current is None
            or current.get("instance_id") != info.get("instance_id")
            or not lock.active()
        ):
            try:
                request_path.unlink(missing_ok=True)
            except OSError:
                pass
            _err("h2code: H2-6001 runtime stopped before reload response")
            return 2
        time.sleep(0.05)
    if payload is None:
        try:
            request_path.unlink(missing_ok=True)
        except OSError:
            pass
        _err("h2code: H2-6001 reload request timed out")
        return 2
    results = payload.get("results")
    if isinstance(results, dict):
        all_ok = True
        for project_id in sorted(results):
            item = results[project_id]
            if not isinstance(item, dict):
                all_ok = False
                _err(f"h2code: H2-4002 project {project_id}: invalid reload response")
                continue
            final = _wait_project_state(root, project_id, timeout=20.0)
            if final is None:
                all_ok = False
                _err(
                    f"h2code: H2-4002 project {project_id}: did not reach a terminal state "
                    "within 20s"
                )
                continue
            state, state_item = final
            if state == "FAILED":
                all_ok = False
                err = state_item.get("error") or {}
                if not isinstance(err, dict):
                    err = {}
                code = err.get("code", "H2-4002")
                message = err.get("message", "Project start failed")
                _err(f"h2code: {code} project {project_id}: {message}")
            elif item.get("ok"):
                _out(f"h2code: project {project_id} reloaded (state={state})")
            else:
                all_ok = False
                err = item.get("error") or {}
                if not isinstance(err, dict):
                    err = {}
                code = err.get("code", "H2-4002")
                message = err.get("message", "Reload failed")
                _err(f"h2code: {code} project {project_id}: {message}")
        return 0 if all_ok else 2
    if not payload.get("ok"):
        err = payload.get("error") or {}
        if not isinstance(err, dict):
            err = {}
        code = str(payload.get("code") or err.get("code") or "H2-4002")
        message = str(payload.get("message") or err.get("message") or "Reload failed")
        final = _wait_project_state(root, project, timeout=2.0)
        if final is not None and final[0] == "FAILED":
            state_item = final[1]
            err = state_item.get("error") or {}
            if isinstance(err, dict) and err:
                code = str(err.get("code") or code)
                message = str(err.get("message") or message)
        _err(f"h2code: {code} project {project}: {message}")
        return 2
    final = _wait_project_state(root, project, timeout=20.0)
    if final is None:
        _err(f"h2code: H2-4002 project {project}: did not reach a terminal state within 20s")
        return 2
    if final[0] == "FAILED":
        err = final[1].get("error") or {}
        if not isinstance(err, dict):
            err = {}
        code = str(err.get("code") or "H2-4002")
        message = str(err.get("message") or "Project start failed")
        _err(f"h2code: {code} project {project}: {message}")
        return 2
    state = final[0]
    _out(f"h2code: project {project} reloaded (state={state})")
    return 0


def _run(*, debug: bool = False) -> int:
    """
    # 启动常驻运行时 / Start the resident runtime

    ## Args
    ```
    debug (bool): # 是否启用 debug 模式（DEBUG 日志 + temp['sys','debug'] + ctx.debug）。
        # Enable debug mode (DEBUG logs + temp['sys','debug'] + ctx.debug).
    ```

    ## Returns
    ```
    int: # 退出码（0 正常，1 异常，2 实例锁错误）。Exit code (0 ok, 1 failure, 2 lock error).
    ```
    """
    root = _root()
    lock = InstanceLock(root)
    try:
        acquired = lock.acquire()
    except ProcessError as exc:
        _err(f"h2code: {exc.code} {exc.message}")
        return 2
    if not acquired:
        _err("h2code: H2-6002 Instance already running")
        return 2

    stop_event = threading.Event()

    def _handle(signum: int, frame: Any) -> None:
        """# 信号处理：置停止事件。Signal handler: set stop event."""
        del signum, frame
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle)
        except ValueError, OSError:
            pass

    shared: SharedState | None = None
    data: DataManager | None = None
    log: LogWriter | None = None
    supervisor: RuntimeSupervisor | None = None
    instance_id = lock.instance_id
    started_at = time.time()
    try:
        shared = start_shared_state()
        data = DataManager(root=root, data=shared.data, temp=shared.temp)
        data.main_state = False
        temp: TempStore = data.temp
        log = LogWriter(data, project="init", debug=debug)
        project_root = root / "project"
        log.info(
            f"h2code {__version__} starting (root={root}, pid={os.getpid()}, "
            f"instance_id={instance_id})"
        )
        log.info(f"instance lock acquired: {lock.path}")
        temp_values: dict[str, Any] = {
            "debug": debug,
            "root_dir": str(root),
            "project_dir": str(project_root),
            "data_dir": str(project_root),
            "run_dir": str(root / "run"),
            "log_db": str(project_root / "sys" / "data" / "log.sqlite3"),
            "pid": os.getpid(),
            "start_time": started_at,
            "instance_id": instance_id,
        }
        for key, value in temp_values.items():
            temp.set(["sys", key], value)
        log.info(f"debug mode: {'enabled' if debug else 'disabled'}")
        log.info("data ready: " + str(project_root))
        log.info("temp['sys'] registered")
        supervisor = RuntimeSupervisor(
            root=root,
            log=log,
            shared=shared,
            instance_id=instance_id,
            started_at=started_at,
        )
        supervisor.start()
        log.info(
            f"runtime RUNNING (instance_id={instance_id}, projects={len(supervisor.projects)})"
        )
        # 主循环：监听 project/（poll 内部 rescan+激活新项目）并监听主进程状态/停止信号。
        # Main loop: watch project/ (poll rescans/activates new projects) and main state/signals.
        while not stop_event.wait(0.1):
            if data.main_state or supervisor.stop_requested:
                break
            supervisor.poll()
        data.main_state = True
        log.info("runtime stopping (main_state=True)")
        supervisor.stop_all()
        log.info(f"runtime STOPPED (instance_id={instance_id})")
        data.save()
        return 0
    except H2Error as exc:
        _err(f"h2code: {exc.code} {exc.message}")
        if log is not None:
            log.error(exc.message, error=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI boundary maps unexpected failures
        _err(f"h2code: H2-9003 {type(exc).__name__}: {exc}")
        if log is not None:
            log.error("unexpected runtime failure", error=exc)
        return 1
    finally:
        if data is not None:
            try:
                data.main_state = True
            except Exception:  # noqa: BLE001 - teardown best effort
                pass
        if supervisor is not None:
            try:
                supervisor.stop_all()
            except Exception:  # noqa: BLE001 - teardown best effort
                pass
        if data is not None:
            try:
                data.save()
            except Exception:  # noqa: BLE001 - teardown best effort
                pass
            try:
                data.close()
            except Exception:  # noqa: BLE001 - teardown best effort
                pass
        if shared is not None:
            try:
                shared.manager.shutdown()
            except Exception:  # noqa: BLE001 - teardown best effort
                pass
        lock.release()


def main(argv: list[str] | None = None) -> int:
    """
    # CLI 入口 / CLI entry

    ## Args
    ```
    argv (list[str] | None): # 参数；None 用 sys.argv[1:]。Arguments; None uses sys.argv[1:].
    ```

    ## Returns
    ```
    int: # 退出码。Exit code.
    ```
    """
    args = list(sys.argv[1:] if argv is None else argv)
    debug = _debug_requested(args)
    args = [arg for arg in args if arg != "--debug"]
    if not args or args == ["run"]:
        return _run(debug=debug)
    if args == ["version"]:
        _out(f"h2code {__version__}")
        return 0
    if args == ["status"]:
        return _status()
    if args == ["stop"]:
        return _stop()
    if len(args) == 2 and args[0] == "reload":
        return _reload(args[1])
    _err(_usage())
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
