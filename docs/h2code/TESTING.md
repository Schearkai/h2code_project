# 测试与验证 / Testing and Verification

当前版本：**h2code 0.5.0**。

范围：单元/集成/端到端测试、文档与格式审计、QA 记录、wheel 验证与发布前检查。测试文件在 `tests/unit/`。

## 命令

```bash
# 先装依赖（系统 Python 3.14.x；仅 3.14，3.15+ 暂不支持；核心+当前存在的项目+测试工具；无需 .venv）
cd <repo>
python3 install.py --dev
# POSIX（macOS/Linux）
python3 -m pytest tests/unit -q                   # 全量（约 100s）
python3 -m pytest tests/unit/test_runtime.py -q
ruff check h2code init.py install.py tests project/example project/sys
ruff format --check h2code init.py install.py tests project/example project/sys
```

```powershell
# Windows（PowerShell；cmd 同理）
cd <repo>
py -3.14 install.py --dev
py -3.14 -m pytest tests/unit -q
py -3.14 -m pytest tests/unit/test_runtime.py -q
ruff check h2code init.py install.py tests project/example project/sys
ruff format --check h2code init.py install.py tests project/example project/sys
```

- **Python 版本**：仅支持 **3.14.x**；Windows 用 `py -3.14`。3.15+ 暂不支持，`install.py` 会提前拒绝并提示安装 3.14；详见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)。
- 跨平台测试适配：进程清理统一用 `tests/unit/procutil.py`（POSIX 进程组 / Windows `taskkill`）；FRP 权限位断言仅 POSIX 检查（`os.name != "nt"`）；symlink 断言在无法创建链接时跳过；`test_frp_runtime.py` 的远端地址测试仅在显式设置 `H2CODE_FRPS_TEST_ADDR`（+ `H2CODE_FRPS_TEST_TOKEN`）时连接该远端地址运行，否则 skip；仓库不提供本地 frps 测试/夹具；`node` 缺失时 JS 数学测试 skip；`ruff` 缺失时可跳过 lint。详见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md) §6。

- docs/project 固定 4 份（README/SYS/EXAMPLE/UI_GUIDE），FRP 文档归位 project/sys/frp/README.md；example 已提供共享壳 404（http/404.py）；两份核心项目均具备 5 文件 + api/static。
- 当前：**405 项**（默认 403 passed + 2 skipped；skip 为条件用例（远端 FRPS 地址等）。含文档/格式一致性、旧版日志/debug 语义、sys 页面框架/共享登录、example 本地登录/UI 组件/表单示例（`/ui-form`）/图片/分页/K 线/三级菜单与 JS 数学、example 通信测试（API+SSE/WS/TCP/UDP/MQTT/IoT 桥接）、MQTT broker/CORS、默认 admin/角色权限/用户管理/PAGE.roles、developer/user 在 sys 仅 403、URL `/index` 别名防绕过、可选 `<root>/404` 模块（.py/.pyc/.kai）自定义 404、文件管理 root 路径安全/CRUD 与 DataManager data/temp 在线编辑、FRP 配置/假运行时全链路/真实 frps 0.41.0/0.52.0/0.62.0/0.67.0/0.72.1 可选 TCP/HTTP/HTTPS/UDP 集成）；ruff 无告警；`h2code/`、`init.py`、`project/` 行宽 ≤100；格式审计由 `tests/unit/test_docs.py::test_source_style` 强制（Author/Email、模块 docstring、行宽、无局部 import）。
- 集成测试用临时 root（`tmp_path` + `H2CODE_ROOT`），不会污染仓库 `project/` 数据；真实 example/sys 测试会真实启动 init/worker/端口（sys 用 `H2CODE_ADMIN_HOST=127.0.0.1` + `H2CODE_ADMIN_PORT=0`；example 用 `H2CODE_EXAMPLE_HOST=127.0.0.1` + `H2CODE_EXAMPLE_PORT=0` 使用空闲端口；不再改 config）。

## 测试分布（按关注点）

