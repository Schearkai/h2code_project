# H2Code 统一 UI 组件与表单库（project/sys/admin/ui/）

> 目标：把 sys 与 example 页面里重复、手写的表单/组件收敛到一处并按职责拆分模块；页面继续通过
> `ctx.module.load_module("sys/admin/ui")` 拿到 `ui`，统一调用 `ui.form(...)`、`ui.page_header(...)`、
> `ui.image(...)`、`ui.pagination(...)` 等函数生成 HTML，不再自己拼表单/分页格式。
> 当前进度：**表单/分页迁移已完成**（sys/http 与 example/http 所有表单、ui-kit 图片/头像/分页、
> datamanager 日志分页）；**分层布局重构已完成**：sys/example 全部业务页面（404/登录/账户/首页/文件/FRP/
> DataManager/K 线/通信/示例/角色页）均已改为“先选框 → 放内容 → 插表单/按钮”，页面源码零布局 HTML；
> `ui-kit.py` 作为组件目录保留 raw HTML/class 示例（见文末进度）。

## 加载方式

```python
ui = ctx.module.load_module("sys/admin/ui")  # 目录包入口 project/sys/admin/ui/__init__.py
form_html = ui.form("profile", {"email": "a@example.com"}, "grid")
```

- `project/sys/admin/ui/` 是目录包：入口 `__init__.py` 只做汇总导出，具体实现按职责拆到子模块（见下表）；加载器支持包内相对导入（`from .forms import ...`），并按包内全部 `.py` 聚合指纹热重载（任一子模块变化即生效）。页面仍用 `ctx.module.load_module("sys/admin/ui")`，无需改 ref；本说明位于 `project/sys/admin/ui/README.md`。
- 依赖共享 CSS：`project/sys/http/static/css/components.css`（表单/字段/按钮/卡片等）；本次新增
  `.form-inline` 规则。页面无需额外引入 CSS。

## 分层设计：先选框 → 再放内容 → 再插表单/按钮

页面**不写布局 HTML/CSS**：先选“框”（layout），再放“内容”（typography/states），有表单/按钮就放进槽位；
没有表单的框继续排下一个。组件返回 `SafeHtml`（`str` 子类）；内容渲染器转义普通字符串、保留组件输出，
`ui.raw()` 仅用于可信特例；旧叶子 helper 保留兼容。

1. **框（layout）**：`ui.stack(*children, gap=)` 纵向、`ui.row(...)` 横向、`ui.grid(..., columns=2|3|4|auto)` 网格、
   `ui.actions(*buttons, align=)` 操作区、`ui.card(body=None, *, title, subtitle, actions, form, footer)` 卡片框、
   `ui.modal(id, title, *, body, form, actions, title_attrs, title_id, size)` 弹窗框、
   `ui.auth_frame(title, subtitle, *, brand_name, hint, form, footer, scripts)` 登录框、
   `ui.page_body(children)` 自定义壳内容框、`ui.script(src)/ui.scripts(...)` 资源标签。
2. **内容（typography / states）**：`ui.title(level=, size=sm|md|lg|xl, tone=, id=)`、
   `ui.text(value, tag="p", size=xs|sm|md|lg, tone=muted|subtle|danger|..., weight=, mono=)`、
   `ui.strong(...)`、`ui.code(...)`、`ui.link(...)`、`ui.kv([(label, value)])`、`ui.list_items([...])`、
   `ui.prose(*children)`、`ui.divider()`；状态框 `ui.result(tone=, icon_name=, title=, description=, code=, actions=)`、
   `ui.empty_state(...)`。字号/颜色/间距由组件决定，页面只传内容（文本/组件/列表）。
3. **槽位（slots）**：`form=ui.form(...)` 插入 `card`/`modal`；`actions=[ui.button(...), ...]` 插入
   `page_header`/`card`/`result`/`modal`/`actions`；没有表单就不传 `form=`，页面继续排下一个框。
   `ui.form` 的字段/表单配置仍是声明式（见下节）；弹窗表单推荐
   `modal(form=ui.form(..., body_class="modal-body", actions_class="modal-foot", submit_last=True))`，
   由 modal 统一生成标题/关闭按钮，不再写 modal-head。

**404 改法（页面代码只剩结构意图）**：

