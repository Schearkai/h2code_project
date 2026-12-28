"""
# 示例 K 线演示页面 / Example K-line demo page

GET /kline：example 中的随机示例数据（非真实行情）+ 本地 Lightweight Charts；支持品种/周期切换、K 线+
成交量、MA/EMA/BOLL/MACD/RSI、十字光标读数、缩放平移、模拟实时与亮/暗主题。数据与指标由
static/js/math.js 生成/计算，前端适配层预留，未来可替换为真实 /api/kline 数据。
GET /kline: seeded demo data (not real quotes) with locally vendored Lightweight Charts; supports
symbol/interval switching, candles+volume, MA/EMA/BOLL/MACD/RSI, crosshair readout, zoom/pan,
simulated realtime and light/dark themes. Data/indicators come from static/js/math.js; an adapter
hook is reserved for a future real /api/kline source.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "K 线", "icon": "candlestick", "order": 20}


def _content(ctx: Any, request: Any) -> str:
    """# 生成 K 线页面内容。Build the K-line page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "K 线",
        subtitle="示例数据，非真实行情。本地 Lightweight Charts；指标由前端计算，支持亮/暗主题。",
        icon_name="candlestick",
        actions=[
            ui.button(
                "查看 UI 组件",
                variant="secondary",
                size="sm",
                icon_name="components",
                href="/ui-kit",
            )
        ],
    )
    toolbar = ui.row(
        ui.stack(
            ui.text("示例品种", tag="span", size="xs", tone="subtle", class_name="control-label"),
            ui.select(
                id="kl-symbol",
                options=[
                    ("demo-a", "示例 A · 星河科技"),
                    ("demo-b", "示例 B · 远山能源"),
                    ("demo-c", "示例 C · 云帆制造"),
                ],
                selected="demo-a",
                attrs="data-kline-symbol",
            ),
            gap="sm",
            class_name="kline-control",
        ),
        ui.stack(
            ui.text("周期", tag="span", size="xs", tone="subtle", class_name="control-label"),
            ui.select(
                id="kl-interval",
                options=[
                    ("1m", "1 分钟"),
                    ("5m", "5 分钟"),
                    ("15m", "15 分钟"),
                    ("1h", "1 小时"),
                    ("4h", "4 小时"),
                    ("1d", "日线"),
                ],
                selected="1h",
            ),
            gap="sm",
            class_name="kline-control",
        ),
        ui.row(
            ui.check("MA", checked=True, id="kl-ind-ma", class_name="kline-check"),
            ui.check("EMA", id="kl-ind-ema", class_name="kline-check"),
            ui.check("BOLL", id="kl-ind-boll", class_name="kline-check"),
            ui.check("成交量", checked=True, id="kl-ind-vol", class_name="kline-check"),
            ui.check("MACD", checked=True, id="kl-ind-macd", class_name="kline-check"),
            ui.check("RSI", checked=True, id="kl-ind-rsi", class_name="kline-check"),
            class_name="kline-checks",
            attrs='aria-label="指标开关"',
            gap="sm",
        ),
        ui.stack(class_name="kline-toolbar-spacer"),
        ui.stack(
            ui.text("操作", tag="span", size="xs", tone="subtle", class_name="control-label"),
            ui.row(
                ui.button(
                    "重置缩放",
                    variant="secondary",
                    size="sm",
                    icon_name="refresh",
                    attrs='id="kl-reset"',
                ),
                ui.check("模拟实时", id="kl-realtime", class_name="kline-check"),
                gap="sm",
            ),
            gap="sm",
            class_name="kline-control",
        ),
        align="end",
        gap="sm",
        class_name="kline-toolbar",
        attrs='role="group" aria-label="K 线控制"',
    )
    meta = ui.row(
        ui.text("—", tag="span", class_name="kline-price", id="kl-last"),
        ui.text(
            "—", tag="span", size="sm", tone="muted", class_name="kline-change", id="kl-change"
        ),
        ui.text(
            ["开 ", ui.strong("—", id="kl-open")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        ui.text(
            ["高 ", ui.strong("—", id="kl-high")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        ui.text(
            ["低 ", ui.strong("—", id="kl-low")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        ui.text(
            ["收 ", ui.strong("—", id="kl-close")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        ui.text(
            ["量 ", ui.strong("—", id="kl-volume")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        ui.text(
            ["光标时间 ", ui.strong("—", id="kl-cross-time")],
            tag="span",
            size="sm",
            tone="muted",
            class_name="kline-stat",
        ),
        class_name="kline-meta",
        attrs='aria-live="polite"',
        gap="md",
    )
    main_panel = ui.stack(
        ui.row(
            ui.text("价格 / 成交量", tag="span", size="sm", class_name="kline-panel-title"),
            ui.text(
                "MA5 / MA10 / MA20 · EMA12 / EMA26 · BOLL(20,2)",
                tag="span",
                size="sm",
                tone="muted",
                class_name="kline-legend",
            ),
            align="between",
            gap="sm",
            class_name="kline-panel-head",
        ),
        ui.log_view(attrs='id="kl-main"', class_name="kline-chart kline-chart-main"),
        gap="sm",
        class_name="kline-panel",
        attrs='aria-label="K 线主图"',
    )
    macd_panel = ui.stack(
        ui.row(
            ui.text("MACD(12,26,9)", tag="span", size="sm", class_name="kline-panel-title"),
            ui.text(
                "DIF / DEA / 柱",
                tag="span",
                size="sm",
                tone="muted",
                class_name="kline-legend",
            ),
            align="between",
            gap="sm",
            class_name="kline-panel-head",
        ),
        ui.log_view(attrs='id="kl-macd"', class_name="kline-chart kline-chart-sub"),
        gap="sm",
        class_name="kline-panel",
        attrs='id="kl-panel-macd" aria-label="MACD 副图"',
    )
    rsi_panel = ui.stack(
        ui.row(
            ui.text("RSI(14)", tag="span", size="sm", class_name="kline-panel-title"),
            ui.text(
                "30 / 70 参考线",
                tag="span",
                size="sm",
                tone="muted",
                class_name="kline-legend",
            ),
            align="between",
            gap="sm",
            class_name="kline-panel-head",
        ),
        ui.log_view(attrs='id="kl-rsi"', class_name="kline-chart kline-chart-sub"),
        gap="sm",
        class_name="kline-panel",
        attrs='id="kl-panel-rsi" aria-label="RSI 副图"',
    )
    note = ui.note(
        "本页使用随机生成的示例数据，仅用于演示图表与交互，不构成任何投资或行情参考。"
        "数据适配层可替换为真实 /api/kline；vendor 许可见 static/vendor/lightweight-charts/LICENSE。",
        tone="muted",
        icon_name="info",
        class_name="kline-note",
    )
    status = ui.text("", id="kl-status", class_name="kline-error", attrs="hidden")
    scripts = ui.scripts(
        "/static/vendor/lightweight-charts/lightweight-charts.standalone.production.js",
        "/static/js/math.js",
        "/static/js/pages/kline.js",
    )
    return ui.stack(
        header,
        ui.stack(
            toolbar,
            meta,
            status,
            main_panel,
            macd_panel,
            rsi_panel,
            note,
            gap="md",
            class_name="kline-stack",
        ),
        scripts,
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /kline。Handle GET /kline."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
