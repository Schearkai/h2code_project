# FRP 客户端（sys 内）/ FRP client (inside sys)

> **范围**：`project/sys` 内置的 FRP 客户端（内网穿透）完整说明与契约：来源/许可、版本基线与兼容记录、架构、数据存储、`/frp` 页面、API、连接/TLS、安全、限制、测试记录、文件清单、自定义域名 404 排查、升级评估与二次开发。页面入口 `/frp`（菜单「FRP 设置」）；数据存 `DataManager data["sys","frp"]`。
>
> **本项目只实现客户端；`frps` 是远端服务端，需自行部署，应用不查找/不调用/不依赖本地 `frps`/`frpc`。不提供本地 frps 测试/夹具，也不随仓库分发 frps/frpc；测试只能输入远端 frps 地址进行（见 §8）。**
>
> 相关文档：[docs/project/README.md](../../../docs/project/README.md)（项目创建/复用）、[UI_GUIDE.md](../../../docs/project/UI_GUIDE.md)（统一 UI/样式）、[SYS.md](../../../docs/project/SYS.md)（sys 通用说明/API/错误码）、[CROSS_PLATFORM.md](../../../docs/h2code/CROSS_PLATFORM.md)（Windows/macOS/Linux）、[NOTICE](../../../NOTICE)（来源与许可归属）、[project/sys/OPEN_SOURCE.md](../../OPEN_SOURCE.md)（sys 开源与二次改动声明）。
>
> **章节**：§0 来源/版本与兼容记录 · §1 实现与架构 · §2 数据存储 · §3 页面 `/frp` · §4 API · §5 连接/TLS · §6 安全 · §7 限制 · §8 测试与验证记录 · §9 文件清单 · §10 自定义域名 404 排查 · §11 升级评估（何时/如何升级与 v2） · §12 二次开发。

## 0. 来源、许可归属、版本基线与兼容记录 / Provenance, versions and compatibility

### 0.1 来源与许可归属

- **来源**：`project/sys/frp/runtime.py` 是 **h2code 项目自有的纯 Python 实现**（**不是官方 frp Go 源码，也不是官方 frpc 二进制**；运行时**不调用**官方 frpc）；`project/sys/frp.py`、`project/sys/frp/config.py` 同为本项目实现。协议参考 `fatedier/frp`（<https://github.com/fatedier/frp>，Apache License 2.0）的 **classic V1 wire**；frp 名称、协议、文档归其作者与贡献者所有。本仓库未打包或复制 upstream 源码/二进制。
- **许可/归属**：根目录 [NOTICE](../../../NOTICE) 记录 FRP 协议兼容与归属；若后续移植官方源码/二进制或实现 V2 协议，须在对应文件头与 `NOTICE` 增加 Apache-2.0 归属、LICENSE 与改动说明；对外分发/再发布时保留 `NOTICE` 与本说明。
- **代码组成**：`project/sys/frp.py`（服务/DB/生命周期/API）、`config.py`（校验/冲突/控制配置）、`runtime.py`（协议运行时 + `ThreadClientRunner`），以及 `../http/frp.py` + `../http/api/frp/` + `../http/static/{css/frp.css,js/pages/frp.js}`（页面/API）。

### 0.2 版本基线

| 项 | 值 / 说明 |
|---|---|
| 握手上报版本 `FRP_CLIENT_VERSION` | **0.52.0**（登录帧 `version`；经典客户端兼容号，**不是**本实现的源码版本，也不代表代码来自 frpc 0.52） |
| 协议 `FRP_PROTOCOL_WIRE` | `classic-v1`（Login 明文 JSON + 控制流 AES-128-CFB + yamux 子集 + work conn 明文；UDP V1 JSON `u` 帧） |
| 上游最新参考 `FRP_UPSTREAM_LATEST` | **v0.72.1**（2026-12-11 发布；2026-12-19 通过 GitHub API 核对） |
| 历史兼容记录 `FRP_UPSTREAM_TESTED` | **0.41.0 / 0.52.0 / 0.62.0 / 0.67.0 / 0.72.1**（历史真实验证，TLS 关闭；TCP/HTTP/HTTPS/UDP 四数据面。当前不提供本地 frps 测试/夹具，测试只连输入的远端地址，见 §8） |
| 未实现 | `wireProtocol=v2`（0.72 新控制协议/新加密）、STCP/XTCP/SUDP/TCPMux/HTTP 插件、QUIC/KCP/WebSocket、主动健康检查 |

### 0.3 历史兼容记录（2026-12-19）

- 历史记录：客户端曾对真实 frps **0.41.0 / 0.52.0 / 0.62.0 / 0.67.0 / 0.72.1** 验证 TCP/HTTP/HTTPS/UDP 四数据面（TLS 关闭）；其中 0.41.0 依赖 §0.4 的 yamux ACK=0 修复。四数据面含义：TCP 回显/转发、HTTP vhost、HTTPS 原始 TLS vhost（本地后端必须是 TLS 服务；frps 只按 SNI 透传，不终止 TLS）、UDP 回显。
- **当前测试策略：不提供、不启动、不查找任何本地 frps/frpc 夹或二进制，仓库不随附/不下载 frps；测试只能输入远端 frps 地址（`H2CODE_FRPS_TEST_ADDR`）连接验证（§8）。** 上表/上条只是兼容性历史，不代表仓库具备本地 frps 测试能力。
- 登录响应会回报 frps 版本，体现在状态 `serverVersion`、`clientVersion`（0.52.0）与页面「frps x.y.z」；对端若强制 v2 协议/QUIC/XTCP/STCP 等不支持。
- 兼容性/升级验证：把目标版本的 frps 部署在远端并输入其地址做 §8 的地址测试（登录/在线/版本回报）；TCP/HTTP/HTTPS/UDP 数据面通过实际 `/frp` 代理配置验证。本机不需要、也不使用任何 frps/frpc。

### 0.4 旧版 frps 0.41.0 兼容修复（历史记录，通用 yamux 修复）