```python
return ui.stack(
    ui.page_header(
        "页面不存在", subtitle="你访问的地址不存在，或页面已被移动/移除。", icon_name="search"
    ),
    ui.result(
        tone="danger",
        icon_name="search",
        title="404 · 页面不存在",
        description=["没有找到页面 ", ui.code(path), "。请检查地址是否拼写正确，", hint],
        code="H2-7004",
        actions=[ui.button(primary_label, icon_name="home", href=primary), *secondary],
    ),
    gap="lg",
)
```

**账户卡（内容框 + 表单槽 + 按钮槽）**：

```python
ui.card(
    ui.kv([("用户名", ui.text(user, tag="span", mono=True)), ("邮箱", email or "—")]),
    title="我的资料",
    form=ui.form("profile", {"email": email, "phone": phone}, "grid", card=False),
)
ui.modal(
    "fm-entry-dialog",
    "新建",
    title_attrs="data-fm-entry-title",
    form=ui.form(
        "fm-entry", ..., body_class="modal-body", actions_class="modal-foot", submit_last=True
    ),
)
```

### 数据页/控制台/FAQ 常用组合

- **JS 动态区域**：`ui.log_view(attrs="data-comm-log", class_name="comm-log", empty="暂无日志")` 生成可被 JS 填充的容器（`data-empty` 首屏提示）；`ui.output("尚未发送", attrs="data-comm-result")` 生成 `<pre>`（JS 更新 `textContent`）；静态容器/面板用 `ui.stack(..., id=, attrs=, class_name=)` / `ui.card(..., bare=True)`，保留 JS 依赖的 class/id/data-*。
- **说明/链路**：`ui.note("链路：", ui.code("/api/comm/tcp"), " → ...", tone="muted", icon_name=None)`；提示/警告仍用 `ui.alert`。
- **独立控件**：`ui.check("MA", checked=True, id="kl-ind-ma", class_name="kline-check", attrs="data-...")`；表单控件仍用 `ui.form`。
- **隐藏图标模板**：`ui.icon_templates({"close": "close", ...}, prefix="fm-tpl", class_name="fm-templates")`（生成 `<template id="fm-tpl-close">` 供 JS 克隆；不再手写 `<template>` 标签）。
- **FAQ/折叠**：`ui.disclosure(question, ui.text(answer), open=True, class_name="faq-item", body_class="faq-answer prose")`；列表用 `ui.stack(*items, class_name="faq-list")`。
- **数据表**：`ui.table(headers, rows, attrs=..., tbody_attrs="data-frp-proxies")`；表头支持 `(label, attrs)`（如 `data-sort-key`）；空行/操作列仍是受信任组件或文本。
- **资源**：`ui.stylesheet(href)`、`ui.script(src)`、`ui.scripts(...)`；页面直接返回 `ui.stack(..., ui.script(...))`，不写 `<link>/<script>` 标签。

**当前分层进度**：全部业务页面（sys：首页/登录/账户/404/文件管理/FRP/DataManager；example：首页/登录/账户/UI 表单/K 线/通信测试/示例三级菜单/管理页/开发者页）已迁移为分层组件写法，页面源码无布局 HTML（`test_docs` 门禁扫描所有业务页）；`example/http/ui-kit.py` 作为**组件目录**保留 raw HTML/class 示例（其职责就是展示可复制 HTML），不在门禁内。
**验证**：全量 393 项（392 passed + 1 skipped）；临时 runtime 26 页 + 47 个静态资源全部 200、角色矩阵（system/admin/developer/访客）符合预期；files/frp/datamanager/index 用 Playwright 真实浏览器实测树加载/弹窗/新建/重命名/编辑保存/删除/FRP 新增编辑启停/分页排序/单项目重载；comm/kline/showcase 逐页探针 + JS 选择器审计通过。

## 模块划分

