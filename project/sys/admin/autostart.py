"""
# h2code 系统级开机守护 / h2code boot autostart

注册/取消操作系统级开机自启：macOS LaunchDaemon、Linux systemd 系统服务、Windows 开机计划任务。
只写/删自启配置，不启动或停止当前 init；当前实例继续运行，直到重启或手动停止。

macOS 非 root 安装/卸载通过 osascript 请求管理员授权；Linux 安装需要 root；Windows 需要管理员
令牌。Windows 计划任务以 SYSTEM 运行；macOS LaunchDaemon 以当前 OS 用户运行。

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import base64
import ctypes
import getpass
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PLATFORM_MACOS = "macos"
PLATFORM_LINUX = "linux"
PLATFORM_WINDOWS = "windows"
PLATFORM_UNSUPPORTED = "unsupported"
SERVICE_NAME = "h2code"
MACOS_LABEL = "com.h2code.runtime"
MACOS_PLIST = Path("/Library/LaunchDaemons/com.h2code.runtime.plist")
LINUX_UNIT = "h2code.service"
LINUX_UNIT_PATH = Path("/etc/systemd/system/h2code.service")
WINDOWS_TASK = "H2CodeRuntime"
WINDOWS_WRAPPER_REL = Path("run") / "h2code-service.ps1"
WINDOWS_LOG_REL = Path("run") / "h2code-service.log"
MACOS_STDOUT_REL = Path("run") / "h2code-service.out.log"
MACOS_STDERR_REL = Path("run") / "h2code-service.err.log"
COMMAND_TIMEOUT = 45.0
ADMIN_TIMEOUT = 300.0
_SAFE_ENV_KEYS = (
    "PATH",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "APPDATA",
    "LOCALAPPDATA",
    "LANG",
    "LC_ALL",
    "TZ",
    "TEMP",
    "TMP",
)
_POSIX_PATH_DIRS = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")


class ServiceError(RuntimeError):
    """# 自启注册失败（可向管理员展示的短原因）。Autostart failure with a user-facing reason."""


def platform_name() -> str:
    """# 当前平台名（macos/linux/windows/unsupported）。Current platform id."""
    if sys.platform == "darwin":
        return PLATFORM_MACOS
    if sys.platform.startswith("linux"):
        return PLATFORM_LINUX
    if os.name == "nt":
        return PLATFORM_WINDOWS
    return PLATFORM_UNSUPPORTED


def method_name(platform: str | None = None) -> str:
    """# 当前平台的系统守护机制名称。Autostart mechanism name for the platform."""
    name = platform or platform_name()
    if name == PLATFORM_MACOS:
        return "launchd"
    if name == PLATFORM_LINUX:
        return "systemd"
    if name == PLATFORM_WINDOWS:
        return "task-scheduler"
    return "none"


def _is_privileged() -> bool:
    """# 当前进程是否具备安装系统服务的权限。Whether the process has install privilege."""
    if os.name == "nt":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:  # noqa: BLE001 - unknown token state is treated as unprivileged
            return False
    try:
        return os.geteuid() == 0
    except AttributeError:
        return False


def _current_user() -> str:
    """# 当前 OS 用户名（服务运行身份）。Current OS user name."""
    try:
        return str(getpass.getuser())
    except Exception:  # noqa: BLE001 - fall back to environment
        return str(os.environ.get("USER") or os.environ.get("USERNAME") or "root")


def _compact_output(proc: subprocess.CompletedProcess[str], limit: int = 500) -> str:
    """# 合并 stdout/stderr 并截断。Combine and truncate command output."""
    text = (proc.stderr or "").strip() or (proc.stdout or "").strip()
    return " ".join(text.split())[:limit]


