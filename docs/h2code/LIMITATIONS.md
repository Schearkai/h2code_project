# 限制与后置 / Limitations and Deferred Work

范围：当前版本明确不提供/后置的能力（非 bug 清单）；如需求变化，先改代码/测试/文档再更新本文件。

## 兼容性与范围

- 不做旧项目/旧 API/旧格式兼容，无迁移工具、无降级/回滚模式；历史版本的 `.kai` 容器不兼容。
- 没有根 `config.json`/`ctx.root_config`；项目配置只能在各 `project/<id>/config.json`。
- 不把业务/协议策略写入 core：runtime 只做通用进程/生命周期；项目业务在 `project/`。

## 协议/Server

- HTTP：每连接一请求 + `Connection: close`；不支持 keep-alive、chunked 请求、HTTP/2、`Expect: 100-continue`；请求体默认上限 1MiB；不支持 WebSocket 分片消息；SSE 无自动重连/事件 ID 持久化。可选 CORS 默认关闭；开启后 `access-control-allow-origin` 固定为 `*`、无 credentials/Cookie 策略，来源/方法/允许头不可配置（仅反射请求头，CR/LF 清理、上限 1024 字符），未实现 `Vary: Origin`/多来源白名单；`cors=True` 时所有 `OPTIONS` 在路由前直接 204，不会到达 handler；未做 CSRF/鉴权联动。
- TCP/UDP：无 TLS（TCP）、无限流/心跳/重传/分片；STCP 无客户端角色、无证书轮换；UDP 超大数据报丢弃。
- MQTT：仅最小 3.1.1 broker 子集（CONNECT/CONNACK、SUBSCRIBE/SUBACK 授予 QoS0、PUBLISH QoS0 与入站 QoS1 PUBACK、UNSUBSCRIBE/UNSUBACK、PINGREQ/PINGRESP、DISCONNECT）；无认证/凭据校验、无 TLS、无保留消息/遗嘱、无 QoS2、无持久会话（重连/重启后订阅不保留；重复 client id 直接替换旧连接）、无 keepalive 超时/会话过期、无 MQTT 5/共享订阅/主题别名/消息过期、无出站 QoS1/QoS2 与离线队列、无限流/速率限制；握手超时 10s、单包上限 1MiB；畸形包只关闭当前连接。
- IoT：`ctx.iot` 为进程内 hub；MQTT broker 已桥接设备（`mqtt:<client_id>` 在线/离线）与路由的 PUBLISH；TCP/UDP/STCP 未桥接；无持久化/跨 runtime 分发；桥接异常只记日志。
- 5888 仅 sys 可绑定；其他端口冲突由系统/ServerManager 报 H2-7001。

## sys 后台（最小实现）

- sys 权限：sys 后台仅 system/admin 可访问（首页/账户 system+admin；文件/DataManager/FRP 仅 system）；developer/user 登录后只显示一个 403 无权限页（无“返回可用页面”，仅“切换账号”，顶栏不显示账户；404 对无可用角色仅切换账号；管理 API 403）；无管理员编辑他人资料或角色、用户分页/搜索、找回密码、登录限流、审计表；默认 admin/admin 不强制首登改密；会话存共享 temp（init 重启后需重新登录）；无独立 CSRF token/TLS；UI 为零构建静态页。
- example：独立项目/端口（默认 0.0.0.0:50501；通信服务 50502~50506）/入口/菜单/本地登录页/账户页；复用 sys 壳与公共资源，账号/会话由 sys 认证模块提供（同主机 SSO；不同主机 Cookie 不共享）；默认页面四角色可访问；角色页 `/admin` 仅 system/admin、`/developer` 仅 developer/user，精确匹配且互斥（菜单隐藏 + 直接访问 403）；本地不提供用户管理（角色/账号由 sys 后台管理）；已提供共享壳 404（`http/404.py`；`/api/*`、`/static/*` 仍 JSON 404）；K 线为随机示例数据；example 的页面不作为 sys 后台内容。通信测试：50502 API+SSE 由浏览器直连（CORS `*`、无凭据策略）；TCP/UDP/MQTT 由 example 后端客户端代连，浏览器不是原始协议端点；测试端口默认 0.0.0.0 开放且无认证（MQTT broker 也无认证/TLS/retained/QoS2/持久会话），仅限本机/可信局域网联调；IoT 为进程内 hub（MQTT broker 桥接设备/消息，TCP/UDP/STCP 未桥接），最近消息最多 50 条、重启清空；STCP 不单独设测试页/端口；API 测试页只打 example 自己的 50502 测试端点（不代理任意 URL）。
- FRP：**仅客户端**（远端 frps 自行部署；本机不部署/不依赖 frps/frpc）；纯 Python **classic V1**，`FRP_CLIENT_VERSION=0.52.0` 为握手兼容号；历史兼容记录 frps 0.41.0–0.72.1（真实远端 0.72.1 已通）；当前测试只输入远端 frps 地址，不提供本地 frps 测试/夹具；当前无需升级客户端；未实现 `wireProtocol=v2`、QUIC、STCP/XTCP/SUDP、插件（v1 至少支持到 frps 0.78；升级评估见 [project/sys/frp/README.md](../../project/sys/frp/README.md) §11）；TLS 仅系统 CA（自签名/未启 TLS 时关闭 TLS，明文仅可信网络）；线程与 sys 同进程非孙进程隔离；日志 ≤500、无持久审计；DNS/CDN 与 HTTP/HTTPS 站点配置不归 FRP，自定义域名 404 见 FRP README §10。
- UI 库：`project/sys/admin/ui/` 是目录包（入口 `__init__.py` + base/icons/buttons/cards/feedback/titles/images/tables/code/pagination/forms/layout/typography/states 模块；加载器支持相对导入与包级指纹热重载）；`ui.form` / `ui.image` / `ui.pagination` 已用于 sys/example 全部页面表单、图片/头像与分页（含 datamanager 日志分页；页面源码无手写 `<form>`）；分层组件（layout/typography/states，SafeHtml + 槽位）已落地并完成全部业务页面迁移（页面源码零布局 HTML；测试门禁扫描所有业务页）；ui-kit 作为组件目录保留 raw HTML/class 示例（其职责是展示可复制 HTML）；详见 [project/sys/admin/ui/README.md](../../project/sys/admin/ui/README.md)。
- 项目创建/标准骨架/UI/示例见 [docs/project/README.md](../project/README.md)、[UI_GUIDE.md](../project/UI_GUIDE.md)、[EXAMPLE.md](../project/EXAMPLE.md)；sys 待办/边界见 [SYS.md](../project/SYS.md)。

