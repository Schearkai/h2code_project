# 项目开发与统一 UI 指南 / Project Development & Unified UI

> **本目录固定只保留 4 份文档，不再新增**：`README.md`（本文件：创建项目、目录规范、复用 sys、入口/handler/ctx）、
> `SYS.md`（sys 后台）、`EXAMPLE.md`（example 示例项目）、`UI_GUIDE.md`（统一 UI 用法、加元素、CSS 与样式规范）。
> - FRP 客户端文档在 [project/sys/frp/README.md](../../project/sys/frp/README.md)（来源/版本/升级/二次开发/限制/测试）。
> - 统一 UI 库完整 API 在 [project/sys/admin/ui/README.md](../../project/sys/admin/ui/README.md)。
> - 核心框架文档在 [docs/h2code/README.md](../h2code/README.md)；核心代码以各文件 docstring 为准。
> - 业务项目自己的长期说明放 `project/<id>/README.md`（如 FRP），**不要再往 `docs/project` 加文件**；本目录文档只在需求变化时改写现有文件。
> - 新项目不要求本目录新增文档；按本文件 + [EXAMPLE.md](EXAMPLE.md) + [UI_GUIDE.md](UI_GUIDE.md) 创建即可。

## 0. 开发流程与开源合规（先写文档，再写代码；必须）

> 作者 / 版权：**Schear.kai <Schear.kai@gmail.com>**；仓库与每个项目采用 **Apache License 2.0**（全文见根 LICENSE 与各项目 LICENSE）；既有源码文件头沿用 Author: Schear.kai / Email: Schear.kai@gmail.com（同一邮箱，地址大小写不敏感；test_docs 校验）。

1. **先写文档，再开发**：新项目/新模块/大功能开工前，先写清目标、边界、接口/数据结构、依赖与验收标准——放 project/<id>/README.md（业务项目长期说明）或按需更新 docs/project 的既有 4 份文档（SYS.md / EXAMPLE.md / UI_GUIDE.md / README.md）；完成后同步文档、测试与验收记录。docs/project 固定 4 份，不新增文件；业务项目自己的说明放 project/<id>/README.md。
2. **每个项目必须有独立的开源文件**（当前官方项目 sys / example 均已具备，tests/unit/test_docs.py 守卫）：
   - project/<id>/LICENSE：Apache License 2.0 全文；
   - project/<id>/NOTICE：版权（Copyright 2026 Schear.kai <Schear.kai@gmail.com>）、Apache-2.0 声明、第三方/上游归属与许可路径；
   - project/<id>/OPEN_SOURCE.md：开源与二次改动声明——原创范围、第三方组件表（GitHub 链接、版本/tag/commit、许可、本仓库位置、是否二次改动、改了哪些文件/原因/日期、许可文件路径）、维护规则；
   - 第三方许可全文放 vendor 目录（随上游分发）与/或 project/<id>/THIRD_PARTY_LICENSES/；模型/素材/用户提供素材单列。
3. **二次改动登记（GitHub 或其他开源项目）**：一旦项目包含其他开源项目的代码、模型、素材或协议实现，立即更新：
   - 项目 OPEN_SOURCE.md（按“修改/衍生”“原样 vendored”“仅协议/思路参考”“运行期依赖/不随仓分发”分类写清，**不得把第三方说成原创**）；
   - 项目 NOTICE、vendor/README（版本、来源 URL、SHA-256、本地改动）与根 NOTICE；
   - 保留上游版权/许可/文件头，不删除/改写；修改上游文件要在文件/README 注明；许可不兼容的代码/素材不得引入；
   - 若改动在内置插件 zip 内：同时更新 zip 内 README/NOTICE/LICENSE、提升 package.json version、用 tools 重打包，并更新 index/registry/测试/文档。
4. **仅参考协议或思路、没有复制代码**：明确写“协议/思路参考，非代码衍生”+ 上游链接/许可（例：project/sys/frp 参考 fatedier/frp Apache-2.0，但为自有纯 Python 实现）。
5. **用户提供素材**（如鲸鱼娘头像）：单独注明来源、用途与授权范围，不默认按项目 Apache-2.0 授权，也不冒称上游开源素材。
6. **新项目验收**：LICENSE / NOTICE / OPEN_SOURCE.md / 项目 README 与 5 文件 + 2 目录同等必查；任何第三方引入都要有对应许可文本与归属；测试中运行 test_docs 开源校验。

### 0.1 依赖管理与 requirements（必须；系统 Python + install.py）

- **不要求 `.venv`**：h2code 使用系统 Python **3.14.x（仅 3.14；3.15+ 暂不支持；`install.py` 会拒绝并提示装 3.14）**，依赖安装到当前解释器；`init.py` 不再自动切换 `.venv`（若自行使用虚拟环境，直接用该环境的 python 运行 `init.py`/`install.py`，项目本身不依赖它）。推荐：POSIX `python3.14 install.py` / Windows `py -3.14 install.py`。
- **依赖文件分层（单一归属，禁止把项目依赖只写根文件）**：

