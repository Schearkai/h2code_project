# 跨平台说明 / Cross-platform notes（Windows / macOS / Linux）

范围：h2code 框架与官方项目 `project/example`、`project/sys`。其它 `project/*` 由安装器扫描，文档由项目目录各自维护。

> 原根文档中随项目变化的平台验证历史已按项目迁出；本文件保留 h2code 通用与官方项目的跨平台信息。


## 1. 支持矩阵 / Support matrix

| 平台 | 状态 | 说明 |
|---|---|---|
| **macOS** | ✅ 已实跑（当前开发/验证环境） | macOS arm64 + Python 3.14.x；`tests/unit` 与本地 runtime 可用。 |
| **Linux** | ✅ WSL1 已实跑；原生 Linux 待实机/CI | 与 macOS 共用 POSIX 路径；WSL1 的日志/端口适配见 [DATA.md](DATA.md)、[RUNTIME.md](RUNTIME.md)。 |
| **Windows** | ✅ 已实跑（Windows 10 x64） | `msvcrt` 锁、`CREATE_NEW_PROCESS_GROUP`、`CTRL_BREAK_EVENT/SIGBREAK`、`taskkill /T /F`；进程树可选 psutil（由 sys requirements 在 Windows 安装）。 |

- Windows 命令统一用 `py -3.14`；POSIX 用 `python3`。
- 根 requirements 仅聚合官方项目（core + example + sys）；其他项目由 [install.py](../../install.py) 扫描 `project/*` 安装。


## 2. Python、安装与命令 / Python, install and commands

- 当前支持 **Python 3.14.x**（`pyproject.toml` 限制 `>=3.14,<3.15`），3.15+ 暂不支持；使用系统 Python，无需 `.venv`；`init.py` 不自动切换解释器（显式虚拟环境时直接运行其 python）。
- 依赖安装：`python3 install.py` 先安装核心 `requirements-core.txt` 与 `project/sys/requirements.txt`，再扫描 `project/*` 安装其余实际存在项目的 `project/<id>/requirements.txt`；`python3 install.py sys` 只装核心+指定项目；`--dev` 追加测试工具；`--list` / `--dry-run` 查看计划；`--sync-root` 重建官方聚合根 `requirements.txt`（core + example + sys）。各项目依赖写在各自 `project/<id>/requirements.txt`。
- 启动/管理：`python3 init.py`、`python3 init.py status`、`python3 init.py reload <id|all>`、`python3 init.py stop`；Windows 用 `py -3.14`。
- 测试：POSIX `python3 -m pytest tests/unit -q`；Windows `py -3.14 -m pytest tests/unit -q`；首次先执行 `install.py --dev`。


## 3. 进程/锁/信号 / Processes, locks and signals

- 单实例锁：POSIX `fcntl.flock`；Windows `msvcrt.locking`（`h2code/process/lock.py`）；进程退出/崩溃由内核释放，避免陈旧 PID 竞态。
- 项目 worker：`subprocess.Popen`；POSIX `start_new_session=True`（独立进程组）；Windows `CREATE_NEW_PROCESS_GROUP`（无 POSIX 进程组）。
- 优雅停：POSIX `killpg(SIGTERM)`；Windows 向进程组发 `CTRL_BREAK_EVENT`（worker 安装 `SIGBREAK` 处理器，触发与 SIGTERM 相同的停止流程）。若控制台事件不可用则退回 `terminate()`。
- 强制停：POSIX `killpg(SIGKILL)`；Windows `taskkill /PID <pid> /T /F`，失败退回 `proc.kill()`（`h2code/process/manager.py::_terminate_tree`）。
- 父进程监测：worker 轮询父 PID 存活（POSIX 另判 reparent），与平台无关；Windows 控制请求失败/硬杀 init 时 worker 自行停止。
- 端口/网络：`asyncio` 在 Windows 使用 Proactor 事件循环（默认），其余平台 Selector；`0.0.0.0` 绑定在 Windows 首次启动可能触发 Windows Defender 防火墙提示，需允许专用/公用网络入站（或只绑 `127.0.0.1`）。
- 测试辅助 `tests/unit/procutil.py` 封装平台差异：`force_kill`（树）、`kill_init`（仅 init）、`kill_pid`（单 PID）、`pid_alive`；测试内不直接假定 `os.killpg`/`SIGKILL`。

