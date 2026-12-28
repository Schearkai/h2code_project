"""
# 页面头与顶栏 / Page head and topbar

输出文档头（meta/CSS/主题 boot/favicon）、<body> 与 app-shell 开场，随后输出顶栏（面包屑、
主题选择、用户/账户/退出或登录入口；品牌在登录后的桌面端由 menu 输出在侧栏品牌行，未登录页与
移动端顶栏保留品牌）。随后由 admin/menu 输出侧栏（品牌 + 收起按钮、导航）与 <main>；CSS grid
把侧栏放在左列（全高）、顶栏放在右列上方、main 在顶栏下方。公共资源走 frame.sys_base；sys 同源
相对，其他项目使用 sys 公共地址；支持本地 http/static/css/project.css。所有动态文本转义，无内联
脚本/样式。
Emits the document head (meta/CSS/theme boot/favicon), <body> and opens the app shell, then emits
the topbar (breadcrumbs, theme select, account/logout or login; the brand is emitted by admin/menu
inside the sidebar on signed-in desktop, while guest pages and mobile keep it in the topbar). The
sidebar (brand + collapse control, navigation) and <main> are emitted by admin/menu; CSS grid
places the full-height sidebar on the left, the topbar top-right and main below it. Shared assets
use frame.sys_base (relative for sys, sys base URL for other projects); local
http/static/css/project.css is optional. All dynamic text is escaped; no inline scripts/styles.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


def _breadcrumbs(ui: Any, trail: tuple[Any, ...], home: str) -> str:
    """# 渲染面包屑（内部）。Render breadcrumbs (internal)."""
    if not trail:
        return ""
    if len(trail) == 1 and trail[0].key == "/":
        return f'<span class="crumb-current" aria-current="page">{ui.esc(trail[0].name)}</span>'
    parts: list[str] = [f'<a class="crumb" href="{ui.esc(home)}">首页</a>']
    for index, item in enumerate(trail):
        if item.key == "/" and index == 0:
            continue
        if index == len(trail) - 1:
            parts.append(
                f'<span class="crumb-current" aria-current="page">{ui.esc(item.name)}</span>'
            )
        else:
            parts.append(f'<a class="crumb" href="{ui.esc(item.key)}">{ui.esc(item.name)}</a>')
    return '<span class="crumb-sep" aria-hidden="true">/</span>'.join(parts)


def brand_target(
    ctx: Any,
    request: Any,
    *,
    user: Any,
    role: Any,
    home: str,
    login: str,
    scan: Any,
    pages_mod: Any,
    access: Any,
) -> str:
    """# 计算品牌链接（按角色落地页；未登录去登录）。Brand link target for topbar/sidebar brand."""
    if not user:
        return login
    if role and home == "/" and not pages_mod.can_access_path(ctx, "/", role, scan_result=scan):
        landing = access.landing_path(ctx, request, role)
        if landing and pages_mod.can_access_path(ctx, landing, role, scan_result=scan):
            return landing
        return "/"
    return home


