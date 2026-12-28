# 示例项目 example / Example project

> 范围：`project/example/` 的当前实现（独立示例应用：UI 组件/表单、K 线、三级菜单、通信测试、角色页、本地登录、404）。
> 项目创建/骨架/复用约定见 [README.md](README.md)；UI 用法与样式见 [UI_GUIDE.md](UI_GUIDE.md)；sys 后台见 [SYS.md](SYS.md)。
> 开源与二次改动声明见 [project/example/OPEN_SOURCE.md](../../project/example/OPEN_SOURCE.md)、[NOTICE](../../project/example/NOTICE)、[LICENSE](../../project/example/LICENSE)（作者 Schear.kai <Schear.kai@gmail.com>，Apache-2.0）。

## 1. 定位与分工

- `example` 是**独立项目/应用**：自己的 `config.json`、入口 `example.py`、端口（默认 **`0.0.0.0:50501`**；通信服务 50502~50506）、菜单与本地登录页（`settings.ui.local_auth = true`）。
- **只写自己的内容**：页面在 `http/`，复用 sys 的共享壳（`sys/admin/{head,menu,tail,page,frame,access}`）、公共静态资源/图标/主题与账号体系；**不复制 head/tail/menu**，菜单由 `http/**` + `PAGE` 自动生成。
- 账号/会话与 sys 共用（同主机 SSO）；登录/退出/账户在 example 本地渲染（`/login`、`/logout`、`/account`），**不是跳 sys**；用户管理仍在 sys（system/admin 可见）。
- 角色：默认页面四角色可访问；角色页精确匹配：`/admin` 仅 `system/admin`，`/developer` 仅 `developer/user`；其他角色菜单隐藏、直接访问 403（H2-7108）。
- **UI 组件、K 线、三级菜单、表单示例、通信测试都在这里**（统一 UI 库在 sys/admin/ui；图片/分页用 ui.image/ui.pagination）；sys 只保留后台管理（`/files`、`/datamanager`、`/frp` 等，仅 system）。

**模块调用硬性规定**：example 的页面、域组件（`example/comm/ui`）、服务（`example/iot/service`）、壳/鉴权等应用模块全部经 `ctx.module` 加载，**不直接 import 应用模块**；否则不会热加载。详见 [README.md](README.md) §3。

**热加载**：页面/域模块/服务修改下一次请求生效；`example/iot/service` 重载时新实例会**替换旧的 `ctx.iot` 订阅**（不会叠加订阅，旧实例不再收消息；已测）；已运行线程不会自动换 target；`example.py`/`config.json` 改动由 watcher 重载项目。

## 2. 标准骨架与页面

`example` 遵循标准骨架：`http/{404,login,logout,account,index}.py` + `http/api/`、`http/static/`；另有业务页/目录：

```text
project/example/
├── config.json / example.py        # 入口：HTTP 50501 + Api 50502 + Ws 50503 + Tcp 50504 + Udp 50505 + Mqtt 50506
├── http/
│   ├── 404.py login.py logout.py account.py index.py    # 标准 5 文件
│   ├── ui-kit.py ui-form.py kline.py                    # UI 组件目录 / 表单示例 / K 线
│   ├── admin.py developer.py                            # 角色页（PAGE.roles 精确匹配）
│   ├── showcase/{index.py, guide/{index.py, steps/index.py, routes/index.py, faq/index.py}}  # 三级菜单
│   ├── comm/{index.py, api|ws|sse|tcp|udp|mqtt|iot/index.py}  # 通信测试总览 + 7 个测试页
│   ├── api/{login,logout,state,me}.py                   # 本地登录/会话 API（委托 sys/admin/service）
│   └── static/{css,js,images,vendor}/                   # 本地 CSS/JS/图片/Lightweight Charts/CodeMirror 等
├── comm/ui.py                       # comm 域组件（shell/target/status/note/port_card），页面只组合
├── comm_*/ mqtt/ tcp/ udp/ iot/     # 通信服务端 handler 与客户端模拟（由 example.py 启动/调用）
└── role_info.py service_ports.py    # 角色/页面矩阵、实际端口查询
```

