# 架构 / Architecture

范围：h2code 的整体结构、职责边界、进程/对象拓扑与 ctx 传递方式。本文只描述“现在怎样”，历史决策见 git 提交历史。

## 目录结构

```text
h2code_project/
├── init.py                       # 薄入口：只调用 h2code.runtime.cli.main
├── run/                          # 运行期状态：h2code.lock、status.json、projects/*.json、control/
├── project/
│   ├── sys/                      # 内置系统后台（项目应用）
│   ├── example/                  # 独立示例项目（UI 组件、K 线、三级菜单、通信测试）
│   └── <其他项目>/
├── h2code/
│   ├── runtime/                  # init 业务：cli.py（CLI/主循环/项目激活）、config.py、context.py
│   ├── data/                     # DataManager、TempStore、LogWriter、共享 Manager（shared.py）
│   ├── error/                    # H2Error、错误码、脱敏、handle/info
│   ├── kai/                      # KAI 加解密/.kai 加载/机器绑定密钥
│   ├── module/                   # ModuleLoader、指纹、源码解析
│   ├── process/                  # InstanceLock、ProjectSupervisor、RuntimeSupervisor、worker
│   ├── server/                   # ServerManager、声明、HTTP/API/WS/SSE/TCP/STCP/UDP/MQTT broker、IoT
│   ├── thread/                   # ThreadManager
│   └── __init__.py               # 包导出与版本
├── docs/
│   ├── h2code/                   # 本板块：框架开发与维护
│   └── project/                  # 项目开发与维护
├── tests/unit/                   # 单元 + 集成 + 文档/格式测试
└── pyproject.toml / LICENSE / NOTICE / README.md
```

> `.vscode/` 为本地个人配置，已从 git 移除并忽略，不在仓库交付物中。

## 分层与依赖方向

```text
init.py
  └─> h2code.runtime（CLI/循环/项目监督）
        ├─> data（DataManager/TempStore/LogWriter/SharedState）
        ├─> error（错误码/H2Error/info）
        └─> process（锁/监督/worker；worker 又被 runtime 作为子进程启动）
              └─> runtime.config / runtime.context（项目配置与 ctx 组装）
                    ├─> module（入口加载/热加载）
                    ├─> server（ServerManager/runtime/协议）
                    ├─> thread / data / error
                    └─> project/<id>/...（用户入口与 handlers）
```

- `runtime/__init__.py` 只放包说明（不 import `cli`/`process`）；CLI/循环在 `runtime/cli.py`（顶层 import process），config/context 在 `runtime/config.py`/`context.py`。`process.manager` 需要 `runtime.config`，因此包根不能导入 process——**循环依赖通过拆分模块解决，禁止函数内 import**。
- `worker` 与 `runtime.config/context` 只做项目组装；`server` 不反向依赖 runtime/process。
- `project/` 只依赖框架公开 API（`h2code.server` 等）；框架不 import 具体项目模块。

## 进程与对象拓扑

```text
init.py 进程（runtime）
  ├─ InstanceLock（run/h2code.lock，OS 文件锁）
  ├─ RuntimeManager（multiprocessing Manager）
  │    ├─ shared.data  (Manager dict；主进程状态 data["main"])
  │    └─ shared.temp  (Manager dict；TempStore 包装)
  ├─ DataManager(root=root, data=shared.data, temp=shared.temp)
  ├─ LogWriter(data, project="init")
  ├─ RuntimeSupervisor（按 project/ 扫描、激活、监控、控制）
  │    ├─ worker 进程（example）
  │    │    ├─ ProjectContext + DataManager(shared state) + LogWriter
  │    │    ├─ 入口实例（__init__(ctx, **kwargs)）
  │    │    └─ ServerManager → 各协议 runtime + handlers
  │    └─ worker 进程（sys / 其它项目，各自独立）
  └─ run/status.json、run/projects/<id>.json、run/control/*.json
```

- **一个项目一个 worker 进程**；项目内的服务器、handler、线程都在该 worker 的 asyncio 事件循环/线程中运行。
- 跨进程共享只有：SQLite 文件（WAL）、Manager 的 data/temp、文件型控制/状态、OS 信号。
- temp 是内存态、随 init 退出消失；持久数据写 SQLite（`project/<id>/data/<db>.sqlite3`）。

## 项目生命周期（简述）

1. runtime 获取锁、启动共享 Manager、构造 DataManager/LogWriter。
2. 主循环监听 `project/`：`rescan()` → `activate_pending()` → 对符合条件（config 合法且 enabled、尚未激活）的项目调用 `start()`。
3. worker 启动：`__init__` 只声明 `self.servers` → `on_start()` → `ServerManager.start()` → 写 RUNNING。
4. 停止：关闭监听/中止活动连接 → 停止服务器 → `on_stop()`（有界）→ 线程/上下文清理；崩溃按退避重启，第 5 次连续崩溃 FAILED。
5. 主循环监听 `data.main_state` 与 SIGINT/SIGTERM；退出时置 True → 停所有子进程 → `DataManager.save()/close()` → Manager shutdown → 释放锁。