frps 0.41.0 的 yamux SYN ACK window=0，0.52+ 回显初始窗口；客户端原先把新流发送窗口初始化为 0 并只等 ACK，导致 0.41.0 下 Login 发不出去（一直 `CONNECTING`）。现默认 256KiB 发送信用（`YAMUX_INITIAL_SEND_WINDOW`）、ACK>0 采纳、ACK=0 保留默认、后续 window update 累加，并给 `open_stream`/`login` 写加 10s 超时。**这是客户端 yamux bug，不是版本不匹配/换服务端问题**；修复后兼容 0.41.0–0.72.1。纯 Python 回归见 `tests/unit/test_frp_runtime.py` 的 `test_yamux_zero_ack_window_still_allows_writing`（默认运行，不依赖任何外部 frps/网络）。

### 0.5 真实远端服务端 0.72.1 记录（2026-12-19）

远端 frps 升级到官方 **0.72.1** 后客户端自动重连成功；HTTP/TCP/UDP/HTTPS 四种数据面实测全部通过（HTTPS 本地后端必须是 TLS 服务，frps 只按 SNI 透传）。当前 **无需升级客户端**（v1 仍为 frps 0.72.1 默认，至少支持到 frps 0.78；`wireProtocol=v2` 未实现），评估与升级步骤见 §11。

### 0.6 客户端 only 与跨平台

- **客户端 only（重要）**：本项目只在 sys 内运行 FRP **客户端**，连接你自行部署的远端 `frps`；应用**不部署、不启动、不查找本地 frps/frpc**。`frps` 用哪个版本由服务端决定；本客户端 classic V1 已实测兼容 **0.41.0–0.72.1**。当前测试只输入远端 frps 地址（`H2CODE_FRPS_TEST_ADDR`）；仓库不提供本地 frps 测试/夹具，也不随附/下载 frps 二进制。
- **跨平台**：纯 Python 实现，不调用官方 `frpc`、不依赖 POSIX 信号/fork/Unix 域套接字；Windows/macOS/Linux 行为一致（sys 内 daemon 线程 + 私有 asyncio 循环）。Windows 对端 `frps` 用 `frps.exe`（远端服务端，由使用者自行部署）；测试只连接输入的远端地址，不启动/不查找本地 frps；`0600/0700` 权限在 POSIX 生效，Windows `chmod` 为 best effort（依赖用户目录 ACL，测试按 `os.name != "nt"` 跳过位检查）；Windows 下 `init.py stop` 语义见 [CROSS_PLATFORM.md](../../../docs/h2code/CROSS_PLATFORM.md)。

## 1. 实现与架构 / Implementation and architecture

- **热加载与运行中客户端**：页面/API 修改下一次请求生效；修改 `sys/frp.py` 后下一次请求加载新 `FrpService` 单例，它会通过 `ctx` 上的状态桥**继承已有 runner**（不会丢失、不会重复启动；status/stop/start/保存仍控制同一客户端），已由 `test_sys_frp.py` 覆盖。**运行中的客户端线程不会自动换协议代码**：改 `frp/runtime.py`/`config.py` 后需保存并应用、停止→启动、重载 FRP 或 `init.py reload sys` 才用新代码重启；改 `sys.py`/`config.json` 由项目重载处理。
- **纯 Python 协议实现**：`project/sys/frp/runtime.py` 是 h2code 自有的 frp 经典 V1 wire 客户端运行时：登录/LoginResp 为 JSON 帧（TLS 或显式明文），登录后控制流 AES-128-CFB（`PBKDF2-HMAC-SHA1(token, "frp", 64, 16)`，每方向 16B IV），帧格式 `[1B type][8B BE length][JSON]`，yamux 子集（12B header、6MiB window、keepalive、DATA ≤ 16384B），work conn 明文转发；UDP 使用 JSON `u` 帧（V1，单包 ≤ 7600B / 帧 ≤ 10240B）。登录时向 frps 上报 `FRP_CLIENT_VERSION = "0.52.0"`（经典 V1 wire 的兼容版本号，不是官方 frpc 版本）；历史兼容记录（2026-12-19）：0.41.0 / 0.52.0 / 0.62.0 / 0.67.0 / 0.72.1 曾验证 TCP/HTTP/HTTPS/UDP（TLS 关闭）；当前测试只输入远端地址（§8），不提供本地 frps 夹具。
- **代理类型**：`http`、`https`、`tcp`、`udp`。HTTP 按 `customDomains` 经 frps 的 `vhostHTTPPort` 路由并透传字节；HTTPS 按 `customDomains`（SNI/Host）经 `vhostHTTPSPort` 路由并**透传原始 TLS 字节到本地 HTTPS 服务**（frps 不终止 TLS，本客户端也不终止）；TCP 按远端端口透传；UDP 按远端端口与 per-user 映射。
- **模块与 `ctx.module`**：
  - `project/sys/frp.py`：`FrpService` 单例（`ctx.module.load("sys/frp", class_name="FrpService", singleton=True)`），负责 DB/配置脱敏、运行时生命周期、状态/日志、API 方法、自动启动/停止。
  - `project/sys/frp/config.py`：服务器/代理校验、冲突检查、脱敏、控制配置生成（经 `ctx.module.load_module("sys/frp/config")`）。
  - `project/sys/frp/runtime.py`：协议运行时 + `ThreadClientRunner`（经 `ctx.module.load_module("sys/frp/runtime")`）。
  - `project/sys/sys.py`：`on_start` 加载 `sys/frp` 调 `auto_start(ctx)`，`on_stop` 调 `shutdown(ctx)`；FRP 失败只写 warning，不阻断 sys 启动/停止。
  - `project/sys/http/frp.py` + `static/js/pages/frp.js` + `static/css/frp.css`：`/frp` 页面；`project/sys/http/api/frp/*`：REST API。