**页面共 23 个；一级菜单 8 个**（首页 / UI 组件 / 表单示例 / K 线 / 示例 / 通信测试 / 管理页或开发者页 / 账户，账户 order 900）。`http/` 页面自动进菜单；`login/logout/404` 用 `menu:false`；`api/`、`static/` 不进菜单。

| 路由 | 文件 | 角色/说明 |
|---|---|---|
| `/` | `index.py` | 四角色；示例概览/统计/入口卡片 |
| `/ui-kit` | `ui-kit.py` | 四角色；**raw HTML/class 组件目录**（展示可复制组件、表单控件、图标、分页等） |
| `/ui-form` | `ui-form.py` | 四角色；分层 UI 表单/图片/分页示例（预设 profile/password/user-add 接真实接口；自定义字段/inline/auth 演示） |
| `/kline` | `kline.py` | 四角色；本地 Lightweight Charts 示例（随机数据）；工具栏/指标/三面板全部组件化，JS 保留 `kl-*` id |
| `/showcase` → `/showcase/guide` → `/showcase/guide/{steps,routes,faq}` | `showcase/**` | 四角色；三级菜单示例：接入步骤、路由/文件/菜单对照表（含 `/404` 行）、12 项 FAQ |
| `/comm` → `/comm/{api,ws,sse,tcp,udp,mqtt,iot}` | `comm/**` | 四角色；通信测试台（见 `3） |
| `/admin` | `admin.py` | **仅 system/admin**；角色/页面矩阵与管理入口（developer/user 不可见，直接访问 403） |
| `/developer` | `developer.py` | **仅 developer/user**；可用示例与通信测试入口（system/admin 直接访问 403） |
| `/login`, `/logout` | `login.py`/`logout.py` | 公开；本地登录页（`auth=False`）；退出清会话回登录页 |
| `/account` | `account.py` | 四角色；本地账户页：我的资料（邮箱/手机号）/修改密码；进菜单（order 900） |
| `/404` 及未知页面 | `404.py` | 公开；共享壳 404（见 `4）；`/api/*`、`/static/*` 仍 JSON 404 |

## 3. 通信测试（50502~50506 + IoT 桥接）

- 服务端由 `h2code/server` 提供、`example.py` 启动：`ApiServer` 50502（JSON+SSE、CORS 开启）、`WsServer` 50503、`TcpServer` 50504、`UdpServer` 50505、`MqttServer` 50506（broker）；IoT 无端口，MQTT broker 桥接 `ctx.iot`。
- 测试页路由：`/comm/api`、`/comm/ws`、`/comm/sse`、`/comm/tcp`、`/comm/udp`、`/comm/mqtt`、`/comm/iot`（IoT 读 `ctx.iot`）。
- 页面在 `http/comm/**`：API/WS/SSE 由浏览器直连 50502/50503；TCP/UDP/MQTT 由 50501 后端调用 `example` 的客户端模拟（`tcp/`、`udp/`、`mqtt/`、`comm_*/`）代连；IoT 页读 `ctx.iot` 设备/主题/消息。
- 测试页都保留 `data-comm-page`、`data-*-port` 与 `data-comm-* / data-mqtt-* / data-iot-* / data-api-* / data-sse-* / data-ws-*` 契约；`comm.js` 驱动；页面用 `ui.form/ui.output/ui.log_view/ui.note/ui.check` 等分层组件。
- 安全边界：测试端口 0.0.0.0 且无认证（MQTT broker 无认证/TLS/持久会话），仅本机/可信局域网联调；API 测试不代理外部 URL，`/echo`、`/headers` 对 Cookie/Authorization 脱敏；MQTT 最小实现（QoS0、无 retained/QoS2/认证/TLS/持久会话）；IoT 为进程内 hub，重启清空。
- 端口可用 `H2CODE_EXAMPLE_HOST` / `H2CODE_EXAMPLE_PORT` 与 `H2CODE_EXAMPLE_{API,WS,TCP,UDP,MQTT}_PORT` 覆盖（测试用 `127.0.0.1` + 0）。

