# 开发与维护 h2code / Developing and Maintaining h2code

范围：框架自身 `init.py` + `h2code/` + 根测试/构建/调试配置；不包含具体业务项目（项目见 [project 板块](../project/README.md)）。
Audience: framework maintainers (not project application developers).

## 必读顺序

1. [ARCHITECTURE.md](ARCHITECTURE.md)：进程/对象拓扑、目录职责、ctx 注入链、边界。
2. [STYLE.md](STYLE.md)：**严格格式要求**（源码文件头、docstring 模板、文档格式、错误码、测试与提交）。
3. [RUNTIME.md](RUNTIME.md)：init → runtime、DataManager 注册、主循环、项目激活、子进程与退出、CLI。
4. [DATA.md](DATA.md)：DataManager(data/temp/root)、SQLite 数据、temp、日志、错误、主进程状态。
5. [MODULE.md](MODULE.md) + [KAI.md](KAI.md)：模块 ref/指纹热加载；KAI 加解密与 .kai 加载。
6. [SERVER.md](SERVER.md)：ServerManager、协议运行时、ctx 传入 handler、端口与停止。
7. [DEBUGGING.md](DEBUGGING.md)：VS Code 运行/调试、debugpy subProcess 与 Manager 冲突排错。
8. [CROSS_PLATFORM.md](CROSS_PLATFORM.md)：Windows/macOS/Linux 支持矩阵、命令、进程/信号/锁、路径/权限、FRP 与测试适配。
9. [TESTING.md](TESTING.md)：测试、格式/文档审计、wheel 验证、QA 记录。
10. [LIMITATIONS.md](LIMITATIONS.md)：已明确后置/非目标。
11. [ERROR_CODES.md](ERROR_CODES.md)：错误码表与响应形状。

## 维护硬规则（摘要，完整见 STYLE）

- `init.py` 只做薄入口（转交 CLI；系统 Python 3.14.x（仅 3.14；3.15+ 暂不支持）直接运行，**不自动切 .venv**）；根 `install.py` 负责按核心/项目安装依赖（见 `docs/project/README.md` §0.1 与 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)）；业务在 `h2code/runtime/`；不新增顶层 `config.py`/`context.py`（它们归 `runtime/`）。
- 不引入根 `config.json` / `ctx.root_config`；5888 只保留给项目 ID `sys`；sys 的监听地址由 `project/sys/sys.py` 直接管理（默认 `0.0.0.0:5888`，测试用 `H2CODE_ADMIN_HOST`/`H2CODE_ADMIN_PORT`）。
- 日志/错误归 `data`；SQLite-only；两段=整库、第三段起=字段；显式路径、无隐式前缀；temp 是共享 Manager 内存。
- 模块 ref 无扩展名，`.py → .pyc → .kai` 按存在性优先，选中失败不降级；不做旧 API/旧格式兼容。
- 项目入口只声明 `self.servers`；服务器/业务在项目应用内完成，runtime 只做通用生命周期。
- 每个 `h2code/`、`init.py`、`project/` 的 Python 文件必须有 Author/Email 与双语 docstring（详见 STYLE）；行宽 ≤100。
- 改代码必须补/改测试，并同步 `docs/h2code/`（错误码必须与 `ERROR_CODES.md` 一致）；全量测试、ruff、格式审计通过后才提交。
- **版本同步（必须）**：**每次修改/修复 h2code 里面内容，版本都必须跟随更新**——同一提交内更新 `pyproject.toml [project].version`、`h2code/__init__.py __version__` 与本文件「版本与更新记录」；不得只改代码不升版本。规则/SemVer/记录表见下节（`test_docs` 强制校验版本一致与记录存在）。
- **跨平台**：核心/项目/测试不得写死 POSIX-only 行为（进程/信号/锁/路径/权限/文件名）；平台分支必须成对实现（POSIX + Windows）并更新 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)。

## 版本与更新记录（必须）

