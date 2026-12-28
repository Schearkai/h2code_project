# 系统后台 sys / System Admin (project/sys)

> 范围：`project/sys/` 的当前实现（认证/角色、页面、文件管理、DataManager、KAI 加密、FRP、进程监控入口、API、安全与限制）。
> 项目创建/骨架/复用约定见 [README.md](README.md)；统一 UI 与样式见 [UI_GUIDE.md](UI_GUIDE.md)；FRP 细节见 [project/sys/frp/README.md](../../project/sys/frp/README.md)；示例项目见 [EXAMPLE.md](EXAMPLE.md)。
> 开源与二次改动声明见 [project/sys/OPEN_SOURCE.md](../../project/sys/OPEN_SOURCE.md)、[NOTICE](../../project/sys/NOTICE)、[LICENSE](../../project/sys/LICENSE)（作者 Schear.kai <Schear.kai@gmail.com>，Apache-2.0）。

## 1. 定位与运行

- `sys` 是系统后台（入口 `project/sys/sys.py` 的 `Sys`）：默认监听 **`0.0.0.0:5888`**（`H2CODE_ADMIN_HOST`/`H2CODE_ADMIN_PORT` 仅测试/临时覆盖，不写 `config.json`）；**仅 `system`/`admin` 可访问后台**，`developer`/`user` 登录后只有 403 无权限页。
- 首次运行自动创建内置系统管理员 **`admin / admin`**（`system`，`default_password=true`），无初始化表单；系统管理员最多 5 个（含内置 admin），仅 admin 可创建/删除 system 用户；已有 `auth.sqlite3` 保留原密码并迁移角色/邮箱/手机号。**对外/局域网使用前必须改强密码**（默认无 TLS、无登录限流）。
- 同时是**共享壳与账号中心**：`sys/admin/{head,menu,tail,page,frame,access,auth,service}` 提供页面壳、菜单/面包屑、登录/退出/账户、用户管理、会话与角色；其他项目（如 example）只写内容并复用这些模块，账号同主机 SSO。
- `sys` 与 `example` 页面均使用 [project/sys/admin/ui](../../project/sys/admin/ui/README.md) 分层 UI；菜单/面包屑由 `http/**` + `PAGE` 自动生成，没有手写 menu/head/tail 文件。

**模块调用硬性规定**：sys 的页面、服务、域模块、UI、鉴权/壳等应用模块全部经 `ctx.module` 加载（`load_module` / `load(..., singleton=True)`），**不直接 import 应用模块**；否则不会热加载。详见 [README.md](README.md) §3。

## 2. 角色、权限与用户管理

| 能力 | system | admin | developer / user |
|---|---|---|---|
| sys 首页 `/`、账户 `/account` | ✅ | ✅ | ❌ 403 |
| 文件管理 `/files`、DataManager `/datamanager`、FRP `/frp`、进程监控 `/processes`、KAI 加密 `/kai` | ✅ | ❌ 403 | ❌ 403 |
| 用户管理（添加/删除/重置密码） | 管理 admin/developer/user；仅内置 admin 可增删 system 用户；system 账号密码只能本人改 | 仅管理 developer/user | ❌ |
| 个人资料/改密 | ✅ | ✅ | sys 内 403；用 example 本地 `/account`（共享账号） |
| 访问 example（独立项目） | ✅ | ✅ | ✅（`/admin` 仅 system/admin；`/developer` 仅 developer/user） |