| 文件 | 归属 / 用途 |
|---|---|
| `requirements-core.txt` | h2code 核心框架依赖（与 `pyproject.toml` `[project].dependencies` 对齐）；`install.py` 始终安装 |
| `project/<id>/requirements.txt` | **每个项目自己的第三方 pip 依赖**；没有第三方依赖也必须保留该文件并用注释说明（示例：`project/example/requirements.txt`）。版本锁定（`==`）、平台 marker、非 pip 依赖注释；禁止把别的项目依赖或内部实现写进来 |
| `requirements-tools.txt` | 开发/测试工具（pytest/ruff/debugpy）；不含运行依赖 |
| `requirements.txt` | 根**官方聚合**：`-r requirements-core.txt` + `-r project/example/requirements.txt` + `-r project/sys/requirements.txt`；供全仓/CI/参考，不参与默认项目选择 |
| `requirements-dev.txt` | 官方聚合 + 测试工具：`-r requirements.txt` + `-r requirements-tools.txt` |
| `install.py` | 默认先安装核心 + sys，再扫描 `project/*` 安装其余实际存在项目；显式项目参数只装核心 + 指定项目；`--dev` / `--list` / `--dry-run`；`--sync-root` 重建官方聚合 |

- **项目内如果含有依赖库，一定要更新依赖文件（强制）**：新增/升级/删除第三方 pip 依赖时必须同步：① `project/<id>/requirements.txt`（锁定实跑/测试过的版本、必要时平台 marker）；② 根 `requirements.txt` 只聚合官方项目 `example` / `sys`，其他项目依赖由 `install.py` 扫描 `project/*` 自动安装，不写入根文件（`tests/unit/test_docs.py` 校验官方聚合、项目 requirements 文件与可安装性）；③ 运行期第三方依赖同步登记 `NOTICE` / `OPEN_SOURCE.md` / `THIRD_PARTY_LICENSES/`（不随仓分发也要登记，如 psutil）；④ 相关 README/文档与测试；⑤ 用 `python3 install.py <项目>` 验证可安装。非 pip 依赖写进项目 README 与 requirements 注释，不要伪装成 pip 包。
- **只复制部分项目**：`install.py` 默认只读取当前 `project/` 下**实际存在**的项目 requirements；先处理核心与 sys，再扫描其余项目。可显式 `python3 install.py sys` 安装子集；`--dev` 追加测试工具；`--list` / `--dry-run` 可先看计划。**不要**在缺项目的机器上直接 `pip install -r requirements.txt`（官方聚合会引用不存在的 `example`/`sys` 文件）。
- **新项目（自动生成 + 强制校验）**：`h2code_scaffold` 的 `kind=project` 会生成整套合规文件：`config.json`、入口 `<id>.py`、`http/{404,login,logout,account,index}.py`、`http/api/.gitkeep`、`http/static/.gitkeep`、`LICENSE`（从根 LICENSE 复制）、`NOTICE`、`OPEN_SOURCE.md`、`README.md`、`requirements.txt`（模板）。写完后：① 检查 `project/<id>/requirements.txt`（可为空依赖）；根 `requirements.txt` 不加入非官方项目，`install.py` 会自动扫描安装；② 有第三方时更新 NOTICE/OPEN_SOURCE/THIRD_PARTY_LICENSES 与根 NOTICE；③ 跑 `test_docs`。`tests/unit/test_docs.py` 对每个 `project/<id>/` 泛化强制：LICENSE/NOTICE/OPEN_SOURCE.md/README.md/requirements.txt/config/入口/5 个 http 文件 + api/static 目录齐全、开源文件含作者/许可/GitHub/二次改动声明；官方聚合与官方项目文档另由文档校验守卫。
- **requirements 自动/手动边界**：`install.py` 会自动扫描当前存在的 `project/*/requirements.txt` 并安装；**不会自动改写**项目/根 requirements 内容——新项目由 scaffold 生成模板、依赖由开发者/agent 写入。根 `requirements.txt` 保持官方聚合（核心+example+sys），可用 `--sync-root` 重建；平时的 `install.py` 发现官方聚合缺失只打印警告（`test_docs` 会失败）。
- **安装示例**：`python3 install.py`（核心+sys 优先，再扫描其余项目）、`python3 install.py sys`（子集）、`python3 install.py --dev`（含测试工具）、`py -3.14 install.py`（Windows）；随后 `python3 init.py`。
- **install.py 不注册 h2code 包**：它只安装 requirements 里的第三方依赖，**不执行 `pip install -e .` / `pip install .`**，所以 `pip show h2code` 不会出现、系统 site-packages 不会多一份 h2code。h2code 由仓库源码运行：`init.py`/仓库根在 sys.path；CLI 根目录默认定位仓库根；项目模块由 ModuleLoader 从 `project/` 加载；复制仓库到另一台机器无需注册包，多个副本也不会在同一个系统 Python 里互相覆盖。若确实要在仓库外 `import h2code`（脚本/IDE 全局引用），再手动执行 `python3 -m pip install -e .`（editable 全局注册；多副本、热加载场景自行避免冲突）；正常 h2code/项目/测试运行**不需要**这一步。

现有项目开源文件：[sys/OPEN_SOURCE.md](../../project/sys/OPEN_SOURCE.md) · [example/OPEN_SOURCE.md](../../project/example/OPEN_SOURCE.md) · 根 [NOTICE](../../NOTICE)。

## 1. 核心项目

