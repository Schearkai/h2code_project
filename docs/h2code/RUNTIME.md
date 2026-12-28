# 运行时 / Runtime

范围：`init.py` → `h2code/runtime/` → `h2code/process/` → worker 的生命周期、项目循环、状态、控制与退出。数据细节见 [DATA.md](DATA.md)；项目入口见 [project/README.md](../project/README.md)。

## 入口与目录

- `init.py` 只做薄入口：**用当前解释器**把 CLI 交给 `h2code.runtime.cli.main`（不再自动切换 `.venv`；系统 Python 3.14.x（仅 3.14；3.15+ 暂不支持）直接运行，依赖由根 `install.py` 安装到当前解释器，见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md) §2 与 [docs/project/README.md](../project/README.md) §0.1）：
  ```python
  from h2code.runtime.cli import main

  if __name__ == "__main__":
      code = main()
      if code:
          sys.exit(code)
  ```
  成功退出不抛 `SystemExit`（方便调试器）；非 0 返回码才 `sys.exit`。
- `h2code/runtime/cli.py`：CLI（run/version/status/stop/reload，run 支持 `--debug`）、`_run(debug=...)` 主循环、状态读取、控制请求、退出保存；`runtime/__init__.py` 只放包说明（不 import process，避免与 `process.manager → runtime.config` 成环）；`runtime/config.py` 项目配置校验/发现；`runtime/context.py` ProjectContext/ErrorHandler。所有 import 在文件顶部，禁止函数内 import。
- 根解析：`H2CODE_ROOT` 环境变量，否则 `Path(__file__).resolve().parents[2]`（仓库根）；worker 以 `--root` 接收同一根。
- 不引入根 `config.json`。

## `_run()` 启动顺序

1. `InstanceLock(root).acquire()`：OS 文件锁（POSIX `flock` / Windows `msvcrt`）+ `run/h2code.lock` 写 pid/instance_id/start_time；失败 H2-6002 → 返回 2。
2. `start_shared_state()`：启动 `RuntimeManager`（multiprocessing Manager），得到共享 `data` 与 `temp`。
3. `DataManager(root=root, data=shared.data, temp=shared.temp)`；`main_state=False`；`LogWriter(data, project="init", debug=debug)`。
4. 写入 `temp["sys", ...]`：debug/root_dir/project_dir/data_dir/run_dir/log_db/pid/start_time/instance_id；`--debug` 时 `temp["sys","debug"]=True`。
5. `RuntimeSupervisor(root, log, shared, instance_id, started_at)`；`start()` 启动已发现的 enabled 项目并写 `run/status.json`。
6. 主循环：
   ```python
   while not stop_event.wait(0.1):
       if data.main_state:
           break
       supervisor.poll()
   data.main_state = True
   log.info("runtime stopping (main_state=True)")
   supervisor.stop_all()
   data.save()
   ```
   `poll()` 内：`rescan()` → `activate_pending()` → 逐个 `ProjectSupervisor.poll()` → 控制请求 → 写聚合状态。
7. 退出清理（finally）：`data.main_state=True`（异常路径兜底）→ `supervisor.stop_all()` → `data.save()/close()` → Manager shutdown → 锁 release。
8. SIGINT/SIGTERM handler 只置 `stop_event`；退出由主循环统一走上述流程；`init.py stop` 发送 SIGTERM。

## 项目监听与激活

- `discover_projects(root)`：`project/*/config.json`（忽略隐藏目录）。
- `RuntimeSupervisor.poll()` 每轮先 `rescan()` 找新目录，再 `activate_pending()`：
  - 条件：`config` 合法、`enabled`、`state == "STOPPED"`、`not activated`、无进程、`not desired`；
  - 满足则 `supervisor.start()`（打日志 `activating project ... reason=project-loop`）；
  - 非法 config → `FAILED`；disabled → `DISABLED`（不启动）；
  - `ProjectSupervisor.activated` 在 `start()/reload()` 置 True；手动 stop 后仍为 True → 不会被循环自动拉起（需 reload/start）。
- 项目启动顺序：加载入口 → 收集 `self.servers` → `on_start` → `ServerManager.start()` → `RUNNING`。
- 停止顺序：关闭监听/中止活动连接（HTTP/WS/TCP/STCP，带超时）→ 停止服务器 → `on_stop`（≤2s）→ 线程/上下文清理；worker 退出码 0。
- 崩溃：`ProjectSupervisor.poll` 发现进程退出；`desired` 且未到上限 → 退避重启（0.2s 起、×2、上限 2s；连续崩溃重置条件：稳定运行 10s）；第 5 次连续崩溃 → `FAILED`（最多重启 4 次）；启动失败（STARTING 阶段退出/worker FAILED）→ FAILED 不自动重试。
- 孤儿：init 被 `kill -9` 时，worker 的 `_watch_parent` 按父 PID 存活 + POSIX reparent 判断触发停止（不读 stdin）；进程组回收由 supervisor 清理。