- **当前版本**：**v0.5.1**（`pyproject.toml` 与 `h2code/__init__.py` 必须一致；`tests/unit/test_docs.py` 校验）。
- **当前支持环境**：**Python 3.14.x（仅 3.14；3.15+ 暂不支持）**——`install.py` 会直接拒绝 3.15+；Windows 用 `py -3.14`；详见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md) 与 [TESTING.md](TESTING.md)。
- **硬规则**：每次**更新或修复 h2code 内容**（`h2code/**`、`init.py`、`install.py`、`pyproject.toml`、`requirements*.txt`/核心依赖、运行时/CLI/API/生命周期/默认行为/安装方式）都必须在**同一提交**中提升版本并更新本节记录；**不得只改代码不升版本**。纯 `docs/`、`tests/`、`project/` 改动通常不强制升 h2code 版本；但只要与 h2code 改动同一提交，或改变了 h2code 契约/依赖/安装方式，就必须升。
- **SemVer 口径**：`MAJOR`=不兼容变更（删/改公开 API、数据/配置格式、默认行为不兼容）；`MINOR`=向后兼容的新功能/行为增强（如新进程树、新平台支持、新安装方式）；`PATCH`=向后兼容的修复/安全/兼容微调（如锁/路径/信号/文档化修复）。开发期允许 `x.y.z.devN`，发布或打 tag 前去掉 `.devN`；本次从 `0.1.0.dev0` 升至 `0.2.0`。
- **同步清单（同一提交）**：① `pyproject.toml` `[project].version`；② `h2code/__init__.py` `__version__`；③ 本节「版本记录」新增一行（版本/日期/类型/变更摘要/相关提交）；④ 若文档提到版本（如 `TESTING.md`、根 README 当前状态、CROSS_PLATFORM 发布记录）同步；⑤ 提交信息写清版本或变更（如 `fix(runtime): ... (0.2.1)`）；⑥ 发版可打 tag `h2code-vX.Y.Z`。`test_docs` 会校验 pyproject 与 `__version__` 一致、SemVer 格式、当前版本出现在本文件与版本记录表中。
- **项目版本独立**：`project/<id>/config.json` 的 `version`、项目 README 的版本是项目自身版本，不替代 h2code 版本；h2code 的 API/协议/运行方式变更若影响项目，需同时在项目 README 记录最低 h2code 版本或兼容说明。
- **版本记录**（倒序；每次升版必须加行）：

