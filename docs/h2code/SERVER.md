# 服务器与协议 / Servers and Protocols

范围：`h2code/server/` 的声明/运行时、ServerManager、ctx 注入、各协议内部、端口/停止/错误与 IoT。**项目侧使用契约**见 [docs/project/README.md](../project/README.md)；本文偏框架维护实现。

## 两层结构

- **声明**（`decl.py`，frozen dataclass）：`HttpServer`、`ApiServer`、`WsServer`、`TcpServer`、`UdpServer`、`StcpServer`、`MqttServer`；只描述 name/host/port/root/static/限额/CORS/证书/连接数等，不含 ctx/IO。`MqttServer` 是 MQTT 3.1.1 **broker**（服务端）声明：`host`/`port` 为监听地址（默认 `127.0.0.1:1883`）、`max_connections=128`；不再有 `root`/`client_id`/`topics`/`keepalive`/`username`/`password` 客户端字段。
- **运行时**（`http.py`/`ws.py`/`tcp.py`/`udp.py`/`mqtt.py`）：`ServerManager` 按 `_RUNTIMES[kind]` 创建 `(ctx, decl, project_dir)`，保存 `self.ctx` 并启动；`start()` 返回 info（name/kind/host/port/url/root...；MQTT 为 name/kind/host/port/url/max_connections/connections）。
- `ServerManager(ctx, declarations)`：校验声明类型、名称唯一、kind、5888 保留（仅项目 `sys` 可绑定，否则 H2-7001）、端口冲突/启动失败（H2-7002）、非法声明 H2-7008；按声明顺序启动，任一项失败 → 停止已启动项并 H2 错误；`stop()` 逆序、幂等、有界。
- 启动后把 server info 写入 `ctx.servers`、`ctx.server_manager` 和 `ctx.temp[["<project>","servers",<name>, "host|port|url"]]`。
- 声明校验在构造时；启动失败由 worker 标记项目 FAILED（启动失败不自动重试）。

## ctx 注入

