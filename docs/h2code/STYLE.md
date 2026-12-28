# 格式规范 / Style and Format Requirements

范围：`h2code/`、`init.py`、`project/` 的源码/docstring/文档/错误码/测试与提交规范。**这是 h2code 的严格格式要求**；新代码与新文档必须遵守，历史迁移文档（SYS/ERROR_CODES）在修改时逐步对齐。

## 1. 文件与目录规则

- `init.py` 只做薄入口（调用 `h2code.runtime.cli.main`，成功退出不抛 `SystemExit`）；启动/监控/CLI 业务放 `h2code/runtime/cli.py`（`runtime` 包根只放包说明，避免与 `process.manager → runtime.config` 成环）。
- 不新增顶层 `h2code/config.py`、`h2code/context.py`；配置与上下文属于 `h2code/runtime/`。
- 框架职责只放 `h2code/{runtime,data,error,kai,module,process,server,thread}/`；具体项目应用只放 `project/<id>/`，不反向修改核心。
- 没有根 `config.json` / `ctx.root_config`；5888 只保留给 `sys`。
- 日志与错误归 `data/`；SQLite-only；无旧 API/旧格式兼容；不写降级/回滚逻辑。
- 每个 Python 文件（`h2code/`、`init.py`、`project/`）必须有 Author/Email 文件头，且任何一行 ≤100 字符；由 `tests/unit/test_docs.py` 自动检查。

## 2. Python 基础风格

- Python **3.14.x（仅 3.14；3.15+ 暂不支持）**；允许 PEP 758（`except A, B:`）、`X | Y` 类型、`from __future__ import annotations`。
- 使用 `from __future__ import annotations`；公共接口写类型标注；内部辅助可简化。
- 数据类优先 `@dataclass(frozen=True, slots=True)` 或 `@dataclass(slots=True)`；配置/声明不可变。
- 行宽 **≤100**；4 空格缩进；双引号；import 分组（标准库 / 第三方 / 本包），交给 ruff 排序。
- 工具：`ruff format`、`ruff check`（开发依赖见 `pyproject.toml`）。可使用虚拟环境/系统中已安装的 `ruff`。
- 不写与现状无关的兼容分支、弃用别名、旧错误码；行为改变直接反映到测试与文档。

### 2.1 导入规则（强制）

- **所有 `import` / `from ... import` 必须位于模块顶部**；禁止在函数、方法、类体、`if`/`try` 运行逻辑内 import（`tests/unit` 同样强制）。
- 平台条件导入可放在文件顶部 `if os.name == "posix": ... else: ...` 块（如锁模块的 `fcntl`/`msvcrt`）；`typing.TYPE_CHECKING` 块同理。
- **跨平台**：业务代码不写死 POSIX-only 行为；进程/信号/锁/路径/权限/文件名使用条件分支或跨平台封装（见 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)）；平台分支需配测试或在文档注明未实跑；新增测试清理进程用 `tests/unit/procutil.py`，不要直接 `os.killpg`/`signal.SIGKILL`。
- 循环依赖必须通过**拆分模块/职责**解决（例：`runtime/__init__.py` 只放包说明，CLI 在 `runtime/cli.py`，使 `process.manager` 可顶层 import `runtime.config`）；不得用函数内 import 规避。
- `tests/unit/test_docs.py::test_source_style` 自动检查：模块 docstring/标题/Author/Email/行宽，以及 `h2code/init.py/project/tests` 中不存在函数/类体内 import。

## 3. 文件头（模块 docstring）模板

**必须**为中文 + 英文；中文在前，英文在后；`Author: Schear.kai` 与 `Email: Schear.kai@gmail.com` 各占一行；随后按需列 `## Variables`/`## Functions`/`## Classes`/`## Examples`（代码围栏）。

```python
"""
# 中文标题 / English title

一到数句中文说明：职责、边界、关键不变量。
One to a few English sentences: responsibility, boundaries, key invariants.
（可选）Constraints / 注意事项。

Author: Schear.kai
Email: Schear.kai@gmail.com

## Classes
```
class Thing: # 中文说明。English description.
```

## Functions
```
def run() -> int: # 中文说明。English description.
```

## Examples
```
from h2code... import ...

# 示例
```
"""
```

- 简单内部模块可省略 `## Functions/Classes/Examples`，但标题、双语说明、Author/Email 必须有。
- 不允许只写中文或只写英文的模块头；不允许无标题的一行文件头（除极少数纯占位脚本，亦须 Author/Email）。

## 4. 类 / 函数 / 方法 docstring 模板

公共 API 必须双语；标题行格式 `# 中文标题 / English title`；按需使用 `## Args`、`## Returns`、`## Raises`、`## Attributes`、`## Examples`；每节内容用 fenced code block（参数一行一个）。

```python
def load(ref: str, *, class_name: str | None = None) -> Any:
    """
    # 加载模块 / Load a module

    中文说明（行为、缓存、优先级、失败语义）。
    English description (behavior, cache, priority, failure semantics).

    ## Args
    ```
    ref (str): # 无扩展名模块 ref。Extensionless module ref.
    class_name (str | None): # 可选类名。Optional class name.
    ```

    ## Returns
    ```
    Any: # 模块、类或实例。Module, class or instance.
    ```

    ## Raises
    ```
    ModuleError: # 找不到/加载失败（H2-3001/3002/3003/3004/3005）。Load errors.
    ```
    """
```