| 项目 | 入口 | 默认端口 | 定位 | 文档 |
|---|---|---|---|---|
| `sys` | `project/sys/sys.py` | `0.0.0.0:5888` | 系统后台：登录/账户/用户管理、首页、文件管理、DataManager、KAI 加密、FRP 设置、404；同时提供共享壳/账号/静态资源 | [SYS.md](SYS.md) |
| `example` | `project/example/example.py` | `0.0.0.0:50501` + `50502~50506` | 独立示例：UI 组件、表单示例、K 线、三级菜单、通信测试（API/WS/SSE/TCP/UDP/MQTT/IoT）、角色页；复用 sys 壳与账号 | [EXAMPLE.md](EXAMPLE.md) |
| UI 库 | `project/sys/admin/ui/` | — | 分层组件（layout/typography/states/forms/…）+ 声明式表单 + 图片/分页；页面统一调用 | [UI_GUIDE.md](UI_GUIDE.md)、[ui/README.md](../../project/sys/admin/ui/README.md) |
| FRP | `project/sys/frp/` | — | 纯 Python classic V1 **客户端** + `/frp` 页面；仅 system | [project/sys/frp/README.md](../../project/sys/frp/README.md) |

**开源文件**：每个项目还必须有 `LICENSE`（Apache-2.0 全文）、`NOTICE`（版权/第三方归属）、`OPEN_SOURCE.md`（开源与二次改动声明）、`README.md` 与 `requirements.txt`，详见 §0/§0.1 与各项目文件；`sys`/`example` 已具备并由 `tests/unit/test_docs.py` 逐项校验（新项目同样强制）。

**复用原则**：新项目只写 `http/` 页面内容与自己的 `api/static`、数据/服务；**不要复制 sys 的头文件、菜单、尾文件、主题/图标/登录实现**——通过
`sys/admin/page`、`sys/admin/head|menu|tail`、`sys/admin/frame|access` 复用；菜单/面包屑由页面目录 + `PAGE` **自动生成**，无需注册表。
`example` 即标准参考（`settings.ui.local_auth = true` 时登录/退出/账户在本项目，仍复用 sys 壳与账号）。

## 2. 创建新项目：标准骨架（必须）

`project/<id>/` 正式项目**必须**具备 5 个 `http/` 文件 + 2 个目录（`sys` 与 `example` 均满足，测试有守卫），以及开源文件 `LICENSE` / `NOTICE` / `OPEN_SOURCE.md`、项目说明 `README.md` 与 `requirements.txt`（`sys` / `example` 均已具备）。可用 `h2code_scaffold`（`kind=project`）一次生成整套骨架 + 合规模板（`http/api`、`http/static` 以 `.gitkeep` 占位），写完文件后运行 `python3 install.py --dry-run` 确认可扫描安装，并跑 `test_docs`：

```text
project/<id>/
├── LICENSE                     # Apache License 2.0 全文（必须）
├── NOTICE                      # 版权/第三方归属/许可路径（必须；作者 Schear.kai <Schear.kai@gmail.com>）
├── OPEN_SOURCE.md              # 开源与二次改动声明（必须；每次引入/修改第三方必更新）
├── README.md                   # 项目长期说明/开发文档（先写文档再开发）
├── config.json                 # 项目配置（entry/settings；未知字段拒绝）
├── <id>.py                     # 入口类（只声明 servers；可 on_start/on_stop/health）
└── http/                       # 文件路由根（HttpServer(root="http", static="/static/")）
    ├── 404.py                  # ① 未命中页面的共享壳 404（GET/HEAD）
    ├── login.py                # ② 登录页（auth=False；本地登录或委托 sys）
    ├── logout.py               # ③ 清会话并回登录
    ├── account.py              # ④ 账户页（资料/改密；本地或委托 sys）
    ├── index.py                # ⑤ 首页（PAGE + handler）
    ├── api/                    # 必须存在：项目 JSON/SSE API（/api/*；不进菜单）
    ├── static/                 # 必须存在：项目 css/js/images/vendor（/static/*）
    └── <业务页>.py / <dir>/index.py   # 业务页面；目录 + PAGE.sub 自动生成菜单/面包屑
```

- **5 个文件**：`404.py`、`login.py`、`logout.py`、`account.py`、`index.py`；**2 个目录**：`api/`、`static/`。页面模块经 `ctx.module` 按 `.py → .pyc → .kai` 解析；KAI 加密后以同名 `.kai` 继续生效（404 同样适用）。
  正式项目缺一不可（核心不硬校验，测试临时项目可能最小化；交付/验收时按此检查；`sys`/`example` 已被测试守卫）。