| 版本 | 日期 | 类型 | 变更摘要 | 相关提交 |
|---|---|---|---|---|
| **0.5.1** | 2026-12-29 | PATCH | sys 项目市场一键更新：已安装项目可点击「更新」下载新版本并替换代码；校验 sha256/zip/config、安装依赖、保留 data/.h2/models/logs 运行数据、旧版本备份到 project/.backups/、失败回滚；API 新增 action=update；页面文案/按钮同步；sys 0.2.1；新增更新/回滚测试 | 本版本提交 |
| **0.5.0** | 2026-12-26 | MINOR | 根依赖/安装与文档分层：根 `requirements.txt` 只聚合核心 + example + sys，其它 `project/*` 由 `install.py` 扫描安装；`install.py` 默认先装核心 + sys，再扫描其余项目；根 README/NOTICE/docs/pyproject 只保留 h2code 与官方项目信息，项目专属配置/历史迁入对应项目；sys 扩展为最多 5 个 system 用户（含 admin；仅 admin 可增删 system 角色，其他 system 与 admin 同权但不能删除 admin）；测试/文档同步 | 本版本提交 |
| **0.4.1** | 2026-12-25 | PATCH | run/status.json 写盘降频：RuntimeSupervisor.poll 仍每 0.1s 轮询，但仅在排除 updated_at 的状态快照变化或显式 force 时写；启动/停止/重载/控制请求立即写，空闲以 STATUS_HEARTBEAT_SECONDS=5s 心跳刷新 updated_at；临时 runtime 实测 10.5s 内 2 次（0.19 次/秒，原约 6 次/秒）；新增 status 写盘节流单测，tests/unit 405 项（403 passed + 2 skipped）；无 API/状态结构变化 | 本版本提交 |
| **0.4.0** | 2026-12-25 | MINOR | ① ERROR/CRITICAL 日志默认带出错文件/行/函数与上一调用文件/行/函数：传入异常时取 traceback 最后两帧，否则取日志调用栈，不依赖 debug，sys 首页可展开已有完整堆栈；② LogWriter 每次判断落库时读取运行期 temp['sys','debug']，sys 首页「系统控制」与 GET/POST /api/system/control 可即时开关 DEBUG/INFO 落库（重启恢复 init 默认）；③ 新增系统级开机守护：macOS LaunchDaemon、Linux systemd、Windows 开机计划任务；注册/卸载只改下次开机自启，不停止当前 init；macOS 非 root 经 osascript 授权，Linux 需运行中的 systemd（WSL1 不支持），Windows 任务以 SYSTEM 运行；新增 sys/admin/autostart.py | 本版本提交 |
| **0.3.6** | 2026-12-23 | PATCH | example worker 禁用配置下手动启动：`config.enabled=false` 时系统进程页显式启动可运行（进程内 manual override，不写回 config）；普通 reload/watcher 仍尊重 `enabled=false`；Sys 进程页提示与 test_reload/test_sys_tools 回归 | 本版本提交 |
| **0.3.5** | 2026-12-22 | PATCH | ① WSL1 的 SO_REUSEADDR 沿用 Windows 语义会允许同端口重复监听，导致服务器端口冲突不报 H2-7001；http/api/ws/tcp/mqtt 的 asyncio.start_server 在 WSL1 显式 reuse_address=False（Windows 默认关闭；macOS/Linux 保持开启）；② WSL1 检测仅在 Linux 调用 platform 并缓存结果，非 Linux 不触发 platform.uname 探测（Windows 首次平台探测开销），其它平台行为不变 | 本版本提交 |
| **0.3.4** | 2026-12-22 | PATCH | WSL1（Microsoft 4.4 内核、非 WSL2）上 SQLite 跨进程 WAL 锁不可靠（PRAGMA locking protocol / 10–20s 卡顿），DataManager 自动回退 journal_mode=TRUNCATE；其它平台仍用 WAL；不改变 API/数据格式 | 本版本提交 |
| **0.3.3** | 2026-12-22 | PATCH | 共享状态 RuntimeManager 显式使用 multiprocessing spawn 上下文：Python 3.14 在 POSIX 默认 forkserver，WSL1 的 AF_UNIX socket(fileno) 返回 EINVAL 导致 init.py 无法启动（SyncManager forkserver 退出）；Windows/macOS 本就用 spawn；无 API 变化 | 本版本提交 |
| **0.3.2** | 2026-12-22 | PATCH | `run/control` 处理完 reload/start/stop 后先把聚合状态写入 `run/status.json` 再回控制响应，避免 Windows 慢文件系统下 `init.py reload all` 读到上一轮旧 RUNNING 而把失败项目误报为重载成功（`test_reload_all_reports_failure_and_discovers_new_project` 稳定失败）；无 API 变化 | 本版本提交 |
| **0.3.1** | 2026-12-22 | PATCH | 401 会话失效自动回登录 + 错误日志增强：HTTP 错误日志含 method/path/query/status/client/server/project/duration_ms/reason/error_type/error_message/cause/traceback（5xx，截断 8000）/UA/Referer，敏感字段与值脱敏；重复 401 日志按 method+path 60s 去重并记录 suppressed；sys 401 错误带 reason 上下文；sys/example 页面接入共享 `auth-guard.js`（页面任何 API 401 自动跳 `/login?next=…`，登录接口豁免）；基线 314 项（默认 313 passed + 1 skipped） | 本版本提交 |
| **0.3.0** | 2026-12-22 | MINOR | KAI 加密页 /kai（sys 口令 + 本机唯一 ID 派生、文件树批量任意格式加解密、记录表一键解密；API /api/kai/{pass,encrypt,decrypt}）；worker DataKeyProvider 自动解密 .kai 入口/模块并按密文指纹热加载；自定义 404 经 ctx.module 加载 404.kai；sys 30 天滑动会话；恢复页面 http/kai.py、static/css/kai.css、static/js/pages/kai.js 与 test_sys_kai.py；基线 310 项（默认 309 passed + 1 skipped） | 本版本提交 |

