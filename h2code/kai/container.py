"""
# KAI 加密容器 / KAI sealed container

固定格式（预设、不可配置）：magic "H2KAI001" + 格式版本 1 + 12 字节随机 nonce + AES-256-GCM
密文（含 tag）；AAD 为 magic+版本。密钥由调用方显式传入（见 crypto.py 的固定 KDF）。
Fixed format (preset, not configurable): magic "H2KAI001" + format version 1 + 12-byte random
nonce + AES-256-GCM ciphertext (with tag); AAD is magic+version. The key is supplied explicitly
by the caller (see the fixed KDF in crypto.py).

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) MAGIC (bytes): # 容器魔数 b"H2KAI001"。Container magic.
(variable) FORMAT_VERSION (int): # 格式版本，固定 1。Format version, fixed 1.
(variable) NONCE_LEN (int): # nonce 长度 12 字节。Nonce length in bytes.
(variable) KEY_LEN (int): # 派生密钥长度 32 字节。Derived key length in bytes.
```

## Functions
```
def seal(plaintext: bytes, key: bytes) -> bytes:
    # 加密字节为容器。Encrypt bytes into a container.
def unseal(data: bytes, key: bytes) -> bytes:
    # 从容器解密字节。Decrypt a container into bytes.
```

## Examples
```
from h2code.kai.container import seal, unseal
from h2code.kai.crypto import derive_key

key = derive_key("secret")
token = seal(b"hello", key)
unseal(token, key)
# 返回: b'hello'
```
"""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from h2code.error import KaiError

MAGIC = b"H2KAI001"
FORMAT_VERSION = 1
NONCE_LEN = 12
KEY_LEN = 32
_HEADER_LEN = len(MAGIC) + 1


def seal(plaintext: bytes, key: bytes) -> bytes:
    """
    # 加密字节 / Encrypt bytes

    ## Args
    ```
    plaintext (bytes): # 明文。Plaintext.
    key (bytes): # 32 字节密钥。32-byte key.
    ```

    ## Returns
    ```
    bytes: # 容器字节。Container bytes.
    ```

    ## Raises
    ```
    KaiError: # 加密失败（H2-8001）。Encryption failure (H2-8001).
    ```
    """
    if not isinstance(key, bytes) or len(key) != KEY_LEN:
        raise KaiError("H2-8001", "Encryption failed", context={"reason": "bad key length"})
    header = MAGIC + bytes([FORMAT_VERSION])
    nonce = os.urandom(NONCE_LEN)
    try:
        ciphertext = AESGCM(key).encrypt(nonce, plaintext, header)
    except Exception as exc:  # noqa: BLE001 - cryptography boundary
        raise KaiError("H2-8001", "Encryption failed", cause=exc) from exc
    return header + nonce + ciphertext


def unseal(data: bytes, key: bytes) -> bytes:
    """
    # 解密字节 / Decrypt bytes

    ## Args
    ```
    data (bytes): # 容器字节。Container bytes.
    key (bytes): # 32 字节密钥。32-byte key.
    ```

    ## Returns
    ```
    bytes: # 明文字节。Plaintext bytes.
    ```

    ## Raises
    ```
    KaiError: # 密钥错误/数据损坏/篡改（H2-8002）。Wrong key/corrupt/tampered data (H2-8002).
    ```
    """
    if not isinstance(key, bytes) or len(key) != KEY_LEN:
        raise KaiError("H2-8002", "Decryption failed", context={"reason": "bad key length"})
    if not isinstance(data, bytes) or len(data) < _HEADER_LEN + NONCE_LEN + 16:
        raise KaiError("H2-8002", "Decryption failed", context={"reason": "truncated container"})
    if data[: len(MAGIC)] != MAGIC:
        raise KaiError("H2-8002", "Decryption failed", context={"reason": "bad magic"})
    if data[len(MAGIC)] != FORMAT_VERSION:
        raise KaiError("H2-8002", "Decryption failed", context={"reason": "bad format version"})
    header = data[:_HEADER_LEN]
    nonce = data[_HEADER_LEN : _HEADER_LEN + NONCE_LEN]
    ciphertext = data[_HEADER_LEN + NONCE_LEN :]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, header)
    except InvalidTag as exc:
        raise KaiError(
            "H2-8002", "Decryption failed", context={"reason": "authentication failed"}
        ) from exc
    except Exception as exc:  # noqa: BLE001 - cryptography boundary
        raise KaiError("H2-8002", "Decryption failed", cause=exc) from exc


__all__: list[str] = ["FORMAT_VERSION", "KEY_LEN", "MAGIC", "NONCE_LEN", "seal", "unseal"]