- **不要在项目里写 head/menu/tail/面包屑/主题/图标/前端框架**：页面统一调 `sys/admin/page` 的 `render`；头部/侧栏/尾部/资源由 `sys/admin/{head,menu,tail}` 提供，菜单自动扫描本项目的 `http/**`。
- **404**：`http/404.py`（核心按 `HttpServer.root` 经 `ctx.module` 解析 `<root>/404`：`.py → .pyc → .kai`；未命中页面 GET/HEAD 返回 HTTP 404 + 共享壳；`/api/*`、`/static/*` 仍 JSON）。最小写法是转交 `sys/http/404`（用当前项目菜单）；`example` 有自己的共享壳 404 可参考。
- **登录/退出/账户（二选一；账号/会话/改密/用户管理都复用 sys，不要重造）**：
  1. **直接复用 sys 登录/账户页（最省事）**：`settings.ui.local_auth` 保持默认 `false`；项目 `login.py` 把请求 302 到 `frame.login_url(ctx, request, target=...)`（sys 登录页），`account.py` 302 到 `frame.account_url(ctx, request)`（sys 账户页），`logout.py` 转交 `sys/http/logout`（或 302 到 sys `/logout`，它会按当前项目回登录页）；顶部“登录/账户/退出”与未登录拦截会自动走 sys。标准骨架仍保留这 3 个文件（薄入口）。
  2. **本地登录页（像 example）**：`settings.ui.local_auth=true`；复制 `project/example/http/{login,logout,account}.py` 与 `project/example/http/api/{login,logout,state,me}.py`，改文案/默认 `next` 即可；账号/会话仍调 sys 共享服务（同主机 SSO）。需要自定义登录文案/品牌时用这种；`/api/login` 等 API 仅此方式需要自建。
- **API**：`http/api/**` 只返回 JSON/SSE；不进页面菜单；鉴权/角色用 `sys/admin/access` 或 `sys/admin/service`（参考 `project/example/http/api/`）；写接口用 JSON + 同源校验（参考 sys 文件/DataManager/FRP 的 Origin/Sec-Fetch-Site 守卫）。未登录 401 / 无权 403 / 方法错 405；错误码项目级可沿用 H2-7xxx。
- **静态**：`http/static/` 提供 `/static/…`；共享 CSS/JS/图标从 sys 加载。项目级 `static/css/project.css` 与 `static/js/project.js` 由共享 Head/Tail **自动附加**（存在才加载）；页面专有 css/js 用 `ui.stylesheet()`/`ui.script()` 或页面静态路径。
- **统一 UI 可选**：`sys`/`example` 业务页全部使用 [UI_GUIDE.md](UI_GUIDE.md) 的分层组件；新项目可用统一 UI（推荐，直接复用 `sys/admin/ui`），也可以自己写 HTML/CSS/JS（参考 `/ui-kit` 的 class），但**不要**破坏“无内联 style/事件、动态文本转义、离线资源、无 CDN/innerHTML/eval”的约定。统一 UI 与样式写法见 [UI_GUIDE.md](UI_GUIDE.md)。

### 2.1 最小创建步骤

0. **先写文档**：在 `project/<id>/README.md`（或对应 docs/project 文档）写清目标/边界/接口/数据/依赖/验收；确认是否引入第三方开源（若是，先按 §0 准备 LICENSE/NOTICE/OPEN_SOURCE.md 与 vendor 许可，再写代码）。
1. **config.json**：`{"name":"Foo","entry":{"module":"foo","class":"Foo"},"settings":{}}`（`id` 可省略，写了须等于目录名；`enabled` 默认 true）。
2. **入口**：`HttpServer("http", host="127.0.0.1", port=0, root="http", static="/static/")`；端口不能占用 sys 的 5888；`port=0` 由系统分配（`init.py status` 查看）。
3. **页面**：建上述 5 个文件 + `api/`、`static/`；每个页面写 `PAGE` + `_content` + `handler`（参考下文与 [EXAMPLE.md](EXAMPLE.md)）。
4. **登录/账号**：照 `example` 的 `login.py/logout.py/account.py`（`local_auth=true`）或委托 sys；`404.py` 可直接转交 `sys/http/404`。
5. **菜单**：在 `http/` 加页面即可自动出现在侧栏；需要层级就建目录 + 父页 `sub`；不需要改任何菜单文件。
6. **验证**：未登录 302 登录、无权 403、有权 200 且菜单出现；`/api` 未登录 401；未知页为共享壳 404、`/api/unknown` 为 JSON 404；`http/**` 改动下一次请求热生效。
7. **测试**：放 `tests/unit/test_<id>*.py`；项目专属说明放 `project/<id>/README.md`（不要新增 `docs/project` 文档）。
8. **开源文件**：创建/更新 `LICENSE`、`NOTICE`、`OPEN_SOURCE.md`（作者 Schear.kai <Schear.kai@gmail.com>；Apache-2.0）；有第三方/二次改动按 §0 登记并保留上游许可；运行 `tests/unit/test_docs.py`。

### 2.2 页面与菜单约定

```python
# project/foo/http/index.py
from h2code.error import H2Error

PAGE = {
    "name": "工作台", "icon": "dashboard", "order": 0,
    # 缺省四角色可访问；精确匹配，system 不隐含 admin；空/全非法按仅 system
    "roles": ["system", "admin", "developer", "user"],
    # "sub": ["reports"], "menu": False, "order": 10
}


def _content(ctx, request):
    ui = ctx.module.load_module("sys/admin/ui")
    access = ctx.module.load_module("sys/admin/access")
    profile = access.current_profile(ctx, request) or {}
    return ui.stack(
        ui.page_header("工作台", subtitle="只写自己的内容", icon_name="dashboard"),
        ui.card(
            ui.text(["当前用户：", ui.strong(profile.get("username", "—"))]),
            title="概览",
        ),
        gap="lg",
    )


async def handler(ctx, request):
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
```