| 模块 | 职责 | 统一函数 |
|---|---|---|
| `base.py` | 基础类型/渲染 | `SafeHtml`、`esc`、`raw` |
| `layout.py` | 框与布局 | `stack`、`row`、`grid`、`actions`、`card` 结构、`modal`、`auth_frame`、`page_body`、`output`、`log_view`、`icon_templates`、`disclosure`、`script`、`scripts`、`stylesheet` |
| `typography.py` | 内容与字号 | `title`、`text`、`strong`、`code`、`link`、`kv`、`list_items`、`prose`、`divider` |
| `states.py` | 状态块 | `result`、`empty_state` |
| `icons.py` | 共享 SVG 图标 | `icon`、`icon_names` |
| `buttons.py` | 按钮 | `button` |
| `cards.py` | 卡片与统计 | `card`（可插 `form`/`footer`/`actions`；`bare=True` 去 `.card-body`）、`stat` |
| `feedback.py` | 提示/徽标/错误行 | `alert`、`badge`、`note`、`error_line` |
| `titles.py` | 页面标题与分区 | `page_header`（`actions` 可传按钮列表）、`section` |
| `images.py` | 图片、图注与头像 | `image`、`avatar` |
| `tables.py` | 表格 | `table`（表头可传 `(label, attrs)`；`tbody_attrs` 供 JS 动态行容器） |
| `code.py` | 代码块 | `code_block` |
| `pagination.py` | 分页导航 | `pagination` |
| `forms.py` | 控件与声明式表单 | `check`、`field`、`input`、`textarea`、`select`、`form`、`form_presets` |
| `__init__.py` | 统一出口（页面只 import 它） | 以上全部 + `FORM_PRESETS`/`FORM_STYLES` |

旧 helper 名称与签名保持兼容；页面只需 `ui.xxx(...)`，不需要关心具体模块。

## 声明式表单 `ui.form(...)`

```python
ui.form(
    "profile",  # 表单名称：预设名或自定义 slug（决定默认字段/data 属性/id 前缀）
    {"email": "a@example.com"},  # 默认内容（默认值，可省略）
    "grid",  # 表单形式：stack / grid / inline / auth（可省略，取预设默认）
    title="我的资料",
    subtitle="...",  # 传 title/subtitle 自动包 ui.card；card=False 可强制裸表单
    # 以下均为可选：
    before="",
    after="",  # 表单内字段前/动作区后的受信任 HTML（如 modal-head / 备注）
    body_class="modal-body",  # 字段+错误行包裹层 class（空=不包）
    actions_class="modal-foot",  # 动作区 class（默认 form-actions；空=不包 wrapper）
    submit_last=True,  # 提交按钮排在 actions 之后（弹窗场景：取消→保存）
    fields=[...],  # 自定义字段；给出则忽略预设字段
    overrides={"role": {"options": [...]}},  # 按字段 name 局部覆盖预设字段
    submit={"label": "保存", "icon_name": "save"},  # 或字符串；False/None 不渲染提交按钮
    actions=ui.button("取消", href="/"),  # 追加到 form-actions 的受信任 HTML
    error={"id": "account-error"},  # True（默认）渲染错误行；False 不渲染；dict 可加 id/attrs
    data={"data-next": "/"},  # data-* 属性（与预设合并；自定义表单默认 data-<slug>-form）
    attrs='method="post"',
    class_name="",
    novalidate=True,
    card=None,
    form_id=None,
)
```

### “名称 + 默认内容 + 形式” 一行生成

```python
ui.form("profile", {"email": "admin@example.com"}, "grid")
# -> <section class="card"><h2>我的资料</h2>...<form class="form" data-profile-form novalidate>...
```

### 表单形式（style）

| style | 布局 | 说明 |
|---|---|---|
| `stack` | 单列 | 默认；字段纵向排列 |
| `grid` | 两列 | 字段放 `.form-grid`；字段 `span=2` 跨两列；hidden 不占格 |
| `inline` | 单行 | `.form-inline`（新增 CSS）：字段与按钮一行，窄屏换行 |
| `auth` | 单列 | 登录预设使用；配合 `w-full` 提交按钮 |

### 字段（fields / overrides）

字段是 dict；通用键：`name`、`label`、`type`、`id`、`placeholder`、`hint`、`error`、`required`、
`disabled`、`readonly`、`value`、`attrs`、`class_name`、`span`、`mono`、`toggle`、`for_id`；
包装/数据键：`wrapper_attrs`（.field 上的 data-* 等）、`label_attrs`、`hint_attrs`、`error_attrs`
（供 JS 动态标签/提示/错误行，如 `data-fm-entry-label`）；`bare=True` 不包 `.field`（复选框配合
`check_class="frp-check"` 等）；`type="custom"` 传 `html`（仍包 label/hint）或 `raw=True` 原样输出
（弹窗动态说明/只读 meta 行）。`actions` 可追加按钮、目标/状态 spans；`submit=False` 不渲染提交按钮。