| 文件 | 覆盖 |
|---|---|
| `test_error.py` | H2Error/错误码/脱敏/handle/info、HTTP 状态映射 |
| `test_data.py` | SQLite 路径/整库/字段/默认值/不建库/错误/跨项目/持久化/data-temp-root-main_state-save |
| `test_temp.py` / `test_shared.py` / `test_log.py` | temp API、跨进程共享 data+temp、日志控制台/temp 环形缓存/裁剪、SQLite 按 debug 落库、脱敏/JSON-safe |
| `test_lock.py` | OS 文件锁单实例/陈旧锁/释放/active |
| `test_process.py` | 崩溃上限（第 5 次 FAILED）、父进程监听忽略 stdin EOF、聚合状态无变化跳写/5s 心跳/强制写 |
| `test_module.py` | ref 优先级/无降级/指纹/旧引用/并发 singleton/错误、.pyc/.kai、**目录包** `__init__.py` + 包内相对导入 + 子模块热重载 |
| `test_kai.py` | 文本/二进制/文件加解密、错密钥/篡改、sys 口令 + 本机 ID、DataKeyProvider、.kai 加载与热加载 |
| `test_log.py` | 三路日志（控制台/temp/SQLite）、脱敏、Windows GBK 降级、错误明细（类型/消息/cause/traceback）与敏感值擦除 |
| `test_thread.py` / `test_context.py` / `test_project_config.py` | 线程、ctx、配置校验/发现 |
| `test_init.py` / `test_runtime.py` / `test_reload.py` | 真实 init 启停/状态、跨项目 temp、崩溃重启、启动失败、父进程死亡、main_state 退出保存、init debug 开关（CLI/env/ctx.debug/console 全量/temp 全量/SQLite 过滤）、新项目自动激活、watcher 重载/不拉起手动 stop、reload all 报错 |
| `test_http_server.py` / `test_runtime_http.py` | HTTP/API/WS/SSE/静态/热加载/活动连接停止/live SSE on_stop/错误映射/可选 CORS（默认关闭无 ACAO；开启后普通/错误/SSE 响应带 ACAO、OPTIONS 预检反射请求头）；`test_http_server.py::test_custom_404_page_contract` 覆盖可选 `<root>/404` 模块（HTML 404 强制状态、no-store、HEAD、/static 与 API/非 GET 保持 JSON、坏 handler 回退 JSON）；`test_sys_kai.py` 覆盖加密 `404.kai` 经 ctx.module 解析/加载 |
| `test_protocols.py` | TCP/STCP(TLS1.3)/UDP/WS 基础、活动连接停止、MQTT **broker**（发布/订阅/通配/重复 client/空 id/畸形包/连接上限/停止/校验/端口冲突、ctx.iot 设备与消息桥接）、IoT hub |
| `test_sys.py` | sys 入口/admin 配置、scrypt 会话、真 init HTTP 端到端（setup/login/reload/logs/errors/password/logout）；HTML 断言为新页面壳/登录跳转 |
| `test_sys_ui.py` | 页面 PAGE 扫描（含 processes 页面/JS/CSS 静态资源）/`index.py` 目录/`sub` 三级菜单/隐藏与坏元数据/热重扫、sys_base/next、UI 转义/内联图标、共享 access、静态离线与无内联门禁（含迁移页无手写 `<form>`、无内联 `style=` 正则）、CodeMirror 5 + Monokai 资源/许可检查、sys JS 语法 |
| `test_example.py` | example 默认绑定（0.0.0.0:50501 + 50502~50506/env 覆盖）、5 文件 + api/static 骨架、搬走的 UI 组件/K 线/三级菜单资源与 JS 数学门禁、真实 init 本地登录/退出/账户（`ui.form` 预设）、三级菜单与别名、角色页菜单/403 互斥、`/ui-form` 表单示例、共享壳 404（未登录去登录/已登录首页+账户/角色/API 与静态 JSON/方法/`/404` 直达）、IoT 测试服务重载替换旧 ctx.iot 订阅、sys 移除页 404、developer/user 在 example 正常而 sys 仅 403、SSO |
| `test_ui_package.py` | `sys/admin/ui` 目录包模块/导出、预设与自定义字段、弹窗/comm 扩展键（before/body_class/actions_class/submit_last、wrapper/label/hint/error attrs、bare/check_class、custom raw）、image/avatar/pagination、真实 UI 包热加载（typography/base/cards/forms/layout/icons 子模块与新增 SVG 图标）、分层组件（SafeHtml、stack/row/grid/actions、card 内容+表单槽、modal、auth_frame、result/empty、typography/kv、page_body） |
| `test_example_comm.py` | 真实 init：50502 API+SSE（CORS/预检/错误/脱敏/SSE 事件）、50503 WS（/echo、/push）、50504 TCP/50505 UDP（example 客户端 API）、50506 MQTT broker（example 客户端回显/发布）、MQTT→ctx.iot 桥接与设备、IoT 注册/发布/注销、`/comm/**` 页面与实际端口 data、未登录 401 |
| `test_sys_tools.py` | 真实 init：`/files`、`/datamanager` 与 `/processes` 的 system-only 页面/API 权限（admin/developer 403；进程监控当前进程 Python 线程/栈与 OS 线程、其他进程仅 OS 线程、非法/未知 pid 400/404）、隐藏项、root 边界/穿越拒绝、外部 symlink 不可读/删除只删链接、文本编辑/sha 冲突/二进制/超限、新建/重命名/递归删目录、DataManager 项目与 data/temp 计数、kv 增改删（DataManager 语义）、日志筛选/编辑/删除、temp 预览/新增/修改/删除、全链路只读校验 |
| `test_sys_kai.py` | 真实 init：`/kai` 页面/API 权限、口令/加密/解密、任意格式（.py/.png）、记录数据、非法路径、worker 用机器绑定密钥加载 .kai 项目入口与加密 `404.kai` 自定义 404 |
| `test_auth_guard_and_logging.py` | HTTP 401 自动回登录守卫（共享 auth-guard.js/脚本顺序/登录接口豁免）、401 日志 60s 去重与 suppressed/请求上下文/原因、500 异常类型/cause/traceback/敏感值脱敏、sys 401 reason 上下文 |
| `test_sys_rbac.py` | 含 `/processes` 的 system-only 403 断言；默认 admin 种子/旧库迁移、角色/邮箱/手机号、用户增删密与资料、权限矩阵、PAGE.roles（精确匹配/祖先交集/菜单/落地/403）、`/index` 等 URL 别名归一到页面 key（防直接 URL 绕过）、404 页面（未登录/已登录/无可用角色仅切换账号/`/404`/API 与静态 JSON 回退/无 404.py 回退）、真 init 的 system/admin 页面/API 与 developer/user 在 sys 仅 403、会话撤销、临时夹具项目子页 403 |
| `test_sys_frp.py` | 真实 init + 假运行时：auto-start/DB/脱敏/代理 CRUD/CSRF/启停/重载/日志；含 `frp.py` 热加载继承 runner（status 仍 ONLINE、stop/start 正常、新代码字段生效） |
| `test_sys_autostart.py` | LaunchDaemon plist / systemd unit / Windows PowerShell 包装与 SYSTEM 任务生成、环境白名单、systemd 未运行检测、权限门槛、macOS 非 root 管理员授权调用；模拟安装/卸载不写真实系统配置 |
| `test_frp_runtime.py` | 默认运行 yamux ACK=0 纯 Python 回归；可选**远端 frps 地址登录测试**（`H2CODE_FRPS_TEST_ADDR=host:port` + `H2CODE_FRPS_TEST_TOKEN`，可选 `H2CODE_FRPS_TEST_TLS/SERVER_NAME`；只连输入地址，不启动/不查找本地 frps，不注册代理） |
| `test_docs.py` | 错误码表同步、关键文档存在、docs/project 固定 4 份 + 两份核心项目 5 文件/2 目录、FRP 文档归位、源码 Author/Email + 行宽 ≤100、全部业务页零布局 HTML（ui-kit 组件目录例外）+ 分层组件用法断言 |

