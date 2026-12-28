# 数据层 / Data Layer

范围：`h2code/data/` 的 DataManager、TempStore、共享 Manager、LogWriter 与错误落盘语义。项目侧用法见 [project 板块](../project/README.md)；错误码见 [ERROR_CODES.md](ERROR_CODES.md)。

## DataManager：只依赖 data / temp / root

```python
# h2code/runtime/cli.py（_run 流程内）
shared = start_shared_state()  # RuntimeManager + shared.data + shared.temp
data = DataManager(root=root, data=shared.data, temp=shared.temp)
data.main_state = False
```

- 构造只需三样：`root`（运行根，SQLite 路径根）、`data`（共享数据映射，记录主进程状态 `data["main"]`）、`temp`（共享 TempStore）。
- 测试/单进程可直接 `DataManager(tmp_path)`（默认本地 dict + 本地 TempStore；`main_state` 默认 False）。
- 每个项目 worker 也构造一份 `DataManager(root=root, data=state.data, temp=state.temp)`；同一 runtime 内所有 worker 共享同一个 Manager 的 data/temp 映射，各自持有独立实例（SQLite 连接各自维护）。
- 属性：`root`（Path）、`project_root`（root/project）、`data`（共享映射）、`temp`（TempStore）、`main_state`（读写 `data["main"]` 的布尔属性）、`save()`、`close()`。
- `save()`：提交并对所有已打开 SQLite 连接执行 `PRAGMA wal_checkpoint(TRUNCATE)`（不关闭）；`close()` 幂等：save + 关闭全部连接。运行时退出前调用 save/close。

## 持久数据（SQLite-only）

路径规则：`[项目, 数据库, 字段...]` → `root/project/<项目>/data/<数据库>.sqlite3`。

- **两段**（`[项目, 数据库]`）= 整库：`get` 返回字段字典；`set` 整库替换（清空旧字段后写入传入 dict）；`delete` 删除整库（不存在返回 False、不建库）；`keys/items` 列字段。
- **三段起** = 字段/嵌套字段：`get/set/delete/exists`；嵌套 dict 路径如 `["example","state","status","running"]`。
- **显式路径**：不允许空、`. .`、`/`、`\\`、NUL；不禁止跨项目读写；没有隐式当前项目前缀。
- **读取不建库**：库不存在/为空时，`get(path, default)` 返回 default（缺省 None）；空库未传 default 返回 `{}`；三段缺失返回 default（缺省 None）。
- **`sys/log` 特殊**：日志库（`logs` 表），支持两段读日志列表；三段读写字段报 H2-2001；`set(["sys","log"], {...})` 同样拒绝。
- 值必须 JSON 原生（`None/bool/int/float/str/list/dict`；float 非 NaN/Inf）；非 JSON 值 H2-2003。
- 并发：WAL + `busy_timeout` + `BEGIN IMMEDIATE`；每进程每库一个连接；写冲突最多 3 次重试（0.05s 起）；跨项目/跨进程通过 SQLite 文件锁。
- 错误映射：非法路径/日志字段 → **H2-2001**；项目目录是文件/不可写/IO → **H2-2002**；非法值 → **H2-2003**；temp 路径/键非法 → **H2-2004**（temp 值非法用 H2-2003）。

## 临时数据（temp）

- `TempStore`（`h2code/data/temp.py`）包装共享 Manager dict；路径 `[项目, 键...]`，最少两段；扁平 tuple 键；不落盘；不禁止跨项目；无隐式前缀；值 JSON 原生。
- API：`get(path, default=None)`、`set(path, value)`、`delete(path)`、`exists(path)`、`keys(prefix)`。
- 跨项目：同一 runtime 的 worker 都连同一个 Manager，可显式读写 `["other_project", "key"]`；不同 runtime/不同 root 不共享；init 退出后消失。
- 用法：`ctx.temp.set(["example","flag"],"ready")`；`ctx.data.temp` 与 `ctx.temp` 是同一个 TempStore。
- 共享 Manager（`h2code/data/shared.py`）：`RuntimeManager` 提供 `get_data_mapping/get_temp_mapping`；`start_shared_state()` 返回 `SharedState(manager, data, temp)`；worker 通过 `H2CODE_MANAGER_ADDRESS/AUTHKEY` 调 `connect_state_from_env()`；旧 `SharedTemp/start_shared_temp/connect_from_env` 已移除。

