"""
# 项目进程监督 / Project process supervision

RuntimeSupervisor 发现 project/*/config.json，为每个项目维护 ProjectSupervisor：启动子进程、
读取状态、诊断启动失败、对 RUNNING 项目意外退出做退避重启、停止并清理进程树；聚合写入
run/status.json。启动失败/配置非法 = 项目不启动（FAILED，不自动重启）；运行中崩溃才重启。
RuntimeSupervisor discovers project/*/config.json and keeps one ProjectSupervisor per project:
spawns the child, reads status, detects start failures, backs off/restarts unexpectedly exited
RUNNING projects, stops and kills process trees, and writes aggregate run/status.json. Startup or
config failure means the project is not started (FAILED, no auto restart); only RUNNING crashes
restart automatically.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) STATES (tuple[str, ...]): # 项目状态集合。Project states.
```

## Classes
```
class ProjectSupervisor: # 单项目监督。Per-project supervision.
class RuntimeSupervisor: # 多项目运行时监督。Runtime-wide supervision.
```
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from h2code.data.shared import SharedState, manager_env
from h2code.error import ConfigError
from h2code.process.fileio import write_text_atomic
from h2code.runtime.config import ProjectConfig, discover_projects, load_project_config

STATES: tuple[str, ...] = (
    "STOPPED",
    "STARTING",
    "RUNNING",
    "STOPPING",
    "RESTARTING",
    "FAILED",
    "DISABLED",
)

# 无实质状态变化时，聚合 run/status.json 的 updated_at 心跳间隔（秒）。
# Heartbeat for aggregate run/status.json without material changes (seconds).
STATUS_HEARTBEAT_SECONDS = 5.0


def _status_path(root: Path, project_id: str) -> Path:
    """# 项目状态文件路径（内部）。Project status file path (internal)."""
    return root / "run" / "projects" / f"{project_id}.json"


def _remove_file(path: Path) -> None:
    """# 删除文件（忽略缺失）。Remove a file, ignoring absence."""
    try:
        path.unlink()
    except OSError:
        pass


