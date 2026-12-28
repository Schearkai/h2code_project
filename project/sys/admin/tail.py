"""
# 页面尾与公共脚本 / Page tail and shared scripts

关闭 main/布局、输出 toast 根容器，并加载公共经典脚本（ui.js、app.js）与可选的本地
http/static/js/project.js；页面特有脚本由页面内容以 defer 外部脚本引入，在公共脚本之后执行。
不再输出页脚（页脚品牌/离线说明与顶栏、侧栏重复，按用户反馈移除）。
Closes main/layout, emits the toast root, and loads shared classic scripts (ui.js, app.js) plus the
optional local http/static/js/project.js. Page-specific scripts are included by page content as
deferred external scripts and run after the shared scripts. No page footer is emitted (removed as
redundant with the topbar/sidebar, per user feedback).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any


def render(ctx: Any, request: Any, page: Any = None) -> str:
    """
    # 渲染页尾 / Render page tail

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    request (Any): # 当前请求。Current request.
    page (Any): # 可选的 PAGE dict/PageInfo 提示。Optional PAGE/PageInfo hint.

    ## Returns
    ```
    str: # toast 根 + 脚本 + 关闭文档 HTML。Toast root, scripts and closing HTML.
    ```
    """
    frame = ctx.module.load_module("sys/admin/frame")
    ui = ctx.module.load_module("sys/admin/ui")
    base = frame.sys_base(ctx, request)

    def asset(path: str) -> str:
        return base + path if base else path

    scripts = (
        f'<script src="{ui.esc(asset("/static/js/auth-guard.js"))}"></script>\n'
        f'<script src="{ui.esc(asset("/static/js/api.js"))}"></script>\n'
        f'<script src="{ui.esc(asset("/static/js/ui.js"))}"></script>\n'
        f'<script src="{ui.esc(asset("/static/js/app.js"))}"></script>\n'
    )
    if frame.local_asset(ctx, "js/project.js"):
        scripts += '<script defer src="/static/js/project.js"></script>\n'
    return (
        "    </main>\n"
        "  </div>\n"
        '  <div id="toast-root" class="toast-root" aria-live="polite" aria-atomic="false"></div>\n'
        '  <button class="backtop" type="button" data-backtop aria-label="回到顶部">'
        f"{ui.icon('arrow-up')}</button>\n"
        f"  {scripts}"
        "</body>\n</html>\n"
    )
