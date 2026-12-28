/* Process monitor: process tree (init -> workers -> descendants), threads/stacks, management actions; auto refresh. */
(function () {
  "use strict";

  var RUNTIME_TONES = {
    RUNNING: "success",
    STARTING: "info",
    RESTARTING: "warning",
    STOPPING: "warning",
    FAILED: "danger",
    STOPPED: "neutral",
    DISABLED: "neutral",
    UNKNOWN: "neutral"
  };
  var THREAD_TONES = {
    running: "success",
    waiting: "info",
    sleeping: "neutral",
    stopped: "neutral",
    zombie: "warning",
    uninterruptible: "warning",
    dead: "neutral",
    idle: "neutral",
    unknown: "neutral"
  };

  function ready(callback) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback);
    else callback();
  }

  ready(function () {
    var api = window.H2API || {};
    var state = {
      selectedPid: null,
      overview: null,
      refreshing: false,
      timer: null,
      collapsed: {},
      expandedStacks: {},
      stackScrolls: {}
    };
    var autoInput = document.querySelector("[data-proc-auto]");
    if (autoInput && autoInput.tagName !== "INPUT") autoInput = autoInput.querySelector("input");
    var refreshBtn = document.querySelector("[data-proc-refresh]");
    var updatedEl = document.querySelector("[data-proc-updated]");
    var errorEl = document.querySelector("[data-proc-error]");
    var rowsBody = document.querySelector("[data-proc-rows]");
    var threadBody = document.querySelector("[data-proc-thread-rows]");
    var threadHint = document.querySelector("[data-proc-thread-hint]");
    var threadError = document.querySelector("[data-proc-thread-error]");
    var threadMeta = document.querySelector("[data-proc-thread-meta]");

    function stat(name) {
      return document.querySelector('[data-proc-stat="' + name + '"]');
    }
    function setText(node, value) {
      if (!node) return;
      node.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    }
    function clearNode(node) {
      if (!node) return;
      while (node.firstChild) node.removeChild(node.firstChild);
    }
    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }
    function badge(text, tone) {
      return el("span", "badge badge-" + (tone || "neutral"), text);
    }
    function showError(node, error) {
      if (!node) return;
      var message = (error && (error.message || error.code)) || "请求失败";
      if (error && error.code && message.indexOf(error.code) < 0) message += " (" + error.code + ")";
      node.textContent = message;
      node.hidden = false;
    }
    function hideError(node) {
      if (!node) return;
      node.hidden = true;
      node.textContent = "";
    }
    function formatBytes(value) {
      if (value === null || value === undefined || value < 0) return "—";
      if (value >= 1073741824) return (value / 1073741824).toFixed(2) + " GB";
      if (value >= 1048576) return (value / 1048576).toFixed(1) + " MB";
      return Math.round(value / 1024) + " KB";
    }
    function formatUptime(seconds) {
      if (seconds === null || seconds === undefined || seconds < 0) return "—";
      var total = Math.floor(seconds);
      var days = Math.floor(total / 86400);
      var hours = Math.floor((total % 86400) / 3600);
      var minutes = Math.floor((total % 3600) / 60);
      var secs = total % 60;
      if (days > 0) return days + "天 " + hours + "小时";
      if (hours > 0) return hours + "小时 " + minutes + "分";
      if (minutes > 0) return minutes + "分 " + secs + "秒";
      return secs + "秒";
    }
    function appendEmpty(body, cols, text) {
      if (!body) return;
      var tr = el("tr", "proc-empty-row");
      var td = el("td", "table-empty", text);
      td.colSpan = cols;
      tr.appendChild(td);
      body.appendChild(tr);
    }
    function threadSourceText(process) {
      var source = process.threads_source || "none";
      var parts = [];
      if (source === "os+python") {
        parts.push("OS " + (process.os_threads === null ? "—" : process.os_threads));
        parts.push("Python " + (process.python_threads === null ? "—" : process.python_threads));
      } else if (source === "os") {
        parts.push("OS " + (process.os_threads === null ? "—" : process.os_threads));
      } else if (source === "python") {
        parts.push("Python " + (process.python_threads === null ? "—" : process.python_threads));
      } else {
        parts.push("不可用");
      }
      if (process.running_threads !== null && process.running_threads !== undefined) {
        parts.push("运行 " + process.running_threads);
      }
      return parts.join(" · ");
    }

    function findNode(nodes, pid) {
      for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        if (node.pid === pid) return node;
        var found = findNode(node.subtree || [], pid);
        if (found) return found;
      }
      return null;
    }
    function findCurrent(nodes) {
      for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        if (node.is_current) return node;
        var found = findCurrent(node.subtree || []);
        if (found) return found;
      }
      return null;
    }
    function firstWithPid(nodes) {
      for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        if (node.pid !== null && node.pid !== undefined) return node;
        var found = firstWithPid(node.subtree || []);
        if (found) return found;
      }
      return null;
    }
    function subtreeCount(node) {
      var children = node.subtree || [];
      var total = 1;
      for (var i = 0; i < children.length; i++) total += subtreeCount(children[i]);
      return total;
    }
    function childBadgeText(node) {
      if (node.project === null || node.project === undefined) return "init 辅助";
      var level = (node.depth || 3) - 2;
      if (level <= 1) return "子进程";
      if (level === 2) return "孙进程";
      if (level === 3) return "曾孙进程";
      if (level === 4) return "玄孙进程";
      return "后代进程";
    }

    function renderSummary(data) {
      var summary = data.summary || {};
      var current = findCurrent(data.tree || []);
      setText(stat("self-pid"), summary.selfPid);
      setText(
        stat("self-pid-hint"),
        current
          ? "父 PID " + (current.ppid === null ? "—" : current.ppid) +
            " · 线程 " + (current.threads === null ? "—" : current.threads)
          : "无当前进程信息"
      );
      setText(stat("manager-pid"), summary.managerPid === null ? "—" : summary.managerPid);
      setText(stat("manager-pid-hint"), "运行阶段 " + ((data.runtime || {}).phase || "UNKNOWN"));
      setText(stat("process-count"), summary.treeCount);
      setText(
        stat("process-count-hint"),
        "worker " + (summary.workerCount === null ? "—" : summary.workerCount) +
          " · 在线 " + (summary.runningWorkers === null ? "—" : summary.runningWorkers) +
          " · 后代 " + (summary.childCount === null ? "—" : summary.childCount)
      );
      setText(stat("thread-count"), current ? current.threads : null);
      setText(
        stat("thread-count-hint"),
        current
          ? "Python " + (current.python_threads === null ? "—" : current.python_threads) +
            " · OS " + (current.os_threads === null ? "—" : current.os_threads)
          : "—"
      );
    }

    function actionButton(label, title, extraClass, handler) {
      var button = el("button", "btn btn-secondary btn-sm proc-act" + (extraClass ? " " + extraClass : ""), label);
      button.type = "button";
      button.setAttribute("title", title || label);
      button.setAttribute("aria-label", title || label);
      button.addEventListener("click", handler);
      return button;
    }

    function doAction(payload, opts) {
      opts = opts || {};
      if (opts.confirm && !window.confirm(opts.confirm)) return;
      if (window.H2UI && window.H2UI.toast) window.H2UI.toast(opts.pending || "执行中…", "info");
      api.post("/api/processes/action", payload).then(function () {
        if (window.H2UI && window.H2UI.toast) window.H2UI.toast(opts.ok || "已执行", "success");
        if (opts.selfReload) {
          window.setTimeout(function () { window.location.reload(); }, 1600);
        } else {
          window.setTimeout(function () { refresh(); }, opts.delay || 900);
        }
      }).catch(function (error) {
        var message = (error && (error.message || error.code)) || "操作失败";
        if (error && error.code && message.indexOf(error.code) < 0) message += " (" + error.code + ")";
        showError(errorEl, error);
        if (window.H2UI && window.H2UI.toast) window.H2UI.toast(message, "error");
      });
    }

    function appendActions(cell, node) {
      var wrap = el("div", "proc-actions");
      if (node.pid !== null && node.pid !== undefined) {
        var selected = node.pid === state.selectedPid;
        wrap.appendChild(
          actionButton(
            selected ? "已选择" : "线程",
            "查看进程 " + node.pid + " 的线程",
            selected ? "is-active" : "",
            function () { selectProcess(node.pid); }
          )
        );
      }
      if (node.role === "worker") {
        if (node.pid !== null && node.pid !== undefined) {
          wrap.appendChild(
            actionButton("重启", "重启项目 " + node.project, "", function () {
              doAction({ action: "restart", project: node.project }, {
                confirm: node.is_current
                  ? "重启当前 sys 项目？页面会短暂断开并自动重载。"
                  : "重启项目 " + node.project + "？",
                ok: "已提交重启",
                selfReload: !!node.is_current,
                delay: 1000
              });
            })
          );
          if (!node.is_current) {
            wrap.appendChild(
              actionButton("停止", "停止项目 " + node.project, "proc-act-danger", function () {
                doAction({ action: "stop", project: node.project }, {
                  confirm: "停止项目 " + node.project + "？停止后不会自动重启，可在进程树中点「启动」恢复。",
                  ok: "已停止",
                  delay: 1000
                });
              })
            );
          }
        } else {
          wrap.appendChild(
            actionButton("启动", "启动项目 " + node.project, "", function () {
              doAction({ action: "start", project: node.project }, {
                confirm: "启动项目 " + node.project + "？",
                ok: "已启动",
                delay: 1300
              });
            })
          );
        }
      } else if (node.role === "child" && node.project) {
        var total = subtreeCount(node);
        wrap.appendChild(
          actionButton("结束", "结束子进程 " + node.pid + " 及其后代", "proc-act-danger", function () {
            doAction({ action: "kill", pid: node.pid }, {
              confirm: "结束 " + (node.name || "子进程") + " (PID " + node.pid + ")" +
                (total > 1 ? " 及其 " + (total - 1) + " 个后代" : "") + "？",
              ok: "已结束",
              delay: 800
            });
          })
        );
      }
      cell.appendChild(wrap);
    }

    function visitNode(node, depth) {
      var key = node.key || (
        node.pid !== null && node.pid !== undefined
          ? "pid:" + node.pid
          : "node:" + (node.project || node.name || depth)
      );
      var children = node.subtree || [];
      var hasChildren = children.length > 0;
      var collapsed = !!state.collapsed[key];
      var selected = node.pid !== null && node.pid !== undefined && node.pid === state.selectedPid;
      var tr = el(
        "tr",
        "proc-row proc-node proc-depth-" + Math.min(depth, 8) +
          (selected ? " is-selected" : "") + (node.stopped ? " proc-node-stopped" : "")
      );
      tr.setAttribute("data-proc-row", "");
      tr.setAttribute("data-node-key", key);
      if (node.pid !== null && node.pid !== undefined) tr.setAttribute("data-pid", String(node.pid));

      var nameCell = el("td");
      var nameLine = el("div", "proc-name proc-tree-name");
      var toggle = el("button", "proc-tree-toggle" + (hasChildren ? "" : " is-leaf"), hasChildren ? (collapsed ? "▸" : "▾") : "·");
      toggle.type = "button";
      toggle.disabled = !hasChildren;
      toggle.setAttribute("aria-label", hasChildren ? (collapsed ? "展开子进程" : "折叠子进程") : "无子进程");
      toggle.setAttribute("aria-expanded", hasChildren ? (collapsed ? "false" : "true") : "false");
      if (hasChildren) {
        toggle.addEventListener("click", function () {
          if (state.collapsed[key]) delete state.collapsed[key];
          else state.collapsed[key] = true;
          renderTree();
        });
      }
      nameLine.appendChild(toggle);
      nameLine.appendChild(el("strong", "", node.label || node.name || ("PID " + node.pid)));
      if (node.role === "manager") nameLine.appendChild(badge("init", "info"));
      if (node.role === "worker") {
        nameLine.appendChild(badge(node.project || "worker", "neutral"));
        if (node.is_current) nameLine.appendChild(badge("当前", "accent"));
      }
      if (node.role === "child") nameLine.appendChild(badge(childBadgeText(node), "neutral"));
      nameCell.appendChild(nameLine);

      var subs = [];
      if (node.role === "manager") {
        var projectChildren = 0;
        for (var p = 0; p < children.length; p++) {
          if (children[p].role === "worker") projectChildren += 1;
        }
        subs.push("主进程");
        subs.push("子进程 " + children.length + "（项目 " + projectChildren + " + 辅助 " + (children.length - projectChildren) + "）");
      } else if (node.role === "worker") {
        if (node.project) subs.push("项目 " + node.project);
        subs.push("worker");
        if (node.servers !== null && node.servers !== undefined) subs.push("服务器 " + node.servers);
        subs.push("下级 " + children.length);
      } else if (node.role === "child") {
        subs.push("父进程 " + (node.parent_label || "—") + " (" + node.parent_pid + ")");
      }
      if (subs.length) nameCell.appendChild(el("div", "proc-sub", subs.join(" · ")));
      if (node.command) nameCell.appendChild(el("div", "proc-sub proc-mono proc-cmd", node.command));
      tr.appendChild(nameCell);

      tr.appendChild(el("td", "proc-mono", node.pid === null || node.pid === undefined ? "—" : node.pid));

      var stateCell = el("td");
      stateCell.appendChild(badge(node.state_label || node.state || "未知", RUNTIME_TONES[node.state] || "neutral"));
      if (node.stopped) stateCell.appendChild(el("div", "proc-sub", "可点「启动」恢复"));
      if (node.alive === false && !node.stopped && node.pid !== null && node.pid !== undefined) {
        stateCell.appendChild(el("div", "proc-sub", "进程不可达"));
      }
      tr.appendChild(stateCell);

      var threadCell = el("td");
      threadCell.appendChild(el("div", "proc-mono", node.threads === null || node.threads === undefined ? "—" : node.threads));
      if (node.threads !== null && node.threads !== undefined) {
        threadCell.appendChild(el("div", "proc-sub", threadSourceText(node)));
      }
      tr.appendChild(threadCell);

      tr.appendChild(el("td", "proc-mono", formatBytes(node.memory_bytes)));
      tr.appendChild(el("td", "proc-mono", formatUptime(node.uptime_seconds)));

      var restartText = "—";
      if (node.restarts !== null && node.restarts !== undefined) {
        restartText = node.restarts + " / " + (node.crashes === null || node.crashes === undefined ? "—" : node.crashes);
      }
      tr.appendChild(el("td", "proc-mono", restartText));

      var errorCell = el("td", "proc-mono proc-errors");
      if (node.errors === null || node.errors === undefined) {
        errorCell.textContent = "—";
      } else {
        errorCell.textContent = String(node.errors);
        if (node.last_error && node.last_error.code) {
          errorCell.title = "最近：" + node.last_error.code + " " + (node.last_error.message || "");
        }
      }
      tr.appendChild(errorCell);

      var actionCell = el("td");
      appendActions(actionCell, node);
      tr.appendChild(actionCell);
      rowsBody.appendChild(tr);
      if (hasChildren && !collapsed) {
        for (var c = 0; c < children.length; c++) visitNode(children[c], depth + 1);
      }
    }

    function renderTree() {
      var data = state.overview || {};
      var roots = data.tree || [];
      clearNode(rowsBody);
      if (!rowsBody) return;
      if (!roots.length) {
        appendEmpty(rowsBody, 9, "暂无进程信息");
        return;
      }
      for (var i = 0; i < roots.length; i++) visitNode(roots[i], 1);
    }

    function renderThreadEmpty(text) {
      clearNode(threadBody);
      if (threadBody) appendEmpty(threadBody, 4, text);
    }

    function renderThreads(data) {
      var rows = data.threads || [];
      var process = data.process || {};
      hideError(threadError);
      var metaParts = ["PID " + data.pid];
      metaParts.push(
        data.isCurrent ? "当前进程" : (process.role === "child" ? "子进程" : (process.role === "manager" ? "init 管理器" : "其他进程"))
      );
      if (data.threadCount !== null && data.threadCount !== undefined) metaParts.push("线程 " + data.threadCount);
      if (data.pythonThreadCount !== null && data.pythonThreadCount !== undefined) {
        metaParts.push("Python " + data.pythonThreadCount);
      }
      if (data.osThreadCount !== null && data.osThreadCount !== undefined) {
        metaParts.push("OS " + data.osThreadCount);
      }
      if (data.truncated) metaParts.push("已截断");
      setText(threadMeta, metaParts.join(" · "));
      setText(threadHint, data.note || "");
      clearNode(threadBody);
      if (!threadBody) return;
      if (!rows.length) {
        appendEmpty(threadBody, 4, data.available ? "暂无线程数据" : "暂无线程详情");
        return;
      }
      for (var i = 0; i < rows.length; i++) {
        var row = rows[i];
        var tr = el("tr", "proc-thread-row" + (row.is_current ? " is-current" : ""));
        tr.setAttribute("data-proc-thread-row", "");
        tr.setAttribute("data-kind", row.kind || "");

        var threadCell = el("td");
        var nameLine = el("div", "proc-thread-name");
        nameLine.appendChild(el("strong", "", row.name || ("线程 " + row.tid)));
        if (row.kind === "python") nameLine.appendChild(badge("Python", "info"));
        else nameLine.appendChild(badge("OS", "neutral"));
        if (row.is_current) nameLine.appendChild(badge("当前请求", "accent"));
        threadCell.appendChild(nameLine);
        var idParts = [];
        if (row.tid !== null && row.tid !== undefined) idParts.push("TID " + row.tid);
        if (row.ident !== null && row.ident !== undefined) idParts.push("ident " + row.ident);
        if (row.os_tid !== null && row.os_tid !== undefined && row.os_tid !== row.tid) {
          idParts.push("OS TID " + row.os_tid);
        }
        if (idParts.length) threadCell.appendChild(el("div", "proc-sub", idParts.join(" · ")));
        tr.appendChild(threadCell);

        var stateCell = el("td");
        stateCell.appendChild(badge(row.state_label || row.state || "未知", THREAD_TONES[row.state] || "neutral"));
        if (row.os_state_label) {
          var raw = row.os_state_raw === null || row.os_state_raw === undefined ? "" : " (" + row.os_state_raw + ")";
          stateCell.appendChild(el("div", "proc-sub", "OS：" + row.os_state_label + raw));
        }
        if (row.note) stateCell.appendChild(el("div", "proc-sub", row.note));
        tr.appendChild(stateCell);

        var typeCell = el("td");
        typeCell.appendChild(el("div", "", row.kind === "python" ? "Python 线程" : "OS 线程"));
        var typeSubs = [];
        if (row.daemon === true) typeSubs.push("守护");
        else if (row.daemon === false) typeSubs.push("非守护");
        if (row.alive === false) typeSubs.push("已结束");
        if (typeSubs.length) typeCell.appendChild(el("div", "proc-sub", typeSubs.join(" · ")));
        tr.appendChild(typeCell);

        var stackCell = el("td");
        if (row.top_frame) {
          var top = row.top_frame;
          stackCell.appendChild(
            el("div", "proc-top proc-mono", (top.file || "?") + ":" + top.line + " · " + (top.function || "?"))
          );
          if (row.stack && row.stack.length > 1) {
            var stackKey = String(data.pid) + ":" + (
              row.tid !== null && row.tid !== undefined
                ? row.tid
                : (row.ident !== null && row.ident !== undefined ? row.ident : i)
            );
            var details = el("details", "proc-stack");
            details.setAttribute("data-proc-stack-key", stackKey);
            details.open = !!state.expandedStacks[stackKey];
            details.appendChild(el("summary", "", "栈 (" + row.stack.length + " 帧)"));
            var lines = [];
            for (var j = 0; j < row.stack.length; j++) {
              var frame = row.stack[j];
              lines.push((frame.file || "?") + ":" + frame.line + " · " + (frame.function || "?"));
            }
            var pre = el("pre", "proc-stack-pre proc-mono", lines.join(String.fromCharCode(10)));
            (function (key, node) {
              node.addEventListener("scroll", function () {
                state.stackScrolls[key] = node.scrollTop;
              });
            })(stackKey, pre);
            details.appendChild(pre);
            (function (key, node, preNode) {
              node.addEventListener("toggle", function () {
                if (node.open) {
                  state.expandedStacks[key] = true;
                  if (state.stackScrolls[key]) {
                    window.requestAnimationFrame(function () {
                      preNode.scrollTop = state.stackScrolls[key];
                    });
                  }
                } else {
                  delete state.expandedStacks[key];
                }
              });
            })(stackKey, details, pre);
            if (details.open && state.stackScrolls[stackKey]) {
              (function (key, preNode) {
                window.requestAnimationFrame(function () {
                  preNode.scrollTop = state.stackScrolls[key];
                });
              })(stackKey, pre);
            }
            stackCell.appendChild(details);
          }
        } else {
          stackCell.appendChild(
            el("div", "proc-sub", row.kind === "os" ? "OS 线程：无 Python 栈" : "无栈信息")
          );
        }
        tr.appendChild(stackCell);
        threadBody.appendChild(tr);
      }
    }

    async function loadThreads(pid) {
      if (pid === null || pid === undefined) {
        renderThreadEmpty("请选择进程");
        return;
      }
      try {
        var data = await api.get("/api/processes/threads", { pid: pid });
        if (state.selectedPid !== pid) return;
        renderThreads(data);
      } catch (error) {
        if (state.selectedPid !== pid) return;
        showError(threadError, error);
        setText(threadHint, "线程详情加载失败");
        renderThreadEmpty("线程详情加载失败");
      }
    }

    function selectProcess(pid) {
      state.selectedPid = pid;
      renderTree();
      loadThreads(pid);
    }

    async function refresh() {
      if (state.refreshing) return;
      state.refreshing = true;
      hideError(errorEl);
      try {
        var data = await api.get("/api/processes");
        state.overview = data;
        hideError(errorEl);
        var tree = data.tree || [];
        if (state.selectedPid !== null && !findNode(tree, state.selectedPid)) {
          state.selectedPid = null;
        }
        if (state.selectedPid === null) {
          var current = findCurrent(tree) || firstWithPid(tree);
          state.selectedPid = current ? current.pid : null;
        }
        renderSummary(data);
        renderTree();
        if (state.selectedPid !== null) await loadThreads(state.selectedPid);
        else renderThreadEmpty("暂无进程线程信息");
        var stamp = data.generatedAt ? new Date(data.generatedAt * 1000) : new Date();
        setText(updatedEl, "最近更新：" + stamp.toLocaleTimeString());
      } catch (error) {
        showError(errorEl, error);
      } finally {
        state.refreshing = false;
      }
    }

    function startTimer() {
      if (state.timer) clearInterval(state.timer);
      state.timer = setInterval(function () {
        if (autoInput && autoInput.checked && !document.hidden) refresh();
      }, 3000);
    }

    if (autoInput) {
      autoInput.addEventListener("change", function () {
        if (autoInput.checked) refresh();
      });
    }
    if (refreshBtn) {
      refreshBtn.addEventListener("click", function () {
        refresh();
      });
    }
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && autoInput && autoInput.checked) refresh();
    });
    refresh();
    startTimer();
  });
})();
