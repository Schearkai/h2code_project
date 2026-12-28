"""
# FRP 客户端协议运行时 / FRP client protocol runtime

纯 Python 实现的 frp 客户端协议运行时（classic V1 wire；握手上报版本 0.52.0，不是官方源码版本；
上游参考 fatedier/frp v0.72.1；历史兼容 frps 0.41.0/0.52.0/0.62.0/0.67.0/0.72.1（TLS 关闭，
历史记录；当前测试只连输入远端地址），见
project/sys/frp/README.md），支持 HTTP、HTTPS、TCP、UDP 代理与 TLS。由 project/sys/frp.py 经
ctx.module 加载，在 sys 进程的受管线程中运行；不访问 DataManager、不读写 token 文件；token 只由
上层在内存中传入，不落日志/运行时状态。**来源与二次开发**：本项目自有的纯 Python 实现（非官方
frp 源码/二进制）；后续由项目作者/用户二次开发，详见同目录 README.md。
Pure-Python FRP client protocol runtime (classic V1 wire; handshake version 0.52.0, not an upstream
source version; upstream reference fatedier/frp v0.72.1; historically validated against frps
0.41.0/0.52.0/0.62.0/0.67.0/0.72.1 with TLS off (current tests only connect to a supplied remote
address); see project/sys/frp/README.md), supporting HTTP,
HTTPS, TCP and UDP proxies plus TLS. **Provenance/secondary development**: project-owned
implementation (not upstream source/binaries) for user secondary development; see README.md.
Loaded by project/sys/frp.py through ctx.module and run in a managed thread inside the sys process;
it does not touch DataManager or token files; the token is passed in memory by the manager and
never logged or persisted.

Protocol notes (classic V1 wire; version reported in login = FRP_CLIENT_VERSION 0.52.0):
  * Login/LoginResp are plaintext JSON frames over TLS (or plain TCP when TLS is disabled in
    the saved server settings).
  * After login the control stream is AES-128-CFB (key=PBKDF2-HMAC-SHA1(token, "frp", 64, 16));
    each direction sends a 16-byte IV before its ciphertext.
  * Frame = [1B ASCII type][8B BE uint64 length][JSON UTF-8].
  * yamux subset: 12-byte header, 6MiB window, keepalive ping, DATA <= 16384B.
  * Work connections are plaintext; TCP/HTTP/HTTPS tunnel raw bytes; UDP uses JSON "u" frames
    capped at 7600B payload / 10240B frame (V1 limit).

Security notes: the pure Python AES is not constant-time (documented limitation; security relies
on TLS + CFB has no tag/replay protection); IVs come from secrets.token_bytes(16); token/key live
in memory only and close() does a best-effort zeroization of mutable key state.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

import asyncio
import base64
import builtins
import contextlib
import hashlib
import json
import os
import random
import re
import secrets
import ssl
import struct
import threading
import time
import types as _types
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

# 项目级 FRP 运行时错误码（H2-7115..H2-7120）；上层映射为项目 JSON 错误/状态。Project FRP codes.
FRP_AUTH_FAILED = "H2-7115"
FRP_CONNECT_FAILED = "H2-7116"
FRP_PROXY_REGISTER_FAILED = "H2-7117"
FRP_TUNNEL_CLOSED = "H2-7118"
FRP_PROTOCOL_ERROR = "H2-7119"
FRP_CONFIG_INVALID = "H2-7120"


class ServerError(Exception):
    """# 运行时错误（携带项目错误码与消息）。Runtime error with a project code and message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return self.message


# ModuleLoader/worker exec paths may not register this module in sys.modules while
# inheriting future annotations from the compile frame; dataclasses needs a module
# entry for bare-identifier annotations.  Register a transient placeholder only when
# imported through such a path and remove it at the end of module execution.
_sys = os.sys
_MODULE_SELF_REGISTERED = __name__ not in _sys.modules
if _MODULE_SELF_REGISTERED:
    _sys.modules[__name__] = _types.ModuleType(__name__)

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

# -- protocol / resource constants -----------------------------------------
FRP_CLIENT_VERSION = (
    "0.52.0"  # 握手兼容版本号，不是官方源码版本 / handshake compat, not source version
)
FRP_PROTOCOL_WIRE = "classic-v1"
FRP_UPSTREAM_LATEST = "0.72.1"  # 2026-12-19 核对的最新官方版本 / latest upstream checked
FRP_UPSTREAM_TESTED = ("0.41.0", "0.52.0", "0.62.0", "0.67.0", "0.72.1")
FRP_SOURCE = "h2code project-owned pure-Python implementation (not upstream source)"
MAX_MESSAGE_LENGTH = 10240  # golib msg/json defaultMaxMsgLength (V1)
MAX_UDP_PAYLOAD = 7600  # V1 UDP payload cap (frame must stay <= 10240)
UDP_IDLE_TIMEOUT = 60.0  # client-side per-user UDP session idle eviction
MAX_UDP_SESSIONS = 128  # per-proxy concurrent user UDP session cap (fd/memory bound)
UDP_REPLY_QUEUE_MAX = 256
MAX_WORK_CONNS = 128
TCP_STREAM_CHUNK = 65536
LOCAL_DIAL_TIMEOUT = 10.0
CONNECT_TIMEOUT = 10.0
LOGIN_TIMEOUT = 10.0
REGISTER_TIMEOUT = 10.0
STREAM_OPEN_TIMEOUT = 10.0
PROXY_HALF_CLOSE_TIMEOUT = 15.0

# -- yamux subset -----------------------------------------------------------
YAMUX_TYPE_DATA = 0
YAMUX_TYPE_WINDOW_UPDATE = 1
YAMUX_TYPE_PING = 2
YAMUX_TYPE_GOAWAY = 3
YAMUX_FLAG_SYN = 1
YAMUX_FLAG_ACK = 2
YAMUX_FLAG_FIN = 4
YAMUX_FLAG_RST = 8
YAMUX_WINDOW_SIZE = 6 * 1024 * 1024
YAMUX_INITIAL_SYN_DELTA = YAMUX_WINDOW_SIZE - 256 * 1024  # 0x5c0000 observed
# Default send credit for a new stream. Older frps (e.g. 0.41) ACKs with window=0 instead of echoing
# the initial window; Go yamux still writes immediately using its default 256KiB credit.
YAMUX_INITIAL_SEND_WINDOW = 256 * 1024
YAMUX_DATA_CHUNK = 16384
YAMUX_KEEPALIVE_INTERVAL = 30.0
YAMUX_MAX_DATA = 1024 * 1024
YAMUX_MAX_STREAM_BUFFER = YAMUX_WINDOW_SIZE + 256 * 1024  # window + margin (23 P3-1)
YAMUX_MAX_TOTAL_BUFFER = YAMUX_WINDOW_SIZE + 2 * 1024 * 1024  # 8MiB aggregate receive cap
YAMUX_WINDOW_UPDATE_THRESHOLD = 32768

# -- heartbeat / reconnect / circuit ---------------------------------------
PING_INTERVAL = 10.0
PONG_TIMEOUT = 5.0
HEARTBEAT_MAX_FAILURES = 3
RECONNECT_BASE = 0.5
RECONNECT_CAP = 30.0
RECONNECT_JITTER = 0.2
CIRCUIT_MAX_FAILURES = 5
CIRCUIT_WINDOW = 600.0

# -- runtime IPC / limits ---------------------------------------------------
MAX_LOGS = 100
MAX_LOG_MESSAGE = 512
MAX_RUNTIME_BYTES = 64 * 1024
MAX_CONTROL_BYTES = 64 * 1024
MAX_CONFIG_BYTES = 16 * 1024
MAX_PROXIES = 32
MAX_CUSTOM_DOMAINS = 8
MAX_DOMAIN_LENGTH = 253
MAX_NAME_LENGTH = 64
MAX_SERVER_ADDR = 255
MAX_LOCAL_HOST = 255
PROXY_STATE_DISABLED = "DISABLED"
PROXY_STATE_PENDING = "PENDING"
PROXY_STATE_REGISTERED = "REGISTERED"
PROXY_STATE_FAILED = "FAILED"
TERMINAL_STATES = ("STOPPED", "FAILED", "KILLED", "QUARANTINED")
LIVE_STATES = ("PENDING", "STARTING", "RUNNING", "STOPPING", "SUSPECT")

_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_WHITESPACE_RE = re.compile(r"\s")
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\|/)(?:[^\s'\"<>|]+[\\/])+[^\s'\"<>|]*")
_AUTH_RE = re.compile(r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+)?(\S+)")
_BEARER_RE = re.compile(r"(?i)\bbearer\s+(\S+)")
_TOKEN_VALUE_RE = re.compile(r"(?i)\b((?:token|secret|password|passwd|api[_-]?key)\s*[=:]\s*)(\S+)")
_PEM_RE = re.compile(r"-----BEGIN [A-Z ]+-----.*?-----END [A-Z ]+-----", re.DOTALL)

_WIRE_TO_NAME: dict[str, str] = {
    "o": "login",
    "1": "loginResp",
    "p": "newProxy",
    "2": "newProxyResp",
    "c": "closeProxy",
    "w": "newWorkConn",
    "r": "reqWorkConn",
    "s": "startWorkConn",
    "h": "ping",
    "4": "pong",
    "u": "udpPacket",
}
_NAME_TO_WIRE: dict[str, str] = {name: wire for wire, name in _WIRE_TO_NAME.items()}


def _server_error(code: str, message: str) -> ServerError:
    """# 构造运行时错误（H2-7115..H2-7120）。Build one sanitized frp runtime error."""
    return ServerError(code, message)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# ===========================================================================
# Pure Python AES-128 + CFB-128 + PBKDF2-HMAC-SHA1 (frp V1 control channel)
# ===========================================================================
_SBOX = bytes(
    (
        0x63,
        0x7C,
        0x77,
        0x7B,
        0xF2,
        0x6B,
        0x6F,
        0xC5,
        0x30,
        0x01,
        0x67,
        0x2B,
        0xFE,
        0xD7,
        0xAB,
        0x76,
        0xCA,
        0x82,
        0xC9,
        0x7D,
        0xFA,
        0x59,
        0x47,
        0xF0,
        0xAD,
        0xD4,
        0xA2,
        0xAF,
        0x9C,
        0xA4,
        0x72,
        0xC0,
        0xB7,
        0xFD,
        0x93,
        0x26,
        0x36,
        0x3F,
        0xF7,
        0xCC,
        0x34,
        0xA5,
        0xE5,
        0xF1,
        0x71,
        0xD8,
        0x31,
        0x15,
        0x04,
        0xC7,
        0x23,
        0xC3,
        0x18,
        0x96,
        0x05,
        0x9A,
        0x07,
        0x12,
        0x80,
        0xE2,
        0xEB,
        0x27,
        0xB2,
        0x75,
        0x09,
        0x83,
        0x2C,
        0x1A,
        0x1B,
        0x6E,
        0x5A,
        0xA0,
        0x52,
        0x3B,
        0xD6,
        0xB3,
        0x29,
        0xE3,
        0x2F,
        0x84,
        0x53,
        0xD1,
        0x00,
        0xED,
        0x20,
        0xFC,
        0xB1,
        0x5B,
        0x6A,
        0xCB,
        0xBE,
        0x39,
        0x4A,
        0x4C,
        0x58,
        0xCF,
        0xD0,
        0xEF,
        0xAA,
        0xFB,
        0x43,
        0x4D,
        0x33,
        0x85,
        0x45,
        0xF9,
        0x02,
        0x7F,
        0x50,
        0x3C,
        0x9F,
        0xA8,
        0x51,
        0xA3,
        0x40,
        0x8F,
        0x92,
        0x9D,
        0x38,
        0xF5,
        0xBC,
        0xB6,
        0xDA,
        0x21,
        0x10,
        0xFF,
        0xF3,
        0xD2,
        0xCD,
        0x0C,
        0x13,
        0xEC,
        0x5F,
        0x97,
        0x44,
        0x17,
        0xC4,
        0xA7,
        0x7E,
        0x3D,
        0x64,
        0x5D,
        0x19,
        0x73,
        0x60,
        0x81,
        0x4F,
        0xDC,
        0x22,
        0x2A,
        0x90,
        0x88,
        0x46,
        0xEE,
        0xB8,
        0x14,
        0xDE,
        0x5E,
        0x0B,
        0xDB,
        0xE0,
        0x32,
        0x3A,
        0x0A,
        0x49,
        0x06,
        0x24,
        0x5C,
        0xC2,
        0xD3,
        0xAC,
        0x62,
        0x91,
        0x95,
        0xE4,
        0x79,
        0xE7,
        0xC8,
        0x37,
        0x6D,
        0x8D,
        0xD5,
        0x4E,
        0xA9,
        0x6C,
        0x56,
        0xF4,
        0xEA,
        0x65,
        0x7A,
        0xAE,
        0x08,
        0xBA,
        0x78,
        0x25,
        0x2E,
        0x1C,
        0xA6,
        0xB4,
        0xC6,
        0xE8,
        0xDD,
        0x74,
        0x1F,
        0x4B,
        0xBD,
        0x8B,
        0x8A,
        0x70,
        0x3E,
        0xB5,
        0x66,
        0x48,
        0x03,
        0xF6,
        0x0E,
        0x61,
        0x35,
        0x57,
        0xB9,
        0x86,
        0xC1,
        0x1D,
        0x9E,
        0xE1,
        0xF8,
        0x98,
        0x11,
        0x69,
        0xD9,
        0x8E,
        0x94,
        0x9B,
        0x1E,
        0x87,
        0xE9,
        0xCE,
        0x55,
        0x28,
        0xDF,
        0x8C,
        0xA1,
        0x89,
        0x0D,
        0xBF,
        0xE6,
        0x42,
        0x68,
        0x41,
        0x99,
        0x2D,
        0x0F,
        0xB0,
        0x54,
        0xBB,
        0x16,
    )
)
_INV_SBOX = bytearray(256)
for _index, _value in enumerate(_SBOX):
    _INV_SBOX[_value] = _index
_INV_SBOX_BYTES = bytes(_INV_SBOX)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(value: int) -> int:
    value <<= 1
    if value & 0x100:
        value ^= 0x11B
    return value & 0xFF


def _gmul(a: int, b: int) -> int:
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = _xtime(a)
        b >>= 1
    return result


def _expand_key(key: bytes) -> list[bytes]:
    """Expand one 16-byte AES-128 key into 11 round keys."""
    if len(key) != 16:
        raise ValueError("AES-128 key must be 16 bytes")
    words: list[list[int]] = [list(key[offset : offset + 4]) for offset in range(0, 16, 4)]
    for index in range(4, 44):
        temp = list(words[index - 1])
        if index % 4 == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[byte] for byte in temp]
            temp[0] ^= _RCON[index // 4 - 1]
        base = words[index - 4]
        words.append([base[pos] ^ temp[pos] for pos in range(4)])
    return [bytes(byte for word in words[4 * r : 4 * r + 4] for byte in word) for r in range(11)]


def _add_round_key(state: list[int], round_key: bytes) -> None:
    for index in range(16):
        state[index] ^= round_key[index]


def _shift_rows(state: list[int]) -> list[int]:
    return [state[row + 4 * ((col + row) % 4)] for col in range(4) for row in range(4)]


def _inv_shift_rows(state: list[int]) -> list[int]:
    return [state[row + 4 * ((col - row) % 4)] for col in range(4) for row in range(4)]


def _mix_columns(state: list[int]) -> None:
    for col in range(4):
        offset = 4 * col
        a0, a1, a2, a3 = state[offset : offset + 4]
        state[offset] = _gmul(a0, 2) ^ _gmul(a1, 3) ^ a2 ^ a3
        state[offset + 1] = a0 ^ _gmul(a1, 2) ^ _gmul(a2, 3) ^ a3
        state[offset + 2] = a0 ^ a1 ^ _gmul(a2, 2) ^ _gmul(a3, 3)
        state[offset + 3] = _gmul(a0, 3) ^ a1 ^ a2 ^ _gmul(a3, 2)


def _inv_mix_columns(state: list[int]) -> None:
    for col in range(4):
        offset = 4 * col
        a0, a1, a2, a3 = state[offset : offset + 4]
        state[offset] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
        state[offset + 1] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
        state[offset + 2] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
        state[offset + 3] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)


