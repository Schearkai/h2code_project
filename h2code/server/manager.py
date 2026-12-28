"""
# 服务器管理器 / Server manager

收集入口 self.servers 声明，校验名称/协议/5888 保留；按声明顺序启动，失败时停止已启动项；
把实际端口/URL 写入 temp 与 ctx.servers；停止时逆序关闭。P4 支持 http/api/ws；P6 扩展其他协议
（tcp/udp/stcp/mqtt，其中 MQTT 为 broker）。
Collects the entry's self.servers declarations, validates names/protocols/5888 reservation; starts
in declaration order, stops already-started items on failure, and writes actual ports/URLs into
temp and ctx.servers; stops in reverse order. P4 supports http/api/ws; P6 extends other protocols
(tcp/udp/stcp/mqtt, where MQTT is a broker).

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class ServerManager: # 项目服务器生命周期管理。Per-project server lifecycle manager.
```
"""

from __future__ import annotations

from typing import Any

from h2code.error import H2Error, ServerError
from h2code.server.decl import ServerDeclaration
from h2code.server.http import HttpServerRuntime
from h2code.server.mqtt import MqttServerRuntime
from h2code.server.tcp import StcpServerRuntime, TcpServerRuntime
from h2code.server.udp import UdpServerRuntime
from h2code.server.ws import WsServerRuntime

_RUNTIMES: dict[str, type[Any]] = {
    "http": HttpServerRuntime,
    "api": HttpServerRuntime,
    "ws": WsServerRuntime,
    "tcp": TcpServerRuntime,
    "udp": UdpServerRuntime,
    "stcp": StcpServerRuntime,
    "mqtt": MqttServerRuntime,  # MQTT 3.1.1 broker
}
_RESERVED_PORTS: dict[int, str] = {5888: "sys"}


class ServerManager:
    """
    # 服务器管理器 / Server manager

    ## Examples
    ```
    from h2code.server import HttpServer, ServerManager

    # manager = ServerManager(ctx, [HttpServer("http", port=0)])
    # infos = await manager.start()
    ```
    """

    def __init__(self, ctx: Any, declarations: Any) -> None:
        """
        # 构造并校验声明 / Construct and validate declarations

        ## Args
        ```
        ctx (Any): # 项目上下文。Project context.
        declarations (Any): # self.servers 的值。Value of self.servers.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```

        ## Raises
        ```
        ServerError: # 声明非法（H2-7008）或端口保留（H2-7001）。Invalid/reserved declaration.
        ```
        """
        self.ctx = ctx
        if declarations is None:
            declarations = ()
        if not isinstance(declarations, (list, tuple)):
            raise ServerError(
                "H2-7008",
                "Invalid server declaration",
                context={"reason": "servers must be list/tuple"},
            )
        seen: set[str] = set()
        validated: list[ServerDeclaration] = []
        project_id = str(getattr(ctx, "project_id", ""))
        for declaration in declarations:
            if not isinstance(declaration, ServerDeclaration):
                raise ServerError(
                    "H2-7008",
                    "Invalid server declaration",
                    context={
                        "reason": "not a ServerDeclaration",
                        "type": type(declaration).__name__,
                    },
                )
            if declaration.name in seen:
                raise ServerError(
                    "H2-7008", "Invalid server declaration", context={"name": declaration.name}
                )
            seen.add(declaration.name)
            if declaration.kind not in _RUNTIMES:
                raise ServerError(
                    "H2-7008",
                    "Invalid server declaration",
                    context={"name": declaration.name, "kind": declaration.kind},
                )
            reserved_for = _RESERVED_PORTS.get(declaration.port)
            if reserved_for is not None and project_id != reserved_for:
                raise ServerError(
                    "H2-7001",
                    "Server port conflict",
                    context={
                        "port": declaration.port,
                        "reason": "reserved",
                        "reserved_for": reserved_for,
                    },
                )
            validated.append(declaration)
        self.declarations = validated
        self._runtimes: list[Any] = []
        self._infos: list[dict[str, Any]] = []

    @property
    def infos(self) -> list[dict[str, Any]]:
        """# 当前服务器信息。Current server info list."""
        return [dict(item) for item in self._infos]

    async def start(self) -> list[dict[str, Any]]:
        """
        # 启动所有声明服务器 / Start all declared servers

        ## Returns
        ```
        list[dict[str, Any]]: # 服务器信息列表。Server info list.
        ```

        ## Raises
        ```
        ServerError: # 端口冲突/启动失败（H2-7001/H2-7002）。Port conflict/start failure.
        ```
        """
        infos: list[dict[str, Any]] = []
        try:
            for declaration in self.declarations:
                runtime = _RUNTIMES[declaration.kind](self.ctx, declaration, self.ctx.project_dir)
                info = await runtime.start()
                self._runtimes.append(runtime)
                infos.append(info)
        except Exception as exc:
            await self.stop()
            if isinstance(exc, H2Error):
                raise
            raise ServerError(
                "H2-7002",
                "Server failure",
                context={"project": str(getattr(self.ctx, "project_id", ""))},
                cause=exc,
            ) from exc
        self._infos = infos
        self.ctx.servers = infos
        self.ctx.server_manager = self
        project_id = str(getattr(self.ctx, "project_id", ""))
        for info in infos:
            name = str(info["name"])
            self.ctx.temp.set([project_id, "servers", name, "host"], info["host"])
            self.ctx.temp.set([project_id, "servers", name, "port"], info["port"])
            self.ctx.temp.set([project_id, "servers", name, "url"], info["url"])
        return infos

    async def stop(self) -> None:
        """
        # 停止所有服务器 / Stop all servers

        ## Returns
        ```
        None: # 无返回值；幂等。No return value; idempotent.
        ```
        """
        runtimes = list(reversed(self._runtimes))
        self._runtimes = []
        for runtime in runtimes:
            try:
                await runtime.stop()
            except Exception as exc:  # noqa: BLE001 - shutdown best effort
                self.ctx.log.error("server stop failed", error=exc)
        if self._infos:
            self.ctx.log.info("all servers stopped", count=len(self._infos))
        self._infos = []
        self.ctx.servers = []


__all__: list[str] = ["ServerManager"]
