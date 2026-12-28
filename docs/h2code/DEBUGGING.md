# 调试与排错 / Debugging and Troubleshooting

> 说明：`.vscode/` 为**本地个人配置**，已从 git 移除并由 `.gitignore` 忽略；下文中涉及 `.vscode` 的步骤指本机自行维护的配置（新环境按需创建，不入库）。

范围：在本机（开发环境 macOS + VS Code + debugpy）运行/调试 `init.py`、框架测试与 h2code 内部逻辑；使用系统 Python 3.14.x（仅 3.14；3.15+ 暂不支持；不依赖 `.venv`；如个人自建虚拟环境，选该解释器即可），Windows/Linux 的本地 `.vscode` 配置用 OS override / 已选解释器（不再写死 Python 路径），平台差异见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)；以及常见失败（`SystemExit: 2`、debugpy subProcess、多根 workspace、interpreter 解析、残留 runtime）。项目业务断点建议见 [project/README.md](../project/README.md)；测试见 [TESTING.md](TESTING.md)。

## 环境前提

- 解释器：系统 Python 3.14.x（仅 3.14；3.15+ 暂不支持；本机 `/usr/local/bin/python3` 3.14.3）；依赖先执行 `python3 install.py --dev`（含 debugpy 1.8.20；不再要求 `.venv`）。`.vscode/settings.json`（本地个人配置，不入库）选择该解释器即可。
- VS Code 扩展：`ms-python.python`、`ms-python.debugpy`、`ms-python.vscode-pylance`；debugpy 已由 `install.py --dev` 安装到系统 Python。
- 工作区变量：`.vscode/*` 全部使用 `${workspaceFolder:h2code_project}`，单文件夹或多根 workspace（含名为 `h2code_project` 的目录）都可解析。**推荐 File → Open Folder 只打开仓库根目录**。
- 改过 `.vscode/*` 后执行 `Developer: Reload Window`；仍报 “无法在多文件夹工作区中解析变量 workspaceFolder” 说明窗口还在用旧配置。

## 调试入口

| 目标 | 方式 |
|---|---|
| init/runtime 主循环、锁、DataManager、Manager、supervisor、项目激活、退出保存 | F5 → `h2code: init.py`（或点 **Debug in terminal**，现在会命中带 `purpose: ["debug-in-terminal"]` 的安全配置）；断点：`h2code/runtime/cli.py`、`h2code/process/manager.py`、`h2code/data/*` |
| 项目 handler/入口/服务器逻辑、模块加载、数据/日志 | F5 → `pytest: 当前测试文件` / `pytest: 全部单元测试`；或 `Python: 当前文件` 调试对应脚本/测试 |
| worker 子进程内的断点 | 目前不要在 init 调试里用 debugpy `subProcess`；用 pytest 覆盖 worker 逻辑，或后续加专用单进程 worker 调试入口 |

- `h2code: init.py` 断点建议：`_run` 的启动/主循环/退出、`RuntimeSupervisor.poll/activate_pending`、`ProjectSupervisor.start/poll/reload`、`DataManager.__init__/main_state/save`。
- 启动前先确保没有旧 runtime：`python init.py status`；有则 `python init.py stop`。F5 的 init 配置带 `preLaunchTask`（`.vscode/tasks.json`：`init.py stop`）自动清残留；若旧调试会话停在断点上，需先在调试工具栏点停止（任务无法替暂停进程收尾）。

## 调试配置（.vscode/launch.json）

- `h2code: init.py`：`program=init.py`、`args: ["--debug"]`（开启 init debug 模式）、`subProcess: false`、`preLaunchTask`、venv/env 固定；调试 init 父进程。
- Debug 开关：`--debug` / `H2CODE_DEBUG=1` 置 `ctx.debug=True`、`temp["sys","debug"]=True`，并把 DEBUG/INFO 也写入 SQLite；默认关闭时 SQLite 只落 WARNING/ERROR/CRITICAL。**控制台始终输出所有级别**，temp 环形缓存（`temp["sys","log"]`）始终保留所有级别（300→150 裁剪）。`Debug in terminal` 的 purpose 配置不带 args；需要时手动加 `--debug` 或 env。旧 `model_init`/`storage_format` 未保留（见 RUNTIME.md）。
- `h2code: Debug in terminal（当前文件，无子进程调试）`：`purpose: ["debug-in-terminal"]`、`subProcess: false`、`program=${file}`（不带 `--debug`）。**编辑器 “Debug in terminal” 按钮只会用带此 purpose 的配置**；没有它时 Python 扩展生成临时默认配置（debugpy 默认 `subProcess: true`），会破坏 Manager（见下）。
- `Python: 当前文件`：调试当前 .py（`subProcess: false`）。
- `pytest: 当前测试文件` / `pytest: 全部单元测试`：`module=pytest`、venv、env 固定（`subProcess: false`，避免 pytest 内启动的 init/worker 被调试器接管）。

