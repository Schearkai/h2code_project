# 统一 UI 与样式指南 / Unified UI & Styling

> 范围：`project/sys/admin/ui/`（统一组件库）怎么用、怎么加元素/页面、怎么写样式与 CSS、怎么加新样式/新组件/图标/JS。
> 项目创建/骨架/复用见 [README.md](README.md)；sys/example 见 [SYS.md](SYS.md)/[EXAMPLE.md](EXAMPLE.md)；完整组件 API/字段/预设见 [project/sys/admin/ui/README.md](../../project/sys/admin/ui/README.md)。
> **统一 UI 是可选的**：`sys`/`example` 业务页已全部使用统一 UI；新项目/特殊页面可以自己写 HTML/CSS/JS（参考 `/ui-kit` 的组件与 class），但必须遵守本文的样式/格式/安全约定；选择统一 UI 时按“选框 → 放内容 → 插表单/按钮”写，不手写布局 HTML。

> **模块调用硬性规定**：页面、域组件、UI、服务等**应用模块一律经 `ctx.module` 加载**（`ctx.module.load_module("sys/admin/ui")`、`ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)`）；**不要直接 import 应用模块**（包外相对 import/`importlib` 也不行），否则不会热加载；**整体加载的目录包（当前 `sys/admin/ui`）会热加载**：loader 对包内全部 `.py` 聚合指纹，任一子模块变化整包重新执行、下一请求生效（已实测/回归测试），所以包内相对导入不会锁死旧代码；包外仍只能用 `ui.form` 等导出名。ctx 全貌、h2code API 调用与反例见 [README.md](README.md) §3。

> **共享壳布局与侧边栏**：桌面端为全高左侧栏 + 右侧顶栏/内容（grid areas `"sidebar topbar" "sidebar main"`）；品牌 H2 +「H2Code 系统后台」在侧栏顶部（其后 `<` 收起按钮 `data-sidebar-collapse`），登录后桌面端顶栏不放品牌、只放面包屑/主题/账户/退出；收起为 68px 图标栏，侧栏 `<` 按钮隐藏，仅顶栏出现一个 `>` 展开按钮（`data-sidebar-expand`，不重复）；状态存 `localStorage["h2.sidebar.collapsed"]`（`static/js/sidebar.js` + `ui.js`）。移动端（≤900px）与未登录页保持原样：顶栏品牌 + `data-sidebar-toggle` 抽屉 / 全宽无侧栏。页面无需自己实现，也不要另写内联脚本/内联样式。
>
> **第三方 UI/图表/编辑器资源（开源合规）**：优先复用仓库自有组件；确需使用 GitHub/第三方开源库（如 Lightweight Charts、CodeMirror）时，必须本地 vendor 到项目 static/vendor/（保留上游 LICENSE/来源/版本/改动说明、禁止运行时 CDN/外部脚本），并按 [README.md](README.md) §0 在项目 OPEN_SOURCE.md / NOTICE / 根 NOTICE 登记（上游链接、许可、版本、是否二次改动、改了哪些文件）；当前清单：sys CodeMirror（MIT，含本地 JSON 垫片）、example Lightweight Charts v4.2.2（Apache-2.0 原样）。图标/字体/图片若来自第三方同样登记；用户提供素材单独注明、不默认按 Apache-2.0 授权。新增/修改后运行 tests/unit/test_docs.py。

## 1. 分层：先选框 → 再放内容 → 再插表单/按钮

```python
ui = ctx.module.load_module("sys/admin/ui")

return ui.stack(                                  # 1) 框/布局
    ui.page_header(
        "工作台",
        subtitle="只写自己的内容",
        icon_name="dashboard",
        actions=[ui.button("刷新", variant="secondary", size="sm", icon_name="refresh", href="/")],
    ),
    ui.card(                                      # 框 = card；内容 + 表单槽 + 按钮槽
        ui.kv([("用户名", ui.text(user, tag="span", mono=True)), ("权限", role_label)]),
        title="我的资料",
        form=ui.form("profile", {"email": email, "phone": phone}, "grid", card=False),
        actions=[ui.button("编辑", variant="secondary", size="sm", href="/account")],
    ),
    gap="lg",
)
```