| **0.2.6** | 2026-12-22 | PATCH | Windows `init.py stop` 优雅化：新增 `run/control` 的 `stop_runtime` 请求（`RuntimeSupervisor.stop_requested`、CLI 等待响应/锁释放；失败/超时才回退硬终止），worker `on_stop`/状态/日志正常落库、聚合 `status.json` 写终态；POSIX 仍 SIGTERM；`test_runtime` 恢复统一优雅停断言；Windows 实测 31 passed + 2 skipped、优雅停 ~1.8s | 本版本提交 |
| **0.2.5** | 2026-12-22 | PATCH | Windows 控制台日志/测试修复：`LogWriter._echo` 对 GBK/重定向控制台无法编码 emoji 时降级 `errors="replace"`（保留中文与整行日志，不再整行丢弃；Windows 控制台日志可落盘）；`test_runtime` 适配 Windows stop 语义（硬终止退出码 15、锁元数据残留但 active=False、聚合 status 由 worker `run/projects/<id>.json` 判定）；`test_log` 加 GBK 流回归 | 本版本提交 |
| **0.2.4** | 2026-12-22 | PATCH | Windows `init.py stop` 误报 15s 超时：`os.kill(SIGTERM)` 硬终止后锁文件元数据残留，旧循环只等元数据清空；改为同时判定 `not lock.active()`（进程退出/锁释放即成功）；Windows 实测 `stop` 后进程/端口退出、`status` STOPPED | 本版本提交 |
| **0.2.3** | 2026-12-22 | PATCH | Windows 单实例锁修复：`msvcrt.locking` 字节锁锁在 0 字节，导致其它进程读 `run/h2code.lock` 元数据失败（`InstanceLock.read()` 返回 None），`init.py status` 误报 STOPPED、`init.py stop` 无法停服；Windows 改为锁 `_LOCK_OFFSET=4096`（元数据之后），0 字节起 JSON 始终可读；`test_process.py` 增加跨进程 read/active 回归断言 | 本版本提交 |
| **0.2.2** | 2026-12-22 | PATCH | Windows 运行期修复：① `run/status.json` 被并发读取/占用时 `os.replace` PermissionError → 新增 `h2code/process/fileio.py`（replace 重试+降级直接写），manager/worker 状态写改用；② 生产 `subprocess.run(text=True)` 统一 `encoding="utf-8", errors="replace"`；`test_docs` 增加 subprocess encoding AST 守卫 | 本版本提交 |
| **0.2.1** | 2026-12-22 | PATCH | Windows 安装修复：仅支持 Python 3.14.x（`requires-python >=3.14,<3.15`；`install.py` 直接拒绝 3.15+ 并提示安装 3.14）；Python 3.15+ 的兼容边界与安装说明同步到 README/TESTING/requirements 注释 | 本版本提交 |
| **0.2.0** | 2026-12-22 | MINOR | 开源前版本：进程树 + 管理动作（重启/停止/启动/结束子进程、已停止项目节点）；首页/进程监控可观测性（最近错误、累计重启）；三平台审计（Windows 进程树 psutil、自动化调度锁、HOME 环境、donor 复制、Markdown 本地链接、ONNX Intel Mac marker）；改为**系统 Python + install.py**（取消 .venv 自动切换；requirements-core/tools/项目/聚合分层、按项目子集安装、--sync-root）；新项目 scaffold 生成开源/README/requirements/骨架 + test_docs 泛化强制；tests README | 555c07c、c4cd1b9、ff04ac8、5dee4c4、7dfd115、7714860、ea1a386、030cbf2 及本版本提交 |
| 0.1.0.dev0 | 2026-12-17–21 | DEV | 初始开发基线：runtime/data/error/module/process/server/thread 框架、多项目 worker/锁/信号、sys/example 与 KAI 接口、FRP/文件/DataManager/UI 等持续开发（未单独发版） | 早期提交 |

