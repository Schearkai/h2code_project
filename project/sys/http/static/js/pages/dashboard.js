/* Dashboard: project reload buttons via existing /api/projects/reload. */
(function () {
  "use strict";
  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }
  ready(function () {
    function bind(button, project) {
      button.addEventListener("click", function () {
        if (button.disabled) return;
        if (project === "all" && !window.confirm("重载全部项目？sys 自身会在响应后重启。")) return;
        var original = button.textContent;
        button.disabled = true;
        button.classList.add("is-loading");
        button.textContent = "重载中…";
        window.H2API.post("/api/projects/reload", { project: project }).then(function () {
          window.H2UI.toast(project === "all" ? "已提交全部重载，页面将刷新" : "已提交重载：" + project, "success");
          window.setTimeout(function () { window.location.reload(); }, project === "all" ? 1600 : 700);
        }).catch(function (error) {
          window.H2UI.toast((error && error.message) || "重载失败", "error");
          button.disabled = false;
          button.classList.remove("is-loading");
          button.textContent = original;
        });
      });
    }
    Array.prototype.forEach.call(document.querySelectorAll("[data-reload-project]"), function (button) {
      bind(button, button.getAttribute("data-reload-project") || "");
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-reload-all]"), function (button) {
      bind(button, "all");
    });
  });
})();
(function () {
  "use strict";
  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }
  ready(function () {
    var debugButton = document.getElementById("system-debug-button");
    var serviceButton = document.getElementById("system-service-button");
    var debugState = document.getElementById("system-debug-state");
    var serviceState = document.getElementById("system-service-state");
    if (!debugButton || !serviceButton || !debugState || !serviceState) return;
    var current = { debug: false, service: null };
    function errorText(error) {
      return (error && error.message) || "操作失败";
    }
    function setButton(button, label) {
      button.textContent = label;
      button.disabled = false;
    }
    function serviceLabel() {
      var service = current.service;
      if (!service || !service.supported) return "当前系统不支持";
      if (!service.installed) return "未注册";
      return service.active === true ? "已注册 · 运行中" : "已注册";
    }
    function apply(data) {
      if (!data) return;
      var debug = !!data.debug;
      current.debug = debug;
      current.service = data.service || null;
      debugState.textContent = debug ? "已开启" : "已关闭";
      debugState.title = debug ? "含 INFO/DEBUG 落库" : "仅 WARNING 及以上落库";
      setButton(debugButton, debug ? "关闭 Debug" : "开启 Debug");
      var service = current.service;
      serviceState.textContent = serviceLabel();
      serviceState.title = service && service.supported
        ? "机制：" + service.method + " · " + service.service
          + (service.needs_admin ? " · 需要管理员授权" : "")
        : ((service && service.detail) || "仅支持 macOS / Linux systemd / Windows 计划任务");
      if (!service || !service.supported) {
        serviceButton.textContent = "不可用";
        serviceButton.disabled = true;
      } else {
        setButton(serviceButton, service.installed ? "卸载开机守护" : "注册开机守护");
      }
    }
    function load() {
      window.H2API.get("/api/system/control").then(apply).catch(function (error) {
        debugState.textContent = "读取失败";
        serviceState.textContent = "读取失败";
        window.H2UI.toast(errorText(error), "error");
      });
    }
    debugButton.addEventListener("click", function () {
      if (debugButton.disabled) return;
      var enable = !current.debug;
      debugButton.disabled = true;
      debugButton.textContent = "处理中…";
      window.H2API.post("/api/system/control", { action: "set_debug", enabled: enable }).then(function (data) {
        apply(data);
        window.H2UI.toast((data && data.message) || "调试模式已切换", "success");
      }).catch(function (error) {
        window.H2UI.toast(errorText(error), "error");
        setButton(debugButton, current.debug ? "关闭 Debug" : "开启 Debug");
      });
    });
    serviceButton.addEventListener("click", function () {
      var service = current.service;
      if (!service || !service.supported || serviceButton.disabled) return;
      var install = !service.installed;
      var message = install
        ? "注册系统级开机守护？只写下次开机自启配置，不停止当前运行实例；可能需要管理员授权。"
        : "卸载系统级开机守护？当前运行实例不会停止，下次开机不再自动启动；可能需要管理员授权。";
      if (!window.confirm(message)) return;
      serviceButton.disabled = true;
      serviceButton.textContent = install ? "注册中…" : "卸载中…";
      window.H2API.post("/api/system/control", {
        action: install ? "install_service" : "uninstall_service"
      }).then(function (data) {
        apply(data);
        window.H2UI.toast((data && data.message) || (install ? "已注册开机守护" : "已卸载开机守护"), "success");
      }).catch(function (error) {
        window.H2UI.toast(errorText(error), "error");
        if (current.service && current.service.supported) {
          setButton(serviceButton, current.service.installed ? "卸载开机守护" : "注册开机守护");
        }
      });
    });
    load();
  });
})();