def _run(
    args: list[Any], *, timeout: float = COMMAND_TIMEOUT
) -> subprocess.CompletedProcess[str]:
    """# 执行系统命令并捕获 UTF-8 输出。Run a system command and capture UTF-8 output."""
    extra: dict[str, Any] = {}
    if os.name == "nt":
        extra["creationflags"] = int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return subprocess.run(
            [str(part) for part in args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            **extra,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ServiceError("无法执行系统命令: " + str(args[0] if args else "")) from exc


def _powershell_exe() -> str:
    """# 查找 Windows PowerShell。Locate Windows PowerShell."""
    found = shutil.which("powershell.exe") or shutil.which("powershell")
    if found:
        return found
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return str(Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def _schtasks_exe() -> str:
    """# 查找 schtasks.exe。Locate schtasks.exe."""
    found = shutil.which("schtasks.exe") or shutil.which("schtasks")
    if found:
        return found
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return str(Path(root) / "System32" / "schtasks.exe")


def _ps_quote(value: Any) -> str:
    """# PowerShell 单引号字符串。Quote a PowerShell single-quoted string."""
    return "'" + str(value).replace("'", "''") + "'"


def _ps_encode(script: str) -> str:
    """# 编码 PowerShell -EncodedCommand 参数。Encode a PowerShell -EncodedCommand."""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _run_powershell(
    script: str, *, timeout: float = COMMAND_TIMEOUT
) -> subprocess.CompletedProcess[str]:
    """# 用 PowerShell 执行脚本（不经 shell 拼接）。Run a PowerShell script without shell interpolation."""
    return _run(
        [
            _powershell_exe(),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            _ps_encode(script),
        ],
        timeout=timeout,
    )


def _apple_string(value: str) -> str:
    """# 转义 AppleScript 双引号字符串。Escape an AppleScript double-quoted string."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _admin_shell(command: str) -> subprocess.CompletedProcess[str]:
    """# 通过 macOS 管理员授权执行 shell 命令。Run a macOS shell command with admin authorization."""
    script = 'do shell script "' + _apple_string(command) + '" with administrator privileges'
    return _run(["/usr/bin/osascript", "-e", script], timeout=ADMIN_TIMEOUT)


def _root_and_python(root: Any, python_exe: Any = None) -> tuple[Path, str]:
    """# 校验并返回运行根与 Python 可执行文件。Validate and return runtime root and Python."""
    root_path = Path(str(root or "")).expanduser().resolve()
    init_path = root_path / "init.py"
    if not init_path.is_file():
        raise ServiceError("找不到 init.py: " + str(init_path))
    python = str(python_exe or sys.executable or "").strip()
    if not python:
        raise ServiceError("找不到 Python 解释器")
    python_path = Path(python).absolute()
    if not python_path.is_file():
        raise ServiceError("Python 解释器不存在: " + python)
    return root_path, str(python_path)


def _service_env(python_exe: str) -> dict[str, str]:
    """# 收集自启服务需要的安全环境变量（不含密钥）。Collect safe environment for the service."""
    env: dict[str, str] = {}
    for key in _SAFE_ENV_KEYS:
        value = os.environ.get(key)
        if isinstance(value, str) and value:
            env[key] = value
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    home = env.get("HOME") or env.get("USERPROFILE")
    if not home:
        try:
            home = str(Path.home())
        except RuntimeError:
            home = ""
    if home:
        env["HOME"] = home
        if platform_name() == PLATFORM_WINDOWS:
            env.setdefault("USERPROFILE", home)
    platform = platform_name()
    additions: list[str] = []
    python_dir = str(Path(python_exe).parent)
    if python_dir:
        additions.append(python_dir)
    if platform == PLATFORM_WINDOWS:
        system_root = os.environ.get("SystemRoot") or r"C:\Windows"
        additions.extend(
            [
                str(Path(system_root) / "System32"),
                str(Path(system_root) / "System32" / "Wbem"),
                system_root,
            ]
        )
    else:
        if platform == PLATFORM_MACOS:
            additions.insert(0, "/opt/homebrew/bin")
        additions.extend(_POSIX_PATH_DIRS)
    parts = [item for item in env.get("PATH", "").split(os.pathsep) if item]
    for item in additions:
        if item and item not in parts:
            parts.append(item)
    env["PATH"] = os.pathsep.join(parts)
    return env


def _systemd_quote(value: Any) -> str:
    """# systemd unit 字符串转义。Escape a systemd unit string."""
    text = str(value).replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
    return '"' + text + '"'


def _linux_unit(root: Path, python_exe: str) -> str:
    """# 生成 systemd system unit。Build the systemd unit text."""
    env = _service_env(python_exe)
    lines = [
        "[Unit]",
        "Description=h2code runtime",
        "After=network-online.target",
        "Wants=network-online.target",
        "",
        "[Service]",
        "Type=simple",
        "User=" + _current_user(),
        "WorkingDirectory=" + _systemd_quote(str(root)),
    ]
    for key, value in env.items():
        lines.append("Environment=" + _systemd_quote(key + "=" + value))
    lines.extend(
        [
            "ExecStart="
            + " ".join(
                [
                    _systemd_quote(python_exe),
                    "-u",
                    _systemd_quote(str(root / "init.py")),
                    "run",
                ]
            ),
            "Restart=on-failure",
            "RestartSec=3",
            "TimeoutStopSec=20",
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=h2code",
            "",
            "[Install]",
            "WantedBy=multi-user.target",
            "",
        ]
    )
    return "\n".join(lines)


def _macos_plist(root: Path, python_exe: str) -> bytes:
    """# 生成 macOS LaunchDaemon plist。Build the LaunchDaemon plist bytes."""
    env = _service_env(python_exe)
    payload: dict[str, Any] = {
        "Label": MACOS_LABEL,
        "ProgramArguments": [python_exe, "-u", str(root / "init.py"), "run"],
        "WorkingDirectory": str(root),
        "UserName": _current_user(),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "EnvironmentVariables": env,
        "StandardOutPath": str(root / MACOS_STDOUT_REL),
        "StandardErrorPath": str(root / MACOS_STDERR_REL),
    }
    return plistlib.dumps(payload, fmt=plistlib.FMT_XML)


def _windows_wrapper(root: Path, python_exe: str) -> str:
    """# 生成 Windows 任务启动 PowerShell 包装脚本。Build the Windows service launcher script."""
    env = _service_env(python_exe)
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "Set-Location -LiteralPath " + _ps_quote(str(root)),
    ]
    for key, value in env.items():
        lines.append("$env:" + key + " = " + _ps_quote(value))
    lines.append(
        "& " + _ps_quote(python_exe) + " -u " + _ps_quote(str(root / "init.py")) + " run *>> "
        + _ps_quote(str(root / WINDOWS_LOG_REL))
    )
    lines.extend(["exit $LASTEXITCODE", ""])
    return "\n".join(lines)


def _windows_register_script(root: Path, wrapper: Path) -> str:
    """# 生成注册 Windows 开机计划任务的 PowerShell 脚本。Build the ScheduledTask registration script."""
    args = (
        "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "
        + '"' + str(wrapper) + '"'
    )
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$action = New-ScheduledTaskAction -Execute " + _ps_quote(_powershell_exe())
        + " -Argument " + _ps_quote(args) + " -WorkingDirectory " + _ps_quote(str(root)),
        "$trigger = New-ScheduledTaskTrigger -AtStartup",
        "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries "
        "-DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 "
        "-RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)",
        "$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount "
        "-RunLevel Highest",
        "Register-ScheduledTask -TaskName " + _ps_quote(WINDOWS_TASK) + " -Action $action "
        "-Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null",
    ]
    return "\n".join(lines)


def _macos_status(root: Path | None = None) -> dict[str, Any]:
    """# macOS LaunchDaemon 状态。macOS LaunchDaemon status."""
    del root
    return {
        "platform": PLATFORM_MACOS,
        "method": method_name(PLATFORM_MACOS),
        "supported": True,
        "installed": MACOS_PLIST.is_file(),
        "enabled": MACOS_PLIST.is_file(),
        "active": None,
        "needs_admin": not _is_privileged(),
        "service": MACOS_LABEL,
        "path": str(MACOS_PLIST),
        "detail": "",
    }


def _macos_install(root: Path, python_exe: str) -> dict[str, Any]:
    """# 安装 macOS LaunchDaemon（下次开机生效）。Install the LaunchDaemon."""
    (root / "run").mkdir(parents=True, exist_ok=True)
    data = _macos_plist(root, python_exe)
    temp = tempfile.NamedTemporaryFile(prefix="h2code-plist-", suffix=".plist", delete=False)
    temp_path = Path(temp.name)
    try:
        temp.write(data)
        temp.close()
        temp_path.chmod(0o644)
        if _is_privileged():
            proc = _run(
                [
                    "/usr/bin/install",
                    "-m",
                    "644",
                    "-o",
                    "root",
                    "-g",
                    "wheel",
                    str(temp_path),
                    str(MACOS_PLIST),
                ]
            )
            if proc.returncode != 0:
                raise ServiceError("安装 LaunchDaemon 失败: " + _compact_output(proc))
            _run(["/bin/launchctl", "enable", "system/" + MACOS_LABEL])
        else:
            install_cmd = (
                "/usr/bin/install -m 644 -o root -g wheel "
                + shlex.quote(str(temp_path))
                + " "
                + shlex.quote(str(MACOS_PLIST))
            )
            enable_cmd = "/bin/launchctl enable " + shlex.quote("system/" + MACOS_LABEL)
            proc = _admin_shell(install_cmd + " && (" + enable_cmd + " || true)")
            if proc.returncode != 0 and not MACOS_PLIST.is_file():
                raise ServiceError("安装 LaunchDaemon 失败: " + _compact_output(proc))
        if not MACOS_PLIST.is_file():
            raise ServiceError("安装 LaunchDaemon 后未找到 plist")
    finally:
        try:
            temp.close()
        except Exception:  # noqa: BLE001 - cleanup best effort
            pass
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
    result = _macos_status(root)
    result["message"] = "已注册 macOS LaunchDaemon（下次开机生效）"
    return result


def _macos_uninstall(root: Path) -> dict[str, Any]:
    """# 移除 macOS LaunchDaemon（不停止当前实例）。Remove the LaunchDaemon without stopping init."""
    del root
    if not MACOS_PLIST.is_file():
        result = _macos_status()
        result["message"] = "未注册 macOS LaunchDaemon"
        return result
    if _is_privileged():
        try:
            MACOS_PLIST.unlink()
        except OSError as exc:
            raise ServiceError("移除 LaunchDaemon 失败: " + str(exc)) from exc
        _run(["/bin/launchctl", "disable", "system/" + MACOS_LABEL])
    else:
        command = (
            "/bin/rm -f "
            + shlex.quote(str(MACOS_PLIST))
            + "; (/bin/launchctl disable "
            + shlex.quote("system/" + MACOS_LABEL)
            + " || true); exit 0"
        )
        proc = _admin_shell(command)
        if proc.returncode != 0 and MACOS_PLIST.is_file():
            raise ServiceError("移除 LaunchDaemon 失败: " + _compact_output(proc))
    result = _macos_status()
    result["message"] = "已卸载 macOS LaunchDaemon（当前实例继续运行）"
    return result


def _systemd_available() -> bool:
    """# systemd 是否真正在运行（WSL1 等仅有 systemctl 时返回 False）。Whether systemd is running."""
    if not shutil.which("systemctl"):
        return False
    try:
        comm = Path("/proc/1/comm").read_text(encoding="utf-8").strip()
    except OSError:
        comm = ""
    if comm == "systemd":
        return True
    return Path("/run/systemd/system").is_dir()


def _linux_status(root: Path | None = None) -> dict[str, Any]:
    """# Linux systemd 服务状态。Linux systemd service status."""
    del root
    systemctl = shutil.which("systemctl")
    installed = LINUX_UNIT_PATH.is_file()
    enabled = False
    active: bool | None = None
    supported = _systemd_available()
    detail = ""
    if not systemctl:
        detail = "未找到 systemctl"
    elif not supported:
        detail = "未检测到以 PID 1 运行的 systemd（WSL1 等环境不支持系统级注册）"
    if supported and installed:
        enabled = _run([systemctl, "is-enabled", LINUX_UNIT], timeout=8).returncode == 0
        active = _run([systemctl, "is-active", LINUX_UNIT], timeout=8).returncode == 0
    return {
        "platform": PLATFORM_LINUX,
        "method": method_name(PLATFORM_LINUX),
        "supported": supported,
        "installed": installed,
        "enabled": enabled,
        "active": active,
        "needs_admin": not _is_privileged(),
        "service": LINUX_UNIT,
        "path": str(LINUX_UNIT_PATH),
        "detail": detail,
    }


def _linux_install(root: Path, python_exe: str) -> dict[str, Any]:
    """# 安装并 enable systemd 服务（不立即启动）。Write and enable the systemd service."""
    if not _is_privileged():
        raise ServiceError("安装 systemd 服务需要 root")
    systemctl = shutil.which("systemctl")
    if not systemctl:
        raise ServiceError("当前系统没有 systemctl/systemd")
    if not _systemd_available():
        raise ServiceError("systemd 未以 PID 1 运行（例如 WSL1），无法注册系统级服务")
    unit = _linux_unit(root, python_exe)
    try:
        LINUX_UNIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        LINUX_UNIT_PATH.write_text(unit, encoding="utf-8")
        LINUX_UNIT_PATH.chmod(0o644)
    except OSError as exc:
        raise ServiceError("写入 systemd unit 失败: " + str(exc)) from exc
    try:
        proc = _run([systemctl, "daemon-reload"])
        if proc.returncode != 0:
            raise ServiceError("systemctl daemon-reload 失败: " + _compact_output(proc))
        proc = _run([systemctl, "enable", LINUX_UNIT])
        if proc.returncode != 0:
            raise ServiceError("systemctl enable 失败: " + _compact_output(proc))
    except Exception:
        LINUX_UNIT_PATH.unlink(missing_ok=True)
        try:
            _run([systemctl, "daemon-reload"])
        except Exception:  # noqa: BLE001 - best effort rollback
            pass
        raise
    result = _linux_status(root)
    result["message"] = "已注册 systemd 服务（下次开机生效）"
    return result


def _linux_uninstall(root: Path) -> dict[str, Any]:
    """# 取消并移除 systemd 服务（不停止当前实例）。Disable and remove the systemd unit."""
    if not _is_privileged():
        raise ServiceError("卸载 systemd 服务需要 root")
    systemctl = shutil.which("systemctl")
    if systemctl:
        _run([systemctl, "disable", LINUX_UNIT], timeout=8)
    try:
        LINUX_UNIT_PATH.unlink(missing_ok=True)
    except OSError as exc:
        raise ServiceError("移除 systemd unit 失败: " + str(exc)) from exc
    if systemctl:
        _run([systemctl, "daemon-reload"], timeout=15)
    result = _linux_status(root)
    result["message"] = "已卸载 systemd 服务（当前实例继续运行）"
    return result


def _windows_status(root: Path | None = None) -> dict[str, Any]:
    """# Windows 计划任务状态。Windows Scheduled Task status."""
    installed = False
    supported = bool(shutil.which("powershell.exe") or shutil.which("powershell"))
    if supported:
        proc = _run([_schtasks_exe(), "/Query", "/TN", WINDOWS_TASK, "/FO", "LIST"], timeout=10)
        installed = proc.returncode == 0
    wrapper = (Path(root) if root is not None else Path(".")) / WINDOWS_WRAPPER_REL
    return {
        "platform": PLATFORM_WINDOWS,
        "method": method_name(PLATFORM_WINDOWS),
        "supported": supported,
        "installed": installed,
        "enabled": installed,
        "active": None,
        "needs_admin": not _is_privileged(),
        "service": WINDOWS_TASK,
        "path": str(wrapper),
        "detail": "" if supported else "未找到 PowerShell",
    }


def _windows_install(root: Path, python_exe: str) -> dict[str, Any]:
    """# 注册 Windows 开机计划任务（不立即启动）。Register the Windows startup task."""
    if not _is_privileged():
        raise ServiceError("注册 Windows 计划任务需要管理员权限")
    supported = bool(shutil.which("powershell.exe") or shutil.which("powershell"))
    if not supported:
        raise ServiceError("当前系统没有 PowerShell")
    (root / "run").mkdir(parents=True, exist_ok=True)
    wrapper = root / WINDOWS_WRAPPER_REL
    try:
        wrapper.write_text(_windows_wrapper(root, python_exe), encoding="utf-8-sig")
    except OSError as exc:
        raise ServiceError("写入 Windows 启动脚本失败: " + str(exc)) from exc
    proc = _run_powershell(_windows_register_script(root, wrapper), timeout=120)
    if proc.returncode != 0:
        wrapper.unlink(missing_ok=True)
        raise ServiceError("注册 Windows 计划任务失败: " + _compact_output(proc))
    result = _windows_status(root)
    if not result["installed"]:
        raise ServiceError("注册 Windows 计划任务后未找到任务")
    result["message"] = "已注册 Windows 开机计划任务（下次开机生效）"
    return result


def _windows_uninstall(root: Path) -> dict[str, Any]:
    """# 注销 Windows 计划任务（不停止当前实例）。Unregister the Windows task."""
    if not _is_privileged():
        raise ServiceError("注销 Windows 计划任务需要管理员权限")
    script = (
        "$ErrorActionPreference = 'Stop'\n"
        "$task = Get-ScheduledTask -TaskName "
        + _ps_quote(WINDOWS_TASK)
        + " -ErrorAction SilentlyContinue\n"
        "if ($null -ne $task) { Unregister-ScheduledTask -TaskName " + _ps_quote(WINDOWS_TASK)
        + " -Confirm:$false }\n"
    )
    proc = _run_powershell(script)
    if proc.returncode != 0:
        raise ServiceError("注销 Windows 计划任务失败: " + _compact_output(proc))
    try:
        (root / WINDOWS_WRAPPER_REL).unlink(missing_ok=True)
    except OSError as exc:
        raise ServiceError("移除 Windows 启动脚本失败: " + str(exc)) from exc
    result = _windows_status(root)
    result["message"] = "已注销 Windows 开机计划任务（当前实例继续运行）"
    return result


def status(root: Any = None) -> dict[str, Any]:
    """# 读取当前平台自启状态。Return autostart status for the current platform."""
    platform = platform_name()
    root_path = Path(str(root)).expanduser().resolve() if root else None
    if platform == PLATFORM_MACOS:
        info = _macos_status(root_path)
    elif platform == PLATFORM_LINUX:
        info = _linux_status(root_path)
    elif platform == PLATFORM_WINDOWS:
        info = _windows_status(root_path)
    else:
        info = {
            "platform": platform,
            "method": method_name(platform),
            "supported": False,
            "installed": False,
            "enabled": False,
            "active": None,
            "needs_admin": not _is_privileged(),
            "service": SERVICE_NAME,
            "path": "",
            "detail": "当前系统不支持开机自启注册",
        }
    return info


def install(root: Any, python_exe: Any = None) -> dict[str, Any]:
    """# 注册当前平台的系统级开机自启。Register system-level boot autostart."""
    platform = platform_name()
    if platform == PLATFORM_UNSUPPORTED:
        raise ServiceError("当前系统不支持开机自启注册")
    root_path, python = _root_and_python(root, python_exe)
    if platform == PLATFORM_MACOS:
        return _macos_install(root_path, python)
    if platform == PLATFORM_LINUX:
        return _linux_install(root_path, python)
    return _windows_install(root_path, python)


def uninstall(root: Any, python_exe: Any = None) -> dict[str, Any]:
    """# 取消当前平台的系统级开机自启。Unregister system-level boot autostart."""
    platform = platform_name()
    if platform == PLATFORM_UNSUPPORTED:
        raise ServiceError("当前系统不支持开机自启注册")
    root_path, _python = _root_and_python(root, python_exe)
    if platform == PLATFORM_MACOS:
        return _macos_uninstall(root_path)
    if platform == PLATFORM_LINUX:
        return _linux_uninstall(root_path)
    return _windows_uninstall(root_path)