- 角色 `system/admin/developer/user`；`PAGE.roles` **精确匹配**（`system` 不自动继承 `admin`；需同时写 `["system","admin"]`）；缺省四角色，空数组/全非法按仅 `system`；父级无权则整棵子树隐藏/拒绝（祖先链交集）。
- system 账号：内置 `admin` 固定为 `system`，不可删除/降级/通过管理表单重置密码（只能本人改）；`system` 最多 5 个（含 admin），仅内置 `admin` 可创建/删除其它 system 账号；其它 system 与 `admin` 等同权限但不能删除内置 `admin`；`admin` 角色仅管理 developer/user；不能删自己；删除/重置会撤销目标用户所有会话；密码哈希永不返回。
- 未登录访问受保护页面 → 302 登录（安全 `next`）；无权 → 壳内 403（`H2-7108`，显示所需角色/当前角色/返回可用页面或切换账号）；`/index` 等别名先归一页面 key 再鉴权，不能绕过。
- 服务端强制：所有 `/api/users/*`、`/api/files/*`、`/api/datamanager/*`、`/api/frp/*`、`/api/processes/*`、`/api/kai/*` 在服务端校验角色/登录，前端隐藏仅体验。

## 3. 页面与结构

`http/` 为标准 5 页 + 2 目录：`404`（当前为 `404.kai`；KAI 可加密骨架文件，运行经 ctx.module 解析）、`login.py`、`logout.py`、`account.py`、`index.py` + `api/`、`static/`（另有 `files.py`、`frp.py`、`datamanager.py`、`processes.py`、`kai.py` 业务页）。