def render(ctx: Any, request: Any, page: Any = None) -> str:
    """
    # 渲染页面头与顶栏 / Render page head and topbar

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    page (Any): # 可选的 PAGE dict/PageInfo 提示。Optional PAGE/PageInfo hint.

    ## Returns
    ```
    str: # 文档头 + 顶栏 + app-shell 开场 HTML。Head, topbar and opening shell HTML.
    ```
    """
    pages_mod = ctx.module.load_module("sys/admin/pages")
    frame = ctx.module.load_module("sys/admin/frame")
    access = ctx.module.load_module("sys/admin/access")
    ui = ctx.module.load_module("sys/admin/ui")
    scan = pages_mod.scan(ctx, warn=False)
    info = pages_mod.resolve(ctx, request.path, page, warn=False)
    trail = scan.trails.get(info.key, (info,))
    state = access.page_state(ctx, request)
    profile = state.get("profile") or {}
    user = state.get("user")
    role = profile.get("role")
    role_label = pages_mod.ROLE_LABELS.get(str(role), "用户")
    base = frame.sys_base(ctx, request)
    brand = frame.title(ctx)
    title = f"{info.name} · {brand}"

    def asset(path: str) -> str:
        return base + path if base else path

    home = frame.home_url(ctx, request)
    account = frame.account_url(ctx, request)
    logout = frame.logout_url(ctx, request)
    login = frame.login_url(ctx, request)
    brand_href = brand_target(
        ctx,
        request,
        user=user,
        role=role,
        home=home,
        login=login,
        scan=scan,
        pages_mod=pages_mod,
        access=access,
    )
    css = [
        asset("/static/css/tokens.css"),
        asset("/static/css/base.css"),
        asset("/static/css/layout.css"),
        asset("/static/css/components.css"),
        asset("/static/css/pages.css"),
    ]
    links = "".join(f'<link rel="stylesheet" href="{ui.esc(href)}">' for href in css)
    for local_css in ("css/project.css", "css/kline.css"):
        if frame.local_asset(ctx, local_css):
            links += f'<link rel="stylesheet" href="/static/{local_css}">'
    favicon = asset("/static/icons/favicon.svg")
    theme_options = (
        '<option value="auto">跟随系统</option>'
        '<option value="light">亮色</option>'
        '<option value="dark">暗色</option>'
    )
    if user:
        if frame.local_auth(ctx):
            account_visible = bool(
                role and pages_mod.can_access_path(ctx, "/account", role, scan_result=scan)
            )
        else:
            account_visible = role in {"system", "admin"}
        account_action = (
            f'<a class="btn btn-ghost btn-sm topbar-action" href="{ui.esc(account)}" '
            f'title="账户" aria-label="账户">{ui.icon("user")}'
            f'<span class="topbar-action-label">账户</span></a>'
            if account_visible
            else ""
        )
        actions = (
            f'<span class="topbar-user">{ui.icon("user")}<span>{ui.esc(user)}</span>'
            f'<span class="topbar-role">{ui.esc(role_label)}</span></span>'
            + account_action
            + f'<form class="logout-form" method="post" action="{ui.esc(logout)}">'
            f'<button type="submit" class="btn btn-ghost btn-sm topbar-action" '
            f'title="退出" aria-label="退出">{ui.icon("logout")}'
            f'<span class="topbar-action-label">退出</span></button></form>'
        )
    else:
        login_link = (
            f'<a class="btn btn-primary btn-sm topbar-action" href="{ui.esc(login)}" '
            f'title="登录" aria-label="登录">{ui.icon("login")}'
            f'<span class="topbar-action-label">登录</span></a>'
        )
        actions = "" if info.key == "/login" else login_link
    crumbs = _breadcrumbs(ui, trail, home) if user else ""
    body_class = ' class="is-guest"' if not user else ""
    toggle = (
        f'      <button class="btn btn-ghost btn-icon btn-sm sidebar-toggle" type="button" '
        f'data-sidebar-toggle aria-label="切换导航">{ui.icon("menu")}</button>\n'
        if user
        else ""
    )
    expand = (
        f'      <button class="btn btn-ghost btn-icon btn-sm sidebar-expand" type="button" '
        f'data-sidebar-expand aria-controls="sidebar" aria-expanded="false" '
        f'aria-label="展开侧边栏" title="展开侧边栏">{ui.icon("chevron-right")}</button>\n'
        if user
        else ""
    )
    crumb_nav = (
        f'      <nav class="breadcrumbs" aria-label="面包屑">{crumbs}</nav>\n' if user else ""
    )
    brand_label = "首页" if user else "登录"
    current_json = ui.esc(ui.esc(info.key))
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN" data-theme="auto" data-theme-mode="auto">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="color-scheme" content="light dark">\n'
        f"  <title>{ui.esc(title)}</title>\n"
        f'  <link rel="icon" href="{ui.esc(favicon)}" type="image/svg+xml">\n'
        f'  <script src="{ui.esc(asset("/static/js/theme.js"))}"></script>\n'
        f'  <script src="{ui.esc(asset("/static/js/sidebar.js"))}"></script>\n'
        f"  {links}\n"
        "</head>\n"
        f'<body{body_class} data-page="{current_json}" '
        f'data-project="{ui.esc(frame.project_id(ctx))}" '
        f'data-shared-base="{ui.esc(base)}">\n'
        '  <a class="skip-link" href="#main">跳到主要内容</a>\n'
        '  <div class="app-shell">\n'
        '    <header class="topbar" role="banner">\n'
        '      <div class="topbar-left">\n'
        f"{toggle}"
        f"{expand}"
        f'      <a class="brand" href="{ui.esc(brand_href)}" '
        f'aria-label="{ui.esc(brand)} {brand_label}">'
        '<span class="brand-mark" aria-hidden="true">H2</span>'
        f'<span class="brand-name">{ui.esc(brand)}</span></a>\n'
        f"{crumb_nav}"
        "      </div>\n"
        '      <div class="topbar-actions">\n'
        '      <label class="theme-picker">'
        f'{ui.icon("auto")}<span class="sr-only">主题</span>'
        f'<select class="theme-select" data-theme-select aria-label="主题">{theme_options}</select>'
        "</label>\n"
        f"      {actions}\n"
        "      </div>\n"
        "    </header>\n"
    )
