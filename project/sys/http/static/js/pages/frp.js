/* FRP settings: server form, HTTP/HTTPS/TCP/UDP proxy CRUD, status polling and logs. */
(function () {
  "use strict";

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  ready(function () {
    var api = window.H2API || {};
    var ui = window.H2UI || {};

    var state = {
      config: null,
      status: null,
      logLimit: 20,
      busy: false,
      loading: false,
      pollTimer: null,
      editingId: null,
      deleteTarget: null
    };

    var stateBadge = document.querySelector("[data-frp-state]");
    var stateDot = document.querySelector("[data-frp-state-dot]");
    var stateHint = document.querySelector("[data-frp-state-hint]");
    var statusServer = document.querySelector("[data-frp-status-server]");
    var runIdEl = document.querySelector("[data-frp-run-id]");
    var generationEl = document.querySelector("[data-frp-generation]");
    var statusProxies = document.querySelector("[data-frp-status-proxies]");
    var lastErrorEl = document.querySelector("[data-frp-last-error]");
    var startBtn = document.querySelector("[data-frp-start]");
    var stopBtn = document.querySelector("[data-frp-stop]");
    var reloadBtn = document.querySelector("[data-frp-reload]");
    var refreshBtn = document.querySelector("[data-frp-refresh]");

    var serverForm = document.querySelector("[data-frp-server-form]");
    var serverAddr = document.querySelector("[data-frp-server-addr]");
    var serverPort = document.querySelector("[data-frp-server-port]");
    var tokenInput = document.querySelector("[data-frp-token]");
    var tokenToggle = document.querySelector("[data-frp-token-toggle]");
    var tokenHint = document.querySelector("[data-frp-token-hint]");
    var tlsInput = document.querySelector("[data-frp-tls]");
    var tlsNameInput = document.querySelector("[data-frp-tls-name]");
    var tlsVerifyInput = document.querySelector("[data-frp-tls-verify]");
    var tlsCaInput = document.querySelector("[data-frp-tls-ca]");
    var serverError = document.querySelector("[data-frp-server-error]");
    var serverSave = document.querySelector("[data-frp-server-save]");
    var serverStateEl = document.querySelector("[data-frp-server-state]");

    var proxyCount = document.querySelector("[data-frp-proxy-count]");
    var proxyAdd = document.querySelector("[data-frp-proxy-add]");
    var proxyBody = document.querySelector("[data-frp-proxies]");
    var proxiesEmpty = document.querySelector("[data-frp-proxies-empty]");

    var logLimitSelect = document.querySelector("[data-frp-log-limit]");
    var logBody = document.querySelector("[data-frp-logs]");
    var logsEmpty = document.querySelector("[data-frp-logs-empty]");
    var logsMeta = document.querySelector("[data-frp-logs-meta]");

    var proxyDialog = document.getElementById("frp-proxy-dialog");
    var proxyForm = proxyDialog ? proxyDialog.querySelector("[data-frp-proxy-form]") : null;
    var proxyTitle = document.querySelector("[data-frp-proxy-title]");
    var proxyIdInput = document.querySelector("[data-frp-proxy-id]");
    var proxyName = document.querySelector("[data-frp-proxy-name]");
    var proxyType = document.querySelector("[data-frp-proxy-type]");
    var proxyLocalIp = document.querySelector("[data-frp-proxy-local-ip]");
    var proxyLocalPort = document.querySelector("[data-frp-proxy-local-port]");
    var proxyRemotePort = document.querySelector("[data-frp-proxy-remote-port]");
    var proxyDomains = document.querySelector("[data-frp-proxy-domains]");
    var proxyEnabled = document.querySelector("[data-frp-proxy-enabled]");
    var proxyError = document.querySelector("[data-frp-proxy-error]");
    var proxySubmit = document.querySelector("[data-frp-proxy-submit]");
    var fieldRemote = proxyForm ? proxyForm.querySelector('[data-frp-field="remotePort"]') : null;
    var fieldDomains = proxyForm ? proxyForm.querySelector('[data-frp-field="customDomains"]') : null;

    var deleteDialog = document.getElementById("frp-delete-dialog");
    var deleteName = document.querySelector("[data-frp-delete-name]");
    var deleteError = document.querySelector("[data-frp-delete-error]");
    var deleteConfirm = document.querySelector("[data-frp-delete-confirm]");

    var STATE_TONES = {
      DISABLED: { badge: "badge-neutral", dot: "" },
      CONNECTING: { badge: "badge-info", dot: "is-connecting" },
      ONLINE: { badge: "badge-success", dot: "is-online" },
      RECONNECTING: { badge: "badge-warning", dot: "is-reconnecting" },
      DEGRADED: { badge: "badge-warning", dot: "is-degraded" },
      FAILED: { badge: "badge-danger", dot: "is-failed" }
    };
    var PROXY_TONES = {
      REGISTERED: { badge: "badge-success", label: "已注册" },
      PENDING: { badge: "badge-info", label: "等待注册" },
      FAILED: { badge: "badge-danger", label: "注册失败" },
      DISABLED: { badge: "badge-neutral", label: "已停用" }
    };
    var LEVEL_TONES = {
      DEBUG: "badge-neutral",
      INFO: "badge-info",
      WARN: "badge-warning",
      WARNING: "badge-warning",
      ERROR: "badge-danger",
      CRITICAL: "badge-danger"
    };
    var TYPE_LABELS = { http: "HTTP", https: "HTTPS", tcp: "TCP", udp: "UDP" };

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function icon(name) {
      var tpl = document.getElementById("frp-tpl-" + name);
      if (!tpl) return document.createTextNode("");
      return tpl.content.cloneNode(true);
    }
    function toast(message, tone) {
      if (ui && typeof ui.toast === "function") ui.toast(message, tone || "info");
    }
    function errText(error, fallback) {
      return (error && error.message) || fallback;
    }
    function showError(node, message) {
      if (!node) return;
      node.textContent = message || "";
      node.hidden = !message;
    }
    function clearError(node) {
      if (!node) return;
      node.textContent = "";
      node.hidden = true;
    }
    function formatTime(epoch) {
      var value = Number(epoch) || 0;
      if (!value) return "—";
      return new Date(value * 1000).toLocaleString("zh-CN", { hour12: false });
    }
    function formatLogTime(epoch) {
      var value = Number(epoch) || 0;
      if (!value) return "—";
      var date = new Date(value * 1000);
      function pad(n) { return n < 10 ? "0" + n : String(n); }
      return pad(date.getMonth() + 1) + "-" + pad(date.getDate()) + " " + pad(date.getHours()) + ":" + pad(date.getMinutes()) + ":" + pad(date.getSeconds());
    }
    function iconButton(tone, iconName, title, onClick) {
      var button = el("button", "frp-icon-btn" + (tone === "danger" ? " is-danger" : ""));
      button.type = "button";
      button.title = title;
      button.setAttribute("aria-label", title);
      button.appendChild(icon(iconName));
      button.addEventListener("click", onClick);
      return button;
    }

    // -- busy / actions --------------------------------------------------
    function updateActionButtons() {
      var status = state.status || {};
      var running = !!status.running;
      var configured = !!status.configured;
      if (startBtn) startBtn.disabled = state.busy || running || !configured;
      if (stopBtn) stopBtn.disabled = state.busy || (!running && status.state !== "FAILED");
      if (reloadBtn) reloadBtn.disabled = state.busy || !configured;
      if (serverSave) serverSave.disabled = state.busy;
      if (proxyAdd) proxyAdd.disabled = state.busy;
      if (refreshBtn) refreshBtn.disabled = state.busy || state.loading;
      if (proxySubmit) proxySubmit.disabled = state.busy;
      if (deleteConfirm) deleteConfirm.disabled = state.busy;
    }
    function setBusy(busy) {
      state.busy = !!busy;
      updateActionButtons();
    }

    // -- render status ---------------------------------------------------
    function renderStatus(status) {
      var data = status || {};
      state.status = data;
      var tone = STATE_TONES[data.state] || STATE_TONES.DISABLED;
      if (stateBadge) {
        stateBadge.textContent = data.state || "DISABLED";
        stateBadge.className = "badge " + tone.badge;
      }
      if (stateDot) stateDot.className = "frp-state-dot " + tone.dot;
      if (stateHint) {
        stateHint.hidden = false;
        if (data.state === "FAILED") stateHint.textContent = "连接失败";
        else if (data.running) stateHint.textContent = "运行中";
        else if (data.configured) stateHint.textContent = "未运行";
        else stateHint.textContent = "未配置";
      }
      var summary = data.summary || {};
      if (statusServer) {
        statusServer.textContent = summary.configured
          ? summary.serverAddr + ":" + summary.serverPort + (summary.tls ? " · TLS" : " · 明文") +
            (data.serverVersion ? " · frps " + data.serverVersion : "")
          : "未配置";
      }
      if (runIdEl) runIdEl.textContent = data.runId || "—";
      if (generationEl) generationEl.textContent = data.generation != null ? String(data.generation) : "—";
      var proxyStates = data.proxies || {};
      var names = Object.keys(proxyStates);
      var registered = names.filter(function (name) { return proxyStates[name].state === "REGISTERED"; }).length;
      if (statusProxies) {
        if (names.length) statusProxies.textContent = registered + "/" + names.length + " 已注册";
        else statusProxies.textContent = summary.configured ? "0 个代理" : "—";
      }
      if (lastErrorEl) {
        lastErrorEl.textContent = data.lastError || "";
        lastErrorEl.hidden = !data.lastError;
      }
      updateActionButtons();
    }

    // -- server form -----------------------------------------------------
    function resetTokenVisibility() {
      if (!tokenInput || !tokenToggle) return;
      tokenInput.type = "password";
      tokenToggle.textContent = "显示";
      tokenToggle.setAttribute("aria-label", "显示 Token");
    }
    function renderServer(server) {
      var value = server || {};
      if (serverAddr) serverAddr.value = value.serverAddr || "";
      if (serverPort) serverPort.value = value.serverPort != null ? value.serverPort : 7000;
      if (tlsInput) tlsInput.checked = value.tls !== false;
      if (tlsNameInput) tlsNameInput.value = value.tlsServerName || "";
      if (tlsVerifyInput) tlsVerifyInput.checked = value.tlsVerify === true;
      if (tlsCaInput) tlsCaInput.value = value.tlsCa || "";
      if (tokenInput) tokenInput.value = "";
      if (tokenHint) {
        tokenHint.textContent = value.tokenSet
          ? "已保存 Token（不回显）；留空保持不变。"
          : "尚未设置 Token；首次配置必填。";
      }
      if (serverStateEl) {
        serverStateEl.textContent = value.serverAddr
          ? "已保存：" + value.serverAddr + ":" + value.serverPort
          : "尚未配置";
      }
      resetTokenVisibility();
      clearError(serverError);
    }

    function renderConfig(config) {
      state.config = config || {};
      renderServer(state.config.server || {});
      renderProxies();
    }

    // -- proxies ---------------------------------------------------------
    function proxyStatusEntry(proxy) {
      var states = (state.status && state.status.proxies) || {};
      var entry = states[proxy.name];
      if (entry && entry.state) return entry;
      return { state: proxy.enabled ? "PENDING" : "DISABLED", lastError: null };
    }
    function renderProxies() {
      if (!proxyBody) return;
      var proxies = (state.config && state.config.proxies) || [];
      if (proxyCount) proxyCount.textContent = String(proxies.length);
      if (proxiesEmpty) proxiesEmpty.hidden = proxies.length > 0;
      proxyBody.replaceChildren();
      proxies.forEach(function (proxy) {
        var row = el("tr");
        row.setAttribute("data-frp-proxy-row", proxy.id || proxy.name);

        var typeCell = el("td");
        var typeBadge = el("span", "frp-type-badge frp-type-" + proxy.type, TYPE_LABELS[proxy.type] || proxy.type);
        typeCell.appendChild(typeBadge);
        row.appendChild(typeCell);

        var nameCell = el("td");
        nameCell.appendChild(el("span", "frp-proxy-name", proxy.name));
        if (!proxy.enabled) nameCell.appendChild(el("span", "frp-proxy-sub", "已停用（不注册）"));
        row.appendChild(nameCell);

        var localCell = el("td");
        localCell.appendChild(el("code", "frp-mono", (proxy.localIP || "127.0.0.1") + ":" + proxy.localPort));
        row.appendChild(localCell);

        var remoteCell = el("td");
        if (proxy.type === "http" || proxy.type === "https") {
          var domains = el("div", "frp-domains");
          (proxy.customDomains || []).forEach(function (domain) {
            domains.appendChild(el("span", "frp-domain", domain));
          });
          remoteCell.appendChild(domains);
        } else {
          remoteCell.appendChild(el("code", "frp-mono", proxy.remotePort != null ? proxy.remotePort : "—"));
        }
        row.appendChild(remoteCell);

        var stateCell = el("td");
        var entry = proxyStatusEntry(proxy);
        var proxyTone = PROXY_TONES[entry.state] || PROXY_TONES.PENDING;
        stateCell.appendChild(el("span", "badge " + proxyTone.badge, proxyTone.label));
        if (entry.lastError) {
          var err = el("span", "frp-proxy-sub", entry.lastError);
          err.title = entry.lastError;
          stateCell.appendChild(err);
        }
        row.appendChild(stateCell);

        var actionCell = el("td");
        var actions = el("div", "frp-actions");
        actions.appendChild(iconButton("", "edit", "编辑代理", function () { openProxyDialog(proxy); }));
        actions.appendChild(iconButton("danger", "trash", "删除代理", function () { openDeleteDialog(proxy); }));
        actionCell.appendChild(actions);
        row.appendChild(actionCell);
        proxyBody.appendChild(row);
      });
    }

    // -- logs ------------------------------------------------------------
    function renderLogs() {
      if (!logBody) return;
      var data = state.status || {};
      var logs = Array.isArray(data.logs) ? data.logs : [];
      var total = Number(data.logTotal) || logs.length;
      var limit = state.logLimit || 20;
      var shown = logs.slice(-limit).reverse();
      logBody.replaceChildren();
      shown.forEach(function (entry) {
        var row = el("tr");
        row.appendChild(el("td", "", formatLogTime(entry.ts)));
        var levelCell = el("td");
        levelCell.appendChild(el("span", "badge " + (LEVEL_TONES[entry.level] || "badge-neutral"), entry.level || "INFO"));
        row.appendChild(levelCell);
        row.appendChild(el("td", "", entry.event || "—"));
        row.appendChild(el("td", "", entry.message || ""));
        logBody.appendChild(row);
      });
      if (logsEmpty) logsEmpty.hidden = logs.length > 0;
      if (logsMeta) {
        logsMeta.textContent = logs.length
          ? "显示最近 " + Math.min(limit, logs.length) + " 条 / 共 " + total + " 条"
          : "暂无日志";
      }
      if (logLimitSelect) logLimitSelect.value = String(limit);
    }

    // -- load / poll -----------------------------------------------------
    function schedulePolls() {
      window.setTimeout(pollStatus, 400);
      window.setTimeout(pollStatus, 1300);
      window.setTimeout(pollStatus, 2600);
    }
    function applyPayload(data) {
      if (data.status) renderStatus(data.status);
      if (data.server) renderConfig({ server: data.server, proxies: data.proxies || [] });
      else if (data.proxies) renderConfig({ server: (state.config && state.config.server) || {}, proxies: data.proxies });
      renderLogs();
      schedulePolls();
    }
    function loadAll() {
      if (state.loading || state.busy) return;
      state.loading = true;
      updateActionButtons();
      Promise.all([api.get("/api/frp/config"), api.get("/api/frp/status")]).then(function (results) {
        state.loading = false;
        state.status = results[1] || {};
        renderStatus(state.status);
        renderConfig(results[0] || { server: {}, proxies: [] });
        renderLogs();
      }).catch(function (error) {
        state.loading = false;
        updateActionButtons();
        toast(errText(error, "加载 FRP 配置失败"), "danger");
        if (lastErrorEl) {
          lastErrorEl.textContent = errText(error, "加载 FRP 配置失败");
          lastErrorEl.hidden = false;
        }
      });
    }
    function pollStatus() {
      if (state.loading || state.busy || document.visibilityState === "hidden") return;
      api.get("/api/frp/status").then(function (data) {
        renderStatus(data);
        renderProxies();
        renderLogs();
      }).catch(function () {});
    }
    function startPolling() {
      if (state.pollTimer) window.clearInterval(state.pollTimer);
      state.pollTimer = window.setInterval(pollStatus, 3000);
    }

    // -- server save -----------------------------------------------------
    if (serverForm) {
      serverForm.addEventListener("submit", function (event) {
        event.preventDefault();
        if (state.busy) return;
        clearError(serverError);
        var addr = serverAddr ? serverAddr.value.trim() : "";
        var portRaw = serverPort ? serverPort.value.trim() : "";
        var port = Number(portRaw);
        if (!addr) { showError(serverError, "请填写服务器地址"); return; }
        if (!portRaw || !Number.isInteger(port) || port < 1 || port > 65535) {
          showError(serverError, "服务器端口必须是 1..65535 的整数");
          return;
        }
        var payload = {
          serverAddr: addr,
          serverPort: port,
          tls: tlsInput ? tlsInput.checked : true,
          tlsVerify: tlsVerifyInput ? tlsVerifyInput.checked : false,
          tlsCa: tlsCaInput ? tlsCaInput.value.trim() : "",
          tlsServerName: tlsNameInput ? tlsNameInput.value.trim() : ""
        };
        if (tokenInput && tokenInput.value !== "") payload.token = tokenInput.value;
        setBusy(true);
        api.post("/api/frp/server", payload).then(function (data) {
          setBusy(false);
          applyPayload(data);
          if (data.applied) toast("服务器设置已保存并生效", "success");
          else if (data.applyError) toast("已保存，但应用失败：" + data.applyError, "warning");
          else toast("服务器设置已保存", "success");
        }).catch(function (error) {
          setBusy(false);
          showError(serverError, errText(error, "保存服务器设置失败"));
          toast(errText(error, "保存服务器设置失败"), "danger");
        });
      });
    }

    // -- proxy dialog ----------------------------------------------------
    function syncProxyFields() {
      var type = proxyType ? proxyType.value : "http";
      var isPort = type === "tcp" || type === "udp";
      if (fieldRemote) fieldRemote.hidden = !isPort;
      if (fieldDomains) fieldDomains.hidden = isPort;
    }
    function openProxyDialog(proxy) {
      if (!proxyDialog || !proxyForm) return;
      state.editingId = proxy ? proxy.id || null : null;
      if (proxyTitle) proxyTitle.textContent = proxy ? "编辑代理" : "新增代理";
      if (proxyIdInput) proxyIdInput.value = proxy && proxy.id ? proxy.id : "";
      if (proxyName) proxyName.value = proxy ? proxy.name || "" : "";
      if (proxyType) proxyType.value = proxy ? proxy.type || "http" : "http";
      if (proxyLocalIp) proxyLocalIp.value = proxy ? proxy.localIP || "127.0.0.1" : "127.0.0.1";
      if (proxyLocalPort) proxyLocalPort.value = proxy && proxy.localPort != null ? proxy.localPort : "";
      if (proxyRemotePort) proxyRemotePort.value = proxy && proxy.remotePort != null ? proxy.remotePort : "";
      if (proxyDomains) proxyDomains.value = proxy && Array.isArray(proxy.customDomains) ? proxy.customDomains.join("\n") : "";
      if (proxyEnabled) proxyEnabled.checked = proxy ? proxy.enabled !== false : true;
      syncProxyFields();
      clearError(proxyError);
      proxyDialog.showModal();
      if (proxyName) proxyName.focus();
    }
    if (proxyType) proxyType.addEventListener("change", syncProxyFields);
    if (proxyAdd) proxyAdd.addEventListener("click", function () { openProxyDialog(null); });
    if (proxyForm) {
      proxyForm.addEventListener("submit", function (event) {
        event.preventDefault();
        if (state.busy) return;
        clearError(proxyError);
        var type = proxyType ? proxyType.value : "http";
        var name = proxyName ? proxyName.value.trim() : "";
        var localIp = proxyLocalIp ? proxyLocalIp.value.trim() || "127.0.0.1" : "127.0.0.1";
        var localPortRaw = proxyLocalPort ? proxyLocalPort.value.trim() : "";
        var localPort = Number(localPortRaw);
        if (!name) { showError(proxyError, "请填写代理名称"); return; }
        if (!/^[A-Za-z0-9_.:-]{1,64}$/.test(name)) {
          showError(proxyError, "名称需为 1..64 位字母、数字、_ . : -");
          return;
        }
        if (!localPortRaw || !Number.isInteger(localPort) || localPort < 1 || localPort > 65535) {
          showError(proxyError, "本地端口必须是 1..65535 的整数");
          return;
        }
        var payload = {
          name: name,
          type: type,
          localIP: localIp,
          localPort: localPort,
          enabled: proxyEnabled ? proxyEnabled.checked : true
        };
        if (state.editingId) payload.id = state.editingId;
        if (type === "tcp" || type === "udp") {
          var remoteRaw = proxyRemotePort ? proxyRemotePort.value.trim() : "";
          var remotePort = Number(remoteRaw);
          if (!remoteRaw || !Number.isInteger(remotePort) || remotePort < 1 || remotePort > 65535) {
            showError(proxyError, "远端端口必须是 1..65535 的整数");
            return;
          }
          payload.remotePort = remotePort;
        } else {
          var domainsRaw = proxyDomains ? proxyDomains.value : "";
          var domains = domainsRaw.split(/[\s,]+/).map(function (item) { return item.trim(); }).filter(function (item) { return item; });
          if (!domains.length) { showError(proxyError, "请至少填写一个自定义域名"); return; }
          payload.customDomains = domains;
        }
        setBusy(true);
        api.post("/api/frp/proxy/save", payload).then(function (data) {
          setBusy(false);
          if (proxyDialog) proxyDialog.close();
          applyPayload(data);
          if (data.applied) toast("代理已保存并生效", "success");
          else if (data.applyError) toast("代理已保存，但应用失败：" + data.applyError, "warning");
          else toast("代理已保存", "success");
        }).catch(function (error) {
          setBusy(false);
          showError(proxyError, errText(error, "保存代理失败"));
        });
      });
    }

    // -- delete dialog ---------------------------------------------------
    function openDeleteDialog(proxy) {
      if (!deleteDialog || !proxy) return;
      state.deleteTarget = proxy;
      if (deleteName) deleteName.textContent = proxy.name;
      clearError(deleteError);
      deleteDialog.showModal();
      if (deleteConfirm) deleteConfirm.focus();
    }
    if (deleteConfirm) {
      deleteConfirm.addEventListener("click", function () {
        if (state.busy || !state.deleteTarget) return;
        clearError(deleteError);
        var target = state.deleteTarget;
        setBusy(true);
        api.post("/api/frp/proxy/delete", { id: target.id }).then(function (data) {
          setBusy(false);
          if (deleteDialog) deleteDialog.close();
          state.deleteTarget = null;
          applyPayload(data);
          toast("代理已删除并重载", "success");
        }).catch(function (error) {
          setBusy(false);
          showError(deleteError, errText(error, "删除代理失败"));
        });
      });
    }

    // -- start / stop / reload -------------------------------------------
    function control(path, label) {
      if (state.busy) return;
      setBusy(true);
      api.post(path, {}).then(function (data) {
        setBusy(false);
        applyPayload(data);
        var nextState = (data.status && data.status.state) || "";
        toast(label + (nextState ? "：" + nextState : "成功"), nextState === "FAILED" ? "warning" : "success");
      }).catch(function (error) {
        setBusy(false);
        toast(errText(error, label + "失败"), "danger");
        pollStatus();
      });
    }
    if (startBtn) startBtn.addEventListener("click", function () { control("/api/frp/start", "已启动"); });
    if (stopBtn) stopBtn.addEventListener("click", function () { control("/api/frp/stop", "已停止"); });
    if (reloadBtn) reloadBtn.addEventListener("click", function () { control("/api/frp/reload", "已重载"); });
    if (refreshBtn) refreshBtn.addEventListener("click", function () { loadAll(); });
    if (logLimitSelect) {
      logLimitSelect.addEventListener("change", function () {
        state.logLimit = Number(logLimitSelect.value) || 20;
        renderLogs();
      });
    }
    if (tokenToggle && tokenInput) {
      tokenToggle.addEventListener("click", function () {
        var show = tokenInput.type === "password";
        tokenInput.type = show ? "text" : "password";
        tokenToggle.textContent = show ? "隐藏" : "显示";
        tokenToggle.setAttribute("aria-label", show ? "隐藏 Token" : "显示 Token");
      });
    }

    updateActionButtons();
    loadAll();
    startPolling();
  });
})();