## Worker

- 启动命令：`sys.executable -m h2code.process.worker --root <root> --project <id> --instance-id <id>`；新会话/进程组；stdin 不用于存活判断。
- 组装：`connect_state_from_env()` → `DataManager(root, data=state.data, temp=state.temp)` → `LogWriter` → `load_project_config` → `ModuleLoader(root, kai_key_provider=DataKeyProvider(data))` → `ProjectContext` → 加载入口类并 `entry_class(context, **entry_args)` → 收集 `self.servers` → `on_start` → `ServerManager` → RUNNING → 等待 `stop_event`/signal/`data.main_state` → 停止流程。`.kai` 入口/模块由该 provider 用 sys 口令 + 本机 ID 解密。
- 状态文件：`run/projects/<id>.json`（worker 写 STARTING/RUNNING/STOPPING/STOPPED/FAILED）；聚合 `run/status.json`（runtime 写）。
- 写盘节流：`RuntimeSupervisor.poll` 每 0.1s 轮询；聚合 `run/status.json` 仅在排除顶层 `updated_at` 的快照变化或显式 `force` 时写，空闲每 `STATUS_HEARTBEAT_SECONDS=5s` 刷新一次 `updated_at`；启动/停止/重载/控制请求仍立即写。
- 父进程监听：`_watch_parent` 每 0.5s 检查 ppid 变化/父 PID 存活；不触碰 stdin（避免调试器/CPython 缓冲锁）；回归测试 `test_parent_watch_ignores_stdin_eof_while_parent_alive` 与 `test_init_sigkill_stops_worker_via_parent_watch`。
- worker 的等待循环同时看 `data.main_state`：主进程置 True 时子进程也会自行停止。

## 手动控制、重载与状态

- 控制文件：`run/control/<id>.json` 请求 + `run/control/responses/<id>.json` 响应；动作 reload/start/stop；`reload all/*` 遍历所有已登记项目（含 sys，由 CLI 定义）；`reload` 前先 `rescan()`。
- CLI：以下 `init.py` 均指系统 Python 3.14.x（仅 3.14；3.15+ 暂不支持）直接运行（依赖先 `python3 install.py`；Windows `py -3.14 init.py`；不再自动切 `.venv`）。
  - `init.py [run] [--debug]`：启动常驻 runtime（默认）；`--debug` 或环境变量 `H2CODE_DEBUG=1/true/yes/on` 开启 debug 模式（见下）；`--debug` 只对 run 生效。
  - `init.py version`、`init.py status`：状态；锁未持有/phase 非 RUNNING → 输出 STOPPED、返回 3。
  - `init.py stop`：SIGTERM，等待锁释放（≤15s）；已停止返回 0；无法停止 5。
  - `init.py reload <project|all>`：写请求、等响应与项目终态（≤20s）；FAILED/超时返回 2；单项目/全部项目都等待终态。
- watcher：入口/config 内容 sha256 防抖（0.25s）触发 reload；失败不回滚；修复后自动/手动恢复；手停项目只刷新基线不自动重启。
- 手动 `start`：`enabled=false` 的项目也可被显式启动（不写 config.json）；覆盖只在本次 supervisor 生命周期内有效，手动 stop 或 runtime 重启后恢复 DISABLED；普通 reload/watcher 仍遵守 enabled=false，已手动启动的项目在 reload 时保持运行。
- 状态阶段：STOPPED/STARTING/RUNNING/STOPPING/RESTARTING/FAILED/DISABLED；`run/status.json` 记录 phase/pid/instance_id/root/projects。
- 崩溃重启/停止/重载的失败路径都不回滚旧版本；详情错误码 H2-4001/H2-4002/H2-6001/H2-6002/H2-9001/H2-9002。

## Debug 开关（init 级）