> KAI 加密页 /kai 与 .kai 模块加载已在 **0.3.0** 提交（含恢复的页面/静态资源/测试）；0.2.0–0.2.7 为 Windows/QA 基线。版本号以本文件与 pyproject.toml/h2code/__init__.py 为准。

## 当前状态

- 测试：`tests/unit` 358 项（未设置 `H2CODE_FRPS_TEST_ADDR` 时 357 passed + 1 skipped；含真实 init/example/sys 端到端、热加载、崩溃重启、init debug 开关、sys 页面框架（含 `/kai` KAI 加密）、example 本地登录/UI 组件/表单示例（图片/分页）/K 线/三级菜单、角色权限/用户管理/URL 别名防绕过、developer/user 在 sys 仅 403、共享壳 404（sys/example）、文件管理/DataManager 信息浏览、FRP 配置/假运行时全链路/远端地址登录测试（无本地 frps 夹具）、KAI 页面/API 与 .kai worker 加载、格式/文档一致性）。
- UI 库当前状态：`project/sys/admin/ui/` 目录包提供分层组件（layout：stack/row/grid/actions/card/modal/auth_frame/script；typography：title/text/code/kv/list_items/result；slots：form/actions）与声明式 `ui.form`、`ui.image/ui.avatar`、`ui.pagination`；表单/分页迁移已完成（页面无手写 `<form>`）；分层布局重构已完成：sys/example 全部业务页面（404/登录/账户/首页/文件/FRP/DataManager/KAI 加密/K线/通信/示例/角色页）均为“选框→内容→插表单/按钮”，页面源码零布局 HTML（ui-kit 组件目录保留 raw 示例）；`/ui-form` 为参考页，模块/API/迁移表见 [sys/admin/ui/README.md](../../project/sys/admin/ui/README.md)。
- example 当前状态：独立示例项目（`project/example`，默认 0.0.0.0:50501）承载 UI 组件、表单示例、K 线、三级菜单、本地登录/账户与**通信测试台**（50502 API+SSE、50503 WS、50504 TCP、50505 UDP、50506 MQTT broker；example 放客户端模拟，`example.py` 启动 `h2code/server` 服务端；MQTT 桥接 ctx.iot；API/SSE 页面直连、CORS 仅 example 开启）；sys 后台仅 system/admin，developer/user 只显示 403；详见 [EXAMPLE.md](../project/EXAMPLE.md)。
- FRP 当前状态：`project/sys/frp` 为纯 Python **classic V1 客户端**（`FRP_CLIENT_VERSION=0.52.0` 是握手兼容号；**只做客户端，远端 frps 自行部署，本机不部署/不依赖 frps/frpc**）；历史兼容记录 frps 0.41.0–0.72.1（真实远端 0.72.1 已通）；当前测试只输入远端地址（`H2CODE_FRPS_TEST_ADDR`），不提供本地 frps 测试/夹具；当前无需升级客户端（v2 未实现、v1 至少支持到 frps 0.78，评估见 [project/sys/frp/README.md](../../project/sys/frp/README.md) §11）；详见 [project/sys/frp/README.md](../../project/sys/frp/README.md)。
- 最新重构：init → `h2code/runtime`；DataManager(data,temp,root) + `main_state`/save；project 循环自动激活；VS Code 调试配置与排错说明。
- docs/project 固定 4 份（README/SYS/EXAMPLE/UI_GUIDE，不再新增）；项目标准骨架（`http/{404,login,logout,account,index}.py` + `api/`、`static/`、复用 sys 壳/菜单自动）、ctx/h2code API 调用、**模块加载硬性规定**与 404 约定见 [docs/project/README.md](../project/README.md)；FRP 文档在 [project/sys/frp/README.md](../../project/sys/frp/README.md)；example 已提供共享壳 `http/404.py`（23 页）。
- 详细历史见 git 提交历史。