- **运行模型（简化）**：本框架未提供 `ctx.process` 孙进程管理器；FRP 客户端在 sys 进程内的受管 daemon 线程运行（每代一个独立 asyncio 事件循环；`ThreadClientRunner` 启动/停止/join）。因此旧设计中的“独立孙进程隔离/内存限制”不再提供：协议异常在运行时/线程边界被捕获并写 `FAILED`，不会主动拖垮 sys；但极端内存/解释器级故障与 sys 共享进程。若后续需要强隔离，可在不改本页/API 的前提下把 `ThreadClientRunner` 换成子进程实现。
- **自动应用**：保存服务器/代理或删除代理后立即停止旧运行器、递增 generation、写新控制文件并启动新运行器；`start`/`stop`/`reload` 按钮显式控制；`sys` 启动时若 DB 有服务器配置会自动启动（手动 `stop` 只保持到下次 sys 重载/重启）。
- **页面实现**：`/frp` 由 `sys/admin/ui` 分层组件组合（`ui.modal`/`ui.card`/`ui.table`/`ui.note` 等）；`frp.js` 的 `data-*`/id 选择器与 tbody 契约保持不变（代理/日志表 `data-frp-proxies`/`data-frp-logs` 位于 `<tbody>`，由 `ui.table(tbody_attrs=...)` 生成）。

## 2. 数据存储 / Storage

数据库：`DataManager data["sys","frp"]` → `project/sys/data/frp.sqlite3`（文件 0600；目录 0700）。字段：

- `server`：`{serverAddr, serverPort, token, tls, tlsVerify, tlsCa, tlsServerName}`。`token` 仅存 DB 与内存；`GET` 只返回 `tokenSet`（不回显）；保存时省略/空 token 表示保留已存 token，首次配置必填；更换 token 直接填新值。`tls` 默认 `true`；`tlsVerify` 默认 `false`（使用系统 CA 校验证书）；`tlsCa` 可选 CA 证书文件绝对路径（填写后校验证书链与主机名，优先于系统 CA）；未开启 `tlsVerify` 且 `tlsCa` 为空时只加密、不校验证书（与官方 frpc 默认一致）；`tlsServerName` 可选（SNI/证书主机名，默认 serverAddr）。
- `proxies`：数组，元素 `{id, name, type, localIP, localPort, remotePort?, customDomains?, enabled}`；`id` 形如 `p_` + 12 hex（服务端生成，编辑/删除用）；`name` 为 frp 代理名，全局唯一；`type ∈ http/https/tcp/udp`；HTTP/HTTPS 必填 `customDomains`（1..8，可含 `*.` 通配，同类型内唯一，HTTP 与 HTTPS 可共用同一域名），TCP/UDP 必填 `remotePort`（1..65535，全局唯一）；`enabled=false` 仅保存不注册。最多 32 个代理；允许 0 个代理（仅连 frps）。
- **运行时文件**（`project/sys/data/frp/`，目录 0700）：`control-g{gen}.json`（0600；控制配置，**不含 token**）、`runtime-g{gen}.json`（0600；状态/脱敏日志，**不含 token**；每代启动前清理旧 `control-g*`/`runtime-g*`）。token 通过内存传给运行器，不写入控制/运行时文件、日志或 temp。
- **DataManager 注意**：`frp` DB 可在 `/datamanager` 查看/编辑（KV 的 `server` 字段含 token 明文）；该页仅 system，改错可能导致 FRP 无法启动。

## 3. 页面 `/frp`（FRP 设置）/ Page

- PAGE：`{"name": "FRP 设置", "icon": "network", "order": 60, "roles": ["system"]}`；顶级菜单，仅 system（`/frp` 对 admin/developer/user 403 shell；API 403 `H2-7108`；未登录 302/401）。
- 顶部状态卡：状态徽标（`DISABLED`/`CONNECTING`/`ONLINE`/`RECONNECTING`/`DEGRADED`/`FAILED`）、运行提示、服务器 `addr:port · TLS/明文 · frps <版本>`（连接后由 frps 登录响应回报）、Run ID、Generation、已注册代理数、最近错误；按钮 **启动 / 停止 / 重载**；页面每 3s 拉取 `/api/frp/status`（保存/启停后 0.4/1.3/2.6s 追加刷新）。
- 服务器设置：地址、端口、认证 Token（密码框 + 显示/隐藏；不回显；提示已存/未存）、TLS 开关（默认开）、TLS 服务器名（可选）、使用系统 CA 校验证书（默认关）、TLS CA 证书文件（可选绝对路径）；保存后自动应用；字段错误在表单内显示。
- 代理：表格列出类型/名称/本地目标/远端或域名/注册状态/操作（编辑、删除）；「新增代理」弹窗：名称、类型、本地 IP、本地端口、TCP/UDP 远端端口或 HTTP/HTTPS 自定义域名、启用；按类型切换字段；冲突/非法错误显示在弹窗；删除用自定义确认框；无原生 `confirm/alert`。
- 运行日志：显示运行时最近事件（时间/级别/事件/消息，最新在上），**默认 20 条**，可选 20/50/100/200/500；显示“最近 N 条 / 共 M 条”。日志仅运行时内存/文件（最多 500 条），不含 token。
- 响应式：≤1050px 单列；≤680px 表单/状态网格收窄；表格在卡片内横向滚动，页面无横向溢出；亮/暗主题跟随站点；无内联样式/内联脚本/外部 CDN。
- 页面源码无布局 HTML；弹窗由 `ui.modal` 生成标题/关闭按钮，表单放 `form=` 槽（`modal-body`/`modal-foot`/`submit_last=True`），JS 通过 `[data-frp-*]` 与 dialog 内表单/按钮选择器交互（见 §8 验证记录）。

## 4. API（仅 system，JSON，`cache-control: no-store`）/ API

