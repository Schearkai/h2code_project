/* DataManager info browser: projects, kv fields, logs rows, temp entries, Monokai JSON. */
(function () {
  "use strict";

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  ready(function () {
    var api = window.H2API || {};
    var ui = window.H2UI || {};
    var editorApi = window.H2Editor || null;

    var projectsEl = document.querySelector("[data-dm-projects]");
    var bodyEl = document.querySelector("[data-dm-body]");
    var currentEl = document.querySelector("[data-dm-current]");
    var kindEl = document.querySelector("[data-dm-kind]");
    var dirtyEl = document.querySelector("[data-dm-dirty]");
    var toolbarEl = document.querySelector("[data-dm-toolbar]");
    var statusEl = document.querySelector("[data-dm-status]");
    var metaEl = document.querySelector("[data-dm-meta]");
    var confirmDialog = document.getElementById("dm-confirm-dialog");
    var logDialog = document.getElementById("dm-log-dialog");
    var logForm = logDialog ? logDialog.querySelector("[data-dm-log-form]") : null;

    var state = {
      overview: null,
      collapsed: {},
      active: null,
      view: null,
      editor: null,
      dirty: false,
      saving: false,
      confirmAction: null,
      logRow: null,
      logContext: null
    };

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function icon(name) {
      var tpl = document.getElementById("dm-tpl-" + name);
      if (!tpl) return document.createTextNode("");
      return tpl.content.cloneNode(true);
    }
    function toast(message, tone) {
      if (ui && typeof ui.toast === "function") ui.toast(message, tone || "info");
      else window.alert(message);
    }
    function errText(error, fallback) {
      return (error && error.message) || fallback;
    }
    function formatTime(epoch) {
      var value = Number(epoch) || 0;
      if (!value) return "—";
      return new Date(value * 1000).toLocaleString("zh-CN", { hour12: false });
    }
    function formatSize(bytes) {
      var size = Number(bytes) || 0;
      if (size < 1024) return size + " B";
      if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
      return (size / (1024 * 1024)).toFixed(2) + " MB";
    }
    function setStatus(text) {
      if (statusEl) statusEl.textContent = text;
    }
    function setMeta(text) {
      if (metaEl) metaEl.textContent = text || "";
    }
    function setHeader(kind, label, badgeClass) {
      if (kindEl) {
        kindEl.hidden = !kind;
        kindEl.textContent = kind || "";
        kindEl.className = "badge " + (badgeClass || "badge-accent");
      }
      if (currentEl) currentEl.textContent = label || "未选择";
    }
    function setToolbar(nodes) {
      if (!toolbarEl) return;
      toolbarEl.replaceChildren();
      (nodes || []).forEach(function (node) { toolbarEl.appendChild(node); });
    }
    function makeButton(label, options) {
      var opts = options || {};
      var button = el("button", "btn btn-" + (opts.variant || "secondary") + " btn-sm");
      button.type = "button";
      if (opts.icon) button.appendChild(icon(opts.icon));
      button.appendChild(el("span", "", label));
      if (opts.title) button.title = opts.title;
      if (opts.attrs) {
        Object.keys(opts.attrs).forEach(function (key) { button.setAttribute(key, opts.attrs[key]); });
      }
      if (opts.onClick) button.addEventListener("click", opts.onClick);
      if (opts.disabled) button.disabled = true;
      return button;
    }
    function iconButton(tone, iconName, title, onClick) {
      var button = el("button", "dm-icon-btn" + (tone === "danger" ? " is-danger" : ""));
      button.type = "button";
      button.title = title;
      button.setAttribute("aria-label", title);
      button.appendChild(icon(iconName));
      button.addEventListener("click", onClick);
      return button;
    }
    function levelNode(level) {
      var span = el("span", "badge badge-" + (
        { DEBUG: "neutral", INFO: "info", WARNING: "warning", ERROR: "danger", CRITICAL: "danger" }[level] || "neutral"
      ), level || "");
      return span;
    }
    function emptyState(title, hint) {
      var box = el("div", "dm-empty");
      box.appendChild(icon("database"));
      box.appendChild(el("div", "empty-title", title));
      if (hint) box.appendChild(el("div", "empty-hint", hint));
      return box;
    }
    function errorLine(message) {
      return el("div", "dm-error", message);
    }

    // -- dirty / editor lifecycle ---------------------------------------
    function updateDirtyUi() {
      if (dirtyEl) dirtyEl.hidden = !state.dirty;
    }
    function confirmDiscard() {
      if (!state.dirty) return true;
      if (!window.confirm("当前 JSON 有未保存的修改，继续将丢弃这些修改。是否继续？")) return false;
      state.dirty = false;
      if (state.editor) state.editor.markClean();
      updateDirtyUi();
      return true;
    }
    function destroyEditor() {
      state.editor = null;
      state.dirty = false;
      updateDirtyUi();
    }
    function mountJsonEditor(host, value, onSave) {
      destroyEditor();
      if (!editorApi || !host) return null;
      var textarea = el("textarea", "dm-json-raw");
      textarea.setAttribute("spellcheck", "false");
      textarea.hidden = true;
      host.appendChild(textarea);
      var editor = editorApi.create(textarea, {
        language: "json",
        value: value,
        onSave: function () { onSave(); }
      });
      state.editor = editor;
      if (editor) {
        editor.markClean();
        state.dirty = false;
        editor.cm.on("change", function () {
          if (!state.editor) return;
          state.dirty = state.editor.isDirty();
          if (state.dirty) setStatus("有未保存修改");
          updateDirtyUi();
        });
        window.setTimeout(function () { if (state.editor) editor.refresh(); }, 30);
      }
      updateDirtyUi();
      return editor;
    }

    // -- overview + project nav -----------------------------------------
    function updateStats(counts) {
      var map = counts || {};
      ["projects", "dbs", "temp"].forEach(function (key) {
        var nodes = document.querySelectorAll('[data-dm-count="' + key + '"]');
        Array.prototype.forEach.call(nodes, function (node) {
          node.textContent = map[key] === undefined || map[key] === null ? "—" : String(map[key]);
        });
      });
    }
    function loadOverview() {
      return api.get("/api/datamanager/overview").then(function (data) {
        state.overview = data;
        updateStats(data.counts || {});
        renderProjects();
        return data;
      }).catch(function (error) {
        if (projectsEl) {
          projectsEl.replaceChildren(errorLine("读取 DataManager 概览失败：" + errText(error, "未知错误")));
        }
        toast(errText(error, "读取 DataManager 概览失败"), "error");
        throw error;
      });
    }
    function isProjectOpen(project) {
      return state.collapsed[project.id] !== true;
    }
    function dbKindLabel(kind) {
      return kind === "kv" ? "KV" : kind === "logs" ? "LOGS" : "OTHER";
    }
    function dbMeta(db) {
      if (db.kind === "kv") return "KV · " + (db.rows === null || db.rows === undefined ? "?" : db.rows) + " 字段";
      if (db.kind === "logs") return "LOGS · " + (db.rows === null || db.rows === undefined ? "?" : db.rows) + " 行";
      return "只读";
    }
    function renderProjects() {
      if (!projectsEl || !state.overview) return;
      projectsEl.replaceChildren();
      var projects = state.overview.projects || [];
      if (!projects.length) {
        projectsEl.appendChild(el("div", "dm-group-empty", "没有发现项目"));
        return;
      }
      projects.forEach(function (project) {
        var wrap = el("div", "dm-project");
        wrap.setAttribute("data-project", project.id);
        var open = isProjectOpen(project);
        var head = el("button", "dm-project-head" + (open ? " is-open" : ""));
        head.type = "button";
        head.setAttribute("data-dm-project-toggle", project.id);
        head.setAttribute("aria-expanded", open ? "true" : "false");
        var caret = el("span", "dm-caret");
        caret.appendChild(icon("chevron"));
        head.appendChild(caret);
        head.appendChild(el("span", "dm-project-name", project.name || project.id));
        if (project.name && project.name !== project.id) {
          head.appendChild(el("span", "dm-project-id", project.id));
        }
        var badges = el("span", "dm-project-badges");
        badges.appendChild(el("span", "dm-project-badge", "data " + (project.dbs || []).length));
        badges.appendChild(el("span", "dm-project-badge", "temp " + (project.temp || []).length));
        head.appendChild(badges);
        head.addEventListener("click", function () {
          state.collapsed[project.id] = !state.collapsed[project.id];
          renderProjects();
        });
        wrap.appendChild(head);

        var body = el("div", "dm-project-body");
        body.hidden = !open;
        var dataGroup = el("div", "dm-group");
        var dataHead = el("div", "dm-group-head");
        dataHead.appendChild(el("span", "dm-group-title", "data 数据库"));
        dataHead.appendChild(el("span", "dm-group-count", String((project.dbs || []).length)));
        dataGroup.appendChild(dataHead);
        if (!(project.dbs || []).length) {
          dataGroup.appendChild(el("div", "dm-group-empty", "暂无 data 数据库"));
        }
        (project.dbs || []).forEach(function (db) {
          var active = state.active && state.active.type === "db" &&
            state.active.project === project.id && state.active.db === db.name;
          var item = el("button", "dm-item" + (active ? " is-active" : ""));
          item.type = "button";
          item.setAttribute("data-dm-db", db.name);
          item.setAttribute("data-project", project.id);
          item.title = "project/" + project.id + "/data/" + db.file;
          var glyph = el("span", "dm-item-icon");
          glyph.appendChild(icon(db.kind === "logs" ? "log" : "database"));
          item.appendChild(glyph);
          item.appendChild(el("span", "dm-item-name", db.name));
          item.appendChild(el("span", "dm-item-meta", dbMeta(db)));
          item.addEventListener("click", function () {
            if (!confirmDiscard()) return;
            openDb(project.id, db.name, true);
          });
          dataGroup.appendChild(item);
        });
        body.appendChild(dataGroup);

        var tempGroup = el("div", "dm-group");
        var tempHead = el("div", "dm-group-head");
        tempHead.appendChild(el("span", "dm-group-title", "temp 条目"));
        tempHead.appendChild(el("span", "dm-group-count", String((project.temp || []).length)));
        var addBtn = el("button", "dm-group-add");
        addBtn.type = "button";
        addBtn.setAttribute("data-dm-temp-add", project.id);
        addBtn.appendChild(icon("plus"));
        addBtn.appendChild(el("span", "", "新增"));
        addBtn.addEventListener("click", function () {
          if (!confirmDiscard()) return;
          openTempNew(project.id, true);
        });
        tempHead.appendChild(addBtn);
        tempGroup.appendChild(tempHead);
        if (!(project.temp || []).length) {
          tempGroup.appendChild(el("div", "dm-group-empty", "暂无 temp 条目"));
        }
        (project.temp || []).forEach(function (entry) {
          var active = state.active && state.active.type === "temp" &&
            state.active.project === project.id && state.active.path === entry.path;
          var item = el("button", "dm-item" + (active ? " is-active" : ""));
          item.type = "button";
          item.setAttribute("data-dm-temp", entry.path);
          item.setAttribute("data-project", project.id);
          item.title = "temp[" + project.id + "]/" + entry.path;
          var glyph = el("span", "dm-item-icon");
          glyph.appendChild(icon("key"));
          item.appendChild(glyph);
          item.appendChild(el("span", "dm-item-name", entry.path));
          item.addEventListener("click", function () {
            if (!confirmDiscard()) return;
            openTemp(project.id, entry.path, true);
          });
          tempGroup.appendChild(item);
        });
        body.appendChild(tempGroup);
        wrap.appendChild(body);
        projectsEl.appendChild(wrap);
      });
    }

    // -- confirm dialog -------------------------------------------------
    function askConfirm(options) {
      if (!confirmDialog) return;
      var opts = options || {};
      var titleEl = confirmDialog.querySelector("[data-dm-confirm-title]");
      var textEl = confirmDialog.querySelector("[data-dm-confirm-text]");
      var hintEl = confirmDialog.querySelector("[data-dm-confirm-hint]");
      var errorEl = confirmDialog.querySelector("[data-dm-confirm-error]");
      var okBtn = confirmDialog.querySelector("[data-dm-confirm-ok]");
      titleEl.textContent = opts.title || "确认操作";
      textEl.textContent = opts.text || "确定继续吗？";
      hintEl.textContent = opts.hint || "";
      errorEl.hidden = true;
      errorEl.textContent = "";
      okBtn.disabled = false;
      okBtn.replaceChildren(icon("trash"), document.createTextNode(opts.okLabel || "确认"));
      state.confirmAction = opts.onConfirm || null;
      confirmDialog.showModal();
    }
    if (confirmDialog) {
      var confirmOk = confirmDialog.querySelector("[data-dm-confirm-ok]");
      var confirmError = confirmDialog.querySelector("[data-dm-confirm-error]");
      confirmOk.addEventListener("click", function () {
        if (confirmOk.disabled || !state.confirmAction) return;
        confirmOk.disabled = true;
        confirmError.hidden = true;
        Promise.resolve().then(function () { return state.confirmAction(); }).then(function () {
          confirmOk.disabled = false;
          state.confirmAction = null;
          if (confirmDialog.open) confirmDialog.close();
        }).catch(function (error) {
          confirmOk.disabled = false;
          confirmError.textContent = errText(error, "操作失败");
          confirmError.hidden = false;
        });
      });
    }

    // -- helpers for view transitions -----------------------------------
    function showEmptyView(title, hint) {
      destroyEditor();
      state.view = null;
      state.active = null;
      setHeader("", "未选择");
      setToolbar([]);
      setStatus("就绪");
      setMeta("");
      if (bodyEl) bodyEl.replaceChildren(emptyState(title || "选择左侧数据库或 temp 条目", hint || ""));
      renderProjects();
    }
    function setActive(active) {
      state.active = active;
      renderProjects();
    }
    function revealPane() {
      if (!window.matchMedia || !window.matchMedia("(max-width: 1050px)").matches) return;
      var card = document.querySelector(".dm-pane-card");
      if (card && typeof card.scrollIntoView === "function") {
        window.setTimeout(function () {
          card.scrollIntoView({ behavior: "smooth", block: "start" });
          if (state.editor) state.editor.refresh();
        }, 80);
      }
    }
    function openDb(project, db, skipGuard) {
      if (!skipGuard && !confirmDiscard()) return;
      destroyEditor();
      setActive({ type: "db", project: project, db: db });
      setToolbar([]);
      setStatus("读取数据库…");
      setMeta("");
      if (bodyEl) bodyEl.replaceChildren(el("div", "dm-loading", "正在读取 " + project + "/" + db + "…"));
      var filters = state.logContext && state.logContext.project === project && state.logContext.db === db
        ? state.logContext.filters : null;
      var query = { project: project, db: db };
      if (filters) {
        if (filters.level) query.level = filters.level;
        if (filters.project_filter) query.project_filter = filters.project_filter;
        query.limit = filters.limit;
        query.offset = filters.offset;
      }
      api.get("/api/datamanager/db", query).then(function (data) {
        if (data.kind === "kv") {
          setHeader("KV", project + " / data / " + db, "badge-accent");
          state.view = { type: "db", kind: "kv", project: project, db: db, data: data };
          renderKvList(data);
        } else if (data.kind === "logs") {
          setHeader("LOGS", project + " / data / " + db, "badge-info");
          state.view = { type: "db", kind: "logs", project: project, db: db, data: data };
          state.logContext = {
            project: project,
            db: db,
            filters: {
              level: query.level || "",
              project_filter: query.project_filter || "",
              limit: Number(query.limit) || 20,
              offset: Number(query.offset) || 0
            }
          };
          renderLogsView(data);
        } else {
          setHeader("OTHER", project + " / data / " + db, "badge-neutral");
          state.view = { type: "db", kind: "other", project: project, db: db, data: data };
          renderOtherView(data);
        }
      }).catch(function (error) {
        setStatus("读取失败");
        if (bodyEl) bodyEl.replaceChildren(errorLine(errText(error, "读取数据库失败")));
        toast(errText(error, "读取数据库失败"), "error");
      });
    }

    // -- KV list --------------------------------------------------------
    function renderKvList(data) {
      setToolbar([
        makeButton("新增字段", {
          variant: "primary", icon: "plus",
          onClick: function () {
            if (!confirmDiscard()) return;
            openKvNew(state.view.project, state.view.db, true);
          }
        }),
        makeButton("刷新", {
          variant: "ghost", icon: "refresh",
          onClick: function () {
            if (!confirmDiscard()) return;
            openDb(state.view.project, state.view.db, true);
          }
        })
      ]);
      var keys = data.keys || [];
      if (bodyEl) bodyEl.replaceChildren();
      var wrap = el("div", "dm-table-wrap");
      if (!keys.length) {
        wrap.appendChild(emptyState("暂无字段", "点击“新增字段”写入第一个 JSON 字段。"));
        bodyEl.appendChild(wrap);
        setStatus("KV · 0 个字段");
        setMeta("project/" + data.project + "/data/" + data.db + ".sqlite3");
        return;
      }
      var tableWrap = el("div", "table-wrap");
      var table = el("table", "dm-table");
      var thead = el("thead");
      var headRow = el("tr");
      ["字段", "大小", "更新时间", "操作"].forEach(function (label, index) {
        var th = el("th", index === 3 ? "dm-col-actions" : "", label);
        headRow.appendChild(th);
      });
      thead.appendChild(headRow);
      table.appendChild(thead);
      var tbody = el("tbody");
      keys.forEach(function (item) {
        var tr = el("tr");
        var keyTd = el("td", "dm-col-key", item.key);
        tr.appendChild(keyTd);
        tr.appendChild(el("td", "", formatSize(item.size)));
        tr.appendChild(el("td", "dm-col-time", formatTime(item.updated_at)));
        var actionsTd = el("td", "dm-col-actions");
        var actions = el("span", "dm-row-actions");
        actions.appendChild(iconButton("", "edit", "编辑字段 " + item.key, function () {
          if (!confirmDiscard()) return;
          openKvValue(data.project, data.db, item.key, true);
        }));
        actions.appendChild(iconButton("danger", "trash", "删除字段 " + item.key, function () {
          askConfirm({
            title: "删除字段",
            text: "确定删除字段 " + item.key + " 吗？",
            hint: "删除 " + data.project + "/" + data.db + " 中的字段及其 JSON 值；应用下次读取将看不到它。",
            okLabel: "删除",
            onConfirm: function () {
              return api.post("/api/datamanager/mutate", {
                action: "kv_delete", project: data.project, db: data.db, key: item.key
              }).then(function () {
                state.dirty = false;
                toast("已删除字段 " + item.key, "success");
                openDb(data.project, data.db, true);
              });
            }
          });
        }));
        actionsTd.appendChild(actions);
        tr.appendChild(actionsTd);
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      tableWrap.appendChild(table);
      wrap.appendChild(tableWrap);
      bodyEl.appendChild(wrap);
      setStatus("KV · " + keys.length + " 个字段");
      setMeta("project/" + data.project + "/data/" + data.db + ".sqlite3");
      revealPane();
    }
    function openKvValue(project, db, key, skipGuard) {
      if (!skipGuard && !confirmDiscard()) return;
      setStatus("读取字段…");
      if (bodyEl) bodyEl.replaceChildren(el("div", "dm-loading", "正在读取字段 " + key + "…"));
      api.get("/api/datamanager/kv", { project: project, db: db, key: key }).then(function (data) {
        renderKvEditor({
          project: project, db: db, key: key, value: data.value,
          updated_at: data.updated_at, isNew: false
        });
      }).catch(function (error) {
        setStatus("读取失败");
        if (bodyEl) bodyEl.replaceChildren(errorLine(errText(error, "读取字段失败")));
        toast(errText(error, "读取字段失败"), "error");
      });
    }
    function openKvNew(project, db, skipGuard) {
      if (!skipGuard && !confirmDiscard()) return;
      renderKvEditor({ project: project, db: db, key: "", value: {}, updated_at: null, isNew: true });
    }
    function renderKvEditor(info) {
      destroyEditor();
      setActive({ type: "db", project: info.project, db: info.db });
      state.view = {
        type: "kv-value", project: info.project, db: info.db, key: info.key, isNew: info.isNew
      };
      setHeader("KV", info.project + " / " + info.db + (info.isNew ? " · 新增字段" : " / " + info.key), "badge-accent");
      setToolbar([
        makeButton("返回字段列表", {
          variant: "secondary", icon: "back",
          onClick: function () {
            if (!confirmDiscard()) return;
            openDb(info.project, info.db, true);
          }
        })
      ]);
      setStatus(info.isNew ? "新增字段" : "已打开字段");
      setMeta("保存走 DataManager（JSON 校验 + updated_at）");
      if (!bodyEl) return;
      bodyEl.replaceChildren();
      var wrap = el("div", "dm-form-pad dm-inline-form");
      var errorBox = el("div", "dm-error");
      errorBox.hidden = true;
      if (info.isNew) {
        wrap.appendChild(el("p", "dm-form-hint", "字段名会成为 " + info.project + "/" + info.db + " 的新 key；值必须是合法 JSON（对象/数组/字符串/数字/布尔/null）。"));
        var field = el("div", "field");
        var label = el("label", "field-label", "字段名");
        label.setAttribute("for", "dm-kv-key");
        var keyInput = el("input", "input");
        keyInput.id = "dm-kv-key";
        keyInput.type = "text";
        keyInput.placeholder = "例如 settings";
        keyInput.setAttribute("autocomplete", "off");
        keyInput.setAttribute("spellcheck", "false");
        field.appendChild(label);
        field.appendChild(keyInput);
        field.appendChild(el("p", "field-hint", "不能包含 / 或 \\；建议使用字母、数字、下划线、点。"));
        wrap.appendChild(field);
      } else {
        var meta = el("div", "dm-meta-line");
        meta.appendChild(document.createTextNode("字段："));
        meta.appendChild(el("code", "mono", info.key));
        meta.appendChild(document.createTextNode(" · 更新时间：" + formatTime(info.updated_at)));
        wrap.appendChild(meta);
      }
      wrap.appendChild(errorBox);
      var host = el("div", "dm-editor-host");
      wrap.appendChild(host);
      var actions = el("div", "dm-editor-actions");
      var saveBtn = makeButton("保存", {
        variant: "primary", icon: "save",
        attrs: { "data-dm-kv-save": "" },
        onClick: function () { saveKv(); }
      });
      var cancelBtn = makeButton("取消", {
        variant: "secondary",
        onClick: function () {
          if (!confirmDiscard()) return;
          openDb(info.project, info.db, true);
        }
      });
      actions.appendChild(saveBtn);
      actions.appendChild(cancelBtn);
      actions.appendChild(el("span", "dm-spacer"));
      if (!info.isNew) {
        actions.appendChild(makeButton("删除字段", {
          variant: "danger", icon: "trash",
          onClick: function () {
            askConfirm({
              title: "删除字段",
              text: "确定删除字段 " + info.key + " 吗？",
              hint: "删除后无法恢复；应用下次读取将看不到该字段。",
              okLabel: "删除",
              onConfirm: function () {
                return api.post("/api/datamanager/mutate", {
                  action: "kv_delete", project: info.project, db: info.db, key: info.key
                }).then(function () {
                  state.dirty = false;
                  toast("已删除字段 " + info.key, "success");
                  openDb(info.project, info.db, true);
                });
              }
            });
          }
        }));
      }
      wrap.appendChild(actions);
      bodyEl.appendChild(wrap);
      var pretty = JSON.stringify(info.value === undefined ? null : info.value, null, 2);
      mountJsonEditor(host, pretty, function () { saveKv(); });
      revealPane();
      function saveKv() {
        if (state.saving || !state.editor) return;
        var key = info.isNew ? (wrap.querySelector("#dm-kv-key") || {}).value || "" : info.key;
        if (!key) {
          errorBox.textContent = "请输入字段名";
          errorBox.hidden = false;
          return;
        }
        var parsed;
        try {
          parsed = JSON.parse(state.editor.getValue());
        } catch (error) {
          errorBox.textContent = "JSON 解析失败：" + (error && error.message ? error.message : "格式错误");
          errorBox.hidden = false;
          return;
        }
        errorBox.hidden = true;
        state.saving = true;
        saveBtn.disabled = true;
        setStatus("保存中…");
        api.post("/api/datamanager/mutate", {
          action: "kv_save", project: info.project, db: info.db, key: key, value: parsed
        }).then(function () {
          state.saving = false;
          state.dirty = false;
          if (state.editor) state.editor.markClean();
          updateDirtyUi();
          saveBtn.disabled = false;
          toast("已保存字段 " + key, "success");
          openDb(info.project, info.db, true);
        }).catch(function (error) {
          state.saving = false;
          saveBtn.disabled = false;
          setStatus("保存失败");
          errorBox.textContent = errText(error, "保存失败");
          errorBox.hidden = false;
          toast(errText(error, "保存失败"), "error");
        });
      }
    }

    // -- logs -----------------------------------------------------------
    function renderLogsView(data) {
      var ctx = state.logContext || { project: data.project, db: data.db, filters: {} };
      var filters = ctx.filters || {};
      setActive({ type: "db", project: data.project, db: data.db });
      state.view = { type: "db", kind: "logs", project: data.project, db: data.db, data: data };
      var rows = data.rows || [];
      setToolbar([
        makeButton("刷新", {
          variant: "ghost", icon: "refresh",
          onClick: function () { loadLogs(ctx.project, ctx.db, filters); }
        })
      ]);
      setStatus("LOGS · 共 " + (data.total || 0) + " 行");
      setMeta("project/" + data.project + "/data/" + data.db + ".sqlite3");
      if (!bodyEl) return;
      bodyEl.replaceChildren();
      var filtersEl = el("div", "dm-filters");
      var levelWrap = el("div", "dm-filter");
      var levelLabel = el("label", "", "级别");
      levelLabel.setAttribute("for", "dm-log-filter-level");
      var levelSelect = el("select", "input select");
      levelSelect.id = "dm-log-filter-level";
      var allOpt = el("option", "", "全部");
      allOpt.value = "";
      levelSelect.appendChild(allOpt);
      (data.levels || []).forEach(function (level) {
        var opt = el("option", "", level);
        opt.value = level;
        if (level === (filters.level || "")) opt.selected = true;
        levelSelect.appendChild(opt);
      });
      levelWrap.appendChild(levelLabel);
      levelWrap.appendChild(levelSelect);
      filtersEl.appendChild(levelWrap);

      var projWrap = el("div", "dm-filter");
      var projLabel = el("label", "", "项目");
      projLabel.setAttribute("for", "dm-log-filter-project");
      var projInput = el("input", "input");
      projInput.id = "dm-log-filter-project";
      projInput.type = "text";
      projInput.placeholder = "全部 / sys / example";
      projInput.value = filters.project_filter || "";
      projWrap.appendChild(projLabel);
      projWrap.appendChild(projInput);
      filtersEl.appendChild(projWrap);

      var limitWrap = el("div", "dm-filter");
      var limitLabel = el("label", "", "每页");
      limitLabel.setAttribute("for", "dm-log-filter-limit");
      var limitSelect = el("select", "input select");
      limitSelect.id = "dm-log-filter-limit";
      [20, 50, 100, 200, 500].forEach(function (value) {
        var opt = el("option", "", String(value));
        opt.value = String(value);
        if (Number(filters.limit || 20) === value) opt.selected = true;
        limitSelect.appendChild(opt);
      });
      limitWrap.appendChild(limitLabel);
      limitWrap.appendChild(limitSelect);
      filtersEl.appendChild(limitWrap);

      var filterActions = el("div", "dm-filter-actions");
      filterActions.appendChild(makeButton("筛选", {
        variant: "secondary", icon: "filter",
        onClick: function () {
          var next = {
            level: levelSelect.value,
            project_filter: projInput.value.trim(),
            limit: Number(limitSelect.value) || 20,
            offset: 0
          };
          loadLogs(ctx.project, ctx.db, next);
        }
      }));
      filtersEl.appendChild(filterActions);
      bodyEl.appendChild(filtersEl);

      var tableWrap = el("div", "dm-table-wrap");
      if (!rows.length) {
        tableWrap.appendChild(emptyState("没有匹配的日志行", "调整级别/项目筛选后重试。"));
      } else {
        var wrap = el("div", "table-wrap");
        var table = el("table", "dm-table");
        var thead = el("thead");
        var headRow = el("tr");
        ["#", "时间", "级别", "项目", "消息", "错误码", ""].forEach(function (label, index) {
          var cls = index === 0 ? "dm-col-id" : index === 1 ? "dm-col-time" : index === 6 ? "dm-col-actions" : "";
          headRow.appendChild(el("th", cls, label));
        });
        thead.appendChild(headRow);
        table.appendChild(thead);
        var tbody = el("tbody");
        rows.forEach(function (row) {
          var tr = el("tr");
          tr.appendChild(el("td", "dm-col-id", String(row.id)));
          tr.appendChild(el("td", "dm-col-time", formatTime(row.ts)));
          var levelTd = el("td");
          levelTd.appendChild(levelNode(row.level));
          tr.appendChild(levelTd);
          tr.appendChild(el("td", "dm-cell-mono dm-col-project", row.project || "—"));
          tr.appendChild(el("td", "dm-col-msg", row.message || ""));
          tr.appendChild(el("td", "dm-cell-mono", row.code || "—"));
          var actionsTd = el("td", "dm-col-actions");
          var actions = el("span", "dm-row-actions");
          actions.appendChild(iconButton("", "edit", "编辑日志 #" + row.id, function () { openLogDialog(row); }));
          actions.appendChild(iconButton("danger", "trash", "删除日志 #" + row.id, function () {
            askConfirm({
              title: "删除日志行",
              text: "确定删除日志 #" + row.id + " 吗？",
              hint: "该行会从 " + ctx.project + "/" + ctx.db + " 的 logs 表移除，无法恢复。",
              okLabel: "删除",
              onConfirm: function () {
                return api.post("/api/datamanager/mutate", {
                  action: "log_delete", project: ctx.project, db: ctx.db, id: row.id
                }).then(function () {
                  toast("已删除日志 #" + row.id, "success");
                  loadLogs(ctx.project, ctx.db, filters);
                });
              }
            });
          }));
          actionsTd.appendChild(actions);
          tr.appendChild(actionsTd);
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        tableWrap.appendChild(wrap);
      }
      bodyEl.appendChild(tableWrap);

      var pagerWrap = el("div", "dm-pager");
      var pager = el("nav", "pagination");
      pager.setAttribute("aria-label", "日志分页");
      var limit = data.limit || 20;
      var offset = data.offset || 0;
      var total = data.total || 0;
      var totalPages = Math.max(1, Math.ceil(total / limit));
      var currentPage = Math.min(totalPages, Math.floor(offset / limit) + 1);
      var start = offset + 1;
      var end = Math.min(offset + rows.length, total);
      pager.appendChild(el("span", "pagination-info", rows.length ? "第 " + start + "–" + end + " 行 / 共 " + total + " 行" : "共 " + total + " 行"));
      function goToPage(page) {
        var target = Math.min(Math.max(1, page), totalPages);
        loadLogs(ctx.project, ctx.db, Object.assign({}, filters, { offset: (target - 1) * limit }));
      }
      function pageItem(label, page, options) {
        var opts = options || {};
        var classes = "page-btn" + (opts.active ? " is-active" : "") + (opts.disabled ? " is-disabled" : "");
        var node;
        if (opts.active || opts.disabled) {
          node = el("span", classes, label);
          if (opts.active) node.setAttribute("aria-current", "page");
          else node.setAttribute("aria-disabled", "true");
        } else {
          node = el("button", classes, label);
          node.type = "button";
          node.setAttribute("data-page", String(page));
          node.addEventListener("click", function () { goToPage(page); });
        }
        if (opts.aria) node.setAttribute("aria-label", opts.aria);
        return node;
      }
      pager.appendChild(pageItem("‹", currentPage - 1, { disabled: currentPage <= 1, aria: "上一页" }));
      var numbers = [];
      if (totalPages > 7) {
        var windowPages = [1, totalPages, currentPage - 1, currentPage, currentPage + 1];
        windowPages = windowPages.filter(function (value, index, list) {
          return value >= 1 && value <= totalPages && list.indexOf(value) === index;
        }).sort(function (a, b) { return a - b; });
        var last = 0;
        windowPages.forEach(function (value) {
          if (value - last > 1) numbers.push(-1);
          numbers.push(value);
          last = value;
        });
      } else {
        for (var pageNo = 1; pageNo <= totalPages; pageNo += 1) numbers.push(pageNo);
      }
      numbers.forEach(function (value) {
        if (value === -1) {
          var ellipsis = el("span", "page-ellipsis", "…");
          ellipsis.setAttribute("aria-hidden", "true");
          pager.appendChild(ellipsis);
        } else {
          pager.appendChild(pageItem(String(value), value, { active: value === currentPage }));
        }
      });
      pager.appendChild(pageItem("›", currentPage + 1, { disabled: currentPage >= totalPages, aria: "下一页" }));
      pagerWrap.appendChild(pager);
      bodyEl.appendChild(pagerWrap);
      revealPane();
    }
    function loadLogs(project, db, filters) {
      state.logContext = { project: project, db: db, filters: filters };
      setStatus("读取日志…");
      api.get("/api/datamanager/db", {
        project: project, db: db,
        level: filters.level || "",
        project_filter: filters.project_filter || "",
        limit: filters.limit || 20,
        offset: filters.offset || 0
      }).then(function (data) {
        if (data.kind !== "logs") return;
        renderLogsView(data);
      }).catch(function (error) {
        setStatus("读取失败");
        toast(errText(error, "读取日志失败"), "error");
      });
    }
    function renderOtherView(data) {
      setActive({ type: "db", project: data.project, db: data.db });
      setToolbar([
        makeButton("刷新", {
          variant: "ghost", icon: "refresh",
          onClick: function () { openDb(data.project, data.db, true); }
        })
      ]);
      setStatus("OTHER · 只读");
      setMeta("project/" + data.project + "/data/" + data.db + ".sqlite3");
      if (!bodyEl) return;
      bodyEl.replaceChildren();
      var wrap = el("div", "dm-table-wrap");
      wrap.appendChild(el("p", "dm-form-hint", "该数据库没有 kv 或 logs 表，此处只读展示表与行数。"));
      var tables = data.tables || [];
      if (!tables.length) {
        wrap.appendChild(emptyState("暂无可展示的表", ""));
      } else {
        var tableWrap = el("div", "table-wrap");
        var table = el("table", "dm-table");
        var thead = el("thead");
        var headRow = el("tr");
        headRow.appendChild(el("th", "", "表"));
        headRow.appendChild(el("th", "", "行数"));
        thead.appendChild(headRow);
        table.appendChild(thead);
        var tbody = el("tbody");
        tables.forEach(function (item) {
          var tr = el("tr");
          tr.appendChild(el("td", "dm-col-key", item.name));
          tr.appendChild(el("td", "", item.rows === null || item.rows === undefined ? "—" : String(item.rows)));
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        tableWrap.appendChild(table);
        wrap.appendChild(tableWrap);
      }
      bodyEl.appendChild(wrap);
    }
    function openLogDialog(row) {
      if (!logDialog || !logForm) return;
      state.logRow = row;
      logForm.querySelector("[data-dm-log-id]").textContent = String(row.id);
      logForm.querySelector("[data-dm-log-ts]").textContent = formatTime(row.ts);
      logForm.querySelector("#dm-log-level").value = row.level || "INFO";
      logForm.querySelector("#dm-log-project").value = row.project || "";
      logForm.querySelector("#dm-log-code").value = row.code || "";
      logForm.querySelector("#dm-log-message").value = row.message || "";
      logForm.querySelector("#dm-log-context").value = row.context || "";
      var errorEl = logDialog.querySelector("[data-dm-log-error]");
      errorEl.hidden = true;
      errorEl.textContent = "";
      var submitEl = logDialog.querySelector("[data-dm-log-submit]");
      submitEl.disabled = false;
      logDialog.showModal();
      var messageInput = logForm.querySelector("#dm-log-message");
      if (messageInput) messageInput.focus();
    }
    if (logForm) {
      logForm.addEventListener("submit", function (event) {
        event.preventDefault();
        if (!state.logRow || !state.logContext) return;
        var errorEl = logDialog.querySelector("[data-dm-log-error]");
        var submitEl = logDialog.querySelector("[data-dm-log-submit]");
        errorEl.hidden = true;
        var fields = {
          level: logForm.querySelector("#dm-log-level").value,
          project: logForm.querySelector("#dm-log-project").value.trim(),
          code: logForm.querySelector("#dm-log-code").value.trim(),
          message: logForm.querySelector("#dm-log-message").value,
          context: logForm.querySelector("#dm-log-context").value
        };
        if (!fields.project) {
          errorEl.textContent = "项目不能为空";
          errorEl.hidden = false;
          return;
        }
        if (!fields.message) {
          errorEl.textContent = "消息不能为空";
          errorEl.hidden = false;
          return;
        }
        submitEl.disabled = true;
        api.post("/api/datamanager/mutate", {
          action: "log_update",
          project: state.logContext.project,
          db: state.logContext.db,
          id: state.logRow.id,
          fields: fields
        }).then(function () {
          var updatedId = state.logRow ? state.logRow.id : "";
          submitEl.disabled = false;
          logDialog.close();
          state.logRow = null;
          toast("已更新日志 #" + updatedId, "success");
          loadLogs(state.logContext.project, state.logContext.db, state.logContext.filters);
        }).catch(function (error) {
          submitEl.disabled = false;
          errorEl.textContent = errText(error, "保存失败");
          errorEl.hidden = false;
        });
      });
    }

    // -- temp -----------------------------------------------------------
    function openTemp(project, path, skipGuard) {
      if (!skipGuard && !confirmDiscard()) return;
      destroyEditor();
      setActive({ type: "temp", project: project, path: path });
      setToolbar([]);
      setStatus("读取 temp…");
      setMeta("");
      if (bodyEl) bodyEl.replaceChildren(el("div", "dm-loading", "正在读取 temp[" + project + "]/" + path + "…"));
      api.get("/api/datamanager/temp", { project: project, path: path }).then(function (data) {
        renderTempEditor({ project: project, path: path, value: data.value, isNew: false });
      }).catch(function (error) {
        setStatus("读取失败");
        setActive(null);
        if (bodyEl) bodyEl.replaceChildren(errorLine(errText(error, "读取 temp 失败")));
        toast(errText(error, "读取 temp 失败"), "error");
      });
    }
    function openTempNew(project, skipGuard) {
      if (!skipGuard && !confirmDiscard()) return;
      setActive(null);
      renderTempEditor({ project: project, path: "", value: {}, isNew: true });
    }
    function renderTempEditor(info) {
      destroyEditor();
      state.view = {
        type: "temp-value", project: info.project, path: info.path, isNew: info.isNew
      };
      setHeader("TEMP", "temp[" + info.project + "]" + (info.isNew ? " · 新增条目" : " / " + info.path), "badge-warning");
      setToolbar([
        makeButton("清空选择", {
          variant: "secondary", icon: "close",
          onClick: function () {
            if (!confirmDiscard()) return;
            showEmptyView("选择左侧数据库或 temp 条目");
          }
        })
      ]);
      setStatus(info.isNew ? "新增 temp 条目" : "已打开 temp 条目");
      setMeta("temp 是 Manager 共享内存；修改立即生效，重启清空");
      if (!bodyEl) return;
      bodyEl.replaceChildren();
      var wrap = el("div", "dm-form-pad dm-inline-form");
      var errorBox = el("div", "dm-error");
      errorBox.hidden = true;
      var note = el("div", "dm-split-note");
      note.appendChild(icon("warning"));
      note.appendChild(el("div", "", "修改/删除 temp 会立即影响运行中的项目（会话、日志环、服务器地址、debug 等）；不落盘，重启清空。"));
      wrap.appendChild(note);
      if (info.isNew) {
        wrap.appendChild(el("p", "dm-form-hint", "路径为相对项目的 key 段，用 / 分隔（例如 my/flag）；值必须是合法 JSON。"));
        var field = el("div", "field");
        var label = el("label", "field-label", "temp 路径（" + info.project + " / …）");
        label.setAttribute("for", "dm-temp-path");
        var pathInput = el("input", "input");
        pathInput.id = "dm-temp-path";
        pathInput.type = "text";
        pathInput.placeholder = "例如 my/flag";
        pathInput.setAttribute("autocomplete", "off");
        pathInput.setAttribute("spellcheck", "false");
        var pathRow = el("div", "row");
        var prefix = el("code", "mono", info.project + " /");
        pathRow.appendChild(prefix);
        pathRow.appendChild(pathInput);
        field.appendChild(label);
        field.appendChild(pathRow);
        field.appendChild(el("p", "field-hint", "用 / 分隔多个段；每段不能是 . 或 ..，不能包含反斜杠或 NUL。"));
        wrap.appendChild(field);
      } else {
        var meta = el("div", "dm-meta-line");
        meta.appendChild(document.createTextNode("temp 路径："));
        meta.appendChild(el("code", "mono", info.project + " / " + info.path));
        wrap.appendChild(meta);
      }
      wrap.appendChild(errorBox);
      var host = el("div", "dm-editor-host");
      wrap.appendChild(host);
      var actions = el("div", "dm-editor-actions");
      var saveBtn = makeButton("保存", {
        variant: "primary", icon: "save",
        onClick: function () { saveTemp(); }
      });
      actions.appendChild(saveBtn);
      actions.appendChild(el("span", "dm-spacer"));
      if (!info.isNew) {
        actions.appendChild(makeButton("删除 temp", {
          variant: "danger", icon: "trash",
          onClick: function () {
            askConfirm({
              title: "删除 temp 条目",
              text: "确定删除 temp[" + info.project + "]/" + info.path + " 吗？",
              hint: "删除后运行中的项目会立即看不到该条目（例如会话失效、日志环丢失），重启后本就不存在。",
              okLabel: "删除",
              onConfirm: function () {
                return api.post("/api/datamanager/mutate", {
                  action: "temp_delete", project: info.project, path: info.path
                }).then(function () {
                  state.dirty = false;
                  toast("已删除 temp 条目", "success");
                  showEmptyView("已删除 temp 条目", "选择左侧其他数据库或 temp 条目。");
                  return loadOverview();
                });
              }
            });
          }
        }));
      }
      wrap.appendChild(actions);
      bodyEl.appendChild(wrap);
      mountJsonEditor(host, JSON.stringify(info.value === undefined ? null : info.value, null, 2),
        function () { saveTemp(); });
      revealPane();
      function saveTemp() {
        if (state.saving || !state.editor) return;
        var path = info.isNew ? (wrap.querySelector("#dm-temp-path") || {}).value || "" : info.path;
        path = path.trim();
        if (!path) {
          errorBox.textContent = "请输入 temp 路径";
          errorBox.hidden = false;
          return;
        }
        var parsed;
        try {
          parsed = JSON.parse(state.editor.getValue());
        } catch (error) {
          errorBox.textContent = "JSON 解析失败：" + (error && error.message ? error.message : "格式错误");
          errorBox.hidden = false;
          return;
        }
        errorBox.hidden = true;
        state.saving = true;
        saveBtn.disabled = true;
        setStatus("保存中…");
        api.post("/api/datamanager/mutate", {
          action: "temp_save", project: info.project, path: path, value: parsed
        }).then(function () {
          state.saving = false;
          state.dirty = false;
          if (state.editor) state.editor.markClean();
          updateDirtyUi();
          saveBtn.disabled = false;
          toast("已保存 temp[" + info.project + "]/" + path, "success");
          loadOverview().then(function () {
            openTemp(info.project, path, true);
          });
        }).catch(function (error) {
          state.saving = false;
          saveBtn.disabled = false;
          setStatus("保存失败");
          errorBox.textContent = errText(error, "保存失败");
          errorBox.hidden = false;
          toast(errText(error, "保存失败"), "error");
        });
      }
    }

    // -- refresh + initial load -----------------------------------------
    Array.prototype.forEach.call(document.querySelectorAll("[data-dm-refresh]"), function (button) {
      button.addEventListener("click", function () {
        if (!confirmDiscard()) return;
        window.location.reload();
      });
    });
    window.addEventListener("beforeunload", function (event) {
      if (!state.dirty) return;
      event.preventDefault();
      event.returnValue = "";
      return "";
    });

    loadOverview().catch(function () { /* toast already shown */ });
  });
})();