- **PAGE** 必须是**字面量 dict**（AST 读取、不执行页面代码）：`name/icon/order/roles/menu/sub`；页面扫描 `http/**`，自动生成侧栏、面包屑与 URL 别名。
- **路由**：`http/foo.py` → `/foo`；`http/foo/index.py` → `/foo`；`http/foo/bar.py` → `/foo/bar`；有子菜单的父页必须是 `<dir>/index.py` + `sub`。最多 3 级；`/foo/index` 等别名归一到页面 key 后按同一权限校验。
- **保留前缀**：`api/`、`static/` 不放页面；`login/logout/404` 用 `"menu": False`；账户默认 `order: 900`。
- **鉴权**：`page.render` 统一处理未登录 302（带安全 next）、无权 403（H2-7108）、已登录访问登录页跳转/角色落地；服务端还必须在 API 层校验，不能只靠菜单隐藏。

### 2.3 404 的两种写法

```python
# 推荐：转交 sys 的 404（使用当前项目菜单/角色/账号状态；/api、/static 仍 JSON）
async def handler(ctx, request):
    shared = ctx.module.load_module("sys/http/404")
    return await shared.handler(ctx, request)
```

也可以像 `project/example/http/404.py` 一样自己用 `ui.stack + ui.page_header + ui.result` 画共享壳 404：未登录给“去登录”，已登录给“返回首页/我的账户”，错误码 `H2-7004`；用 `sys/admin/{head,menu,tail}` 包壳并强制 `status=404, cache-control:no-store`。未命中页面的 404 由核心经 `ctx.module` 按 `<root>/404`（`.py/.pyc/.kai`）自动发现；`/api/*`、`/static/*`、非 GET/HEAD 始终 JSON 404。

## 3. ctx 与统一模块调用（硬性规定）

### 3.1 硬性规定：应用内所有模块必须经 `ctx.module` 调用

> **禁止直接 import 应用模块，否则不会热加载。** `project/**` 内的应用模块（页面、API、服务、域组件、UI、鉴权/壳、worker 等）一律通过 `ctx.module` 加载/调用；不要写 `from example.comm.ui import ...`、`from sys.admin.service import AdminService`、`from .helper import ...`（**例外：`sys/admin/ui` 目录包的包内相对导入，见本节下方“UI 目录包会热加载”**）、`import importlib`；要写 `ctx.module.load_module("example/comm/ui")`、`ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)`。
>
> 原因：直接 import 的模块会进入 Python 的 `sys.modules` / 局部引用，`ctx.module` 的指纹热加载不会替换它们——改了文件仍是旧代码；`ctx.module` 按内容指纹缓存，下一次请求/连接重新解析，文件变化即返回新模块/新类/新实例，旧引用保持旧对象。
>
> 允许直接 import：标准库、`typing`/`__future__`、**h2code 框架公共 API**（`from h2code.error import H2Error`、`from h2code.server import Response, IotDevice, HttpServer, ...`）。**不要**直接 import `h2code.module`/`ModuleLoader` 或自己造 loader；不要用 `importlib`/`__import__`/`runpy` 加载应用模块。
>
> **UI 目录包会热加载（不是热加载例外）**：`project/sys/admin/ui/` 是整体加载的目录包——`ctx.module.load_module("sys/admin/ui")` 对包内**全部 `.py`** 计算聚合指纹；任一子模块（`typography.py`/`base.py`/`forms.py`/`layout.py`/`cards.py`/`icons.py`/`__init__.py` 等）变化时，loader 清掉旧包与子模块缓存并重新执行整包，**下一次请求立即生效**（已实测；回归测试见 `tests/unit/test_ui_package.py`）。包内 `from .base import ...` 只是包内部实现，不会把旧代码锁死（**包内相互加载请保持相对导入，不要改成 `ctx.module` 互相加载或包外 import**；整包由 `ctx.module.load_module("sys/admin/ui")` 统一加载/重载）；但**包外**不要 `from ...ui.forms import ...`，只用 `ui.form`/`ui.stack` 等导出名。热加载回归：`tests/unit/test_ui_package.py`（改 typography/base/layout/cards/forms/icons 与新增 SVG 后下一次 load 即生效）。新代码优先拆独立模块 + `ctx.module`；确需包内相对导入时再用目录包。
>
> 入口文件（`sys.py`/`example.py`）由运行时加载，入口内加载应用模块同样走 `ctx.module`（如 `example.py` 的 `example/iot/service`、`sys.py` 的 `sys/frp`）；入口可以直接 import `h2code.server` 的 Server 类。
>
> 页面 handler、API、服务、域组件、UI、线程 target 都遵守；**每次请求/操作时重新用 `ctx.module` 取**，不要把模块/类/函数存成模块级全局或长期对象属性；跨请求状态放 `ctx.data`/`ctx.temp`。
>
> 静态门禁：`tests/unit/test_docs.py` 扫描 `project/**/*.py`，禁止直接 import 应用模块、包外相对 import、`h2code.module` 直引、`importlib`/`__import__`/`runpy`。

