/* KAI page: passphrase form, lazy checkbox file tree, recorded-file decrypt. */
(function () {
  "use strict";

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  ready(function () {
    var api = window.H2API || {};
    var ui = window.H2UI || {};
    var CHUNK = 200;
    var root = document.querySelector("[data-kai-root]");
    var canOperate = root ? root.getAttribute("data-kai-can-operate") === "1" : false;
    var treeEl = document.querySelector("[data-kai-tree]");
    var countEl = document.querySelector("[data-kai-selected-count]");
    var selectAllEl = document.querySelector("[data-kai-select-all]");
    var encryptBtn = document.querySelector("[data-kai-encrypt]");
    var decryptBtn = document.querySelector("[data-kai-decrypt]");
    var refreshBtn = document.querySelector("[data-kai-refresh]");
    var resultEl = document.querySelector("[data-kai-result]");
    var passForm = document.querySelector("[data-kai-pass-form]");
    var recordAll = document.querySelector("[data-kai-record-all]");
    var recordDecryptBtn = document.querySelector("[data-kai-record-decrypt]");
    var selected = {};
    var busy = false;

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function icon(name) {
      var tpl = document.getElementById("kai-tpl-" + name);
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
    function friendly(error, fallback) {
      var message = errText(error, fallback);
      var labels = {
        "KAI key must be at least 4 characters": "KAI 密钥至少 4 个字符",
        "Decrypt all encrypted files before changing the KAI key": "已有加密文件，请先全部解密再更换密钥",
        "KAI key is not configured": "请先设置 KAI 密钥",
        "Machine id unavailable": "无法读取本机唯一 ID，加密与解密暂不可用",
        "File is already an encrypted container": "该文件已经是加密容器",
        "File is already recorded as encrypted": "该文件已记录为加密状态",
        "Encryption failed": "加密失败",
        "Decryption failed": "解密失败",
        "File not found": "文件不存在",
        "File already exists": "目标文件已存在",
        "Permission denied": "没有权限"
      };
      return labels[message] || message;
    }
    function selectedPaths() {
      return Object.keys(selected).filter(function (key) {
        return selected[key];
      });
    }
    function updateActions() {
      var count = selectedPaths().length;
      if (countEl) countEl.textContent = "已选 " + count + " 项";
      var disabled = !canOperate || busy || count === 0;
      if (encryptBtn) encryptBtn.disabled = disabled;
      if (decryptBtn) decryptBtn.disabled = disabled;
      if (treeEl) {
        var boxes = treeEl.querySelectorAll("input[data-kai-file]");
        var checked = 0;
        Array.prototype.forEach.call(boxes, function (box) {
          if (box.checked) checked += 1;
        });
        if (selectAllEl) {
          selectAllEl.checked = boxes.length > 0 && checked === boxes.length;
          selectAllEl.indeterminate = checked > 0 && checked < boxes.length;
        }
      }
      updateRecordActions();
    }
    function updateRecordActions() {
      if (!recordDecryptBtn) return;
      var boxes = document.querySelectorAll("input[data-kai-record]");
      var checked = 0;
      Array.prototype.forEach.call(boxes, function (box) {
        if (box.checked) checked += 1;
      });
      recordDecryptBtn.disabled = !canOperate || busy || checked === 0;
      if (recordAll) {
        recordAll.checked = boxes.length > 0 && checked === boxes.length;
        recordAll.indeterminate = checked > 0 && checked < boxes.length;
      }
    }
    function showResult(lines) {
      if (!resultEl) return;
      resultEl.replaceChildren();
      lines.forEach(function (item) {
        resultEl.appendChild(
          el("div", "kai-result-line" + (item.error ? " is-error" : ""), item.text)
        );
      });
      resultEl.hidden = false;
    }
    function clearResult() {
      if (!resultEl) return;
      resultEl.replaceChildren();
      resultEl.hidden = true;
    }
    function buildFile(entry) {
      var label = el("label", "kai-file");
      label.setAttribute("data-kai-file-row", entry.path);
      var box = document.createElement("input");
      box.type = "checkbox";
      box.setAttribute("data-kai-file", "");
      box.value = entry.path;
      box.checked = !!selected[entry.path];
      box.addEventListener("change", function () {
        if (box.checked) selected[entry.path] = true;
        else delete selected[entry.path];
        updateActions();
      });
      label.appendChild(box);
      var glyph = el("span", "kai-glyph");
      glyph.appendChild(icon("file"));
      label.appendChild(glyph);
      label.appendChild(el("span", "kai-name", entry.name));
      if (/\.kai$/i.test(entry.name)) {
        label.appendChild(el("span", "kai-badge", "加密容器"));
      }
      return label;
    }
    function buildDir(entry) {
      var node = el("div", "kai-node");
      var toggle = el("button", "kai-dir-toggle");
      toggle.type = "button";
      toggle.setAttribute("data-kai-dir", entry.path);
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "展开或收起 " + entry.name);
      var caret = el("span", "kai-caret");
      caret.appendChild(icon("chevron"));
      var glyph = el("span", "kai-glyph");
      glyph.appendChild(icon("folder"));
      toggle.appendChild(caret);
      toggle.appendChild(glyph);
      toggle.appendChild(el("span", "kai-name", entry.name));
      var children = el("div", "kai-children");
      children.setAttribute("data-kai-children", entry.path);
      children.hidden = true;
      var loaded = false;
      var loading = false;
      toggle.addEventListener("click", function () {
        var open = toggle.getAttribute("aria-expanded") === "true";
        if (open) {
          toggle.setAttribute("aria-expanded", "false");
          caret.classList.remove("is-open");
          children.hidden = true;
          return;
        }
        toggle.setAttribute("aria-expanded", "true");
        caret.classList.add("is-open");
        children.hidden = false;
        if (loaded || loading) return;
        loading = true;
        children.replaceChildren(el("div", "kai-tree-loading", "正在加载…"));
        api.get("/api/files/list", { path: entry.path }).then(function (data) {
          loading = false;
          loaded = true;
          children.replaceChildren();
          var entries = (data && data.entries) || [];
          var count = 0;
          entries.forEach(function (child) {
            if (child.kind === "dir") {
              children.appendChild(buildDir(child));
              count += 1;
            } else if (child.kind === "file") {
              children.appendChild(buildFile(child));
              count += 1;
            }
          });
          if (!count) children.appendChild(el("div", "kai-tree-empty", "空目录"));
          if (data && data.truncated) {
            children.appendChild(
              el("div", "kai-tree-loading", "条目超过上限，仅显示前 2000 项")
            );
          }
          updateActions();
        }).catch(function (error) {
          loading = false;
          children.replaceChildren(
            el("div", "kai-tree-loading", "加载失败：" + friendly(error, "未知错误"))
          );
          toast(friendly(error, "加载目录失败"), "error");
        });
      });
      node.appendChild(toggle);
      node.appendChild(children);
      return node;
    }
    function fillTree(container, entries, truncated) {
      container.replaceChildren();
      var count = 0;
      entries.forEach(function (entry) {
        if (entry.kind === "dir") {
          container.appendChild(buildDir(entry));
          count += 1;
        } else if (entry.kind === "file") {
          container.appendChild(buildFile(entry));
          count += 1;
        }
      });
      if (!count) container.appendChild(el("div", "kai-tree-empty", "空目录"));
      if (truncated) {
        container.appendChild(
          el("div", "kai-tree-loading", "条目超过上限，仅显示前 2000 项")
        );
      }
      updateActions();
    }
    function loadRoot() {
      if (!treeEl) return;
      treeEl.replaceChildren(el("div", "kai-tree-loading", "正在加载目录…"));
      api.get("/api/files/list", { path: "" }).then(function (data) {
        fillTree(treeEl, (data && data.entries) || [], !!(data && data.truncated));
      }).catch(function (error) {
        treeEl.replaceChildren(
          el("div", "kai-tree-loading", "加载失败：" + friendly(error, "未知错误"))
        );
        toast(friendly(error, "加载文件树失败"), "error");
      });
    }
    function runBatch(action, paths) {
      if (!canOperate) {
        toast("请先设置 KAI 密钥", "warning");
        return;
      }
      if (!paths.length) return;
      var label = action === "encrypt" ? "加密" : "解密";
      busy = true;
      updateActions();
      clearResult();
      var results = [];
      var index = 0;
      function step() {
        if (index >= paths.length) return Promise.resolve();
        var chunk = paths.slice(index, index + CHUNK);
        index += chunk.length;
        showResult([{ text: "正在" + label + " " + index + "/" + paths.length + "…", error: false }]);
        return api.post("/api/kai/" + action, { paths: chunk }).then(function (data) {
          results = results.concat((data && data.results) || []);
          return step();
        });
      }
      step().then(function () {
        busy = false;
        var failures = results.filter(function (item) {
          return item && item.ok === false;
        });
        if (!failures.length) {
          toast("已完成" + label + " " + results.length + " 个文件", "success");
          updateActions();
          window.setTimeout(function () {
            window.location.reload();
          }, 600);
          return;
        }
        var lines = [
          {
            text: "共 " + results.length + " 个文件：成功 " + (results.length - failures.length)
              + " 个，失败 " + failures.length + " 个。已成功的变更已生效；请刷新页面查看最新状态。",
            error: true
          }
        ];
        failures.forEach(function (item) {
          var suffix = friendly({ message: item.message }, "未知错误");
          if (item.code) suffix = "[" + item.code + "] " + suffix;
          lines.push({ text: "失败 " + (item.path || "") + "：" + suffix, error: true });
        });
        showResult(lines);
        toast("部分文件处理失败，请查看结果", "error");
        updateActions();
      }).catch(function (error) {
        busy = false;
        var message = friendly(error, "请求失败");
        var lines = [];
        if (results.length) {
          lines.push({
            text: "已处理 " + results.length + " 个文件；操作中断：" + message
              + "。请刷新页面查看最新状态。",
            error: true
          });
        } else {
          lines.push({ text: "操作失败：" + message, error: true });
        }
        showResult(lines);
        toast(message, "error");
        updateActions();
      });
    }
    function confirmEncrypt(paths) {
      return window.confirm(
        "将加密 " + paths.length + " 个文件。加密成功后原始文件会被删除并生成 .kai；"
          + "密钥绑定本机，迁移电脑前必须先一键解密。是否继续？"
      );
    }
    function confirmDecrypt(paths) {
      return window.confirm(
        "将解密 " + paths.length + " 个文件/密文，还原原始文件并删除对应 .kai。是否继续？"
      );
    }

    if (selectAllEl) {
      selectAllEl.addEventListener("change", function () {
        if (!treeEl) return;
        var boxes = treeEl.querySelectorAll("input[data-kai-file]");
        Array.prototype.forEach.call(boxes, function (box) {
          box.checked = selectAllEl.checked;
          if (box.checked) selected[box.value] = true;
          else delete selected[box.value];
        });
        updateActions();
      });
    }
    if (encryptBtn) {
      encryptBtn.addEventListener("click", function () {
        var paths = selectedPaths();
        if (!paths.length) return;
        if (!confirmEncrypt(paths)) return;
        runBatch("encrypt", paths);
      });
    }
    if (decryptBtn) {
      decryptBtn.addEventListener("click", function () {
        var paths = selectedPaths();
        if (!paths.length) return;
        if (!confirmDecrypt(paths)) return;
        runBatch("decrypt", paths);
      });
    }
    if (refreshBtn) {
      refreshBtn.addEventListener("click", function () {
        window.location.reload();
      });
    }
    Array.prototype.forEach.call(
      document.querySelectorAll("input[data-kai-record]"),
      function (box) {
        box.addEventListener("change", updateRecordActions);
      }
    );
    if (recordAll) {
      recordAll.addEventListener("change", function () {
        var boxes = document.querySelectorAll("input[data-kai-record]");
        Array.prototype.forEach.call(boxes, function (box) {
          box.checked = recordAll.checked;
        });
        updateRecordActions();
      });
    }
    if (recordDecryptBtn) {
      recordDecryptBtn.addEventListener("click", function () {
        var boxes = document.querySelectorAll("input[data-kai-record]");
        var paths = [];
        Array.prototype.forEach.call(boxes, function (box) {
          if (box.checked) paths.push(box.value);
        });
        if (!paths.length) {
          toast("请先勾选要解密的记录", "warning");
          return;
        }
        if (!confirmDecrypt(paths)) return;
        runBatch("decrypt", paths);
      });
    }
    if (passForm) {
      var passInput = passForm.querySelector("[name=pass]");
      var passError = passForm.querySelector("[data-kai-pass-error]")
        || passForm.querySelector(".auth-error");
      passForm.addEventListener("submit", function (event) {
        event.preventDefault();
        if (passError) {
          passError.hidden = true;
          passError.textContent = "";
        }
        var value = passInput ? passInput.value : "";
        if (Array.from(value).length < 4) {
          if (passError) {
            passError.textContent = "KAI 密钥至少 4 个字符";
            passError.hidden = false;
          }
          return;
        }
        var submit = passForm.querySelector("button[type=submit]");
        if (submit) {
          if (!submit.getAttribute("data-label")) {
            submit.setAttribute("data-label", submit.textContent);
          }
          submit.disabled = true;
          submit.classList.add("is-loading");
          submit.textContent = "保存中…";
        }
        api.post("/api/kai/pass", { pass: value }).then(function () {
          toast("KAI 密钥已保存", "success");
          window.setTimeout(function () {
            window.location.reload();
          }, 600);
        }).catch(function (error) {
          if (passError) {
            passError.textContent = friendly(error, "保存失败");
            passError.hidden = false;
          }
          if (submit) {
            submit.disabled = false;
            submit.classList.remove("is-loading");
            submit.textContent = submit.getAttribute("data-label");
          }
        });
      });
    }

    updateActions();
    loadRoot();
  });
})();