| type | 说明 / 专属键 |
|---|---|
| `text` / `email` / `tel` / `number` / `search` / `url` / `date` / `time` / `color` | 生成 `<input class="input">`；支持 `autocomplete`、`minlength`、`maxlength`、`min`、`max`、`step`、`pattern`、`inputmode` |
| `password` | 默认带显示/隐藏按钮（`toggle=False` 关闭）；密码值不回填 |
| `textarea` | `.input.textarea`；`rows`、`maxlength` |
| `select` | `.input.select`；`options` 支持 `[(value, label)]` 或 `{value: label}`；`placeholder` 生成空值首项；选值取 defaults |
| `checkbox` | `.check` 样式；`text` 覆盖显示文字；默认值 truthy 选中 |
| `hidden` | 不占布局格，直接随表单提交 |
| `custom` | 原样输出 `html`；`raw=True` 不加字段包装 |

### 内置预设（`ui.form_presets()`）

| 预设 | 形式 | 字段 / 数据属性 | 对应页面 |
|---|---|---|---|
| `login` | auth | 用户名/密码（带可见切换）、错误行 `auth-error`、`data-auth-form`+`data-mode=login` | sys/example 登录页 |
| `profile` | grid | email/phone、`data-profile-form`、错误行 | sys/example 账户页 |
| `password` | stack | old/new/confirm（带可见切换）、`data-account-form`、错误行 `account-error` | sys/example 账户页 |
| `user-add` | grid | username/password/role/email/phone、`data-user-add-form`；role 默认 user，options 可 overrides | sys 账户页（system/admin） |
| `user-reset` | stack | 目标用户 select + new_password/confirm、`data-user-password-form` | sys 账户页（system/admin） |

预设的 id/data/name/error 行与现有 `login.js`、`account.js`、`ui.js` 契约一致：`/ui-form` 中
profile/password/user-add 三个表单直接加载 `account.js` 即可真实保存；无需改 JS。

## 图片（`ui.image` / `ui.avatar`）

```python
ui.image(
    "/static/images/sample-pattern-2.svg", "示例图片", class_name="img-rounded", caption="图注"
)
ui.avatar("管", size="lg")  # 文字头像
ui.avatar("S", src="/static/images/sample-pattern-3.svg", alt="头像")  # 图片头像
```

- `image(src, alt, *, caption, class_name, attrs, fallback=True, plain=False)`：复用 `.img` + `data-fallback`；带 `caption` 时包 `.gallery-item` + `.field-hint` 图注；`plain=True` 不加 `.img`（如 `.thumb`）。
- `avatar(label, *, src, alt, size, status, class_name)`：`size="sm"|"lg"`；`status=True` 以 `.avatar-status` 包裹内层 `.avatar`（在线圆点定位），文字/图片头像均可。
- 图片资源放在接入项目的 `http/static/images/`（example 已有示例 SVG）。

## 分页（`ui.pagination`）

```python
ui.pagination(2, 5, base_url="/ui-form", query={"tab": "list"})  # 链接模式：生成 ?tab=list&page=N
ui.pagination(1, 3)  # 按钮模式：data-page="N" 供 JS 驱动
```

- 统一复用 `.pagination/.page-btn` 样式（本次补充 `.pagination-info`、`.page-btn.is-disabled`、`.page-ellipsis`）；支持首页/末页、当前页 `aria-current="page"`、省略号（>7 页）、上一页/下一页、`第 x / y 页` 信息、`show_info=False`、`attrs`。
- JS 驱动的分页（DataManager 日志）与服务端分页共用同一套 `.pagination/.page-btn/.pagination-info` 标记与样式；保留 `data-page`/事件语义，不再维护独立的 `.dm-pager` 视觉。
- 新页面：服务端分页直接用链接模式（`base_url` + `query`）；前端异步分页用按钮模式（`data-page`），并用 `.pagination-info` 展示区间/总数。

## 案例：`/ui-form`（project/example/http/ui-form.py）

