/* H2Code sidebar boot: restore desktop collapse state before first paint (hot-reload safe). */
(function () {
  "use strict";
  try {
    if (window.localStorage.getItem("h2.sidebar.collapsed") === "1") {
      document.documentElement.setAttribute("data-sidebar-collapsed", "1");
    }
  } catch (error) {
    void error;
  }
})();