## 3.1 依赖（2026-12-22，系统 Python + install.py）

- example **无第三方 pip 依赖**（纯标准库 + 本地 vendor 前端资产）；`project/example/requirements.txt` 为注释声明文件，根 `requirements.txt` 也会引用。
- 安装：`python3 install.py example` 只装核心 `requirements-core.txt` + 本文件；全项目机器 `python3 install.py`。不要求 `.venv`；依赖规则见 [README.md §0.1](README.md)。
## 4. 登录、账户、404 与复用

- **本地登录/SSO**：`settings.ui.local_auth = true` → `/login`、`/logout`、`/account` 在 example 本地；登录/会话 API 委托 `sys/admin/service`，账号/会话与 sys 共用；同一主机（Cookie 按主机名、不区分端口）一次登录两边通；不同主机不共享，需各自登录。
- **账户**：`/account` 用 `ui.card(body=ui.kv(...), form=ui.form("profile"/"password", ...))`；改资料/改密调 sys 共享 API；用户管理在 sys。
- **404（`http/404.py`）**：核心自动发现 `http/404.py`；未知页面 GET/HEAD 返回 **HTML 404 + 共享壳**（`H2-7004`、`result-danger`），未登录主按钮「去登录」（`next=/`），已登录主按钮「返回示例首页」+「我的账户」，`/404` 直接访问同样渲染；`/api/*`、`/static/*`、非 GET/HEAD 仍 JSON 404。实现用 `sys/admin/{head,menu,tail}` + `ui.page_body/ui.stack/ui.page_header/ui.result/ui.button`，页面源码无布局 HTML。
- **复用资源**：共享 CSS/JS/图标从 sys 加载；example 本地 `static/` 放 K 线 vendor、`kline.css`、`math.js`、`pages/kline.js` 与示例图片；共享 Head 自动加载本地 `css/project.css`、`css/kline.css`，Tail 自动加载本地 `js/project.js`（存在才加载）；页面脚本用 `ui.script` 延迟引入。
- **测试**：`tests/unit/test_example.py`（绑定/资源/登录/退出/账户/三级菜单/角色页/404/SSO/本地资源）、`test_example_comm.py`（通信服务与页面/客户端/桥接）；全量 303 项（默认 302 passed + 1 skipped）。
- **开源归属与二次改动**：作者 Schear.kai <Schear.kai@gmail.com>，Apache-2.0（LICENSE / NOTICE / OPEN_SOURCE.md）。唯一第三方组件：**TradingView Lightweight Charts™ v4.2.2（Apache-2.0，Copyright (c) 2024 TradingView, Inc.）**，原样离线 vendored 于 project/example/http/static/vendor/lightweight-charts/（LICENSE + standalone production JS + README；SHA-256 记录在 README）；仅供 /kline 页面本地加载，无 CDN；**未二次修改**（非衍生）；上游 https://github.com/tradingview/lightweight-charts 。example 其余代码/K 线数据与指标/通信测试为原创；复用 sys 壳/账号/UI 为同仓库原创代码（Apache-2.0）。新增/修改第三方时同步 OPEN_SOURCE.md、NOTICE、vendor README 与根 NOTICE。
- **限制**：无用户管理（在 sys）；无 i18n；K 线为随机示例数据；404 以外的 500/错误仍 JSON；不同主机名 Cookie 不共享；通信测试仅本地/可信网络；角色精确匹配（`system` 不自动拥有 `admin` 页面）。

## 0.1.1 补记（2026-12-22）

- WS /push 客户端提前断开（读 1 帧即关闭）按正常断连处理，不再记 ERROR H2-7009，不污染错误计数。
- 全量 QA：页面/角色矩阵/SSO/静态资源/50502-50506 通信/MQTT-IoT 桥接/404 全部通过（详见 [TESTING.md](../h2code/TESTING.md)）。