| 方法/路径 | 请求 | 响应 / 行为 |
|---|---|---|
| `GET /api/frp/config` | — | `{ok, server:{serverAddr,serverPort,tls,tlsVerify,tlsCa,tlsServerName,tokenSet}, proxies:[...], summary}`（不含 token） |
| `GET /api/frp/status` | — | `{ok, state, running, configured, generation, runId, serverVersion, clientVersion, protocol, lastError, updatedAt, startedAt, reconnectAttempts, circuitOpen, proxies:{name:{state,type,enabled,remotePort,customDomains,lastError}}, logs:[...], logTotal, summary}`（`serverVersion` 为 frps 登录响应上报的版本；`clientVersion` 恒为 0.52.0；`protocol` 为 `classic-v1`） |
| `GET /api/frp/logs?limit=` | `limit` 默认 20、夹取 1..500 | `{ok, logs, logTotal, limit}` |
| `POST /api/frp/server` | `{serverAddr, serverPort, token?, tls?, tlsVerify?, tlsCa?, tlsServerName?}` | 校验/保存/自动应用；返回脱敏配置 + `applied`/`applyError` + `status`；token 缺省/空保留旧值 |
| `POST /api/frp/proxy/save` | `{id?, name, type, localIP?, localPort, remotePort?, customDomains?, enabled?}` | id 缺省新增、存在则修改；保存/自动应用；返回配置 + `saved` + `applied`/`applyError` + `status` |
| `POST /api/frp/proxy/delete` | `{id}` | 删除/自动应用；返回 `deleted` + 配置/状态 |
| `POST /api/frp/start` | `{}` | 启动（未配置 409 `H2-7113`；启动失败 409 `H2-7114`；已运行幂等 `alreadyRunning:true`）；返回 `status` |
| `POST /api/frp/stop` | `{}` | 停止并 join（幂等；超时 409 `H2-7114`）；返回 `status`（DISABLED） |
| `POST /api/frp/reload` | `{}` | 按 DB 配置停止并重启（未配置 409 `H2-7113`；失败 409 `H2-7114`）；返回 `status` |

- 鉴权：先认证（未登录 401 `H2-7102/7105`），再要求 `role=system`（否则 403 `H2-7108`）；写接口再过 `admin/webguard.py`（`Content-Type: application/json` + 同源 `Origin`/`Sec-Fetch-Site`；跨站/跨端口 403 `H2-7108`；非 JSON 400 `H2-7003`）。
- 错误：配置/字段非法 400 `H2-7003`；未找到代理 404 `H2-7111`；名称/远端端口/同类型域名冲突 409 `H2-7112`；未配置 409 `H2-7113`；启停/重载/运行失败 409 `H2-7114`。运行时内部使用项目级 `H2-7115`（TLS/认证失败）、`H2-7116`（连接失败）、`H2-7117`（代理注册失败）、`H2-7118`（隧道关闭）、`H2-7119`（协议错误）、`H2-7120`（运行时配置非法），体现在 `lastError`/日志，不作为 HTTP 响应码。
- 保存的 `applied=false` 时 HTTP 仍为 200（配置已落库，`applyError` 给出原因；`status` 显示 `FAILED`/`DISABLED`）；页面提示 warning，可修正后重载。

## 5. 连接、重连与 TLS / Connection, reconnect and TLS

- 连接流程：TCP（可选 TLS）→ yamux → 控制流明文 `login` → 校验 token/`privilege_key` → AES-CFB 控制通道 → 逐个 `newProxy` 注册 → ONLINE；心跳 ping/pong、断线指数退避 + 抖动；`DEGRADED` 表示部分代理注册失败；代理级错误不影响其它代理。
- 重连策略：连接/隧道/心跳类错误持续指数退避重试（0.5s→30s 上限，含抖动）；10 分钟内失败 ≥5 次仅置 `circuitOpen=true` 并继续重试，不再终态停止；TLS 证书校验失败 `H2-7115`、配置非法 `H2-7120`、登录握手协议错误 `H2-7119` 等需人工修正的错误才进入终态 `FAILED`。TLS 握手/网络类 `SSLError` 归为可重试的 `H2-7116`。
- TLS：默认开启。与官方 frpc 默认一致，**未开启 `tlsVerify` 且未配置 `tlsCa` 时只加密、不校验证书**，因此 frps 默认自动生成的自签名/随机证书可直接连接（不要在此模式下期待身份校验）。需要校验时：开启 `tlsVerify` 使用系统 CA，或填写 `tlsCa`（CA 证书文件绝对路径）使用指定 CA；此时校验证书链与主机名（`tlsServerName` 或 `serverAddr`），frps 证书需包含匹配主机名，失败为 `H2-7115`（日志 `TLS certificate verification failed`，为终态，需修正证书/CA）。frps 未启用 TLS 时关闭开关（明文，仅可信网络）。frps 0.72.1 实测在明文与 TLS（不校验自签名证书）下均可登录。
- 本地服务：`localIP:localPort` 由本机服务监听；HTTP/HTTPS 为原始字节转发，本地 HTTPS 服务需自行提供证书（与 frps 证书无关）。
- 停止/重载：`stop` 请求运行器停止并 join（默认 8s）；`reload` 停止旧代后以新 generation 启动；旧控制/运行时文件清理；失败保留错误状态。

## 6. 安全 / Security

- 仅 system：页面与所有 API 服务端强制；写接口额外同源 JSON 守卫；GET 只读。
- Token：DB 0600、控制/运行时文件 0600、目录 0700；API 响应/状态/日志/页面/HTTP 错误均不含 token；运行时日志经 `_sanitize_text` 掩码 token；token 只在保存时从页面提交一次。留存：`frp.sqlite3` 中 token 为明文（DataManager 可见，仅 system）；无加密/KMS/环境变量引用；无 token 清除接口（直接覆盖为新值）。
- 明文模式：关闭 TLS 时登录/控制通道在局域网/公网明文传输（控制流仍 AES-CFB 但无完整性保护，AES 实现非恒定时间）；仅用于可信网络或 frps 未启用 TLS。
- TLS 默认不验证 frps 身份：开启 TLS 但未配置 CA/未勾选校验证书时只加密（同官方 frpc 默认；防窃听不防中间人）；需要身份校验时使用 `tlsVerify`（系统 CA）或 `tlsCa`（CA 文件），校验失败报 `H2-7115`。
- 页面：只用 DOM API + `textContent`，无 `innerHTML`/`eval`/内联脚本/外部资源；日志/域名/错误均按文本渲染。
- 无操作审计表（仅常规日志）；无登录限流/CSRF token（沿用 sys 现状）；FRP 线程与 sys 同进程（非孙进程隔离）；任何 system 管理员可通过 `/files` 直接改 `frp.sqlite3`（绕过页面校验），属于 system 信任边界内。