- **是否保留**：旧版 init 的 `debug_mode = False` 没有按原样保留；新架构用 `--debug` / `H2CODE_DEBUG` 重新提供等价入口，默认关闭。
- 开启：`python3 init.py --debug`（或 `run --debug`；Windows `py -3.14 init.py --debug`）；环境变量 `H2CODE_DEBUG=1`（也接受 true/yes/on）；本地 `.vscode/launch.json`（不入库，按需自建）的 `h2code: init.py` F5 配置带 `args: ["--debug"]`；`Debug in terminal` 的 purpose 配置不传 args（可调试任意当前文件），需要时手动加 `--debug` 或 env。
- 行为（与旧版对齐）：
  - **控制台（CLI）**：始终输出所有级别（DEBUG/INFO/WARNING/ERROR/CRITICAL），与 debug 开关无关；
  - **temp 环形缓存**：`temp["sys","log"]` 始终保存所有级别，满 300 条时裁剪为最后 150 条（旧版 `sys_log/log` 的 300→150）；`DataManager.read_recent_logs()` 读取；
  - **SQLite 落库**（`project/sys/data/log.sqlite3`，单库单表）：debug 关闭（默认）只落 WARNING/ERROR/CRITICAL；debug 开启落 DEBUG/INFO/WARNING/ERROR/CRITICAL；
  - 开启时：`temp["sys","debug"]=True`、`ctx.debug=True`；默认：False。`LogWriter` 构造默认 `debug=False`，runtime/worker 启动时传入初始开关；每次落库判断优先读取运行期 `temp["sys","debug"]`（缺失时回退构造值），所以 sys 首页的 Debug 按钮或 `POST /api/system/control {"action":"set_debug","enabled":bool}` 切换后，已存在的 logger 立即按新开关决定 DEBUG/INFO 是否落库，无需重启。`ctx.debug` 是 context 创建时的快照，运行期切换请读 temp。
- **旧的“多文件”映射**：旧版 app/warning/error 多文件 → 新版单表 `logs` + `level`/`project` 字段（用户已确认可接受）；不再拆多文件。
- **与旧版差异**：旧 `debug_mode` 还控制 `model_init=debug`（debug 时每次重建模块实例）；新模块加载仍按内容指纹/`singleton` 重载，不再有 `model_init`；`storage_format` 已移除（SQLite-only）。
- 测试：`test_debug_switch_cli_env_and_log_filtering` 覆盖 `--debug`/默认、`_debug_requested` 的 CLI/env 解析、`ctx.debug`/`temp["sys","debug"]`、console 全量、temp 全量、SQLite 过滤；`test_levels_console_and_sqlite`、`test_temp_log_ring_trims_old_entries` 覆盖默认落库与环形裁剪；`test_debug_temp_switch_applies_to_existing_loggers` 覆盖运行期 temp 切换对已创建 logger 的即时影响。

## 错误定位（ERROR/CRITICAL）

- 每条 ERROR/CRITICAL 的 context 默认带 `location_source`（`traceback` 或 `log_call`）、`error_file`/`error_line`/`error_function`（出错位置）和 `caller_file`/`caller_line`/`caller_function`（上一调用位置）；运行 root 内文件转相对路径，root 外保留绝对路径。
- 有异常 traceback（调用方传 `error=` 且异常带堆栈）时取 traceback 最后两帧：最后一帧是真实抛出点，前一帧是直接调用点；没有 traceback 时（如普通 `log.error("...")` 或只传 code）取写日志调用栈并跳过 `h2code/data/log.py` 内部帧：最后一帧是日志调用点，前一帧是它的调用点。
- 定位与 debug 无关；debug 只控制 SQLite 中 INFO/DEBUG 是否落库。完整 traceback 只在有异常堆栈时记录；sys 首页的最近错误/最近日志已显示「文件:行 · 函数 ← 调用文件:行」，有堆栈时可展开「完整堆栈」。
- 测试：`test_error_location_captures_raise_site_and_caller`、`test_error_without_exception_records_log_call_and_caller`。

## 文件与测试

- 文件：`init.py`、`h2code/runtime/{__init__,cli,config,context}.py`、`h2code/process/{lock,manager,worker}.py`；`runtime/__init__.py` 仅包说明，CLI/主循环在 `cli.py`。
- 测试：`tests/unit/test_init.py`、`test_runtime.py`（含 `test_debug_switch_cli_env_and_log_filtering`）、`test_reload.py`、`test_runtime_http.py`、`test_lock.py`、`test_process.py`。
- 调试与常见错误（`SystemExit 2`、debugpy subProcess）：见 [DEBUGGING.md](DEBUGGING.md)。

## 0.2.7 补充（2026-12-22）

- 启动阶段异常：入口构造函数、on_start、ServerManager.start 抛错统一为 H2-4002 Project start failed，error.context 保留 stage/error/message（单行脱敏摘要）；其他未预期异常为 H2-9003 且 context 保留 message；状态文件/日志均可见原始原因。
- on_stop 边界：awaitable on_stop 受 2s 限制；同步阻塞 hook 无法被 asyncio 抢占，init 会在 5s 后强杀 worker 并记录超时（建议 on_stop 快速返回或 async）。
- reload：仅剩陈旧锁时不等待 25s，立即 H2-9002 并清理请求；reload all 不把中间态 STOPPED 当终态；控制请求/响应使用 write_text_atomic。
