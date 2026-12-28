# example 示例项目（project/example）

> 作者 / Author：Schear.kai <Schear.kai@gmail.com>；许可：Apache License 2.0（[LICENSE](LICENSE)）。
> 长期说明见 [docs/project/EXAMPLE.md](../../docs/project/EXAMPLE.md) 与 [统一 UI 指南](../../docs/project/UI_GUIDE.md)。

## 定位与入口

- 项目 ID：`example`；入口 `project/example/example.py`；默认 **0.0.0.0:50501**，通信测试服务 50502~50506（API/WS/SSE/TCP/UDP/MQTT/IoT 桥接）。
- 页面：UI 组件、表单示例、K 线、通信测试、三级菜单、角色页（`/admin`、`/developer`）及本地登录/账户/404；复用 sys 壳/账号与共享 UI 库。
- 作为新项目的参考实现；新项目骨架与依赖/开源规则见 [docs/project/README.md](../../docs/project/README.md)。

## 依赖与安装

- **无第三方 pip 依赖**（纯标准库 + 本地 vendor 前端资产；K 线/通信测试为原生 JS 与标准库 socket）；`requirements.txt` 用注释声明空依赖，`install.py` 会自动读取（无包可装）。
- 安装：`python3 install.py example`（只装核心 + example）；全项目机器 `python3 install.py`；不需要 `.venv`。新增依赖时必须写进本目录 `requirements.txt` 并更新根 `requirements.txt`、NOTICE/OPEN_SOURCE、文档与测试（规则见 [docs/project/README.md §0.1](../../docs/project/README.md)）。

## 开源与第三方

- 自有代码 Apache-2.0；唯一第三方为离线 vendored 的 **TradingView Lightweight Charts v4.2.2（Apache-2.0）**，归属/许可见 [OPEN_SOURCE.md](OPEN_SOURCE.md)、[NOTICE](NOTICE)、vendor 目录与根 [NOTICE](../../NOTICE)。

## 运行与测试

- 启动（仓库根）：`python3 init.py`（Windows `py -3.14 init.py`）；状态 `python3 init.py status`；重载 `python3 init.py reload example`。
- 测试：`python3 -m pytest tests/unit/test_example.py tests/unit/test_example_comm.py -q`。