## 4. 路径与权限 / Paths and permissions

- 业务代码统一用 `pathlib.Path`；`H2CODE_ROOT` 可为任意绝对/相对路径；Windows 盘符路径（`C:\...`）可用，不要手写 `/` 拼接。
- 文件管理/DataManager API 的“相对路径”统一用 **POSIX 风格 `/`**（与平台无关），服务端用 `Path` 拼接并做 `resolve()` + root 包含校验；拒绝 `..`、绝对路径、反斜杠、NUL、空段。
- **Windows 文件名**：新建/重命名拒绝 `<>:"|?*`、控制字符、尾随空格/点、保留设备名（`CON/PRN/AUX/NUL/COM1..9/LPT1..9`，含带扩展名形式）；这些规则在三个平台统一生效，保证在 Windows 也能创建。已有文件仍可列出/读取/编辑（只读或重命名到合法名）。
- 符号链接：POSIX 直接支持；Windows 需开发者模式或管理员权限创建符号链接（junction 由 `resolve()` 包含校验覆盖）。文件管理对解析到 root 外的链接只标记“外链”/禁止进入读取；删除/重命名只操作链接本身。测试在无法创建 symlink 时自动跳过相关断言。
- 权限位：POSIX 下 FRP 的控制/运行时文件 `0600`、目录 `0700`、`frp.sqlite3` `0600`（DataManager/FRP 设置）；Windows 下 `chmod` 仅尽力而为（Windows ACL 由用户目录继承，`st_mode` 断言在测试中按平台跳过）。**Token 的实际保护依赖操作系统账户与目录 ACL**；共享 Windows 账户/管理员权限环境下请自行保护 `project/sys/data/`。
- 大小写：Windows/macOS 默认大小写不敏感；`/files` 与 DataManager 的冲突检测以文件系统为准（如 `A.txt` 与 `a.txt` 在 Windows 视为同一文件，创建会得到 409）；Linux 大小写敏感。FRP 代理名/域名在配置校验中保持大小写规则（域名转小写、代理名保留原样）。
- 长路径：Windows 默认 260 字符限制可能使超长路径创建/读取失败（服务端按 OSError 返回 400/404/403）；建议保持合理路径长度。

## 5. 功能差异 / Feature notes

### 5.1 sys 文件管理 / DataManager / FRP

- `/files`、`/datamanager`、`/frp` 的 HTML/CSS/JS 只依赖浏览器与本地静态资源（无 CDN/外链字体/OS 接口），三平台一致；Monokai 编辑器为本地 vendored CodeMirror。
- `/frp`（纯 Python FRP 客户端）**不依赖官方 `frpc` 二进制**，也不依赖 POSIX 信号/fork；协议运行在 sys 进程的 daemon 线程 + 私有 asyncio 事件循环，三平台一致。
- **进程监控 `/processes`**：Linux 用 `/proc`（`/proc/<pid>/status`、`/proc/<pid>/task/*`）读取进程/线程；macOS 用 `ctypes` + `libproc`（`proc_pidinfo` taskinfo/listthreads/threadinfo）读取进程/线程，不调用 `ps`/外部命令；Windows 及其它平台仍可看当前 sys worker 的 Python 线程名/状态/栈，其他进程只显示运行信息（OS 线程 `available=false` 并说明），不报错。
- FRP 对端 `frps` 是**远端**服务端，需自行部署（官方发布包；Windows 为 `frps.exe`），在 `/frp` 页面配置其地址/端口/Token。**应用本身不查找、不调用、不依赖本地 `frps`/`frpc`**；**不提供本地 frps 测试/夹具**；测试只连接输入的远端 frps 地址（`H2CODE_FRPS_TEST_ADDR`，未提供则 skip）。
- TLS：使用系统 CA 校验证书；Windows 使用系统证书存储（Python `ssl.create_default_context`），Linux 使用发行版 CA 包，macOS 使用系统根证书。自签名 frps 当前不支持 CA 文件（请在页面关闭 TLS，仅可信网络）；后续如加 CA 配置需在三平台分别验证路径读取。
- FRP 日志/控制文件位于 `project/sys/data/frp/`；Windows 下同样由 `chmod` best effort + 目录 ACL 保护；DataManager 中可见 `frp` DB（含 token 明文，仅 system）。

