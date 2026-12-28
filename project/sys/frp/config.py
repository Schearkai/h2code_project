"""
# FRP 配置校验与映射 / FRP config validation and mapping

sys/frp.py 经 ctx.module 加载本模块：校验 FRP 服务器设置（地址/端口/Token/TLS）与 HTTP、HTTPS、TCP、
UDP 代理项，生成脱敏配置（绝不返回 token）与运行时控制配置（不含 token）。配置持久化在
DataManager 的 `data["sys","frp"]`（project/sys/data/frp.sqlite3）中 `server` 与 `proxies` 两个字段。
Loaded by sys/frp.py via ctx.module: validates FRP server settings (address/port/token/TLS) and
HTTP, HTTPS, TCP, UDP proxies, builds redacted config (never returns the token) and the runtime
control config (without token). Persisted in DataManager `data["sys","frp"]`
(project/sys/data/frp.sqlite3) under the `server` and `proxies` fields.

Provenance/secondary development: part of the project-owned FRP client; see sys/frp/README.md
(classic V1 wire; handshake 0.52.0; historically validated against frps
0.41.0/0.52.0/0.62.0/0.67.0/0.72.1; tests only connect to a supplied remote address; upstream
protocol reference fatedier/frp v0.72.1).

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import os
import re
import secrets
from collections.abc import Mapping
from typing import Any

MAX_PROXIES = 32
MAX_DOMAINS = 8
MAX_NAME_LENGTH = 64
MAX_SERVER_ADDR = 255
MAX_LOCAL_HOST = 255
MAX_TOKEN_LENGTH = 256
MAX_DOMAIN_LENGTH = 253
MAX_CA_PATH = 1024
PROXY_TYPES = ("http", "https", "tcp", "udp")
H2_INVALID = "H2-7003"
H2_CONFLICT = "H2-7112"

_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_WHITESPACE_RE = re.compile(r"\s")
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

_SERVER_KEYS = frozenset(
    {"serverAddr", "serverPort", "token", "tls", "tlsVerify", "tlsCa", "tlsServerName"}
)
_PROXY_KEYS = frozenset(
    {"id", "name", "type", "localIP", "localPort", "remotePort", "customDomains", "enabled"}
)


class ConfigError(Exception):
    """# FRP 配置错误（带 HTTP 状态与项目错误码）。FRP config error with HTTP status/code."""

    def __init__(self, message: str, *, status: int = 400, code: str = H2_INVALID) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _invalid(message: str) -> ConfigError:
    return ConfigError(message, status=400, code=H2_INVALID)


def _conflict(message: str) -> ConfigError:
    return ConfigError(message, status=409, code=H2_CONFLICT)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _plain_host(value: object, *, maximum: int) -> bool:
    """# 校验主机名/IP 字面量（不含 scheme/路径/空白）。Validate a plain host literal."""
    if not isinstance(value, str) or not value or len(value) > maximum:
        return False
    if _WHITESPACE_RE.search(value):
        return False
    if "://" in value or "/" in value or "\\" in value or "\x00" in value:
        return False
    if value.startswith("[") or value.endswith("]"):
        return False
    if value.count(":") == 1 and not _IPV4_RE.match(value):
        return False
    return True


def normalize_domain(raw: object) -> str:
    """# 规范化并校验自定义域名（可含 *. 通配）。Normalize and validate a custom domain."""
    if not isinstance(raw, str):
        raise _invalid("customDomains entries must be strings")
    domain = raw.strip().lower()
    if not domain or len(domain) > MAX_DOMAIN_LENGTH or _WHITESPACE_RE.search(domain):
        raise _invalid("invalid customDomains entry")
    wildcard = domain.startswith("*.")
    body = domain[2:] if wildcard else domain
    if not body or "." not in body:
        raise _invalid("invalid customDomains entry")
    labels = body.split(".")
    if any(not _DOMAIN_LABEL_RE.fullmatch(label) for label in labels):
        raise _invalid("invalid customDomains entry")
    return domain


def new_proxy_id(existing: list[dict[str, Any]] | None = None) -> str:
    """# 生成唯一代理 ID。Generate a unique proxy id."""
    used = {str(item.get("id", "")) for item in (existing or [])}
    for _ in range(32):
        candidate = "p_" + secrets.token_hex(6)
        if candidate not in used:
            return candidate
    raise _invalid("cannot allocate proxy id")


