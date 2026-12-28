/* Communication test pages: API/WS/SSE/TCP/UDP/MQTT/IoT consoles. */
(function () {
  "use strict";

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  function qs(root, selector) { return root.querySelector(selector); }
  function qsa(root, selector) { return Array.prototype.slice.call(root.querySelectorAll(selector)); }
  function clear(node) { while (node && node.firstChild) node.removeChild(node.firstChild); }
  function clock() {
    var d = new Date();
    var ms = String(d.getMilliseconds());
    while (ms.length < 3) ms = "0" + ms;
    return d.toLocaleTimeString("zh-CN", { hour12: false }) + "." + ms;
  }
  function pretty(value) {
    if (typeof value === "string") return value;
    try { return JSON.stringify(value, null, 2); } catch (error) { return String(value); }
  }
  function appendLog(box, direction, value) {
    if (!box) return;
    box.removeAttribute("data-empty");
    var line = document.createElement("div");
    line.className = "comm-log-line";
    var time = document.createElement("span");
    time.className = "comm-log-time";
    time.textContent = clock();
    var dir = document.createElement("span");
    var cls = "info";
    if (direction === "send") cls = "send";
    else if (direction === "recv") cls = "recv";
    else if (direction === "err") cls = "err";
    dir.className = "comm-log-dir is-" + cls;
    dir.textContent = direction === "send" ? "发送" : direction === "recv" ? "接收" : direction === "err" ? "错误" : "信息";
    var text = document.createElement("span");
    text.className = "comm-log-text";
    text.textContent = pretty(value);
    line.appendChild(time); line.appendChild(dir); line.appendChild(text);
    box.appendChild(line);
    while (box.children.length > 200) box.removeChild(box.firstChild);
    box.scrollTop = box.scrollHeight;
  }
  function setStatus(node, state, label) {
    if (!node) return;
    node.className = "comm-status" + (state ? " is-" + state : "");
    node.textContent = label;
  }
  function setResult(node, value) { if (node) node.textContent = pretty(value); }
  function apiBase(port) {
    return window.location.protocol + "//" + window.location.hostname + ":" + port;
  }
  function wsBase(port) {
    var scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
    return scheme + "//" + window.location.hostname + ":" + port;
  }
  function errorText(error) {
    return (error && error.message) ? error.message : String(error || "未知错误");
  }
  function getJson(url) {
    return fetch(url, { method: "GET", headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (response) {
        return response.text().then(function (body) {
          var data = null;
          try { data = JSON.parse(body); } catch (error) { data = null; }
          if (!response.ok) {
            var message = (data && (data.message || data.error)) || ("HTTP " + response.status);
            var failure = new Error(message);
            failure.status = response.status;
            throw failure;
          }
          return data;
        });
      });
  }
  function postJson(url, data) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(data || {})
    }).then(function (response) {
      return response.text().then(function (body) {
        var parsed = null;
        try { parsed = JSON.parse(body); } catch (error) { parsed = null; }
        if (!response.ok) {
          var message = (parsed && (parsed.message || parsed.error)) || ("HTTP " + response.status);
          var failure = new Error(message);
          failure.status = response.status;
          throw failure;
        }
        return parsed;
      });
    });
  }
  function portsOf(root) {
    return {
      api: Number(root.getAttribute("data-api-port") || 50502),
      ws: Number(root.getAttribute("data-ws-port") || 50503),
      sse: Number(root.getAttribute("data-sse-port") || 50502),
      tcp: Number(root.getAttribute("data-tcp-port") || 50504),
      udp: Number(root.getAttribute("data-udp-port") || 50505),
      mqtt: Number(root.getAttribute("data-mqtt-port") || 50506)
    };
  }

  var API_PRESETS = {
    hello: { method: "GET", path: "/hello", headers: "{\n  \"X-Demo\": \"h2code\"\n}", body: "" },
    time: { method: "GET", path: "/time", headers: "{}", body: "" },
    json: { method: "GET", path: "/json", headers: "{}", body: "" },
    echo: { method: "POST", path: "/echo", headers: "{\n  \"Content-Type\": \"application/json\",\n  \"X-Demo\": \"h2code\"\n}", body: "{\n  \"message\": \"hello api\",\n  \"n\": 1\n}" },
    headers: { method: "GET", path: "/headers", headers: "{\n  \"X-Demo\": \"h2code\"\n}", body: "" }
  };

  function initApi(root, ports) {
    var form = qs(root, "[data-comm-form=api]");
    var method = qs(root, "[data-api-method]");
    var path = qs(root, "[data-api-path]");
    var headers = qs(root, "[data-api-headers]");
    var body = qs(root, "[data-api-body]");
    var result = qs(root, "[data-api-result]");
    var status = qs(root, "[data-api-status]");
    var log = qs(root, "[data-comm-log]");
    var meta = qs(root, "[data-api-meta]");
    if (!form) return;
    qsa(root, "[data-api-preset]").forEach(function (button) {
      button.addEventListener("click", function () {
        var preset = API_PRESETS[button.getAttribute("data-api-preset")];
        if (!preset) return;
        method.value = preset.method; path.value = preset.path;
        headers.value = preset.headers; body.value = preset.body;
      });
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var headerMap = {};
      var rawHeaders = (headers.value || "").trim();
      if (rawHeaders) {
        try { headerMap = JSON.parse(rawHeaders); } catch (error) {
          setStatus(status, "err", "Header JSON 无效");
          appendLog(log, "err", "请求头不是合法 JSON：" + errorText(error));
          return;
        }
      }
      if (!headerMap || typeof headerMap !== "object" || Array.isArray(headerMap)) {
        setStatus(status, "err", "Header 必须是对象");
        appendLog(log, "err", "请求头 JSON 必须是对象");
        return;
      }
      var target = (path.value || "/").trim();
      if (target.charAt(0) !== "/") target = "/" + target;
      var url = apiBase(ports.api) + target;
      var verb = (method.value || "GET").toUpperCase();
      var payload = body.value || "";
      var options = { method: verb, headers: headerMap, credentials: "omit", mode: "cors" };
      if (verb !== "GET" && verb !== "HEAD" && payload) {
        var hasType = Object.keys(headerMap).some(function (key) { return key.toLowerCase() === "content-type"; });
        if (!hasType) headerMap["Content-Type"] = "application/json";
        options.body = payload;
      }
      setStatus(status, "busy", "请求中…");
      appendLog(log, "send", verb + " " + url + (payload && options.body ? "\n" + payload : ""));
      var started = performance.now();
      fetch(url, options).then(function (response) {
        var elapsed = Math.round(performance.now() - started);
        return response.text().then(function (text) {
          var parsed = null;
          try { parsed = JSON.parse(text); } catch (error) { parsed = null; }
          setStatus(status, response.ok ? "ok" : "err", "HTTP " + response.status);
          if (meta) {
            var head = document.createElement("span");
            head.textContent = "状态 " + response.status + " · " + elapsed + " ms · " + text.length + " 字节";
            var type = document.createElement("span");
            type.textContent = "Content-Type: " + (response.headers.get("content-type") || "—");
            clear(meta); meta.appendChild(head); meta.appendChild(type);
          }
          setResult(result, text || "(空响应)");
          appendLog(log, "recv", "HTTP " + response.status + " · " + elapsed + " ms\n" + (text || "(空响应)"));
          if (parsed === null && text) appendLog(log, "info", "响应不是 JSON，已按原文显示");
        });
      }).catch(function (error) {
        setStatus(status, "err", "请求失败");
        appendLog(log, "err", errorText(error));
        setResult(result, "请求失败：" + errorText(error));
      });
    });
  }

  function initWs(root, ports) {
    var path = qs(root, "[data-ws-path]");
    var message = qs(root, "[data-ws-message]");
    var connect = qs(root, "[data-ws-connect]");
    var send = qs(root, "[data-ws-send]");
    var disconnect = qs(root, "[data-ws-disconnect]");
    var status = qs(root, "[data-ws-status]");
    var log = qs(root, "[data-comm-log]");
    var target = qs(root, "[data-ws-target]");
    if (!connect || !message) return;
    var socket = null;
    function updateButtons() {
      var open = socket && socket.readyState === 1;
      if (send) send.disabled = !open;
      if (disconnect) disconnect.disabled = !open;
      connect.disabled = Boolean(socket && socket.readyState <= 1);
    }
    function targetUrl() {
      var selected = (path && path.value) || "/echo";
      if (selected.charAt(0) !== "/") selected = "/" + selected;
      return wsBase(ports.ws) + selected;
    }
    function showTarget() { if (target) target.textContent = targetUrl(); }
    if (path) { path.addEventListener("change", showTarget); showTarget(); }
    connect.addEventListener("click", function () {
      if (socket && socket.readyState <= 1) { appendLog(log, "info", "已有连接，先断开"); return; }
      var url = targetUrl();
      setStatus(status, "busy", "连接中…");
      appendLog(log, "info", "连接 " + url);
      try { socket = new WebSocket(url); } catch (error) {
        setStatus(status, "err", "无法连接"); appendLog(log, "err", errorText(error)); updateButtons(); return;
      }
      socket.onopen = function () {
        setStatus(status, "ok", "已连接"); appendLog(log, "info", "WebSocket 已打开"); updateButtons();
      };
      socket.onmessage = function (event) {
        var data = event.data;
        try { data = JSON.parse(event.data); } catch (error) { data = event.data; }
        appendLog(log, "recv", data);
      };
      socket.onerror = function () { appendLog(log, "err", "WebSocket 错误（连接可能被拒绝或已中断）"); };
      socket.onclose = function (event) {
        appendLog(log, "info", "WS 关闭 code=" + event.code + (event.reason ? " reason=" + event.reason : ""));
        setStatus(status, event.wasClean ? "idle" : "err", event.wasClean ? "已断开" : "连接异常断开");
        socket = null; updateButtons();
      };
      updateButtons();
    });
    if (send) send.addEventListener("click", function () {
      if (!socket || socket.readyState !== 1) { appendLog(log, "err", "尚未连接"); return; }
      var payload = message.value || "";
      if (!payload) { appendLog(log, "err", "请输入消息"); return; }
      socket.send(payload); appendLog(log, "send", payload);
    });
    if (disconnect) disconnect.addEventListener("click", function () {
      if (socket && socket.readyState <= 1) socket.close(1000, "client close");
    });
    updateButtons();
  }

  function initSse(root, ports) {
    var path = qs(root, "[data-sse-path]");
    var count = qs(root, "[data-sse-count]");
    var interval = qs(root, "[data-sse-interval]");
    var topic = qs(root, "[data-sse-topic]");
    var start = qs(root, "[data-sse-start]");
    var stop = qs(root, "[data-sse-stop]");
    var status = qs(root, "[data-sse-status]");
    var target = qs(root, "[data-sse-target]");
    var log = qs(root, "[data-comm-log]");
    var source = null;
    function urlOf() {
      var route = (path && path.value) || "/events";
      if (route.charAt(0) !== "/") route = "/" + route;
      var params = [];
      if (count && count.value) params.push("count=" + encodeURIComponent(count.value));
      if (interval && interval.value) params.push("interval_ms=" + encodeURIComponent(interval.value));
      if (topic && topic.value) params.push("topic=" + encodeURIComponent(topic.value));
      return apiBase(ports.sse) + route + (params.length ? "?" + params.join("&") : "");
    }
    function showTarget() { if (target) target.textContent = urlOf(); }
    [path, count, interval, topic].forEach(function (node) { if (node) node.addEventListener("input", showTarget); });
    showTarget();
    function closeSource() {
      if (source) { source.close(); source = null; }
      if (start) start.disabled = false; if (stop) stop.disabled = true;
    }
    if (start) start.addEventListener("click", function () {
      if (source) closeSource();
      var url = urlOf();
      appendLog(log, "info", "打开 EventSource " + url);
      setStatus(status, "busy", "连接中…");
      try { source = new EventSource(url); } catch (error) {
        setStatus(status, "err", "无法打开"); appendLog(log, "err", errorText(error)); return;
      }
      start.disabled = true; if (stop) stop.disabled = false;
      source.onopen = function () { setStatus(status, "ok", "已连接"); appendLog(log, "info", "SSE 连接已打开"); };
      source.onmessage = function (event) {
        var data = event.data;
        try { data = JSON.parse(event.data); } catch (error) { data = event.data; }
        appendLog(log, "recv", data);
      };
      source.onerror = function () {
        if (source && source.readyState === 2) {
          appendLog(log, "err", "SSE 连接已关闭/无法连接");
          setStatus(status, "err", "连接已关闭"); closeSource();
        } else { appendLog(log, "info", "SSE 重连中…"); }
      };
    });
    if (stop) stop.addEventListener("click", function () {
      closeSource(); setStatus(status, "idle", "已停止"); appendLog(log, "info", "已停止 EventSource");
    });
    if (stop) stop.disabled = true;
  }

  function initBackendForm(root, ports, kind) {
    var form = qs(root, "[data-comm-form=" + kind + "]");
    var message = qs(root, "[data-comm-message]");
    var timeout = qs(root, "[data-comm-timeout]");
    var status = qs(root, "[data-comm-status]");
    var log = qs(root, "[data-comm-log]");
    var result = qs(root, "[data-comm-result]");
    var target = qs(root, "[data-comm-target]");
    if (!form) return;
    if (target) target.textContent = target.getAttribute("data-comm-target") || "";
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var text = message ? message.value : "";
      if (!text) { appendLog(log, "err", "请输入消息"); return; }
      var body = { message: text };
      if (timeout && timeout.value) body.timeout_ms = Number(timeout.value);
      var verb = kind.toUpperCase();
      setStatus(status, "busy", "发送中…");
      appendLog(log, "send", verb + " → " + (target ? target.textContent : "") + "\n" + text);
      postJson("/api/comm/" + kind, body).then(function (data) {
        if (data && data.ok) {
          setStatus(status, "ok", "已收到回显");
          appendLog(log, "recv", data.received);
          if (data.rtt_ms !== undefined) appendLog(log, "info", "往返耗时 " + data.rtt_ms + " ms");
        } else {
          setStatus(status, "err", "通信失败");
          appendLog(log, "err", (data && data.error) || "未知错误");
        }
        setResult(result, data);
      }).catch(function (error) {
        setStatus(status, "err", "请求失败");
        appendLog(log, "err", errorText(error));
        setResult(result, "请求失败：" + errorText(error));
      });
    });
  }

  function initMqtt(root, ports) {
    var topic = qs(root, "[data-mqtt-topic]");
    var payload = qs(root, "[data-mqtt-payload]");
    var timeout = qs(root, "[data-mqtt-timeout]");
    var status = qs(root, "[data-mqtt-status]");
    var log = qs(root, "[data-comm-log]");
    var result = qs(root, "[data-mqtt-result]");
    var target = qs(root, "[data-mqtt-target]");
    var mode = null;
    if (target) target.textContent = "127.0.0.1:" + ports.mqtt;
    function run(selected) {
      mode = selected;
      var body = { topic: (topic && topic.value) || "example/demo", payload: (payload && payload.value) || "hello mqtt" };
      if (timeout && timeout.value) body.timeout_ms = Number(timeout.value);
      var label = selected === "roundtrip" ? "订阅+发布+接收" : "仅发布";
      setStatus(status, "busy", "执行中…");
      appendLog(log, "send", "MQTT " + label + " topic=" + body.topic + "\n" + body.payload);
      postJson("/api/comm/mqtt/" + selected, body).then(function (data) {
        if (data && Array.isArray(data.steps)) {
          data.steps.forEach(function (step) { appendLog(log, "info", step); });
        }
        if (data && data.ok) {
          setStatus(status, "ok", selected === "roundtrip" ? "回显成功" : "发布成功");
          if (data.received) appendLog(log, "recv", data.received.topic + "\n" + data.received.payload);
          else appendLog(log, "info", "已发布；broker 会把消息桥接到 ctx.iot（IoT 页面可见）");
        } else {
          setStatus(status, "err", "MQTT 失败");
          appendLog(log, "err", (data && data.error) || "未知错误");
        }
        setResult(result, data);
      }).catch(function (error) {
        setStatus(status, "err", "请求失败"); appendLog(log, "err", errorText(error)); setResult(result, "请求失败：" + errorText(error));
      });
    }
    qsa(root, "[data-mqtt-action]").forEach(function (button) {
      button.addEventListener("click", function () { run(button.getAttribute("data-mqtt-action")); });
    });
  }

  function initIot(root) {
    var devices = qs(root, "[data-iot-devices]");
    var messages = qs(root, "[data-iot-messages]");
    var status = qs(root, "[data-iot-status]");
    var log = qs(root, "[data-comm-log]");
    var registerForm = qs(root, "[data-iot-form=register]");
    var publishForm = qs(root, "[data-iot-form=publish]");
    var auto = qs(root, "[data-iot-auto]");
    var refresh = qs(root, "[data-iot-refresh]");
    var deviceCount = qs(root, "[data-iot-device-count]");
    var messageCount = qs(root, "[data-iot-message-count]");
    var timer = null;
    if (!devices || !messages) return;
    function renderDevices(list) {
      clear(devices);
      if (!list.length) {
        var empty = document.createElement("div"); empty.className = "comm-empty";
        empty.textContent = "暂无设备；可在下方注册模拟设备，或用 MQTT 发布触发桥接设备。";
        devices.appendChild(empty); return;
      }
      list.forEach(function (item) {
        var row = document.createElement("div"); row.className = "comm-device";
        var main = document.createElement("div"); main.className = "comm-device-main";
        var id = document.createElement("span"); id.className = "comm-device-id"; id.textContent = item.id;
        var online = document.createElement("span"); online.className = "comm-online" + (item.online ? "" : " is-off"); online.textContent = item.online ? "在线" : "离线";
        var meta = document.createElement("span"); meta.className = "comm-device-meta";
        meta.textContent = (item.name || "—") + " · " + (item.kind || "device");
        main.appendChild(id); main.appendChild(online); main.appendChild(meta);
        var remove = document.createElement("button"); remove.type = "button"; remove.className = "btn btn-ghost btn-sm"; remove.textContent = "注销";
        remove.addEventListener("click", function () {
          postJson("/api/comm/iot/unregister", { id: item.id }).then(function (data) {
            appendLog(log, "info", "注销设备 " + item.id); renderState(data);
          }).catch(function (error) { setStatus(status, "err", "注销失败"); appendLog(log, "err", errorText(error)); });
        });
        row.appendChild(main); row.appendChild(remove); devices.appendChild(row);
      });
    }
    function renderMessages(list) {
      clear(messages);
      if (!list.length) {
        var empty = document.createElement("div"); empty.className = "comm-empty";
        empty.textContent = "暂无消息；发布 MQTT 消息或在下方向 ctx.iot 发布。";
        messages.appendChild(empty); return;
      }
      list.slice().reverse().forEach(function (item) {
        var row = document.createElement("div"); row.className = "comm-msg";
        var head = document.createElement("div"); head.className = "comm-msg-head";
        var topic = document.createElement("span"); topic.className = "comm-msg-topic"; topic.textContent = item.topic;
        var who = document.createElement("span"); who.textContent = item.device_id ? ("device=" + item.device_id) : "device=—";
        var when = document.createElement("span");
        try { when.textContent = new Date(item.timestamp * 1000).toLocaleTimeString("zh-CN", { hour12: false }); } catch (error) { when.textContent = ""; }
        head.appendChild(topic); head.appendChild(who); head.appendChild(when);
        var body = document.createElement("div"); body.className = "comm-msg-body"; body.textContent = item.payload;
        row.appendChild(head); row.appendChild(body); messages.appendChild(row);
      });
    }
    function renderState(data) {
      if (!data) return;
      renderDevices(data.devices || []);
      renderMessages(data.messages || []);
      if (deviceCount) deviceCount.textContent = String((data.devices || []).length);
      if (messageCount) messageCount.textContent = String((data.messages || []).length);
    }
    function load(quiet) {
      getJson("/api/comm/iot/state").then(function (data) {
        setStatus(status, "ok", "已同步"); renderState(data);
        if (!quiet) appendLog(log, "info", "已刷新：设备 " + (data.devices || []).length + " · 消息 " + (data.messages || []).length);
      }).catch(function (error) {
        setStatus(status, "err", "加载失败"); if (!quiet) appendLog(log, "err", errorText(error));
      });
    }
    if (registerForm) registerForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var id = (qs(registerForm, "[name=id]") || {}).value || "";
      var name = (qs(registerForm, "[name=name]") || {}).value || "";
      var kind = (qs(registerForm, "[name=kind]") || {}).value || "sensor";
      postJson("/api/comm/iot/register", { id: id, name: name, kind: kind }).then(function (data) {
        appendLog(log, "info", "注册设备 " + id + "（kind=" + kind + "）"); setStatus(status, "ok", "设备已注册"); renderState(data);
      }).catch(function (error) { setStatus(status, "err", "注册失败"); appendLog(log, "err", errorText(error)); });
    });
    if (publishForm) publishForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var topic = (qs(publishForm, "[name=topic]") || {}).value || "";
      var payload = (qs(publishForm, "[name=payload]") || {}).value || "";
      var deviceId = (qs(publishForm, "[name=device_id]") || {}).value || "";
      var body = { topic: topic, payload: payload }; if (deviceId) body.device_id = deviceId;
      postJson("/api/comm/iot/publish", body).then(function (data) {
        appendLog(log, "send", "ctx.iot " + topic + "\n" + payload); setStatus(status, "ok", "已发布到 ctx.iot"); renderState(data);
      }).catch(function (error) { setStatus(status, "err", "发布失败"); appendLog(log, "err", errorText(error)); });
    });
    if (refresh) refresh.addEventListener("click", function () { load(false); });
    if (auto) auto.addEventListener("change", function () {
      if (timer) { clearInterval(timer); timer = null; }
      if (auto.checked) timer = setInterval(function () { load(true); }, 1500);
    });
    load(false);
    if (auto && auto.checked) timer = setInterval(function () { load(true); }, 1500);
  }

  ready(function () {
    var root = document.querySelector("[data-comm-page]");
    if (!root) return;
    var page = root.getAttribute("data-comm-page");
    var ports = portsOf(root);
    if (page === "api") initApi(root, ports);
    else if (page === "ws") initWs(root, ports);
    else if (page === "sse") initSse(root, ports);
    else if (page === "tcp") initBackendForm(root, ports, "tcp");
    else if (page === "udp") initBackendForm(root, ports, "udp");
    else if (page === "mqtt") initMqtt(root, ports);
    else if (page === "iot") initIot(root);
  });
})();
