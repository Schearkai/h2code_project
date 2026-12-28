/* Project market page: live remote list, local install state, update reminders, dialog and install. */
(function () {
  "use strict";

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  ready(function () {
    var api = window.H2API || {};
    var ui = window.H2UI || {};
    var listEl = document.querySelector("[data-market-list]");
    var statusEl = document.querySelector("[data-market-status]");
    var summaryEl = document.querySelector("[data-market-summary]");
    var errorEl = document.querySelector("[data-market-error]");
    var updateBannerEl = document.querySelector("[data-market-update-banner]");
    var dialog = document.getElementById("market-install-dialog");
    var installConfirm = dialog ? dialog.querySelector("[data-market-install-confirm]") : null;
    var readmeDialog = document.getElementById("market-readme-dialog");
    var readmeTitleEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-title]") : null;
    var readmeMetaEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-meta]") : null;
    var readmeFileEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-file]") : null;
    var readmeStatusEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-status]") : null;
    var readmeErrorEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-error]") : null;
    var readmeRetryEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-retry]") : null;
    var readmeBodyEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-body]") : null;
    var readmeContentEl = readmeDialog ? readmeDialog.querySelector("[data-market-readme-content]") : null;
    var readmeTarget = null;
    var readmeOpener = null;
    var readmeRequestId = 0;
    var itemsById = {};
    var installTarget = null;
    var loading = false;
    var installing = false;
    var updating = false;
    var hasData = false;

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function closest(node, selector) {
      return node && node.closest ? node.closest(selector) : null;
    }
    function icon(name) {
      var tpl = document.getElementById("market-tpl-" + name);
      if (!tpl || !tpl.content) return document.createTextNode("");
      return tpl.content.cloneNode(true);
    }
    function toast(message, tone) {
      if (ui && typeof ui.toast === "function") ui.toast(message, tone || "info");
      else window.alert(message);
    }
    function errorText(error, fallback) {
      var message = (error && error.message) || fallback || "操作失败";
      var labels = {
        "Permission denied": "没有权限（仅 system 角色可访问项目市场）",
        "Authentication required": "登录已失效，请重新登录",
        "Session expired": "会话已过期，请重新登录",
        "Invalid HTTP request": "请求无效",
        "Method not allowed": "请求方法不支持"
      };
      return labels[message] || message;
    }
    function setStatus(text) {
      if (statusEl) statusEl.textContent = text || "";
    }
    function setSummary(text) {
      if (summaryEl) summaryEl.textContent = text || "";
    }
    function clearError() {
      if (!errorEl) return;
      errorEl.hidden = true;
      errorEl.textContent = "";
    }
    function showError(message) {
      if (!errorEl) return;
      errorEl.textContent = message || "操作失败";
      errorEl.hidden = false;
    }
    function setRefreshDisabled(disabled) {
      Array.prototype.forEach.call(document.querySelectorAll("[data-market-refresh]"), function (button) {
        button.disabled = !!disabled;
        button.classList.toggle("is-loading", !!disabled);
      });
    }
    function setStat(selector, value) {
      var host = document.querySelector(selector);
      var node = host ? host.querySelector(".stat-value") : null;
      if (node) node.textContent = String(value);
    }
    function setStats(remote, installed, updates) {
      setStat("[data-market-stat-remote]", remote);
      setStat("[data-market-stat-installed]", installed);
      setStat("[data-market-stat-updates]", updates);
    }
    function formatSize(value) {
      var size = Number(value);
      if (!isFinite(size) || size <= 0) return "";
      if (size < 1024) return size + " B";
      if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
      return (size / (1024 * 1024)).toFixed(2) + " MB";
    }
    function timeText() {
      try {
        return new Date().toLocaleTimeString("zh-CN", { hour12: false });
      } catch (error) {
        return "";
      }
    }
    function versionText(value) {
      var text = String(value === undefined || value === null ? "" : value).trim();
      if (!text) return "未知";
      return text.charAt(0).toLowerCase() === "v" ? text : "v" + text;
    }
    function badge(label, tone) {
      return el("span", "badge badge-" + (tone || "neutral"), label);
    }
    function chip(label, value, iconName, mono) {
      var node = el("span", "chip");
      if (iconName) node.appendChild(icon(iconName));
      if (label) node.appendChild(el("span", "", label + " "));
      node.appendChild(el("span", mono ? "mono" : "", value));
      return node;
    }
    function emptyState(title, description, retry, iconName) {
      var box = el("div", "empty");
      box.appendChild(icon(iconName || "package"));
      box.appendChild(el("span", "empty-title", title));
      if (description) box.appendChild(el("span", "empty-hint", description));
      if (retry) {
        var actions = el("div", "ui-actions ui-actions-center");
        var button = el("button", "btn btn-secondary btn-sm");
        button.type = "button";
        button.setAttribute("data-market-refresh", "");
        button.appendChild(icon("refresh"));
        button.appendChild(document.createTextNode("重新加载"));
        actions.appendChild(button);
        box.appendChild(actions);
      }
      return box;
    }
    // Whitelist DOM rebuild for README HTML: only allow-listed tags/classes/URLs are created.
    var README_BLOCKED_TAGS = {
      SCRIPT: 1, STYLE: 1, IFRAME: 1, OBJECT: 1, EMBED: 1, FORM: 1, INPUT: 1, BUTTON: 1,
      TEXTAREA: 1, SELECT: 1, SVG: 1, MATH: 1, VIDEO: 1, AUDIO: 1, CANVAS: 1, LINK: 1,
      META: 1, TEMPLATE: 1, NOSCRIPT: 1, BASE: 1
    };
    var README_ALLOWED_TAGS = {
      H1: 1, H2: 1, H3: 1, H4: 1, H5: 1, H6: 1, P: 1, UL: 1, OL: 1, LI: 1, PRE: 1,
      CODE: 1, BLOCKQUOTE: 1, A: 1, STRONG: 1, EM: 1, B: 1, I: 1, DEL: 1, HR: 1,
      BR: 1, TABLE: 1, THEAD: 1, TBODY: 1, TR: 1, TH: 1, TD: 1, IMG: 1, SPAN: 1, DIV: 1
    };
    var README_CLASSES = {
      DIV: { "md-code": 1, "md-code-bar": 1, "md-table-wrap": 1 },
      TABLE: { "md-table": 1 },
      A: { "md-anchor": 1 }
    };
    var README_SECTION_ID = /^section-\d{1,6}$/;
    var README_LANGUAGE_CLASS = /^language-[A-Za-z0-9_+-]{1,24}$/;
    var README_ANCHOR_HREF = /^#[A-Za-z0-9_-]{1,80}$/;
    var README_MAILTO_HREF = /^mailto:[^\s"'<>\\]+$/i;
    var README_EXTERNAL_URL = /^https?:\/\/[^\s"'<>\\]+$/i;
    var README_UNSAFE_CHARS = /[\u0000-\u0020\u007f"'<>\\]/;

    function readmeSafeUrl(raw, allowAnchor, allowMail) {
      var value = String(raw === undefined || raw === null ? "" : raw).trim();
      if (!value || README_UNSAFE_CHARS.test(value)) return "";
      if (README_EXTERNAL_URL.test(value)) return value;
      if (allowAnchor && README_ANCHOR_HREF.test(value)) return value;
      if (allowMail && README_MAILTO_HREF.test(value)) return value;
      return "";
    }
    function readmeAllowedClass(tag, child) {
      var allowed = README_CLASSES[tag];
      if (!allowed || !child.classList) return "";
      for (var i = 0; i < child.classList.length; i += 1) {
        var name = child.classList[i];
        if (allowed[name]) return name;
      }
      return "";
    }
    function appendReadmeNodes(parent, source, stats) {
      for (var child = source.firstChild; child; child = child.nextSibling) {
        if (child.nodeType === 3) {
          parent.appendChild(document.createTextNode(child.nodeValue || ""));
          continue;
        }
        if (child.nodeType !== 1) continue;
        var tag = String(child.tagName || "").toUpperCase();
        if (README_BLOCKED_TAGS[tag]) continue;
        if (!README_ALLOWED_TAGS[tag]) {
          appendReadmeNodes(parent, child, stats);
          continue;
        }
        if (tag === "IMG") {
          var src = readmeSafeUrl(child.getAttribute("src"), false, false);
          if (!src) continue;
          var img = document.createElement("img");
          img.setAttribute("src", src);
          img.setAttribute("alt", String(child.getAttribute("alt") || "").slice(0, 300));
          img.setAttribute("loading", "lazy");
          img.setAttribute("decoding", "async");
          img.setAttribute("referrerpolicy", "no-referrer");
          parent.appendChild(img);
          stats.elements += 1;
          continue;
        }
        if (tag === "A") {
          var href = readmeSafeUrl(child.getAttribute("href"), true, true);
          if (!href) {
            appendReadmeNodes(parent, child, stats);
            continue;
          }
          var link = document.createElement("a");
          link.setAttribute("href", href);
          if (README_EXTERNAL_URL.test(href)) {
            link.setAttribute("target", "_blank");
            link.setAttribute("rel", "noopener noreferrer");
          } else if (href.charAt(0) === "#") {
            link.setAttribute("data-market-readme-anchor", href.slice(1));
          }
          var linkClass = readmeAllowedClass(tag, child);
          if (linkClass) link.className = linkClass;
          if (linkClass === "md-anchor") link.setAttribute("aria-label", "链接到本节");
          parent.appendChild(link);
          appendReadmeNodes(link, child, stats);
          stats.elements += 1;
          continue;
        }
        if (tag === "BR" || tag === "HR") {
          parent.appendChild(document.createElement(tag.toLowerCase()));
          stats.elements += 1;
          continue;
        }
        var node = document.createElement(tag.toLowerCase());
        if (tag === "DIV" || tag === "TABLE") {
          var nodeClass = readmeAllowedClass(tag, child);
          if (nodeClass) node.className = nodeClass;
        } else if (tag === "CODE") {
          var codeClass = String(child.getAttribute("class") || "");
          if (README_LANGUAGE_CLASS.test(codeClass)) node.className = codeClass;
        } else if (
          tag === "H1" || tag === "H2" || tag === "H3" ||
          tag === "H4" || tag === "H5" || tag === "H6"
        ) {
          var sectionId = String(child.getAttribute("id") || "");
          if (README_SECTION_ID.test(sectionId)) node.setAttribute("id", sectionId);
        }
        parent.appendChild(node);
        stats.elements += 1;
        appendReadmeNodes(node, child, stats);
      }
    }
    function renderReadmeContent(container, payload) {
      if (!container) return;
      container.replaceChildren();
      var htmlText = payload && typeof payload.html === "string" ? payload.html : "";
      if (htmlText && typeof window.DOMParser === "function") {
        try {
          var doc = new window.DOMParser().parseFromString(htmlText, "text/html");
          if (doc && doc.body) {
            var stats = { elements: 0 };
            appendReadmeNodes(container, doc.body, stats);
          }
        } catch (error) {
          container.replaceChildren();
        }
      }
      var hasContent = (container.textContent || "").trim() !== "" || container.querySelector("*") !== null;
      if (!hasContent) {
        container.replaceChildren();
        container.appendChild(
          emptyState("README 内容为空", "该项目暂无可展示的 README 内容。", false, "file-text")
        );
      }
    }
    function readmeButton(item) {
      if (!item || item.has_readme !== true || !item.id) return null;
      var button = el("button", "btn btn-secondary btn-sm market-readme-open");
      button.type = "button";
      button.setAttribute("data-market-readme", item.id);
      button.setAttribute("aria-label", "查看 README " + (item.name || item.project_id || item.id));
      button.appendChild(icon("file-text"));
      button.appendChild(document.createTextNode("查看 README"));
      return button;
    }
    function renderUpdateBanner(items) {
      if (!updateBannerEl) return;
      var updates = [];
      items.forEach(function (item) {
        if (item && item.update_available === true) updates.push(item);
      });
      if (!updates.length) {
        updateBannerEl.replaceChildren();
        updateBannerEl.hidden = true;
        return;
      }
      var alert = el("div", "alert alert-warning");
      alert.setAttribute("role", "status");
      alert.setAttribute("data-market-update-alert", "");
      alert.appendChild(icon("alert"));
      var body = el("div");
      body.appendChild(el("strong", "alert-title", "有 " + updates.length + " 个项目可更新"));
      var names = updates.slice(0, 5).map(function (item) {
        return (item.name || item.project_id || item.id) + " 可更新至 " +
          versionText(item.latest_version || item.version) +
          "（当前 " + versionText(item.installed_version) + "）";
      });
      var text = names.join("；");
      if (updates.length > 5) text += "；另有 " + (updates.length - 5) + " 个项目";
      text += "。点击项目卡片的「更新」即可下载新版本并替换代码（保留 data/.h2/models/logs 等运行数据，旧版本自动备份；运行中的项目完成后请重启）。";
      body.appendChild(el("span", "", text));
      alert.appendChild(body);
      updateBannerEl.replaceChildren(alert);
      updateBannerEl.hidden = false;
    }
    function buildItem(item) {
      var row = el("div", "list-item");
      row.setAttribute("data-market-item", item.id || "");
      var main = el("div", "list-main ui-stack ui-gap-sm");

      var titleRow = el("div", "ui-row ui-row-center ui-gap-sm");
      var name = el("div", "project-name");
      name.appendChild(icon("package"));
      name.appendChild(el("span", "", item.name || item.project_id || item.id || "未命名项目"));
      titleRow.appendChild(name);
      titleRow.appendChild(badge(item.source === "official" ? "官方" : (item.source || "官方"), "accent"));
      if (item.installed) {
        titleRow.appendChild(badge("已安装", "success"));
        if (item.update_available === true) {
          var latestText = versionText(item.latest_version || item.version);
          var updateBadge = badge("可更新至 " + latestText, "warning");
          updateBadge.setAttribute("data-market-update-badge", "");
          updateBadge.title =
            "本机 " + versionText(item.installed_version) + " · 远端 " + latestText +
            "（可点击「更新」下载并替换代码）";
          titleRow.appendChild(updateBadge);
        } else if (item.installed_version && item.version && item.installed_version !== item.version) {
          var drift = badge("版本不一致", "warning");
          drift.title = "本机 " + item.installed_version + " · 远端 " + item.version;
          titleRow.appendChild(drift);
        }
      } else {
        titleRow.appendChild(badge("未安装", "neutral"));
      }
      if (!item.can_install && !item.installed && item.blocked_reason) {
        titleRow.appendChild(badge("不可安装", "warning"));
      }
      main.appendChild(titleRow);

      main.appendChild(el("div", "list-desc", item.description || "暂无描述"));

      var chips = el("div", "chip-list");
      chips.appendChild(chip("project_id", item.project_id || "—", "folder", true));
      chips.appendChild(chip("版本", item.version || "—", "package", false));
      chips.appendChild(chip("许可证", item.license || "未声明", "file-text", false));
      var size = formatSize(item.size);
      if (size) chips.appendChild(chip("大小", size, "archive", false));
      if (item.download_count) {
        chips.appendChild(chip("下载", String(item.download_count), "download", false));
      }
      chips.appendChild(chip("来源", item.source === "official" ? "官网（official）" : item.source, "globe", false));
      main.appendChild(chips);
      row.appendChild(main);

      var side = el("div", "ui-stack ui-gap-sm market-item-side");
      var actions = el("div", "ui-actions market-item-actions");
      var readmeBtn = readmeButton(item);
      if (readmeBtn) actions.appendChild(readmeBtn);
      if (item.installed) {
        // Installed entries keep README; updatable ones also get an explicit update action.
        if (item.update_available === true) {
          var updateBtn = el("button", "btn btn-primary btn-sm");
          updateBtn.type = "button";
          updateBtn.setAttribute("data-market-update", item.id || "");
          updateBtn.setAttribute("aria-label", "更新项目 " + (item.name || item.project_id || ""));
          updateBtn.appendChild(icon("download"));
          updateBtn.appendChild(document.createTextNode("更新"));
          actions.appendChild(updateBtn);
        }
      } else if (item.can_install) {
        var installBtn = el("button", "btn btn-primary btn-sm");
        installBtn.type = "button";
        installBtn.setAttribute("data-market-install", item.id || "");
        installBtn.setAttribute("aria-label", "安装项目 " + (item.name || item.project_id || ""));
        installBtn.appendChild(icon("download"));
        installBtn.appendChild(document.createTextNode("安装"));
        actions.appendChild(installBtn);
      } else {
        var blocked = el("button", "btn btn-secondary btn-sm", "不可安装");
        blocked.type = "button";
        blocked.disabled = true;
        actions.appendChild(blocked);
      }
      if (actions.childNodes.length) side.appendChild(actions);
      if (item.installed) {
        side.appendChild(el("span", "list-meta", "本机版本 " + (item.installed_version || "未知")));
        if (item.version) side.appendChild(el("span", "list-meta", "远端版本 " + item.version));
        side.appendChild(
          el("span", "list-meta", "路径 " + (item.install_path || ("project/" + (item.project_id || "?"))))
        );
        if (item.update_available === true) {
          side.appendChild(el("span", "list-meta", "可点击「更新」下载新版本（保留运行数据）"));
        }
      } else if (item.can_install) {
        side.appendChild(
          el("span", "list-meta", "安装到 " + (item.install_path || ("project/" + (item.project_id || "?"))))
        );
      } else {
        side.appendChild(el("span", "list-meta", item.blocked_reason || "当前项目不可安装"));
      }
      row.appendChild(side);
      return row;
    }
    function renderList(items) {
      if (!listEl) return;
      listEl.replaceChildren();
      if (!items.length) {
        listEl.appendChild(
          emptyState(
            "暂无审批通过的项目",
            "官网项目市场当前没有可安装的项目；稍后刷新重试。",
            true,
            "package"
          )
        );
        return;
      }
      var list = el("div", "list");
      items.forEach(function (item) {
        if (!item || typeof item !== "object") return;
        list.appendChild(buildItem(item));
      });
      listEl.appendChild(list);
    }
    function load() {
      if (loading || installing) return;
      loading = true;
      clearError();
      setRefreshDisabled(true);
      setStatus(hasData ? "正在刷新项目列表…" : "正在加载项目…");
      if (!hasData && listEl) {
        listEl.replaceChildren(
          emptyState("正在加载项目…", "正在请求官网项目 API 并扫描本机安装状态", false, "package")
        );
      }
      api.get("/api/project_market").then(function (data) {
        loading = false;
        setRefreshDisabled(false);
        var items = data && Array.isArray(data.items) ? data.items : [];
        hasData = true;
        itemsById = {};
        var installedCount = 0;
        var updateCount = 0;
        items.forEach(function (item) {
          if (!item || typeof item !== "object") return;
          if (item.id) itemsById[item.id] = item;
          if (item.installed) installedCount += 1;
          if (item.update_available === true) updateCount += 1;
        });
        setStats(items.length, installedCount, updateCount);
        setSummary(
          "共 " + items.length + " 个项目 · 已安装 " + installedCount + " 个 · 有更新 " +
          updateCount + " 个 · 更新于 " + timeText()
        );
        setStatus("已加载 " + items.length + " 个项目");
        renderUpdateBanner(items);
        renderList(items);
      }).catch(function (error) {
        loading = false;
        setRefreshDisabled(false);
        var message = errorText(error, "加载项目市场失败");
        showError(message);
        setStatus("加载失败");
        setSummary("");
        setStats("—", "—", "—");
        renderUpdateBanner([]);
        if (listEl) listEl.replaceChildren(emptyState("加载失败", message, true, "alert"));
      });
    }
    function isReadmeOpen() {
      return !!(readmeDialog && (readmeDialog.open || readmeDialog.hasAttribute("open")));
    }
    function setReadmeMeta(name, version) {
      var text = String(name || "").trim() || "未命名项目";
      var ver = String(version || "").trim();
      if (ver) text += " · " + versionText(ver);
      if (readmeMetaEl) readmeMetaEl.textContent = text;
    }
    function setReadmeLoading(item) {
      if (readmeTitleEl) readmeTitleEl.textContent = (item.name || item.project_id || item.id || "项目") + " · README";
      setReadmeMeta(item.name || item.project_id, item.version);
      if (readmeFileEl) readmeFileEl.textContent = "";
      if (readmeErrorEl) {
        readmeErrorEl.hidden = true;
        readmeErrorEl.textContent = "";
      }
      if (readmeRetryEl) readmeRetryEl.hidden = true;
      if (readmeContentEl) readmeContentEl.replaceChildren();
      if (readmeBodyEl) readmeBodyEl.scrollTop = 0;
      if (readmeStatusEl) {
        readmeStatusEl.hidden = false;
        readmeStatusEl.replaceChildren();
        readmeStatusEl.appendChild(el("span", "spinner market-readme-spinner"));
        readmeStatusEl.appendChild(document.createTextNode("正在加载 README…"));
      }
    }
    function setReadmeError(message) {
      if (readmeStatusEl) {
        readmeStatusEl.hidden = true;
        readmeStatusEl.replaceChildren();
      }
      if (readmeContentEl) readmeContentEl.replaceChildren();
      if (readmeRetryEl) readmeRetryEl.hidden = false;
      if (readmeErrorEl) {
        readmeErrorEl.textContent = message || "加载 README 失败";
        readmeErrorEl.hidden = false;
      }
    }
    function fetchReadme(item) {
      if (!item || !item.id || !readmeDialog) return;
      var requestId = (readmeRequestId += 1);
      setReadmeLoading(item);
      api.post("/api/project_market", { action: "readme", id: item.id }).then(function (data) {
        if (requestId !== readmeRequestId || !isReadmeOpen()) return;
        var payload = data || {};
        var name = payload.name || item.name || item.project_id || item.id;
        if (readmeTitleEl) readmeTitleEl.textContent = name + " · README";
        setReadmeMeta(name, payload.version || item.version);
        if (readmeFileEl) readmeFileEl.textContent = payload.filename || "README.md";
        if (readmeStatusEl) {
          readmeStatusEl.hidden = true;
          readmeStatusEl.replaceChildren();
        }
        if (readmeErrorEl) {
          readmeErrorEl.hidden = true;
          readmeErrorEl.textContent = "";
        }
        if (readmeRetryEl) readmeRetryEl.hidden = true;
        if (readmeBodyEl) readmeBodyEl.scrollTop = 0;
        renderReadmeContent(readmeContentEl, payload);
      }).catch(function (error) {
        if (requestId !== readmeRequestId || !isReadmeOpen()) return;
        setReadmeError(errorText(error, "加载 README 失败"));
      });
    }
    function restoreReadmeFocus() {
      var opener = readmeOpener;
      readmeOpener = null;
      if (!opener) return;
      var target = document.contains(opener) ? opener : document.querySelector("[data-market-refresh]");
      if (target && typeof target.focus === "function") target.focus();
    }
    function handleReadmeClosed() {
      readmeRequestId += 1;
      readmeTarget = null;
      document.body.classList.remove("market-modal-open");
      if (readmeStatusEl) {
        readmeStatusEl.hidden = true;
        readmeStatusEl.replaceChildren();
      }
      if (readmeErrorEl) {
        readmeErrorEl.hidden = true;
        readmeErrorEl.textContent = "";
      }
      if (readmeRetryEl) readmeRetryEl.hidden = true;
      if (readmeContentEl) readmeContentEl.replaceChildren();
      restoreReadmeFocus();
    }
    function closeReadme() {
      if (!isReadmeOpen()) return;
      if (typeof readmeDialog.close === "function" && readmeDialog.open) readmeDialog.close();
      else readmeDialog.removeAttribute("open");
      handleReadmeClosed();
    }
    function openReadme(id, opener) {
      if (!readmeDialog || !id) return;
      var item = itemsById[id];
      if (!item || item.has_readme !== true) return;
      readmeTarget = item;
      readmeOpener = opener || document.activeElement || null;
      if (!isReadmeOpen()) {
        if (typeof readmeDialog.showModal === "function") readmeDialog.showModal();
        else readmeDialog.setAttribute("open", "");
      }
      document.body.classList.add("market-modal-open");
      var closeButton = readmeDialog.querySelector(".modal-head [data-modal-close]");
      if (closeButton && typeof closeButton.focus === "function") closeButton.focus();
      fetchReadme(item);
    }
    function openInstall(id) {
      var item = itemsById[id];
      if (!item || !item.can_install || item.installed) return;
      installTarget = item;
      var name = item.name || item.project_id || item.id;
      if (!dialog || typeof dialog.showModal !== "function") {
        if (window.confirm("确定安装项目 " + name + " 到 project/" + item.project_id + " 吗？将自动安装 requirements.txt 依赖（如有，需网络）。")) {
          startInstall(item);
        }
        return;
      }
      var nameEl = dialog.querySelector("[data-market-install-name]");
      var idEl = dialog.querySelector("[data-market-install-id]");
      var versionEl = dialog.querySelector("[data-market-install-version]");
      var pathEl = dialog.querySelector("[data-market-install-path]");
      var errEl = dialog.querySelector("[data-market-install-error]");
      if (nameEl) nameEl.textContent = name;
      if (idEl) idEl.textContent = item.project_id || "—";
      if (versionEl) versionEl.textContent = item.version || "—";
      if (pathEl) pathEl.textContent = "project/" + (item.project_id || "?");
      if (errEl) {
        errEl.hidden = true;
        errEl.textContent = "";
      }
      if (installConfirm) {
        installConfirm.disabled = false;
        installConfirm.classList.remove("is-loading");
      }
      dialog.showModal();
    }
    function startInstall(item) {
      if (installing || !item) return;
      installing = true;
      var targetDialog = dialog;
      var confirmBtn = installConfirm;
      var errEl = targetDialog ? targetDialog.querySelector("[data-market-install-error]") : null;
      if (confirmBtn) {
        confirmBtn.disabled = true;
        confirmBtn.classList.add("is-loading");
      }
      if (errEl) {
        errEl.hidden = true;
        errEl.textContent = "";
      }
      setRefreshDisabled(true);
      setStatus("正在安装 " + (item.project_id || item.name) + "（含依赖准备，请稍候）…");
      api.post("/api/project_market", { action: "install", id: item.id }).then(function (data) {
        installing = false;
        if (confirmBtn) {
          confirmBtn.disabled = false;
          confirmBtn.classList.remove("is-loading");
        }
        if (targetDialog && targetDialog.open && typeof targetDialog.close === "function") {
          targetDialog.close();
        }
        installTarget = null;
        toast((data && data.message) || ("已安装项目 " + (item.project_id || item.name)), "success");
        setRefreshDisabled(false);
        load();
      }).catch(function (error) {
        installing = false;
        if (confirmBtn) {
          confirmBtn.disabled = false;
          confirmBtn.classList.remove("is-loading");
        }
        setRefreshDisabled(false);
        var message = errorText(error, "安装失败");
        setStatus("安装失败");
        if (errEl && targetDialog && targetDialog.open) {
          errEl.textContent = message;
          errEl.hidden = false;
        } else {
          toast(message, "error");
        }
      });
    }

    function startUpdate(id, button) {
      var item = itemsById[id];
      if (!item || item.installed !== true || item.update_available !== true || updating) return;
      var name = item.name || item.project_id || item.id || id;
      var current = versionText(item.installed_version);
      var next = versionText(item.latest_version || item.version);
      var message = "更新项目 " + name + "（" + current + " → " + next + "）？\n"
        + "将下载新版本并替换 project/" + (item.project_id || "?") + " 下的代码，保留 data/.h2/models/logs 等运行数据；"
        + "旧版本源码自动备份到 project/.backups/，失败会回滚。运行中的项目请在完成后重启。";
      if (!window.confirm(message)) return;
      updating = true;
      if (button) button.disabled = true;
      clearError();
      setRefreshDisabled(true);
      setStatus("正在下载并更新 " + name + "（含依赖准备，请稍候）…");
      api.post("/api/project_market", { action: "update", id: item.id }).then(function (data) {
        updating = false;
        setRefreshDisabled(false);
        if (button) button.disabled = false;
        toast((data && data.message) || ("已更新项目 " + name), "success");
        setStatus("更新完成，正在刷新列表…");
        load();
      }).catch(function (error) {
        updating = false;
        setRefreshDisabled(false);
        if (button) button.disabled = false;
        var message = errorText(error, "更新失败");
        setStatus("更新失败");
        showError(message);
        toast(message, "error");
      });
    }

    document.addEventListener("click", function (event) {
      var refresh = closest(event.target, "[data-market-refresh]");
      if (refresh) {
        event.preventDefault();
        load();
        return;
      }
      var readme = closest(event.target, "[data-market-readme]");
      if (readme) {
        event.preventDefault();
        openReadme(readme.getAttribute("data-market-readme") || "", readme);
        return;
      }
      var update = closest(event.target, "[data-market-update]");
      if (update) {
        event.preventDefault();
        startUpdate(update.getAttribute("data-market-update") || "", update);
        return;
      }
      var install = closest(event.target, "[data-market-install]");
      if (install) {
        event.preventDefault();
        openInstall(install.getAttribute("data-market-install") || "");
      }
    });
    if (installConfirm) {
      installConfirm.addEventListener("click", function () {
        if (installing || !installTarget) return;
        startInstall(installTarget);
      });
    }
    if (dialog) {
      dialog.addEventListener("close", function () {
        if (!installing) installTarget = null;
      });
    }
    if (readmeRetryEl) {
      readmeRetryEl.addEventListener("click", function () {
        if (readmeTarget) fetchReadme(readmeTarget);
      });
    }
    if (readmeDialog) {
      readmeDialog.addEventListener("close", handleReadmeClosed);
      readmeDialog.addEventListener("click", function (event) {
        var closer = closest(event.target, "[data-modal-close]");
        if (closer && readmeDialog.contains(closer)) {
          event.preventDefault();
          closeReadme();
          return;
        }
        if (event.target !== readmeDialog) return;
        var rect = readmeDialog.getBoundingClientRect();
        var inside = event.clientX >= rect.left && event.clientX <= rect.right &&
          event.clientY >= rect.top && event.clientY <= rect.bottom;
        if (!inside) closeReadme();
      });
    }
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" && event.key !== "Esc") return;
      if (!isReadmeOpen()) return;
      event.preventDefault();
      closeReadme();
    });
    if (readmeContentEl) {
      readmeContentEl.addEventListener("click", function (event) {
        var link = closest(event.target, "a[data-market-readme-anchor]");
        if (!link) return;
        event.preventDefault();
        var targetId = link.getAttribute("data-market-readme-anchor") || "";
        if (!targetId) return;
        var targets = readmeContentEl.querySelectorAll("[id]");
        for (var i = 0; i < targets.length; i += 1) {
          if (targets[i].getAttribute("id") === targetId) {
            if (typeof targets[i].scrollIntoView === "function") {
              targets[i].scrollIntoView({ block: "start" });
            }
            return;
          }
        }
      });
    }
    load();
  });
})();