@dataclass(slots=True)
class ProjectSupervisor:
    """
    # 单项目监督 / Per-project supervision

    ## Attributes
    ```
    id (str): # 项目 ID。Project id.
    state (str): # 当前状态。Current state.
    process (subprocess.Popen[bytes] | None): # 子进程；None 表示未运行。Child or None.
    restarts (int): # 已安排的崩溃重启次数。Crash restarts scheduled.
    crash_count (int): # 连续崩溃次数。Consecutive crash count.
    manual_override (bool): # 显式 start 覆盖 disabled（仅本次生命周期）。Explicit-start override.
    ```
    """

    root: Path
    directory: Path
    log: Any
    env: dict[str, str]
    instance_id: str
    config: ProjectConfig | None = None
    error: dict[str, Any] | None = None
    restart_limit: int = 5
    backoff_base: float = 0.2
    backoff_max: float = 2.0
    stable_reset: float = 10.0
    stop_timeout: float = 5.0
    state: str = "STOPPED"
    process: subprocess.Popen[bytes] | None = None
    pid: int | None = None
    started_at: float | None = None
    updated_at: float = field(default_factory=time.time)
    restarts: int = 0
    crash_count: int = 0
    next_retry_at: float | None = None
    desired: bool = False
    activated: bool = False
    manual_override: bool = False
    running_since: float | None = None
    exit_code: int | None = None
    servers: list[dict[str, Any]] = field(default_factory=list)
    watch_debounce: float = 0.25
    _watch_baseline: tuple[Any, ...] | None = None
    _watch_pending: tuple[Any, ...] | None = None
    _watch_pending_since: float | None = None
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    @property
    def id(self) -> str:
        """# 项目 ID。Project id."""
        return self.directory.name

    def snapshot(self) -> dict[str, Any]:
        """# 当前快照（写状态/CLI 用）。Current snapshot for status/CLI."""
        return {
            "id": self.id,
            "state": self.state,
            "pid": self.pid if self.process is not None else None,
            "restarts": self.restarts,
            "crashes": self.crash_count,
            "desired": self.desired,
            "entry": (
                {"module": self.config.entry_module, "class": self.config.entry_class}
                if self.config is not None
                else None
            ),
            "servers": list(self.servers),
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "exit_code": self.exit_code,
            "error": self.error,
        }

    def _write_own_status(self) -> None:
        """# 写项目状态文件（init 侧；失败忽略）。Write project status file (best effort)."""
        target = _status_path(self.root, self.id)
        try:
            write_text_atomic(target, json.dumps(self.snapshot(), ensure_ascii=False, indent=2))
        except OSError:
            pass

    def _read_worker_status(self) -> dict[str, Any] | None:
        """# 读取 worker 写的状态（内部）。Read worker-written status (internal)."""
        try:
            raw = json.loads(_status_path(self.root, self.id).read_text(encoding="utf-8"))
        except OSError, ValueError:
            return None
        return raw if isinstance(raw, dict) else None

    def _spawn(self) -> None:
        """# 启动子进程（内部）。Spawn the child process (internal)."""
        self._remove_worker_status()
        self.state = "STARTING"
        self.desired = True
        self.started_at = time.time()
        self.updated_at = self.started_at
        self._reset_watch()
        self.next_retry_at = None
        self.exit_code = None
        self.servers = []
        self._write_own_status()
        self.log.info(f"project {self.id} starting", instance_id=self.instance_id)
        command = [
            sys.executable,
            "-m",
            "h2code.process.worker",
            "--root",
            str(self.root),
            "--project",
            self.id,
            "--instance-id",
            self.instance_id,
        ]
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
        try:
            self.process = subprocess.Popen(
                command,
                cwd=str(self.root),
                env=self.env,
                stdin=subprocess.PIPE,
                start_new_session=(os.name == "posix"),
                creationflags=creationflags,
            )
        except OSError as exc:
            self.process = None
            self.pid = None
            self.desired = False
            self.state = "FAILED"
            self.error = {
                "code": "H2-4002",
                "message": "Project start failed",
                "context": {"reason": "spawn failed", "error": type(exc).__name__},
            }
            self.updated_at = time.time()
            self.log.error(f"project {self.id} spawn failed", error=exc)
            self._write_own_status()
            return
        self.pid = self.process.pid
        self.updated_at = time.time()
        self._write_own_status()

    def _remove_worker_status(self) -> None:
        """# 清理上次 worker 状态（内部）。Remove stale worker status (internal)."""
        _remove_file(_status_path(self.root, self.id))

    def _watch_signature(self) -> tuple[Any, ...]:
        """# 入口/config 文件指纹（内部）。Entry/config watch fingerprint (internal)."""

        def digest(path: Path) -> str | None:
            try:
                return hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                return None

        config_digest = digest(self.directory / "config.json")
        entry = self.config.entry_module if self.config is not None else None
        entry_digests: tuple[str | None, ...] = ()
        if entry is not None:
            base = self.directory / entry
            entry_digests = tuple(
                digest(Path(str(base) + extension)) for extension in (".py", ".pyc", ".kai")
            )
        return (config_digest, entry, entry_digests)

    def _reset_watch(self) -> None:
        """# 重置监听基线（内部）。Reset the watch baseline (internal)."""
        self._watch_baseline = self._watch_signature()
        self._watch_pending = None
        self._watch_pending_since = None

    def _check_watch(self, now: float) -> None:
        """# 检测入口/config 变化并防抖重载（内部）。Detect entry/config edits and reload (internal)."""
        if self._watch_baseline is None:
            self._reset_watch()
            return
        if self.state in {"STARTING", "STOPPING"}:
            return
        if self.state == "STOPPED" and not self.desired:
            self._reset_watch()
            return
        current = self._watch_signature()
        if current == self._watch_baseline:
            self._watch_pending = None
            return
        if self._watch_pending != current:
            self._watch_pending = current
            self._watch_pending_since = now
            return
        if (
            self._watch_pending_since is not None
            and now - self._watch_pending_since < self.watch_debounce
        ):
            return
        self.log.info(f"project {self.id} entry/config changed; reloading", reason="watch")
        self.reload(log_reason="watch")

    def _terminate_tree(self, proc: subprocess.Popen[bytes], sig: int | None) -> None:
        """# 向进程树发信号（内部；Windows 用 CTRL_BREAK 优雅停止/taskkill 强制）。Signal a tree."""
        if proc.poll() is not None:
            return
        if os.name == "posix":
            target = signal.SIGKILL if sig is None else sig
            try:
                os.killpg(os.getpgid(proc.pid), target)
                return
            except ProcessLookupError, PermissionError, OSError:
                pass
            try:
                proc.send_signal(target)
            except OSError:
                pass
            return
        # Windows: children are spawned with CREATE_NEW_PROCESS_GROUP. A graceful stop sends
        # CTRL_BREAK_EVENT to that group (worker handles SIGBREAK); SIGKILL/None force-kills the
        # tree.
        ctrl_break = getattr(signal, "CTRL_BREAK_EVENT", None)
        if sig == signal.SIGTERM and ctrl_break is not None:
            try:
                proc.send_signal(ctrl_break)
                return
            except OSError, ValueError:
                pass
            try:
                proc.terminate()
            except OSError:
                pass
            return
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                check=False,
                timeout=5,
            )
        except OSError, subprocess.SubprocessError:
            try:
                proc.kill()
            except OSError:
                pass

    def _close_proc_stdin(self, proc: subprocess.Popen[bytes]) -> None:
        """# 关闭子进程 stdin 管道（内部）。Close the child stdin pipe (internal)."""
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass

    def _reap_group(self, pid: int) -> None:
        """# 清理已退出 leader 的残留进程组成员（内部）。Reap stragglers in a dead leader group (internal)."""
        if os.name != "posix":
            return
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError, PermissionError, OSError:
            pass

    def start(self) -> None:
        """
        # 启动项目 / Start the project

        配置非法/禁用时不启动；否则拉起子进程。P3 启动失败 = FAILED，不自动重试。
        Invalid/disabled configs are not started; otherwise spawns the child. P3 start failure is
        FAILED with no auto retry.

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        with self._lock:
            if self.config is None or not self.config.enabled:
                if self.config is None:
                    self.state = "FAILED"
                else:
                    self.state = "DISABLED"
                self.desired = False
                self._write_own_status()
                return
            self.activated = True
            self.crash_count = 0
            self.restarts = 0
            self.error = None
            self._spawn()

    def _handle_crash(self, now: float, exit_code: int) -> None:
        """# 处理 RUNNING 项目意外退出（内部）。Handle an unexpected exit of a RUNNING project."""
        self.crash_count += 1
        if self.crash_count >= self.restart_limit:
            self.state = "FAILED"
            self.desired = False
            self.error = {
                "code": "H2-4002",
                "message": "Project start failed",
                "context": {
                    "reason": "crash limit reached",
                    "exit_code": exit_code,
                    "crashes": self.crash_count,
                },
            }
            self.running_since = None
            self.updated_at = now
            self.log.error(
                f"project {self.id} failed after repeated crashes",
                code="H2-4002",
                exit_code=exit_code,
                crashes=self.crash_count,
            )
            self._write_own_status()
            return
        delay = min(self.backoff_base * (2 ** (self.crash_count - 1)), self.backoff_max)
        self.restarts += 1
        self.state = "RESTARTING"
        self.next_retry_at = now + delay
        self.running_since = None
        self.updated_at = now
        self.error = {
            "code": "H2-4002",
            "message": "Project start failed",
            "context": {
                "reason": "unexpected exit",
                "exit_code": exit_code,
                "crashes": self.crash_count,
            },
        }
        self.log.warning(
            f"project {self.id} exited unexpectedly; restarting in {delay:.2f}s",
            code="H2-4002",
            exit_code=exit_code,
            restarts=self.restarts,
            crashes=self.crash_count,
        )
        self._write_own_status()

    def poll(self, now: float | None = None) -> None:
        """
        # 轮询项目状态 / Poll project state

        ## Args
        ```
        now (float | None): # 时间；None 用当前时间。Time or None.
        ```
        """
        moment = time.time() if now is None else now
        with self._lock:
            self._check_watch(moment)
            if self.state == "RUNNING" and self.running_since is not None:
                if moment - self.running_since >= self.stable_reset:
                    self.crash_count = 0
            if self.process is None:
                if (
                    self.desired
                    and self.state == "RESTARTING"
                    and self.next_retry_at is not None
                    and moment >= self.next_retry_at
                ):
                    self._spawn()
                return
            worker = self._read_worker_status()
            if worker is not None and self.state == "STARTING" and worker.get("state") == "RUNNING":
                self.state = "RUNNING"
                self.running_since = moment
                self.started_at = float(worker.get("started_at", self.started_at or moment))
                self.pid = int(worker.get("pid", self.pid or 0))
                self.error = None
                self.servers = list(worker.get("servers") or [])
                self.updated_at = moment
                self.log.info(f"project {self.id} running", pid=self.pid, restarts=self.restarts)
                self._write_own_status()
            elif (
                worker is not None and self.state == "RUNNING" and worker.get("state") == "RUNNING"
            ):
                self.servers = list(worker.get("servers") or self.servers)
            rc = self.process.poll()
            if rc is None:
                return
            leader_pid = self.process.pid
            self._close_proc_stdin(self.process)
            self._reap_group(leader_pid)
            self.exit_code = int(rc)
            self.process = None
            self.pid = None
            self.updated_at = moment
            if not self.desired:
                self.state = "STOPPED"
                self.running_since = None
                self._write_own_status()
                return
            worker_failed = worker is not None and worker.get("state") == "FAILED"
            if self.state == "STARTING" or worker_failed:
                self.state = "FAILED"
                self.desired = False
                self.running_since = None
                if worker_failed and isinstance(worker.get("error"), dict):
                    self.error = worker["error"]
                else:
                    self.error = {
                        "code": "H2-4002",
                        "message": "Project start failed",
                        "context": {"reason": "startup exit", "exit_code": self.exit_code},
                    }
                self.log.error(
                    f"project {self.id} failed to start",
                    code=self.error.get("code", "H2-4002"),
                    exit_code=self.exit_code,
                )
                self._write_own_status()
                return
            self._handle_crash(moment, self.exit_code)

    def stop(self, timeout: float | None = None) -> None:
        """
        # 停止项目并清理进程树 / Stop the project and reap its process tree

        ## Args
        ```
        timeout (float | None): # 优雅停止超时；None 用默认。Grace timeout or default.
        ```
        """
        limit = self.stop_timeout if timeout is None else timeout
        with self._lock:
            self.desired = False
            self.next_retry_at = None
            proc = self.process
            if proc is None:
                if self.state in {"STARTING", "RUNNING", "RESTARTING", "STOPPING"}:
                    self.state = "STOPPED"
                    self.running_since = None
                    self._write_own_status()
                return
            self.state = "STOPPING"
            self.updated_at = time.time()
            self._write_own_status()
            self.log.info(f"project {self.id} stopping", pid=proc.pid)
            self._terminate_tree(proc, signal.SIGTERM)
            deadline = time.monotonic() + max(0.1, limit)
            while proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            if proc.poll() is None:
                self.log.warning(f"project {self.id} did not stop in {limit:.1f}s; killing")
                self._terminate_tree(proc, getattr(signal, "SIGKILL", None))
                deadline = time.monotonic() + 2.0
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)
            self._close_proc_stdin(proc)
            self._reap_group(proc.pid)
            self.exit_code = proc.returncode
            self.process = None
            self.pid = None
            self.state = "STOPPED"
            self.running_since = None
            self.updated_at = time.time()
            self._write_own_status()
            self.log.info(f"project {self.id} stopped")

    def reload(self, *, log_reason: str = "manual", allow_disabled: bool = False) -> bool:
        """
        # 重载项目 / Reload the project

        重新读取 config.json；配置非法/禁用则停止并标记 FAILED/DISABLED；否则停旧→启新；
        重置崩溃计数。失败不回滚旧版本；旧进程先停止。
        Re-reads config.json; invalid/disabled config stops and marks FAILED/DISABLED; otherwise
        stops old and starts new; resets crash counters. No rollback; old process is stopped first.

        显式 start（allow_disabled=True）可启动 enabled=false 的项目：不修改 config.json，只在
        本次 supervisor 生命周期内有效（手动 stop 或 runtime 重启后恢复 DISABLED）；普通 reload 与
        watcher 仍遵守 enabled=false；config 改为 enabled=true 后按普通项目处理。
        An explicit start (allow_disabled=True) may run an enabled=false project without rewriting
        config.json for this supervisor lifetime (a manual stop or runtime restart clears it);
        normal reload/watch still honor enabled=false.

        ## Args
        ```
        log_reason (str): # 重载来源。Reload reason.
        allow_disabled (bool): # 是否允许显式启动 disabled 项目。Allow explicit start of disabled.
        ```

        ## Returns
        ```
        bool: # 是否已启动/进入预期状态。Whether reached the intended state.
        ```
        """
        with self._lock:
            self.activated = True
            self.log.info(f"reloading project {self.id}", reason=log_reason)
            try:
                config = load_project_config(self.directory)
            except ConfigError as exc:
                if self.process is not None:
                    self.stop()
                self.config = None
                self.error = {"code": exc.code, "message": exc.message, "context": exc.context}
                self.state = "FAILED"
                self.desired = False
                self.manual_override = False
                self.log.error(exc.message, error=exc)
                self._reset_watch()
                self._write_own_status()
                return False
            self.config = config
            if not config.enabled:
                if not allow_disabled and not self.manual_override:
                    if self.process is not None:
                        self.stop()
                    self.state = "DISABLED"
                    self.desired = False
                    self.error = None
                    self._reset_watch()
                    self._write_own_status()
                    return True
                self.manual_override = True
            else:
                self.manual_override = False
            if self.process is not None:
                self.stop()
            self.crash_count = 0
            self.restarts = 0
            self.error = None
            self.desired = True
            self._spawn()
            return True


