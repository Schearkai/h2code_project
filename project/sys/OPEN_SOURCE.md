# sys 系统后台 · 开源与二次改动声明 / Open-source & Derivative Works Statement

- 项目：h2code · sys 系统后台（project/sys）
- 作者 / Author：Schear.kai <Schear.kai@gmail.com>
- 版权 / Copyright：Copyright 2026 Schear.kai
- 许可 / License：Apache License 2.0（全文见 [LICENSE](LICENSE)）
- 声明日期：2026-12-21（后续新增/修改第三方代码、素材、模型或协议实现时，必须同步更新本文件、[NOTICE](NOTICE) 与根目录 [NOTICE](../../NOTICE)）

## 1. 本项目自有部分

除第 2 节列出的第三方/上游内容外，project/sys 下的全部业务代码、页面、UI 库（admin/ui）、登录/账户/RBAC、文件管理、DataManager、进程监控、FRP 客户端（project/sys/frp）、静态 CSS/JS/图标、测试与文档均为 Schear.kai 原创，采用 Apache-2.0。

## 2. 第三方 GitHub 开源组件 / 二次改动清单

| 组件 | 上游 GitHub | 许可 | 本仓库位置 | 版本/来源 | 是否含二次改动 | 本地改动与说明 | 许可文件 |
|---|---|---|---|---|---|---|---|
| CodeMirror 5.65.16 | https://github.com/codemirror/codemirror5/tree/5.65.16 | MIT（Copyright (C) 2017 by Marijn Haverbeke and others） | project/sys/http/static/vendor/codemirror/ | cdnjs codemirror@5.65.16，2026-12-19 抓取；18 个上游 JS/CSS 与 cdnjs SRI sha512 逐一匹配 | **是（本地新增/适配，非纯原样）** | 18 个上游 JS/CSS 未改写；新增本地 JSON 模式垫片 mode/json/json.min.js（上游 5.65.16 无此文件；将 mode 名 json 别名到内置 javascript JSON 模式，供 /files、/datamanager 与 static/js/editor.js 使用）；页面加载接线与文档为本地内容。详见 vendor/README.md。 | project/sys/http/static/vendor/codemirror/LICENSE；副本 project/sys/THIRD_PARTY_LICENSES/CodeMirror-MIT.txt |
| FRP 协议参考（fatedier/frp） | https://github.com/fatedier/frp | Apache-2.0（Copyright fatedier and contributors） | project/sys/frp/（协议参考，无上游源码/二进制） | 上游参考 v0.72.1；classic V1 握手 0.52.0；历史兼容 frps 0.41.0/0.52.0/0.62.0/0.67.0/0.72.1 | **否（非代码衍生）** | project/sys/frp 是项目自有的纯 Python 实现，未复制、未内嵌、未包装官方 frp Go 源码或 frpc 二进制；仅遵循其公开 classic V1 线协议并引用 frp 名称/文档用于兼容性说明。fatedier/frp 的 Apache-2.0 归属与协议参考说明见根 NOTICE 与 project/sys/frp/README.md。若未来导入上游 Go 源码/官方二进制，必须把上游 Apache-2.0 LICENSE 文本与 NOTICE 加入本目录/根 NOTICE，并在修改文件头注明。 | 无（未分发上游代码）；见根 NOTICE |
| Lightweight Charts | https://github.com/tradingview/lightweight-charts | Apache-2.0 | 不在 sys；已随 example 迁移至 project/example/http/static/vendor/lightweight-charts/ | v4.2.2 | 否（example 中原样离线副本） | 2026-12-19 由 sys 演示页迁至 example；归属见 project/example/OPEN_SOURCE.md 与根 NOTICE。 | project/example/http/static/vendor/lightweight-charts/LICENSE |
| psutil 7.2.2 | https://github.com/giampaolo/psutil | BSD-3-Clause（Copyright (c) 2009, Jay Loden, Dave Daeschler, Giampaolo Rodola） | 不在仓库分发；运行期由根 requirements.txt 安装（Windows 进程监控 OS 信息/线程/子进程树/结束；Linux /proc、macOS libproc 原生不依赖） | 7.2.2（2026-12-22 锁定；BSD-3-Clause） | 否（未改上游代码，运行期依赖） | 2026-12-22 Windows 进程监控接入 psutil；未安装时自动降级 unavailable；归属与许可文本见根 NOTICE 与 THIRD_PARTY_LICENSES/psutil-BSD-3-Clause.txt。 | project/sys/THIRD_PARTY_LICENSES/psutil-BSD-3-Clause.txt |

## 3. 未包含 / 不适用

- 运行时不请求任何 CDN；图标、字体、CSS/JS 除上表 CodeMirror 与 example 的 Lightweight Charts 外均为自有资源。
- 无其他复制或改写的 GitHub 开源代码、模型、素材；无上游二进制。
- 测试不依赖本地 frps 夹具；仅可选连接外部提供的 frps 地址（见 project/sys/frp/README.md）。

## 4. 维护规则（新增/二次改动时必做）

1. 先确认上游许可与本项目 Apache-2.0 兼容；保留上游版权、许可文本与文件头声明，不删除/改写。
2. 在 vendor 目录保留上游 LICENSE、来源 URL、版本/tag/commit、本地改动清单（新增/修改/删除了哪些文件、原因与日期）；若直接修改上游文件，在文件头或同目录文档注明。
3. 同步更新：本文件、[NOTICE](NOTICE)、根 [NOTICE](../../NOTICE)、vendor/README.md（如有）、相关使用文档与 tests/unit/test_docs.py 校验；需要时补充 THIRD_PARTY_LICENSES/ 许可全文。
4. 仅参考协议/思路而未复制代码时，明确标注“协议/思路参考，非代码衍生”，写明上游链接与许可（FRP 即此模式）。
5. 作者/版权统一：Schear.kai <Schear.kai@gmail.com>。源码文件头沿用仓库既有写法（Author: Schear.kai / Email: Schear.kai@gmail.com；同一邮箱，地址大小写不敏感）；开源文件、NOTICE 与元数据使用 Schear.kai@gmail.com。
