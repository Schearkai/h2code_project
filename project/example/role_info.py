"""
# 示例角色与页面矩阵 / Example role and page matrix

汇总 example 页面、文件与可见角色，供「管理页」「开发者页」展示权限矩阵；角色精确匹配，菜单与
访问控制统一由 sys/admin/pages.py 处理。
Summarises example pages/files/visible roles for the admin and developer pages; role matching is
exact and menu/access control is handled by sys/admin/pages.py.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

_ROWS: tuple[tuple[str, str, str, str], ...] = (
    ("/", "index.py", "四角色", "首页"),
    ("/ui-kit", "ui-kit.py", "四角色", "UI 组件"),
    ("/ui-form", "ui-form.py", "四角色", "表单示例（sys/ui 案例）"),
    ("/kline", "kline.py", "四角色", "K 线演示"),
    ("/showcase", "showcase/index.py", "四角色", "一级 · 示例"),
    ("/showcase/guide", "showcase/guide/index.py", "四角色", "二级 · 接入指南"),
    ("/showcase/guide/steps", "showcase/guide/steps/index.py", "四角色", "三级 · 接入步骤"),
    ("/showcase/guide/routes", "showcase/guide/routes/index.py", "四角色", "三级 · 路由与菜单"),
    ("/showcase/guide/faq", "showcase/guide/faq/index.py", "四角色", "三级 · 常见问题"),
    ("/comm", "comm/index.py", "四角色", "通信测试总览"),
    ("/comm/{api,ws,sse,tcp,udp,mqtt,iot}", "comm/*/index.py", "四角色", "7 个通信测试页"),
    ("/admin", "admin.py", "system / admin", "角色页 · 管理页"),
    ("/developer", "developer.py", "developer / user", "角色页 · 开发者页"),
    ("/account", "account.py", "四角色", "账户（菜单 order 900 + 顶栏）"),
    ("/login, /logout", "login.py / logout.py", "公开", "menu:false"),
)


def matrix(ui: Any, current: str = "") -> Any:
    """# 渲染角色/页面矩阵表格。Render the role/page matrix table."""
    rows: list[list[Any]] = []
    for route, file, roles, note in _ROWS:
        mark = f" {ui.badge('当前', tone='info')}" if route == current else ""
        rows.append([f"{ui.code(route)}{mark}", ui.code(file), ui.esc(roles), ui.esc(note)])
    return ui.table(["URL", "文件", "可见角色", "说明"], rows)


__all__: list[str] = ["matrix"]
