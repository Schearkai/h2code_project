"""
# 页面元数据与菜单树 / Page metadata and menu tree

扫描当前项目的 http/**/*.py：用 AST 读取模块级 PAGE（不执行页面代码），生成页面树、URL 映射与
面包屑；支持 sub 子目录递归（最多 3 级）、menu:false 隐藏、order 排序与图标名；菜单扫描只针对
当前项目（sys 扫描 sys，其他项目扫描自己的 http）。
Scans the current project's http/**/*.py: reads module-level PAGE with AST (never executes page
code), builds the page tree, URL map and breadcrumbs; supports sub directory recursion (max 3
levels), menu:false hiding, order sorting and icon names. Menu scanning is per current project.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

DEFAULT_ORDER = 1000
MAX_DEPTH = 3
SKIP_DIRS = {"api", "static", "__pycache__"}
DEFAULT_ICON = "file"
ROLES: tuple[str, ...] = ("system", "admin", "developer", "user")
ROLE_LABELS: dict[str, str] = {
    "system": "系统管理员",
    "admin": "管理员",
    "developer": "开发者",
    "user": "用户",
}


class PageInfo:
    """
    # 一个页面节点 / One page node

    ## Attributes
    ```
    key (str): # 路由 URL（/、/showcase、/showcase/guide）。Route URL.
    name (str): # 菜单显示名。Menu display name.
    icon (str): # 图标名（可能回退）。Icon name (may be fallback).
    order (int): # 同级排序值。Sibling order value.
    menu (bool): # 是否显示在菜单。Whether shown in the menu.
    roles (tuple[str, ...]): # 可访问角色（默认全部）。Allowed roles (default all).
    rel (str): # 相对 http 的无扩展名路径。Extensionless path relative to http.
    file (str): # 源文件路径。Source file path.
    level (int): # 菜单层级（1..3）。Menu level (1..3).
    children (tuple[PageInfo, ...]): # 子页面。Child pages.
    ```
    """

    __slots__ = (
        "key",
        "name",
        "icon",
        "order",
        "menu",
        "roles",
        "rel",
        "file",
        "level",
        "children",
    )

    def __init__(
        self,
        *,
        key: str,
        name: str,
        icon: str,
        order: int,
        menu: bool,
        roles: tuple[str, ...] = ROLES,
        rel: str,
        file: str,
        level: int,
        children: tuple[PageInfo, ...] = (),
    ) -> None:
        self.key = key
        self.name = name
        self.icon = icon
        self.order = order
        self.menu = menu
        self.roles = roles
        self.rel = rel
        self.file = file
        self.level = level
        self.children = children


class ScanResult:
    """
    # 扫描结果 / Scan result

    ## Attributes
    ```
    roots (tuple[PageInfo, ...]): # 全部根页面（含隐藏页）。All root pages (incl. hidden).
    by_key (dict[str, PageInfo]): # URL → 页面。URL -> page.
    trails (dict[str, tuple[PageInfo, ...]]): # URL → 祖先链。URL -> ancestor trail.
    menu (tuple[PageInfo, ...]): # 过滤后的菜单树。Filtered menu tree.
    ```
    """

    __slots__ = ("roots", "by_key", "trails", "menu")

    def __init__(
        self,
        *,
        roots: tuple[PageInfo, ...],
        by_key: dict[str, PageInfo],
        trails: dict[str, tuple[PageInfo, ...]],
        menu: tuple[PageInfo, ...],
    ) -> None:
        self.roots = roots
        self.by_key = by_key
        self.trails = trails
        self.menu = menu


def normalize_path(path: Any) -> str:
    """# 规范化请求路径为页面 key（去尾斜杠/查询）。Normalize a request path to a page key."""
    value = str(path or "/").split("?", 1)[0].strip()
    if not value.startswith("/"):
        value = "/" + value
    if len(value) > 1:
        value = value.rstrip("/")
    return value or "/"


def _url_key(rel: str) -> str:
    """# 相对 http 的 rel 转为 URL key（index 映射为目录）。Convert rel to URL key."""
    parts = [part for part in rel.split("/") if part]
    if parts and parts[-1] == "index":
        parts = parts[:-1]
    return "/" + "/".join(parts) if parts else "/"