### 5.2 前端 / Frontend

- 无 Node 运行时依赖（Node 仅用于测试里的 JS 语法/数学检查）；页面为原生 JS + CSS，无构建步骤、无平台相关 API。
- 系统字体栈（`--font-sans`/`--font-mono`）在各平台自动选择本机字体；不打包字体文件。

## 6. 测试与验证 / Testing and verification

- 三平台命令（系统 Python 3.14.x；先 `install.py --dev`）：
  - POSIX：`python3 -m pytest tests/unit -q`
  - Windows：`py -3.14 -m pytest tests/unit -q`
- 可选外部工具（缺失时相关测试自动 skip，不算失败）：`node`（JS 语法/K 线数学）、`ruff`（格式检查）。FRP 地址测试不需要本地 frps/openssl。
- example 为纯 Python/浏览器页面，默认 `0.0.0.0:50501`，通信测试服务 50502~50506，本地登录与 sys 同主机 SSO；测试用 `H2CODE_EXAMPLE_HOST=127.0.0.1`、`H2CODE_EXAMPLE_PORT=0` 与 `H2CODE_EXAMPLE_{API,WS,TCP,UDP,MQTT}_PORT=0` 避免占用端口。
- FRP 测试：`test_frp_runtime.py` 含默认运行的 yamux ACK=0 纯 Python 回归，以及可选的远端地址登录测试（只连 `H2CODE_FRPS_TEST_ADDR`；不提供本地 frps 夹具/二进制，不依赖 openssl）。
- 跨平台测试适配：进程清理统一走 `tests/unit/procutil.py`；FRP 文件权限断言仅在 POSIX 检查；symlink 断言在无法创建链接时跳过；VS Code 调试配置使用工作区变量，不写死用户目录。


## 7. 已知边界与平台注意事项 / Known gaps

- 当前实跑环境为 macOS；Windows 10 x64 与 Linux WSL1 已完成目标平台验证，原生 Linux 与三平台 CI 仍需在目标环境补跑。
- Windows `init.py stop` 自 0.2.6 起默认经 `run/control stop_runtime` 优雅停止；仅控制请求失败/超时才回退硬终止，worker 由父进程监测收尾；SQLite WAL 在异常终止后可恢复。
- Windows `CTRL_BREAK_EVENT` 依赖进程组与控制台；无控制台/服务方式下若事件投递失败会退回 `terminate()`/`taskkill`，此时 worker 的 `on_stop` 可能不执行。
- 文件锁：Windows 使用偏移 4096 的 `msvcrt.locking`；POSIX 使用 `flock`；NFS/SMB 网络盘锁语义由文件系统决定。
- Windows 控制台/重定向编码：日志输出对无法编码的字符降级为 `errors="replace"`；生产子进程读取使用 `encoding="utf-8", errors="replace"`。
- 大文件/长路径（Windows 260 字符）、符号链接权限（Windows 开发者模式/管理员）、防火墙首次提示属于平台行为，不绕过，详见 SYS/FRP/DEBUGGING 文档。
- 调试：`.vscode/` 为本地个人配置；debugpy `subProcess` 限制见 [DEBUGGING.md](DEBUGGING.md)。


## 8. 相关文档 / Related