## 文档与格式审计

- `test_error_codes_doc_matches_code`：`docs/h2code/ERROR_CODES.md` 的 `H2-xxxx` 与 `h2code/error/codes.py` 英文短句一一对应。
- `test_key_docs_and_license_exist`：文档板块与关键文档（README/LICENSE/NOTICE/docs 索引/两个板块首页/各主题文档）必须存在。
- `test_source_style`：`h2code/**/*.py`、`init.py`、`project/**/*.py` 必须有 `Author: Schear.kai` + `Email: Schear.kai@gmail.com`、模块 docstring 双语标题（`中文 / English`）与中文说明，且无 >100 列行；`h2code/init.py/project/tests` 不得出现函数/类体内 import。
- 规范模板与维护规则见 [STYLE.md](STYLE.md)。

## QA 与回归摘要

- 交付前由独立 reviewer 只读复核并逐项回归：活动连接下优雅停止（关闭/取消连接 + 有界 `on_stop`）、`reload all`/单项目重载等待终态并正确报错、`kill -9 init` 孤儿 worker、OS 文件锁单实例、停止项目不被 watcher 拉起、运行中新建项目 rescan/激活、数据读取不建库/default/H2 映射、handler 返回 error info 归一、WARNING 文档、第 5 次崩溃 FAILED、并发 singleton、MQTT PINGREQ、WS 模块错误映射、测试抖动与文档一致性。
- 交付后回归：worker 退出 CPython `_enter_buffered_busy` SIGABRT（stdin 缓冲锁）→ 父进程监听改按父 PID；`init.py` 成功不抛 SystemExit；VS Code debugpy subProcess + Manager 冲突 → 显式 `subProcess: false`、purpose 配置、preLaunchTask、父 PID watch；`SystemExit: 2` 排查。
- 调试细节见 [DEBUGGING.md](DEBUGGING.md)；历史记录见 git 提交历史。

