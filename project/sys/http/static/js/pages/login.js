/* Login page: server-rendered form + /api/state and /api/login (default admin auto-seeded). */
(function () {
  "use strict";
  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }
  ready(function () {
    var form = document.querySelector("[data-auth-form]");
    if (!form) return;
    var next = form.getAttribute("data-next") || "/";
    var errorBox = document.getElementById("auth-error");
    var submit = form.querySelector("button[type=submit]");
    var original = submit ? submit.textContent : "登录";

    function safeTarget(raw) {
      try {
        var url = new URL(String(raw || "/"), window.location.origin);
        if (url.origin !== window.location.origin) return "/";
        return url.pathname + url.search + url.hash;
      } catch (error) {
        return "/";
      }
    }

    function showError(message) {
      if (!errorBox) return;
      errorBox.textContent = message;
      errorBox.hidden = false;
    }
    function clearError() {
      if (!errorBox) return;
      errorBox.hidden = true;
      errorBox.textContent = "";
    }
    function setBusy(busy) {
      if (!submit) return;
      submit.disabled = busy;
      submit.classList.toggle("is-loading", busy);
      submit.textContent = busy ? "登录中…" : original;
    }

    if (window.H2API && window.H2API.get) {
      window.H2API.get("/api/state").then(function (state) {
        if (state.authenticated) window.location.assign(safeTarget(next));
      }).catch(function () { /* keep server-rendered form */ });
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearError();
      var username = (form.querySelector("[name=username]") || {}).value || "";
      var password = (form.querySelector("[name=password]") || {}).value || "";
      username = username.trim();
      if (!username) { showError("请输入用户名"); return; }
      if (!password) { showError("请输入密码"); return; }
      setBusy(true);
      window.H2API.post("/api/login", { username: username, password: password, next: next })
        .then(function (data) {
          window.location.assign(safeTarget((data && data.redirect) || next || "/"));
        })
        .catch(function (error) {
          if (error && error.code === "H2-7109") {
            showError("登录尝试过多，请稍后再试");
          } else {
            showError((error && error.message) || "登录失败");
          }
          setBusy(false);
        });
    });
  });
})();