## 为什么不能让 debugpy 的 subProcess 接管

- 本项目的共享 data/temp 使用 `multiprocessing.Manager`。debugpy 的 `subProcess: true`（或编辑器 “Debug in terminal” 未命中 purpose 配置时的默认行为）会 patch multiprocessing 并 attach 到 Manager 服务进程和 worker。
- 实测症状：
  - init 可能直接异常退出：`h2code: H2-9003 EOFError`；
  - 或 worker 被注入 pydevd 后报 `No module named h2code.process.worker` / `incompatible copy of pydevd already imported`，提前退出（exit 0），项目/sys 变 FAILED、runtime 空转；
  - 随后再次调试会因锁冲突 `H2-6002` 返回 2，调试器显示 `SystemExit: 2`。
- headless debugpy 复现（`python -m debugpy --listen ... --wait-for-client init.py` + 最小 DAP 客户端）：
  - 默认（subProcess 开）→ init rc1 / `H2-9003 EOFError`；
  - `--configure-subProcess False` → 项目/sys 都 RUNNING、init rc0。
- 因此：`launch.json` 所有配置显式 `subProcess: false`；不要启用 multiprocessing/subProcess 调试；需要 worker 断点时用 pytest 或后续专用入口。

## 常见错误

### `SystemExit: 2`

- 这是 `init.py` 返回码 2，不是代码崩溃。常见原因：**已有一个 runtime 在跑**（stderr 会打印 `h2code: H2-6002 Instance already running`）或 CLI 参数错误。
- 处理：`python3 init.py stop`，或结束旧调试会话/暂停会话；确认 `python init.py status` 显示 STOPPED；再 F5（preLaunchTask 也会自动 stop）。
- 若 `kill -9`/异常退出留下陈旧 `run/status.json`：锁未持有即视为 STOPPED；可删 `run/status.json`、`run/projects/*.json` 并把 `run/h2code.lock` 清空（无活跃实例时）。

### Worker 启动即失败（exit_code 0）/ 没有 worker 日志

- 先看是否用了 subProcess 调试（见上）；再检查 `run/projects/<id>.json` 与日志 `project/sys/data/log.sqlite3`。
- 正常启动失败会写 `FAILED` 与 error；启动期间 worker 退出会显示 `Project start failed`/`startup exit`。

### `No module named h2code.process.worker` / pydevd warning

- 基本是 debugpy 注入 worker 的特征；确认 launch 配置 `subProcess: false` 且窗口已 Reload；用 F5 `h2code: init.py`。
- 不是项目 `PYTHONPATH` 问题（正常 runtime 会把 root/package_root 加进 worker env）。

### 多根 workspace 的 `workspaceFolder` / 解释器问题

- 用 `${workspaceFolder:h2code_project}` 限定变量；仍失败就 Open Folder 单开项目。
- Python Envs 发现失败（`./tmp/*/.venv` 权限）已通过从多根 workspace 移除 `./tmp`、`python-envs.workspaceSearchPaths=[".venv"]`、清缓存解决；如果重新加入含不可读目录的 workspace，需同样处理。

### Worker 父进程监听与 stdin

- `_watch_parent` 只按父 PID 存活/reparent 判断，不读 stdin；修复了旧版 daemon 线程读 `sys.stdin.buffer` 导致解释器退出 `_enter_buffered_busy` SIGABRT 的问题，也避免调试器改变 stdin 时误停 worker。
- `kill -9 init` 时 worker 在 ≤~0.5s 内自行停止；测试 `test_init_sigkill_stops_worker_via_parent_watch` 覆盖。

## 自检命令

```bash
cd <repo>
python3 init.py status
python3 init.py stop
python3 -m pytest tests/unit -q
# 检查是否有残留 runtime/worker：
pgrep -fl 'init.py|h2code.process' || true
```

排错时优先看：VS Code **Run and Debug** 选中的配置名、`Python Debugger.log`（extensions/ms-python.debugpy）、终端输出、`run/status.json`、`run/projects/*.json`、`project/sys/data/log.sqlite3`。