def normalize_server(raw: object, *, existing: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """
    # 校验服务器设置并合并已有 Token / Validate server settings and merge the stored token

    缺省/空 token 表示保留已有 token；首次配置必须提供非空 token。TLS 默认开启；
    tlsVerify 默认关闭（只加密），配置 tlsCa 或开启 tlsVerify 才校验证书。
    Missing/empty token keeps the stored token; first-time setup requires a non-empty token.
    """
    if not isinstance(raw, Mapping):
        raise _invalid("server must be an object")
    unknown = set(raw) - _SERVER_KEYS
    if unknown:
        raise _invalid("unknown server field: " + ", ".join(sorted(str(item) for item in unknown)))
    addr = raw.get("serverAddr")
    if not _plain_host(addr, maximum=MAX_SERVER_ADDR):
        raise _invalid("serverAddr must be a plain host name or IPv4 address")
    port = raw.get("serverPort")
    if not _is_int(port) or not 1 <= port <= 65535:
        raise _invalid("serverPort must be an integer between 1 and 65535")
    tls = raw.get("tls", True)
    if not isinstance(tls, bool):
        raise _invalid("tls must be a boolean")
    raw_name = raw.get("tlsServerName", "")
    if raw_name is None:
        raw_name = ""
    if not isinstance(raw_name, str):
        raise _invalid("tlsServerName must be a string")
    tls_name = raw_name.strip()
    if tls_name and not _plain_host(tls_name, maximum=MAX_DOMAIN_LENGTH):
        raise _invalid("tlsServerName must be a plain host name")
    tls_verify = raw.get("tlsVerify", False)
    if not isinstance(tls_verify, bool):
        raise _invalid("tlsVerify must be a boolean")
    raw_ca = raw.get("tlsCa", "")
    if raw_ca is None:
        raw_ca = ""
    if not isinstance(raw_ca, str):
        raise _invalid("tlsCa must be a string")
    tls_ca = raw_ca.strip()
    if tls_ca and (
        len(tls_ca) > MAX_CA_PATH
        or "\x00" in tls_ca
        or "\r" in tls_ca
        or "\n" in tls_ca
        or not os.path.isabs(tls_ca)
    ):
        raise _invalid("tlsCa must be an absolute file path")
    existing_token = ""
    if isinstance(existing, Mapping):
        value = existing.get("token")
        if isinstance(value, str):
            existing_token = value
    token_raw = raw.get("token")
    if token_raw is None or token_raw == "":
        token = existing_token
    elif isinstance(token_raw, str):
        token = token_raw
    else:
        raise _invalid("token must be a string")
    if not token or not token.strip() or len(token) > MAX_TOKEN_LENGTH:
        raise _invalid("token is required (1..256 characters)")
    if "\x00" in token or "\r" in token or "\n" in token:
        raise _invalid("token must not contain control characters")
    return {
        "serverAddr": addr,
        "serverPort": int(port),
        "token": token,
        "tls": tls,
        "tlsVerify": tls_verify,
        "tlsCa": tls_ca,
        "tlsServerName": tls_name,
    }


def redact_server(server: Mapping[str, Any] | None) -> dict[str, Any]:
    """# 返回不含 token 的服务器设置。Return server settings without the token."""
    source = server if isinstance(server, Mapping) else {}
    token = source.get("token")
    return {
        "serverAddr": str(source.get("serverAddr", "") or ""),
        "serverPort": source.get("serverPort", 7000),
        "tls": bool(source.get("tls", True)),
        "tlsVerify": bool(source.get("tlsVerify", False)),
        "tlsCa": str(source.get("tlsCa", "") or ""),
        "tlsServerName": str(source.get("tlsServerName", "") or ""),
        "tokenSet": isinstance(token, str) and bool(token),
    }


def normalize_proxy(
    raw: object,
    *,
    existing_id: str | None = None,
    others: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    # 校验代理项并检查名称/端口/域名冲突 / Validate one proxy and check conflicts

    `others` 为除当前编辑项外的已存代理；名称全局唯一；TCP/UDP remotePort 全局唯一；HTTP 与 HTTPS
    的 customDomains 各自组内唯一（同一域名可同时用于 HTTP 与 HTTPS）。
    `others` excludes the edited proxy: names are globally unique; TCP/UDP remotePorts are globally
    unique; customDomains are unique per HTTP group and per HTTPS group (the same domain may be used
    for both HTTP and HTTPS).
    """
    if not isinstance(raw, Mapping):
        raise _invalid("proxy must be an object")
    unknown = set(raw) - _PROXY_KEYS
    if unknown:
        raise _invalid("unknown proxy field: " + ", ".join(sorted(str(item) for item in unknown)))
    peers = [item for item in (others or []) if isinstance(item, Mapping)]
    name = raw.get("name")
    if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
        raise _invalid("name must be 1..64 chars of letters, digits, _ . : -")
    if existing_id is None and any(str(item.get("name")) == name for item in peers):
        raise _conflict("proxy name already exists")
    if existing_id is not None and any(
        str(item.get("name")) == name and str(item.get("id", "")) != existing_id for item in peers
    ):
        raise _conflict("proxy name already exists")
    proxy_type = raw.get("type")
    if proxy_type not in PROXY_TYPES:
        raise _invalid("type must be one of http, https, tcp, udp")
    local_ip = raw.get("localIP", "127.0.0.1")
    if local_ip == "":
        local_ip = "127.0.0.1"
    if not _plain_host(local_ip, maximum=MAX_LOCAL_HOST):
        raise _invalid("localIP must be a plain host name or IPv4 address")
    local_port = raw.get("localPort")
    if not _is_int(local_port) or not 1 <= local_port <= 65535:
        raise _invalid("localPort must be an integer between 1 and 65535")
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise _invalid("enabled must be a boolean")
    remote_raw = raw.get("remotePort")
    domains_raw = raw.get("customDomains")
    result: dict[str, Any] = {
        "id": "",
        "name": name,
        "type": proxy_type,
        "localIP": local_ip,
        "localPort": int(local_port),
        "enabled": enabled,
    }
    if proxy_type in ("tcp", "udp"):
        if not _is_int(remote_raw) or not 1 <= remote_raw <= 65535:
            raise _invalid("remotePort must be an integer between 1 and 65535 for tcp/udp")
        if domains_raw not in (None, []):
            raise _invalid("customDomains is only valid for http/https proxies")
        if any(
            str(item.get("type")) in ("tcp", "udp")
            and item.get("remotePort") == remote_raw
            and (existing_id is None or str(item.get("id", "")) != existing_id)
            for item in peers
        ):
            raise _conflict("remotePort already used by another tcp/udp proxy")
        result["remotePort"] = int(remote_raw)
    else:
        if remote_raw is not None:
            raise _invalid("remotePort is not valid for http/https proxies")
        if not isinstance(domains_raw, list) or not 1 <= len(domains_raw) <= MAX_DOMAINS:
            raise _invalid("http/https proxies require 1..8 customDomains")
        domains: list[str] = []
        for entry in domains_raw:
            domain = normalize_domain(entry)
            if domain in domains:
                raise _invalid("duplicate customDomain in proxy")
            domains.append(domain)
        for peer in peers:
            if str(peer.get("type")) != proxy_type:
                continue
            if existing_id is not None and str(peer.get("id", "")) == existing_id:
                continue
            peer_domains = peer.get("customDomains")
            if isinstance(peer_domains, list) and any(item in domains for item in peer_domains):
                raise _conflict("customDomain already used by another " + proxy_type + " proxy")
        result["customDomains"] = domains
    return result


def validate_proxies(raw: object) -> list[dict[str, Any]]:
    """# 校验并规范化代理列表（用于启动/运行前复核）。Validate/normalize a proxies list."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise _invalid("proxies must be a list")
    if len(raw) > MAX_PROXIES:
        raise _invalid(f"at most {MAX_PROXIES} proxies are allowed")
    result: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise _invalid("proxy entries must be objects")
        raw_id = item.get("id")
        existing_id: str | None = None
        if raw_id is not None and raw_id != "":
            if not isinstance(raw_id, str) or not _ID_RE.fullmatch(raw_id) or raw_id in seen_ids:
                raise _invalid("invalid or duplicate proxy id")
            existing_id = raw_id
            seen_ids.add(raw_id)
        peers = [
            other
            for peer_index, other in enumerate(raw)
            if peer_index != index and isinstance(other, Mapping)
        ]
        proxy = normalize_proxy(item, existing_id=existing_id, others=peers)
        all_ids = [*result, *[x for x in raw if isinstance(x, Mapping)]]
        proxy["id"] = existing_id or new_proxy_id(all_ids)
        result.append(proxy)
    return result


def control_config(server: Mapping[str, Any], proxies: list[dict[str, Any]]) -> dict[str, Any]:
    """# 生成运行时控制配置（不含 token）。Build the runtime control config (no token)."""
    tls_name = str(server.get("tlsServerName", "") or "")
    tls_ca = str(server.get("tlsCa", "") or "")
    items: list[dict[str, Any]] = []
    for proxy in proxies:
        item: dict[str, Any] = {
            "name": proxy["name"],
            "type": proxy["type"],
            "localHost": proxy["localIP"],
            "localPort": proxy["localPort"],
            "enabled": bool(proxy.get("enabled", True)),
        }
        if proxy["type"] in ("tcp", "udp"):
            item["remotePort"] = proxy["remotePort"]
        else:
            item["customDomains"] = list(proxy["customDomains"])
        items.append(item)
    return {
        "serverAddr": server["serverAddr"],
        "serverPort": server["serverPort"],
        "tls": {
            "enable": bool(server.get("tls", True)),
            "ca": tls_ca or None,
            "serverName": tls_name or None,
            "verify": bool(server.get("tlsVerify", False)),
        },
        "transport": "tcp",
        "logLevel": "INFO",
        "proxies": items,
    }


def status_summary(
    server: Mapping[str, Any] | None, proxies: list[dict[str, Any]]
) -> dict[str, Any]:
    """# 配置摘要（用于状态/页面提示）。Small config summary for status/UI."""
    enabled = sum(1 for item in proxies if item.get("enabled", True))
    return {
        "configured": bool(server),
        "serverAddr": str(server.get("serverAddr", "") or "") if server else "",
        "serverPort": server.get("serverPort") if server else None,
        "tls": bool(server.get("tls", True)) if server else True,
        "proxies": len(proxies),
        "enabledProxies": enabled,
    }
