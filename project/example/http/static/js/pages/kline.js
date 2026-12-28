/* K-line demo page: Lightweight Charts v4 + seeded demo data + MA/EMA/BOLL/MACD/RSI. */
(function () {
  "use strict";
  var MATH = null;
  var LWC = null;
  var charts = [];
  var state = { symbol: "demo-a", interval: "1h", candles: [], timer: null, theme: "light" };
  var series = {};
  var containers = {};
  var indicatorMap = {};
  var syncing = false;

  function $(id) { return document.getElementById(id); }
  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }
  function cssVar(name, fallback) {
    var value = "";
    try { value = window.getComputedStyle(document.documentElement).getPropertyValue(name).trim(); } catch (error) { void error; }
    return value || fallback;
  }
  function palette() {
    return {
      up: cssVar("--chart-up", "#c0392b"),
      down: cssVar("--chart-down", "#1c7c54"),
      grid: cssVar("--chart-grid", "#e7e8ea"),
      text: cssVar("--chart-text", "#5d626a"),
      border: cssVar("--border", "#e3e4e7"),
      surface: cssVar("--surface", "#ffffff"),
      bg: cssVar("--bg", "#f4f4f5"),
      muted: cssVar("--text-muted", "#5d626a"),
      subtle: cssVar("--text-subtle", "#8a8f97"),
      primary: cssVar("--primary", "#111214")
    };
  }
  function setText(id, value) {
    var node = $(id);
    if (node) node.textContent = value;
  }
  function showStatus(message) {
    var node = $("kl-status");
    if (node) { node.textContent = message; node.hidden = !message; }
  }
  function baseOptions(container, height, colors, showTime) {
    return {
      width: Math.max(320, container.clientWidth || 600),
      height: height,
      layout: {
        background: { type: LWC.ColorType.Solid, color: colors.surface },
        textColor: colors.text,
        fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, PingFang SC, Microsoft YaHei, sans-serif",
        fontSize: 11,
        attributionLogo: false
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      rightPriceScale: { borderColor: colors.border },
      timeScale: {
        borderColor: colors.border,
        timeVisible: state.interval !== "1d",
        secondsVisible: false,
        visible: showTime,
        rightOffset: 6,
        barSpacing: 8,
        minBarSpacing: 2
      },
      crosshair: {
        mode: LWC.CrosshairMode.Normal,
        vertLine: { color: colors.muted, width: 1, style: LWC.LineStyle.Dashed, labelBackgroundColor: colors.primary },
        horzLine: { color: colors.muted, width: 1, style: LWC.LineStyle.Dashed, labelBackgroundColor: colors.primary }
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
      localization: { locale: "zh-CN", priceFormatter: function (value) { return MATH ? MATH.formatNumber(value, 2) : String(value); } }
    };
  }
  function addLine(chart, options, data) {
    var line = chart.addLineSeries(options);
    if (data) line.setData(data);
    return line;
  }
  function buildCharts() {
    var colors = palette();
    var mainEl = containers.main;
    var macdEl = containers.macd;
    var rsiEl = containers.rsi;
    var mainHeight = mainEl.clientHeight || 440;
    var subHeight = macdEl.clientHeight || 150;
    var main = LWC.createChart(mainEl, baseOptions(mainEl, mainHeight, colors, true));
    main.priceScale("right").applyOptions({ scaleMargins: { top: 0.04, bottom: 0.26 } });
    var candleSeries = main.addCandlestickSeries({
      upColor: colors.up,
      downColor: colors.down,
      borderUpColor: colors.up,
      borderDownColor: colors.down,
      wickUpColor: colors.up,
      wickDownColor: colors.down,
      priceFormat: { type: "price", precision: 2, minMove: 0.01 }
    });
    var volumeSeries = main.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
      priceLineVisible: false,
      lastValueVisible: false
    });
    main.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0.02 } });
    var ma5 = addLine(main, { color: colors.text, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var ma10 = addLine(main, { color: colors.muted, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var ma20 = addLine(main, { color: colors.subtle, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var ema12 = addLine(main, { color: colors.text, lineWidth: 1, lineStyle: LWC.LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var ema26 = addLine(main, { color: colors.subtle, lineWidth: 1, lineStyle: LWC.LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var bollUpper = addLine(main, { color: colors.subtle, lineWidth: 1, lineStyle: LWC.LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var bollLower = addLine(main, { color: colors.subtle, lineWidth: 1, lineStyle: LWC.LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var bollMiddle = addLine(main, { color: colors.muted, lineWidth: 1, lineStyle: LWC.LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: false });

    var macd = LWC.createChart(macdEl, baseOptions(macdEl, subHeight, colors, false));
    var macdHist = macd.addHistogramSeries({ priceFormat: { type: "price", precision: 2, minMove: 0.01 }, priceLineVisible: false, lastValueVisible: false });
    var macdDif = addLine(macd, { color: colors.text, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    var macdDea = addLine(macd, { color: colors.muted, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });

    var rsi = LWC.createChart(rsiEl, baseOptions(rsiEl, subHeight, colors, false));
    var rsiSeries = addLine(rsi, { color: colors.text, lineWidth: 1.2, priceLineVisible: false, lastValueVisible: true, crosshairMarkerVisible: false });
    rsiSeries.priceScale().applyOptions({ scaleMargins: { top: 0.15, bottom: 0.15 } });
    rsiSeries.createPriceLine({ price: 70, color: colors.subtle, lineWidth: 1, lineStyle: LWC.LineStyle.Dashed, axisLabelVisible: true, title: "70" });
    rsiSeries.createPriceLine({ price: 30, color: colors.subtle, lineWidth: 1, lineStyle: LWC.LineStyle.Dashed, axisLabelVisible: true, title: "30" });

    charts = [main, macd, rsi];
    series = {
      main: main, candle: candleSeries, volume: volumeSeries,
      ma5: ma5, ma10: ma10, ma20: ma20, ema12: ema12, ema26: ema26,
      bollUpper: bollUpper, bollLower: bollLower, bollMiddle: bollMiddle,
      macd: macd, macdHist: macdHist, macdDif: macdDif, macdDea: macdDea,
      rsi: rsi, rsiSeries: rsiSeries
    };
    containers.main = mainEl;
    bindSync(main, macd, rsi);
    main.subscribeCrosshairMove(function (param) {
      var bar = param && param.seriesData ? param.seriesData.get(candleSeries) : null;
      if (bar) {
        updateOhlc(bar, param.seriesData.get(volumeSeries));
        var time = param.time ? new Date(param.time * 1000).toLocaleString("zh-CN", { hour12: false }) : "";
        setText("kl-cross-time", time);
        syncCrosshair(param.time);
      } else {
        setText("kl-cross-time", "—");
        clearCrosshair();
      }
    });
    var observer = null;
    function resize() {
      charts.forEach(function (chart) {
        var target = chart === main ? mainEl : (chart === macd ? macdEl : rsiEl);
        if (!target || target.hidden || target.clientWidth === 0) return;
        chart.applyOptions({ width: Math.max(320, target.clientWidth), height: target.clientHeight || (chart === main ? 440 : 150) });
      });
    }
    window.addEventListener("resize", resize);
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(function () { resize(); });
      observer.observe(mainEl);
      observer.observe(macdEl);
      observer.observe(rsiEl);
    }
    window.H2Kline = { resize: resize };
  }
  function bindSync(main, macd, rsi) {
    function sync(source) {
      return function (range) {
        if (syncing || !range) return;
        syncing = true;
        charts.forEach(function (chart) {
          if (chart === source) return;
          try { chart.timeScale().setVisibleLogicalRange(range); } catch (error) { void error; }
        });
        syncing = false;
      };
    }
    main.timeScale().subscribeVisibleLogicalRangeChange(sync(main));
    macd.timeScale().subscribeVisibleLogicalRangeChange(sync(macd));
    rsi.timeScale().subscribeVisibleLogicalRangeChange(sync(rsi));
  }
  function syncCrosshair(time) {
    if (time === null || time === undefined) { clearCrosshair(); return; }
    try {
      if (series.macd && typeof series.macd.setCrosshairPosition === "function") {
        series.macd.setCrosshairPosition(0, time, series.macdDif);
      }
      if (series.rsi && typeof series.rsi.setCrosshairPosition === "function") {
        series.rsi.setCrosshairPosition(50, time, series.rsiSeries);
      }
    } catch (error) { void error; }
  }
  function clearCrosshair() {
    try {
      if (series.macd && typeof series.macd.clearCrosshairPosition === "function") series.macd.clearCrosshairPosition();
      if (series.rsi && typeof series.rsi.clearCrosshairPosition === "function") series.rsi.clearCrosshairPosition();
    } catch (error) { void error; }
  }
  function updateOhlc(bar, volumeBar) {
    if (!bar) return;
    setText("kl-open", MATH.formatNumber(bar.open));
    setText("kl-high", MATH.formatNumber(bar.high));
    setText("kl-low", MATH.formatNumber(bar.low));
    setText("kl-close", MATH.formatNumber(bar.close));
    if (volumeBar) setText("kl-volume", Math.round(volumeBar.value).toLocaleString("zh-CN"));
    setText("kl-cross-time", new Date(bar.time * 1000).toLocaleString("zh-CN", { hour12: false }));
  }
  function updateLegend(bar) {
    if (!bar) return;
    var last = state.candles[state.candles.length - 1];
    var prev = state.candles.length > 1 ? state.candles[state.candles.length - 2] : last;
    var close = bar.close;
    var change = close - prev.close;
    var pct = prev.close ? (change / prev.close) * 100 : 0;
    setText("kl-last", MATH.formatNumber(close));
    var changeEl = $("kl-change");
    if (changeEl) {
      changeEl.textContent = (change >= 0 ? "+" : "") + MATH.formatNumber(change) + " (" + (pct >= 0 ? "+" : "") + MATH.formatNumber(pct) + "%)";
      changeEl.classList.toggle("is-up", change >= 0);
      changeEl.classList.toggle("is-down", change < 0);
    }
    setText("kl-open", MATH.formatNumber(bar.open));
    setText("kl-high", MATH.formatNumber(bar.high));
    setText("kl-low", MATH.formatNumber(bar.low));
    setText("kl-close", MATH.formatNumber(bar.close));
    setText("kl-volume", Math.round(bar.volume).toLocaleString("zh-CN"));
  }
  function wanted(name) {
    var box = $("kl-ind-" + name);
    return !box || box.checked;
  }
  function applyVisibility() {
    var colors = palette();
    if (!series.main) return;
    var showMa = wanted("ma"), showEma = wanted("ema"), showBoll = wanted("boll");
    [series.ma5, series.ma10, series.ma20].forEach(function (line) { line.applyOptions({ visible: showMa }); });
    [series.ema12, series.ema26].forEach(function (line) { line.applyOptions({ visible: showEma }); });
    [series.bollUpper, series.bollLower, series.bollMiddle].forEach(function (line) { line.applyOptions({ visible: showBoll }); });
    series.volume.applyOptions({ visible: wanted("vol") });
    var macdPanel = $("kl-panel-macd");
    var rsiPanel = $("kl-panel-rsi");
    var macdOn = wanted("macd");
    var rsiOn = wanted("rsi");
    if (macdPanel) macdPanel.hidden = !macdOn;
    if (rsiPanel) rsiPanel.hidden = !rsiOn;
    void colors;
    window.setTimeout(function () { if (window.H2Kline) window.H2Kline.resize(); }, 30);
  }
  function updateIndicators() {
    var c = state.candles;
    if (!series.main || !c.length) return;
    series.ma5.setData(MATH.calcMA(c, 5));
    series.ma10.setData(MATH.calcMA(c, 10));
    series.ma20.setData(MATH.calcMA(c, 20));
    series.ema12.setData(MATH.calcEMA(c, 12));
    series.ema26.setData(MATH.calcEMA(c, 26));
    var boll = MATH.calcBOLL(c, 20, 2);
    series.bollUpper.setData(boll.upper);
    series.bollLower.setData(boll.lower);
    series.bollMiddle.setData(boll.middle);
    var macd = MATH.calcMACD(c, 12, 26, 9);
    var colors = palette();
    series.macdDif.setData(macd.dif);
    series.macdDea.setData(macd.dea);
    series.macdHist.setData(macd.hist.map(function (point) {
      return { time: point.time, value: point.value, color: point.color === "up" ? colors.up : colors.down };
    }));
    series.rsiSeries.setData(MATH.calcRSI(c, 14));
  }
  function applyData(fit) {
    var c = state.candles;
    if (!series.main || !c.length) return;
    series.candle.setData(c);
    series.volume.setData(c.map(function (bar) {
      var colors = palette();
      return { time: bar.time, value: bar.volume, color: bar.close >= bar.open ? colors.up : colors.down };
    }));
    updateIndicators();
    if (fit) series.main.timeScale().fitContent();
    updateLegend(c[c.length - 1]);
  }
  function applyTheme() {
    if (!series.main) return;
    var colors = palette();
    var opts = baseOptions(containers.main, containers.main.clientHeight || 440, colors, true);
    series.main.applyOptions({ layout: opts.layout, grid: opts.grid, rightPriceScale: opts.rightPriceScale, timeScale: opts.timeScale, crosshair: opts.crosshair });
    series.macd.applyOptions({ layout: opts.layout, grid: opts.grid, rightPriceScale: opts.rightPriceScale, timeScale: opts.timeScale, crosshair: opts.crosshair });
    series.rsi.applyOptions({ layout: opts.layout, grid: opts.grid, rightPriceScale: opts.rightPriceScale, timeScale: opts.timeScale, crosshair: opts.crosshair });
    series.candle.applyOptions({ upColor: colors.up, downColor: colors.down, borderUpColor: colors.up, borderDownColor: colors.down, wickUpColor: colors.up, wickDownColor: colors.down });
    [series.ma5].forEach(function (line) { line.applyOptions({ color: colors.text }); });
    [series.ma10].forEach(function (line) { line.applyOptions({ color: colors.muted }); });
    [series.ma20].forEach(function (line) { line.applyOptions({ color: colors.subtle }); });
    series.ema12.applyOptions({ color: colors.text });
    series.ema26.applyOptions({ color: colors.subtle });
    [series.bollUpper, series.bollLower, series.bollMiddle].forEach(function (line) { line.applyOptions({ color: colors.subtle }); });
    [series.macdDif, series.rsiSeries].forEach(function (line) { line.applyOptions({ color: colors.text }); });
    [series.macdDea].forEach(function (line) { line.applyOptions({ color: colors.muted }); });
    updateIndicators();
  }
  function loadData(fit) {
    state.candles = MATH.generateCandles(state.symbol, state.interval);
    applyData(fit !== false);
  }
  function tick() {
    var c = state.candles;
    if (!c.length || !series.candle) return;
    var last = c[c.length - 1];
    var rand = Math.random;
    var delta = (rand() - 0.5) * last.close * 0.0025;
    var nextClose = Math.max(0.05, last.close + delta);
    var updated = {
      time: last.time,
      open: last.open,
      high: Math.max(last.high, nextClose),
      low: Math.min(last.low, nextClose),
      close: nextClose,
      volume: last.volume + Math.round(rand() * 900)
    };
    last.high = updated.high; last.low = updated.low; last.close = updated.close; last.volume = updated.volume;
    series.candle.update(updated);
    series.volume.update({ time: updated.time, value: updated.volume, color: updated.close >= updated.open ? palette().up : palette().down });
    updateIndicators();
    updateLegend(updated);
  }
  function setRealtime(on) {
    if (state.timer) { window.clearInterval(state.timer); state.timer = null; }
    if (on) state.timer = window.setInterval(tick, 1100);
  }
  function bindControls() {
    var symbolEl = $("kl-symbol");
    var intervalEl = $("kl-interval");
    var resetEl = $("kl-reset");
    var realtimeEl = $("kl-realtime");
    if (symbolEl) {
      symbolEl.addEventListener("change", function () {
        state.symbol = symbolEl.value;
        loadData(true);
      });
    }
    if (intervalEl) {
      intervalEl.addEventListener("change", function () {
        state.interval = intervalEl.value;
        loadData(true);
      });
    }
    if (resetEl) {
      resetEl.addEventListener("click", function () {
        if (series.main) {
          series.main.timeScale().fitContent();
          if (series.macd) series.macd.timeScale().fitContent();
          if (series.rsi) series.rsi.timeScale().fitContent();
        }
        window.H2UI.toast("已重置缩放", "info", 1600);
      });
    }
    if (realtimeEl) {
      realtimeEl.addEventListener("change", function () { setRealtime(realtimeEl.checked); });
      if (realtimeEl.checked) setRealtime(true);
    }
    ["ma", "ema", "boll", "vol", "macd", "rsi"].forEach(function (name) {
      var box = $("kl-ind-" + name);
      if (box) box.addEventListener("change", applyVisibility);
    });
  }
  function init() {
    MATH = window.H2KlineMath;
    LWC = window.LightweightCharts;
    containers = { main: $("kl-main"), macd: $("kl-macd"), rsi: $("kl-rsi") };
    if (!MATH || !LWC || !containers.main || !containers.macd || !containers.rsi) {
      showStatus("K 线资源加载失败：请确认本地 vendor/lightweight-charts 与 math.js 可访问。");
      return;
    }
    try {
      buildCharts();
    } catch (error) {
      showStatus("K 线初始化失败：" + ((error && error.message) || "unknown"));
      return;
    }
    var adapter = window.H2KlineAdapter || {
      load: function (symbol, interval) { return MATH.generateCandles(symbol, interval); }
    };
    state.candles = adapter.load(state.symbol, state.interval);
    applyData(true);
    applyVisibility();
    bindControls();
    window.addEventListener("h2:theme-change", function () { window.setTimeout(applyTheme, 20); });
    showStatus("");
  }
  ready(init);
})();