class RuntimeSupervisor:
    """
    # 多项目运行时监督 / Runtime-wide supervision

    ## Attributes
    ```
    root (Path): # 运行根。Runtime root.
    projects (dict[str, ProjectSupervisor]): # 项目监督表。Project supervisors.
    ```

    ## Examples
    ```
    # supervisor = RuntimeSupervisor(root=root, log=log, shared=shared, instance_id="rt-1")
    # supervisor.start(); supervisor.poll(); supervisor.stop_all()
    ```
    """

    def __init__(
        self,
        *,
        root: str | Path,
        log: Any,
        shared: SharedState,
        instance_id: str,
        started_at: float | None = None,
    ) -> None:
        """
        # 构造运行时监督 / Construct runtime supervision

        ## Args
        ```
        root (str | Path): # 运行根。Runtime root.
        log (Any): # init 日志器。Init logger.
        shared (SharedState): # 共享 data/temp。Shared data/temp.
        instance_id (str): # 实例 ID。Instance id.
        started_at (float | None): # 启动时间。Start time.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.root = Path(root).resolve()
        self.log = log
        self.shared = shared
        self.instance_id = instance_id
        self.started_at = started_at if started_at is not None else time.time()
        self.projects: dict[str, ProjectSupervisor] = {}
        self._control_dir = self.root / "run" / "control"
        self._control_response_dir = self._control_dir / "responses"
        self._stop_requested = False
        self._last_status_signature: str | None = None
        self._last_status_written_at: float = 0.0
        self.env = dict(os.environ)
        self.env["H2CODE_ROOT"] = str(self.root)
        package_root = Path(__file__).resolve().parents[2]
        existing = self.env.get("PYTHONPATH", "")
        parts = [str(self.root), str(package_root)]
        if existing:
            parts.extend(part for part in existing.split(os.pathsep) if part)
        deduped: list[str] = []
        for part in parts:
            if part not in deduped:
                deduped.append(part)
        self.env["PYTHONPATH"] = os.pathsep.join(deduped)
        self.env.update(manager_env(shared))
        self._discover()

    @property
    def stop_requested(self) -> bool:
        """# 是否收到运行时停止请求（run/control stop_runtime）。Whether a runtime stop was requested."""
        return self._stop_requested

    def _discover(self) -> None:
        """# 发现并构造项目监督（不启动）。Discover and build supervisors (no start)."""
        for directory in discover_projects(self.root):
            self._add_project(directory)

    def _add_project(self, directory: Path) -> None:
        """# 为单个项目目录构造监督（内部）。Build a supervisor for one project directory (internal)."""
        project_id = directory.name
        try:
            config = load_project_config(directory)
        except ConfigError as exc:
            error = {"code": exc.code, "message": exc.message, "context": exc.context}
            supervisor = ProjectSupervisor(
                root=self.root,
                directory=directory,
                log=self.log,
                env=self.env,
                instance_id=self.instance_id,
                config=None,
                error=error,
            )
            supervisor.state = "FAILED"
            supervisor._write_own_status()
            supervisor.log.error(f"project {project_id} config invalid", error=exc)
            self.projects[project_id] = supervisor
            return
        supervisor = ProjectSupervisor(
            root=self.root,
            directory=directory,
            log=self.log,
            env=self.env,
            instance_id=self.instance_id,
            config=config,
        )
        if not config.enabled:
            supervisor.state = "DISABLED"
            supervisor.desired = False
            supervisor._write_own_status()
            self.log.info(f"project {project_id} disabled; not started")
        self.projects[project_id] = supervisor

    def rescan(self) -> list[str]:
        """# 重新扫描并登记新项目。Rescan and register new projects (no start here)."""
        added: list[str] = []
        for directory in discover_projects(self.root):
            if directory.name in self.projects:
                continue
            self._add_project(directory)
            added.append(directory.name)
        return added

    def activate_pending(self) -> list[str]:
        """# 激活符合条件且尚未激活的项目（内部）。Activate eligible projects not yet activated."""
        started: list[str] = []
        for project_id, supervisor in self.projects.items():
            if supervisor.activated or supervisor.process is not None:
                continue
            if supervisor.config is None or not supervisor.config.enabled:
                continue
            if supervisor.state != "STOPPED" or supervisor.desired:
                continue
            self.log.info(f"activating project {project_id}", reason="project-loop")
            supervisor.start()
            started.append(project_id)
        return started

    def start(self) -> None:
        """# 启动所有启用项目。Start all enabled projects."""
        for supervisor in self.projects.values():
            if supervisor.config is not None and supervisor.config.enabled:
                supervisor.start()
        self.write_status()

    def poll(self, now: float | None = None) -> None:
        """
        # 轮询所有项目 / Poll all projects

        ## Args
        ```
        now (float | None): # 时间；None 用当前时间。Time or None.
        ```
        """
        self.rescan()
        self.activate_pending()
        for supervisor in self.projects.values():
            supervisor.poll(now)
        self._process_control_requests()
        self.write_status(force=False)

    def _respond_control(
        self, request_id: str, payload: dict[str, Any], request_path: Path
    ) -> None:
        """# 写控制响应并删除请求（内部）。Write a control response and drop the request (internal)."""
        response = {"id": request_id, "created_at": time.time(), **payload}
        try:
            self._control_response_dir.mkdir(parents=True, exist_ok=True)
            target = self._control_response_dir / f"{request_id}.json"
            write_text_atomic(target, json.dumps(response, ensure_ascii=False, indent=2))
        except OSError as exc:
            self.log.warning("failed to write control response", error=exc)
        _remove_file(request_path)

    def _process_control_requests(self) -> None:
        """# 处理 run/control/*.json 手动控制请求（内部）。Process manual control requests (internal)."""
        if not self._control_dir.is_dir():
            return
        for request_path in sorted(self._control_dir.glob("*.json")):
            try:
                raw = json.loads(request_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                self.log.warning(
                    "invalid control request; dropped", error=exc, file=request_path.name
                )
                _remove_file(request_path)
                continue
            if not isinstance(raw, dict):
                self.log.warning("invalid control request; dropped", file=request_path.name)
                _remove_file(request_path)
                continue
            request_id = raw.get("id")
            action = raw.get("action")
            project = raw.get("project")
            if not isinstance(request_id, str) or not request_id or not isinstance(action, str):
                self.log.warning("control request lacks id/action; dropped", file=request_path.name)
                _remove_file(request_path)
                continue
            if not isinstance(project, str) or not project:
                self._respond_control(
                    request_id,
                    {
                        "ok": False,
                        "code": "H2-9001",
                        "message": "Runtime lifecycle error",
                        "reason": "missing project",
                    },
                    request_path,
                )
                continue
            try:
                payload = self._handle_control(action, project)
            except Exception as exc:  # noqa: BLE001 - control boundary
                self.log.error("control request failed", error=exc, action=action, project=project)
                payload = {
                    "ok": False,
                    "action": action,
                    "project": project,
                    "code": "H2-9001",
                    "message": "Runtime lifecycle error",
                }
            # 先把本轮控制动作后的状态写入 run/status.json，再回控制响应；否则 CLI 可能在
            # 响应后立即读到上一轮的旧 RUNNING（Windows 慢文件系统下稳定复现），把刚启动的
            # 项目误判为已成功重载。
            if action != "stop_runtime":
                self.write_status()
            self.log.info(
                "control request handled",
                action=action,
                project=project,
                ok=bool(payload.get("ok")),
            )
            self._respond_control(request_id, payload, request_path)

    def _handle_control(self, action: str, project: str) -> dict[str, Any]:
        """# 执行单个控制动作（内部）。Execute one control action (internal)."""
        self.rescan()
        if action == "stop_runtime":
            # Windows init.py stop 通过控制请求触发优雅停止（而非硬终止）：保存状态并调用 on_stop。
            self._stop_requested = True
            return {"ok": True, "action": action, "project": project, "stopping": True}
        if action == "reload" and project in {"*", "all"}:
            results: dict[str, Any] = {}
            all_ok = True
            for project_id in sorted(self.projects):
                supervisor = self.projects[project_id]
                ok = supervisor.reload(log_reason="manual")
                all_ok = all_ok and ok
                results[project_id] = {
                    "ok": ok,
                    "state": supervisor.state,
                    "error": supervisor.error,
                }
            return {"ok": all_ok, "action": action, "project": project, "results": results}
        supervisor = self.projects.get(project)
        if supervisor is None:
            return {
                "ok": False,
                "action": action,
                "project": project,
                "code": "H2-4001",
                "message": "Invalid project",
            }
        if action == "reload":
            ok = supervisor.reload(log_reason="manual")
            payload: dict[str, Any] = {
                "ok": ok,
                "action": action,
                "project": project,
                "state": supervisor.state,
                "error": supervisor.error,
            }
            if not ok:
                err = supervisor.error or {}
                payload["code"] = err.get("code", "H2-4002")
                payload["message"] = err.get("message", "Project start failed")
            return payload
        if action == "stop":
            supervisor.stop()
            supervisor.manual_override = False
            return {"ok": True, "action": action, "project": project, "state": supervisor.state}
        if action == "start":
            if supervisor.process is None:
                ok = supervisor.reload(log_reason="manual-start", allow_disabled=True)
            else:
                ok = True
            return {"ok": ok, "action": action, "project": project, "state": supervisor.state}
        return {
            "ok": False,
            "action": action,
            "project": project,
            "code": "H2-9001",
            "message": "Runtime lifecycle error",
        }

    def stop_all(self, timeout: float | None = None) -> None:
        """
        # 停止所有项目 / Stop all projects

        ## Args
        ```
        timeout (float | None): # 每个项目优雅停止超时。Per-project grace timeout.
        ```
        """
        for supervisor in self.projects.values():
            try:
                supervisor.stop(timeout)
            except Exception as exc:  # noqa: BLE001 - shutdown best effort
                self.log.error(f"project {supervisor.id} stop failed", error=exc)
        self.write_status(phase="STOPPED", stopped_at=time.time())

    def reload_project(self, project_id: str) -> bool:
        """
        # 重载单个项目 / Reload one project

        ## Args
        ```
        project_id (str): # 项目 ID。Project id.
        ```

        ## Returns
        ```
        bool: # 是否存在且重载成功。Whether it exists and reloaded.
        ```
        """
        self.rescan()
        supervisor = self.projects.get(project_id)
        if supervisor is None:
            return False
        result = supervisor.reload(log_reason="manual")
        self.write_status()
        return result

    def write_status(
        self,
        *,
        phase: str = "RUNNING",
        stopped_at: float | None = None,
        force: bool = True,
    ) -> None:
        """
        # 写聚合状态 run/status.json / Write aggregate run/status.json

        ## Args
        ```
        phase (str): # 运行时阶段。Runtime phase.
        stopped_at (float | None): # 停止时间。Stop time.
        force (bool): # True 总是写；False 仅变化/心跳时写。True always; False only on change/heartbeat.
        ```
        """
        now = time.time()
        projects = {name: supervisor.snapshot() for name, supervisor in self.projects.items()}
        payload: dict[str, Any] = {
            "phase": phase,
            "pid": os.getpid(),
            "instance_id": self.instance_id,
            "root": str(self.root),
            "started_at": self.started_at,
            "updated_at": now,
            "projects": projects,
        }
        if stopped_at is not None:
            payload["stopped_at"] = stopped_at
        material = {key: value for key, value in payload.items() if key != "updated_at"}
        signature = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        heartbeat_due = now - self._last_status_written_at >= STATUS_HEARTBEAT_SECONDS
        if not force and signature == self._last_status_signature and not heartbeat_due:
            return
        target = self.root / "run" / "status.json"
        try:
            write_text_atomic(target, json.dumps(payload, ensure_ascii=False, indent=2))
        except OSError as exc:
            self.log.warning("failed to write runtime status", error=exc)
            return
        self._last_status_signature = signature
        self._last_status_written_at = now


__all__: list[str] = ["STATES", "ProjectSupervisor", "RuntimeSupervisor"]