```python
# ❌ 错误：直接 import 应用模块；改文件后不会热加载
from example.comm.ui import shell
from sys.admin.service import AdminService
from .helpers import clean_text

# ✅ 正确：经 ctx.module 取；页面/服务/域模块每次按内容指纹加载
ui = ctx.module.load_module("sys/admin/ui")               # 包
comm = ctx.module.load_module("example/comm/ui")          # 域组件
page = ctx.module.load_module("sys/admin/page")           # 页面壳
access = ctx.module.load_module("sys/admin/access")
service = ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)
worker = ctx.module.load_module("myproj/worker")          # 线程 target 也从这里取
```

### 3.2 ctx 能拿到什么

`ctx` 是 `ProjectContext`：入口与 handler 的第一参数是**同一个对象**（同 worker 同进程）；由框架注入，不要自己 new，也不要另起 DataManager/Manager。

| 属性 | 用途（常用调用） |
|---|---|
| `ctx.data` | SQLite 持久数据：`ctx.data.get(["foo","state","count"], 0)`、`ctx.data.set(["foo","state","count"], 1)`、`delete/exists/keys/items/save()`；路径 `[项目, 数据库, 字段...]`，两段=整库；跨项目显式写；别直接 new DataManager。 |
| `ctx.temp` | 共享内存临时数据：`ctx.temp.get(["foo","flag"], False)`、`ctx.temp.set(["foo","flag"], True)`、`delete/exists/keys`；路径 `[项目, 键...]`，跨项目可读；不落盘，runtime 退出即失。 |
| `ctx.log` | 项目日志：`ctx.log.info("started", host=host, port=port)`；`ctx.log.warning("frp start failed", error=exc)`；`error/critical/debug`；context 关键字自动脱敏；warning/error/critical 返回 info；SQLite 默认只落 WARNING+（`--debug` 时含 DEBUG/INFO）。 |
| `ctx.errors` | 异常归一化+写日志+返回 info：`info = ctx.errors.handle(exc, message="...", context={"step": 1})`；不吞后续逻辑；预期业务错误请直接 `raise H2Error(...)`。 |
| `ctx.module` | 模块加载器（**硬性规定，见 §3.1**）：`load_module/load/load_class/unload`；详见 §3.3。 |
| `ctx.thread` | 受管线程：`ctx.thread.run("worker", worker.loop, args=(ctx,), daemon=True)`；`event(name)` 取停止事件；`stop(name)`/`stop_all()`；停止时 `ctx.close` 也会停线程；不要裸 `threading.Thread` 起长期后台任务。 |
| `ctx.iot` | 进程内 IoT hub：`register(IotDevice(...))`、`unregister`、`devices()`、`subscribe(pattern, handler)`、`unsubscribe(id)`、`publish(topic, payload, device_id=...)`、`snapshot()`；MQTT broker 自动桥接设备/消息；重启清空。 |
| `ctx.config` / `ctx.settings` | 项目配置：`ctx.config.id/name/version/description/enabled/entry_*`；`ctx.settings` 是 `config.settings` 的 dict 副本（业务参数如端口/开关由项目自己消费）。 |
| `ctx.paths` | `ctx.paths.root`（运行根）、`ctx.paths.project_dir`（`project/<id>/`）、`ctx.paths.data_dir`（`data/`）；`ctx.root/ctx.project_id` 快捷值。 |
| `ctx.debug` | 是否 debug 模式（`init --debug`/`H2CODE_DEBUG=1`）；仅用于诊断输出/额外检查。 |
| `ctx.servers` / `ctx.server_manager` | 已启动服务器信息/ServerManager（runner 写入）；**只读诊断用**，不要拿它替代入口声明。 |

### 3.3 加载模块：`ctx.module`

| 调用 | 作用 |
|---|---|
| `ctx.module.load_module("sys/admin/ui")` | 返回模块对象（函数/常量/组件）；用于页面、UI、域组件、鉴权/壳等。 |
| `ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)` | 加载类并零参实例化；`singleton=True` 按 ref+文件+指纹+类名缓存实例，文件变后下一次返回新实例；服务常用。 |
| `ctx.module.load("foo/worker", class_name="Worker", init=False)` | 只返回类（不实例化）；也可用 `ctx.module.load_class("foo/worker", class_name="Worker")`。 |
| `ctx.module.unload("foo/service")` | 清该 ref 的模块/类/单例缓存（不调用 on_stop；旧实例由调用方/GC 处理）；一般不用，热加载自动按指纹更新。 |

- ref 是**项目内相对路径、无扩展名**（`sys/admin/page`、`example/iot/service`、`sys/frp/runtime`）；按 `.py → .pyc → .kai` 选第一个存在文件；目录包用 `<dir>/__init__.py`（如 `sys/admin/ui`）。
- 模块/类/单例缓存以内容指纹为键；**文件修改后下一次 `ctx.module` 调用返回新版本**，旧引用保持旧对象——所以不要在模块全局/长生命周期对象里缓存旧模块；旧实例需自行处理（服务用 `singleton=True` 时新请求会拿新实例）。
- 解析/加载/类/执行错误为 `H2-3001~3005`；KAI 为 `H2-8002`；详见 [h2code/MODULE.md](../h2code/MODULE.md)。
- `.kai` 模块的运行时密钥来自 `data["sys","kai","pass"]`（`/kai` 页面设置，至少 4 字符）+ 本机唯一 ID；worker 的 ModuleLoader 注入 `DataKeyProvider`；缺口令/机器 ID/错密钥 H2-8002；`.kai` 仍排在 `.py`/`.pyc` 之后；详见 [h2code/KAI.md](../h2code/KAI.md)。

