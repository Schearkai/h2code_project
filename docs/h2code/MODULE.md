# 模块加载与热加载 / Modules and Hot Reload

范围：`h2code/module/` 的 ModuleLoader、ref 解析、指纹缓存、热加载；KAI 见 [KAI.md](KAI.md)；项目 handler 用法见 [docs/project/README.md](../project/README.md)。**应用侧硬性规定**：`project/**` 内所有应用模块（页面/API/服务/域组件/UI/线程 target）必须经 `ctx.module` 加载（`load_module`/`load`/`load_class`），禁止直接 import 应用模块、包外相对 import、`importlib`/`__import__`/`runpy` 或直接 `from h2code.module ...`；目录包内部相对导入仅限整体加载的包（当前 `sys/admin/ui`）。直接 import 会绕过指纹缓存，导致改文件后不热加载；详见 [docs/project/README.md](../project/README.md) §3。

## Ref 规则

- 所有 ref **无扩展名**：`ctx.module.load("sys/admin/service", class_name="AdminService", singleton=True)`；带 `.py/.pyc/.kai` → H2-3005。
- ref 是项目内相对模块路径；`project/example/http/index.py` 对应 `example/http/index`；文件路由前缀为 `<project>/<root>`。
- 解析器（`sources.py`）：对同一 ref 依次看 `.py`、`.pyc`、`.kai` 是否存在（`Path.is_file`）；**选第一个存在的**。三者并存时 `.py` 永远优先；选中文件加载失败直接报错，不降级尝试下一个。
- **目录包**：若同名路径是目录且含 `__init__.py`（如 `project/sys/admin/ui/__init__.py`），ref `sys/admin/ui` 以包上下文加载该入口，支持 `from .forms import ...` 相对导入；指纹按包内全部 `.py` 聚合，任一子模块变化都会重新执行入口并清除 `sys.modules` 旧包缓存（旧引用保持旧对象）；暂不支持 `.pyc`/`.kai` 包入口。
- `.py` 源码执行；`.pyc` 校验当前解释器 magic（不匹配 H2-3002）；`.kai` 需 key/key_provider（缺 key H2-8002），解密后按源码加载；项目 worker 注入 `DataKeyProvider`（sys/kai/pass + 本机 ID，见 [KAI.md](KAI.md)），`.kai` 模块与入口自动解密。

## 缓存与指纹

- 每个 ref 的记录包含实际选中文件的内容指纹（sha256）与缓存对象；下一次调用重新解析文件并比对指纹：
  - 指纹不变 → 返回缓存对象/实例；
  - 指纹变化 → 重新执行模块，替换缓存；旧引用保持旧对象；`singleton=True` 时新实例替换旧实例；
  - `.py` 删除后下一次按存在性落到 `.pyc`/`.kai`。
- 缓存按修改版本增长，不回收（已知限制）；`unload(ref)` 可移除缓存。
- 并发：`singleton=True` 的创建由每 loader 锁串行化 + 双检（测试 `test_singleton_is_singleton_under_concurrency`）。
- 错误码：H2-3001 找不到、H2-3002 加载失败（语法/pyc/.kai 解密后失败等）、H2-3003 类不存在、H2-3004 执行/实例化异常、H2-3005 ref 非法。

## API

```python
loader = ModuleLoader(root)
mod = loader.load_module("demo/abc")  # 返回模块
cls = loader.load_class("demo/abc", class_name="X")  # 返回类
obj = loader.load("demo/abc", class_name="X", singleton=True)
loader.unload("demo/abc")
```

- `load(ref, class_name=None, singleton=False, init=True)`：解析 → 加载类（`class_name=None` 时按文件 stem/首字母大写推断类名）→ `init=True` 零参实例化并返回实例；`init=False` 返回类；`singleton=True` 按 ref+文件+指纹+类名缓存实例；不会自动调用钩子。需要模块对象本身用 `load_module(ref)`。
- 文件路由与热加载：
  - HTTP/API handler 模块**每次请求**经 `ctx.module.load_module(ref)` 解析 → 修改 `http/hello.py` 下一次请求生效；入口/服务器不重启。
  - WS 新连接、TCP/STCP 新连接、UDP 每数据报均按当前指纹加载处理器；MQTT broker 不加载项目 handler（客户端/测试逻辑由项目自己实现）。
  - 入口模块/config 的加载由 worker/runtime 的入口重载负责（见 [RUNTIME.md](RUNTIME.md)），不走文件路由。
- 入口加载由 worker 使用 `ctx.module.load_class` 完成；入口修改由 init watcher 检测并重启 worker。

## 测试

`tests/unit/test_module.py`（优先级/无降级/指纹/缓存/旧引用/并发 singleton/语法与运行错误）、`test_http_server.py`（handler 热加载）、`test_kai.py`（DataKeyProvider/机器绑定/.kai 加载与热加载）、`test_sys_kai.py`（worker 加载 .kai 入口）、`test_reload.py`（入口/config 重载）。

## 限制

- 无旧 ref 兼容/隐式扩展名；缓存不回收（`unload` 可清）；**普通模块**指纹只看自身文件（其依赖的应用模块必须各自经 `ctx.module` 加载；禁止直接 import，否则不会跟随变化）；**目录包**指纹覆盖包内全部 `.py`，任一子模块变化整包重载；热加载失败不保留旧版本（新版本报错即失败，不回滚）。