## 7. 限制 / Limitations

- **仅 classic V1**：未实现 `wireProtocol=v2`（AEAD 控制通道/X25519/v2 UDP 二进制 codec）、STCP/XTCP/SUDP/TCPMux/HTTP 插件、QUIC/KCP/WebSocket 传输、多 frps 配置、代理分组/负载均衡、frps 管理端、流量统计。v1 至少被 frps 支持到 0.78.0；当前服务端 0.72.1 实测可用，升级评估见 §11。
- **只做客户端/不负责 DNS/CDN**：不部署 frps；自定义域名 404 先查 DNS/CDN 与 §10，不是 `localPort` 问题；HTTP/HTTPS 的 vhost 端口与证书由 frps/本地服务提供。
- UDP 为 V1 文本帧，单包 ≤ 7600B（超过丢弃并计数）；HTTPS 仅透传原始 TLS（frps 不终止），不支持 TLS 终止/证书托管。
- TLS 默认不校验证书（同官方 frpc）；启用校验（`tlsVerify`/`tlsCa`）时要求 frps 证书链受信任且主机名匹配，frps 自动生成的随机证书不适合作为校验目标；`tlsServerName` 用于 SNI 与校验主机名。
- 线程运行非进程隔离；不可强制杀死卡死的协议调用（stop 超时 8s 后保留状态为 FAILED/线程可能仍在退出）；重启 sys/init 会清理内存会话与 FRP 线程（sys 重载后自动重拉）。
- 日志最多 500 条（运行时 deque + 64KiB→256KiB 运行时文件预算；超出截断）；无持久日志/审计、无日志搜索；`logs`/状态只在运行时文件；旧代日志在重载时清理。
- 无代理连通的主动健康检查（仅 frps 注册结果）；本地服务不可达会在首条连接时由 work conn 报错并记录，但不主动标记代理失败。
- 页面无 websocket/SSE 实时推送（3s 轮询）；无 i18n。

## 8. 测试与验证记录 / Tests and verification records

### 8.1 自动化测试（FRP 相关共 8 项）

- `tests/unit/test_frp_config.py`（2 项）：服务器校验/token 合并与脱敏（含 `tlsVerify`/`tlsCa` 与绝对路径校验）、四类代理校验、名称/远端端口/同类型域名冲突、HTTP/HTTPS 共用域名、0 代理、控制配置无 token（`tls.ca`/`tls.verify` 映射）、`validate_proxies` 往返。
- `tests/unit/test_sys_frp.py`（1 项真实 init 全链路，注入假运行时）：页面/API 仅 system、菜单/静态资源/页面标记；sys 启动自动拉起（seed 配置）；DB/控制文件权限与 token 脱敏；日志默认 20 与 limit 夹取；CSRF（非 JSON/跨源/跨站）；服务器保存（保留/更换 token、自动应用、控制配置）；四类代理新增/编辑/停用/删除；名称/端口/域名冲突 400/409；404；启动/停止/重载/幂等；页面刷新不回显 token；分层 UI 迁移后新增弹窗/图标模板/表格 tbody/状态/删除确认等选择器标记断言。
- `tests/unit/test_frp_runtime.py`（5 项）：1 项纯 Python **yamux ACK=0 回归**（默认运行，不依赖网络/外部工具）；1 项纯 Python **TLS 上下文回归**（默认不校验证书、`verify` 用系统 CA、`ca` 缺失报 `H2-7120`）；1 项纯 Python **重连自愈回归**（熔断后继续重试并保留 `H2-7116` 根因）；1 项纯 Python **TLS 错误分类回归**（证书校验失败 `H2-7115` 终态、TLS 握手类错误转 `H2-7116` 可重试）；1 项**远端地址登录测试**（可选，只连接输入的远端 frps 地址，不启动本地 frps/不查找本地二进制）：通过 `H2CODE_FRPS_TEST_ADDR=host:port`（必需，未设置则 skip）+ `H2CODE_FRPS_TEST_TOKEN`（按远端配置）+ 可选 `H2CODE_FRPS_TEST_TLS=1`/`H2CODE_FRPS_TEST_SERVER_NAME` 连接远端 frps，运行纯 Python 运行时并验证状态 ONLINE、`clientVersion`、`protocol`、`serverVersion` 与 token 不落运行时文件；不注册代理、不测试数据面。
- 回归命令：
  - 默认（不连远端）：`.venv/bin/python -m pytest tests/unit/test_frp_config.py tests/unit/test_sys_frp.py tests/unit/test_frp_runtime.py -q`
  - 远端地址测试：`H2CODE_FRPS_TEST_ADDR=host:port H2CODE_FRPS_TEST_TOKEN=... .venv/bin/python -m pytest tests/unit/test_frp_runtime.py -q`（只连输入的地址；没有本地 frps 选项，仓库不提供本地 frps 夹具/二进制）。
- 全量测试基线（2026-12-21，当前）：**303 项** pytest——默认 **302 passed + 1 skipped**（skip 为未提供远端地址的可选地址测试）；显式设置 `H2CODE_FRPS_TEST_ADDR`（+ token）时 **303 passed**。FRP 相关 8 项（默认 7 passed + 1 skipped；2026-12-21 TLS/重连增补后）。

### 8.2 验证记录（历史 + 远端地址）

