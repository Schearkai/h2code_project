# H2Code

**让 Python 项目像 App 一样运行与管理。 / Run and manage Python projects like apps.**

[中文](#中文) · [English](#english) · [📦 Releases](https://github.com/Schearkai/h2code_project/releases) · 🌐 官网 / Website: **https://schear.cn**

## 中文

> **H2Code** 是面向 Python 3.14 的多项目运行时与 Web 管理底座：**一个引擎，统一项目生命周期、进程、日志、数据、服务与多用户后台**；内置 sys 管理后台与 example 示例项目，开箱即用，Apache-2.0 开源。

### ✨ 特写亮点

- **多项目同源运行**：每个项目拥有独立 worker、进程树与端口；统一启停、重启、热重载、崩溃恢复、状态与日志管理。
- **热加载优先**：入口/config 变更自动重载；`http/**` 按请求重载；模块按内容指纹热加载；支持手动重载项目。
- **开箱即用的 Web 后台**：sys 提供共享登录、多用户与角色权限、文件管理、DataManager、进程监控、**KAI 加密**、**FRP 客户端**、定时任务与操作审计。
- **项目应用化**：标准项目骨架、统一入口与 handler 约定、依赖分层与 `install.py` 子集安装；支持项目市场客户端与官方项目发布。
- **数据与可观测**：SQLite data/log、统一错误码、请求级日志与状态快照；跨平台支持 macOS / Linux / Windows。
- **全协议栈**：HTTP / API / WebSocket / SSE / TCP / UDP / MQTT / STCP + IoT 桥接。

### 📥 下载与安装

- **方式 A｜GitHub Releases（推荐）**：打开 [Releases](https://github.com/Schearkai/h2code_project/releases)，下载最新 **`h2code_project-0.5.1.zip`**，解压得到 `h2code_project/` 目录；Release 页同时提供 SHA-256 校验值。
- **方式 B｜Git 克隆**：`git clone https://github.com/Schearkai/h2code_project.git`，然后进入 `./h2code_project`。
- **环境要求**：系统 **Python 3.14.x（仅支持 3.14；3.15+ 暂不支持）**；Windows 使用 Python 3.14 x64（`py -3.14`），macOS / Linux 使用 `python3`。
- **安装依赖**（在项目根目录执行）：
  - macOS / Linux：`python3 install.py`（默认核心 + 官方 sys/example）；Windows：`py -3.14 install.py`。
  - 可选：`install.py --list` / `--dry-run` 预览；`install.py --dev` 安装测试工具；`install.py sys` 只装指定项目。依赖清单见 `requirements.txt`、`requirements-core.txt`、`requirements-dev.txt`、`requirements-tools.txt`。
- **启动**：`python3 init.py`（Windows：`py -3.14 init.py`）；管理后台 http://127.0.0.1:5888 ，示例项目 http://127.0.0.1:50501 。
- **停止**：`python3 init.py stop`（Windows：`py -3.14 init.py stop`）。
- **发布包内容**：`h2code/` 框架、`project/sys`、`project/example`、`docs/`、根入口（`init.py` / `install.py`）与 `requirements*.txt`；纯源码包，无需编译；不含 tests/、tools/、官网后台。
- **部署提示**：默认本地 HTTP；对外部署请自行配置 HTTPS/反向代理与强密码；`.h2/`、`data/`、日志与密钥不要提交到仓库。

### 📚 文档与生态

- [文档总索引](docs/README.md) · [h2code 开发文档](docs/h2code/README.md) · [project 开发与维护](docs/project/README.md)
- [跨平台说明](docs/h2code/CROSS_PLATFORM.md) · [测试与基准](docs/h2code/TESTING.md) · [错误码](docs/h2code/ERROR_CODES.md) · [FRP 客户端](project/sys/frp/README.md) · [UI 组件库](project/sys/admin/ui/README.md)
- **FRP 远端测试**：仓库不提供本地 frps 夹具；相关测试仅在设置 H2CODE_FRPS_TEST_ADDR（可选 H2CODE_FRPS_TEST_TOKEN）时连接远端地址运行，否则跳过；测试策略详见 [TESTING.md](docs/h2code/TESTING.md)。
- **官网**：**https://schear.cn**
- **项目发布仓库**：https://github.com/Schearkai/h2code_project_store
- **许可与归属**：Apache License 2.0；作者 Schear.kai <Schear.kai@gmail.com>；第三方与二次改动见 [NOTICE](NOTICE)、[OPEN_SOURCE.md](project/sys/OPEN_SOURCE.md)、[example/OPEN_SOURCE.md](project/example/OPEN_SOURCE.md)。

## English

> **H2Code** is a Python 3.14 multi-project runtime and web admin foundation: **one engine for project lifecycle, processes, logs, data, services and multi-user administration**, shipping with the sys admin console and the example project. Apache-2.0 licensed.

### ✨ Highlights

- **Multi-project runtime**: isolated workers, process trees and ports; unified start/stop/restart, hot reload, crash recovery, status and logging.
- **Hot reload first**: entry/config changes reload projects; `http/**` handlers reload per request; modules reload by content fingerprint; manual project reload included.
- **Batteries-included admin**: shared login, users and roles, file manager, DataManager, process monitor, **KAI encryption**, **FRP client**, scheduled jobs and audit trails in sys.
- **Projects as apps**: standard project skeleton, unified entry/handler conventions, layered dependencies and `install.py` subset installs; project market client and official project releases.
- **Data & observability**: SQLite data/log, unified error codes, request logs and status snapshots; runs on macOS / Linux / Windows.
- **Full protocol stack**: HTTP / API / WebSocket / SSE / TCP / UDP / MQTT / STCP + IoT bridge.

### 📥 Download & Install

- **Option A — GitHub Releases (recommended)**: open [Releases](https://github.com/Schearkai/h2code_project/releases), download the latest **`h2code_project-0.5.1.zip`**, unzip it to get the `h2code_project/` directory; SHA-256 checksums are listed on the Release page.
- **Option B — Git clone**: `git clone https://github.com/Schearkai/h2code_project.git`, then `cd ./h2code_project`.
- **Requirements**: system **Python 3.14.x only (3.15+ unsupported)**; on Windows use Python 3.14 x64 (`py -3.14`); on macOS / Linux use `python3`.
- **Install dependencies** (from the project root):
  - macOS / Linux: `python3 install.py` (core + official sys/example by default); Windows: `py -3.14 install.py`.
  - Optional: `install.py --list` / `--dry-run` to preview; `install.py --dev` for test tools; `install.py sys` for a single project. Manifests: `requirements.txt`, `requirements-core.txt`, `requirements-dev.txt`, `requirements-tools.txt`.
- **Run**: `python3 init.py` (Windows: `py -3.14 init.py`); admin console http://127.0.0.1:5888 , example project http://127.0.0.1:50501 .
- **Stop**: `python3 init.py stop` (Windows: `py -3.14 init.py stop`).
- **Release package**: `h2code/` framework, `project/sys`, `project/example`, `docs/`, root entrypoints (`init.py` / `install.py`) and `requirements*.txt`; source-only, no build step; excludes tests/, tools/ and the website backend.
- **Deployment**: local HTTP by default; configure HTTPS/reverse proxy and strong passwords before exposing publicly; never commit `.h2/`, `data/`, logs or secrets.

### 📚 Docs & Ecosystem

- [Documentation index](docs/README.md) · [h2code docs](docs/h2code/README.md) · [project docs](docs/project/README.md)
- [Cross-platform](docs/h2code/CROSS_PLATFORM.md) · [Testing](docs/h2code/TESTING.md) · [Error codes](docs/h2code/ERROR_CODES.md) · [FRP client](project/sys/frp/README.md) · [UI kit](project/sys/admin/ui/README.md)
- **FRP remote tests**: no local frps fixture is provided; tests connect to a remote address only when H2CODE_FRPS_TEST_ADDR (optionally H2CODE_FRPS_TEST_TOKEN) is set, otherwise skipped; see [TESTING.md](docs/h2code/TESTING.md).
- **Website**: **https://schear.cn**
- **Project releases**: https://github.com/Schearkai/h2code_project_store
- **License & attribution**: Apache License 2.0; author Schear.kai <Schear.kai@gmail.com>; third-party and derivative notices in [NOTICE](NOTICE), [OPEN_SOURCE.md](project/sys/OPEN_SOURCE.md), [example/OPEN_SOURCE.md](project/example/OPEN_SOURCE.md).
