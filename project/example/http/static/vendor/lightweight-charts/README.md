# Lightweight Charts 4.2.2 本地离线副本 / Local offline vendor copy

本目录是 [TradingView Lightweight Charts™](https://github.com/tradingview/lightweight-charts)
**v4.2.2** 的本地离线副本，仅由 example 的 /kline（K 线演示）页面加载；运行时不访问 CDN，无构建步骤。

This directory is a local offline copy of **TradingView Lightweight Charts™ v4.2.2**, loaded only by
the example /kline demo page. No CDN requests at runtime; no build step.

## 版本、来源与许可 / Version, provenance, license

- 版本 / Version: **4.2.2**（文件头声明：TradingView Lightweight Charts™ v4.2.2，Copyright (c) 2024 TradingView, Inc.，Apache License 2.0）
- 上游 / Upstream: https://github.com/tradingview/lightweight-charts （tag v4.2.2；npm 包 lightweight-charts@4.2.2）
- 文件 / File: lightweight-charts.standalone.production.js（standalone production build；npm 包 dist/lightweight-charts.standalone.production.js 对应文件）
- 许可 / License: **Apache-2.0**，全文见 [LICENSE](LICENSE)（随上游分发；Copyright (c) 2024 TradingView, Inc.）
- 本地修改 / Local changes: **无**（原样离线 vendored；页面只通过本地 /static/vendor/lightweight-charts/ 引用）
- 指纹 / Fingerprints（2026-12-21）:
  - lightweight-charts.standalone.production.js SHA-256: 7fc4e4e90feeb01c6f688fe2b99fc5a522efbd4b6b85925d92084b016d89a52b
  - LICENSE SHA-256: 70c9d5382506dd184465425c08a99ad9bd6d9ac1313c252968ba0b585e5ef823

## 使用位置 / Usage

- project/example/http/kline.py（/kline 页面）
- project/example/http/static/js/math.js 与 K 线适配脚本（演示数据与指标为原创）

## 升级/改动流程 / Upgrade & modification process

1. 按上游 vX.Y.Z 的 LICENSE/文件头核对兼容性；保留 LICENSE 与版权声明。
2. 更新本 README、project/example/OPEN_SOURCE.md、project/example/NOTICE 与根 NOTICE，并更新指纹。
3. 运行 tests/unit/test_docs.py 与 example 相关测试；若修改了上游 JS，注明改动文件、原因与日期。