- 历史兼容记录（2026-12-19，测试策略调整前）：官方 frps **0.41.0 / 0.52.0 / 0.62.0 / 0.67.0 / 0.72.1** 曾验证 TCP/HTTP/HTTPS/UDP 数据面（TLS 关闭；TLS 开启对自签名 frps 得到 `H2-7115`，预期，见 §5）。**当前仓库不提供本地 frps 测试/夹具，也不随仓库分发/下载任何 frps 二进制；这些只作为历史兼容结论。**
- 2026-12-19：真实远端 frps 升级到 **0.72.1** 后自动重连成功，HTTP/TCP/UDP/HTTPS 四数据面通过（§0.5）。
- 当前测试方式：只输入远端 frps 地址/Token 运行 `H2CODE_FRPS_TEST_ADDR` 测试（登录/在线/版本回报）；数据面用实际 `/frp` 代理配置做端到端验证（如经自定义域名访问 `/login`、`/api/state`）。
- 2026-12-21：修复“启用 TLS 后必然启动失败”与“取消 TLS 后仍看不到真实失败原因”两类问题——① 原实现始终用系统 CA 校验 frps 证书且无 CA/跳过校验入口，frps 默认自签名/随机证书必得 `H2-7115`；现新增 `tlsVerify`（系统 CA，默认关）与 `tlsCa`（CA 文件绝对路径），默认同官方 frpc 只加密不校验证书，并同步页面/API/配置校验；② 连续失败熔断后原用 `H2-7118: reconnect circuit open`（中间还误写 `H2-7024`）覆盖真实错误且日志不记录详情；现保留根因错误码并记录失败详情。回归：`tests/unit/test_frp_config.py`、`tests/unit/test_sys_frp.py`、`tests/unit/test_frp_runtime.py`（7 项，默认 6 passed + 1 skipped）通过；真实远端 frps 0.72.1 在 TLS 开启（默认不校验）下登录 ONLINE。
- 2026-12-21（稳定性）：真实环境出现“运行一段时间后突然断开、重载前一直 FAILED”：日志显示约 8s 内 5 次连接失败 `H2-7116` 后进入终态，随后网络已恢复但客户端不再尝试。原实现把连续失败视为终态并停止线程；现改为持续退避重试（上限 30s），`circuitOpen` 仅作降级标记，TLS 握手/网络类错误可重试，连接失败详情带异常类型/errno。回归：`tests/unit/test_frp_runtime.py` 5 项（含新增重连自愈与 TLS 错误分类）；FRP 相关共 8 项（默认 7 passed + 1 skipped）。

### 8.3 页面 Playwright 验收与选择器审计

- 2026-12-19 分层 UI 迁移前验收：`/frp` 桌面/390px 手机、状态/表单/代理 CRUD/编辑预填/冲突提示/删除确认/启停/重载/日志默认 20 与 20/50/100/200/500、刷新后 token 不回显、无原生对话框、无 JS 错误、无横向溢出；截图（临时产物，不随仓库）：`./tmp/h2ui-shots/113-frp-online.png`、`114-frp-mobile.png`。
- 2026-12-19 分层 UI 迁移后复验（独立临时 runtime + Chromium Playwright；临时 root/端口，测完停止并清理）：
  - 状态与数据：ONLINE 状态点/徽标、服务器 `addr:port · TLS · frps`、Run ID/Generation、已注册代理数、代理行、日志 20 条与 meta“显示最近 20 条 / 共 25 条”、日志每页 50 切换为 25 条；
  - 代理：新增弹窗（空提交校验、HTTP/TCP 切换控制 remotePort/customDomains 显隐、保存后行/计数/配置 API 一致）、编辑预填与保存（localPort 5002 生效）、删除取消与确认（配置恢复）、确认框标题/名称/取消按钮；
  - 服务器：空地址校验、保存并自动应用（新地址/端口生效、token 清空、提示“已保存 Token（不回显）”、toast）、token 显示/隐藏切换；
  - 控制台/页面错误为 0；JS 选择器审计：`frp.js` 48 个静态选择器全部命中，动态 `#frp-tpl-*` 与 `[data-frp-field="remotePort"/"customDomains"]` 已另行核验；`[data-frp-proxies]`/`[data-frp-logs]` 位于 `<tbody>`，`frp.js` 无需改动。截图（临时产物，不随仓库）：`./tmp/ui-verify/frp.png`、`frp-proxy-modal.png`、`frp-token-fixed.png`。

## 9. 文件清单 / Files

```text
project/sys/
├── frp.py                     # FrpService：DB/脱敏/生命周期/状态/日志/API 方法/auto_start/shutdown
├── frp/
│   ├── README.md              # 本文件：完整契约、来源/版本/兼容记录、升级评估与二次开发
│   ├── config.py              # 校验/冲突/脱敏/control_config
│   └── runtime.py             # 纯 Python frp 协议运行时 + ThreadClientRunner（classic V1 wire）
├── sys.py                     # on_start/on_stop 经 ctx.module 加载 sys/frp
├── http/frp.py                # /frp 页面（FRP 设置，system-only）
├── http/api/frp/              # config/status/logs/server/start/stop/reload + proxy/save|delete
└── http/static/
    ├── css/frp.css
    └── js/pages/frp.js
```

- 测试：`tests/unit/test_frp_config.py`、`tests/unit/test_sys_frp.py`、`tests/unit/test_frp_runtime.py`；核心错误码/运行时错误码见 `h2code/error.py` 与 §4。
- 归属：`NOTICE`（来源与许可）；相关文档：[docs/project/README.md](../../../docs/project/README.md)、[UI_GUIDE.md](../../../docs/project/UI_GUIDE.md)、[SYS.md](../../../docs/project/SYS.md)、[CROSS_PLATFORM.md](../../../docs/h2code/CROSS_PLATFORM.md)。

## 10. 常见问题：自定义域名 404 / Troubleshooting custom-domain 404

已确认 FRP 在线且代理 `REGISTERED`，但访问 `http://<customDomain>/` 显示 404 时，按下面顺序排查（**不是** `localPort` 配置问题）：

