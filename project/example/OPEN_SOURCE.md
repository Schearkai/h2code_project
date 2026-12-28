# example 示例项目 · 开源与二次改动声明 / Open-source & Derivative Works Statement

- 项目：h2code · example 示例项目（project/example）
- 作者 / Author：Schear.kai <Schear.kai@gmail.com>
- 版权 / Copyright：Copyright 2026 Schear.kai
- 许可 / License：Apache License 2.0（全文见 [LICENSE](LICENSE)）
- 声明日期：2026-12-21（后续新增/修改第三方代码、素材、模型或协议实现时，必须同步更新本文件、[NOTICE](NOTICE) 与根目录 [NOTICE](../../NOTICE)）

## 1. 本项目自有部分

example 的项目入口、配置、HTTP 页面（首页/UI 组件/表单/K 线/三级菜单/通信测试/角色页/本地登录/404）、通信测试服务与页面、K 线演示数据与指标计算（static/js/math.js 等）、适配层、静态 CSS/JS、测试与文档均为 Schear.kai 原创，采用 Apache-2.0。

example 复用 h2code sys 的共享壳/账号/图标与分层 UI 库（同一仓库、同一作者、同一 Apache-2.0 授权），不属于第三方开源组件；sys 的归属见 [project/sys/OPEN_SOURCE.md](../sys/OPEN_SOURCE.md)。

## 2. 第三方 GitHub 开源组件 / 二次改动清单

| 组件 | 上游 GitHub | 许可 | 本仓库位置 | 版本/来源 | 是否含二次改动 | 本地改动与说明 | 许可文件 |
|---|---|---|---|---|---|---|---|
| TradingView Lightweight Charts™ | https://github.com/tradingview/lightweight-charts | Apache-2.0（Copyright (c) 2024 TradingView, Inc.） | project/example/http/static/vendor/lightweight-charts/ | v4.2.2 standalone production build（文件头 @license 声明 v4.2.2 / Copyright (c) 2024 TradingView, Inc.）；npm 包 lightweight-charts@4.2.2 的 dist/lightweight-charts.standalone.production.js 对应文件 | **否（原样离线 vendored，未二次修改）** | 仅由 /kline 页面加载，运行时不访问 CDN；JS 未改写，随附 Apache-2.0 LICENSE（SHA-256 见 vendor/README.md）；如未来修改文件或升级版本，请更新该 README、本表与 NOTICE。 | project/example/http/static/vendor/lightweight-charts/LICENSE |

- 文件指纹（2026-12-21 记录）：lightweight-charts.standalone.production.js SHA-256 = 7fc4e4e90feeb01c6f688fe2b99fc5a522efbd4b6b85925d92084b016d89a52b；LICENSE SHA-256 = 70c9d5382506dd184465425c08a99ad9bd6d9ac1313c252968ba0b585e5ef823。
- 与上游 npm 包/发布 tag v4.2.2 的字节级一致性可由维护者按同一版本复核；当前仓库记录为原样离线副本、无本地改写。

## 3. 未包含 / 不适用

- 无其他复制/改写的 GitHub 开源代码、素材或模型；通信测试协议实现、K 线数学指标与演示数据均为原创。
- 页面只加载本地 /static 资源，不请求 CDN；不包含第三方二进制。

## 4. 维护规则（新增/二次改动时必做）

1. 先确认上游许可与 Apache-2.0 兼容；保留上游版权/许可文本与文件头。
2. 在 vendor 目录保留 LICENSE、来源 URL、版本/tag、本地改动清单与指纹；原样组件也需登记。
3. 同步更新：本文件、[NOTICE](NOTICE)、根 [NOTICE](../../NOTICE)、vendor/README.md 与 tests/unit/test_docs.py 校验。
4. 作者/版权统一：Schear.kai <Schear.kai@gmail.com>；源码文件头沿用既有 Email: Schear.kai@gmail.com 写法（同一邮箱，大小写不敏感）。
