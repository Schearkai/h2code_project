"""
# 系统后台入口 / System admin entry

sys 的 HTTP Admin 监听地址由本文件直接管理：DEFAULT_HOST=0.0.0.0、DEFAULT_ADMIN_PORT=5888
（端口范围 0..65535，0 表示系统分配）；不再从 config.json 的 settings.admin 读取。仅测试/临时
部署可用环境变量 H2CODE_ADMIN_HOST / H2CODE_ADMIN_PORT 覆盖（不写配置文件）。路由根 http、
静态 /static/。服务、会话与认证逻辑位于 admin/ 与 http/ 下，经 ctx.module 按引用加载；入口只
声明服务器并记录生命周期日志，不做 IO；启动时经 ctx.module 加载 sys/frp 自动启动已配置的 FRP 客户端，
停止时优雅停止（FRP 失败不阻断 sys 启动/停止）。
The sys HTTP admin listener is managed directly in this file: DEFAULT_HOST=0.0.0.0 and
DEFAULT_ADMIN_PORT=5888 (port in 0..65535 where 0 means OS-assigned); settings.admin in config.json
is no longer read. Only tests/temporary deployments override it through H2CODE_ADMIN_HOST /
H2CODE_ADMIN_PORT (no config file changes). Route root http, static /static/. Service/session/auth
logic lives under admin/ and http/ and is loaded by ref via ctx.module; the entry only declares
servers and logs lifecycle events. On start it loads sys/frp via ctx.module to auto-start a
configured FRP client (and stops it gracefully on stop); FRP failures never block sys startup/stop.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) DEFAULT_HOST (str): # 默认监听地址 0.0.0.0（局域网/本机均可访问）。Default bind host.
(variable) DEFAULT_ADMIN_PORT (int): # 默认端口 5888。Default admin port.
(variable) LOOPBACK_HOSTS (frozenset[str]): # 视为仅本机的监听地址。Loopback-only hosts.
```

## Classes
```
class Sys: # 系统后台入口。System admin entry.
```

## Functions
```
def _admin_binding() -> tuple[str, int]:
    # 解析 sys.py 默认值 + 环境变量覆盖并校验 host/port。Resolve/validate bind host/port.
```

## Examples
```
# 由 h2code init 依据 project/sys/config.json 加载：__init__(self, ctx, **kwargs)
# 默认监听 0.0.0.0:5888；测试：H2CODE_ADMIN_HOST=127.0.0.1 H2CODE_ADMIN_PORT=0
```
"""

from __future__ import annotations

import os
from typing import Any

from h2code.server import HttpServer

DEFAULT_HOST = "0.0.0.0"
DEFAULT_ADMIN_PORT = 5888
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


def _admin_binding() -> tuple[str, int]:
    """
    # 解析 admin 监听地址 / Resolve the admin listener binding

    默认取本文件常量 DEFAULT_HOST/DEFAULT_ADMIN_PORT；环境变量 H2CODE_ADMIN_HOST /
    H2CODE_ADMIN_PORT 仅用于测试与临时部署覆盖（端口 0 表示系统分配）。host 必须非空；端口必须
    是 0..65535 的整数；非法值抛 ValueError 使项目启动失败（H2-4002）。config.json 的
    settings.admin 不再参与监听地址解析。
    Defaults come from DEFAULT_HOST/DEFAULT_ADMIN_PORT in this file; H2CODE_ADMIN_HOST /
    H2CODE_ADMIN_PORT are test/temporary overrides only (port 0 = OS-assigned). The host must be
    non-empty and the port an integer in 0..65535; invalid values raise ValueError and fail the
    project start (H2-4002). settings.admin in config.json is no longer consulted.

    ## Returns
    ```
    tuple[str, int]: # (host, port)。(host, port).
    ```
    """
    host = os.environ.get("H2CODE_ADMIN_HOST", DEFAULT_HOST).strip()
    if not host:
        raise ValueError("H2CODE_ADMIN_HOST/default host must be a non-empty string")
    raw_port = os.environ.get("H2CODE_ADMIN_PORT", str(DEFAULT_ADMIN_PORT)).strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError("H2CODE_ADMIN_PORT/default port must be an integer in [0, 65535]") from exc
    if not 0 <= port <= 65535:
        raise ValueError("H2CODE_ADMIN_PORT/default port must be an integer in [0, 65535]")
    return host, port


class Sys:
    """
    # 系统后台入口 / System admin entry

    ## Attributes
    ```
    ctx (Any): # 项目上下文。Project context.
    args (dict[str, Any]): # 入口参数（当前未使用）。Entry args (currently unused).
    host (str): # 监听地址（sys.py 默认值或 H2CODE_ADMIN_HOST）。Bind host.
    port (int): # 声明端口（sys.py 默认值或 H2CODE_ADMIN_PORT；0 表示系统分配）。Declared port.
    servers (list[Any]): # 服务器声明。Server declarations.
    ```
    """

    def __init__(self, ctx: Any, **kwargs: Any) -> None:
        """# 激活入口：解析绑定并声明 HttpServer。Activate: resolve binding and declare HttpServer."""
        self.ctx = ctx
        self.args = dict(kwargs)
        self.host, self.port = _admin_binding()
        self.servers: list[Any] = [
            HttpServer(
                "admin",
                host=self.host,
                port=self.port,
                root="http",
                static="/static/",
            )
        ]

    def on_start(self) -> None:
        """# 启动钩子：记录启动/暴露警告，并自动启动 FRP；FRP 失败不阻断 sys。Start hook."""
        self.ctx.log.info("sys admin starting", host=self.host, port=self.port)
        if self.host not in LOOPBACK_HOSTS:
            self.ctx.log.warning(
                "sys admin is listening on a non-loopback host; use a strong password, "
                "trusted network and firewall",
                host=self.host,
                port=self.port,
            )
        try:
            frp = self.ctx.module.load("sys/frp", class_name="FrpService", singleton=True)
            frp.auto_start(self.ctx)
        except Exception as exc:  # noqa: BLE001 - FRP must never block sys startup
            self.ctx.log.warning("frp auto start skipped", error=type(exc).__name__)

    def on_stop(self) -> None:
        """# 停止钩子：优雅停止 FRP 线程并记录后台停止。Stop hook: stop FRP and log."""
        try:
            frp = self.ctx.module.load("sys/frp", class_name="FrpService", singleton=True)
            frp.shutdown(self.ctx)
        except Exception as exc:  # noqa: BLE001 - shutdown must not block sys stop
            self.ctx.log.warning("frp shutdown skipped", error=type(exc).__name__)
        self.ctx.log.info("sys admin stopped")