- worker 创建 `context` 后 `ServerManager(context, servers)` → runtime 保存同一 `ctx` → `FileRouter/TCP...` 保存 `ctx` → 调 handler 时作为第一参数：
  - HTTP/API：`self.router.dispatch(request)` → `module = self.ctx.module.load_module(ref)` → `handler(self.ctx, request)`（[router.py:229](../../h2code/server/router.py#L229)/[242](../../h2code/server/router.py#L242)）
  - WS：`handler(self.ctx, ws)`（[ws.py:448](../../h2code/server/ws.py#L448)）
  - TCP/STCP：`handler(self.ctx, reader, writer)`（[tcp.py:173](../../h2code/server/tcp.py#L173)）
  - UDP：`handler(self.ctx, data, addr)`（[udp.py:118](../../h2code/server/udp.py#L118)）
  - MQTT：broker 不加载项目 handler、不调用项目代码；连接/断开与路由的 PUBLISH 通过 `ctx.iot` 桥接（[mqtt.py](../../h2code/server/mqtt.py)）。
- 同一个 ProjectContext/DataManager/TempStore；不是拷贝，不是全局；详见 [ARCHITECTURE.md](ARCHITECTURE.md) 与 [project README](../project/README.md)。
- HTTP runtime 在 worker 的 asyncio 事件循环里运行；一个项目一个 worker；不另起进程。
- `ctx.iot`（`IotHub`）由 ProjectContext 默认创建；MQTT broker 在 CONNECT/断开/PUBLISH 时桥接设备与消息（`ctx.iot is None` 时跳过）。

## HTTP / API（`http.py` + `router.py` + `model.py`）

- HTTP/1.1，每连接一请求 + `Connection: close`；Content-Length 请求体（默认上限 1MiB，声明 `max_body_bytes` 可调）；请求头上限 64KiB；不支持 chunked 请求/keep-alive/HTTP2/Expect 100-continue。
- 文件路由：`/`→index；`/foo`→`foo/index`（目录存在但缺 index 直接 404，不回退）否则 `foo`；`/foo/bar`→`foo/bar`；`/static/...` 静态（ETag/304、MIME、HEAD）；隐藏段/越界/`.py` 直连拒绝。
- 自定义 404：路由未命中（H2-7004）且存在 `<root>/404.py` 时，`GET/HEAD` 页面请求（排除 `/api/*`、`/static/*`、`api_only` 服务器）加载该模块 `handler(ctx, request)`，返回其 HTML/Response（状态强制 404、默认 `cache-control: no-store`）；热加载与普通 handler 一致。缺失该文件、API/静态/非 GET、或 handler 失败时回退 JSON `{ok:false, code:"H2-7004", message:"Route not found"}`；实现见 `server/http.py::_custom_not_found`。
- 返回归一化：dict/list/数字/布尔→JSON；str→HTML；bytes→二进制；None→204；`Response`→自定义状态/头/Cookie；异步生成器→SSE（dict/str/`SseEvent`）；`ApiServer` 仅 JSON/SSE，其它类型报错（H2-7006）。
- Request：`method/path/query/headers/cookies/body/client/server_name/project_id` + `header()/json()/text()`；Response：`Response.json/html/text/binary/empty/redirect/error`、`set_cookie`。
- 错误默认统一 JSON `{"ok":false,"code":"H2-xxxx","message":"..."}` 并写日志；handler 异常→H2-7005（状态映射见 `model.py`）；404 H2-7004（可选 `<root>/404.py` 自定义页面，见上）；方法不允许 H2-7006；请求非法 H2-7003；过大 H2-7007；handler 返回 error info 会归一为错误响应（不泄漏 context）。
- SSE：`text/event-stream`、`cache-control: no-cache`；请求间热加载 handler；停止时关闭活动连接/取消任务。
- CORS（可选，默认关闭）：`HttpServer(..., cors=True)` / `ApiServer(..., cors=True)`；`cors` 必须为 `bool`（否则 H2-7008），`ApiServer` 继承该字段。开启后**所有**响应（成功、错误、自定义 404、SSE 流、请求解析失败的 400）都带 `access-control-allow-origin: *`、`access-control-allow-methods: GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS`、`access-control-allow-headers`（请求带 `access-control-request-headers` 时反射其值，CR/LF 替换为空格且上限 1024 字符；否则 `Content-Type, Authorization, X-Requested-With`）、`access-control-max-age: 600`。开启后 `OPTIONS` 在路由前直接返回 204 空体（不加载 handler、不走路由/静态/404）；默认 `cors=False` 不产生任何 `Access-Control-*` 头，行为与之前一致。实现：`server/http.py::_cors_headers` 与 `_write_response`。
- 活动连接：runtime 维护 writers/tasks；`stop()` 关闭监听 → 中止连接 → 取消任务 → 有界等待。

## 其它协议（实现边界）

- **WS**（`ws.py`）：RFC6455 基本实现；文件路由 `ws/**`；文本/二进制、ping/pong、close，未分片消息；客户端帧必须掩码；每连接按当前指纹加载 handler；活动连接在 stop 时关闭/取消；缺失路由 H2-7004（404）、模块加载/handler 失败 H2-7005（500）、握手/协议错误 H2-7009（400）。
- **TCP/STCP**（`tcp.py`）：`<root>/index.py` 的 `handler(ctx, reader, writer)`；每个新连接加载当前处理器；STCP 强制 TLS 1.3，cert/key 为项目内相对路径（`cert_file/key_file`）；无客户端角色；无 TLS 限流/心跳；stop 关闭活动连接。
- **UDP**（`udp.py`）：每个数据报加载 `<root>/index.py`；`handler(ctx, data, addr)`；返回 bytes/str 回发来源；超大数据报丢弃并 warning；无重传/分片。
- **MQTT broker**（`mqtt.py`）：最小 MQTT 3.1.1 **服务端**，`MqttServer` 声明监听 `host:port`（port 0=系统分配），强制 `max_connections`；`info()` 返回 `{name, kind:"mqtt", host, port, url:"mqtt://host:port", max_connections, connections}`（`connections` 为实时已连接会话数）。协议：CONNECT/CONNACK（client id 取自 payload；空 id 生成 `auto-N`；仅接受协议名 `MQTT`/级别 4；无认证，username/password 字段解析后忽略）、SUBSCRIBE/SUBACK（按请求顺序授予 QoS0；`+`/`#` 通配用 `h2code.server.iot.topic_matches`）、PUBLISH（QoS0 与入站 QoS1→PUBACK；出站一律 QoS0；忽略 retain 且不保存）、UNSUBSCRIBE/UNSUBACK、PINGREQ/PINGRESP、DISCONNECT。重复 client id 关闭旧连接并替换会话（旧订阅不保留）；校验主题名/过滤器（非法/畸形包、QoS2、未知包只关闭当前客户端）；握手超时 10s、单包上限 1MiB。不加载项目 handler；无认证/TLS/保留消息/遗嘱/QoS2/持久会话/keepalive 超时/离线队列。停止时标记会话离线、关闭客户端、注销本 broker 设备。启动端口冲突 H2-7001、其它失败 H2-7010。
- **IoT**（`server/iot/` → `ctx.iot`）：`IotHub` 进程内设备注册/主题通配（`+`/`#`）订阅/发布；同步/异步回调；错误 H2-7014 等。MQTT broker 已桥接：CONNECT 时先注销同名设备再注册 `IotDevice(id="mqtt:<client_id>", name=client_id, kind="mqtt", online=True)`；断开时替换为 `online=False`（保留可见）；停止时注销本 broker 注册的设备；每次路由的 PUBLISH 调用 `ctx.iot.publish(topic, payload, device_id="mqtt:<client_id>")`；桥接异常仅 warning，不影响 MQTT。`ctx.iot is None` 时跳过桥接；TCP/UDP/STCP 尚未桥接；无持久化/跨 runtime 分发。
- 端口：0=系统分配；5888 仅 sys；端口冲突/保留 H2-7001；启动失败 H2-7002；声明非法 H2-7008。

## 扩展新协议（维护指南）

1. 在 `decl.py` 增加 frozen dataclass 声明与字段校验（错误 H2-7008）。
2. 在对应模块实现 runtime：`__init__(ctx, decl, project_dir)`、`async start() -> info`、`async stop()`；保存 `self.ctx`，停止时有界清理连接/任务。
3. 在 `server/manager.py` 的 `_RUNTIMES` 注册 kind；必要时更新端口与 `server/__init__.py` 导出。
4. handler 调用统一把 `ctx` 作为第一参数；错误归一为 H2-7xxx；写测试（启动/请求/热加载/停止/错误映射）与文档（SERVER/docs/project/README/ERROR_CODES）。
5. 更新 `docs/project/README.md`（项目侧 handler/服务器契约）与公告/限制。

## 测试

`tests/unit/test_http_server.py`（含 `test_custom_404_page_contract`：自定义 404、强制状态、HEAD、JSON 回退、错误 handler 回退；CORS 默认关闭、开启后响应/预检/错误/自定义 404/SSE/请求头反射与净化）、`test_runtime_http.py`、`test_protocols.py`（TCP/UDP/STCP/MQTT broker：通配订阅/QoS0/QoS1 PUBACK/IoT 桥接/重复 client id/空 id/畸形包/`max_connections`/端口冲突）、`test_sys.py`（真实 HTTP）；活动连接停止、热加载、错误映射、main_state 退出等。