- **框（layout）**：`stack(*children, gap=sm|md|lg|xl)`、`row(...)`、`grid(..., columns=2|3|4|auto)`、`actions(*buttons, align=)`、`card(body=None, *, title, subtitle, actions, form, footer, bare=False)`、`modal(id, title, *, size="sm", body, form, actions, title_attrs, title_id)`、`auth_frame(...)`、`page_body(...)`、`output`、`log_view`、`disclosure`、`icon_templates`、`script/scripts/stylesheet`。
- **内容（typography/states）**：`title(level=, size=sm|md|lg|xl, tone=, id=)`、`text(value, tag=p|span|div, size=xs|sm|md|lg, tone=muted|subtle|danger|success|warning|info, weight=medium|semibold, mono=, id=, class_name=)`、`strong(...)`、`code(...)`、`link(label, href, icon_name=, external=)`、`kv([(label, value)])`、`list_items(items, ordered=)`、`prose(*children)`、`divider()`；`result(tone=, icon_name=, title=, description=, code=, actions=)`、`empty_state(...)`。
- **控件/槽位**：`ui.form(...)` 放进 `card(form=...)`/`modal(form=...)`；`ui.button` 放进 `page_header(actions=[...])`/`card(actions=[...])`/`result(actions=[...])`/`modal(actions=[...])`/`actions([...])`；`ui.table`、`ui.image`、`ui.avatar`、`ui.pagination`、`ui.check`、`ui.badge`、`ui.alert`、`ui.note`、`ui.error_line`。
- **内容渲染规则**：`ui.text/title/strong/result.description/kv` 对普通字符串**自动转义**，组件输出（`SafeHtml`）原样插入；**混合富文本必须传 list**：`ui.text(["当前 ", ui.strong(user), "，来自 ", ui.code("sys")])`（不要用字符串拼接）；`ui.raw()` 仅用于可信特例（如 `ui-kit` 组件目录）。
- 表单字段/预设/弹窗扩展键（`fields/overrides/before/body_class/actions_class/submit_last/wrapper_attrs/...`）见 [ui/README.md](../../project/sys/admin/ui/README.md) 与 [ui/forms.py](../../project/sys/admin/ui/forms.py) 的 `form` docstring。

### 典型元素

```python
# 表单：预设（profile/password/user-add/user-reset/login）或自定义 fields
ui.form("profile", {"email": email, "phone": phone}, "grid", card=False)
ui.form("feedback", {"kind": "bug"}, "grid", title="反馈", fields=[
    {"name": "kind", "label": "类型", "type": "select", "options": [("bug", "问题"), ("idea", "建议")]},
    {"name": "content", "label": "内容", "type": "textarea", "span": 2, "required": True},
    {"name": "agree", "type": "checkbox", "label": "同意（演示）"},
])

# 弹窗 + 表单（modal 生成标题/关闭按钮；form 管 modal-body/modal-foot；取消→保存）
ui.modal("demo-dialog", "新建", size="sm", title_attrs="data-demo-title",
    form=ui.form("demo", data={"data-demo-form": ""}, body_class="modal-body",
        actions_class="modal-foot", submit_last=True,
        actions=ui.button("取消", variant="secondary", attrs="data-modal-close"),
        submit={"label": "保存", "icon_name": "save"}, fields=[...]))

# 结果页/空状态/表格/图片/分页
ui.result(tone="danger", icon_name="search", title="404 · 页面不存在",
    description=["没有找到页面 ", ui.code(path), "。"], code="H2-7004",
    actions=[ui.button("返回首页", icon_name="home", href="/")])
ui.empty_state("暂无数据", description="空", actions=[ui.button("刷新", href="/")])
ui.table(["项目", "状态"], [["sys", ui.badge("运行中", tone="success")]], empty="暂无数据")
ui.image("/static/images/sample-pattern-1.svg", "示例", caption="图注")
ui.pagination(2, 5, base_url="/list", query={"tab": "all"})   # 链接模式；无 base_url 为 data-page 按钮模式
```

