/* H2Code UI behaviours: sidebar (mobile drawer + desktop collapse), nav, dropdown, tabs, dialogs, toasts, tables, copy, forms, passwords. */
(function () {
  "use strict";
  var initialized = false;

  function all(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }

  function closest(node, selector) {
    return node && node.closest ? node.closest(selector) : null;
  }

  var SVG = "http://www.w3.org/2000/svg";
  var ICON_PATHS = {
    success: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zm-13-.8 2.6 2.6L16 9.4",
    error: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM12 7.5v5M12 15.8h.01",
    warning: "M12 3.5 21 19H3zM12 9v4.5M12 16.5h.01",
    help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM9.5 9a2.6 2.6 0 1 1 4.4 1.9c-.9.7-1.9 1.3-1.9 2.6M12 17h.01",
    eye: "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    "eye-off": "M3 3l18 18M10.6 6A9.8 9.8 0 0 1 12 5.8c6 0 9.5 6.2 9.5 6.2a17 17 0 0 1-3.2 3.8M6.4 7.4A17 17 0 0 0 2.5 12S6 18.2 12 18.2c1.5 0 2.8-.4 4-1M9.9 9.9a3 3 0 0 0 4.2 4.2"
  };
  function svgIcon(name, extraClass) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.75");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("class", "icon" + (extraClass ? " " + extraClass : ""));
    svg.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(SVG, "path");
    path.setAttribute("d", ICON_PATHS[name] || ICON_PATHS.help);
    svg.appendChild(path);
    return svg;
  }

  function iconClass(type) {
    if (type === "success") return "success";
    if (type === "error") return "error";
    if (type === "warning") return "warning";
    return "help";
  }

  function toast(message, type, timeout) {
    var root = document.getElementById("toast-root");
    if (!root) return;
    var tone = type || "info";
    var item = document.createElement("div");
    item.className = "toast toast-" + tone;
    item.setAttribute("role", "status");
    var ic = svgIcon(iconClass(tone), "toast-icon");
    var msg = document.createElement("span");
    msg.className = "toast-msg";
    msg.textContent = String(message === undefined ? "" : message);
    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", "关闭提示");
    close.textContent = "×";
    item.appendChild(ic);
    item.appendChild(msg);
    item.appendChild(close);
    root.appendChild(item);
    var remove = function () {
      if (item.parentNode) item.parentNode.removeChild(item);
    };
    close.addEventListener("click", remove);
    window.setTimeout(remove, timeout || 3600);
  }

  function closeDropdowns(except) {
    all("[data-dropdown].is-open").forEach(function (node) {
      if (node !== except) node.classList.remove("is-open");
    });
  }

  var SIDEBAR_KEY = "h2.sidebar.collapsed";

  function sidebarCollapsed() {
    return document.documentElement.getAttribute("data-sidebar-collapsed") === "1";
  }

  function syncSidebarControls(collapsed) {
    all("[data-sidebar-collapse]").forEach(function (button) {
      button.setAttribute("aria-expanded", collapsed ? "false" : "true");
      button.setAttribute("aria-label", "收起侧边栏");
      button.setAttribute("title", "收起侧边栏");
    });
    all("[data-sidebar-expand]").forEach(function (button) {
      button.setAttribute("aria-expanded", collapsed ? "false" : "true");
      button.setAttribute("aria-label", "展开侧边栏");
      button.setAttribute("title", "展开侧边栏");
    });
  }

  function setSidebarCollapsed(collapsed, persist) {
    var root = document.documentElement;
    if (collapsed) root.setAttribute("data-sidebar-collapsed", "1");
    else root.removeAttribute("data-sidebar-collapsed");
    syncSidebarControls(collapsed);
    if (persist) {
      try {
        window.localStorage.setItem(SIDEBAR_KEY, collapsed ? "1" : "0");
      } catch (error) {
        void error;
      }
    }
  }

  function bindSidebar() {
    syncSidebarControls(sidebarCollapsed());
    document.addEventListener("click", function (event) {
      var collapseButton = closest(event.target, "[data-sidebar-collapse], [data-sidebar-expand]");
      if (collapseButton) {
        event.preventDefault();
        setSidebarCollapsed(!collapseButton.hasAttribute("data-sidebar-expand"), true);
        return;
      }
      var toggle = closest(event.target, "[data-sidebar-toggle]");
      if (toggle) {
        document.body.classList.toggle("sidebar-open");
        return;
      }
      if (closest(event.target, "[data-sidebar-close]")) {
        document.body.classList.remove("sidebar-open");
        return;
      }
      if (closest(event.target, ".sidebar .nav-link")) {
        document.body.classList.remove("sidebar-open");
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        document.body.classList.remove("sidebar-open");
        closeDropdowns();
      }
    });
    window.addEventListener("resize", function () {
      if (window.innerWidth > 900) document.body.classList.remove("sidebar-open");
    });
  }

  function bindNav() {
    document.addEventListener("click", function (event) {
      var caret = closest(event.target, "[data-nav-toggle]");
      if (!caret) return;
      event.preventDefault();
      event.stopPropagation();
      var item = closest(caret, ".nav-item");
      if (!item) return;
      var open = item.classList.toggle("is-open");
      caret.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  function bindDropdowns() {
    document.addEventListener("click", function (event) {
      var toggle = closest(event.target, "[data-dropdown-toggle]");
      if (toggle) {
        var dropdown = closest(toggle, "[data-dropdown]");
        if (dropdown) {
          var willOpen = !dropdown.classList.contains("is-open");
          closeDropdowns(dropdown);
          dropdown.classList.toggle("is-open", willOpen);
          toggle.setAttribute("aria-expanded", willOpen ? "true" : "false");
        } else {
          closeDropdowns();
        }
        return;
      }
      if (!closest(event.target, "[data-dropdown]")) closeDropdowns();
    });
  }

  function bindTabs() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-tab]");
      if (!button) return;
      var box = closest(button, "[data-tabs]");
      if (!box) return;
      var key = button.getAttribute("data-tab");
      all("[data-tab]", box).forEach(function (tab) {
        var active = tab === button;
        tab.classList.toggle("is-active", active);
        tab.setAttribute("aria-selected", active ? "true" : "false");
      });
      all("[data-tab-panel]", box).forEach(function (panel) {
        var active = panel.getAttribute("data-tab-panel") === key;
        panel.classList.toggle("is-active", active);
        panel.hidden = !active;
      });
    });
  }

  function bindDialogs() {
    document.addEventListener("click", function (event) {
      var opener = closest(event.target, "[data-modal-open]");
      if (opener) {
        var selector = opener.getAttribute("data-modal-open");
        var dialog = selector ? document.querySelector(selector) : null;
        if (dialog && typeof dialog.showModal === "function") {
          event.preventDefault();
          dialog.showModal();
          var focusable = dialog.querySelector("input, select, textarea, button");
          if (focusable) window.setTimeout(function () { focusable.focus(); }, 20);
        }
        return;
      }
      var closer = closest(event.target, "[data-modal-close]");
      if (closer) {
        var host = closest(closer, "dialog");
        if (host) host.close();
        return;
      }
      if (event.target && event.target.tagName === "DIALOG") {
        var rect = event.target.getBoundingClientRect();
        var inside = event.clientX >= rect.left && event.clientX <= rect.right && event.clientY >= rect.top && event.clientY <= rect.bottom;
        if (!inside) event.target.close();
      }
    });
  }

  function cellValue(row, index) {
    var cell = row.cells[index];
    if (!cell) return "";
    var raw = cell.getAttribute("data-sort");
    if (raw !== null) return raw;
    return (cell.textContent || "").trim();
  }

  function sortTable(table, index, ascending) {
    var body = table.tBodies[0];
    if (!body) return;
    var rows = Array.prototype.slice.call(body.rows).filter(function (row) {
      return !row.querySelector(".table-empty");
    });
    rows.sort(function (left, right) {
      var a = cellValue(left, index);
      var b = cellValue(right, index);
      var na = Number(a);
      var nb = Number(b);
      var result;
      if (a !== "" && b !== "" && !Number.isNaN(na) && !Number.isNaN(nb)) result = na - nb;
      else result = a.localeCompare(b, "zh-CN", { numeric: true });
      return ascending ? result : -result;
    });
    rows.forEach(function (row) { body.appendChild(row); });
  }

  function bindTables() {
    document.addEventListener("click", function (event) {
      var head = closest(event.target, "th[data-sort-key]");
      if (!head) return;
      var table = closest(head, "table");
      if (!table || !table.hasAttribute("data-table-sortable")) return;
      var index = Array.prototype.indexOf.call(head.parentNode.children, head);
      var current = head.getAttribute("aria-sort");
      var ascending = current !== "ascending";
      all("th[data-sort-key]", table).forEach(function (th) { th.removeAttribute("aria-sort"); });
      head.setAttribute("aria-sort", ascending ? "ascending" : "descending");
      sortTable(table, index, ascending);
    });
    document.addEventListener("change", function (event) {
      var master = closest(event.target, "[data-select-all]");
      if (master) {
        var table = closest(master, "table");
        if (!table) return;
        all("[data-row-select]", table).forEach(function (box) { box.checked = master.checked; });
        return;
      }
      var rowBox = closest(event.target, "[data-row-select]");
      if (rowBox) {
        var host = closest(rowBox, "table");
        if (!host) return;
        var boxes = all("[data-row-select]", host);
        var checked = boxes.filter(function (box) { return box.checked; }).length;
        var allBox = host.querySelector("[data-select-all]");
        if (allBox) {
          allBox.checked = boxes.length > 0 && checked === boxes.length;
          allBox.indeterminate = checked > 0 && checked < boxes.length;
        }
      }
    });
  }

  function bindToasts() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-toast]");
      if (!button) return;
      toast(button.getAttribute("data-toast") || "", button.getAttribute("data-toast-tone") || "info");
    });
  }

  function bindCopy() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-copy]");
      if (!button) return;
      var text = button.getAttribute("data-copy") || "";
      var target = button.getAttribute("data-copy-target");
      if (target) {
        var node = document.querySelector(target);
        if (node) text = node.textContent || "";
      }
      var done = function () { toast("已复制到剪贴板", "success", 1800); };
      var fail = function () { toast("复制失败，请手动选择文本", "error"); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(fail);
      } else {
        try {
          var area = document.createElement("textarea");
          area.value = text;
          area.setAttribute("readonly", "readonly");
          area.style.position = "fixed";
          area.style.opacity = "0";
          document.body.appendChild(area);
          area.select();
          var ok = document.execCommand("copy");
          document.body.removeChild(area);
          if (ok) done(); else fail();
        } catch (error) {
          fail();
        }
      }
    });
  }

  function bindPasswords() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-password-toggle]");
      if (!button) return;
      var selector = button.getAttribute("data-password-toggle");
      var input = selector ? document.querySelector(selector) : null;
      if (!input) return;
      var reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      button.setAttribute("aria-label", reveal ? "隐藏密码" : "显示密码");
      button.setAttribute("aria-pressed", reveal ? "true" : "false");
      var glyph = button.querySelector(".icon");
      if (glyph) glyph.replaceWith(svgIcon(reveal ? "eye-off" : "eye"));
    });
  }

  function bindDemoForms() {
    document.addEventListener("submit", function (event) {
      var form = closest(event.target, "form[data-demo-form]");
      if (!form) return;
      event.preventDefault();
      if (typeof form.reportValidity === "function" && !form.reportValidity()) return;
      toast("表单校验通过（示例，未提交到后端）", "success");
    });
  }

  function bindMultiselect() {
    document.addEventListener("change", function (event) {
      var box = closest(event.target, "[data-multiselect]");
      if (!box) return;
      var chosen = all("[data-multiselect-option]", box).filter(function (boxEl) { return boxEl.checked; });
      var summary = box.querySelector("[data-multiselect-summary]");
      if (!summary) return;
      summary.textContent = chosen.length
        ? chosen.map(function (boxEl) { return boxEl.getAttribute("data-label") || boxEl.value; }).join("、")
        : (box.getAttribute("data-placeholder") || "请选择");
    });
  }

  function bindExpandRows() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-expand-row]");
      if (!button) return;
      var row = closest(button, "tr");
      var detail = row ? row.nextElementSibling : null;
      if (!detail || !detail.classList.contains("row-detail")) return;
      var opening = detail.hasAttribute("hidden");
      detail.hidden = !opening;
      button.classList.toggle("is-open", opening);
      button.setAttribute("aria-expanded", opening ? "true" : "false");
    });
  }

  function bindDismiss() {
    document.addEventListener("click", function (event) {
      var button = closest(event.target, "[data-dismiss]");
      if (!button) return;
      var target = closest(button, ".notice, .chip");
      if (target && target.parentNode) target.parentNode.removeChild(target);
    });
  }

  function bindFileInputs() {
    document.addEventListener("change", function (event) {
      var input = closest(event.target, "[data-file-input]");
      if (!input) return;
      var box = closest(input, ".dropzone");
      var label = box ? box.querySelector("[data-file-name]") : null;
      if (!label) return;
      var files = input.files || [];
      label.textContent = files.length ? Array.prototype.map.call(files, function (f) { return f.name; }).join("、") : "尚未选择文件";
    });
  }

  function bindStrength() {
    document.addEventListener("input", function (event) {
      var input = closest(event.target, "[data-strength]");
      if (!input) return;
      var selector = input.getAttribute("data-strength");
      var target = selector ? document.querySelector(selector) : null;
      if (!target) return;
      var value = input.value || "";
      var score = 0;
      if (value.length >= 4) score += 25;
      if (value.length >= 8) score += 25;
      if (/[A-Z]/.test(value) && /[a-z]/.test(value)) score += 25;
      if (/[0-9]/.test(value) && /[^A-Za-z0-9]/.test(value)) score += 25;
      var bar = target.querySelector("span");
      if (bar) bar.style.width = score + "%";
      target.setAttribute("aria-valuenow", String(score));
    });
  }

  function bindBackTop() {
    var button = document.querySelector("[data-backtop]");
    if (!button) return;
    var update = function () {
      button.classList.toggle("is-visible", window.scrollY > 320);
    };
    window.addEventListener("scroll", update, { passive: true });
    update();
    button.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  function bindImages() {
    all("img[data-fallback]").forEach(function (img) {
      img.addEventListener("error", function () {
        img.classList.add("img-broken");
        img.alt = (img.alt || "图片") + "（加载失败）";
      });
    });
  }

  function init() {
    if (initialized) return;
    initialized = true;
    bindSidebar();
    bindNav();
    bindDropdowns();
    bindTabs();
    bindDialogs();
    bindTables();
    bindToasts();
    bindCopy();
    bindPasswords();
    bindDemoForms();
    bindMultiselect();
    bindExpandRows();
    bindDismiss();
    bindFileInputs();
    bindStrength();
    bindBackTop();
    bindImages();
  }

  window.H2UI = { init: init, toast: toast };
})();
