/* H2Code app entry: start shared UI behaviours. */
(function () {
  "use strict";
  function start() {
    if (window.H2UI && typeof window.H2UI.init === "function") window.H2UI.init();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