## 打包与安装验证

- `pyproject.toml`：`h2code` 0.5.0，`requires-python >=3.14,<3.15`（仅 Python 3.14.x；3.15+ 暂不支持），依赖 `cryptography>=42`；dev extras: pytest/ruff/pyright/debugpy。版本规则见 [README.md「版本与更新记录」](README.md)（每次改 h2code 内容必须同提交升版；`test_docs` 校验）。
- 构建：`python3 -m pip wheel . --no-deps --no-build-isolation -w dist`；在全新目标环境（可用独立测试 venv，仅用于验证构建产物）安装 wheel 后从 `/tmp` 导入验证 KAI/IoT/Server 声明；wheel 只含 `h2code` 包，运行时仍是仓库 `init.py` + `project/`（`H2CODE_ROOT` 可指向其他根）。
- 发布前检查清单：
  1. 全量 pytest 通过；
  2. ruff format/check；
  3. Author/Email/行宽审计由 test_docs 通过；
  4. README 两个板块链接、`docs/h2code/ERROR_CODES.md` 同步、`docs/h2code/STYLE.md` 与代码一致；
  5. 清理临时 `dist/`/`build/`（如不需要提交）、陈旧 `run/`、测试数据；
  6. 提交信息按 `type(scope): summary`，工作区干净。

## 已知测试注意

- 时间：全量约 35–45s（依赖真实子进程/端口/退避）；`test_runtime` 等用 25s 级等待上限，慢机器可略增。
- MQTT/端口相关测试可能受负载影响；测试已用事件等待替代盲目 sleep；失败时先本机重跑单测确认。
- 测试会写 `run/`? 只在临时 root 下；仓库根 `run/` 只由真实运行/调试产生。
- `test_docs` 的 Author/Email/宽度检查只针对 `h2code/`、`init.py`、`project/`；测试文件自身规则见 STYLE。