def _read_meta(file: Path, warnings: list[str]) -> dict[str, Any] | None:
    """# 用 AST 读取页面 PAGE；非法/缺失返回 None。Read PAGE by AST; None when absent/invalid."""
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        warnings.append(f"page {file.name}: cannot parse ({type(exc).__name__})")
        return None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == "PAGE" for target in node.targets):
            continue
        try:
            value = ast.literal_eval(node.value)
        except ValueError, SyntaxError:
            warnings.append(f"page {file.name}: PAGE is not a literal dict")
            return None
        if not isinstance(value, dict):
            warnings.append(f"page {file.name}: PAGE must be a dict")
            return None
        return value
    return None


def _parse_roles(raw: Any, label: str, warnings: list[str] | None = None) -> tuple[str, ...]:
    """# 归一化 PAGE.roles（缺省全部；空/非法=仅 system）。Normalize PAGE.roles."""
    if raw is None:
        return ROLES
    if isinstance(raw, str):
        candidates: list[Any] = [raw]
    elif isinstance(raw, (list, tuple)):
        candidates = list(raw)
    else:
        if warnings is not None:
            warnings.append(f"{label}: PAGE.roles must be a list of role names")
        return ("system",)
    if any(not isinstance(item, str) for item in candidates):
        if warnings is not None:
            warnings.append(f"{label}: PAGE.roles must be a list of role names")
        return ("system",)
    normalized = [item.strip().lower() for item in candidates if item.strip()]
    invalid = [item for item in normalized if item not in ROLES]
    if invalid and warnings is not None:
        warnings.append(f"{label}: unknown roles {invalid}")
    roles = tuple(item for item in normalized if item in ROLES)
    return roles or ("system",)


def _canonical_key(key: str, by_key: dict[str, PageInfo]) -> str:
    """# 把路由别名 /index 归一到页面 key（防直接 URL 绕过 roles）。Canonicalize /index aliases."""
    if key in by_key:
        return key
    if key == "/index":
        alias = "/"
    elif key.endswith("/index"):
        alias = key[: -len("/index")]
    else:
        return key
    return alias if alias in by_key else key


def _normalize_meta(raw: dict[str, Any], file: Path, warnings: list[str]) -> dict[str, Any] | None:
    """# 校验并归一化 PAGE 字段。Validate and normalize PAGE fields."""
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        warnings.append(f"page {file.name}: PAGE.name must be a non-empty string")
        return None
    icon = raw.get("icon", DEFAULT_ICON)
    if not isinstance(icon, str) or not icon.strip():
        icon = DEFAULT_ICON
    order = raw.get("order", DEFAULT_ORDER)
    if isinstance(order, bool) or not isinstance(order, (int, float)):
        order = DEFAULT_ORDER
    menu = raw.get("menu", True)
    if not isinstance(menu, bool):
        menu = True
    sub = raw.get("sub", [])
    if sub is None:
        sub = []
    if not isinstance(sub, list) or any(not isinstance(item, str) for item in sub):
        warnings.append(f"page {file.name}: PAGE.sub must be a list of directory names")
        return None
    roles = _parse_roles(raw.get("roles"), f"page {file.name}", warnings)
    return {
        "name": name.strip(),
        "icon": icon.strip().lower(),
        "order": int(order),
        "menu": menu,
        "roles": roles,
        "sub": [item.strip() for item in sub if item.strip()],
    }


def _scan_page(
    http_dir: Path,
    file: Path,
    level: int,
    warnings: list[str],
) -> PageInfo | None:
    """# 扫描单个页面文件并按 sub 递归子目录（内部）。Scan one page file and recurse sub dirs."""
    raw = _read_meta(file, warnings)
    if raw is None:
        return None
    meta = _normalize_meta(raw, file, warnings)
    if meta is None:
        return None
    rel = file.relative_to(http_dir).with_suffix("").as_posix()
    key = _url_key(rel)
    children: list[PageInfo] = []
    if meta["sub"]:
        if level >= MAX_DEPTH:
            warnings.append(f"page {file.name}: sub menu exceeds {MAX_DEPTH} levels")
        else:
            for sub_name in meta["sub"]:
                if not sub_name or sub_name in {".", ".."} or "/" in sub_name or "\\" in sub_name:
                    warnings.append(f"page {file.name}: invalid sub directory {sub_name!r}")
                    continue
                child_dir = (file.parent / sub_name).resolve()
                try:
                    child_dir.relative_to(http_dir.resolve())
                except ValueError:
                    warnings.append(f"page {file.name}: sub directory escapes http root")
                    continue
                if not child_dir.is_dir():
                    warnings.append(f"page {file.name}: sub directory missing {sub_name!r}")
                    continue
                children.extend(_scan_child_dir(http_dir, child_dir, level + 1, warnings))
    return PageInfo(
        key=key,
        name=meta["name"],
        icon=meta["icon"],
        order=meta["order"],
        menu=meta["menu"],
        roles=meta["roles"],
        rel=rel,
        file=str(file),
        level=level,
        children=tuple(sorted(children, key=lambda p: (p.order, p.name, p.rel))),
    )