## 日志（data['sys','log']）

- 单库单表：`project/sys/data/log.sqlite3` 的 `logs` 表；所有项目 + init 共用，按 `project` 字段区分；不拆多库/多表。
- 级别：DEBUG/INFO/WARNING/ERROR/CRITICAL；`ctx.log.info/debug` 返回 None；`warning/error/critical` 经 error 归一化并返回 info。
- **三处去向（旧版对齐）**：
  - 控制台：始终输出所有级别（与 debug 无关）；格式 `YYYY-MM-DD HH:MM:SS | 📖 [INFO] message {...}`；`LogWriter(console=False)` 关控制台；
  - temp 环形缓存：`temp["sys","log"]` 始终追加所有级别（dict 行：ts/level/project/pid/thread/message/context/code/trace_id）；满 `TEMP_LOG_LIMIT=300` 条裁剪为最后 `TEMP_LOG_KEEP=150` 条（旧版 300→150）；`ctx.data.read_recent_logs(limit, level, project, newest_first)` 读取，不查 SQLite；
  - SQLite：`logs` 表；debug 关闭（默认）只落 WARNING/ERROR/CRITICAL；debug 开启落全部级别。`LogWriter` 默认 `debug=False`；runtime/worker 启动时传入 `--debug`/`H2CODE_DEBUG` 初始值，实际每次落库判断读取运行期 `temp["sys","debug"]`（缺失时回退构造值）。
- 旧版 app/warning/error 多文件 → 单表 `logs` 的 `level`/`project` 字段区分；用户已确认单文件+多字段可接受。
- `ctx.debug`：context 创建时的 debug 快照；`temp["sys","debug"]`：共享运行期开关，已存在 logger 以它为准（重启恢复 init 默认）。
- ERROR/CRITICAL 的 context 默认带 `location_source`/`error_file`/`error_line`/`error_function` 与上一调用 `caller_file`/`caller_line`/`caller_function`：有异常 traceback 取 traceback 最后两帧，否则取写日志调用栈；与 debug 无关。详见 [RUNTIME.md](RUNTIME.md)「错误定位」。
- `ctx.data.read_logs(...)`：SQLite 已落库日志（debug 关闭时仅 WARNING+）；sys 的 `/api/logs` 优先读 temp 环（所有级别），无匹配再回退 SQLite。
- 上下文 JSON-safe；敏感键（password/token/secret 等）自动脱敏；错误 context 在控制台/返回 info 中同样脱敏。
- `ctx.data.read_logs(limit=..., level=..., project=..., newest_first=...)` 供 sys 查询。
- 非 JSON 值写入 context 时转为字符串/安全结构，不因日志导致业务崩溃。

## 主进程状态与保存

- `data["main"]` / `dm.main_state`：默认 **False**；退出/请求退出时 **True**。
- 主循环每 0.1s 检查（以及 SIGINT/SIGTERM）；任何进程写 `ctx.data.main_state = True` 都可请求整体退出；worker 的等待循环也观察它。
- 退出流程：置 True → `RuntimeSupervisor.stop_all()` 停全部子进程 → `dm.save()` → `dm.close()` → Manager shutdown → 释放锁。`test_main_state_true_stops_children_and_saves` 验证。
- `dm.save()` 是“保存 DataManager 相关文件”的落点：提交 + WAL checkpoint；`close()` 关闭连接。

## 测试

`tests/unit/test_data.py`（路径/整库/字段/默认值/不建库/错误/跨项目/持久化/data-temp-root-main_state-save）、`test_temp.py`、`test_log.py`、`test_shared.py`（跨进程 data+temp）、`test_runtime.py`（跨项目 temp、main_state 退出保存）。

## 限制

- 无旧 JSON/旧 API 兼容；无迁移工具。
- SQLite 单进程每库一连接；长时间大量写需自行评估锁等待；WAL 文件随连接/checkpoint 管理；temp 不做持久化/跨 runtime 共享。
