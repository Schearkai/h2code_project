/* File manager page: root-scoped tree, Monokai editor, create/rename/delete. */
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
    var MAX_BYTES = 256 * 1024;

    var treeEl = document.querySelector("[data-fm-tree]");
    var targetEl = document.querySelector("[data-fm-target]");
    var emptyEl = document.querySelector("[data-fm-empty]");
    var readonlyEl = document.querySelector("[data-fm-readonly]");
    var currentEl = document.querySelector("[data-fm-current]");
    var dirtyEl = document.querySelector("[data-fm-dirty]");
    var subEl = document.querySelector("[data-fm-sub]");
    var iconEl = document.querySelector("[data-fm-file-icon]");
    var saveBtn = document.querySelector("[data-fm-save]");
    var renameBtn = document.querySelector("[data-fm-rename-file]");
    var deleteBtn = document.querySelector("[data-fm-delete-file]");
    var statusEl = document.querySelector("[data-fm-status]");
    var langEl = document.querySelector("[data-fm-language]");
    var metaEl = document.querySelector("[data-fm-meta]");
    var codeEl = document.querySelector("[data-fm-code]");
    var entryDialog = document.getElementById("fm-entry-dialog");
    var entryForm = entryDialog ? entryDialog.querySelector("[data-fm-entry-form]") : null;
    var deleteDialog = document.getElementById("fm-delete-dialog");

    var state = {
      expanded: {},
      selected: "",
      selectedIsDir: true,
      targetDir: "",
      generation: 0,
      current: null,
      dirty: false,
      saving: false,
      editor: null,
      entry: { mode: "create", kind: "file", oldPath: "" },
      deleteTarget: null
    };

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function icon(name) {
      var tpl = document.getElementById("fm-tpl-" + name);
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
    function parentOf(path) {
      var index = path.lastIndexOf("/");
      return index < 0 ? "" : path.slice(0, index);
    }
    function baseName(path) {
      var index = path.lastIndexOf("/");
      return index < 0 ? path : path.slice(index + 1);
    }
    function joinPath(dir, name) {
      return dir ? dir + "/" + name : name;
    }
    function affectsCurrent(path) {
      if (!state.current) return false;
      var current = state.current.path;
      return current === path || current.indexOf(path + "/") === 0;
    }
    function expandAncestors(path) {
      var parts = path ? path.split("/") : [];
      var current = "";
      parts.forEach(function (part) {
        current = current ? current + "/" + part : part;
        state.expanded[current] = true;
      });
    }
    function formatSize(bytes) {
      var size = Number(bytes) || 0;
      if (size < 1024) return size + " B";
      if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
      return (size / (1024 * 1024)).toFixed(2) + " MB";
    }
    function formatTime(epoch) {
      var value = Number(epoch) || 0;
      if (!value) return "—";
      return new Date(value * 1000).toLocaleString("zh-CN", { hour12: false });
    }
    function languageLabel(language) {
      var labels = {
        python: "Python", javascript: "JavaScript", json: "JSON", css: "CSS",
        htmlmixed: "HTML", xml: "XML", markdown: "Markdown", yaml: "YAML",
        shell: "Shell", text: "纯文本"
      };
      return labels[language] || "纯文本";
    }
    function setStatus(text) {
      if (statusEl) statusEl.textContent = text;
    }

    // -- editor ---------------------------------------------------------
    var cmWrap = null;
    if (editorApi && codeEl) {
      state.editor = editorApi.create(codeEl, {
        language: "text",
        readOnly: true,
        onSave: function () { saveFile(); }
      });
      if (state.editor) {
        cmWrap = state.editor.cm.getWrapperElement();
        cmWrap.hidden = true;
        state.editor.cm.on("change", function () {
          if (!state.current || !state.current.editable) return;
          state.dirty = state.editor.isDirty();
          if (state.dirty) setStatus("有未保存修改");
          updateDirtyUi();
        });
      }
    }

    function confirmDiscard() {
      if (!state.dirty) return true;
      return window.confirm("当前文件有未保存的修改，继续将丢弃这些修改。是否继续？");
    }
    function revealEditor() {
      if (!window.matchMedia || !window.matchMedia("(max-width: 1050px)").matches) return;
      var pane = document.querySelector(".fm-editor-pane");
      if (pane && typeof pane.scrollIntoView === "function") {
        window.setTimeout(function () {
          pane.scrollIntoView({ behavior: "smooth", block: "start" });
          if (state.editor) state.editor.refresh();
        }, 80);
      }
    }
    function updateDirtyUi() {
      if (dirtyEl) dirtyEl.hidden = !state.dirty;
      if (saveBtn) saveBtn.disabled = !state.current || !state.current.editable || state.saving;
      if (renameBtn) renameBtn.disabled = !state.current;
      if (deleteBtn) deleteBtn.disabled = !state.current;
    }
    function clearEditor(message) {
      state.current = null;
      state.dirty = false;
      state.saving = false;
      if (state.editor) {
        state.editor.setReadOnly(true);
        state.editor.markClean();
      }
      if (cmWrap) cmWrap.hidden = true;
      if (emptyEl) emptyEl.hidden = false;
      if (readonlyEl) readonlyEl.hidden = true;
      if (currentEl) currentEl.textContent = "未选择文件";
      if (subEl) subEl.textContent = "从左侧选择文件开始编辑";
      if (iconEl) iconEl.replaceChildren();
      if (dirtyEl) dirtyEl.hidden = true;
      if (langEl) langEl.textContent = "";
      if (metaEl) metaEl.textContent = "";
      updateDirtyUi();
      setStatus(message || "就绪");
    }
    function renderReadonly(data) {
      readonlyEl.replaceChildren();
      var box = el("div", "fm-readonly-box");
      box.appendChild(icon("warning"));
      var text = el("div");
      var title = el("div", "fm-readonly-title");
      var detail = el("div", "fm-readonly-text");
      if (data.binary) {
        title.textContent = "二进制 / 非 UTF-8 文件（不可编辑）";
        detail.textContent = "该文件不是 UTF-8 文本，不能在在线编辑器中编辑；可重命名或删除。";
      } else if (data.too_large) {
        title.textContent = "文件超过 256 KB（不可编辑）";
        detail.textContent = "当前文件大小 " + formatSize(data.size) + "，超过在线编辑上限；可重命名或删除。";
      } else {
        title.textContent = "只读文件";
        detail.textContent = "当前文件不可编辑；可重命名或删除。";
      }
      text.appendChild(title);
      text.appendChild(detail);
      if (data.symlink) {
        var linkNote = el("div", "fm-readonly-text");
        linkNote.textContent = "当前路径是符号链接（指向 root 内）；保存会写入其目标文件。";
        text.appendChild(linkNote);
      }
      box.appendChild(text);
      readonlyEl.appendChild(box);
    }

    function openFile(path) {
      if (!confirmDiscard()) return;
      setSelected(path, false);
      updateSelectionClasses();
      setStatus("正在读取…");
      api.get("/api/files/read", { path: path }).then(function (data) {
        state.current = data;
        state.dirty = false;
        state.saving = false;
        if (currentEl) currentEl.textContent = "/" + data.path;
        if (iconEl) {
          iconEl.replaceChildren();
          iconEl.appendChild(icon("file"));
        }
        if (subEl) {
          subEl.textContent = formatSize(data.size) + " · " + formatTime(data.modified) +
            (data.symlink ? " · 符号链接" : "");
        }
        if (langEl) langEl.textContent = languageLabel(data.language);
        if (metaEl) metaEl.textContent = formatSize(data.size);
        var editable = !!data.editable && typeof data.content === "string";
        if (editable && state.editor && cmWrap) {
          if (emptyEl) emptyEl.hidden = true;
          if (readonlyEl) readonlyEl.hidden = true;
          cmWrap.hidden = false;
          state.editor.setReadOnly(false);
          state.editor.setValue(data.content, data.language);
          state.editor.markClean();
          state.dirty = false;
          updateDirtyUi();
          state.editor.refresh();
          state.editor.focus();
          setStatus("已打开");
        } else {
          if (cmWrap) cmWrap.hidden = true;
          if (emptyEl) emptyEl.hidden = true;
          if (readonlyEl) {
            readonlyEl.hidden = false;
            renderReadonly(data);
          }
          setStatus(data.binary ? "二进制文件（只读）" : data.too_large ? "文件过大（只读）" : "只读");
        }
        updateDirtyUi();
        revealEditor();
      }).catch(function (error) {
        toast(errText(error, "读取文件失败"), "error");
        clearEditor("读取失败");
      });
    }

    function saveFile() {
      if (!state.current || !state.current.editable || !state.editor || state.saving) return;
      state.saving = true;
      updateDirtyUi();
      setStatus("保存中…");
      var content = state.editor.getValue();
      api.post("/api/files/save", {
        path: state.current.path,
        content: content,
        sha256: state.current.sha256
      }).then(function (data) {
        state.current.sha256 = data.sha256;
        state.current.size = data.size;
        state.current.modified = data.modified;
        state.current.content = content;
        state.dirty = false;
        state.saving = false;
        state.editor.markClean();
        updateDirtyUi();
        if (metaEl) metaEl.textContent = formatSize(data.size);
        if (subEl) subEl.textContent = formatSize(data.size) + " · " + formatTime(data.modified);
        setStatus("已保存 " + formatTime(data.modified));
        toast("已保存 /" + data.path, "success");
      }).catch(function (error) {
        state.saving = false;
        updateDirtyUi();
        setStatus("保存失败");
        if (error && error.status === 409) {
          toast("文件已被外部修改，请刷新后重试，避免覆盖他人改动", "error");
        } else {
          toast(errText(error, "保存失败"), "error");
        }
      });
    }

    // -- tree -----------------------------------------------------------
    function setSelected(path, isDir) {
      state.selected = path;
      state.selectedIsDir = !!isDir;
      var target = "";
      if (path) target = isDir ? path : parentOf(path);
      state.targetDir = target;
      if (targetEl) targetEl.textContent = target ? "/" + target + "/" : "/";
    }
    function updateSelectionClasses() {
      if (!treeEl) return;
      Array.prototype.forEach.call(treeEl.querySelectorAll(".fm-row"), function (row) {
        row.classList.toggle("is-selected", row.getAttribute("data-path") === state.selected);
      });
    }
    function buildNode(entry, generation, isRoot) {
      var wrap = el("div", "fm-node");
      var row = el("div", "fm-row");
      row.setAttribute("role", "treeitem");
      row.setAttribute("data-path", entry.path);
      row.setAttribute("data-kind", entry.kind || "file");
      row.setAttribute("data-isdir", entry.is_dir ? "1" : "0");
      if (entry.is_dir) row.classList.add("is-dir");
      if (entry.external) row.classList.add("is-blocked");
      var children = el("div", "fm-children");
      children.hidden = true;

      var caret;
      if (!isRoot && entry.is_dir) {
        caret = el("button", "fm-caret");
        caret.type = "button";
        caret.setAttribute("data-fm-toggle", "");
        caret.setAttribute("aria-label", "展开或收起 " + entry.name);
        caret.setAttribute("aria-expanded", "false");
        caret.appendChild(icon("chevron"));
        caret.addEventListener("click", function (event) {
          event.stopPropagation();
          toggleDir(entry, row, children, generation);
        });
      } else {
        caret = el("span", "fm-caret");
        caret.setAttribute("aria-hidden", "true");
        if (isRoot) caret.classList.add("is-open");
      }
      row.appendChild(caret);

      var glyph = el("span", "fm-row-icon");
      if (isRoot) glyph.appendChild(icon("folder-open"));
      else if (entry.is_dir) glyph.appendChild(icon("folder"));
      else glyph.appendChild(icon("file"));
      row.appendChild(glyph);

      var nameBtn = el("button", "fm-row-name", entry.name);
      nameBtn.type = "button";
      nameBtn.title = "/" + entry.path + (entry.external ? "（符号链接指向 root 外）" : "");
      nameBtn.addEventListener("click", function (event) {
        event.stopPropagation();
        setSelected(entry.path, entry.is_dir);
        updateSelectionClasses();
        if (isRoot) return;
        if (entry.is_dir) {
          toggleDir(entry, row, children, generation);
        } else if (entry.external) {
          toast("该符号链接指向 root 外，不能打开或进入", "warning");
        } else if (entry.kind === "other") {
          toast("不支持打开该类型的文件", "warning");
        } else {
          openFile(entry.path);
        }
      });
      row.appendChild(nameBtn);

      if (entry.external) {
        row.appendChild(el("span", "fm-row-badge is-warn", "外链"));
      } else if (entry.symlink) {
        row.appendChild(el("span", "fm-row-badge", "链接"));
      } else if (!entry.is_dir && entry.kind === "other") {
        row.appendChild(el("span", "fm-row-badge", "其他"));
      }

      if (!isRoot) {
        var actions = el("span", "fm-row-actions");
        var rename = el("button", "fm-icon-btn");
        rename.type = "button";
        rename.title = "重命名";
        rename.setAttribute("data-fm-row-rename", "");
        rename.setAttribute("aria-label", "重命名 " + entry.name);
        rename.appendChild(icon("edit"));
        rename.addEventListener("click", function (event) {
          event.stopPropagation();
          openRename(entry);
        });
        var remove = el("button", "fm-icon-btn is-danger");
        remove.type = "button";
        remove.title = "删除";
        remove.setAttribute("data-fm-row-delete", "");
        remove.setAttribute("aria-label", "删除 " + entry.name);
        remove.appendChild(icon("trash"));
        remove.addEventListener("click", function (event) {
          event.stopPropagation();
          openDelete(entry);
        });
        actions.appendChild(rename);
        actions.appendChild(remove);
        row.appendChild(actions);
      }

      row.addEventListener("click", function (event) {
        if (event.target && event.target.closest("button")) return;
        setSelected(entry.path, entry.is_dir);
        updateSelectionClasses();
        if (isRoot) return;
        if (entry.is_dir) {
          toggleDir(entry, row, children, generation);
        } else if (entry.external) {
          toast("该符号链接指向 root 外，不能打开或进入", "warning");
        } else if (entry.kind === "other") {
          toast("不支持打开该类型的文件", "warning");
        } else {
          openFile(entry.path);
        }
      });

      wrap.appendChild(row);
      wrap.appendChild(children);
      return { wrap: wrap, row: row, children: children };
    }

    function populate(container, entries, generation) {
      container.replaceChildren();
      entries.forEach(function (entry) {
        var node = buildNode(entry, generation, false);
        container.appendChild(node.wrap);
        if (entry.is_dir && state.expanded[entry.path]) {
          node.row.classList.add("is-open");
          var toggle = node.row.querySelector("[data-fm-toggle]");
          if (toggle) {
            toggle.classList.add("is-open");
            toggle.setAttribute("aria-expanded", "true");
          }
          node.children.hidden = false;
          expandDir(entry, node.row, node.children, generation);
        }
      });
    }

    function expandDir(entry, row, children, generation) {
      if (children.getAttribute("data-loaded") === "1") return;
      children.replaceChildren(el("div", "fm-loading", "正在加载…"));
      api.get("/api/files/list", { path: entry.path }).then(function (data) {
        if (generation !== state.generation) return;
        children.setAttribute("data-loaded", "1");
        populate(children, data.entries || [], generation);
        if (data.truncated) {
          children.appendChild(el("div", "fm-loading", "条目超过上限，仅显示前 2000 项"));
        }
      }).catch(function (error) {
        if (generation !== state.generation) return;
        children.replaceChildren(el("div", "fm-loading", "加载失败：" + errText(error, "未知错误")));
        toast(errText(error, "加载目录失败"), "error");
      });
    }

    function toggleDir(entry, row, children, generation) {
      if (entry.is_dir && state.expanded[entry.path]) {
        state.expanded[entry.path] = false;
        row.classList.remove("is-open");
        var toggle = row.querySelector("[data-fm-toggle]");
        if (toggle) {
          toggle.classList.remove("is-open");
          toggle.setAttribute("aria-expanded", "false");
        }
        children.hidden = true;
        return;
      }
      state.expanded[entry.path] = true;
      row.classList.add("is-open");
      var openToggle = row.querySelector("[data-fm-toggle]");
      if (openToggle) {
        openToggle.classList.add("is-open");
        openToggle.setAttribute("aria-expanded", "true");
      }
      children.hidden = false;
      expandDir(entry, row, children, generation);
    }

    function refreshTree() {
      var generation = ++state.generation;
      treeEl.replaceChildren(el("div", "fm-loading", "正在加载目录…"));
      api.get("/api/files/list", { path: "" }).then(function (data) {
        if (generation !== state.generation) return;
        treeEl.replaceChildren();
        var rootEntry = {
          name: "root", path: "", kind: "dir", is_dir: true, editable: false,
          external: false, symlink: false
        };
        var rootNode = buildNode(rootEntry, generation, true);
        rootNode.row.classList.add("is-open");
        rootNode.children.hidden = false;
        treeEl.appendChild(rootNode.wrap);
        populate(rootNode.children, data.entries || [], generation);
        if (data.truncated) {
          rootNode.children.appendChild(
            el("div", "fm-loading", "条目超过上限，仅显示前 2000 项")
          );
        }
        updateSelectionClasses();
      }).catch(function (error) {
        if (generation !== state.generation) return;
        treeEl.replaceChildren(el("div", "fm-loading", "加载失败：" + errText(error, "未知错误")));
        toast(errText(error, "加载文件树失败"), "error");
      });
    }

    // -- entry dialog (create / rename) ---------------------------------
    function openEntryDialog(mode, options) {
      if (!entryDialog || !entryForm) return;
      var opts = options || {};
      var nameInput = entryForm.querySelector("[name=name]");
      var titleEl = entryDialog.querySelector("[data-fm-entry-title]");
      var labelEl = entryDialog.querySelector("[data-fm-entry-label]");
      var dirEl = entryDialog.querySelector("[data-fm-entry-dir]");
      var hintEl = entryDialog.querySelector("[data-fm-entry-hint]");
      var errorEl = entryDialog.querySelector("[data-fm-entry-error]");
      var submitEl = entryDialog.querySelector("[data-fm-entry-submit]");
      var dir = "";
      if (mode === "create") {
        dir = state.targetDir;
        state.entry = { mode: "create", kind: opts.kind || "file", oldPath: "" };
        titleEl.textContent = state.entry.kind === "dir" ? "新建目录" : "新建文件";
        labelEl.textContent = state.entry.kind === "dir" ? "目录名称" : "文件名称";
        hintEl.textContent = "不能包含 / 或 \\；支持以 . 开头的隐藏名称，例如 .env。";
        submitEl.textContent = "创建";
        nameInput.value = "";
        nameInput.placeholder = state.entry.kind === "dir" ? "例如 docs" : "例如 NOTES.md";
      } else {
        dir = parentOf(opts.path || "");
        state.entry = { mode: "rename", kind: opts.kind || "file", oldPath: opts.path || "" };
        titleEl.textContent = "重命名";
        labelEl.textContent = "新名称";
        hintEl.textContent = "仅修改当前所在目录中的名称，不会移动位置。";
        submitEl.textContent = "重命名";
        nameInput.value = baseName(opts.path || "");
      }
      dirEl.textContent = dir ? "/" + dir + "/" : "/";
      errorEl.hidden = true;
      errorEl.textContent = "";
      entryDialog.showModal();
      nameInput.focus();
      nameInput.select();
    }

    function closeEntryDialog() {
      if (entryDialog && entryDialog.open) entryDialog.close();
    }

    function submitEntry() {
      if (!entryForm || !entryDialog) return;
      var nameInput = entryForm.querySelector("[name=name]");
      var errorEl = entryDialog.querySelector("[data-fm-entry-error]");
      var submitEl = entryDialog.querySelector("[data-fm-entry-submit]");
      var name = nameInput.value;
      function showError(message) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      }
      errorEl.hidden = true;
      if (!name) return showError("请输入名称");
      if (name === "." || name === "..") return showError("名称不能是 . 或 ..");
      if (name.indexOf("/") >= 0 || name.indexOf("\\") >= 0) return showError("名称不能包含 / 或 \\");
      submitEl.disabled = true;
      var original = submitEl.textContent;
      submitEl.textContent = "处理中…";
      var done = function () {
        submitEl.disabled = false;
        submitEl.textContent = original;
      };
      if (state.entry.mode === "create") {
        var dir = state.targetDir;
        var path = joinPath(dir, name);
        api.post("/api/files/create", { path: path, kind: state.entry.kind, content: "" }).then(function () {
          done();
          closeEntryDialog();
          expandAncestors(dir);
          if (state.entry.kind === "file") {
            setSelected(path, false);
            refreshTree();
            openFile(path);
          } else {
            state.expanded[path] = true;
            expandAncestors(dir);
            setSelected(path, true);
            refreshTree();
            toast("已创建目录 /" + path, "success");
          }
        }).catch(function (error) {
          done();
          showError(errText(error, "创建失败"));
        });
      } else {
        var oldPath = state.entry.oldPath;
        var newPath = joinPath(parentOf(oldPath), name);
        if (newPath === oldPath) {
          closeEntryDialog();
          return;
        }
        if (affectsCurrent(oldPath) && state.dirty && !confirmDiscard()) {
          done();
          return;
        }
        api.post("/api/files/rename", { path: oldPath, new_path: newPath }).then(function (data) {
          done();
          closeEntryDialog();
          expandAncestors(parentOf(newPath));
          if (state.current) {
            if (state.current.path === oldPath) {
              if (data.kind === "dir") {
                clearEditor("已重命名目录");
              } else {
                openFile(newPath);
              }
            } else if (state.current.path.indexOf(oldPath + "/") === 0) {
              clearEditor("所在目录已重命名");
            }
          }
          setSelected(newPath, data.kind === "dir");
          refreshTree();
          toast("已重命名为 /" + newPath, "success");
        }).catch(function (error) {
          done();
          showError(errText(error, "重命名失败"));
        });
      }
    }

    // -- delete dialog --------------------------------------------------
    function openDelete(entry) {
      if (!deleteDialog) return;
      var isDir = entry.kind === "dir" || (!entry.symlink && entry.is_dir === true);
      state.deleteTarget = {
        path: entry.path,
        isDir: isDir,
        kind: isDir ? "dir" : entry.symlink ? "symlink" : entry.kind || "file"
      };
      var titleEl = deleteDialog.querySelector("[data-fm-delete-title]");
      var pathEl = deleteDialog.querySelector("[data-fm-delete-path]");
      var hintEl = deleteDialog.querySelector("[data-fm-delete-hint]");
      var errorEl = deleteDialog.querySelector("[data-fm-delete-error]");
      var confirmEl = deleteDialog.querySelector("[data-fm-delete-confirm]");
      titleEl.textContent = isDir ? "删除目录" : state.deleteTarget.kind === "symlink" ? "删除符号链接" : "删除文件";
      pathEl.textContent = "/" + entry.path;
      hintEl.textContent = isDir
        ? "将递归删除该目录及其中所有文件与子目录，且无法恢复。"
        : "删除后无法恢复。";
      errorEl.hidden = true;
      errorEl.textContent = "";
      confirmEl.disabled = false;
      confirmEl.textContent = "";
      confirmEl.appendChild(icon("trash"));
      confirmEl.appendChild(document.createTextNode(isDir ? "删除目录" : "删除"));
      deleteDialog.showModal();
    }

    function submitDelete() {
      if (!deleteDialog || !state.deleteTarget) return;
      var target = state.deleteTarget;
      var errorEl = deleteDialog.querySelector("[data-fm-delete-error]");
      var confirmEl = deleteDialog.querySelector("[data-fm-delete-confirm]");
      errorEl.hidden = true;
      if (affectsCurrent(target.path) && state.dirty && !confirmDiscard()) {
        return;
      }
      confirmEl.disabled = true;
      api.post("/api/files/delete", { path: target.path, recursive: target.isDir }).then(function () {
        deleteDialog.close();
        if (state.current && (state.current.path === target.path ||
            state.current.path.indexOf(target.path + "/") === 0)) {
          clearEditor("已删除");
        }
        Object.keys(state.expanded).forEach(function (key) {
          if (key === target.path || key.indexOf(target.path + "/") === 0) delete state.expanded[key];
        });
        if (state.selected === target.path || state.selected.indexOf(target.path + "/") === 0) {
          setSelected("", true);
        }
        refreshTree();
        toast("已删除 /" + target.path, "success");
      }).catch(function (error) {
        confirmEl.disabled = false;
        errorEl.textContent = errText(error, "删除失败");
        errorEl.hidden = false;
      });
    }

    function openRename(entry) {
      openEntryDialog("rename", { kind: entry.kind === "dir" ? "dir" : "file", path: entry.path });
    }

    // -- wire events ----------------------------------------------------
    Array.prototype.forEach.call(document.querySelectorAll("[data-fm-create]"), function (button) {
      button.addEventListener("click", function () {
        openEntryDialog("create", { kind: button.getAttribute("data-fm-create") || "file" });
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-fm-refresh]"), function (button) {
      button.addEventListener("click", function () {
        refreshTree();
        toast("目录已刷新", "success");
      });
    });
    if (saveBtn) saveBtn.addEventListener("click", saveFile);
    if (renameBtn) {
      renameBtn.addEventListener("click", function () {
        if (state.current) openEntryDialog("rename", { kind: "file", path: state.current.path });
      });
    }
    if (deleteBtn) {
      deleteBtn.addEventListener("click", function () {
        if (state.current) {
          openDelete({
            path: state.current.path,
            kind: "file",
            symlink: !!state.current.symlink,
            is_dir: false
          });
        }
      });
    }
    if (entryForm) {
      entryForm.addEventListener("submit", function (event) {
        event.preventDefault();
        submitEntry();
      });
    }
    if (deleteDialog) {
      var confirmEl = deleteDialog.querySelector("[data-fm-delete-confirm]");
      if (confirmEl) confirmEl.addEventListener("click", submitDelete);
    }
    window.addEventListener("beforeunload", function (event) {
      if (!state.dirty) return;
      event.preventDefault();
      event.returnValue = "";
      return "";
    });

    refreshTree();
    clearEditor("就绪");
    updateDirtyUi();
  });
})();
