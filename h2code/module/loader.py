"""
# 模块加载器 / Module loader

无扩展名 ref（如 sys/admin/service）按 .py → .pyc → .kai 顺序取第一个存在的文件；存在即选中，
选中后加载失败直接报错、不降级回退。模块/类/单例缓存以实际选中文件的内容指纹为键；文件变化后
下一次 load 重新执行并返回新版本，旧引用保持旧对象。
Extensionless refs (e.g. sys/admin/service) pick the first existing file in .py -> .pyc -> .kai
order; selection is by existence and a selected file's failure is raised without falling back.
Module/class/singleton caches are keyed by the selected file's content fingerprint; after a
change the next load re-executes and returns a new version while old references keep old objects.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ResolvedModule: # 解析后的模块文件（ref/权限/路径/类型/指纹）。Resolved module file.
class ModuleLoader: # 无扩展名模块加载器。Extensionless module loader.
```

## Examples
```
from pathlib import Path
from h2code.module.loader import ModuleLoader

loader = ModuleLoader(Path("./h2root"))
# loader.load("sys/admin/service", class_name="AdminService", singleton=True)
```
"""

from __future__ import annotations

import hashlib
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from h2code.error import ModuleError
from h2code.kai import KaiSourceLoader, KeyInput, KeyProvider
from h2code.module.fingerprint import Fingerprint, compute, compute_package
from h2code.module.sources import exec_package_source, exec_pyc, exec_source

_EXTENSIONS: tuple[str, ...] = (".py", ".pyc", ".kai")
_KINDS: dict[str, str] = {".py": "py", ".pyc": "pyc", ".kai": "kai"}


@dataclass(frozen=True, slots=True)
class ResolvedModule:
    """
    # 解析后的模块 / Resolved module

    ## Attributes
    ```
    ref (str): # 无扩展名引用。Extensionless ref.
    project (str): # 项目 ID。Project id.
    relative (str): # 项目内相对路径（无扩展名）。Project-relative path without extension.
    path (Path): # 实际选中的文件。Selected file.
    kind (str): # py/pyc/kai。Source kind.
    fingerprint (Fingerprint): # 文件指纹。File fingerprint.
    ```
    """

    ref: str
    project: str
    relative: str
    path: Path
    kind: str
    fingerprint: Fingerprint
    package: bool = False


def _valid_segment(value: str) -> bool:
    """# 校验 ref 路径段（内部）。Validate a ref path segment (internal)."""
    return (
        bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and "\x00" not in value
    )