- [TESTING.md](TESTING.md)、[STYLE.md](STYLE.md)、[RUNTIME.md](RUNTIME.md)、[LIMITATIONS.md](LIMITATIONS.md)
- [project/sys/frp/README.md](../../project/sys/frp/README.md)（FRP 来源/版本/升级/协议/Windows 说明）
- [SYS.md](../project/SYS.md)（文件管理/FRP 行为与限制）、[UI_GUIDE.md](../project/UI_GUIDE.md)

## 9. 系统级开机守护（2026-12-25，h2code 0.4.0）

实现：`project/sys/admin/autostart.py`，入口为 sys 首页「系统控制」卡片与 `GET/POST /api/system/control`（system/admin，POST 同源 JSON）。注册/卸载只写或删 OS 自启配置，不启动/停止当前 init；当前实例继续运行，下次开机按注册结果启动。

| 平台 | 机制 | 写入/注册内容 | 权限/运行身份 | 备注 |
|---|---|---|---|---|
| macOS | launchd | `/Library/LaunchDaemons/com.h2code.runtime.plist`；RunAtLoad；KeepAlive=SuccessfulExit:false；UserName=当前 OS 用户；输出 `run/h2code-service.{out,err}.log` | root；非 root 经 `osascript` 弹管理员授权 | 只写 plist，不 bootstrap；不停止当前实例 |
| Linux | systemd system | `/etc/systemd/system/h2code.service`，`systemctl daemon-reload` + `enable`（不 start）；User=当前用户；Restart=on-failure；输出进 journal | root | 需要 PID 1 实际为 systemd；WSL1 即使有 systemctl（Ubuntu 22.04 的 249）也不支持，`systemctl is-system-running`=offline |
| Windows | Task Scheduler | 任务 `H2CodeRuntime`，AtStartup，以 SYSTEM + Highest 运行；PowerShell 包装脚本 `run/h2code-service.ps1`，追加日志 `run/h2code-service.log` | 管理员令牌 | 任务以 SYSTEM 运行，浏览器/桌面控制等依赖已登录桌面会话的能力可能受限 |

- 服务环境只采集安全白名单（PATH/HOME、Windows profile、LANG/TZ、PYTHONUNBUFFERED 等），不持久化 API key 等任意环境变量；模型/用户配置仍走项目数据。
- 状态（GET 与增删操作返回）含 platform/method/supported/installed/enabled/active/needs_admin/service/path/detail；不支持原因写入 detail。
- 本地验证约定（按用户要求不重启）：注册 → `systemctl start` / `Start-ScheduledTask` / `launchctl bootstrap` 手动启动 → 检查 init/项目端口 → `init.py stop` → 卸载注册。macOS 非 root 安装/卸载需管理员授权；Windows 需要提升令牌。
- **测试环境限制**：本机 macOS、Windows 10（管理员账户） + Python 3.14.11、WSL1 Ubuntu 22.04（内核 4.4.0-19041-Microsoft）。该 Linux 目标 systemd 不在运行（systemctl 249 仅为命令存在），Linux systemd 注册路径不能在该目标验证；真实 systemd 主机仍需补测。WSL1 的 UI 会显示「当前系统不支持」，detail 为 WSL1/systemd 说明。
- **验证（2026-12-25）**：Windows 10 Pro 10.0.19044（管理员账户） + Python 3.14.11：注册 H2CodeRuntime（AtStartup、SYSTEM、Highest），Start-ScheduledTask 后 init/example/sys 运行（sys 5888、example 50501 监听），init.py stop 返回 0 并进入 STOPPED，注销后任务、包装脚本、进程与端口均清除；WSL1 Ubuntu 22.04：systemd offline，status supported=false（detail 说明 WSL1/PID 1），install 被拒且未创建 /etc/systemd/system/h2code.service；macOS 本机已由管理员授权写入 /Library/LaunchDaemons/com.h2code.runtime.plist（2026-12-25 01:38；root:wheel 0644；plutil lint 通过；launchctl print-disabled system 显示 enabled），服务当前未加载，live 仍为手动 runtime；手动 launchctl bootstrap/启停待管理员授权，本次未卸载该注册。
