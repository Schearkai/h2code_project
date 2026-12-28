"""
# 项目市场页面 / Project market page

GET /project_market：仅 system 角色；展示官网项目 API 中审批通过的官方项目（名称、版本、
project_id、描述、许可证/来源、本机安装状态、是否含 README 及可更新状态），提供刷新、更新、README 查看
与安装确认弹窗；README 由 POST /api/project_market action=readme 经 sys 服务端代理获取，前端用
白名单 DOM 重建展示（不注入未净化 HTML）；安装走 POST /api/project_market，下载 zip 校验后解压到
project/{project_id}/，不覆盖已有目录、不自动 reload。已安装项目若官网版本更高，页面顶部提示可
更新数量并显示「可更新至 vX」徽标；已安装项目可一键更新（下载并替换代码，保留运行数据、备份旧版、失败回滚）。页面源码只用 sys/admin/ui 组件组合，
动态列表/状态/弹窗交互全部由 /static/js/pages/project_market.js 通过 DOM API 生成（不使用
innerHTML），样式复用现有 sys CSS 类与页面专属 /static/css/project_market.css。
GET /project_market: system-only page listing approved official projects from the website project
API (name, version, project_id, description, license/source, local install state, README
availability and update reminders), with refresh, a README viewer and an install-confirm dialog.
READMEs are fetched through POST /api/project_market action=readme (server-side proxy) and rendered
with a whitelist DOM rebuild (never injecting unsanitized HTML). Installing uses POST
/api/project_market (download + verify + unzip into project/{project_id}/, never overwriting
existing projects and not auto reloading). Installed projects with a newer website version get a
top update-count banner and a "可更新至 vX" badge; installed projects can be updated explicitly
automatically. The page source composes sys/admin/ui components only; the dynamic
list/state/dialog live in /static/js/pages/project_market.js using DOM APIs (no innerHTML) and
existing sys CSS classes plus the page-specific /static/css/project_market.css.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error

PAGE = {"name": "项目市场", "icon": "package", "order": 45, "roles": ["system"]}


def _templates(ui: Any) -> str:
    """# 动态列表/按钮使用的图标模板。Icon templates for dynamic list nodes."""
    return ui.icon_templates(
        {
            "package": "package",
            "folder": "folder",
            "file-text": "file-text",
            "archive": "archive",
            "download": "download",
            "globe": "globe",
            "refresh": "refresh",
            "check": "check-circle",
            "alert": "alert-circle",
        },
        prefix="market-tpl",
        class_name="market-templates",
    )


def _stats(ui: Any) -> str:
    """# 远程/已安装/可更新统计卡（由 JS 填入数值）。Remote/installed/update cards filled by JS."""
    return ui.grid(
        ui.stack(
            ui.stat("远程项目", "—", hint="官网审批通过的官方项目", icon_name="package"),
            attrs="data-market-stat-remote",
        ),
        ui.stack(
            ui.stat(
                "本机已安装",
                "—",
                hint="扫描 project/{project_id}/config.json",
                icon_name="check-circle",
            ),
            attrs="data-market-stat-installed",
        ),
        ui.stack(
            ui.stat(
                "可更新",
                "—",
                hint="已安装且官网版本更高（可一键更新）",
                icon_name="arrow-up",
            ),
            attrs="data-market-stat-updates",
        ),
        columns=3,
        gap="lg",
    )


def _update_banner(ui: Any) -> str:
    """# 更新提醒提示条容器（有更新时由 JS 填充并显示）。Update reminder slot filled by JS."""
    return ui.stack(
        attrs="data-market-update-banner hidden",
        gap="sm",
        class_name="market-update-banner",
    )


def _list_card(ui: Any) -> str:
    """# 官方项目卡片：状态行、错误行与动态列表容器。Official projects card with dynamic list."""
    toolbar = ui.row(
        ui.text("正在加载项目…", tag="span", size="sm", tone="muted", attrs="data-market-status"),
        ui.text("", tag="span", size="sm", tone="subtle", attrs="data-market-summary"),
        align="between",
        class_name="table-toolbar",
    )
    list_box = ui.stack(
        ui.empty_state(
            "正在加载项目…",
            description="正在请求官网项目 API 并扫描本机安装状态",
            icon_name="package",
        ),
        attrs="data-market-list",
        gap="md",
        class_name="market-list",
    )
    return ui.card(
        ui.stack(toolbar, ui.error_line(attrs="data-market-error"), list_box, gap="sm"),
        title="官方项目",
        subtitle=(
            "仅展示官网审批通过的项目；安装前会校验 sha256、压缩包结构与 config.json；若项目包含"
            " requirements.txt，会先用当前 Python 的 pip 安装依赖（需要网络与可用 pip），再原子安装到"
            " project/{project_id}/。不覆盖已有项目目录，不自动启动（包内 enabled=false，需手动启用）。"
            "已安装项目有新版本时可点击「更新」下载新版本并替换代码（保留 data/.h2/models/logs "
            "运行数据，旧版本源码备份到 project/.backups/，失败回滚；运行中的项目完成后请重启）。"
            "有 README 的项目可点击"
            "「查看 README」阅读说明。"
        ),
    )


