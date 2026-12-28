# sys 系统后台（project/sys）

> 作者 / Author：Schear.kai <Schear.kai@gmail.com>；许可：Apache License 2.0（[LICENSE](LICENSE)）。
> 长期说明见 [docs/project/SYS.md](../../docs/project/SYS.md)、[FRP 文档](frp/README.md)、[统一 UI 库说明](admin/ui/README.md)。

## 定位与入口

- 项目 ID：`sys`；入口 `project/sys/sys.py`；默认 **0.0.0.0:5888**（管理后台，仅 system/admin 可访问）。
- 页面：首页、账户/用户管理、文件管理、DataManager、进程监控（进程树+管理动作）、KAI 加密、FRP 设置、登录/退出/404；同时提供共享壳/账号/静态资源。
- 账号：内置 `admin`（system）默认初始化；最多 5 个 system 用户（含 admin），仅默认 admin 可创建/删除 system 角色，其他 system 与 admin 同权但不能删除 admin；`admin` 角色仅可管理 developer/user。
- 系统控制：首页卡片可运行期开关 Debug（`temp["sys","debug"]`）并注册/卸载系统级开机守护（macOS LaunchDaemon / Linux systemd / Windows 开机计划任务；只改下次开机自启，不停止当前实例）。
- 其他项目（如 example）复用 sys 的账号、共享壳与 UI；不要复制 sys 页面框架。
- 会话失效（API 401）时共享脚本 `static/js/auth-guard.js` 自动回 `/login?next=...`（登录接口 401 不跳转）；错误/日志行默认带出错文件:行与上一调用文件:行（不依赖 debug）；HTTP 错误日志还带请求上下文/原因/异常堆栈（5xx），重复 401 日志 60s 去重。

## 依赖与安装

- 项目依赖只写在本目录 **`requirements.txt`**：目前仅 Windows 进程监控需要 `psutil==7.2.2; sys_platform == "win32"`（macOS libproc、Linux /proc 原生实现；未装时 Windows 自动降级）。
- 核心依赖 `cryptography` 在根 `requirements-core.txt`；根 `requirements.txt` 用 `-r project/sys/requirements.txt` 聚合。
- 安装：`python3 install.py sys`（核心 + sys；Windows `py -3.14 install.py sys`）；全项目机器 `python3 install.py`；测试工具 `--dev`。不需要 `.venv`。
- 新增/升级依赖必须同步：本目录 `requirements.txt`、根 `requirements.txt`、NOTICE/OPEN_SOURCE/THIRD_PARTY_LICENSES（运行期依赖也登记）、文档与 `tests/unit/test_docs.py`；完整规则见 [docs/project/README.md §0.1](../../docs/project/README.md)。

## 开源与第三方

- 自有代码为 Apache-2.0；第三方/上游组件见 [OPEN_SOURCE.md](OPEN_SOURCE.md)、[NOTICE](NOTICE) 与根 [NOTICE](../../NOTICE)（CodeMirror、FRP 协议参考、psutil 运行期依赖等；许可文本在 `THIRD_PARTY_LICENSES/` 与 vendor 目录）。

## 运行与测试

- 启动（仓库根）：`python3 init.py`（Windows `py -3.14 init.py`）；状态 `python3 init.py status`；重载 `python3 init.py reload sys`；停止 `python3 init.py stop`。
- 测试：`python3 -m pytest tests/unit/test_sys.py tests/unit/test_sys_tools.py tests/unit/test_sys_rbac.py tests/unit/test_sys_autostart.py -q`；截图/浏览器验收仅临时保存，不入库。