1. **看 `/frp` 状态**：必须是 `ONLINE`，对应代理 `REGISTERED`；页面会显示远端 `frps x.y.z`。客户端刚重载/刚启动时等 1–2 秒；`CONNECTING`/`DEGRADED` 先看日志与 `lastError`。
2. **看域名 DNS 指向哪里**：`frps` 的 vhost 只对**到达 frps 且 Host 为自定义域名**的请求做路由。若域名解析到 CDN/其他站点，请求根本到不了 frps。
   - 例（2026-12-19）：`frps.example.com` → `203.0.113.10`（frps，HTTP vhost 80）；`system.example.com`/`web.example.com` → `198.51.100.x`（阿里 CDN/Tengine）。CDN 回源到 frps 时，frps 无该路由会返回 404，CDN 会把 4xx 换成自己的 404 页并可能短暂缓存；等 FRP 上线后各 CDN 节点缓存过期才恢复 302。
   - 直连验证：`curl -sS -D - -H 'Host: system.example.com' http://203.0.113.10/`（或 `curl --resolve system.example.com:80:203.0.113.10 http://system.example.com/`）应为 `302 Location: /login?...`；如果直连正常而域名 404，就是 DNS/CDN 层问题：把域名 A 记录指到 frps，或在 CDN 配置回源 Host 保留自定义域名并**刷新/等待 CDN 缓存**，或先用无 CDN 的域名。2026-12-19 实测 CDN 返回 404（`Server: Tengine`、`X-Swift-Error: orig response 4XX error`）时**直连 frps 仍为 302**，且不同节点/时刻时好时坏（修复前 frps 无路由时的旧 404 被缓存、或回源配置不一致）：在 CDN 控制台刷新 URL 缓存、关闭 404 负缓存、确认回源地址为 frps（如 `203.0.113.10:80`）、回源 Host 保留自定义域名、回源协议用 HTTP（frps HTTP vhost 未开 TLS，回源 HTTPS 会失败）；必要时暂停 CDN（直连 A 记录）验证。
3. **验证 localPort（如 5888）**：`curl -sS -D - -H 'Host: system.example.com' http://127.0.0.1:5888/` 应为 `302 /login` 或页面 200；`project/sys/data/frp/control-g*.json` 中 `proxies[].localHost/localPort/customDomains` 应与页面一致；本机 sys 监听 `0.0.0.0:5888`（`init.py status` 可见）。
4. **用 `http://` 还是 `https://`**：`type = http` 的代理处理明文 HTTP（frps `vhostHTTPPort`，旧版 `vhost_http_port`）；访问 `https://<domain>/` 会走 CDN/HTTPS 监听或 `vhostHTTPSPort`，当前未配对应证书/vhost 时会 TLS 握手失败或 404（实测 `https://system.example.com/` 与 `https://frps.example.com/` 均握手失败），**不等于 HTTP 代理 5888 失败**；请用 `http://system.example.com/`。需要 HTTPS 时用 `type = https` 代理 + frps `vhostHTTPSPort` + 证书，或在 CDN 侧终止 TLS 后回源到 frps HTTP（保留 Host）。
5. **frps 配置**：必须有 `vhostHTTPPort`（0.41: `vhost_http_port`）；没配时 `newProxy` 注册会失败（页面日志 `H2-7117 ... type [http] not support when vhost_http_port is not set`），不会出现 404。
6. **其它自定义域名**（如 `web.example.com`）同理：DNS/CDN 必须指向 frps，并在 FRP 里有对应 `customDomains` 的 HTTP/HTTPS 代理；FRP 只转发，不负责 DNS 或 CDN 配置。
7. **`/favicon.ico` 404**：正常页面已在 HTML head 声明 `<link rel="icon" href="/static/icons/favicon.svg">`；只有浏览器访问到 CDN/其他 404 页或手输 `/favicon.ico` 时才会请求它，属于无害噪声，不代表页面 404。

排查时同时看 `project/sys/data/frp/runtime-g*.json`（状态/日志，无 token）与 sys 日志（`/favicon.ico` 404 会记录；页面路由成功不记）。

## 11. 升级评估：何时/如何升级与 v2 / Upgrade assessment

### 11.1 现状与结论

- **现状**：`FRP_CLIENT_VERSION = "0.52.0"` 是 classic V1 握手兼容号，**不是官方 frpc 版本**；本项目是自研纯 Python classic V1 实现。服务端升级到官方 frps **0.72.1** 后，实测 HTTP/TCP/UDP/HTTPS 四种数据面全部通过（v1 协议；`serverVersion=0.72.1`）。
- **结论：现在不需要升级客户端**。frp 0.72.1 仍支持 v1（官方文档：v2 为可选，默认仍为 v1；v1 计划在 v2 成为默认后的未来版本弃用，至少支持到 **v0.78.0** 发布）。只要服务端不启用 `transport.wireProtocol = "v2"`（当前为默认 v1），现有客户端可直接使用。
- **为什么不是“用最新版 0.72.1 来改”**：本实现是自研的 classic V1 协议客户端，不是从官方 Go 源码改写；官方 0.72.1 仍接受 classic V1 客户端（本仓库 2026-12-19 实测通过 TCP/HTTP/HTTPS/UDP），所以对端可以直接用最新 0.72.1。只有要使用 0.72 的 `wireProtocol=v2`（新控制协议/新加密）或新特性时才需按 0.72.1 源码另做移植——当前**未做**、不宣称支持。

### 11.2 何时升级 / 触发条件

1. 未来 frps 版本（≥0.78）移除 v1；
2. 需要 v2 的控制通道加密强度/新特性，或 QUIC、STCP/XTCP 等 V1 未实现能力；
3. 服务端策略要求 `wireProtocol=v2`。

仅升级**服务端 frps** 不需要改客户端：保持 `frps.toml` 默认 v1 即可，按 §11.3 复测。

### 11.3 如何升级 frps / 如何验证（不改客户端）