def aes128_encrypt_block(key: bytes, block: bytes) -> bytes:
    """Encrypt one 16-byte block with AES-128 (ECB primitive, NIST FIPS 197)."""
    if len(block) != 16:
        raise ValueError("AES block must be 16 bytes")
    round_keys = _expand_key(key)
    state = list(block)
    _add_round_key(state, round_keys[0])
    for round_index in range(1, 10):
        state = [_SBOX[byte] for byte in state]
        state = _shift_rows(state)
        _mix_columns(state)
        _add_round_key(state, round_keys[round_index])
    state = [_SBOX[byte] for byte in state]
    state = _shift_rows(state)
    _add_round_key(state, round_keys[10])
    return bytes(state)


def aes128_decrypt_block(key: bytes, block: bytes) -> bytes:
    """Decrypt one 16-byte block with AES-128 (inverse primitive for vectors/tests)."""
    if len(block) != 16:
        raise ValueError("AES block must be 16 bytes")
    round_keys = _expand_key(key)
    state = list(block)
    _add_round_key(state, round_keys[10])
    for round_index in range(9, 0, -1):
        state = _inv_shift_rows(state)
        state = [_INV_SBOX_BYTES[byte] for byte in state]
        _add_round_key(state, round_keys[round_index])
        _inv_mix_columns(state)
    state = _inv_shift_rows(state)
    state = [_INV_SBOX_BYTES[byte] for byte in state]
    _add_round_key(state, round_keys[0])
    return bytes(state)


class _CFBStream:
    """Continuous CFB-128 stream matching Go crypto/cipher.newCFB semantics.

    A partial write keeps filling the 16-byte feedback register with the next
    ciphertext bytes and reuses the remaining keystream, exactly like Go's
    cfb.outUsed bookkeeping; this makes arbitrary frame/chunk boundaries equal
    to one continuous CFB stream over the control plane.
    """

    def __init__(self, key: bytes, iv: bytes, *, decrypt: bool) -> None:
        if len(key) != 16 or len(iv) != 16:
            raise ValueError("CFB-128 requires a 16-byte key and IV")
        self._key = bytearray(key)
        self._feedback = bytearray(iv)
        self._keystream = b""
        self._position = 16
        self._decrypt = decrypt

    def process(self, data: bytes) -> bytes:
        if not data:
            return b""
        key = bytes(self._key)
        feedback = self._feedback
        keystream = self._keystream
        position = self._position
        out = bytearray(len(data))
        for index, byte in enumerate(data):
            if position >= 16:
                keystream = aes128_encrypt_block(key, bytes(feedback))
                position = 0
            mask = keystream[position]
            if self._decrypt:
                feedback[position] = byte
                out[index] = byte ^ mask
            else:
                cipher_byte = byte ^ mask
                feedback[position] = cipher_byte
                out[index] = cipher_byte
            position += 1
        self._keystream = keystream
        self._position = position
        return bytes(out)

    def close(self) -> None:
        """Best-effort zeroization of mutable key/feedback state."""
        for index in range(len(self._key)):
            self._key[index] = 0
        for index in range(len(self._feedback)):
            self._feedback[index] = 0
        self._keystream = b""


def derive_frp_key(token: str) -> bytes:
    """Derive the V1 control key: PBKDF2-HMAC-SHA1(token, "frp", 64, 16)."""
    return hashlib.pbkdf2_hmac("sha1", token.encode("utf-8"), b"frp", 64, 16)


def privilege_key(token: str, timestamp: int) -> str:
    """Return md5_hex(token + str(timestamp)) used by Login/Ping/NewWorkConn."""
    return hashlib.md5((token + str(int(timestamp))).encode("utf-8")).hexdigest()


def aes128_cfb128_encrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    """One-shot AES-128-CFB128 encryption (no IV prefix; stream semantics)."""
    stream = _CFBStream(key, iv, decrypt=False)
    try:
        return stream.process(data)
    finally:
        stream.close()


def aes128_cfb128_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    """One-shot AES-128-CFB128 decryption (no IV prefix; stream semantics)."""
    stream = _CFBStream(key, iv, decrypt=True)
    try:
        return stream.process(data)
    finally:
        stream.close()


class FrpCipher:
    """V1 control-channel AES-128-CFB cipher with explicit 16-byte IV.

    Writer: generate/accept an IV, send cipher.iv first, then cipher.encrypt(frame)
    for every frame.  Reader: read 16 IV bytes, build FrpCipher(key, iv), then
    cipher.decrypt(chunk) over the continuous ciphertext stream.
    """

    def __init__(self, key: bytes, iv: bytes | None = None) -> None:
        if len(key) != 16:
            raise ValueError("FrpCipher key must be 16 bytes")
        self._iv = secrets.token_bytes(16) if iv is None else bytes(iv)
        if len(self._iv) != 16:
            raise ValueError("FrpCipher IV must be 16 bytes")
        self._encryptor = _CFBStream(key, self._iv, decrypt=False)
        self._decryptor = _CFBStream(key, self._iv, decrypt=True)

    @property
    def iv(self) -> bytes:
        """Return the 16-byte IV for this cipher direction."""
        return self._iv

    def encrypt(self, data: bytes) -> bytes:
        """Encrypt the next chunk (continuous CFB-128; no IV prefix)."""
        return self._encryptor.process(data)

    def decrypt(self, data: bytes) -> bytes:
        """Decrypt the next chunk (continuous CFB-128; no IV prefix)."""
        return self._decryptor.process(data)

    def close(self) -> None:
        """Best-effort zeroization of mutable state."""
        self._encryptor.close()
        self._decryptor.close()


# ===========================================================================
# Frames and control messages
# ===========================================================================
@dataclass(frozen=True, slots=True)
class FrpMessage:
    """One control-plane message (canonical long name + JSON payload)."""

    type: str
    payload: Mapping[str, JsonValue]


def _protocol_error(message: str) -> ServerError:
    return _server_error(FRP_PROTOCOL_ERROR, message)


