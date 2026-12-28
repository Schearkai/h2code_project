/* H2Code theme boot: light/dark only, default auto follows system; persists explicit choice. */
(function () {
  "use strict";
  var KEY = "h2.theme";
  var MODES = ["auto", "light", "dark"];
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function readMode() {
    try {
      var value = window.localStorage.getItem(KEY);
      if (MODES.indexOf(value) >= 0) return value;
    } catch (error) {
      void error;
    }
    return "auto";
  }

  function resolve(mode) {
    if (mode === "light" || mode === "dark") return mode;
    return media && media.matches ? "dark" : "light";
  }

  function updateSelects(mode) {
    var selects = document.querySelectorAll("[data-theme-select]");
    for (var i = 0; i < selects.length; i += 1) selects[i].value = mode;
    var glyphs = document.querySelectorAll(".theme-picker .icon");
    for (var j = 0; j < glyphs.length; j += 1) {
      var name = mode === "dark" ? "moon" : mode === "light" ? "sun" : "auto";
      glyphs[j].setAttribute("class", "icon icon-" + name);
    }
  }

  function apply(mode, persist) {
    var safe = MODES.indexOf(mode) >= 0 ? mode : "auto";
    var resolved = resolve(safe);
    var root = document.documentElement;
    root.setAttribute("data-theme", resolved);
    root.setAttribute("data-theme-mode", safe);
    if (persist) {
      try {
        if (safe === "auto") window.localStorage.removeItem(KEY);
        else window.localStorage.setItem(KEY, safe);
      } catch (error) {
        void error;
      }
    }
    updateSelects(safe);
    try {
      window.dispatchEvent(
        new CustomEvent("h2:theme-change", { detail: { mode: safe, resolved: resolved } })
      );
    } catch (error) {
      void error;
    }
  }

  function setMode(mode) {
    if (MODES.indexOf(mode) < 0) return;
    apply(mode, true);
  }

  apply(readMode(), false);

  function syncSelects() {
    updateSelects(readMode());
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", syncSelects);
  else syncSelects();

  document.addEventListener("change", function (event) {
    var target = event.target;
    if (target && target.matches && target.matches("[data-theme-select]")) {
      setMode(target.value);
    }
  });

  if (media) {
    var onSystemChange = function () {
      if (readMode() === "auto") apply("auto", false);
      syncSelects();
    };
    if (media.addEventListener) media.addEventListener("change", onSystemChange);
    else if (media.addListener) media.addListener(onSystemChange);
  }

  window.H2Theme = { read: readMode, resolve: resolve, set: setMode, apply: apply, modes: MODES.slice() };
})();