| 路由 | 文件/模块 | 权限 | 说明 |
|---|---|---|---|
| `/` | `http/index.py` | system/admin | 运行概览、项目表（状态/PID/累计重启/服务器/最近错误条数，可排序）、最近错误/日志（位置列 + 可展开完整堆栈）、单项目/全部 Reload、快捷入口、**系统控制**（运行期 Debug 开关；系统级开机守护注册/卸载） |
| `/account` | `http/account.py` | system/admin | 我的资料（邮箱/手机号）、修改密码；system/admin 另见添加/重置/删除用户与用户列表 |
| `/files` | `http/files.py` | system | root 内文件/目录浏览（含隐藏项）、Monokai 编辑器打开/编辑/保存、新建/重命名/删除（递归删目录）、只读二进制/大文件 |
| `/kai` | `http/kai.py` | system | KAI 加密：设置 KAI 口令（`data["sys","kai","pass"]`，≥4 字符）、懒加载文件树批量勾选任意格式加密/解密（`.py` → 同名 `.kai`，其它 → `name.kai`；加密删除原文件并记录）、已加密记录勾选一键解密；页面按 200/批提交（单请求 ≤500）；记录在 `data["sys","kai","encrypted"]` |
| `/datamanager` | `http/datamanager.py` | system | 项目/data 库/temp 浏览；kv JSON、`sys/log` 行编辑、temp 编辑；分页/筛选（统一 `.pagination`） |
| `/frp` | `http/frp.py` | system | FRP 客户端配置/状态/日志/启停/重载、HTTP/HTTPS/TCP/UDP 代理（细节见 FRP README） |
| `/processes` | `http/processes.py` | system | **进程监控/进程树（可管理）**：`init 管理器`（根/主进程）→ 项目 worker（各项目）+ init 辅助子进程 → worker 的 OS 后代递归展开（子进程/孙进程/曾孙/玄孙…，≤8 层/上限 128；Linux `/proc`、macOS libproc、Windows psutil）；每行显示 PID/状态/线程/内存/运行时长/累计重启/崩溃/最近错误；左侧箭头展开/折叠；「线程」看线程详情（当前 worker 有 Python 栈；其他进程/子进程仅 OS 线程）；**管理动作**：项目 worker「重启/停止/启动」（sys 不可停止自身），项目子进程「结束」（含其后代；init 管理器/辅助进程/主 worker 不可结束），均在服务端校验 system + 同源 JSON + 目标属于当前进程树；线程栈展开与滚动位置、树折叠状态、选中节点在 3s 自动刷新后保留；API `/api/processes`（含 `tree`/`children`）、`/api/processes/threads?pid=`、`POST /api/processes/action` |
| `/login`, `/logout` | `login.py`/`logout.py` | 公开 | `menu:false`；`page.render(..., auth=False)`；已登录访问登录页按安全 next/角色落地跳转；退出清会话回登录页 |
| `/404` | `http/404`（当前 `404.kai`；经 ctx.module） | 公开 | 共享壳结果页（H2-7004）；未登录“去登录”，已登录“返回可用页面/我的账户”，无可用页“切换账号”；`/api/*`、`/static/*` 仍 JSON 404 |
| `/api/**` | `http/api/**` | 按端点 | JSON API（见 `5）；`/api/state/login/logout` 公开，其余需登录/角色 |

- 结构：`sys.py`（入口：管理监听 + 启停 FRP）；`frp.py` + `frp/`（FRP 客户端）；`admin/`（`auth` 账号/会话、`service` API 逻辑、`pages`/`frame`/`access` 页面扫描/菜单/共享地址/鉴权、`head/menu/tail/page` 共享壳、`files`/`datamanager`/`processes`/`kai` 服务、`ui/` 统一组件库）；`http/`（页面 + API + `static/{css,js,icons,images,vendor}`）；`data/`（SQLite：auth/frp/log/kai 等）。
- 页面写法：`PAGE` + `_content` + `handler` 调 `sys/admin/page.render`；页面内容用分层 UI（`ui.stack/ui.card/ui.form/ui.table/ui.modal/ui.result` 等），业务页源码无布局 HTML；`ui-kit` 组件目录在 example。
- 共享壳布局与侧边栏：桌面端（>900px）为「左全高侧栏 + 右顶栏/内容」grid——侧栏从页面顶部到底部，顶部品牌行是 H2 +「H2Code 系统后台」+ 其后的收起按钮 `<`（`data-sidebar-collapse`；**无独立「导航」行**）；顶栏移到侧栏右侧（只覆盖内容区，放面包屑/主题/账户/退出；登录后桌面端顶栏不再显示品牌）；收起为 68px 图标栏、**隐藏侧栏的 `<` 按钮（仅保留 H2 品牌图标）**、顶栏左侧出现唯一展开按钮 `>`（`data-sidebar-expand`，不再有第二个展开按钮）；状态写入 `localStorage["h2.sidebar.collapsed"]`，由 `static/js/sidebar.js` 在首屏前恢复、`ui.js` 同步 `aria-expanded/aria-label/title`。移动端（≤900px）保持原样：顶栏品牌 + `data-sidebar-toggle` 抽屉（顶部「导航」+关闭），无收起/展开按钮，不受桌面收起状态影响；未登录页全宽无侧栏。收起时隐藏菜单文字/子菜单/侧栏底部（顶部主题选择仍可用），导航链接保留 `title` 作为图标提示。
- 404/403/登录页：`head/menu/tail` 统一生成壳；未登录不渲染侧栏/面包屑；404 用 4 文件之外的 `404` 模块（.py/.pyc/.kai，经 `ctx.module`；标准骨架要求）。

## 4. 认证、会话与账户

- 密码：标准库 `hashlib.scrypt` 加盐 + `hmac.compare_digest`；新密码/重置密码 ≥8 位（`H2-7104`）；默认初始化密码 `admin` 为特例；改密/重置后 `default_password=false`。
- 会话：`secrets.token_urlsafe(32)` 存 Manager temp `["sys","sessions",token]`，30 天滑动有效期（每次页面/API 校验成功续到 now+30 天；连续 30 天无操作才失效）；Cookie `h2sid`：`HttpOnly`、`SameSite=Lax`、`Path=/`、`Max-Age=2592000`（浏览器 Cookie 保留上限 400 天，仅负责持久保存，真正有效期由服务端滑动控制；当前明文 HTTP，无 `Secure`）；init/runtime 重启全部会话失效（项目 worker reload 不清会话，会话在共享 Manager temp）。
- **401 自动回登录**：共享 `static/js/auth-guard.js`（sys/example 经共享壳）在页面脚本前加载；任意 `/api/*` 返回 401（`/api/login|logout|state|setup` 除外）即 `location.replace("/login?next=...")` 离开陈旧页面，不再持续轮询；登录页密码错 401 不跳转、不循环。
- **错误日志明细**：HTTP 错误日志含 `method/path/query/status/client/server/project/duration_ms/reason/error_type/error_message/cause_type/cause_message`，5xx 附 `traceback`（截断 8000 字符），并带 UA/Referer 与 handler context；敏感字段/值脱敏；重复 401 按 `method+path` 60 秒去重，下一条记录 `suppressed` 次数。
- API：未登录 401 `H2-7102`（context 带 `reason`）；过期会话 401 `H2-7105` 并清 Cookie；`/api/account/password` 验证旧密码→更新哈希→撤销其他会话→轮换当前会话；`/api/logout` 幂等。`/api/setup` 仅兼容保留，恒 409 `H2-7103`。
- 个人资料：本人可改邮箱/手机号（选填，`POST /api/account/profile`）；用户名/权限不可自改。
- 用户管理：`/account` 仅 system/admin 显示；`/api/users/*` 按 `2 矩阵强制；错误码项目级：`H2-7108` 403、`H2-7109` 已存在、`H2-7110` 不存在、`H2-7101` 认证失败、`H2-7104` 密码策略。

## 5. API 速查（全部 JSON）

- 公开/认证：`GET /api/state`；`POST /api/login {username,password,next?}` → Cookie + `{ok,user,role,profile,redirect}`；`POST /api/logout`；`POST /api/setup`（409）。
- 需登录：`GET /api/me`；`POST /api/account/profile`；`POST /api/account/password`。
- system/admin：`GET /api/overview`；`GET /api/projects`；`POST /api/projects/reload {project?}`；`GET /api/logs?limit=&level=&project=`；`GET /api/errors`；`/api/users/{index,add,delete,password}`（规则按角色矩阵）。
- 系统控制（system/admin；POST 走同源 JSON 守卫）：`GET /api/system/control` 返回 `{debug, service}`，service 含 platform/method/supported/installed/enabled/active/needs_admin/service/path/detail；`POST` 的 action 为 `set_debug`（enabled 必须 bool，直接改 `temp["sys","debug"]`，即时生效/重启恢复）、`install_service`、`uninstall_service`（只写/删系统自启配置，不启动/停止当前 init；macOS 非 root 经 osascript 弹管理员授权；Linux 需 root 且 systemd 以 PID 1 运行（WSL1 不支持）；Windows 需管理员并以 SYSTEM 计划任务运行）。实现：`sys/admin/autostart.py`；不支持原因在 `detail`。
- 仅 system：`/api/files/{list,read,save,create,rename,delete}`；`/api/datamanager/{overview,db,kv,temp,mutate}`；`/api/kai/{pass,encrypt,decrypt}`（口令至少 4 字符；`encrypt/decrypt` 请求 `{paths:[...]}`，单请求 ≤500、逐文件结果；仍有加密记录时 `pass` 拒绝改口令 409）；`/api/frp/{config,status,logs,server,start,stop,reload,proxy/save,proxy/delete}`；`/api/processes`（进程概览：`processes` 运行中 h2code 进程、`children` 非主表 OS 后代、`tree` 完整进程树（含已停止项目节点，`key`/`depth`/`parent_pid`/`subtree`）、`summary.childCount/childrenSource/treeCount`、`capabilities.childProcesses`）与 `/api/processes/threads?pid=<pid>`（线程快照；只允许当前/运行状态中的 h2code 进程及其子进程；子进程仅 OS 线程）。
- 进程管理：`POST /api/processes/action`（仅 system + 同源 JSON 守卫）——`{"action":"restart","project":"<id>"}`（委托项目重载；sys 自重载）、`{"action":"stop"|"start","project":"<id>"}`（经 init 控制；sys 不可从自身监控停止；start 可显式启动 enabled=false 的项目，不修改 config.json，手动停止/runtime 重启后恢复禁用）、`{"action":"kill","pid":<pid>}`（仅项目 worker 的后代；连同其后代按最深优先 SIGTERM→必要时 SIGKILL；拒绝 init 管理器/辅助进程/主 worker）。成功/失败返回 JSON；破坏性动作写 WARNING 日志（actor/pid/project/信号）。
- 进程树口径（2026-12-22 更新）：`tree` 以 init 管理器为根（`depth=1`）；其子节点为项目 worker（`depth=2`，按项目排序）与 init 辅助子进程（multiprocessing resource_tracker/spawn 等，`project=null`，标记「init 辅助」）；worker 的 OS 后代递归展开（`depth=3` 子进程、`4` 孙进程、`5` 曾孙、`6+` 玄孙/后代；≤8 层、最多 128 个）；已停止/失败的项目以无 PID 节点挂在 init 下（`key="project:<id>"`，`stopped=true`），可在页面「启动」。macOS 用 libproc `proc_listchildpids` + `KERN_PROCARGS2` 命令行，Linux 读 `/proc/*/stat`/`cmdline`；Windows 用可选 `psutil`（`childrenSource="windows-psutil"`，命令行为 `cmdline()`，内存/线程/OS 线程同源；未安装 psutil 时降级 `unavailable`，仅项目停止/启动/重启可用）。Windows 结束子进程走 psutil `terminate→kill`（无 POSIX 信号）。`children` 保留为「非主表后代」扁平列表，`processes` 仅运行中 h2code 进程；主表每行 `children` 为直接子进程数。子进程可查看 OS 线程，不读取 Python 栈；僵尸子进程（Linux Z / macOS taskinfo 返回 0）按已退出处理，不会残留。树折叠、线程栈展开/滚动、选中节点存于前端内存，3s 自动刷新后保留；整页刷新/重新进入会重置。
- 进程模型与并发（2026-12-22 说明，回答“server 是否挂在线程里/能否开进程”）：`init.py` 是主进程（init 管理器），每个项目由它拉起**一个 worker 进程**；worker 内的 HTTP/API/WS/TCP/UDP/MQTT 服务器与业务 handler 运行在该 worker 的 **asyncio 事件循环/线程**中，**不是每个 server 一个 OS 进程**；项目 worker 在运行外部命令、子任务、multiprocessing 辅助等时会再拉起子进程，这些就是进程树里的子/孙/玄孙。并发特性：单 worker 内共享 Python GIL 与事件循环，常规 I/O/短请求可并发；CPU 重活（大页面渲染、复杂 JSON、同步阻塞 handler）会占住该 worker，表现为同项目其它请求变慢；项目间已由独立 worker 进程隔离，一个项目卡顿不影响其它项目。实测（200 请求/20 并发，本机）：sys `/login` 45 rps（p50 343ms，p95 1.14s）、example `/login` 39 rps（p95 536ms）——sys/example 登录页服务端渲染较重，高并发下会明显排队；普通单用户访问无感。**是否把 server 拆成独立进程**：技术上可做（每 server/每项目多进程），但会影响：`ctx.data`/`ctx.temp` 共享（Manager IPC 与会话）、SQLite/文件并发、端口绑定与 SO_REUSEPORT、热加载语义、日志/错误归属、进程树/信号生命周期、插件与 DSH 运行时状态、内存占用；属于架构级改动，当前未实施。建议先明确目标并发量并压测，再评估“多 worker/独立 server 进程”方案；当前树/管理已能观察和干预这些进程。
- 统计口径（2026-12-22 修正）：`/api/overview`、`/api/projects` 的项目条目含 `restarts`（累计重启，sys 观测）、`errors`（最近 100 条 ERROR/CRITICAL 中该项目条数）、`last_error`（`{code,message,ts,level}` 或 null）；`/api/processes` 的进程条目含 `restarts`、`crashes`、`errors`、`last_error`（init 管理器 errors 为 init 项目错误数；已移除历史项目如 demo 不出现在进程行）。`/api/overview` 的 `counts.errors` 为全局最近错误数（含 init/历史项目）。
- 累计重启由 `sys/admin/observability.py` 只读观测 `run/status.json` 并持久化在 `project/sys/data/restart_observer.sqlite3`：按 worker `(pid, started_at)` 变化与 runtime 身份（`instance_id/started_at`）变化累计；跨 sys worker 热重载与 runtime 重启保留；首次观测当前 runtime 启动后已重启过的项目记 1；之后每次重载/崩溃重启/整体重启 +1。`crashes` 为 supervisor 连续崩溃计数；`run/status.json` 与 `init.py status` 的 `restarts` 仍是 supervisor 原生崩溃重启计数（reload/启动时清零），与页面/API 的“累计重启”口径不同；若同一 runtime 内多次重启而中间没有任何页面/进程监控访问，观测计数可能少计（进程监控 3s 轮询、重载后页面刷新可捕获）。
- 最近错误按项目计数仅覆盖最近 100 条 ERROR/CRITICAL（与 `/api/errors` 同窗口）；项目行只统计当前项目，全局 `counts.errors` 还包含 init 与已移除历史项目。首页表格 `.cell-wrap` 已允许换行，避免服务器/错误列被挤出可视区。
- 文件/DataManager 写接口：JSON + 同源 `Origin`/`Sec-Fetch-Site` 守卫；路径校验（root 约束、Windows 保留名/非法字符）；错误码 `H2-7111`（404）、`H2-7112`（409）；FRP `H2-7113..`（见 FRP README）。
- 文件管理限制：检查-使用式路径校验（同 root 写权限并发攻击者不设防）；tree 按需加载/单目录 ≤2000；二进制/非 UTF-8/>256KiB 只读；可编辑 root 内任意可写文件（含核心/config/data），无审计/回滚；编辑核心/入口/config 不自动 reload。
- KAI 加密限制：仅 system；口令明文存于 sys SQLite（文件权限 0600、目录 0700）；实际密钥 = 口令 + 本机唯一 ID，迁移电脑/丢口令后 `.kai` 不可恢复，迁移前须先一键解密；加密会删除原文件（失败尽量回滚）；拒绝 `.kai`、符号链接、root 外路径与已记录文件；已有加密记录时禁止改口令（需先全部解密）；路径/记录校验为检查-使用式（并发 TOCTOU 未消除）；未实现 `.key`/master.key/keyring、签名/审计、密钥轮换/批量重加密；`.kai` 模块由 worker 的 ModuleLoader 按密文指纹自动解密热加载，已缓存模块不因改口令重新解密；自定义 404 经 ctx.module 支持 .py/.pyc/.kai，页面菜单扫描目前仍只解析 .py 的 PAGE 元数据。
- DataManager 限制：无裸 SQL/schema/DB 备份；kv/temp 最后写入生效；编辑日志/改 temp 立即影响运行（含会话/日志环/debug），无撤销；`auth` 可改错导致无法登录；其他表只读。
- 进程监控：读取接口只读、仅 system（管理动作仅 `POST /api/processes/action`，system + 同源 JSON）；进程来自 `run/status.json` + 当前进程，不扫描无关 OS 进程；只允许当前/运行状态中的 h2code PID（其它 PID 400/404）；不读环境变量、不执行外部命令。当前 sys worker 的 Python 线程名/状态/栈来自 `threading` + `sys._current_frames`；其他项目 worker 无法读取 Python 栈，只显示 OS 线程与运行信息；Python 状态由栈顶推断，OS 状态来自系统。OS 能力：Linux `/proc`、macOS libproc（ctypes）、Windows psutil（`psutil==7.2.2`，可选；未装时 Windows 仅当前进程 Python 线程、其他进程 `available=false` 并说明；`osDetail` 对应 `linux-proc`/`darwin-libproc`/`windows-psutil`/`none`）。线程最多 256、栈最多 12 帧、文本截断；内存/线程数/启动时间为快照值，非持续采样。Windows 进程监控 2026-12-22 审计新增：psutil 补 OS 进程/线程/内存、后代树与结束；Linux/macOS 保持原生实现。
- FRP：**纯客户端**（远端 frps 自行部署，本机不部署/不依赖 frps/frpc）；classic V1（`FRP_CLIENT_VERSION=0.52.0` 是握手兼容号）；历史兼容记录 0.41.0–0.72.1；当前测试只输入远端地址（不提供本地 frps 夹具）；当前无需升级（v2 未实现）；TLS 默认只加密不校验证书（同官方 frpc），可选 `tlsVerify`/`tlsCa` 校验；配置存 `data["sys","frp"]`；保存自动应用、随 sys 启动；支持启停/重载/状态/日志；连接/隧道类错误持续退避重试（不永久停止，`circuitOpen` 仅降级标记），仅认证/配置/握手协议错误终态；**热加载**：改 `sys/frp.py` 后新服务实例继承现有 runner（status/stop/start 不丢失；已测），运行中线程的协议代码需保存/重载/重启或 `init.py reload sys` 才切换；限制与升级评估见 [project/sys/frp/README.md](../../project/sys/frp/README.md)。

## 6. 安全与限制（摘要）

- **仅可信网络**：默认监听 `0.0.0.0`、无 TLS/HTTPS、无 `Secure` Cookie、无登录限流/锁定/验证码、无审计表（仅常规日志）；默认密码仅提示不强制改；对外暴露前必须改强密码、开防火墙（或 `H2CODE_ADMIN_HOST=127.0.0.1`）、加反向代理 TLS。
- 无独立 CSRF token：新文件/DataManager/FRP 写接口有 JSON + 同源 Origin/Sec-Fetch-Site 守卫；历史 POST 仍依赖 SameSite=Lax + JSON；GET 只读。
- 角色精确匹配；`system/admin/developer/user` 命名与权限如上；developer/user 在 sys 仅 403（无账户页/用户管理），资料/改密使用 example 本地 `/account`。
- 会话/日志：单实例内存会话（重启失效、无多设备管理）；日志无分页游标/时间范围/导出、SQLite 不自动轮转；overview 错误计数为最近 100 条内。
- 系统级开机守护（首页「系统控制」）：只注册/取消 OS 自启配置，不启动或停止当前 init；macOS 非 root 经 osascript 授权，Linux 需实际以 PID 1 运行的 systemd（WSL1 不支持），Windows 需管理员且计划任务以 SYSTEM 运行；守护进程以系统身份启动，浏览器/桌面控制等依赖已登录桌面会话的能力可能受限，应与核心 runtime 可用性分开验证。
- 文件/DataManager/FRP/进程监控/KAI 加密的详细限制各自见 §5 与 FRP README；进程监控跨平台差异见 [CROSS_PLATFORM.md](../h2code/CROSS_PLATFORM.md)。
- 其他：无 i18n、无 WebSocket/SSE 实时推送；K 线为示例数据；500 等非 404 错误仍统一 JSON；严格 CSP 未做；静态资源 ETag+no-cache、无压缩/打包/指纹。

## 7. 开源归属与二次改动（摘要）

- 作者/版权：Schear.kai <Schear.kai@gmail.com>；许可 Apache-2.0（project/sys/LICENSE）；完整声明与清单见 [project/sys/OPEN_SOURCE.md](../../project/sys/OPEN_SOURCE.md)、[project/sys/NOTICE](../../project/sys/NOTICE)、根 [NOTICE](../../NOTICE)。除下列内容外，sys 全部代码/资源原创。
- **包含 GitHub 开源二次改动：CodeMirror 5.65.16（MIT）** — project/sys/http/static/vendor/codemirror/。上游 https://github.com/codemirror/codemirror5/tree/5.65.16 ；18 个上游 JS/CSS 与 cdnjs SRI 匹配、未改写；**本地新增** mode/json/json.min.js 兼容垫片（非上游内容，供 /files、/datamanager 与 editor.js 使用 mode json）；vendor 目录含 LICENSE/README，许可副本 project/sys/THIRD_PARTY_LICENSES/CodeMirror-MIT.txt。升级/改写须同步项目内副本并更新 OPEN_SOURCE/NOTICE/root NOTICE。
- **仅协议参考、非代码衍生：FRP** — project/sys/frp 为项目自有纯 Python 实现，参考 fatedier/frp（https://github.com/fatedier/frp ，Apache-2.0，Copyright fatedier and contributors）的 classic V1 协议；未复制/内嵌上游 Go 源码或 frpc 二进制；若未来导入上游源码/二进制必须补 Apache-2.0 LICENSE/NOTICE 与文件头说明（详见 project/sys/frp/README.md §0）。
- **不属于 sys**：Lightweight Charts 已随 example 迁至 project/example/http/static/vendor/lightweight-charts/（Apache-2.0；归属见 project/example/OPEN_SOURCE.md 与根 NOTICE；根 NOTICE 的旧 sys 路径已修正）。
- 运行期依赖（不随仓库分发）：本机 FRP 无上游二进制。新增第三方/二次改动按 docs/project/README.md §0 登记并更新 tests/unit/test_docs.py。

## 7.1 依赖（2026-12-22，系统 Python + install.py）

- 核心 `cryptography` 由 `requirements-core.txt` 安装；sys 自己的第三方依赖只写 `project/sys/requirements.txt`：`psutil==7.2.2; sys_platform == "win32"`（仅 Windows 进程监控需要；macOS/Linux 用原生 libproc//proc，不装 psutil；未装时 Windows 自动降级）。
- 安装：`python3 install.py sys`（只装核心 + sys；Windows `py -3.14 install.py sys`）；全项目机器 `python3 install.py`；测试工具加 `--dev`。不要求 `.venv`；`init.py` 不再自动切 venv。
- **依赖维护规则**：项目内如果含有依赖库，必须更新项目 `requirements.txt`、NOTICE/OPEN_SOURCE/THIRD_PARTY_LICENSES 与测试；根 `requirements.txt` 只聚合官方核心 + example + sys，其他项目由 `install.py` 扫描安装；无第三方依赖也保留注释声明文件。详见 [README.md §0.1](README.md)；`test_docs` 强制每个项目有 requirements.txt，并校验官方聚合范围。

## 8. 测试与后续

- 测试：`tests/unit/test_sys.py`（入口/配置/启停/概览）、`test_sys_rbac.py`（角色/账户/用户管理/403/404）、`test_sys_tools.py`（文件/DataManager/进程监控页面与 API）、`test_sys_kai.py`（`/kai` 页面/API、口令、任意格式加密/解密、记录、worker 加载 `.kai` 项目入口、加密 404.kai 自定义 404）、`test_sys_frp.py`（FRP 页面/API/配置/假运行时/`frp.py` 热加载继承 runner）、`test_sys_ui.py`（页面扫描/菜单/PAGE.roles/静态资源/无内联/零布局 HTML 门禁；含 processes 页面/JS/CSS）、`test_frp_runtime.py`（yamux/TLS 上下文/重连自愈/TLS 错误分类回归 + 可选远端地址登录测试：`H2CODE_FRPS_TEST_ADDR`/`H2CODE_FRPS_TEST_TOKEN`；无本地 frps 夹具）；全量 404 项（默认 402 passed + 2 skipped；skip 为条件用例；历史基线 303 项 → 308 项 → 310 项 → 314 项；设置 `H2CODE_FRPS_TEST_ADDR`/`H2CODE_FRPS_TEST_TOKEN` 后可启用远端 FRP 用例）。
- 后续边界：当前系统后台已覆盖登录/账户/用户管理/首页/文件/DataManager/FRP/KAI 加密/进程监控/404；进程监控暂不做 CPU 采样/历史趋势/线程栈导出/信号/强制结束进程；未做审计、登录限流、多用户分页/搜索、TLS/CSRF token、日志导出、文件上传/搜索/回收站等；需要时在现有模块上扩展并同步文档/测试，不新增 `docs/project` 文档。