### 3.4 h2code 常用功能怎么调

**错误**（错误码必须在 ERROR_CODES 中；应用可用 `H2-7xxx` 段）：

```python
from h2code.error import H2Error

raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
# 预期业务错误直接 raise；handler 未捕获异常由 HTTP 运行时统一输出 {ok:false,code,message}
# 需要“记录但不抛出”时：
info = ctx.errors.handle(exc, message="operation failed", context={"step": "save"})
```

**HTTP 响应**（`from h2code.server import Response`；页面可返回 `str` 或 `Response`，API 可返回可 JSON 序列化对象或 `Response`）：

```python
return Response.html(body, status=404, headers={"cache-control": "no-store"})
return Response.json({"ok": True, "items": items}, status=200)
return Response.redirect("/login", status=302)
return Response.error("H2-7006", status=405)       # {ok:false,code,message}
return Response.empty(204)
# 也可直接 Response(status=..., headers=..., body=b"...", media_type="text/plain; charset=utf-8")
```

**数据 / 临时 / 日志**：

```python
ctx.data.set(["foo", "state", "count"], 1)          # project/foo/data/state.sqlite3
count = ctx.data.get(["foo", "state", "count"], 0)
all_rows = ctx.data.get(["foo", "state"])           # 两段 = 整库 dict
ctx.data.save()                                      # 需要时显式落盘

ctx.temp.set(["foo", "flag"], True)                 # 共享 Manager 内存；跨项目可读
flag = ctx.temp.get(["foo", "flag"], False)

ctx.log.info("saved", count=count, project=ctx.project_id)
ctx.log.warning("degraded", error=exc, code="H2-7117")
```

**线程**（`on_start` 启动、`on_stop` 收尾；target 也经 `ctx.module` 取，避免热加载失效）：

```python
def on_start(self):
    worker = self.ctx.module.load_module("myproj/worker")
    self.ctx.thread.run("myproj-worker", worker.loop, args=(self.ctx,), daemon=True)

def on_stop(self):
    self.ctx.thread.stop_all(timeout=2.0)
# worker.loop(ctx) 内用 ctx.thread.event("myproj-worker").is_set() 判断停止；不要裸 threading.Thread
```

**已在运行的线程不会因文件变化自动换 target**；改 `worker.py` 后要停止并重建线程（或重载项目）。

**IoT**：

```python
from h2code.server import IotDevice

ctx.iot.register(IotDevice(id="sensor-1", name="温度", kind="sensor"))
ctx.iot.publish("demo/temp", "23.5", device_id="sensor-1")
sub = ctx.iot.subscribe("demo/#", lambda msg: ctx.log.info("iot", topic=msg.topic))
ctx.iot.unsubscribe(sub)
ctx.iot.unregister("sensor-1")
```

**入口/服务器声明**见 §4；handler 签名/各协议见 §4 与 [h2code/SERVER.md](../h2code/SERVER.md)。其它核心 API：DataManager 细节 [DATA.md](../h2code/DATA.md)、KAI [KAI.md](../h2code/KAI.md)、错误码表 [ERROR_CODES.md](../h2code/ERROR_CODES.md)、模块/热加载 [MODULE.md](../h2code/MODULE.md)、运行/停止 [RUNTIME.md](../h2code/RUNTIME.md)。

### 3.5 热加载对照

| 改动 | 生效方式 |
|---|---|
| `http/**` 页面/API、`admin/**`、域模块、服务、UI 等应用模块 | 已通过 `ctx.module` 加载的，下一次请求/连接按内容指纹重新解析并执行新代码；**直接 import 的旧引用不会更新** |
| UI 目录包 `sys/admin/ui` 任一 `.py` | 包级聚合指纹变化 → 清旧包/子模块后整包重新执行；下一次请求即生效（已实测 + 回归测试；新增 SVG 图标也无需重启） |
| 长生命周期资源（FRP 客户端、IoT 订阅等） | 运行中的线程/已建立订阅不会自动换代码：FRP 服务代码热加载时新实例**继承现有 runner**（status/stop/start 仍生效；改 `frp/runtime.py`/`config.py` 后保存/重载/停止→启动或 `init.py reload sys` 才按新代码重启）；IoT 测试服务重载时新实例替换旧 `ctx.iot` 订阅；详见 [FRP README](../../project/sys/frp/README.md) 与 [EXAMPLE.md](EXAMPLE.md) |
| 入口文件或 `config.json` | watcher 触发项目重载（worker 重启）；失败 → FAILED，不回滚；修复后自动/手动恢复 |
| 状态（内存） | 放 `ctx.data`/`ctx.temp`；模块级可变全局在热加载后可能重置/残留旧引用，不要依赖 |
| 手动 | `python3 init.py reload <id>`（或 `all`，Windows `py -3.14 init.py`）；修改入口/config 后也可用 |

## 4. 入口、服务器与 Handlers

**入口**（参考 [SYS.md](SYS.md) / [EXAMPLE.md](EXAMPLE.md)）：