详见 [RUNTIME.md](RUNTIME.md)。

## ctx 如何到达项目与 HttpServer handler

ctx 不是全局/线程局部对象，也不是从 `HttpServer` 声明里读取；它由 worker 显式构造并沿调用链**引用传递**：

```text
worker._run_project()
  data = DataManager(root=root, data=state.data, temp=state.temp)   # worker.py:115
  temp = data.temp                                                    # worker.py:151
  context = ProjectContext(root, config, data, temp, log, module, thread)  # worker.py:154
  entry = entry_class(context, **entry_args)                          # worker.py:166
  server_manager = ServerManager(context, servers)                    # worker.py:198
    -> runtime = _RUNTIMES[kind](self.ctx, declaration, ctx.project_dir)  # server/manager.py:147
       -> HttpServerRuntime(ctx, ...)                                 # server/http.py:255
          -> FileRouter(ctx, ...)                                     # server/router.py:65
             -> handler(self.ctx, request)                            # server/router.py:242
```

- `entry.ctx`、`ServerManager.ctx`、每个 runtime/handler 的 `ctx` 是**同一个 `ProjectContext` 对象**；`ctx.data`、`ctx.temp` 也是同一对象，不是拷贝。
- `HttpServer(...)` 只是声明对象（frozen dataclass），不持有 ctx；持有 ctx 的是 `HttpServerRuntime`。
- handler 模块通过 `ctx.module.load_module(ref)` 按请求热加载；重载只替换模块，ctx 与 temp/data 不变。
- 跨项目时每个 worker 有各自的 ProjectContext/DataManager 实例，但共享 root、SQLite 文件与同一个 Manager temp；用显式路径跨项目读写。
- handler 签名与协议对应关系见 [SERVER.md](SERVER.md) 与 project 板块的 [docs/project/README.md](../project/README.md)（正式项目标准骨架：5 文件 + api/static；`http/404` 模块（.py/.pyc/.kai）可选，经 `ctx.module` 解析，存在即自动接管未命中页面，常用共享壳 404）。
- MQTT 为 broker（`MqttServerRuntime`），不加载 `<root>/index.py`、不调用项目 handler；CONNECT/断开与路由的 PUBLISH 通过同一个 `ctx.iot` 桥接（设备 id `mqtt:<client_id>`）。
- HTTP/API 的可选 CORS 默认关闭；声明 `cors=True` 时在响应写出口统一加 CORS 头，并在路由前把 `OPTIONS` 作为预检返回 204；handler 与路由契约不变。

## 模块职责速查

| 模块 | 职责 | 不负责 |
|---|---|---|
| `runtime` | 薄入口 CLI、锁、共享 Manager 注册、主循环、项目发现/激活、退出保存；config/context | 项目业务、协议实现、旧 API 兼容 |
| `data` | SQLite DataManager、TempStore、LogWriter、共享 data/temp Manager | 项目业务；跨 runtime 持久化 temp |
| `error` | 错误码表、H2Error 层级、info 归一化、脱敏 | 日志落盘（由 data 完成） |
| `module` | 无扩展名 ref 解析、优先级、指纹缓存/热加载 | KAI 密钥读取/派生（由 worker 注入 DataKeyProvider） |
| `kai` | 文本/文件加解密、.kai 源码解密、sys 口令 + 本机 ID 密钥提供者 | 密钥文件（.key/master.key）、旧容器兼容 |
| `process` | 单实例锁、项目子进程监督/崩溃退避、控制请求、worker | 项目服务器/业务 |
| `server` | 声明校验、运行时启停、协议解析（含 MQTT 3.1.1 broker 与 IoT 桥接）、可选 HTTP CORS、handler 调度、IoT hub | 项目配置/入口策略 |
| `thread` | 具名线程管理（stop_event/join） | 进程管理 |
| `project/` | 配置、入口、handlers、项目数据；sys/example | 修改框架核心或根配置 |

## 关键不变量

- 没有根 `config.json`；没有 `ctx.root_config`；项目配置只在 `project/<id>/config.json`。
- 5888 仅 sys 可绑定；端口 0 由系统分配并写入状态/temp。
- MQTT 是 broker（不是客户端）：只通过 `ctx.iot` 与项目交互；HTTP/API 的 CORS 默认关闭、由声明开启。
- 日志/错误归 `data/`；单库单表 `project/sys/data/log.sqlite3`。
- 每个 `h2code/`、`init.py`、`project/` 的 .py 满足 [STYLE.md](STYLE.md)（Author/Email、双语 docstring、行宽 ≤100）；由 `tests/unit/test_docs.py` 检查。
