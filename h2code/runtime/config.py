"""
# 项目配置 / Project configuration

读取并校验 project/<id>/config.json：字段/类型/入口模块无扩展名/args/settings；错误 H2-1002；
全新架构不做旧配置兼容。**没有根 config.json**：端口等参数属于项目自身（例如 sys 的
settings.admin.host/port），核心不代管 5888。
Loads and validates project/<id>/config.json: fields/types/extensionless entry module/args/settings;
H2-1002 on error; no legacy config compatibility. There is **no root config.json**: listener ports
and similar parameters belong to each project (e.g. sys settings.admin.host/port); the core does not
own 5888.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ProjectConfig: # 项目配置（project/<id>/config.json）。Project configuration.
```

## Functions
```
def load_project_config(project_dir) -> ProjectConfig:
    # 读取并校验项目配置。Load/validate project config.
def discover_projects(root) -> list[Path]:
    # 扫描 project/*/config.json 目录。Scan project/*/config.json directories.
```

## Examples
```
from pathlib import Path
from h2code.runtime.config import load_project_config

config = load_project_config(Path("/path/to/project/<id>"))
(config.id, config.entry_module, config.entry_class)
```
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from h2code.error import ConfigError

_PROJECT_KEYS = frozenset({"id", "name", "version", "description", "enabled", "entry", "settings"})
_ENTRY_KEYS = frozenset({"module", "class", "args"})
_MODULE_EXTENSIONS = (".py", ".pyc", ".kai")


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    """
    # 项目配置 / Project configuration

    ## Attributes
    ```
    id (str): # 项目 ID（目录名）。Project id (directory name).
    name (str): # 显示名。Display name.
    version (str): # 版本。Version.
    description (str): # 描述。Description.
    enabled (bool): # 是否启用。Whether enabled.
    entry_module (str): # 入口模块（无扩展名、项目内相对）。Entry module (extensionless, project-relative).
    entry_class (str): # 入口类名。Entry class name.
    entry_args (dict[str, Any]): # 入口 kwargs。Entry kwargs.
    settings (dict[str, Any]): # 项目设置（含端口等项目参数）。Project settings (ports etc.).
    ```
    """

    id: str
    name: str
    version: str
    description: str
    enabled: bool
    entry_module: str
    entry_class: str
    entry_args: dict[str, Any]
    settings: dict[str, Any]


def _project_invalid(project_id: str, message: str, **context: object) -> ConfigError:
    """# 构造项目配置错误（内部）。Build a project config error (internal)."""
    return ConfigError("H2-1002", message, context={"project": project_id, **context})


def _valid_entry_module(module: str) -> bool:
    """# 校验无扩展名相对模块引用（内部）。Validate an extensionless relative module ref."""
    if not module or module.startswith("/") or module.lower().endswith(_MODULE_EXTENSIONS):
        return False
    parts = module.split("/")
    return all(
        part and part not in {".", ".."} and "\\" not in part and "\x00" not in part
        for part in parts
    )


def load_project_config(project_dir: str | Path) -> ProjectConfig:
    """
    # 读取项目配置 / Load project configuration

    ## Args
    ```
    project_dir (str | Path): # project/<id>/ 目录。Project directory.
    ```

    ## Returns
    ```
    ProjectConfig: # 校验后的配置。Validated config.
    ```

    ## Raises
    ```
    ConfigError: # 配置缺失/非法（H2-1002）。Missing/invalid config (H2-1002).
    ```
    """
    directory = Path(project_dir).resolve()
    project_id = directory.name
    path = directory / "config.json"
    if not path.is_file():
        raise _project_invalid(project_id, "project config.json not found")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise _project_invalid(project_id, "project config.json is not readable") from exc
    except ValueError as exc:
        raise _project_invalid(project_id, "project config.json is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise _project_invalid(project_id, "project config must be a JSON object")
    unknown = set(raw).difference(_PROJECT_KEYS)
    if unknown:
        raise _project_invalid(
            project_id, "unknown project config fields", fields=",".join(sorted(unknown))
        )
    raw_id = raw.get("id", project_id)
    if not isinstance(raw_id, str) or raw_id != project_id:
        raise _project_invalid(project_id, "project id must match directory name", id=str(raw_id))
    name = raw.get("name", project_id)
    if not isinstance(name, str) or not name.strip():
        raise _project_invalid(project_id, "name must be a non-empty string")
    version = raw.get("version", "0.0.0")
    if not isinstance(version, str) or not version.strip():
        raise _project_invalid(project_id, "version must be a non-empty string")
    description = raw.get("description", "")
    if not isinstance(description, str):
        raise _project_invalid(project_id, "description must be a string")
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise _project_invalid(project_id, "enabled must be a boolean")
    entry = raw.get("entry")
    if not isinstance(entry, dict):
        raise _project_invalid(project_id, "entry must be an object")
    unknown_entry = set(entry).difference(_ENTRY_KEYS)
    if unknown_entry:
        raise _project_invalid(
            project_id, "unknown entry fields", fields=",".join(sorted(unknown_entry))
        )
    module = entry.get("module")
    if not isinstance(module, str) or not _valid_entry_module(module):
        raise _project_invalid(
            project_id, "entry.module must be an extensionless relative module ref"
        )
    entry_class = entry.get("class")
    if not isinstance(entry_class, str) or not entry_class.isidentifier():
        raise _project_invalid(project_id, "entry.class must be a valid identifier")
    entry_args = entry.get("args", {})
    if not isinstance(entry_args, dict):
        raise _project_invalid(project_id, "entry.args must be an object")
    settings = raw.get("settings", {})
    if not isinstance(settings, dict):
        raise _project_invalid(project_id, "settings must be an object")
    return ProjectConfig(
        id=project_id,
        name=name.strip(),
        version=version.strip(),
        description=description,
        enabled=enabled,
        entry_module=module,
        entry_class=entry_class,
        entry_args=dict(entry_args),
        settings=dict(settings),
    )


def discover_projects(root: str | Path) -> list[Path]:
    """
    # 扫描项目目录 / Discover project directories

    返回 root/project/*/config.json 存在的目录（按名称排序；忽略隐藏目录）。
    Returns directories with root/project/*/config.json (sorted; hidden dirs ignored).

    ## Args
    ```
    root (str | Path): # 运行根。Runtime root.
    ```

    ## Returns
    ```
    list[Path]: # 项目目录列表。Project directories.
    ```
    """
    project_root = Path(root).resolve() / "project"
    if not project_root.is_dir():
        return []
    result: list[Path] = []
    for child in project_root.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        if (child / "config.json").is_file():
            result.append(child)
    return sorted(result, key=lambda item: item.name)


__all__: list[str] = ["ProjectConfig", "discover_projects", "load_project_config"]