```python
from h2code.server import ApiServer, HttpServer, MqttServer, TcpServer, UdpServer, WsServer

class Foo:
    def __init__(self, ctx, **kwargs):
        self.ctx = ctx
        self.servers = [
            HttpServer("http", host="127.0.0.1", port=0, root="http", static="/static/"),
            # 可选：ApiServer/ApiServer(cors=True)、WsServer、TcpServer、UdpServer、StcpServer、MqttServer
        ]
    def on_start(self): ...   # 可选；同步/async；在服务器启动前
    def on_stop(self): ...    # 可选；停服务器后（≤2s）
    def health(self): ...     # 可选；返回健康 dict
```

- `__init__` 只声明配置/服务器，不做长 IO；服务器由框架在 `on_start` 后启动；启动失败 → 项目 `FAILED`，运行中崩溃退避重启（最多 4 次）。
- `self.servers` 名称唯一；`port=0` 优先；**5888 只给 sys**；证书/静态/业务文件用项目内相对路径。
- 完整协议字段/生命周期/端口/停止语义见 [h2code/SERVER.md](../h2code/SERVER.md) 与 [h2code/RUNTIME.md](../h2code/RUNTIME.md)。

| Server | 根目录 | handler 签名（首参 `ctx`；均支持同步或 async） | 返回/约定 |
|---|---|---|---|
| `HttpServer` | `root="http"` | `handler(ctx, request)`（页面/接口）；文件路由 GET/HEAD；SSE 支持 | 返回 `str` / `Response` / `None`；页面方法错 `H2-7006` |
| `ApiServer` | `root="api"` | 同上；仅 JSON/SSE，可 `cors=True` | 返回 JSON 可序列化对象或 `Response`；`/api/*` 404 恒 JSON |
| `WsServer` | `root="ws"` | `handler(ctx, ws)` | 收发 `str`/`bytes`；见 `project/example/comm_ws/` |
| `TcpServer` / `StcpServer` | `root="tcp"` / `"stcp"` | `handler(ctx, reader, writer)` | 读写流；可配 TLS（证书/私钥）；见 `comm_tcp/` |
| `UdpServer` | `root="udp"` | `handler(ctx, data, addr)` | 返回 bytes 作为回包；见 `comm_udp/` |
| `MqttServer` | — | broker（不加载项目 handler） | 项目客户端自行连接；桥接 `ctx.iot`；见 `example/mqtt/` |

**HTTP 页面 handler 契约**：`GET/HEAD` 校验；`PAGE` 模块经 `ctx.module.load_module` 热加载；未捕获异常由运行时统一输出 H2 错误；API 用 `sys/admin/access`（`require_api`/`current_profile`/`page_state`）或 `AdminService`。

**ctx 速查**：`ctx.data`（SQLite 持久库，显式路径 `[项目,库,...]`）、`ctx.temp`（Manager 共享内存）、`ctx.log`/`ctx.errors`、`ctx.module`、`ctx.thread`、`ctx.iot`、`ctx.config/settings/paths`、`ctx.servers`。详见 [h2code/DATA.md](../h2code/DATA.md) 与各模块 docstring。

**热加载**：改 `http/**`/handler 文件 → 下一次请求/连接按内容指纹重载，不重启项目；改入口或 `config.json` → watcher 重载项目（失败 FAILED、不回滚）；手动 `.venv/bin/python init.py reload <id|all>`；handler 内不要持有跨请求可变全局状态（状态放 `ctx.data/temp`）。

## 5. 验收与维护清单

- 配置字段严格；入口只声明 servers；端口不撞 5888；`port=0` 优先；静态/证书相对路径。
- 5 文件 + 2 目录齐全；登录/退出/账户/404 可用；菜单/面包屑自动出现；`PAGE.roles` 精确匹配（含 `/index` 别名防绕过）。
- 未登录页/无权限页/未知页：302 登录 / 壳内 403（H2-7108）/ 共享壳 404（H2-7004）；`/api/*` 未登录 401、无权 403、未知 JSON 404。
- API 服务端鉴权；不把密码/token 明文写入 data/temp；日志 context 自动脱敏但不要依赖。
- UI：优先复用 `sys/admin/ui` 分层组件与表单；样式只用 token/CSS，无内联 style、无内联事件、无 CDN、无 `innerHTML/eval`；新增样式/组件见 [UI_GUIDE.md](UI_GUIDE.md)。
- 测试：`tests/unit/test_<id>*.py`；改核心契约同步 `docs/h2code/` 与错误码；项目说明放 `project/<id>/README.md`，**不新增 `docs/project` 文档**。
- 开源合规：`LICENSE`（Apache-2.0 全文）、`NOTICE`、`OPEN_SOURCE.md` 齐全；第三方/二次改动已按 §0 登记到项目 OPEN_SOURCE/NOTICE、vendor 许可与根 NOTICE；作者/版权为 Schear.kai <Schear.kai@gmail.com>；测试 test_docs 通过。
- 文档先行：新项目/大功能先写文档再实现，完成后同步更新文档与验收记录。
- 常用命令：`python3 init.py` / `python3 init.py status` / `python3 init.py reload <id|all>` / `python3 -m pytest tests/unit -q`（依赖先 `python3 install.py`；Windows 用 `py -3.14`）；调试见 [h2code/DEBUGGING.md](../h2code/DEBUGGING.md)。