class ModuleLoader:
    """
    # 无扩展名模块加载器 / Extensionless module loader

    ## Examples
    ```
    from pathlib import Path
    from h2code.module.loader import ModuleLoader

    loader = ModuleLoader(Path("./h2root"))
    loader.class_names
    # 返回: []（尚未加载）
    ```
    """

    def __init__(
        self,
        root: str | Path,
        *,
        kai_key: KeyInput | None = None,
        kai_key_provider: KeyProvider | None = None,
        kai_loader: KaiSourceLoader | None = None,
    ) -> None:
        """
        # 构造模块加载器 / Construct the module loader

        ## Args
        ```
        root (str | Path): # 运行根。Runtime root.
        kai_key (KeyInput | None): # 可选显式 KAI key。Optional explicit KAI key.
        kai_key_provider (KeyProvider | None): # 可选 KAI key 提供者。Optional key provider.
        kai_loader (KaiSourceLoader | None): # 可选 KAI 解密器；None 按 key/provider 创建。
            # Optional KAI source loader; None builds from key/provider.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.root = Path(root).resolve()
        self.project_root = self.root / "project"
        self._kai = kai_loader or KaiSourceLoader(key=kai_key, key_provider=kai_key_provider)
        self._lock = threading.RLock()
        self._instance_lock = threading.Lock()
        self._modules: dict[tuple[str, Path, str], ModuleType] = {}
        self._classes: dict[tuple[str, Path, str, str], type[Any]] = {}
        self._instances: dict[tuple[str, Path, str, str], Any] = {}

    @property
    def class_names(self) -> list[str]:
        """# 已缓存的类名（诊断用）。Cached class names (diagnostics)."""
        with self._lock:
            return sorted({key[3] for key in self._classes})

    def resolve(self, ref: str) -> ResolvedModule:
        """
        # 解析无扩展名引用 / Resolve an extensionless ref

        按 .py → .pyc → .kai 取第一个存在的文件；若同名目录含 __init__.py，则按目录包加载该入口：
        支持包内相对导入，指纹按包内全部 .py 聚合，任一文件变化后清掉旧包/子模块并整包重新执行。
        ref 带扩展名/越界/缺项目段报 H2-3005，文件不存在报 H2-3001。
        Picks the first existing file in .py -> .pyc -> .kai order; when a same-named directory has
        __init__.py, it is loaded as a directory package: relative imports are supported, and the
        package fingerprint covers every .py in the directory; any change re-executes the whole
        package (old package/submodules are purged from sys.modules). Bad refs raise H2-3005;
        missing files H2-3001.

        ## Args
        ```
        ref (str): # <project>/<path> 无扩展名。Extensionless ref.
        ```

        ## Returns
        ```
        ResolvedModule: # 解析结果。Resolution result.
        ```

        ## Raises
        ```
        ModuleError: # 引用非法（H2-3005）或不存在（H2-3001）。Bad/absent ref.
        ```
        """
        if not isinstance(ref, str) or not ref:
            raise ModuleError(
                "H2-3005", "Invalid module reference", context={"reason": "empty ref"}
            )
        lowered = ref.lower()
        for extension in _EXTENSIONS:
            if lowered.endswith(extension):
                raise ModuleError(
                    "H2-3005",
                    "Invalid module reference",
                    context={"ref": ref, "reason": "extension not allowed"},
                )
        parts = ref.split("/")
        if len(parts) < 2 or any(not _valid_segment(part) for part in parts):
            raise ModuleError("H2-3005", "Invalid module reference", context={"ref": ref})
        project = parts[0]
        relative = "/".join(parts[1:])
        base = self.project_root / project
        for part in parts[1:]:
            base = base / part
        for extension in _EXTENSIONS:
            candidate = Path(str(base) + extension)
            if candidate.is_file():
                kind = _KINDS[extension]
                fingerprint = compute(candidate, kind)
                return ResolvedModule(
                    ref=ref,
                    project=project,
                    relative=relative,
                    path=candidate,
                    kind=kind,
                    fingerprint=fingerprint,
                )
        init = base / "__init__.py"
        if base.is_dir() and init.is_file():
            return ResolvedModule(
                ref=ref,
                project=project,
                relative=f"{relative}/__init__",
                path=init,
                kind="py",
                fingerprint=compute_package(base),
                package=True,
            )
        raise ModuleError("H2-3001", "Module not found", context={"ref": ref})

    def _module_name(self, resolved: ResolvedModule) -> str:
        """# 生成独立模块名（内部）。Build a private module name (internal)."""
        safe = f"{resolved.project}_{resolved.relative}".replace("/", "_")
        if resolved.package:
            digest = hashlib.sha1(str(resolved.path).encode("utf-8")).hexdigest()[:10]
            return f"h2code_dynamic_{safe}_pkg_{digest}"
        return f"h2code_dynamic_{safe}"

    def _module_for(self, resolved: ResolvedModule) -> ModuleType:
        """# 读取/缓存模块对象（内部）。Load/cache a module object (internal)."""
        key = (resolved.ref, resolved.path, resolved.fingerprint.sha256)
        with self._lock:
            cached = self._modules.get(key)
            if cached is not None:
                return cached
        module_name = self._module_name(resolved)
        if resolved.package:
            for pending in [
                name
                for name in sys.modules
                if name == module_name or name.startswith(module_name + ".")
            ]:
                sys.modules.pop(pending, None)
        if resolved.kind == "py":
            try:
                source = resolved.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise ModuleError(
                    "H2-3002", "Module load failed", context={"file": resolved.path.name}, cause=exc
                ) from exc
            if resolved.package:
                try:
                    module = exec_package_source(
                        source,
                        path=resolved.path,
                        module_name=module_name,
                        package_dir=resolved.path.parent,
                    )
                except ModuleError:
                    for pending in [
                        name
                        for name in sys.modules
                        if name == module_name or name.startswith(module_name + ".")
                    ]:
                        sys.modules.pop(pending, None)
                    raise
            else:
                module = exec_source(source, path=resolved.path, module_name=module_name)
        elif resolved.kind == "pyc":
            try:
                data = resolved.path.read_bytes()
            except OSError as exc:
                raise ModuleError(
                    "H2-3002", "Module load failed", context={"file": resolved.path.name}, cause=exc
                ) from exc
            module = exec_pyc(data, path=resolved.path, module_name=module_name)
        else:
            source = self._kai.decrypt_source(resolved.path)
            module = exec_source(source, path=resolved.path, module_name=module_name)
        with self._lock:
            self._modules[key] = module
        return module

    def _class_for(self, resolved: ResolvedModule, class_name: str | None) -> type[Any]:
        """# 查找/缓存类对象（内部）。Find/cache a class object (internal)."""
        module = self._module_for(resolved)
        if class_name is not None:
            key = (resolved.ref, resolved.path, resolved.fingerprint.sha256, class_name)
            with self._lock:
                cached = self._classes.get(key)
                if cached is not None:
                    return cached
            cls = getattr(module, class_name, None)
            if not isinstance(cls, type):
                raise ModuleError(
                    "H2-3003",
                    "Module class not found",
                    context={"ref": resolved.ref, "class": class_name},
                )
            with self._lock:
                self._classes[key] = cls
            return cls
        stem = resolved.path.stem
        candidates: list[str] = [stem]
        capitalized = stem[:1].upper() + stem[1:]
        if capitalized not in candidates:
            candidates.append(capitalized)
        for candidate in candidates:
            value = getattr(module, candidate, None)
            if isinstance(value, type):
                key = (resolved.ref, resolved.path, resolved.fingerprint.sha256, candidate)
                with self._lock:
                    self._classes[key] = value
                return value
        raise ModuleError(
            "H2-3003",
            "Module class not found",
            context={"ref": resolved.ref, "candidates": ",".join(candidates)},
        )

    def load(
        self,
        ref: str,
        *,
        class_name: str | None = None,
        singleton: bool = False,
        init: bool = True,
    ) -> Any:
        """
        # 加载模块 / Load a module

        解析文件 → 加载类 → （init=True）零参实例化；singleton=True 按 ref+文件+指纹+类名缓存实例；
        文件变化后指纹变化，下一次 load 返回新模块/新实例；旧引用不变。不自动调用钩子。
        Resolve -> load class -> (init=True) zero-arg instantiate; singleton=True caches the
        instance by ref+file+fingerprint+class; after file changes the next load returns a new
        module/instance while old references stay old. No automatic hooks.

        ## Args
        ```
        ref (str): # 无扩展名引用。Extensionless ref.
        class_name (str | None): # 类名；None 按文件 stem/首字母大写推断。Class name or infer.
        singleton (bool): # 是否缓存单例。Cache singleton when True.
        init (bool): # False 时只返回类。Return class only when False.
        ```

        ## Returns
        ```
        Any: # 实例（init=True）或类（init=False）。Instance or class.
        ```

        ## Raises
        ```
        ModuleError: # 解析/加载/类缺失/执行失败（H2-3001~3005）。Resolution/load/class/exec errors.
        KaiError: # .kai 解密/密钥失败（H2-8002）。.kai decrypt/key failure.
        ```
        """
        resolved = self.resolve(ref)
        cls = self._class_for(resolved, class_name)
        if not init:
            return cls
        instance_key = (resolved.ref, resolved.path, resolved.fingerprint.sha256, cls.__name__)
        if singleton:
            with self._instance_lock:
                cached = self._instances.get(instance_key)
                if cached is not None:
                    return cached
                instance = self._instantiate(cls, ref)
                self._instances[instance_key] = instance
                return instance
        return self._instantiate(cls, ref)

    def _instantiate(self, cls: type[Any], ref: str) -> Any:
        """# 零参实例化（内部）。Zero-arg instantiate (internal)."""
        try:
            return cls()
        except Exception as exc:  # noqa: BLE001 - instantiation boundary
            raise ModuleError(
                "H2-3004",
                "Module execution failed",
                context={"ref": ref, "class": cls.__name__, "error": type(exc).__name__},
                cause=exc,
            ) from exc

    def load_module(self, ref: str) -> ModuleType:
        """
        # 加载模块对象（不取类/不实例化） / Load a module object (no class/instance)

        供文件路由等按 ref 读取模块级 callable；缓存与热加载同样基于内容指纹。
        Used by file routing and similar callers to read module-level callables; cache/hot reload
        follow the same content fingerprint.

        ## Args
        ```
        ref (str): # 无扩展名引用。Extensionless ref.
        ```

        ## Returns
        ```
        ModuleType: # 模块对象。Module object.
        ```

        ## Raises
        ```
        ModuleError: # 解析/加载失败。Resolution/load failure.
        ```
        """
        resolved = self.resolve(ref)
        return self._module_for(resolved)

    def load_class(self, ref: str, *, class_name: str | None = None) -> type[Any]:
        """
        # 只加载类 / Load only the class

        ## Args
        ```
        ref (str): # 无扩展名引用。Extensionless ref.
        class_name (str | None): # 类名或推断。Class name or infer.
        ```

        ## Returns
        ```
        type[Any]: # 模块类。Module class.
        ```
        """
        resolved = self.resolve(ref)
        return self._class_for(resolved, class_name)

    def unload(self, ref: str) -> bool:
        """
        # 卸载引用缓存 / Drop cached entries for a ref

        移除该 ref 的模块/类/单例缓存；不调用 on_stop（旧实例由调用方/gc 处理）。
        Drops module/class/singleton caches for a ref; calls no on_stop (caller/GC owns instances).

        ## Args
        ```
        ref (str): # 无扩展名引用。Extensionless ref.
        ```

        ## Returns
        ```
        bool: # 是否移除过缓存项。Whether anything was removed.
        ```
        """
        removed = False
        with self._lock:
            for key in [key for key in self._modules if key[0] == ref]:
                self._modules.pop(key, None)
                removed = True
            for key in [key for key in self._classes if key[0] == ref]:
                self._classes.pop(key, None)
                removed = True
            for key in [key for key in self._instances if key[0] == ref]:
                self._instances.pop(key, None)
                removed = True
        return removed


__all__: list[str] = ["ModuleLoader", "ResolvedModule"]