## KAI

- 已实现运行时密钥：sys 口令 `data["sys","kai","pass"]`（≥4 字符、长度不限）+ 本机唯一 ID 摘要；`DataKeyProvider` 注入每个项目 worker 的 `ModuleLoader`，`.kai` 模块按密文指纹热加载；`/kai` 页面保存口令并批量加密/解密（记录见 `data["sys","kai","encrypted"]`）。
- 未实现 `.key`/master.key/keyring、口令轮换/批量重加密、旧容器/旧 keyring/argon2/签名/审计；迁移电脑或丢口令后密文不可恢复；口令明文存于 sys SQLite（权限 0600）；并发写同一输出的极窄 TOCTOU 仍后置。
- 页面菜单/面包屑/落地页扫描（`sys/admin/pages`）仍只解析 `.py` 的 `PAGE`；普通页面加密为 `.kai` 后直接路由可用但菜单不显示（自定义 404 已支持 `.kai`）。

## 数据/日志/缓存

- temp 仅内存、随 runtime 消失；不同 runtime/root 不共享；不做 temp 持久化。SQLite 数据不加密。
- 模块缓存按修改版本增长不回收；不跟踪模块依赖图（只按实际选中文件指纹）；热加载失败不回滚旧版本。
- 日志：控制台与 temp 环形缓存始终保留所有级别；temp 环满 300→150 裁剪；SQLite 单表默认只落 WARNING/ERROR/CRITICAL（debug 时含 INFO/DEBUG），不做自动清理/轮转/归档/远程采集；旧版 app/warning/error 多文件不再保留（单表字段区分）。错误码 H2-1001 保留暂无生产者。

## 进程/运行时

- 无热更新框架自身代码（改 `h2code/` 后需重启 init 才加载新代码）；仅项目入口/config 与 handler/路由模块热加载。
- 项目崩溃第 5 次连续 FAILED 后不自动重试（需 reload/start）；启动失败不自动重试；异常退出保存依赖 OS 锁/flock 释放与父进程监听（`kill -9 init` 由 worker 自停；极端 `SIGKILL` 池/端口清理后仍需人工确认残留）。
- 无多 init 实例调度/分布式运行时；单 root 单实例。
- 调试：不支持 debugpy subProcess 调试 Manager/worker（见 [DEBUGGING.md](DEBUGGING.md)）；worker 断点用 pytest 或后续专用入口。

## 工具/打包

- wheel 仅包含 `h2code` 包；运行时入口 `init.py` + `project/` 保持仓库形态（`H2CODE_ROOT` 覆盖）；“安装即运行”的完整打包后置。
- 无 Windows/macOS/Linux 全量 CI 矩阵：macOS + Python 3.14.3 实跑；Linux/Windows 已实现条件分支与测试适配（Windows：`msvcrt` 锁、`CREATE_NEW_PROCESS_GROUP`+`CTRL_BREAK_EVENT`/`SIGBREAK`、`taskkill`、安全文件名、权限断言跳过；Linux 走 POSIX 分支），但未在本环境实跑——发布前请按 [CROSS_PLATFORM.md](CROSS_PLATFORM.md) §6 在目标平台跑测试。
- 性能/并发压测、长稳测试、容量基准未做。
