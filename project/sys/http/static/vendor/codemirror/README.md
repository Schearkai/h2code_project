# CodeMirror 5.65.16 本地离线副本 / Local offline vendor copy

本目录是 [CodeMirror 5](https://codemirror.net/5/) **5.65.16** 的本地静态资源副本，**仅由 `/files`（文件管理）
与 `/datamanager`（DataManager 信息浏览）两个后台页面加载**；其他页面不应引用本目录。页面只引用本地
`/static/vendor/codemirror/...` 路径，运行时不访问任何 CDN，也不需要构建步骤。

This directory is a local static copy of **CodeMirror 5.65.16**, loaded **only by the `/files` and
`/datamanager` admin pages**. No other page should reference it. Pages use local
`/static/vendor/codemirror/...` URLs only: there are no CDN requests at runtime and no build step.

## 版本、来源与许可 / Version, provenance, license

- 版本 / Version: **5.65.16** (`CodeMirror.version === "5.65.16"`)
- 上游 / Upstream: <https://github.com/codemirror/codemirror5/tree/5.65.16>
- 下载源 / Source: `https://cdnjs.cloudflare.com/ajax/libs/codemirror/5.65.16/<relative-path>`
  （cdnjs 库 `codemirror` 5.65.16，抓取于 2026-12-19）。每个文件的 URL 为基址加下表相对路径，例如
  `.../codemirror.min.js`、`.../theme/monokai.min.css`、`.../mode/python/python.min.js`、
  `.../addon/search/search.min.js`。
- 许可 / License: **MIT**，见 [LICENSE](LICENSE)（Copyright (C) 2017 by Marijn Haverbeke and others）。
- 完整性 / Integrity: 18 个上游 JS/CSS 文件与 cdnjs `sri`（sha512）逐一匹配（0 不匹配），内容未改写。
- LICENSE 来源 / LICENSE source: `raw.githubusercontent.com`（TLS reset）与 `cdn.jsdelivr.net` 在下载环境
  不可达，cdnjs 的 `.../5.65.16/LICENSE` 返回 403，因此 `LICENSE` 逐字取自官方 npm 包
  `codemirror@5.65.16`（`package/LICENSE`，<https://registry.npmjs.org/codemirror/-/codemirror-5.65.16.tgz>；
  同一文本亦见 <https://unpkg.com/codemirror@5.65.16/LICENSE>），sha256 为
  `168a4becc968f5001e2ee2e0291b6e4daabafc1894a11ade1e11d56e96096e07`。
- Source maps: 5.65.16 的 min 文件中均无 `sourceMappingURL` 注释，因此无需剥离；本目录也不含 `.map`
  文件或对 `.map` 的引用。

### `mode/json/json.min.js` 说明 / JSON mode note

上游 CodeMirror 5.65.16 **没有** `mode/json/json.min.js`（cdnjs 与 npm 包均无此文件），JSON 高亮由
`mode/javascript/javascript.min.js` 提供（`application/json` → `{name: "javascript", json: true}`），且
上游只注册 `javascript` 模式名、不注册 `json` 模式名。当前 `/files`、`/datamanager` 页面会加载
`mode/json/json.min.js`，且 `static/js/editor.js` 使用 `mode: "json"`，因此本目录的
`mode/json/json.min.js` 是一个很小的**本地兼容垫片（非上游内容）**：把模式名 `json` 别名到内置的
JavaScript JSON 模式。它要求同时加载 `mode/javascript/javascript.min.js`（两个页面均已加载）。若页面改为
`mode: "application/json"` 或 `{name: "javascript", json: true}`，可删除该垫片并移除对应 `<script>`。

Upstream 5.65.16 ships no `mode/json/` file and registers no mode named `"json"`; JSON highlighting
lives in `mode/javascript/javascript.min.js`. This local shim (not upstream content) aliases `"json"`
to that bundled JSON mode and requires `mode/javascript/javascript.min.js` to be loaded. If pages
switch to `"application/json"` or `{name: "javascript", json: true}`, the shim and its `<script>` tag
can be removed.

## 文件清单 / File list

| 相对路径 / Relative path | 字节 / Bytes | 用途 / Purpose |
| --- | ---: | --- |
| `codemirror.min.js` | 170535 | 核心编辑器（UMD；v5.65.16）。Core editor. |
| `codemirror.min.css` | 6037 | 核心样式，必须最先加载。Core CSS (required). |
| `theme/monokai.min.css` | 1902 | Monokai 主题（`theme: "monokai"`），在核心 CSS 之后加载。 |
| `mode/python/python.min.js` | 6500 | Python 模式。Python mode. |
| `mode/javascript/javascript.min.js` | 17315 | JavaScript 模式 + JSON MIME；`htmlmixed` 与 `json` 垫片依赖，markdown 围栏代码可复用。 |
| `mode/json/json.min.js` | 1024 | **本地兼容垫片**（非上游）：注册 `json` 模式名；依赖 javascript 模式。 |
| `mode/css/css.min.js` | 27098 | CSS/SCSS/LESS 模式；`htmlmixed` 依赖。 |
| `mode/xml/xml.min.js` | 5981 | XML/HTML 模式；`htmlmixed` 依赖；`markdown` 的 HTML 块使用 text/html（缺失时降级）。 |
| `mode/htmlmixed/htmlmixed.min.js` | 2870 | HTML 混合模式；依赖 xml + javascript + css（由页面先加载）。 |
| `mode/markdown/markdown.min.js` | 14631 | Markdown 模式；HTML 块依赖 xml；未附 `mode/meta`，围栏语言需用已加载模式名（如 `javascript` 而非 `js`）。 |
| `mode/yaml/yaml.min.js` | 1819 | YAML 模式。YAML mode. |
| `mode/shell/shell.min.js` | 2753 | Shell 模式。Shell mode. |
| `addon/edit/matchbrackets.min.js` | 3096 | `matchBrackets` 选项。 |
| `addon/edit/closebrackets.min.js` | 3523 | `autoCloseBrackets` 选项。 |
| `addon/search/searchcursor.min.js` | 5277 | 搜索游标辅助；`search` 依赖，需先加载。 |
| `addon/search/search.min.js` | 5804 | 搜索/替换命令（`findPersistent` 等）；使用 dialog。 |
| `addon/dialog/dialog.min.js` | 2326 | `openDialog` / `openConfirm` / `openNotification`。 |
| `addon/dialog/dialog.min.css` | 398 | 对话框样式。Dialog styles. |
| `addon/selection/active-line.min.js` | 1328 | `styleActiveLine` 选项。 |
| `LICENSE` | 1113 | MIT 许可全文（来自 npm 包 `codemirror@5.65.16`）。 |
| `README.md` | — | 本说明。This document. |

18 个上游 JS/CSS 合计 279,193 字节；连同本地垫片与 `LICENSE` 共 281,330 字节（不含本 `README.md`）。

## 页面加载方式 / How pages load it

静态资源由 HTTP 适配器直接从 `/static/...` 提供；页面模板用常量 `_CM = "/static/vendor/codemirror"`
拼出本地 URL（见 `project/sys/http/files.py`、`project/sys/http/datamanager.py` 的 `_assets()`），
不引用 CDN、不依赖 Internet。加载顺序与依赖：

1. CSS（`<head>`）：`codemirror.min.css` → `theme/monokai.min.css` → `addon/dialog/dialog.min.css`。
2. JS（`defer`，按序执行）：`codemirror.min.js` → 模式脚本 → 插件脚本 → `/static/js/editor.js`。
   - `/files` 加载 9 个模式：python、javascript、json、css、xml、htmlmixed、markdown、yaml、shell。
   - `/datamanager` 只加载 javascript、json、python 三个模式。
   - 模式顺序：javascript 先于 json；xml、javascript、css 先于 htmlmixed；xml 先于 markdown。
   - 插件：matchbrackets、closebrackets、searchcursor、search、dialog、active-line；
     `searchcursor` 必须先于 `search` 加载，`dialog` 需在使用 `openDialog`（如查找/替换）前加载。
3. 初始化由 `static/js/editor.js` 统一完成：`CodeMirror.fromTextArea(...)`，`theme: "monokai"`、
   `lineNumbers`、`matchBrackets`、`autoCloseBrackets`、`styleActiveLine`，并在传入 `onSave` 时绑定
   `Ctrl-S` / `Cmd-S`。JSON 使用 `mode: "json"`（经上述垫片）；上游等价写法为
   `mode: "application/json"` 或 `mode: {name: "javascript", json: true}`。

最小示例 / Minimal example:

```html
<link rel="stylesheet" href="/static/vendor/codemirror/codemirror.min.css">
<link rel="stylesheet" href="/static/vendor/codemirror/theme/monokai.min.css">
<link rel="stylesheet" href="/static/vendor/codemirror/addon/dialog/dialog.min.css">
<script defer src="/static/vendor/codemirror/codemirror.min.js"></script>
<script defer src="/static/vendor/codemirror/mode/python/python.min.js"></script>
<!-- ... 其余模式与插件（见上表） ... -->
<script defer src="/static/js/editor.js"></script>
```

```js
var editor = CodeMirror.fromTextArea(textarea, {
  mode: "python", theme: "monokai", lineNumbers: true,
  matchBrackets: true, autoCloseBrackets: true, styleActiveLine: true
});
```

## 校验 / Verification (2026-12-19)

- 完整性：18 个上游 JS/CSS 与 cdnjs `sri` sha512 全部匹配（0 不匹配）。
- 非空 / 非 HTML：全部资源文件非空；JS/CSS 资产内无 `<!doctype`/`<html`/`<head`/`<body`、
  `resource not found` 或 `sourceMappingURL` 命中。
- 语法：全部 16 个 `.js` 文件（含本地垫片）通过 `node --check`（Node v26.13.1，0 失败）。
- 加载冒烟测试：在 Node `vm` + 最小 DOM stub 中按页面顺序加载 core、9 个模式、6 个插件与
  `/static/js/editor.js`：`CodeMirror.version === "5.65.16"`；9 个模式均可 `getMode`；`mode: "json"`
  解析为 `json` 且分词正确（`"a"` → `string property`、`1` → `number`、`true`/`null` → `atom`）；
  `findPersistent` 等命令、`openDialog` 等扩展、`matchBrackets` / `autoCloseBrackets` /
  `styleActiveLine` 选项均已注册；`H2Editor.modeFor("json") === "json"`。
- 未做真实浏览器交互测试：编辑器 DOM 渲染、查找/替换对话框与保存快捷键仍需页面联调验证。

## 维护 / Maintenance

- 升级时整目录替换为新版本 cdnjs 文件，重新做 SRI、`node --check` 与冒烟校验，并更新本 README 与文件
  清单；仍需保留本地 JSON 垫片，或同步修改页面与 `editor.js`。
- 重新分发时保留 `LICENSE`（MIT）。
- 本目录只读使用，不要在运行时写入或生成文件；仅 `/files` 与 `/datamanager` 页面加载。