class FrpProtocol:
    """V1 frame codec: [1B ASCII type][8B BE length][JSON payload]."""

    def encode(self, message: FrpMessage) -> bytes:
        """Encode one message to a V1 frame; rejects unknown types / oversize."""
        name = str(message.type)
        wire = _NAME_TO_WIRE.get(name, name if name in _WIRE_TO_NAME else "")
        if not wire or wire not in _WIRE_TO_NAME:
            raise _protocol_error("unknown control message type")
        if not isinstance(message.payload, Mapping):
            raise _protocol_error("control message payload must be an object")
        try:
            payload = json.dumps(
                dict(message.payload),
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise _protocol_error("control message payload is not JSON serializable") from exc
        if len(payload) > MAX_MESSAGE_LENGTH:
            raise _protocol_error("control message exceeds the V1 length limit")
        return wire.encode("ascii") + struct.pack(">Q", len(payload)) + payload

    def decode(self, data: bytes) -> FrpMessage:
        """Decode exactly one V1 frame; malformed input raises H2-7022."""
        if not isinstance(data, (bytes, bytearray)) or len(data) < 9:
            raise _protocol_error("truncated control frame header")
        raw = bytes(data)
        wire = chr(raw[0])
        name = _WIRE_TO_NAME.get(wire)
        if name is None:
            raise _protocol_error("unknown control message type")
        length = struct.unpack(">Q", raw[1:9])[0]
        if length > MAX_MESSAGE_LENGTH:
            raise _protocol_error("control message exceeds the V1 length limit")
        if len(raw) != 9 + length:
            raise _protocol_error("control frame length mismatch")
        body = raw[9:]
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise _protocol_error("invalid control message JSON") from exc
        if not isinstance(payload, dict):
            raise _protocol_error("control message JSON must be an object")
        return FrpMessage(type=name, payload=payload)


class FrpConnectionClosed(Exception):
    """Raised when a peer closes a transport/stream while a frame is expected."""


async def _read_exact(reader: Any, count: int) -> bytes:
    """Read exactly count bytes from a stream-like reader or raise closed."""
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        chunk = await reader.read(remaining)
        if not chunk:
            raise FrpConnectionClosed("connection closed")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


async def _read_stream_frame(reader: Any) -> FrpMessage:
    """Read one plaintext V1 frame from an async reader (yamux stream/tcp)."""
    header = await _read_exact(reader, 9)
    length = struct.unpack(">Q", header[1:9])[0]
    if length > MAX_MESSAGE_LENGTH:
        raise _protocol_error("control message exceeds the V1 length limit")
    body = await _read_exact(reader, length) if length else b""
    return FrpProtocol().decode(header + body)


async def _write_stream_frame(writer: Any, message: FrpMessage) -> None:
    """Write one plaintext V1 frame to an async writer (yamux stream/stream writer)."""
    await writer.write(FrpProtocol().encode(message))


def udp_packet_mapping(payload: bytes, address: tuple[str, int]) -> dict[str, Any]:
    """Build one V1 UDP frame payload: {c: base64 data, r: {IP, Port, Zone}}."""
    return {
        "c": base64.b64encode(payload).decode("ascii"),
        "r": {"IP": address[0], "Port": int(address[1]), "Zone": ""},
    }


def udp_datagram_frame(payload: bytes, address: tuple[str, int]) -> bytes:
    """Encode one UDP tunnel frame and enforce the V1 7600B/10240B limits."""
    if len(payload) > MAX_UDP_PAYLOAD:
        raise _protocol_error("udp payload exceeds the V1 7600B limit")
    frame = FrpProtocol().encode(
        FrpMessage(type="udpPacket", payload=udp_packet_mapping(payload, address))
    )
    if len(frame) > MAX_MESSAGE_LENGTH:
        raise _protocol_error("udp frame exceeds the V1 10240B limit")
    return frame


def parse_udp_address(value: object) -> tuple[str, int] | None:
    """Parse the r/l address object from a V1 UDP packet."""
    if not isinstance(value, Mapping):
        return None
    host = value.get("IP")
    port = value.get("Port")
    if not isinstance(host, str) or not host or not _is_int(port) or not 1 <= port <= 65535:
        return None
    return host, int(port)


class _ControlChannel:
    """Encrypted V1 control channel over one yamux stream (post-login)."""

    def __init__(self, stream: YamuxStream, key: bytes) -> None:
        self._stream = stream
        self._protocol = FrpProtocol()
        self._key = bytearray(key)
        self._writer_cipher: FrpCipher | None = None
        self._reader_cipher: FrpCipher | None = None
        self._reader_iv_pending = bytearray()
        self._plain = bytearray()
        self._sent_iv = False

    async def send(self, message: FrpMessage) -> None:
        """Encrypt and send one control frame (first write carries the IV)."""
        frame = self._protocol.encode(message)
        if self._writer_cipher is None:
            self._writer_cipher = FrpCipher(bytes(self._key))
        ciphertext = self._writer_cipher.encrypt(frame)
        if not self._sent_iv:
            self._sent_iv = True
            await self._stream.write(self._writer_cipher.iv + ciphertext)
        else:
            await self._stream.write(ciphertext)

    async def read(self) -> FrpMessage:
        """Read, decrypt and decode one control frame."""
        while True:
            parsed = self._try_parse()
            if parsed is not None:
                return parsed
            chunk = await self._stream.read(4096)
            if not chunk:
                raise FrpConnectionClosed("control stream closed")
            if self._reader_cipher is None:
                self._reader_iv_pending.extend(chunk)
                if len(self._reader_iv_pending) < 16:
                    continue
                iv = bytes(self._reader_iv_pending[:16])
                del self._reader_iv_pending[:16]
                self._reader_cipher = FrpCipher(bytes(self._key), iv=iv)
                chunk = bytes(self._reader_iv_pending)
                self._reader_iv_pending.clear()
                if not chunk:
                    continue
            self._plain.extend(self._reader_cipher.decrypt(chunk))

    def _try_parse(self) -> FrpMessage | None:
        if len(self._plain) < 9:
            return None
        length = struct.unpack(">Q", bytes(self._plain[1:9]))[0]
        if length > MAX_MESSAGE_LENGTH:
            raise _protocol_error("control message exceeds the V1 length limit")
        total = 9 + length
        if len(self._plain) < total:
            return None
        frame = bytes(self._plain[:total])
        del self._plain[:total]
        return self._protocol.decode(frame)

    def close(self) -> None:
        """Best-effort zeroization of the control cipher state."""
        if self._writer_cipher is not None:
            self._writer_cipher.close()
        if self._reader_cipher is not None:
            self._reader_cipher.close()
        for index in range(len(self._key)):
            self._key[index] = 0
        self._plain.clear()


# ===========================================================================
# yamux subset (client side: opens odd streams; no server-initiated streams)
# ===========================================================================
def encode_yamux_frame(
    frame_type: int,
    flags: int,
    stream_id: int,
    value: int,
    data: bytes = b"",
) -> bytes:
    """Encode one 12-byte yamux header plus optional DATA payload."""
    header = struct.pack(">BBHII", 0, frame_type, flags, stream_id, value)
    return header + data if data else header


def decode_yamux_header(header: bytes) -> tuple[int, int, int, int, int]:
    """Decode a 12-byte yamux header into (version, type, flags, stream_id, value)."""
    if len(header) != 12:
        raise _protocol_error("invalid yamux header length")
    version, frame_type, flags, stream_id, value = struct.unpack(">BBHII", header)
    return version, frame_type, flags, stream_id, value


class YamuxStream:
    """One yamux stream exposed to proxies/control (read/write/close subset)."""

    def __init__(self, session: YamuxSession, stream_id: int) -> None:
        self._session = session
        self.stream_id = stream_id
        self._send_window = YAMUX_INITIAL_SEND_WINDOW
        self._window_event = asyncio.Event()
        self._data_event = asyncio.Event()
        self._ack_event = asyncio.Event()
        self._buffer = bytearray()
        self._pending_window = 0
        self._remote_closed = False
        self._local_closed = False
        self._reset = False
        self._overflowed = False
        self._ack_value = 0

    @property
    def closed(self) -> bool:
        return self._reset or (self._local_closed and self._remote_closed)

    async def wait_open(self, timeout: float = STREAM_OPEN_TIMEOUT) -> None:
        """Wait for the peer WND ACK that opens the stream."""
        try:
            await asyncio.wait_for(self._ack_event.wait(), timeout=timeout)
        except TimeoutError as exc:
            raise _server_error(FRP_TUNNEL_CLOSED, "yamux stream open timed out") from exc
        if self._reset:
            raise _server_error(FRP_TUNNEL_CLOSED, "yamux stream reset before open")

    async def read(self, n: int) -> bytes:
        """Read up to n bytes; b"" means remote EOF/reset."""
        if n <= 0:
            return b""
        while True:
            if self._buffer:
                data = bytes(self._buffer[:n])
                del self._buffer[: len(data)]
                self._session._buffered_total = max(0, self._session._buffered_total - len(data))
                await self._consume_window(len(data))
                return data
            if self._remote_closed or self._reset or self._session.closed:
                return b""
            self._data_event.clear()
            if self._buffer or self._remote_closed or self._reset or self._session.closed:
                continue
            await self._data_event.wait()

    async def write(self, data: bytes) -> None:
        """Write bytes as DATA chunks, honoring the peer's 6MiB window."""
        if not data:
            return
        view = memoryview(data)
        while view:
            if self._reset or self._local_closed or self._session.closed:
                raise _server_error(FRP_TUNNEL_CLOSED, "yamux stream is closed")
            if self._send_window <= 0:
                self._window_event.clear()
                if self._send_window <= 0:
                    await self._window_event.wait()
                continue
            size = min(len(view), self._send_window, YAMUX_DATA_CHUNK)
            chunk = bytes(view[:size])
            self._send_window -= size
            await self._session._send_frame(YAMUX_TYPE_DATA, 0, self.stream_id, size, chunk)
            view = view[size:]

    async def close_write(self) -> None:
        """Half-close the write side (WND FIN); idempotent."""
        if self._local_closed:
            return
        self._local_closed = True
        with contextlib.suppress(Exception):
            await self._session._send_frame(
                YAMUX_TYPE_WINDOW_UPDATE, YAMUX_FLAG_FIN, self.stream_id, 0
            )
        self._maybe_forget()

    async def close(self) -> None:
        """Close the stream (FIN) and release it when both sides are closed."""
        await self.close_write()
        self._data_event.set()
        self._window_event.set()
        self._maybe_forget()

    def reset(self) -> None:
        """Mark stream reset locally and wake blocked readers/writers."""
        self._reset = True
        if self._buffer:
            self._session._buffered_total = max(
                0, self._session._buffered_total - len(self._buffer)
            )
            self._buffer.clear()
        self._data_event.set()
        self._window_event.set()
        self._ack_event.set()

    def _overflow(self) -> None:
        """Drop buffered receive bytes after exceeding the buffer cap (23 P3-1)."""
        self._overflowed = True
        self._reset = True
        if self._buffer:
            self._session._buffered_total = max(
                0, self._session._buffered_total - len(self._buffer)
            )
            self._buffer.clear()
        self._data_event.set()
        self._window_event.set()
        self._ack_event.set()

    async def _consume_window(self, consumed: int) -> None:
        self._pending_window += consumed
        if self._pending_window <= 0:
            return
        if (
            self._pending_window >= YAMUX_WINDOW_UPDATE_THRESHOLD
            or not self._buffer
            or self._remote_closed
        ):
            delta = self._pending_window
            self._pending_window = 0
            with contextlib.suppress(Exception):
                await self._session._send_frame(YAMUX_TYPE_WINDOW_UPDATE, 0, self.stream_id, delta)

    def _on_ack(self, value: int) -> None:
        if not self._ack_event.is_set():
            self._ack_value = value
            if value > 0:
                self._send_window = max(self._send_window, value)
            self._window_event.set()
            self._ack_event.set()
        else:
            self._send_window += value
            self._window_event.set()

    def _on_window(self, delta: int) -> None:
        if delta <= 0:
            return
        self._send_window += delta
        self._window_event.set()

    def _on_data(self, data: bytes) -> bool:
        """Buffer inbound DATA; returns False when a cap was exceeded.

        Bounds per-stream and per-session receive memory (peer window alone could
        otherwise pin up to 6MiB per work conn).  On overflow the stream is reset
        and its buffered bytes are dropped instead of growing without bound.
        """
        if self._reset or self._session.closed:
            return True
        if (
            len(self._buffer) + len(data) > YAMUX_MAX_STREAM_BUFFER
            or self._session._buffered_total + len(data) > YAMUX_MAX_TOTAL_BUFFER
        ):
            self._overflow()
            return False
        self._buffer.extend(data)
        self._session._buffered_total += len(data)
        self._data_event.set()
        return True

    def _on_fin(self) -> None:
        self._remote_closed = True
        self._data_event.set()
        self._maybe_forget()

    def _on_reset(self) -> None:
        self.reset()
        self._maybe_forget()

    def _maybe_forget(self) -> None:
        if self._local_closed and (self._remote_closed or self._reset):
            self._session._forget_stream(self.stream_id)


class YamuxSession:
    """Client-side yamux subset: control stream + one stream per work conn."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        keepalive_interval: float = YAMUX_KEEPALIVE_INTERVAL,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._keepalive_interval = keepalive_interval
        self._streams: dict[int, YamuxStream] = {}
        self._buffered_total = 0
        self.overflow_resets = 0
        self._next_stream_id = 1
        self._write_lock = asyncio.Lock()
        self._closed = False
        self._error: ServerError | None = None
        self._closed_event = asyncio.Event()
        self._reader_task: asyncio.Task[None] | None = None
        self._keepalive_task: asyncio.Task[None] | None = None
        self._ping_counter = 0

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def error(self) -> ServerError | None:
        return self._error

    async def start(self) -> None:
        """Start the reader and keepalive tasks."""
        self._reader_task = asyncio.create_task(self._reader_loop(), name="frp-yamux-reader")
        self._keepalive_task = asyncio.create_task(
            self._keepalive_loop(), name="frp-yamux-keepalive"
        )

    async def open_stream(self) -> YamuxStream:
        """Open one client-initiated odd stream and wait for the peer ACK."""
        if self._closed:
            raise _server_error(FRP_TUNNEL_CLOSED, "yamux session is closed")
        stream_id = self._next_stream_id
        self._next_stream_id += 2
        stream = YamuxStream(self, stream_id)
        self._streams[stream_id] = stream
        try:
            await self._send_frame(
                YAMUX_TYPE_WINDOW_UPDATE, YAMUX_FLAG_SYN, stream_id, YAMUX_INITIAL_SYN_DELTA
            )
            await stream.wait_open()
        except BaseException:
            self._forget_stream(stream_id)
            raise
        return stream

    async def close(self) -> None:
        """Close the session, streams and underlying transport (idempotent)."""
        if self._closed:
            return
        self._closed = True
        self._closed_event.set()
        for task in (self._keepalive_task, self._reader_task):
            if task is not None and not task.done():
                task.cancel()
        for stream in list(self._streams.values()):
            stream.reset()
        self._streams.clear()
        self._buffered_total = 0
        with contextlib.suppress(Exception):
            self._writer.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self._writer.wait_closed(), timeout=2.0)
        for task in (self._keepalive_task, self._reader_task):
            if task is not None and task is not asyncio.current_task():
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    async def _send_frame(
        self,
        frame_type: int,
        flags: int,
        stream_id: int,
        value: int,
        data: bytes = b"",
    ) -> None:
        if self._closed:
            raise _server_error(FRP_TUNNEL_CLOSED, "yamux session is closed")
        frame = encode_yamux_frame(frame_type, flags, stream_id, value, data)
        try:
            async with self._write_lock:
                if self._closed:
                    raise _server_error(FRP_TUNNEL_CLOSED, "yamux session is closed")
                self._writer.write(frame)
                await self._writer.drain()
        except (ConnectionError, OSError) as exc:
            raise _server_error(FRP_TUNNEL_CLOSED, "yamux transport write failed") from exc

    def _forget_stream(self, stream_id: int) -> None:
        self._streams.pop(stream_id, None)

    async def _keepalive_loop(self) -> None:
        try:
            while not self._closed:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(
                        self._closed_event.wait(), timeout=self._keepalive_interval
                    )
                if self._closed:
                    return
                opaque = self._ping_counter
                self._ping_counter += 1
                await self._send_frame(YAMUX_TYPE_PING, YAMUX_FLAG_SYN, 0, opaque)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - keepalive failures surface via the reader
            return

    async def _reader_loop(self) -> None:
        try:
            while not self._closed:
                header = await _read_exact(self._reader, 12)
                version, frame_type, flags, stream_id, value = decode_yamux_header(header)
                if version != 0:
                    raise _protocol_error("unsupported yamux version")
                if frame_type == YAMUX_TYPE_DATA:
                    if value > YAMUX_MAX_DATA:
                        raise _protocol_error("yamux DATA frame exceeds the inbound limit")
                    payload = await _read_exact(self._reader, value) if value else b""
                    stream = self._streams.get(stream_id)
                    if stream is not None and not stream._on_data(payload):
                        self.overflow_resets += 1
                        self._forget_stream(stream_id)
                        with contextlib.suppress(Exception):
                            await self._send_frame(
                                YAMUX_TYPE_WINDOW_UPDATE, YAMUX_FLAG_RST, stream_id, 0
                            )
                elif frame_type == YAMUX_TYPE_WINDOW_UPDATE:
                    stream = self._streams.get(stream_id)
                    if stream is None:
                        if flags & YAMUX_FLAG_SYN and stream_id:
                            with contextlib.suppress(Exception):
                                await self._send_frame(
                                    YAMUX_TYPE_WINDOW_UPDATE, YAMUX_FLAG_RST, stream_id, 0
                                )
                        continue
                    if flags & YAMUX_FLAG_RST:
                        stream._on_reset()
                    elif flags & YAMUX_FLAG_FIN:
                        stream._on_fin()
                        if flags & YAMUX_FLAG_ACK:
                            stream._on_ack(value)
                    elif flags & YAMUX_FLAG_ACK:
                        stream._on_ack(value)
                    elif flags & YAMUX_FLAG_SYN:
                        if stream_id:
                            with contextlib.suppress(Exception):
                                await self._send_frame(
                                    YAMUX_TYPE_WINDOW_UPDATE, YAMUX_FLAG_RST, stream_id, 0
                                )
                    else:
                        stream._on_window(value)
                elif frame_type == YAMUX_TYPE_PING:
                    if flags & YAMUX_FLAG_SYN:
                        with contextlib.suppress(Exception):
                            await self._send_frame(YAMUX_TYPE_PING, YAMUX_FLAG_ACK, 0, value)
                elif frame_type == YAMUX_TYPE_GOAWAY:
                    raise _server_error(FRP_TUNNEL_CLOSED, "yamux goaway received")
                else:
                    raise _protocol_error("unknown yamux frame type")
        except FrpConnectionClosed:
            pass
        except ServerError as exc:
            self._error = exc
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - transport errors map to tunnel closed
            self._error = _server_error(FRP_TUNNEL_CLOSED, "yamux transport failed")
        finally:
            self._closed = True
            self._closed_event.set()
            for stream in list(self._streams.values()):
                stream.reset()
            self._streams.clear()
            self._buffered_total = 0


# ===========================================================================
# Client-side configuration view / validation (no config.py import)
# ===========================================================================
@dataclass(frozen=True, slots=True)
class ClientTlsConfig:
    """Minimal read-only TLS view constructed from the control file."""

    enable: builtins.bool
    ca: str | None = None
    server_name: str | None = None
    verify: builtins.bool = False


@dataclass(frozen=True, slots=True)
class ClientProxySpec:
    """Minimal read-only proxy view constructed from the control file."""

    name: str
    type: Literal["tcp", "udp", "http", "https"]
    local_host: str
    local_port: int
    remote_port: int | None = None
    custom_domains: tuple[str, ...] = ()
    enabled: builtins.bool = True


@dataclass(frozen=True, slots=True)
class ClientConfig:
    """Minimal read-only config view (never carries tokenRef/token)."""

    server_addr: str
    server_port: int
    tls: ClientTlsConfig
    transport: Literal["tcp"] = "tcp"
    log_level: str | None = None
    proxies: tuple[ClientProxySpec, ...] = ()


def _plain_host(value: object, *, maximum: int) -> bool:
    if not isinstance(value, str) or not value or len(value) > maximum:
        return False
    if _WHITESPACE_RE.search(value):
        return False
    if "://" in value or "/" in value or "\\" in value:
        return False
    if value.startswith("[") or value.endswith("]"):
        return False
    if value.count(":") == 1 and not _IPV4_RE.match(value):
        return False
    return True


def _validate_domain(raw: object) -> str:
    if not isinstance(raw, str) or not raw or raw != raw.strip() or _WHITESPACE_RE.search(raw):
        raise _server_error(FRP_CONFIG_INVALID, "invalid customDomains entry")
    if "://" in raw or "/" in raw or ":" in raw or raw.endswith(".") or raw.startswith("."):
        raise _server_error(FRP_CONFIG_INVALID, "invalid customDomains entry")
    value = raw.lower()
    if len(value) > MAX_DOMAIN_LENGTH:
        raise _server_error(FRP_CONFIG_INVALID, "customDomains entry is too long")
    labels = value.split(".")
    if value.startswith("*."):
        labels = labels[1:]
        if len(labels) < 2:
            raise _server_error(FRP_CONFIG_INVALID, "wildcard customDomains need a parent domain")
    if not labels or any(not _DOMAIN_LABEL_RE.match(label) for label in labels):
        raise _server_error(FRP_CONFIG_INVALID, "invalid customDomains entry")
    return value


def config_from_control(config: object) -> ClientConfig:
    """Validate the non-secret config section of control-g{generation}.json."""
    if not isinstance(config, Mapping):
        raise _server_error(FRP_CONFIG_INVALID, "control config must be an object")
    mapping: Mapping[str, Any] = config
    allowed = {"serverAddr", "serverPort", "tls", "transport", "logLevel", "proxies"}
    unknown = set(mapping) - allowed
    if unknown:
        raise _server_error(FRP_CONFIG_INVALID, "unknown control config field")
    if "tokenRef" in mapping or "token" in mapping:
        raise _server_error(FRP_CONFIG_INVALID, "control config must not contain tokenRef/token")
    server_addr = mapping.get("serverAddr")
    if not _plain_host(server_addr, maximum=MAX_SERVER_ADDR):
        raise _server_error(FRP_CONFIG_INVALID, "invalid serverAddr")
    server_port = mapping.get("serverPort")
    if not _is_int(server_port) or not 1 <= server_port <= 65535:
        raise _server_error(FRP_CONFIG_INVALID, "invalid serverPort")
    tls_raw = mapping.get("tls")
    if not isinstance(tls_raw, Mapping):
        raise _server_error(FRP_CONFIG_INVALID, "tls is required")
    tls_map: Mapping[str, Any] = tls_raw
    if set(tls_map) - {"enable", "ca", "serverName", "verify"}:
        raise _server_error(FRP_CONFIG_INVALID, "unknown tls field")
    tls_enable = tls_map.get("enable")
    if not isinstance(tls_enable, bool):
        raise _server_error(FRP_CONFIG_INVALID, "tls.enable must be boolean")
    ca = tls_map.get("ca")
    if ca is not None and (not isinstance(ca, str) or not ca.strip() or "-----BEGIN" in ca):
        raise _server_error(FRP_CONFIG_INVALID, "invalid tls.ca")
    server_name = tls_map.get("serverName")
    if server_name is not None and not _plain_host(server_name, maximum=MAX_DOMAIN_LENGTH):
        raise _server_error(FRP_CONFIG_INVALID, "invalid tls.serverName")
    tls_verify = tls_map.get("verify", False)
    if not isinstance(tls_verify, bool):
        raise _server_error(FRP_CONFIG_INVALID, "tls.verify must be boolean")
    transport = mapping.get("transport", "tcp")
    if transport != "tcp":
        raise _server_error(FRP_CONFIG_INVALID, "transport must be tcp")
    log_level = mapping.get("logLevel")
    if log_level is not None and log_level not in ("DEBUG", "INFO", "WARN", "ERROR"):
        raise _server_error(FRP_CONFIG_INVALID, "invalid logLevel")
    proxies_raw = mapping.get("proxies")
    if not isinstance(proxies_raw, list) or len(proxies_raw) > MAX_PROXIES:
        raise _server_error(FRP_CONFIG_INVALID, f"proxies must contain 0..{MAX_PROXIES} entries")
    names: set[str] = set()
    ports: set[int] = set()
    domains_by_type: dict[str, set[str]] = {"http": set(), "https": set()}
    proxies: list[ClientProxySpec] = []
    for item in proxies_raw:
        if not isinstance(item, Mapping):
            raise _server_error(FRP_CONFIG_INVALID, "proxy entry must be an object")
        proxy_map: Mapping[str, Any] = item
        if set(proxy_map) - {
            "name",
            "type",
            "localHost",
            "localPort",
            "remotePort",
            "customDomains",
            "enabled",
        }:
            raise _server_error(FRP_CONFIG_INVALID, "unknown proxy field")
        name = proxy_map.get("name")
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name) or name in names:
            raise _server_error(FRP_CONFIG_INVALID, "invalid or duplicate proxy name")
        names.add(name)
        proxy_type = proxy_map.get("type")
        if proxy_type not in ("tcp", "udp", "http", "https"):
            raise _server_error(FRP_CONFIG_INVALID, "invalid proxy type")
        local_host = proxy_map.get("localHost")
        if not _plain_host(local_host, maximum=MAX_LOCAL_HOST):
            raise _server_error(FRP_CONFIG_INVALID, "invalid localHost")
        local_port = proxy_map.get("localPort")
        if not _is_int(local_port) or not 1 <= local_port <= 65535:
            raise _server_error(FRP_CONFIG_INVALID, "invalid localPort")
        remote_port: int | None = None
        proxy_domains: list[str] = []
        remote_raw = proxy_map.get("remotePort")
        domains_raw = proxy_map.get("customDomains")
        if proxy_type in ("tcp", "udp"):
            if not _is_int(remote_raw) or not 1 <= remote_raw <= 65535 or remote_raw in ports:
                raise _server_error(FRP_CONFIG_INVALID, "invalid or duplicate remotePort")
            ports.add(int(remote_raw))
            remote_port = int(remote_raw)
            if domains_raw not in (None, []):
                raise _server_error(
                    FRP_CONFIG_INVALID, "customDomains is only valid for http/https"
                )
        else:
            if remote_raw is not None:
                raise _server_error(
                    FRP_CONFIG_INVALID, "http/https proxies must not set remotePort"
                )
            if not isinstance(domains_raw, list) or not 1 <= len(domains_raw) <= MAX_CUSTOM_DOMAINS:
                raise _server_error(
                    FRP_CONFIG_INVALID, "http/https proxies require 1..8 customDomains"
                )
            domain_group = domains_by_type[proxy_type]
            for entry in domains_raw:
                domain = _validate_domain(entry)
                if domain in domain_group:
                    raise _server_error(FRP_CONFIG_INVALID, "duplicate customDomain")
                domain_group.add(domain)
                proxy_domains.append(domain)
        enabled_raw = proxy_map.get("enabled", True)
        if not isinstance(enabled_raw, bool):
            raise _server_error(FRP_CONFIG_INVALID, "invalid proxy enabled")
        proxy_type_literal: Literal["tcp", "udp", "http", "https"] = proxy_type
        proxies.append(
            ClientProxySpec(
                name=name,
                type=proxy_type_literal,
                local_host=local_host,
                local_port=int(local_port),
                remote_port=remote_port,
                custom_domains=tuple(proxy_domains),
                enabled=enabled_raw,
            )
        )
    return ClientConfig(
        server_addr=server_addr,
        server_port=int(server_port),
        tls=ClientTlsConfig(enable=tls_enable, ca=ca, server_name=server_name, verify=tls_verify),
        transport="tcp",
        log_level=log_level,
        proxies=tuple(proxies),
    )


# ===========================================================================
# Sanitization helpers
# ===========================================================================
def _sanitize_text(value: object, *, token: str = "", limit: int = MAX_LOG_MESSAGE) -> str:
    """Redact token/Bearer/PEM-like/path text and bound one log/error message."""
    text = str(value)
    if token:
        text = text.replace(token, "[redacted]")
    text = _PEM_RE.sub("[redacted-pem]", text)
    text = _AUTH_RE.sub(r"\1[redacted]", text)
    text = _BEARER_RE.sub("Bearer [redacted]", text)
    text = _TOKEN_VALUE_RE.sub(r"\1[redacted]", text)
    text = _PATH_RE.sub("<path>", text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = text.strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def _clip(value: object, limit: int) -> str:
    text = str(value)
    if len(text) <= limit:
        return text
    if limit <= 1:
        return text[:limit]
    return text[: limit - 1] + "…"


def _unlink(path: Path | None) -> None:
    if path is None:
        return
    with contextlib.suppress(OSError):
        path.unlink()


def _resolve_ca_path(ca: str | None, runtime_path: Path) -> Path | None:
    """Resolve a configured tls.ca path exactly like the parent (23 P3-7).

    Relative paths resolve against the framework root derived from the runtime
    path (<root>/project/sys/var/run/frp/runtime-g{gen}.json); absolute paths are
    used as-is.  Never prefers a same-named file under the child's cwd, so parent
    validation and child loading always read the same file.
    """
    if ca is None:
        return None
    candidate = Path(ca)
    if candidate.is_absolute():
        return candidate
    parents = runtime_path.resolve().parents
    if len(parents) > 5:
        return parents[5] / candidate
    return candidate


# ===========================================================================
# Proxy layer
# ===========================================================================
def _half_close_writer(writer: asyncio.StreamWriter) -> None:
    """Best-effort TCP write-half close for proxy streams."""
    with contextlib.suppress(Exception):
        if writer.can_write_eof():
            writer.write_eof()
        else:
            writer.close()


async def _copy_stream_to_local(stream: YamuxStream, writer: asyncio.StreamWriter) -> None:
    while True:
        data = await stream.read(TCP_STREAM_CHUNK)
        if not data:
            break
        writer.write(data)
        await writer.drain()
    _half_close_writer(writer)


async def _copy_local_to_stream(stream: YamuxStream, reader: asyncio.StreamReader) -> None:
    while True:
        data = await reader.read(TCP_STREAM_CHUNK)
        if not data:
            break
        await stream.write(data)
    await stream.close_write()


async def _pump_tcp(
    stream: YamuxStream,
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    half_close_timeout: float = PROXY_HALF_CLOSE_TIMEOUT,
) -> None:
    """Bidirectional raw byte pump for TCP/HTTP work connections."""
    to_local = asyncio.create_task(_copy_stream_to_local(stream, writer))
    to_remote = asyncio.create_task(_copy_local_to_stream(stream, reader))
    try:
        done, pending = await asyncio.wait(
            {to_local, to_remote}, return_when=asyncio.FIRST_EXCEPTION
        )
        failure: BaseException | None = None
        for task in done:
            exc = task.exception()
            if exc is not None:
                failure = exc
                break
        if failure is None and pending:
            await asyncio.wait(pending, timeout=half_close_timeout)
        if failure is not None:
            raise failure
    finally:
        for task in (to_local, to_remote):
            if not task.done():
                task.cancel()
        await asyncio.gather(to_local, to_remote, return_exceptions=True)


class _UdpLocalProtocol(asyncio.DatagramProtocol):
    """Datagram protocol for one client-side UDP session to the local service."""

    def __init__(
        self,
        on_datagram: Callable[[bytes], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        self._on_datagram = on_datagram
        self._on_error = on_error
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        if isinstance(transport, asyncio.DatagramTransport):
            self.transport = transport

    def datagram_received(self, data: bytes, addr: object) -> None:
        del addr
        self._on_datagram(data)

    def error_received(self, exc: Exception) -> None:
        self._on_error(exc)

    def connection_lost(self, exc: Exception | None) -> None:
        del exc


class FrpProxy(ABC):
    """Base class for one proxy (register/unregister/handle work conns)."""

    def __init__(self, client: FrpClient, spec: ClientProxySpec) -> None:
        self.client = client
        self.spec = spec
        self.name = spec.name
        self.state = PROXY_STATE_PENDING
        self.last_error: str | None = None
        self.remote_addr: str | None = None

    def _proxy_payload(self) -> dict[str, Any]:
        raise NotImplementedError

    def snapshot(self) -> dict[str, Any]:
        """Return the bounded proxy state entry for runtime/temp/API."""
        return {
            "state": self.state,
            "remotePort": self.spec.remote_port,
            "customDomains": [_clip(item, 63) for item in list(self.spec.custom_domains)[:2]],
            "lastError": None if not self.last_error else _clip(self.last_error, 120),
        }

    def _mark_error(self, code: str, message: str, *, log_event: str = "proxy_error") -> None:
        self.last_error = _clip(f"{code}: {message}", 160)
        self.client._log("WARN", log_event, f"proxy {self.name}: {self.last_error}")
        self.client._write_runtime()

    async def register(self) -> None:
        """Send newProxy and await newProxyResp; raises H2-7023 on rejection."""
        assert isinstance(self, FrpProxy)
        session = self.client._session
        if session is None:
            raise _server_error(FRP_TUNNEL_CLOSED, "not connected")
        self.state = PROXY_STATE_PENDING
        self.last_error = None
        try:
            response = await self.client._send_new_proxy(session, self.spec, self._proxy_payload())
        except ServerError as exc:
            self.state = PROXY_STATE_FAILED
            self.last_error = _clip(f"{exc.code}: {exc}", 160)
            self.client._log(
                "ERROR", "proxy_register_fail", f"proxy {self.name} register failed: {exc.code}"
            )
            self.client._write_runtime()
            raise
        self.state = PROXY_STATE_REGISTERED
        self.remote_addr = str(response.get("remote_addr", "") or "")
        self.last_error = None
        self.client._log("INFO", "proxy_register", f"proxy {self.name} registered")
        self.client._write_runtime()

    async def unregister(self) -> None:
        """Best-effort closeProxy notification (fire-and-forget)."""
        session = self.client._session
        if session is not None and not session.closed_event.is_set():
            with contextlib.suppress(Exception):
                await self.client._send_control(
                    session, FrpMessage(type="closeProxy", payload={"proxy_name": self.name})
                )
        self.state = PROXY_STATE_DISABLED

    @abstractmethod
    async def handle_work_conn(self, stream: YamuxStream) -> None:
        """Serve one work connection dispatched by startWorkConn."""


class TcpProxy(FrpProxy):
    """TCP/HTTP raw byte tunnel: remote port/domain -> localHost:localPort."""

    def _proxy_payload(self) -> dict[str, Any]:
        return {
            "proxy_name": self.name,
            "proxy_type": "tcp",
            "remote_port": int(self.spec.remote_port or 0),
        }

    async def handle_work_conn(self, stream: YamuxStream) -> None:
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.spec.local_host, self.spec.local_port),
                timeout=self.client.local_dial_timeout,
            )
        except OSError, TimeoutError:
            self._mark_error(
                FRP_CONNECT_FAILED, "local service unreachable", log_event="local_unreachable"
            )
            with contextlib.suppress(Exception):
                await stream.close()
            return
        if self.last_error and self.last_error.startswith(FRP_CONNECT_FAILED + ":"):
            self.last_error = None
            self.client._write_runtime()
        try:
            await _pump_tcp(
                stream,
                reader,
                writer,
                half_close_timeout=self.client.proxy_half_close_timeout,
            )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - work conn failures stay proxy-local
            self.client._log(
                "DEBUG", "work_conn", f"proxy {self.name}: work conn closed with error"
            )
        finally:
            with contextlib.suppress(Exception):
                writer.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
            with contextlib.suppress(Exception):
                await stream.close()


class HttpProxy(TcpProxy):
    """HTTP proxy: frps vhost routes by Host; client transparently forwards bytes."""

    def _proxy_payload(self) -> dict[str, Any]:
        return {
            "proxy_name": self.name,
            "proxy_type": "http",
            "custom_domains": list(self.spec.custom_domains),
        }


class HttpsProxy(TcpProxy):
    """HTTPS proxy: frps routes TLS connections by SNI; client forwards raw bytes."""

    def _proxy_payload(self) -> dict[str, Any]:
        return {
            "proxy_name": self.name,
            "proxy_type": "https",
            "custom_domains": list(self.spec.custom_domains),
        }


class _UdpWorkConn:
    """Per-work-conn UDP state: its own user sessions and reply queue (23 P3-9)."""

    __slots__ = ("key", "out_queue", "sessions", "closed")

    def __init__(self, key: int, out_queue: asyncio.Queue[bytes]) -> None:
        self.key = key
        self.out_queue = out_queue
        self.sessions: dict[tuple[str, int], dict[str, Any]] = {}
        self.closed = False


class UdpProxy(FrpProxy):
    """UDP proxy over V1 JSON "u" frames on long-lived work conns.

    V1 limits: payload <= 7600 bytes and encoded frame <= 10240 bytes; packets
    over the limit are dropped, counted and logged (never silently truncated).
    The 60s timeout is a client-side per-user idle eviction.  65507B needs V2
    binary-v1 and is out of scope (T9 PARTIAL / Deferred to V2/Post-23).

    Resource bounds (23 P2-3 / P3-9): sessions are owned by the work conn that
    created them (frps 0.72 may keep more than one work conn per UDP proxy, so a
    closing conn only reaps its own mappings), and a proxy-level cap
    `client.udp_max_sessions` (default 128) bounds concurrent local UDP sockets.
    When the cap is reached the least-recently-used session is evicted (counted
    in `capacity_evictions`/`dropped_sessions` and logged as WARN `udp_drop`)
    before admitting a new one, so fd/memory stay bounded under a unique-source
    flood.
    """

    def __init__(self, client: FrpClient, spec: ClientProxySpec) -> None:
        super().__init__(client, spec)
        self.dropped_oversize = 0
        self.dropped_inbound = 0
        self.dropped_replies = 0
        self.dropped_local = 0
        self.dropped_sessions = 0
        self.evicted_sessions = 0
        self.capacity_evictions = 0
        # Sessions cleaned up because the UDP work connection closed (e.g. frps' 60s
        # idle work-conn read deadline); counted separately from the client idle timer.
        self.reaped_sessions = 0
        self._work_conns: dict[int, _UdpWorkConn] = {}
        self._work_seq = 0
        self._opening_sessions = 0

    @property
    def _sessions(self) -> dict[tuple[str, int], dict[str, Any]]:
        """Read-only aggregate snapshot of all work-conn session mappings."""
        merged: dict[tuple[str, int], dict[str, Any]] = {}
        for work in self._work_conns.values():
            merged.update(work.sessions)
        return merged

    def _proxy_payload(self) -> dict[str, Any]:
        return {
            "proxy_name": self.name,
            "proxy_type": "udp",
            "remote_port": int(self.spec.remote_port or 0),
        }

    def _resolve_work(
        self, out_queue: asyncio.Queue[bytes], *, create: bool = True
    ) -> _UdpWorkConn | None:
        """Return the owning work state for a queue (supports direct-call probes)."""
        for work in self._work_conns.values():
            if work.out_queue is out_queue:
                return work
        if not create:
            return None
        work = _UdpWorkConn(id(out_queue), out_queue)
        self._work_conns[work.key] = work
        return work

    def _session_count(self) -> int:
        return sum(len(work.sessions) for work in self._work_conns.values())

    def _drop_session(self, work: _UdpWorkConn, address: tuple[str, int]) -> bool:
        session = work.sessions.pop(address, None)
        if session is None:
            return False
        transport = session.get("transport")
        if transport is not None:
            with contextlib.suppress(Exception):
                transport.close()
        return True

    def _close_work_sessions(self, work: _UdpWorkConn) -> None:
        work.closed = True
        if work.sessions:
            self.reaped_sessions += len(work.sessions)
        for session in list(work.sessions.values()):
            transport = session.get("transport")
            if transport is not None:
                with contextlib.suppress(Exception):
                    transport.close()
        work.sessions.clear()
        self._work_conns.pop(work.key, None)

    def _close_all_sessions(self) -> None:
        for work in list(self._work_conns.values()):
            self._close_work_sessions(work)

    def _close_sessions(self) -> None:
        """Close every work conn's sessions (unregister / client teardown)."""
        self._close_all_sessions()

    async def unregister(self) -> None:
        self._close_all_sessions()
        await super().unregister()

    async def handle_work_conn(self, stream: YamuxStream) -> None:
        self._work_seq += 1
        out_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=UDP_REPLY_QUEUE_MAX)
        work = _UdpWorkConn(self._work_seq, out_queue)
        self._work_conns[work.key] = work
        write_lock = asyncio.Lock()

        async def sender() -> None:
            while True:
                frame = await out_queue.get()
                async with write_lock:
                    if stream.closed:
                        return
                    await stream.write(frame)

        sender_task = asyncio.create_task(sender(), name="frp-udp-sender")
        evict_task = asyncio.create_task(self._evict_loop(work), name="frp-udp-evict")
        try:
            while True:
                message = await _read_stream_frame(stream)
                if message.type == "udpPacket":
                    await self._handle_user_datagram(message.payload, out_queue)
                elif message.type == "pong":
                    continue
                elif message.type == "ping":
                    with contextlib.suppress(asyncio.QueueFull):
                        out_queue.put_nowait(
                            FrpProtocol().encode(FrpMessage(type="pong", payload={}))
                        )
                else:
                    continue
        except asyncio.CancelledError:
            raise
        except FrpConnectionClosed, OSError, TimeoutError:
            pass
        except ServerError as exc:
            self.client._log("WARN", "udp", f"proxy {self.name}: udp work conn closed ({exc.code})")
        finally:
            for task in (sender_task, evict_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(sender_task, evict_task, return_exceptions=True)
            # Only this work conn's mappings are reaped; other UDP work conns keep theirs.
            self._close_work_sessions(work)
            with contextlib.suppress(Exception):
                await stream.close()

    async def _handle_user_datagram(
        self, payload: Mapping[str, JsonValue], out_queue: asyncio.Queue[bytes]
    ) -> None:
        raw = payload.get("c")
        address = parse_udp_address(payload.get("r"))
        if not isinstance(raw, str) or address is None:
            self.dropped_inbound += 1
            self.client._log("WARN", "udp_drop", "udp packet dropped: malformed V1 frame")
            self.client._write_runtime()
            return
        try:
            data = base64.b64decode(raw, validate=True)
        except Exception:  # noqa: BLE001 - malformed base64 is dropped and counted
            self.dropped_inbound += 1
            self.client._log("WARN", "udp_drop", "udp packet dropped: invalid base64 payload")
            self.client._write_runtime()
            return
        if len(data) > self.client.udp_max_payload:
            self.dropped_inbound += 1
            self.client._log(
                "WARN",
                "udp_drop",
                f"udp packet dropped: {len(data)} bytes > V1 limit {self.client.udp_max_payload}",
            )
            self.client._write_runtime()
            return
        work = self._resolve_work(out_queue)
        if work is None:
            return
        session = work.sessions.get(address)
        if session is None:
            session = await self._open_session(work, address)
            if session is None:
                return
        session["last"] = self.client._monotonic()
        transport = session.get("transport")
        if transport is None:
            return
        try:
            transport.sendto(data)
        except OSError:
            self.dropped_local += 1
            self._mark_error(
                FRP_CONNECT_FAILED, "local udp service unreachable", log_event="local_unreachable"
            )
            return
        if self.last_error and self.last_error.startswith(FRP_CONNECT_FAILED + ":"):
            self.last_error = None
            self.client._write_runtime()

    def _evict_lru(self) -> bool:
        """Evict the least-recently-used session across all work conns at the cap."""
        oldest: tuple[float, _UdpWorkConn, tuple[str, int]] | None = None
        for work in list(self._work_conns.values()):
            for address, session in work.sessions.items():
                last = float(session.get("last", 0.0))
                if oldest is None or last < oldest[0]:
                    oldest = (last, work, address)
        if oldest is None:
            return False
        _last, work, address = oldest
        self._drop_session(work, address)
        self.capacity_evictions += 1
        self.dropped_sessions += 1
        self.client._log(
            "WARN",
            "udp_drop",
            f"udp session limit {self.client.udp_max_sessions} reached; "
            f"evicted oldest session {address[0]}:{address[1]}",
        )
        self.client._write_runtime()
        return True

    async def _open_session(
        self, work: _UdpWorkConn, address: tuple[str, int]
    ) -> dict[str, Any] | None:
        loop = asyncio.get_running_loop()
        out_queue = work.out_queue

        def on_reply(data: bytes, _address: tuple[str, int] = address) -> None:
            self._enqueue_reply(_address, data, out_queue)

        def on_error(exc: Exception, _address: tuple[str, int] = address) -> None:
            del exc
            self.dropped_local += 1
            self._mark_error(
                FRP_CONNECT_FAILED,
                "local udp service unreachable",
                log_event="local_unreachable",
            )
            self._drop_session(work, _address)

        cap = int(self.client.udp_max_sessions)
        if self._session_count() + self._opening_sessions >= cap:
            if not self._evict_lru():
                self.dropped_sessions += 1
                self.client._log(
                    "WARN",
                    "udp_drop",
                    f"udp session limit {cap} reached; new session dropped",
                )
                self.client._write_runtime()
                return None
        self._opening_sessions += 1
        try:
            try:
                transport, _protocol = await loop.create_datagram_endpoint(
                    lambda: _UdpLocalProtocol(on_reply, on_error),
                    remote_addr=(self.spec.local_host, self.spec.local_port),
                )
            except OSError:
                self.dropped_local += 1
                self.dropped_sessions += 1
                self._mark_error(
                    FRP_CONNECT_FAILED,
                    "local udp service unreachable",
                    log_event="local_unreachable",
                )
                return None
        finally:
            self._opening_sessions -= 1
        if work.closed:
            with contextlib.suppress(Exception):
                transport.close()
            self.dropped_sessions += 1
            return None
        session: dict[str, Any] = {
            "transport": transport,
            "last": self.client._monotonic(),
        }
        work.sessions[address] = session
        return session

    def _enqueue_reply(
        self,
        address: tuple[str, int],
        data: bytes,
        out_queue: asyncio.Queue[bytes],
    ) -> None:
        work = self._resolve_work(out_queue, create=False)
        session = work.sessions.get(address) if work is not None else None
        if session is not None:
            session["last"] = self.client._monotonic()
        if len(data) > self.client.udp_max_payload:
            self.dropped_oversize += 1
            self._mark_error(
                FRP_PROTOCOL_ERROR,
                f"udp reply dropped: {len(data)} bytes exceeds V1 limit",
                log_event="udp_drop",
            )
            return
        try:
            frame = udp_datagram_frame(data, address)
        except ServerError:
            self.dropped_oversize += 1
            self._mark_error(
                FRP_PROTOCOL_ERROR,
                f"udp reply dropped: {len(data)} bytes exceeds V1 frame limit",
                log_event="udp_drop",
            )
            return
        try:
            out_queue.put_nowait(frame)
        except asyncio.QueueFull:
            self.dropped_replies += 1
            self.client._log("WARN", "udp_drop", "udp reply dropped: outbound queue full")
            self.client._write_runtime()

    async def _evict_loop(self, work: _UdpWorkConn | None = None) -> None:
        interval = max(0.05, min(1.0, self.client.udp_idle_timeout / 4.0))
        while True:
            await asyncio.sleep(interval)
            now = self.client._monotonic()
            works = [work] if work is not None else list(self._work_conns.values())
            changed = False
            for state in works:
                for address, session in list(state.sessions.items()):
                    last = float(session.get("last", 0.0))
                    if now - last <= self.client.udp_idle_timeout:
                        continue
                    if not self._drop_session(state, address):
                        continue
                    self.evicted_sessions += 1
                    changed = True
                    self.client._log(
                        "INFO",
                        "udp_session_evicted",
                        f"udp session {address[0]}:{address[1]} evicted after idle timeout",
                    )
            if changed:
                self.client._write_runtime()


def _make_proxy(client: FrpClient, spec: ClientProxySpec) -> FrpProxy:
    if spec.type == "tcp":
        return TcpProxy(client, spec)
    if spec.type == "http":
        return HttpProxy(client, spec)
    if spec.type == "https":
        return HttpsProxy(client, spec)
    return UdpProxy(client, spec)


@dataclass(slots=True)
class _Session:
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    yamux: YamuxSession
    stream: YamuxStream
    channel: _ControlChannel
    reader_task: asyncio.Task[None] | None = None
    pending: dict[str, asyncio.Future[dict[str, Any]]] = field(default_factory=dict)
    closed_event: asyncio.Event = field(default_factory=asyncio.Event)
    pong_event: asyncio.Event = field(default_factory=asyncio.Event)
    last_pong: float = 0.0
    pong_error: str | None = None
    error: ServerError | None = None
    fatal_error: ServerError | None = None
    heartbeat_failed: bool = False


class FrpClient:
    """In-grandchild frp client: connect/register/heartbeat/close + reconnect loop.

    config is a minimal read-only view (ClientConfig or duck-typed object with
    server_addr/server_port/tls/transport/log_level/proxies); auth_token comes
    from the H2_FRP_TOKEN env var only and is never persisted or logged.
    """

    def __init__(
        self,
        config: Any,
        *,
        auth_token: str,
        runtime_path: str,
        generation: int,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.config: Any = config
        self.auth_token = auth_token
        self.runtime_path = Path(runtime_path)
        self.generation = int(generation)
        self.clock: Callable[[], float] = clock or time.time
        self._monotonic: Callable[[], float] = time.monotonic
        self._protocol = FrpProtocol()
        self._generation_run_id = f"frp-g{self.generation}-client"
        self._control_path = self.runtime_path.with_name(f"control-g{self.generation}.json")
        # tunables (defaults frozen by contract; L1/L2 tests may override)
        self.ping_interval = PING_INTERVAL
        self.pong_timeout = PONG_TIMEOUT
        self.heartbeat_max_failures = HEARTBEAT_MAX_FAILURES
        self.reconnect_base = RECONNECT_BASE
        self.reconnect_cap = RECONNECT_CAP
        self.reconnect_jitter = RECONNECT_JITTER
        self.circuit_max_failures = CIRCUIT_MAX_FAILURES
        self.circuit_window = CIRCUIT_WINDOW
        self.connect_timeout = CONNECT_TIMEOUT
        self.login_timeout = LOGIN_TIMEOUT
        self.register_timeout = REGISTER_TIMEOUT
        self.keepalive_interval = YAMUX_KEEPALIVE_INTERVAL
        self.local_dial_timeout = LOCAL_DIAL_TIMEOUT
        self.proxy_half_close_timeout = PROXY_HALF_CLOSE_TIMEOUT
        self.udp_idle_timeout = UDP_IDLE_TIMEOUT
        self.udp_max_payload = MAX_UDP_PAYLOAD
        self.udp_max_sessions = MAX_UDP_SESSIONS
        self.max_work_conns = MAX_WORK_CONNS
        # runtime state
        self._state = "CONNECTING"
        self._run_id: str | None = None
        self._login_run_id = ""
        self._server_version: str | None = None
        self._last_error: str | None = None
        self._reconnect_attempts = 0
        self._circuit_open = False
        self._failures: list[float] = []
        self._proxies: dict[str, FrpProxy] = {}
        self._logs: deque[dict[str, Any]] = deque(maxlen=MAX_LOGS)
        self._session: _Session | None = None
        self._work_tasks: set[asyncio.Task[Any]] = set()
        self._active_work_conns = 0
        self._stop_requested = False
        self._stop_event = asyncio.Event()
        self._closed = False

    # -- runtime IPC ------------------------------------------------------
    def _log(self, level: str, event: str, message: str) -> None:
        entry = {
            "ts": self.clock(),
            "level": str(level).upper()[:8],
            "event": str(event)[:64],
            "message": _sanitize_text(message, token=self.auth_token, limit=MAX_LOG_MESSAGE),
        }
        self._logs.append(entry)

    def _proxy_projection(self) -> dict[str, Any]:
        projection: dict[str, Any] = {}
        proxies = getattr(self.config, "proxies", ()) or ()
        for spec in proxies:
            proxy = self._proxies.get(spec.name)
            if proxy is not None:
                projection[spec.name] = proxy.snapshot()
            else:
                projection[spec.name] = {
                    "state": PROXY_STATE_PENDING if spec.enabled else PROXY_STATE_DISABLED,
                    "remotePort": spec.remote_port,
                    "customDomains": [_clip(item, 63) for item in list(spec.custom_domains)[:2]],
                    "lastError": None,
                }
        return projection

    def _runtime_payload(self) -> dict[str, Any]:
        status = {
            "state": self._state,
            "runId": None if self._run_id is None else _clip(self._run_id, 64),
            "serverVersion": self._server_version,
            "clientVersion": FRP_CLIENT_VERSION,
            "protocol": FRP_PROTOCOL_WIRE,
            "proxies": self._proxy_projection(),
            "lastError": None if not self._last_error else _clip(self._last_error, 160),
            "updatedAt": self.clock(),
            "reconnectAttempts": self._reconnect_attempts,
            "circuitOpen": self._circuit_open,
        }
        return {
            "schemaVersion": 1,
            "generation": self.generation,
            "runId": self._generation_run_id,
            "pid": os.getpid(),
            "updatedAt": self.clock(),
            "status": status,
            "logs": list(self._logs)[-MAX_LOGS:],
        }

    def _write_runtime(self) -> None:
        try:
            payload = self._runtime_payload()
            data = _fit_runtime_payload(payload)
            _atomic_write(self.runtime_path, data)
        except Exception:  # noqa: BLE001 - runtime diagnostics must never crash the client
            return

    def _delete_control(self) -> None:
        _unlink(self._control_path)

    # -- connection -------------------------------------------------------
    def _ssl_context(self) -> ssl.SSLContext | None:
        tls = getattr(self.config, "tls", None)
        if tls is None or not bool(getattr(tls, "enable", False)):
            return None
        ca = getattr(tls, "ca", None)
        verify = bool(getattr(tls, "verify", False))
        ca_path = _resolve_ca_path(ca, self.runtime_path)
        if ca_path is not None:
            if not ca_path.is_file():
                raise _server_error(FRP_CONFIG_INVALID, "tls.ca file is missing or unreadable")
            try:
                context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(ca_path))
            except (OSError, ssl.SSLError) as exc:
                raise _server_error(FRP_CONFIG_INVALID, "tls.ca cannot be loaded") from exc
            context.check_hostname = True
            context.verify_mode = ssl.CERT_REQUIRED
        elif verify:
            context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
            context.check_hostname = True
            context.verify_mode = ssl.CERT_REQUIRED
        else:
            # Same default as official frpc: encrypt with TLS, but verify the frps cert
            # only when tls.verify is set or tls.ca is configured.
            context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        with contextlib.suppress(ValueError):
            context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context

    async def connect(self) -> None:
        """Establish TCP/TLS, yamux control stream, plaintext Login and CFB channel."""
        if self._session is not None:
            return
        context = self._ssl_context()
        host = str(self.config.server_addr)
        port = int(self.config.server_port)
        tls = getattr(self.config, "tls", None)
        server_hostname = str(getattr(tls, "server_name", None) or host) if tls else host
        reader: asyncio.StreamReader
        writer: asyncio.StreamWriter
        try:
            if context is not None:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(
                        host, port, ssl=context, server_hostname=server_hostname
                    ),
                    timeout=self.connect_timeout,
                )
            else:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(host, port), timeout=self.connect_timeout
                )
        except ssl.SSLCertVerificationError as exc:
            self._log("ERROR", "auth_fail", "TLS certificate verification failed")
            raise _server_error(FRP_AUTH_FAILED, "TLS certificate verification failed") from exc
        except ssl.SSLError as exc:
            self._log("WARN", "connect", "TLS handshake failed; will retry")
            raise _server_error(
                FRP_CONNECT_FAILED, f"TLS handshake failed ({type(exc).__name__})"
            ) from exc
        except TimeoutError as exc:
            raise _server_error(FRP_CONNECT_FAILED, "connect to frps timed out") from exc
        except OSError as exc:
            reason = type(exc).__name__
            errno_value = getattr(exc, "errno", None)
            if isinstance(errno_value, int):
                reason += f" errno={errno_value}"
            text = str(exc).strip()
            if text:
                reason += f": {text}"
            raise _server_error(FRP_CONNECT_FAILED, f"connect to frps failed ({reason})") from exc
        yamux: YamuxSession | None = None
        try:
            yamux = YamuxSession(reader, writer, keepalive_interval=self.keepalive_interval)
            await yamux.start()
            try:
                try:
                    stream = await asyncio.wait_for(yamux.open_stream(), timeout=self.login_timeout)
                except TimeoutError as exc:
                    raise _server_error(
                        FRP_CONNECT_FAILED, "control stream open timed out"
                    ) from exc
                timestamp = int(self.clock())
                login = FrpMessage(
                    type="login",
                    payload={
                        "version": FRP_CLIENT_VERSION,
                        "privilege_key": privilege_key(self.auth_token, timestamp),
                        "timestamp": timestamp,
                        "run_id": self._login_run_id,
                        "pool_count": 0,
                    },
                )
                try:
                    await asyncio.wait_for(
                        _write_stream_frame(stream, login), timeout=self.login_timeout
                    )
                except TimeoutError as exc:
                    raise _server_error(FRP_CONNECT_FAILED, "login request send timed out") from exc
                response = await asyncio.wait_for(
                    _read_stream_frame(stream), timeout=self.login_timeout
                )
            except FrpConnectionClosed as exc:
                raise _server_error(
                    FRP_PROTOCOL_ERROR, "control connection closed during login"
                ) from exc
            except TimeoutError as exc:
                raise _server_error(FRP_CONNECT_FAILED, "login response timed out") from exc
            except ServerError as exc:
                if exc.code == FRP_TUNNEL_CLOSED:
                    raise _server_error(
                        FRP_CONNECT_FAILED, "control connection failed during login"
                    ) from exc
                raise
            except (ConnectionError, OSError) as exc:
                raise _server_error(
                    FRP_CONNECT_FAILED, "control connection failed during login"
                ) from exc
            if response.type != "loginResp":
                raise _server_error(FRP_PROTOCOL_ERROR, "unexpected login response type")
            error = response.payload.get("error")
            if isinstance(error, str) and error:
                self._log("ERROR", "auth_fail", "frp login rejected by frps")
                raise _server_error(FRP_AUTH_FAILED, "frp authentication failed")
            run_id = response.payload.get("run_id")
            if isinstance(run_id, str) and run_id:
                self._run_id = run_id[:64]
                self._login_run_id = run_id
            version = response.payload.get("version")
            if isinstance(version, str) and version:
                self._server_version = _clip(version, 64)
            key = derive_frp_key(self.auth_token)
            channel = _ControlChannel(stream, key)
            session = _Session(
                reader=reader,
                writer=writer,
                yamux=yamux,
                stream=stream,
                channel=channel,
            )
            session.reader_task = asyncio.create_task(
                self._control_reader_loop(session), name="frp-control-reader"
            )
            self._session = session
            self._log(
                "INFO",
                "connected",
                "frp control connection established"
                + (f" (frps {self._server_version})" if self._server_version else ""),
            )
        except BaseException:
            if yamux is not None:
                await yamux.close()
            else:
                with contextlib.suppress(Exception):
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
            raise

    async def _control_reader_loop(self, session: _Session) -> None:
        try:
            while not self._closed and session is self._session:
                message = await session.channel.read()
                self._dispatch_control(session, message)
        except asyncio.CancelledError:
            raise
        except FrpConnectionClosed:
            pass
        except ServerError as exc:
            session.error = exc
        except Exception:  # noqa: BLE001 - control errors become tunnel loss
            session.error = _server_error(FRP_TUNNEL_CLOSED, "control channel failed")
        finally:
            if (
                session.error is None
                and session.fatal_error is None
                and not session.heartbeat_failed
            ):
                session.error = _server_error(FRP_TUNNEL_CLOSED, "control connection closed")
            session.closed_event.set()
            for future in list(session.pending.values()):
                if not future.done():
                    future.cancel()

    def _dispatch_control(self, session: _Session, message: FrpMessage) -> None:
        payload = message.payload
        if message.type == "newProxyResp":
            name = str(payload.get("proxy_name", "") or "")
            future = session.pending.get(name)
            if future is not None and not future.done():
                future.set_result(dict(payload))
            return
        if message.type == "reqWorkConn":
            if self._active_work_conns >= self.max_work_conns:
                self._log(
                    "WARN", "work_conn", "work conn concurrency limit reached; request dropped"
                )
                self._write_runtime()
                return
            task = asyncio.create_task(self._handle_req_work_conn(session), name="frp-work-conn")
            self._work_tasks.add(task)
            task.add_done_callback(self._work_tasks.discard)
            return
        if message.type == "ping":
            task = asyncio.create_task(
                self._send_control_quiet(session, FrpMessage(type="pong", payload={})),
                name="frp-pong",
            )
            task.add_done_callback(
                lambda finished: finished.exception() if not finished.cancelled() else None
            )
            return
        if message.type == "pong":
            error = payload.get("error")
            if isinstance(error, str) and error:
                session.pong_error = _sanitize_text(error, token=self.auth_token, limit=160)
            else:
                session.last_pong = self._monotonic()
            session.pong_event.set()
            return
        if message.type == "closeProxy":
            return
        raise _server_error(FRP_PROTOCOL_ERROR, "unexpected control message")

    async def _send_control_quiet(self, session: _Session, message: FrpMessage) -> None:
        with contextlib.suppress(Exception):
            await self._send_control(session, message)

    async def _send_control(self, session: _Session, message: FrpMessage) -> None:
        if self._closed or session.closed_event.is_set():
            raise _server_error(FRP_TUNNEL_CLOSED, "control channel is closed")
        try:
            await session.channel.send(message)
        except (FrpConnectionClosed, OSError, ConnectionError) as exc:
            raise _server_error(FRP_TUNNEL_CLOSED, "control channel write failed") from exc

    async def _send_new_proxy(
        self,
        session: _Session,
        spec: ClientProxySpec,
        payload: Mapping[str, JsonValue],
    ) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        session.pending[spec.name] = future
        try:
            await self._send_control(session, FrpMessage(type="newProxy", payload=payload))
            try:
                response = await asyncio.wait_for(future, timeout=self.register_timeout)
            except TimeoutError as exc:
                raise _server_error(
                    FRP_PROXY_REGISTER_FAILED, "proxy registration timed out"
                ) from exc
            except asyncio.CancelledError as exc:
                raise _server_error(
                    FRP_TUNNEL_CLOSED, "control connection closed during registration"
                ) from exc
        finally:
            session.pending.pop(spec.name, None)
        error = response.get("error")
        if isinstance(error, str) and error:
            detail = _sanitize_text(error, token=self.auth_token, limit=120)
            raise _server_error(FRP_PROXY_REGISTER_FAILED, "proxy registration failed: " + detail)
        return response

    # -- public data-plane API -------------------------------------------
    async def register(self, proxy: Any) -> None:
        """Register one proxy spec (tcp/udp/http); raises H2-7023 on rejection."""
        session = self._session
        if session is None:
            raise _server_error(FRP_TUNNEL_CLOSED, "not connected")
        spec = _coerce_proxy_spec(proxy)
        existing = self._proxies.get(spec.name)
        if existing is not None:
            await existing.unregister()
        proxy_obj = _make_proxy(self, spec)
        self._proxies[spec.name] = proxy_obj
        await proxy_obj.register()

    async def heartbeat(self) -> None:
        """Send one ping and wait for pong (5s default); raises H2-7021/7024."""
        session = self._session
        if session is None:
            raise _server_error(FRP_TUNNEL_CLOSED, "not connected")
        await self._heartbeat_once(session)

    async def _heartbeat_once(self, session: _Session) -> None:
        session.pong_event.clear()
        session.pong_error = None
        timestamp = int(self.clock())
        await self._send_control(
            session,
            FrpMessage(
                type="ping",
                payload={
                    "timestamp": timestamp,
                    "privilege_key": privilege_key(self.auth_token, timestamp),
                },
            ),
        )
        try:
            await asyncio.wait_for(session.pong_event.wait(), timeout=self.pong_timeout)
        except TimeoutError as exc:
            raise _server_error(FRP_TUNNEL_CLOSED, "pong timeout") from exc
        if session.pong_error:
            raise _server_error(FRP_AUTH_FAILED, "pong rejected: " + session.pong_error)
        if session.fatal_error is not None:
            raise session.fatal_error
        if session.error is not None and session.closed_event.is_set():
            raise session.error

    async def close(self) -> None:
        """Close the session, work connections and proxy transports (idempotent)."""
        if self._closed and self._session is None:
            return
        self._closed = True
        self._stop_requested = True
        with contextlib.suppress(Exception):
            self._stop_event.set()
        await self._close_session()
        self.auth_token = ""

    # -- session teardown -------------------------------------------------
    async def _close_session(self) -> None:
        session = self._session
        self._session = None
        for proxy in list(self._proxies.values()):
            if isinstance(proxy, UdpProxy):
                proxy._close_sessions()
        work_tasks = [task for task in self._work_tasks if not task.done()]
        for task in work_tasks:
            task.cancel()
        if work_tasks:
            await asyncio.gather(*work_tasks, return_exceptions=True)
        self._work_tasks.clear()
        self._active_work_conns = 0
        if session is None:
            return
        session.closed_event.set()
        for future in list(session.pending.values()):
            if not future.done():
                future.cancel()
        session.pending.clear()
        session.channel.close()
        if session.reader_task is not None and not session.reader_task.done():
            session.reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await session.reader_task
        with contextlib.suppress(Exception):
            await session.yamux.close()
        with contextlib.suppress(Exception):
            session.writer.close()
            await asyncio.wait_for(session.writer.wait_closed(), timeout=1.0)

    # -- work connections -------------------------------------------------
    async def _handle_req_work_conn(self, session: _Session) -> None:
        if self._closed or session is not self._session or session.closed_event.is_set():
            return
        if self._active_work_conns >= self.max_work_conns:
            self._log("WARN", "work_conn", "work conn concurrency limit reached")
            self._write_runtime()
            return
        # Reserve the slot before the first await so concurrent reqWorkConn bursts
        # cannot over-admit work connections.
        self._active_work_conns += 1
        try:
            try:
                stream = await session.yamux.open_stream()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one failed work conn does not kill the tunnel
                self._log("DEBUG", "work_conn", "failed to open work conn stream")
                return
            await self._run_work_conn(session, stream)
        finally:
            self._active_work_conns -= 1

    async def _run_work_conn(self, session: _Session, stream: YamuxStream) -> None:
        try:
            timestamp = int(self.clock())
            await _write_stream_frame(
                stream,
                FrpMessage(
                    type="newWorkConn",
                    payload={
                        "run_id": self._run_id or "",
                        "privilege_key": privilege_key(self.auth_token, timestamp),
                        "timestamp": timestamp,
                    },
                ),
            )
            start = await asyncio.wait_for(_read_stream_frame(stream), timeout=10.0)
        except asyncio.CancelledError:
            raise
        except FrpConnectionClosed, OSError, TimeoutError:
            with contextlib.suppress(Exception):
                await stream.close()
            return
        except ServerError as exc:
            self._log("DEBUG", "work_conn", f"work conn handshake failed ({exc.code})")
            with contextlib.suppress(Exception):
                await stream.close()
            return
        if start.type != "startWorkConn":
            with contextlib.suppress(Exception):
                await stream.close()
            return
        error = start.payload.get("error")
        if isinstance(error, str) and error:
            self._log(
                "WARN",
                "work_conn",
                "startWorkConn rejected: "
                + _sanitize_text(error, token=self.auth_token, limit=160),
            )
            with contextlib.suppress(Exception):
                await stream.close()
            return
        proxy_name = str(start.payload.get("proxy_name", "") or "")
        proxy = self._proxies.get(proxy_name)
        if proxy is None:
            self._log("WARN", "work_conn", "startWorkConn for unknown proxy; closing work conn")
            with contextlib.suppress(Exception):
                await stream.close()
            return
        try:
            await proxy.handle_work_conn(stream)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - proxy errors stay proxy-local
            self._log("DEBUG", "work_conn", f"proxy {proxy_name}: work conn ended with error")
            with contextlib.suppress(Exception):
                await stream.close()

    # -- reconnect / serve loop ------------------------------------------
    def _request_stop(self) -> None:
        self._stop_requested = True
        with contextlib.suppress(Exception):
            self._stop_event.set()
        session = self._session
        if session is not None:
            with contextlib.suppress(Exception):
                session.closed_event.set()

    def _sleep_interval(self) -> float:
        return 0.05

    async def _wait_stop(self, timeout: float) -> bool:
        """Wait for stop or timeout; returns True when stop was requested."""
        if self._stop_requested:
            return True
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=max(0.0, timeout))
            return True
        except TimeoutError:
            return False

    async def _wait_session_or_stop(self, session: _Session, timeout: float) -> None:
        stop_task = asyncio.create_task(self._stop_event.wait())
        close_task = asyncio.create_task(session.closed_event.wait())
        try:
            await asyncio.wait(
                {stop_task, close_task},
                timeout=max(0.0, timeout),
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            for task in (stop_task, close_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(stop_task, close_task, return_exceptions=True)

    async def _handle_failure(self, code: str, message: str) -> bool:
        """Record one reconnect failure, mark the circuit open and back off (never give up)."""
        if self._stop_requested:
            return False
        now = self._monotonic()
        self._failures = [stamp for stamp in self._failures if now - stamp <= self.circuit_window]
        self._failures.append(now)
        self._reconnect_attempts += 1
        detail = _sanitize_text(message, token=self.auth_token, limit=120)
        self._last_error = _sanitize_text(f"{code}: {detail}", token=self.auth_token, limit=160)
        self._log(
            "WARN",
            "reconnect",
            f"reconnect attempt {len(self._failures)} after {code}: {detail}",
        )
        self._state = "RECONNECTING"
        if len(self._failures) >= self.circuit_max_failures and not self._circuit_open:
            self._circuit_open = True
            self._log(
                "ERROR",
                "circuit_open",
                f"reconnect circuit opened after {len(self._failures)} failures; "
                f"continuing with capped backoff (last error {code})",
            )
        self._write_runtime()
        attempt = len(self._failures) - 1
        base = min(self.reconnect_base * (2**attempt), self.reconnect_cap)
        if self.reconnect_jitter > 0:
            factor = 1.0 + random.uniform(-self.reconnect_jitter, self.reconnect_jitter)
        else:
            factor = 1.0
        delay = max(0.0, base * factor)
        return not await self._wait_stop(delay)

    async def _heartbeat_loop(self, session: _Session) -> None:
        failures = 0
        while (
            not self._stop_requested
            and not self._closed
            and session is self._session
            and not session.closed_event.is_set()
        ):
            await self._wait_session_or_stop(session, self.ping_interval)
            if self._stop_requested or self._closed or session.closed_event.is_set():
                return
            try:
                await self._heartbeat_once(session)
                failures = 0
            except asyncio.CancelledError:
                raise
            except ServerError as exc:
                failures += 1
                self._log(
                    "WARN",
                    "heartbeat",
                    f"heartbeat failed ({failures}/{self.heartbeat_max_failures}): {exc.code}",
                )
                if exc.code == FRP_AUTH_FAILED:
                    session.fatal_error = exc
                    session.closed_event.set()
                    return
                if failures >= self.heartbeat_max_failures:
                    session.heartbeat_failed = True
                    session.closed_event.set()
                    return
            except Exception:  # noqa: BLE001 - transient heartbeat errors count as failures
                failures += 1
                if failures >= self.heartbeat_max_failures:
                    session.heartbeat_failed = True
                    session.closed_event.set()
                    return

    async def _session_loop(self, session: _Session) -> None:
        heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(session), name="frp-heartbeat-loop"
        )
        try:
            while not self._stop_requested and not self._closed and session is self._session:
                if (
                    session.closed_event.is_set()
                    or session.error is not None
                    or session.fatal_error is not None
                    or session.heartbeat_failed
                ):
                    break
                await self._wait_session_or_stop(session, self._sleep_interval())
        finally:
            if not heartbeat_task.done():
                heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await heartbeat_task

    async def _register_all(self, session: _Session) -> None:
        self._proxies.clear()
        specs = [spec for spec in getattr(self.config, "proxies", ()) if spec.enabled]
        for spec in getattr(self.config, "proxies", ()):
            if not spec.enabled:
                self._log("INFO", "proxy_register", f"proxy {spec.name} disabled; skipped")
        registered = 0
        failed: list[str] = []
        for spec in specs:
            if self._stop_requested or session.closed_event.is_set():
                break
            try:
                await self.register(spec)
                registered += 1
            except ServerError as exc:
                if exc.code == FRP_PROXY_REGISTER_FAILED:
                    failed.append(spec.name)
                    continue
                if exc.code == FRP_TUNNEL_CLOSED:
                    raise
                failed.append(spec.name)
        if session.closed_event.is_set() or session.error is not None:
            if session.error is not None:
                raise session.error
            raise _server_error(FRP_TUNNEL_CLOSED, "control connection closed during registration")
        if failed:
            self._state = "DEGRADED"
            self._last_error = "H2-7023: proxy registration failed"
            self._log(
                "WARN",
                "degraded",
                f"frp tunnel degraded: {len(failed)} proxy registration(s) failed",
            )
        else:
            self._state = "ONLINE"
            self._last_error = None
            self._log("INFO", "online", f"frp online with {registered} proxy(ies)")
        if self._circuit_open:
            self._log("INFO", "circuit_reset", "reconnect circuit reset after recovery")
        self._failures.clear()
        self._reconnect_attempts = 0
        self._circuit_open = False
        self._write_runtime()

    async def _terminal_failed(self, code: str, message: str) -> None:
        self._state = "FAILED"
        self._last_error = _sanitize_text(f"{code}: {message}", token=self.auth_token, limit=160)
        if code == FRP_AUTH_FAILED:
            self._log("ERROR", "auth_fail", f"terminal failure: {code}")
        else:
            self._log("ERROR", "failed", f"terminal failure: {code}")
        self._write_runtime()
        self._delete_control()
        self._log("INFO", "stop", "frp client exiting with terminal FAILED status")
        self._write_runtime()
        await self._close_session()

    async def _serve(self) -> None:
        """Drive connect/register/heartbeat/reconnect until stop or terminal state."""
        self._state = "CONNECTING"
        self._write_runtime()
        while not self._stop_requested and not self._closed:
            try:
                await self.connect()
                session = self._session
                if session is None:
                    raise _server_error(FRP_CONNECT_FAILED, "connect did not establish a session")
                await self._register_all(session)
            except asyncio.CancelledError:
                raise
            except ServerError as exc:
                session = self._session
                if session is not None:
                    session.closed_event.set()
                    await self._close_session()
                if self._stop_requested:
                    return
                if exc.code == FRP_AUTH_FAILED:
                    await self._terminal_failed(FRP_AUTH_FAILED, exc.message)
                    return
                if exc.code == FRP_CONFIG_INVALID:
                    await self._terminal_failed(FRP_CONFIG_INVALID, "frp configuration is invalid")
                    return
                if exc.code == FRP_PROTOCOL_ERROR and session is None:
                    await self._terminal_failed(FRP_PROTOCOL_ERROR, "frp protocol handshake failed")
                    return
                if exc.code == FRP_PROXY_REGISTER_FAILED:
                    # Never fatal: registration errors are handled as DEGRADED.
                    retry = await self._handle_failure(FRP_TUNNEL_CLOSED, "registration error")
                else:
                    retry = await self._handle_failure(exc.code, exc.message)
                if not retry:
                    return
                continue
            except Exception:  # noqa: BLE001 - unexpected errors are crashes for the supervisor
                self._log("ERROR", "crash", "unexpected frp client error")
                self._write_runtime()
                raise
            self._failures.clear()
            self._reconnect_attempts = 0
            self._circuit_open = False
            session = self._session
            if session is None:
                continue
            await self._session_loop(session)
            fatal = session.fatal_error
            heartbeat_failed = session.heartbeat_failed
            session_error = session.error
            await self._close_session()
            if self._stop_requested:
                return
            if fatal is not None:
                if fatal.code == FRP_AUTH_FAILED:
                    await self._terminal_failed(FRP_AUTH_FAILED, fatal.message)
                else:
                    await self._terminal_failed(fatal.code, "frp protocol error")
                return
            if heartbeat_failed:
                retry = await self._handle_failure(FRP_TUNNEL_CLOSED, "heartbeat failed")
            elif session_error is not None:
                retry = await self._handle_failure(session_error.code, session_error.message)
            else:
                retry = await self._handle_failure(FRP_TUNNEL_CLOSED, "control connection closed")
            if not retry:
                return
        return


def _coerce_proxy_spec(proxy: Any) -> ClientProxySpec:
    """Accept a ClientProxySpec or a config.py FrpProxySpec-like object."""
    if isinstance(proxy, ClientProxySpec):
        return proxy
    return ClientProxySpec(
        name=str(getattr(proxy, "name", "")),
        type=getattr(proxy, "type", "tcp"),
        local_host=str(getattr(proxy, "local_host", "")),
        local_port=int(getattr(proxy, "local_port", 0)),
        remote_port=getattr(proxy, "remote_port", None),
        custom_domains=tuple(getattr(proxy, "custom_domains", ()) or ()),
        enabled=bool(getattr(proxy, "enabled", True)),
    )


# ===========================================================================
# Runtime / control file IO and run() entry
# ===========================================================================
def _fit_runtime_payload(payload: dict[str, Any]) -> bytes:
    """Serialize runtime JSON and enforce the 64KiB budget."""

    def encode() -> bytes:
        return json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")

    data = encode()
    logs = payload.get("logs")
    if not isinstance(logs, list):
        logs = []
        payload["logs"] = logs
    status = payload.get("status")
    while len(data) > MAX_RUNTIME_BYTES and len(logs) > 1:
        logs.pop(0)
        data = encode()
    if len(data) > MAX_RUNTIME_BYTES:
        for entry in logs:
            if isinstance(entry, dict) and isinstance(entry.get("message"), str):
                entry["message"] = _clip(entry["message"], 256)
        data = encode()
    while len(data) > MAX_RUNTIME_BYTES and logs:
        logs.pop(0)
        data = encode()
    if len(data) > MAX_RUNTIME_BYTES and isinstance(status, dict):
        status["proxies"] = {}
        status["lastError"] = None
        status["runId"] = None
        data = encode()
    if len(data) > MAX_RUNTIME_BYTES:
        payload["logs"] = []
        payload["status"] = {
            "state": "FAILED",
            "runId": None,
            "proxies": {},
            "lastError": "H2-7022: runtime payload exceeded 64KiB",
            "updatedAt": payload.get("updatedAt", 0.0),
            "reconnectAttempts": 0,
            "circuitOpen": False,
        }
        data = encode()
    return data


def _atomic_write(path: Path, data: bytes) -> None:
    """Atomically write 0600 file under a 0700 parent directory."""
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(parent, 0o700)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, data)
        with contextlib.suppress(OSError):
            os.fsync(descriptor)
    finally:
        os.close(descriptor)
    try:
        os.replace(temporary, path)
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
    except BaseException:
        _unlink(temporary)
        raise