## 2. 加页面 / 加元素

- **加页面**：在 `http/` 新建 `<name>.py`（或 `<name>/index.py`）；写 `PAGE` + `_content` + `handler` 调 `sys/admin/page.render`；保存后下一次请求热生效；菜单/面包屑自动出现。加子菜单：父页 `sub: ["child"]` + 目录 `<name>/child/index.py`（最多 3 级；路由/别名/权限见 [README.md](README.md) `2.2）。
- **加内容块**：优先选已有组件——卡片 `ui.card`、提示 `ui.alert/ui.note`、指标 `ui.stat`、表 `ui.table`、图片 `ui.image/ui.avatar`、分页 `ui.pagination`、结果 `ui.result`、折叠 `ui.disclosure`；不要先写 `<div class=...>`。布局用 `stack/row/grid`，按钮用 `actions` 槽。
- **有表单就插槽**：`card(form=ui.form(...))`、`modal(form=ui.form(...))`；没有表单的框继续排下一个。表单加字段只改 `fields` 列表（类型：text/email/tel/password/number/search/url/date/time/color/textarea/select/checkbox/hidden/custom；`attrs` 传 `data-*`/原生属性）。
- **JS 交互**：HTML 里放 `data-*`/id 钩子（用 `attrs`/`id`/`class_name`）；`ui.output` 承载 JS 更新 `textContent` 的 `<pre>`，`ui.log_view` 承载日志/列表容器（可带 `data-empty`），`ui.stack(attrs=...)`/`ui.card(bare=True, attrs=...)` 承载自定义区域；不写内联事件。脚本见 `3.4。
- **要新组件**：属于通用 UI → 加到 `project/sys/admin/ui/<领域>.py` 并在 `__init__.py` 导出 + 测试 + 文档；属于某业务域 → 放该项目域模块（如 `project/example/comm/ui.py`），页面只调用它；**不要把业务组件塞进共享 UI**。
- **404/403/登录**：页面权限由 `page.render` 统一处理；404 用 `http/404.py`（标准骨架；见 [README.md](README.md) `2.3）；不要在前端硬编码权限。

## 3. 样式、CSS 与格式

### 3.1 样式体系与加载顺序

- 共享 CSS 位于 `project/sys/http/static/css/`，由 `sys/admin/head.py` 按顺序加载：
  `tokens.css`（颜色/间距/圆角/阴影/字体变量）→ `base.css`（reset/排版/工具/布局）→ `layout.css`（顶栏/侧栏/壳；桌面侧栏收起/展开、移动端抽屉、未登录全宽）→ `components.css`（按钮/表单/卡片/表格/弹窗/UI 分层组件/图片/代码块等）→ `pages.css`（登录/首页/文件/FRP/角色等页面样式）。
- 项目本地：`http/static/css/project.css` 与 `http/static/css/kline.css` 由 Head 自动附加（存在才加载）；`http/static/js/project.js` 由 Tail 自动附加；其他页面 CSS/JS 用 `ui.stylesheet("/static/css/x.css")` / `ui.script("/static/js/x.js")` 按需引入（参考 files/frp/datamanager/comm）。
- 主题：亮/暗/auto 由 `data-theme` 切换；**只用 token 变量**（如 `var(--surface)`、`var(--text-muted)`、`var(--primary)`、`var(--danger)`、`var(--space-4)`、`var(--radius-lg)`），不要写死颜色/间距。不要用内联 `style=`、`<style>` 或 CDN；资源全部离线。
- 断点：参考 `base.css`/`components.css` 的 `@media (max-width: 900px / 680px / 560px)`；移动端避免横向溢出（表格用 `.table-wrap` 横向滚动、网格折一列、按钮换行）。

### 3.2 新增/修改样式放哪里

| 需求 | 放哪里 | 做法 |
|---|---|---|
| 改共享组件/通用控件外观 | `sys/http/static/css/components.css` | 用 token；`ui-*` 类给分层组件，`.btn/.card/.field` 等给基础控件；同步 `sys/admin/ui` 组件与测试 |
| 改主题/配色/间距/圆角 | `sys/http/static/css/tokens.css` | 改 `:root` / `[data-theme=...]` 变量；检查亮/暗对比度 |
| 新页面专用样式 | 项目 `http/static/css/<page>.css` | 用页面前缀（如 `.reports-`/`.comm-`）；页面用 `ui.stylesheet(...)` 加载；只作用本页 |
| 项目级补充样式 | 项目 `http/static/css/project.css` | Head 自动加载；只放本项目覆盖/补充，不要复制共享组件 |
| 新通用组件 | `sys/admin/ui/<模块>.py` + `components.css` | 组件拥有 DOM/class/默认样式，页面只传内容/槽位；在 `__init__.py` 导出并补 `test_ui_package.py` + `ui/README.md` |
| 业务域组件 | 项目域模块（如 `example/comm/ui.py`） | 基于统一组件组合；不要重复布局/按钮样式 |

**新增样式格式**（与现有 CSS 一致）：分组注释（`/* ... */`）；普通规则一行一条（` .foo { display: flex; gap: 8px; }`）；多用 token，少用魔法数字；避免 `!important`（覆盖用更高特异性或项目 `project.css`）；不要为单个页面改共享 class（用页面前缀）；新增类先查 `components.css` 是否已有；新增颜色/尺寸优先加 token。

示例（新页面样式 + 页面引用）：

```css
/* project/foo/http/static/css/foo.css */
.foo-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-4); }
.foo-note { color: var(--text-muted); font-size: 12.5px; line-height: 1.6; }
@media (max-width: 680px) { .foo-grid { grid-template-columns: minmax(0, 1fr); } }
```

```python
return ui.stack(
    ui.stylesheet("/static/css/foo.css"),
    ui.grid(ui.card(ui.text("A")), ui.card(ui.text("B")), columns=2, class_name="foo-grid"),
)
```

### 3.3 格式约定

- **Python 页面**：模块 docstring（双语 + `Author: Schear.kai` + `Email: Schear.kai@gmail.com`）；import 顶层；行宽 ≤100；`ruff format/check`；`handler` 先校验方法（`H2-7006`），再 `page.render`；页面只做“组装组件 + 传数据”，不写 SQLite/文件/密码逻辑（放项目服务/API）；不写布局 HTML（用统一 UI 时）。
- **表单/组件调用**：使用关键字参数；混合富文本用 list；`fields` 每项一个 dict、按字段顺序；`data-*`/id 契约集中写在 `attrs`/`id`；`modal` 用 `form=` 槽而不是手写 `<dialog>/modal-head`。
- **自写 HTML（不用统一 UI 时）**：语义标签 + 共享 class（`btn`、`card`、`field`、`table`、`alert`、`badge`、`grid-2` 等，参考 `/ui-kit`）；所有动态文本转义；**禁止**内联 `style=`、内联事件（`onclick`/`onload`）、`<style>`、`innerHTML`、`eval/new Function`、`http(s)://` 外链/CDN、`sessionStorage`；页面 JS 外部文件 + `defer`。
- **CSS**：见 `3.2；响应式优先；动画克制；不要全局污染标签选择器（现有 reset/排版除外）。
- **JS**：放 `project/<id>/http/static/js/pages/<page>.js` 或 `static/js/<name>.js`；classic IIFE（无构建/无框架）；`defer` 引入；用 DOM API/`textContent`/事件监听/`data-*` 钩子；错误用 toast（`window.H2UI`/`H2Api` 参考现有页面）；不写跨请求全局状态；不要内联脚本；详细 JS helper/事件见 `example/http/static/js/pages/comm.js`、`kline.js` 与 `sys/http/static/js/pages/{files,frp,datamanager}.js`。
- **图标**：放 `project/sys/http/static/icons/*.svg`（24 网格、1.75 描边、圆角、`currentColor`）；用 `ui.icon("name")` 或 PAGE/button/empty 的 `icon_name`；新增后自动出现在 `/ui-kit#icons`。
- **图片/资源**：共享图放 sys `static/images`；示例/项目图放本地 `http/static/images`；用 `ui.image`/`ui.avatar`（自动 `data-fallback`）；vendor（如 Lightweight Charts/CodeMirror）只按需加载并保留 LICENSE。
- **文档**：`docs/project` 固定 4 份（本文件/README/SYS/EXAMPLE），**不再新增**；业务项目/FRP 等长期说明放 `project/<id>/README.md`；通用 UI API 放 `project/sys/admin/ui/README.md`。

### 3.4 JS 钩子与既有 helper

- 已有共享脚本：`theme.js`（主题）、`api.js`（`H2Api` 请求/错误）、`ui.js`（modal/确认框/toast/密码显隐/表格排序/多选/复制/图片回退/主题事件等，由 `data-*` 驱动）、`app.js`、`editor.js`（CodeMirror 挂载）；页面脚本只处理自己的业务事件。
- 常用 data 钩子：`data-modal-close`（关闭所在 dialog）、`data-theme-select`、`data-password-toggle="#id"`、`data-copy`、`data-fallback`（图片失败）、`data-file-input` 等；弹窗/表单/分页的契约见对应页面 JS 与 [ui/README.md](../../project/sys/admin/ui/README.md)。
- 文本/接口数据用 `textContent` 或 DOM API 写入；不要用 `innerHTML`；主题变化监听 `document.addEventListener("h2:theme-change", ...)`；通过 `window.H2Api` 发请求并显示错误（参考 `account.js`、`files.js`、`comm.js`）。

## 4. 复用 sys / 新项目（摘要）

- 新项目标准骨架 = `http/{404,login,logout,account,index}.py` + `api/`、`static/`；**不要写/复制 head、tail、menu、面包屑、主题、图标、登录实现**；用 `sys/admin/page.render` 自动获得共享壳与菜单；菜单由 `http/**` + `PAGE` 自动生成。完整创建步骤/入口/服务器/handler 见 [README.md](README.md)。
- 登录/账户：本地页（`local_auth=true`，参考 `example`）或委托 sys；404 可转交 `sys/http/404`（参考 `example/http/404.py`）；`sys`/`example` 均有标准 5 文件 + 2 目录。
- 自定义 UI 也不强制统一库：但复用共享 token/基础 class（`btn/card/field/table/alert`）与 `/ui-kit` 示例，遵守 `3.3 的格式与离线/转义/无内联约定；如果项目页面想用统一 UI，直接 `ctx.module.load_module("sys/admin/ui")`，无需安装依赖。

## 5. 验证清单

- 页面：未登录 302、无权 403（H2-7108）、有权 200 且菜单/面包屑正确；`/index` 别名不绕过；未知页共享壳 404（H2-7004）；`/api/unknown` JSON 404。
- UI：亮/暗主题、移动端无横向溢出；表单校验/错误行/提交正常；弹窗打开/关闭/Esc/点遮罩；按钮/表格/分页为空状态正常。
- 静态：无内联 `style=`/事件/`<style>`/`innerHTML`/CDN；资源 200；`ruff check` + `ruff format --check` + 相关 pytest 通过；`http/**` 改动热生效、入口/config 改动 `init.py reload <id>` 生效。
- 文档：改行为/契约/API 时只更新现有 4 份 `docs/project` 文档或项目 README，不新增文档。