def _readme_dialog(ui: Any) -> str:
    """# README 查看弹窗（正文由 JS 白名单重建填充）。README dialog filled by JS whitelist rebuild."""
    meta = ui.row(
        ui.text("", tag="span", size="sm", tone="muted", attrs="data-market-readme-meta"),
        ui.text(
            "",
            tag="span",
            size="sm",
            tone="subtle",
            mono=True,
            attrs="data-market-readme-file",
        ),
        align="between",
        class_name="market-readme-meta",
    )
    status = ui.text(
        "正在加载 README…",
        tag="p",
        size="sm",
        tone="muted",
        class_name="market-readme-status",
        attrs='data-market-readme-status role="status"',
    )
    content = ui.stack(
        attrs="data-market-readme-content",
        class_name="market-readme-content",
        gap="md",
    )
    body = ui.stack(
        meta,
        status,
        ui.error_line(attrs="data-market-readme-error"),
        content,
        attrs="data-market-readme-body",
        class_name="market-readme-body",
        gap="sm",
    )
    return ui.modal(
        "market-readme-dialog",
        "项目 README",
        class_name="market-readme-dialog",
        title_attrs="data-market-readme-title",
        body=body,
        actions=[
            ui.button(
                "重试",
                variant="secondary",
                icon_name="refresh",
                attrs="data-market-readme-retry hidden",
            ),
            ui.button("关闭", variant="secondary", attrs="data-modal-close"),
        ],
    )


def _install_dialog(ui: Any) -> str:
    """# 安装确认弹窗（动态字段由 JS 填充）。Install-confirm dialog (fields filled by JS)."""
    return ui.modal(
        "market-install-dialog",
        "安装项目",
        body=[
            ui.text(
                [
                    "确定安装项目 ",
                    ui.strong("", attrs="data-market-install-name"),
                    " 吗？",
                ]
            ),
            ui.kv(
                [
                    (
                        "project_id",
                        ui.text(
                            "",
                            tag="span",
                            mono=True,
                            attrs="data-market-install-id",
                        ),
                    ),
                    (
                        "版本",
                        ui.text("", tag="span", attrs="data-market-install-version"),
                    ),
                    (
                        "安装位置",
                        ui.text(
                            "",
                            tag="span",
                            mono=True,
                            attrs="data-market-install-path",
                        ),
                    ),
                ]
            ),
            ui.text(
                "安装会从官网下载 zip 并校验 sha256，解压后自动安装 requirements.txt 依赖（如有，需网络），"
                "再安装到 project/{project_id}/；不会覆盖已有目录，也不会自动 reload；项目包默认"
                " enabled=false，安装后需手动启用才会启动。",
                size="sm",
                tone="muted",
            ),
            ui.error_line(attrs="data-market-install-error"),
        ],
        actions=[
            ui.button("取消", variant="secondary", attrs="data-modal-close"),
            ui.button(
                "确认安装",
                icon_name="download",
                attrs='type="button" data-market-install-confirm',
            ),
        ],
    )


def _content(ctx: Any, request: Any) -> str:
    """# 生成项目市场页面内容。Build the project market page content."""
    ui = ctx.module.load_module("sys/admin/ui")
    header = ui.page_header(
        "项目市场",
        subtitle="浏览官网审批通过的官方项目，一键安装到本机 project/{project_id}/ 并处理依赖；仅 system 可访问。",
        icon_name="package",
        actions=[
            ui.button(
                "刷新列表",
                variant="primary",
                size="sm",
                icon_name="refresh",
                attrs="data-market-refresh",
            )
        ],
    )
    intro = ui.alert(
        "项目来自官网项目 API（默认 https://schear.cn/api；可用环境变量 H2CODE_PROJECT_MARKET_BASE "
        "或 config settings.project_market.base_url 覆盖）。安装会下载 zip 并校验 sha256 与压缩包结构，"
        "解压到 project/{project_id}/；如果项目包含 requirements.txt，会先用当前 Python 的 pip 安装依赖"
        "（需要网络），失败则不会留下半成品项目。不会覆盖已有项目目录，也不会自动 reload；项目包内"
        " enabled=false，安装后默认不自动启动，需手动启用。已安装项目若官网版本更高，可点击"
        "「更新」下载新版本并替换代码（保留 data/.h2/models/logs 运行数据，旧版本备份到"
        " project/.backups/，失败回滚；运行中的项目完成后请重启）。"
        "有 README 的项目可点击「查看 README」在弹窗中阅读（README 由 sys 服务端代理官网获取，"
        "前端仅按白名单重建 DOM 展示）。保留项目 ID：sys、example、h2code_website。",
        tone="info",
    )
    return ui.stylesheet("/static/css/project_market.css") + ui.stack(
        header,
        _update_banner(ui),
        intro,
        _stats(ui),
        _list_card(ui),
        _readme_dialog(ui),
        _install_dialog(ui),
        _templates(ui),
        ui.script("/static/js/pages/project_market.js"),
        gap="lg",
    )


async def handler(ctx: Any, request: Any) -> Any:
    """# 处理 GET /project_market（仅 system）。Handle GET /project_market (system only)."""
    if request.method not in {"GET", "HEAD"}:
        raise H2Error("H2-7006", "Method not allowed", context={"method": request.method})
    page = ctx.module.load_module("sys/admin/page")
    return page.render(ctx, request, PAGE, _content)