def _terminal_payload(generation: int, run_id: str, code: str, message: str) -> bytes:
    now = time.time()
    text = _sanitize_text(f"{code}: {message}", limit=160)
    payload = {
        "schemaVersion": 1,
        "generation": generation,
        "runId": run_id,
        "pid": os.getpid(),
        "updatedAt": now,
        "status": {
            "state": "FAILED",
            "runId": None,
            "proxies": {},
            "lastError": text,
            "updatedAt": now,
            "reconnectAttempts": 0,
            "circuitOpen": False,
        },
        "logs": [
            {
                "ts": now,
                "level": "ERROR",
                "event": "failed",
                "message": _sanitize_text(message, limit=MAX_LOG_MESSAGE),
            }
        ],
    }
    return _fit_runtime_payload(payload)


def _write_terminal_runtime(
    runtime_path: Path | None, generation: int, run_id: str, code: str, message: str
) -> None:
    if runtime_path is None:
        return
    try:
        _atomic_write(runtime_path, _terminal_payload(generation, run_id, code, message))
    except Exception:  # noqa: BLE001 - best effort diagnostics before exit 0
        return


def _read_control(control_path: Path | None, generation: int, run_id: str) -> ClientConfig:
    """Read and validate control-g{generation}.json (no tokenRef/token)."""
    if control_path is None:
        raise _server_error(FRP_PROTOCOL_ERROR, "control file path is unavailable")
    try:
        raw = control_path.read_bytes()
    except OSError as exc:
        raise _server_error(FRP_PROTOCOL_ERROR, "control file is missing or unreadable") from exc
    if len(raw) > MAX_CONTROL_BYTES:
        raise _server_error(FRP_PROTOCOL_ERROR, "control file exceeds 64KiB")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise _server_error(FRP_PROTOCOL_ERROR, "control file is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise _server_error(FRP_PROTOCOL_ERROR, "control file must be a JSON object")
    allowed = {"schemaVersion", "generation", "runId", "updatedAt", "config"}
    if set(payload) - allowed:
        raise _server_error(FRP_PROTOCOL_ERROR, "control file has unknown fields")
    if payload.get("schemaVersion") != 1:
        raise _server_error(FRP_PROTOCOL_ERROR, "unsupported control schemaVersion")
    if payload.get("generation") != generation or isinstance(payload.get("generation"), bool):
        raise _server_error(FRP_PROTOCOL_ERROR, "control generation mismatch")
    if payload.get("runId") != run_id:
        raise _server_error(FRP_PROTOCOL_ERROR, "control runId mismatch")
    updated_at = payload.get("updatedAt")
    if not isinstance(updated_at, (int, float)) or isinstance(updated_at, bool):
        raise _server_error(FRP_PROTOCOL_ERROR, "control updatedAt is invalid")
    config = payload.get("config")
    if not isinstance(config, dict):
        raise _server_error(FRP_CONFIG_INVALID, "control config must be an object")
    encoded = json.dumps(
        config, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    if len(encoded) > MAX_CONFIG_BYTES:
        raise _server_error(FRP_CONFIG_INVALID, "control config exceeds 16KiB")
    return config_from_control(config)


class ThreadClientRunner:
    """
    # 受管线程中的 FRP 客户端运行器 / FRP client runner inside a managed thread

    由 project/sys/frp.py 创建并持有；线程内创建独立 asyncio 事件循环并运行 FrpClient._serve。
    start() 非阻塞；stop() 通过 call_soon_threadsafe 触发客户端停止并 join；线程为 daemon，配置
    读取失败或异常会写入 terminal FAILED 运行时文件。token 只保存在内存，stop() 后清空。
    Created and owned by project/sys/frp.py; the thread owns a private asyncio loop running
    FrpClient._serve. start() is non-blocking; stop() requests stop via call_soon_threadsafe and
    joins; the thread is daemon; control-read failures/errors write a terminal FAILED runtime file.
    The token stays in memory only and is cleared by stop().
    """

    def __init__(self, *, runtime_path: str, generation: int, run_id: str, auth_token: str) -> None:
        """# 构造运行器（不启动）。Construct the runner (does not start)."""
        self.runtime_path = Path(runtime_path)
        self.generation = int(generation)
        self.run_id = str(run_id)
        self.auth_token = str(auth_token)
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: FrpClient | None = None
        self._exited = threading.Event()
        self._stop_requested = threading.Event()
        self._lock = threading.Lock()

    def start(self) -> None:
        """# 启动线程（幂等）。Start the daemon thread (idempotent)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._exited.clear()
            self._thread = threading.Thread(
                target=self._thread_main,
                name=f"frp-client-g{self.generation}",
                daemon=True,
            )
            self._thread.start()

    def _thread_main(self) -> None:
        """# 线程入口：私有事件循环运行 FrpClient。Thread entry: run FrpClient on a private loop."""
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        client: FrpClient | None = None
        try:
            control_path = self.runtime_path.with_name(f"control-g{self.generation}.json")
            try:
                config = _read_control(control_path, self.generation, self.run_id)
            except ServerError as exc:
                _write_terminal_runtime(
                    self.runtime_path, self.generation, self.run_id, exc.code, exc.message
                )
                _unlink(control_path)
                return
            client = FrpClient(
                config,
                auth_token=self.auth_token,
                runtime_path=str(self.runtime_path),
                generation=self.generation,
            )
            client._generation_run_id = self.run_id
            self._client = client
            if self._stop_requested.is_set():
                client._request_stop()
            loop.run_until_complete(client._serve())
        except BaseException:  # noqa: BLE001 - thread boundary: publish FAILED and exit
            if client is not None:
                with contextlib.suppress(Exception):
                    loop.run_until_complete(
                        client._terminal_failed(FRP_PROTOCOL_ERROR, "unexpected frp client error")
                    )
            else:
                _write_terminal_runtime(
                    self.runtime_path,
                    self.generation,
                    self.run_id,
                    FRP_PROTOCOL_ERROR,
                    "unexpected frp client error",
                )
        finally:
            if client is not None:
                with contextlib.suppress(Exception):
                    loop.run_until_complete(client.close())
            with contextlib.suppress(Exception):
                loop.close()
            self._exited.set()

    def is_alive(self) -> bool:
        """# 线程是否仍存活。Whether the thread is still alive."""
        return self._thread is not None and self._thread.is_alive()

    def stop(self, timeout: float = 8.0) -> bool:
        """# 请求停止并等待线程退出；返回是否已停止。Request stop and join; return stopped."""
        self._stop_requested.set()
        loop, client = self._loop, self._client
        if loop is not None and client is not None:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(client._request_stop)
        if self._thread is not None:
            self._thread.join(timeout)
        self.auth_token = ""
        return not self.is_alive()


if _MODULE_SELF_REGISTERED:
    _sys.modules.pop(__name__, None)

__all__ = [
    "FrpCipher",
    "FrpClient",
    "FrpConnectionClosed",
    "FrpMessage",
    "FrpProtocol",
    "FrpProxy",
    "HttpProxy",
    "HttpsProxy",
    "TcpProxy",
    "ThreadClientRunner",
    "UdpProxy",
    "YamuxSession",
    "YamuxStream",
    "aes128_cfb128_decrypt",
    "aes128_cfb128_encrypt",
    "aes128_decrypt_block",
    "aes128_encrypt_block",
    "derive_frp_key",
    "privilege_key",
]
