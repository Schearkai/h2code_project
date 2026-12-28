"""
# 侧边导航渲染 / Sidebar navigation rendering

根据 pages.scan 的菜单树（当前项目）渲染 1~3 级导航：图标、当前页 aria-current、祖先展开、子菜单
折叠按钮（data-nav-toggle）、桌面端品牌行（品牌并入侧栏，其后为收起按钮 data-sidebar-collapse；
收起为图标栏 + 顶栏 data-sidebar-expand 展开，状态 localStorage 持久化）、移动端抽屉
（data-sidebar-toggle 在顶栏/遮罩；抽屉顶部保留“导航”+关闭按钮）；隐藏页（menu:false）不显示。
输出 <aside>...</aside><main id="main" class="main" tabindex="-1">，与 head/tail 对接；顶栏
（head 输出）位于侧栏右侧（CSS grid areas）。
Renders the current project's 1~3 level menu tree: icons, aria-current, expanded ancestors,
collapsible children (data-nav-toggle), desktop brand row inside the sidebar (brand followed by the
collapse control data-sidebar-collapse; collapsed icon rail + topbar data-sidebar-expand, persisted
in localStorage), mobile drawer (data-sidebar-toggle; mobile head keeps 导航 + close). Hidden pages
are excluded. Emits aside + opening main to pair with head/tail; the topbar emitted by head sits to
the right of the sidebar via CSS grid areas.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


def _render_items(
    ui: Any, items: tuple[Any, ...], current: str, active: set[str], level: int
) -> str:
    """# 递归渲染菜单项（内部）。Render menu items recursively (internal)."""
    chunks: list[str] = []
    for item in items:
        children = item.children if level < 3 else ()
        prefix = item.key.rstrip("/") + "/"
        # 仅真正的父级菜单可标记 has-active；首页 "/" 的 prefix 为空串，不能把任意页面都当作
        # 它的子页（否则收起态首页会被误高亮）。Only parents with children can be has-active;
        # "/" has an empty prefix and must never match every active page.
        child_active = bool(children) and any(
            key != item.key and key.startswith(prefix) for key in active
        )
        is_active = item.key == current
        classes = ["nav-item"]
        if children:
            classes.append("has-children")
        if is_active:
            classes.append("is-active")
        if child_active:
            classes.append("has-active")
        if children and (child_active or is_active):
            classes.append("is-open")
        link_class = "nav-link is-current" if is_active else "nav-link"
        current_attr = ' aria-current="page"' if is_active else ""
        caret = ""
        if children:
            expanded = "true" if "is-open" in classes else "false"
            caret = (
                f'<button class="nav-caret" type="button" data-nav-toggle '
                f'aria-expanded="{expanded}" aria-label="展开或收起子菜单">'
                f"{ui.icon('chevron-down')}</button>"
            )
        children_html = ""
        if children:
            children_html = (
                f'<div class="nav-children">'
                f"{_render_items(ui, children, current, active, level + 1)}</div>"
            )
        chunks.append(
            f'<div class="{" ".join(classes)}"><div class="nav-row">'
            f'<a class="{link_class}" href="{ui.esc(item.key)}"{current_attr} '
            f'title="{ui.esc(item.name)}">'
            f'{ui.icon(item.icon)}<span class="nav-label">{ui.esc(item.name)}</span></a>'
            f"{caret}</div>"
            f"{children_html}</div>"
        )
    return "".join(chunks)


def render(ctx: Any, request: Any, page: Any = None) -> str:
    """
    # 渲染侧栏并打开 main / Render sidebar and open main

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    page (Any): # 可选的 PAGE dict/PageInfo 提示。Optional PAGE/PageInfo hint.

    ## Returns
    ```
    str: # aside + main 开场 HTML。Aside and opening main HTML.
    ```
    """
    pages_mod = ctx.module.load_module("sys/admin/pages")
    frame = ctx.module.load_module("sys/admin/frame")
    access = ctx.module.load_module("sys/admin/access")
    ui = ctx.module.load_module("sys/admin/ui")
    state = access.page_state(ctx, request)
    if state.get("user") is None:
        # 未登录不渲染侧栏/菜单（仅登录页与未登录 404 会走到这里）。
        # Guests get no sidebar/menu (only login and guest 404 reach here).
        return '    <main id="main" class="main" tabindex="-1">\n'
    role = state.get("role")
    scan = pages_mod.scan(ctx, warn=False, role=role)
    info = pages_mod.resolve(ctx, request.path, page, warn=False)
    trail = scan.trails.get(info.key, ())
    active = {item.key for item in trail} if pages_mod.can_access(trail, role) else set()
    nav = _render_items(ui, scan.menu, info.key, active, 1)
    if not nav:
        nav = '<p class="nav-empty">暂无菜单页面</p>'
    brand = frame.title(ctx)
    head = ctx.module.load_module("sys/admin/head")
    brand_href = head.brand_target(
        ctx,
        request,
        user=state.get("user"),
        role=role,
        home=frame.home_url(ctx, request),
        login=frame.login_url(ctx, request),
        scan=scan,
        pages_mod=pages_mod,
        access=access,
    )
    theme_options = (
        '<option value="auto">跟随系统</option>'
        '<option value="light">亮色</option>'
        '<option value="dark">暗色</option>'
    )
    return (
        '    <div class="sidebar-backdrop" data-sidebar-close></div>\n'
        '    <aside id="sidebar" class="sidebar" aria-label="侧边导航">\n'
        '      <div class="sidebar-inner">\n'
        '        <div class="sidebar-brand">\n'
        f'          <a class="brand" href="{ui.esc(brand_href)}" '
        f'aria-label="{ui.esc(brand)} 首页">'
        '<span class="brand-mark" aria-hidden="true">H2</span>'
        f'<span class="brand-name">{ui.esc(brand)}</span></a>\n'
        f'          <button class="icon-btn sidebar-collapse" type="button" data-sidebar-collapse '
        f'aria-controls="sidebar" aria-expanded="true" aria-label="收起侧边栏" '
        f'title="收起侧边栏">{ui.icon("chevron-left")}</button>\n'
        "        </div>\n"
        '        <div class="sidebar-mobile-head">'
        '<span class="sidebar-mobile-title">导航</span>'
        f'<button class="icon-btn sidebar-close" type="button" data-sidebar-close '
        f'aria-label="关闭导航">{ui.icon("close")}</button></div>\n'
        f'        <nav class="nav" aria-label="主导航">{nav}</nav>\n'
        '        <div class="sidebar-foot">\n'
        '          <label class="theme-picker sidebar-theme">'
        f'{ui.icon("auto")}<span class="sr-only">主题</span>'
        f'<select class="theme-select" data-theme-select aria-label="主题">{theme_options}</select>'
        "</label>\n"
        '          <div class="sidebar-foot-meta">'
        f"{ui.icon('shield')}<span>{ui.esc(brand)}</span>"
        '<span class="sidebar-foot-dot" aria-hidden="true">·</span><span>本地离线</span></div>\n'
        "        </div>\n"
        "      </div>\n"
        "    </aside>\n"
        '    <main id="main" class="main" tabindex="-1">\n'
    )