def _scan_child_dir(
    http_dir: Path, child_dir: Path, level: int, warnings: list[str]
) -> list[PageInfo]:
    """# 读取 sub 目录：优先 index.py，否则读直接页面（内部）。Read a sub dir (index.py first)."""
    index_file = child_dir / "index.py"
    if index_file.is_file():
        page = _scan_page(http_dir, index_file, level, warnings)
        if page is not None:
            return [page]
    pages: list[PageInfo] = []
    try:
        entries = sorted(child_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return []
    for file in entries:
        if not file.is_file() or file.suffix != ".py" or file.name.startswith("_"):
            continue
        if file.name == "__init__.py":
            continue
        page = _scan_page(http_dir, file, level, warnings)
        if page is not None:
            pages.append(page)
    return pages


def _scan_root(http_dir: Path, warnings: list[str]) -> tuple[PageInfo, ...]:
    """# 扫描根页面：http/*.py 与 http/<dir>/index.py（内部）。Scan root pages."""
    pages: list[PageInfo] = []
    try:
        entries = sorted(http_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return ()
    for entry in entries:
        if entry.is_file() and entry.suffix == ".py" and not entry.name.startswith("_"):
            if entry.name == "__init__.py":
                continue
            page = _scan_page(http_dir, entry, 1, warnings)
            if page is not None:
                pages.append(page)
        elif entry.is_dir() and entry.name not in SKIP_DIRS:
            index_file = entry / "index.py"
            if index_file.is_file():
                page = _scan_page(http_dir, index_file, 1, warnings)
                if page is not None:
                    pages.append(page)
    pages.sort(key=lambda p: (p.order, p.name, p.rel))
    return tuple(pages)


def _menu_tree(
    pages: tuple[PageInfo, ...],
    role: str | None = None,
    inherited: tuple[str, ...] = ROLES,
) -> tuple[PageInfo, ...]:
    """# 过滤隐藏页/无权限页并构造菜单树（内部）。Filter hidden/forbidden pages; build menu tree."""
    result: list[PageInfo] = []
    for page in pages:
        if not page.menu:
            continue
        effective = tuple(item for item in page.roles if item in inherited)
        if role is not None and role not in effective:
            continue
        children = _menu_tree(page.children, role, effective)
        result.append(
            PageInfo(
                key=page.key,
                name=page.name,
                icon=page.icon,
                order=page.order,
                menu=page.menu,
                roles=effective,
                rel=page.rel,
                file=page.file,
                level=page.level,
                children=children,
            )
        )
    return tuple(result)


def _index_tree(
    pages: tuple[PageInfo, ...],
    by_key: dict[str, PageInfo],
    trails: dict[str, tuple[PageInfo, ...]],
    trail: tuple[PageInfo, ...] = (),
) -> None:
    """# 建 URL 索引与祖先链（内部）。Build URL index and ancestor trails."""
    for page in pages:
        by_key[page.key] = page
        current_trail = trail + (page,)
        trails[page.key] = current_trail
        _index_tree(page.children, by_key, trails, current_trail)


def scan(ctx: Any, *, warn: bool = True, role: str | None = None) -> ScanResult:
    """
    # 扫描当前项目 http 页面 / Scan current project http pages

    ## Args
    ```
    ctx (Any): # 项目上下文（用 ctx.paths.project_dir 与 ctx.log）。Project context.
    warn (bool): # 是否把问题写 warning 日志。Whether to log warnings.
    role (str | None): # 按角色过滤菜单；None 为不过滤。Role for menu filtering; None = no filter.
    ```

    ## Returns
    ```
    ScanResult: # 页面树/URL 索引/面包屑/菜单树。Page tree, URL index, trails and menu tree.
    ```
    """
    max_depth_warn: list[str] = []
    http_dir = Path(ctx.paths.project_dir) / "http"
    roots = _scan_root(http_dir, max_depth_warn)
    by_key: dict[str, PageInfo] = {}
    trails: dict[str, tuple[PageInfo, ...]] = {}
    _index_tree(roots, by_key, trails)
    menu = _menu_tree(roots, role)
    if warn and max_depth_warn:
        for message in max_depth_warn:
            try:
                ctx.log.warning("ui page scan: " + message)
            except Exception:  # noqa: BLE001 - diagnostics only
                pass
    return ScanResult(roots=roots, by_key=by_key, trails=trails, menu=menu)


def effective_roles(trail: tuple[PageInfo, ...]) -> tuple[str, ...]:
    """# 祖先链的有效角色交集（父级无权则子级也无权）。Effective roles = intersection of trail."""
    roles = set(ROLES)
    for page in trail:
        roles &= set(page.roles)
    return tuple(role for role in ROLES if role in roles)


def can_access(trail: tuple[PageInfo, ...], role: str | None) -> bool:
    """# 当前角色是否可访问该祖先链。Whether role may access the page trail."""
    return bool(role) and role in effective_roles(trail)


def can_access_path(
    ctx: Any, path: Any, role: str | None, *, scan_result: ScanResult | None = None
) -> bool:
    """# 按 URL 判断角色访问权（不存在 false）。Whether role may access a URL (unknown = false)."""
    result = scan_result or scan(ctx, warn=False)
    key = _canonical_key(normalize_path(path), result.by_key)
    info = result.by_key.get(key)
    if info is None:
        return False
    return can_access(result.trails.get(key, (info,)), role)


def first_accessible(ctx: Any, role: str | None, *, scan_result: ScanResult | None = None) -> str:
    """# 当前角色第一个可访问菜单页（登录落地）。First accessible menu page for a role."""
    result = scan_result or scan(ctx, warn=False)
    menu = _menu_tree(result.roots, role)

    def walk(items: tuple[PageInfo, ...]) -> str | None:
        for item in items:
            if item.key != "/login":
                return item.key
            found = walk(item.children)
            if found:
                return found
        return None

    key = walk(menu)
    if key:
        return key
    for candidate in ("/", "/account"):
        if can_access_path(ctx, candidate, role, scan_result=result):
            return candidate
    return ""


def locate(ctx: Any, path: Any, *, warn: bool = True) -> PageInfo | None:
    """# 按请求路径查找页面（/index 别名归一到页面 key）。Find the page for a request path."""
    result = scan(ctx, warn=warn)
    key = _canonical_key(normalize_path(path), result.by_key)
    return result.by_key.get(key)


def fallback_page(path: Any) -> PageInfo:
    """# 无 PAGE 路由的兜底页面信息（标题用路径）。Fallback page info for unannotated routes."""
    key = normalize_path(path)
    name = "首页" if key == "/" else key.strip("/").split("/")[-1]
    return PageInfo(
        key=key,
        name=name,
        icon=DEFAULT_ICON,
        order=DEFAULT_ORDER,
        menu=False,
        rel=key.strip("/"),
        file="",
        level=1,
    )


def resolve(ctx: Any, path: Any, hint: Any = None, *, warn: bool = True) -> PageInfo:
    """# 查找当前页面；找不到时用 hint/PAGE 兜底。Resolve current page or fallback to hint."""
    found = locate(ctx, path, warn=warn)
    if found is not None:
        return found
    key = normalize_path(path)
    if key == "/index":
        key = "/"
    elif key.endswith("/index"):
        key = key[: -len("/index")]
    if isinstance(hint, dict):
        name = hint.get("name")
        icon = hint.get("icon")
        menu = hint.get("menu", True)
        return PageInfo(
            key=key,
            name=str(name).strip()
            if isinstance(name, str) and name.strip()
            else fallback_page(key).name,
            icon=(
                str(icon).strip().lower()
                if isinstance(icon, str) and icon.strip()
                else DEFAULT_ICON
            ),
            order=DEFAULT_ORDER,
            menu=menu if isinstance(menu, bool) else True,
            roles=_parse_roles(hint.get("roles"), f"page hint {key}"),
            rel=key.strip("/"),
            file="",
            level=1,
        )
    return fallback_page(key)