- 内部辅助（嵌套闭包、极小 helper）允许一行双语或省略 docstring：`"""# 内部说明。Internal note."""`；公共/跨模块函数与类必须有 docstring。
- 标题行规范：中文标题与英文标题之间用 **空格 + `/` + 空格**（`# 中文 / English`）；多行 docstring 的标题行必须满足。`test_source_style` 会检查每个源文件的**模块 docstring**存在、标题含 ` / `、含中文、Author/Email、行宽 ≤100，以及无函数/类体内 import。
- 内部函数/方法在说明里标 `（内部）` / `(internal)`。
- 类 docstring 可用 `## Attributes` 列出关键属性；不可变声明（如 `HttpServer`）写明“仅声明，不含 ctx/IO”。
- 模块/类/函数的 docstring 必须与实际行为同步；改行为必须改 docstring。

## 5. 注释

- 关键不变量、跨进程约束、平台差异、安全/生命周期原因用中文 + 英文注释；普通自解释代码不强求双语。
- 不写“历史兼容/旧版如何”式长注释（历史放 git 提交历史）。
- 不写空泛 TODO；遗留项放 [LIMITATIONS.md](LIMITATIONS.md) 或任务记录。

## 6. 错误码与错误信息

- 新错误码必须同时：在 `h2code/error/codes.py` 注册（唯一英文短句 + 中文说明）、在 [ERROR_CODES.md](ERROR_CODES.md) 增加表行、由 `tests/unit/test_docs.py` 对比通过；H2-1001 保留、当前无生产者。
- API/HTTP 错误响应统一 `{"ok": false, "code": "H2-xxxx", "message": "English short text"}`；HTTP 状态由 `server/model.py` 映射。
- 项目日志/错误：`ctx.log.warning/error/critical` 返回 info；默认写 `sys/log`；敏感 context 脱敏。
- 不允许在核心或项目里私造非 H2 错误码（第三方/OS 异常在边界归一化）。

## 7. 文档格式（docs/h2code 与 docs/project）

- 新文档 H1：`# 中文标题 / English title`；开头写“范围：…”（以及必要时的受众），再进入正文。
- 中文为主、技术标识保留英文；命令/代码/API 用 fenced code block；文件名与路径用相对链接。
- 文档必须与代码同步：改 runtime/data/server/config 行为时同步对应文档；改错误码时同步表；新增/删除文件时更新 README、ARCHITECTURE 与测试路径。
- **docs/project 固定 4 份文档（README/SYS/EXAMPLE/UI_GUIDE），不再新增**；新需求改写现有文档；业务项目/FRP 等长期说明放 `project/<id>/README.md`（如 `project/sys/frp/README.md`）；统一 UI API 放 `project/sys/admin/ui/README.md`。
- h2code 板块维护 **行为/内部机制/边界/测试**；project 板块维护 **创建项目/骨架/复用/UI 用法/样式/示例/项目维护**；同一内容优先一处写全，另一处链接。
- 文档中不要留下失效链接；移动文件用 `git mv` 并更新 `tests/unit/test_docs.py` 的路径与所有引用。

## 8. 测试与提交

- 行为改动必须补测试（新功能/修复/边界），并跑全量（系统 Python 3.14.x；先 `python3 install.py --dev`）：
  - `python3 -m pytest tests/unit -q`
  - `ruff format` + `ruff check h2code init.py install.py tests project/example project/sys`
- 文档与格式由 `tests/unit/test_docs.py` 检查：错误码同步、关键文档存在、docs/project 固定 4 份、全部业务页零布局 HTML/组件用法、FRP 文档归位、Author/Email、行宽 ≤100。
- **版本同步（必须）**：修改/修复 h2code 内容时，同一提交必须提升 h2code 版本（`pyproject.toml` `[project].version` + `h2code/__init__.py` `__version__` + [README.md](README.md)「版本与更新记录」；SemVer）——不得只改代码不升版本；纯 docs/tests/project 改动不强制升 h2code，规则与记录表见 [README.md「版本与更新记录」](README.md)，`test_docs` 强制校验。
- 提交信息用 `type(scope): summary`（如 `fix(runtime): ...`、`docs(h2code): ...`）；一次提交聚焦一个主题；提交前工作区干净。
- 不宣称“完成”除非测试与审计通过；已知限制写入 [LIMITATIONS.md](LIMITATIONS.md) 或任务记录。

## 9. 自检命令

```bash
cd <repo>
python3 install.py --dev
python3 -m pytest tests/unit -q
python3 -m pytest tests/unit/test_docs.py -q
ruff check h2code init.py install.py tests project/example project/sys
ruff format --check h2code init.py install.py tests project/example project/sys
```

- `tests/unit/` 测试文件：只需简短模块 docstring + 清晰的 `test_*` 名称；不强制 Author/Email 或双语；但测试必须覆盖行为与边界，避免无断言/依赖外部状态。

`tests/unit/test_docs.py::test_source_style` 会检查：所有 `h2code/init.py/project` 的 .py 有 Author/Email、模块 docstring 标题为 `中文 / English`、含中文且 ≤100 列；所有 `h2code/init.py/project/tests` 的 .py 无函数/类体内 import。新增文件/文档若导致失败，按本文规范修正，不要放宽测试。