1. 记录当前 frps 版本与页面显示的 `frps x.y.z`；升级服务端后确认 `transport.wireProtocol` 未设为 `v2`（保持默认 v1）、`vhostHTTPPort`（旧版 `vhost_http_port`）与 `vhostHTTPSPort` 仍启用。
2. 输入远端 frps 地址运行登录测试：`H2CODE_FRPS_TEST_ADDR=host:port H2CODE_FRPS_TEST_TOKEN=... .venv/bin/python -m pytest tests/unit/test_frp_runtime.py -q`（远端启用 TLS 时加 `H2CODE_FRPS_TEST_TLS=1` 与按需 `H2CODE_FRPS_TEST_SERVER_NAME`；不启动/不查找本地 frps，仓库不提供本地 frps 测试）。
3. 在 `/frp` 确认状态 ONLINE、`serverVersion` 为新版本；用实际代理验证所需数据面（如 HTTP 自定义域名访问、TCP/UDP 远端端口；HTTPS 本地后端必须是 TLS 服务，frps 仅按 SNI 透传；TLS 默认只加密，需要校验时配置 `tlsVerify`/`tlsCa`）。
4. 更新本文件 §0.2/§0.3 兼容记录、§8 测试记录，并同步 `NOTICE`；改协议/版本常量后再按 §12 回归。

### 11.4 只把版本号改到 0.72.1

**难度 0，但无功能收益**：1 行常量 + 文档/测试；握手版本号不会让 V1 帧获得 v2 能力，反而可能让新服务端按 0.72 客户端假定未实现的能力/默认行为；**不建议**，保持 0.52.0 作为 classic V1 兼容标识。

### 11.5 真正实现 0.72 的 v2 协议

`transport.wireProtocol = "v2"`（需 frps 与 frpc 同时启用）**难度中高**：v2 不是改版本号——登录后控制通道改为 AEAD（`xchacha20-poly1305`/`aes-256-gcm`）并用 X25519 协商密钥/转录；UDP/SUDP/XTCP 使用新二进制 codec 与 feature gates；需要对照上游 Go 源码逐项移植并补协议测试、Apache-2.0 归属；当前 v1 已满足四类代理，收益低，不建议现在做。`cryptography` 已在依赖中，具备 X25519/AES-GCM/ChaCha20Poly1305 原语，但协议细节与回归成本需单独立项。

### 11.6 替代方案：托管官方 frpc 0.72.1

Apache-2.0，支持 v2、QUIC/KCP/WebSocket、STCP/XTCP/SUDP、插件等。集成难度中等：需按 OS 分发二进制（macOS/Linux/Windows）、将页面配置映射为 `frpc.toml`、进程启停/日志/状态管理、保留来源与许可；代价是放弃“纯 Python、不打包官方二进制”的当前形态，并增加跨平台二进制维护。

### 11.7 当前操作建议

保持纯 Python V1 客户端；服务端 `frps.toml` 不要设置 `transport.wireProtocol = "v2"`（保持默认 v1）；以后升级远端 frps 后按 §11.3 输入远端地址做登录测试、再用实际代理验证数据面，并更新 §0 兼容记录与 §8 测试记录。

## 12. 二次开发 / Secondary development

- 本目录为 h2code 项目自有代码，后续由项目作者/用户二次开发与维护；可以自由修改。请**保留来源、版本号、测试记录与 upstream 归属**（Apache-2.0，见 [NOTICE](../../../NOTICE)），不要宣称为官方 frp 客户端；对外分发/再发布时保留 `NOTICE` 与本说明。
- 常见改动位置：
  - 协议/加密/帧/yamux：`runtime.py`（`FrpClient`、`_ControlChannel`、`YamuxSession`、`_read_control`、`ThreadClientRunner`）；
  - 配置字段/校验/冲突：`config.py`（`normalize_server`、`normalize_proxy`、`control_config`）；
  - DB/生命周期/API/自动启动：`frp.py`（`FrpService`）；页面 `/frp`：`../http/frp.py` + `../http/static/{css/frp.css,js/pages/frp.js}`；API：`../http/api/frp/`；
  - 协议版本/兼容矩阵常量：`runtime.py` 顶部 `FRP_CLIENT_VERSION`、`FRP_PROTOCOL_WIRE`、`FRP_UPSTREAM_LATEST`、`FRP_UPSTREAM_TESTED`。
- 回归要求：`tests/unit/test_frp_config.py`、`tests/unit/test_sys_frp.py`、`tests/unit/test_frp_runtime.py`（含默认运行的 yamux ACK=0 纯 Python 回归与可选远端地址登录测试）；改协议后至少输入一个真实远端 frps 地址复跑 `H2CODE_FRPS_TEST_ADDR=host:port H2CODE_FRPS_TEST_TOKEN=... .venv/bin/python -m pytest tests/unit/test_frp_runtime.py -q`（没有本地 frps 选项；不设置地址时该测试自动 skip，应用运行不需要本地 frps）。
- **文档同步**：改版本、协议能力、页面/API 或兼容记录时，同步更新**本文件** §0 基线/兼容记录、§3/§4 契约、§8 测试记录与 §11 升级评估，以及 `NOTICE` 与测试；本文件是 FRP 的唯一完整文档，不再维护独立的外部 FRP 文档。
- 跨平台：纯 Python，不依赖官方 `frpc`、POSIX 信号/fork/Unix 套接字；Windows/macOS/Linux 一致。**应用不查找、不调用、不依赖本地 `frps`/`frpc`**（`frps` 是远端服务器，使用者在页面配置地址/端口/Token）；**仓库不提供本地 frps 测试/夹具，测试只连接输入的远端 frps 地址**；`0600/0700` 在 Windows 为 best effort（依赖用户目录 ACL）。详见 [CROSS_PLATFORM.md](../../../docs/h2code/CROSS_PLATFORM.md)。
- 免责/边界：纯 Python AES 非恒定时间；TLS 关闭为明文；线程与 sys 同进程非孙进程隔离；不做 frps 服务端；详细限制见 §6/§7，升级与 v2 评估见 §11。
