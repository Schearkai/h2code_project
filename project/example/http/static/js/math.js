/* H2 K-line demo math: seeded random OHLCV generation + MA/EMA/BOLL/MACD/RSI.
 * UMD: browser global H2KlineMath, Node require() for tests. Demo data only; not real quotes. */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.H2KlineMath = factory();
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var SYMBOLS = [
    { id: "demo-a", name: "示例 A · 星河科技", base: 128.5, vol: 0.018, seed: 11 },
    { id: "demo-b", name: "示例 B · 远山能源", base: 64.2, vol: 0.024, seed: 23 },
    { id: "demo-c", name: "示例 C · 云帆制造", base: 238.0, vol: 0.014, seed: 37 }
  ];
  var INTERVALS = [
    { id: "1m", label: "1 分钟", step: 60 },
    { id: "5m", label: "5 分钟", step: 300 },
    { id: "15m", label: "15 分钟", step: 900 },
    { id: "1h", label: "1 小时", step: 3600 },
    { id: "4h", label: "4 小时", step: 14400 },
    { id: "1d", label: "日线", step: 86400 }
  ];

  function symbolSpec(id) {
    for (var i = 0; i < SYMBOLS.length; i += 1) if (SYMBOLS[i].id === id) return SYMBOLS[i];
    return SYMBOLS[0];
  }

  function intervalStep(id) {
    for (var i = 0; i < INTERVALS.length; i += 1) if (INTERVALS[i].id === id) return INTERVALS[i].step;
    return 3600;
  }

  function hashSeed(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i += 1) {
      h ^= text.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function mulberry32(seed) {
    var state = seed >>> 0;
    return function () {
      state = (state + 0x6d2b79f5) >>> 0;
      var t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function round(value, digits) {
    var p = Math.pow(10, digits === undefined ? 2 : digits);
    return Math.round(value * p) / p;
  }

  function generateCandles(symbol, interval, options) {
    var opts = options || {};
    var spec = symbolSpec(symbol);
    var step = intervalStep(interval);
    var count = typeof opts.count === "number" && opts.count > 0 ? Math.floor(opts.count) : 480;
    var end = typeof opts.end === "number" ? opts.end : Math.floor(Date.now() / 1000);
    var alignedEnd = end - (end % step);
    var start = alignedEnd - (count - 1) * step;
    var rand = mulberry32(opts.seed !== undefined ? opts.seed : (hashSeed(symbol + "|" + interval) ^ spec.seed));
    var price = spec.base;
    var candles = [];
    for (var i = 0; i < count; i += 1) {
      var drift = (rand() - 0.5) * spec.vol * 0.55;
      var shock = (rand() - 0.5) * spec.vol * 2.2;
      var change = drift + shock;
      var open = price;
      var close = Math.max(0.05, open * (1 + change));
      var high = Math.max(open, close) * (1 + rand() * spec.vol * 0.75);
      var low = Math.min(open, close) * (1 - rand() * spec.vol * 0.75);
      var volume = Math.round((180000 + rand() * 520000) * (1 + Math.abs(change) * 18));
      candles.push({
        time: start + i * step,
        open: round(open),
        high: round(high),
        low: round(low),
        close: round(close),
        volume: volume
      });
      price = close;
    }
    return candles;
  }

  function calcMA(candles, period) {
    var out = [];
    var sum = 0;
    for (var i = 0; i < candles.length; i += 1) {
      sum += candles[i].close;
      if (i >= period) sum -= candles[i - period].close;
      if (i >= period - 1) out.push({ time: candles[i].time, value: round(sum / period, 3) });
    }
    return out;
  }

  function emaFull(values, period) {
    var out = [];
    var k = 2 / (period + 1);
    for (var i = 0; i < values.length; i += 1) {
      if (i === 0) out.push(values[0]);
      else out.push(values[i] * k + out[i - 1] * (1 - k));
    }
    return out;
  }

  function calcEMA(candles, period) {
    var closes = candles.map(function (c) { return c.close; });
    var full = emaFull(closes, period);
    var out = [];
    for (var i = period - 1; i < candles.length; i += 1) {
      out.push({ time: candles[i].time, value: round(full[i], 3) });
    }
    return out;
  }

  function calcBOLL(candles, period, mult) {
    var p = period || 20;
    var m = mult === undefined ? 2 : mult;
    var middle = [];
    var upper = [];
    var lower = [];
    for (var i = p - 1; i < candles.length; i += 1) {
      var sum = 0;
      for (var j = i - p + 1; j <= i; j += 1) sum += candles[j].close;
      var mean = sum / p;
      var variance = 0;
      for (var k = i - p + 1; k <= i; k += 1) variance += Math.pow(candles[k].close - mean, 2);
      var std = Math.sqrt(variance / p);
      middle.push({ time: candles[i].time, value: round(mean, 3) });
      upper.push({ time: candles[i].time, value: round(mean + m * std, 3) });
      lower.push({ time: candles[i].time, value: round(mean - m * std, 3) });
    }
    return { middle: middle, upper: upper, lower: lower };
  }

  function calcMACD(candles, fast, slow, signal) {
    var f = fast || 12;
    var s = slow || 26;
    var g = signal || 9;
    var closes = candles.map(function (c) { return c.close; });
    var fastLine = emaFull(closes, f);
    var slowLine = emaFull(closes, s);
    var dif = [];
    for (var i = 0; i < closes.length; i += 1) dif.push(fastLine[i] - slowLine[i]);
    var dea = emaFull(dif, g);
    var hist = dif.map(function (v, idx) { return (v - dea[idx]) * 2; });
    var out = { dif: [], dea: [], hist: [] };
    for (var j = s - 1; j < closes.length; j += 1) {
      out.dif.push({ time: candles[j].time, value: round(dif[j], 3) });
      out.dea.push({ time: candles[j].time, value: round(dea[j], 3) });
      out.hist.push({ time: candles[j].time, value: round(hist[j], 3), color: hist[j] >= 0 ? "up" : "down" });
    }
    return out;
  }

  function calcRSI(candles, period) {
    var p = period || 14;
    var out = [];
    if (candles.length <= p) return out;
    var gain = 0;
    var loss = 0;
    for (var i = 1; i <= p; i += 1) {
      var delta = candles[i].close - candles[i - 1].close;
      if (delta >= 0) gain += delta; else loss -= delta;
    }
    var avgGain = gain / p;
    var avgLoss = loss / p;
    var pushPoint = function (index) {
      var rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
      var value = avgLoss === 0 ? 100 : 100 - 100 / (1 + rs);
      out.push({ time: candles[index].time, value: round(value, 2) });
    };
    pushPoint(p);
    for (var j = p + 1; j < candles.length; j += 1) {
      var d = candles[j].close - candles[j - 1].close;
      var up = d > 0 ? d : 0;
      var down = d < 0 ? -d : 0;
      avgGain = (avgGain * (p - 1) + up) / p;
      avgLoss = (avgLoss * (p - 1) + down) / p;
      pushPoint(j);
    }
    return out;
  }

  function formatNumber(value, digits) {
    var n = Number(value);
    if (!isFinite(n)) return "—";
    return n.toFixed(digits === undefined ? 2 : digits);
  }

  return {
    SYMBOLS: SYMBOLS,
    INTERVALS: INTERVALS,
    generateCandles: generateCandles,
    calcMA: calcMA,
    calcEMA: calcEMA,
    calcBOLL: calcBOLL,
    calcMACD: calcMACD,
    calcRSI: calcRSI,
    formatNumber: formatNumber,
    mulberry32: mulberry32
  };
});