- 保留为 API 与渲染结果参考页；同一 API 已用于 sys/example 生产页面（见迁移表）。
- 页面代码只做：`ui = ctx.module.load_module("sys/admin/ui")` + 若干 `ui.form(...)` / `ui.image(...)` / `ui.pagination(...)` 调用 + 代码块展示。
- 展示：`profile`（grid，真实保存）、`password`（stack，真实改密）、`user-add`（grid，仅 system/admin）、
  `feedback`（自定义字段：text/select/textarea/checkbox/hidden + span=2）、`quick-search`（inline 形式）、
  `login`（auth 形式）、`标题/图片/分页`（`page_header` + `image`/`avatar` + `pagination` 链接模式）；每个块左侧附调用代码。
- 打开方式：example 菜单「表单示例」（`/ui-form`）；需 example 登录（四角色可访问；user-add 仅
  system/admin 显示，developer/user 看到权限说明）。

## 现有表单盘点与迁移状态

| 位置 | 表单/分页 | 迁移状态 |
|---|---|---|
| sys/example `login.py` | 登录 | ✅ 已用 `ui.form("login", ..., actions_class="")`；保留 auth 壳/提示/脚本与 login.js 契约 |
| sys/example `account.py` | profile / password | ✅ 已用预设 `profile` / `password`（`card=False` 嵌入原卡片，保留 info/标题） |
| sys `account.py` | user-add / user-reset | ✅ 已用预设 `user-add` / `user-reset`；角色 options/hint 经 `overrides`，空目标提示保留 |
| sys `files.py` | 新建文件/目录 | ✅ `ui.form` 弹窗模式：`before`(modal-head)+`body_class`+`actions_class="modal-foot"`+`submit_last`；动态标签/提示/错误行用 `*_attrs` |
| sys `frp.py` | 代理弹窗 / 服务器表单 | ✅ `ui.form`：hidden/条件字段 wrapper、token 自定义行、`frp-check` bare 复选框、`frp-form` class、错误/提交 data 属性 |
| sys `datamanager.py` | 日志编辑 | ✅ `ui.form` 弹窗模式；meta 只读说明用 `custom/raw`；`data-dm-log-*` 全保留 |
| example `comm/**` | API/WS/SSE/TCP/UDP/MQTT/IoT 测试表单 | ✅ `ui.form` + `fields`/`actions`/`after`/`actions_class="comm-actions"`；保留 `data-comm-*`/`data-mqtt-*`/`data-iot-*` 与 comm.js 契约 |
| example `ui-kit.py` | 组件演示 | ✅ 基础表单/校验/禁用只读用 `ui.form`；图片/头像/分页用 `ui.image`/`ui.avatar`/`ui.pagination`；switch/radio/input-group 等仍作 raw 组件示例 |
| sys `datamanager.py` 日志分页 | `.dm-pager` → 统一分页 | ✅ JS 改为 `nav.pagination` + `.pagination-info` + `.page-btn`（含上一页/下一页/页码/省略号/`aria-current`）；`.dm-pager` 仅保留外层布局 |
| 其他页面 | 无分页 | 新页面统一用 `ui.pagination`；service 返回 `total/offset/limit` |
| 登录/账户/comm/files/frp/datamanager 之外 | — | 其余页面仅用 `page_header`/`card`/`alert`/`button` 等既有 helper；未发现手写 `<form>` |

约定：表单迁移后页面源码中不再出现手写 `<form>`；JS 只依赖 `data-*-form`、`name`/id 与错误/提交 data 属性。分层重构后除 ui-kit 组件目录外，全部业务页页面源码不再出现任何布局 HTML，且由测试门禁扫描。

## 限制 / 注意

- 表单字段是声明式 dict，不接受任意 HTML（需要时用 `type="custom"`/`actions`，由调用方保证可信）。
- `ui.form` 不绑定提交逻辑：提交、错误行填充、成功提示仍由页面 JS（如 `account.js`/`login.js`）负责。
- 预设颜色/圆角/间距沿用现有 tokens/components/pages CSS；`form-inline` 为本次新增。
- 模块间相对导入由**包级指纹整体热重载**（改任意子模块/`base.py`/`__init__.py` 下一次请求生效；已实测 + `test_ui_package.py` 回归）；新增 SVG 图标即时识别（图标目录不做缓存）。旧 `ui.py` 已移入 `ui/__init__.py`，不保留重复入口；`project/demo` 已按用户要求移除，example 是唯一示例项目。

