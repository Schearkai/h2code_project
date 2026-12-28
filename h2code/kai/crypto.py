"""
# KAI 加解密 API / KAI encrypt/decrypt API

只做文件/文本加解密：调用方传入文本或文件 + 密钥；参数预先固定：
密钥经 PBKDF2-HMAC-SHA256（固定 salt/120000 次）派生 32 字节，再 AES-256-GCM 加密。
不读取 master.key/.key/配置；不做旧格式/旧哈希兼容；密钥获取由 keys.py（DataKeyProvider/runtime_key）负责。
Only file/text encryption: callers pass text or a file plus a key; parameters are fixed:
the key is derived to 32 bytes with PBKDF2-HMAC-SHA256 (fixed salt/120000 rounds) and used with
AES-256-GCM. No master.key/.key/config reads; no legacy format/hash compatibility; key
acquisition lives in keys.py (DataKeyProvider/runtime_key).

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) KDF_ITERATIONS (int): # PBKDF2 固定迭代次数。Fixed PBKDF2 iterations.
(variable) KDF_SALT (bytes): # 固定 salt。Fixed salt.
```

## Functions
```
def derive_key(key) -> bytes:
    # 把 str/bytes 密钥派生为 32 字节。Derive a 32-byte key from str/bytes.
def encrypt_bytes(data, key) -> bytes:
    # 加密字节。Encrypt bytes.
def decrypt_bytes(data, key) -> bytes:
    # 解密字节。Decrypt bytes.
def encrypt_text(text, key) -> bytes:
    # 加密文本。Encrypt text.
def decrypt_text(data, key) -> str:
    # 解密文本。Decrypt text.
def encrypt_file(source, key, *, output=None) -> Path:
    # 加密文件。Encrypt a file.
def decrypt_file(source, key, *, output=None) -> Path:
    # 解密文件。Decrypt a file.
```

## Examples
```
from h2code.kai import encrypt_text, decrypt_text

token = encrypt_text("hello", "secret")
decrypt_text(token, "secret")
# 返回: 'hello'
```
"""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

from h2code.error import KaiError
from h2code.kai.container import KEY_LEN, seal, unseal

type KeyInput = str | bytes
KDF_ITERATIONS = 120_000
KDF_SALT = b"h2code-kai-v1-salt"


def _key_bytes(key: KeyInput, *, code: str, message: str) -> bytes:
    """# 规范化密钥输入（内部）。Normalize key input (internal)."""
    if isinstance(key, str):
        raw = key.encode("utf-8")
    elif isinstance(key, bytes):
        raw = key
    else:
        raise KaiError(code, message, context={"reason": "key must be str or bytes"})
    if not raw:
        raise KaiError(code, message, context={"reason": "empty key"})
    return raw


def derive_key(key: KeyInput) -> bytes:
    """
    # 派生密钥 / Derive key

    ## Args
    ```
    key (KeyInput): # 传入的密钥（str 或 bytes）。Key (str or bytes).
    ```

    ## Returns
    ```
    bytes: # 32 字节密钥。32-byte key.
    ```

    ## Raises
    ```
    KaiError: # 密钥为空/类型错误（H2-8001）。Empty/invalid key (H2-8001).
    ```
    """
    raw = _key_bytes(key, code="H2-8001", message="Encryption failed")
    return hashlib.pbkdf2_hmac("sha256", raw, KDF_SALT, KDF_ITERATIONS, dklen=KEY_LEN)


def encrypt_bytes(data: bytes, key: KeyInput) -> bytes:
    """
    # 加密字节 / Encrypt bytes

    ## Args
    ```
    data (bytes): # 明文。Plaintext.
    key (KeyInput): # 密钥。Key.
    ```

    ## Returns
    ```
    bytes: # 容器字节。Container bytes.
    ```

    ## Raises
    ```
    KaiError: # 密钥/加密失败（H2-8001）。Key/encryption failure (H2-8001).
    ```
    """
    if not isinstance(data, bytes):
        raise KaiError("H2-8001", "Encryption failed", context={"reason": "data must be bytes"})
    return seal(data, derive_key(key))


def decrypt_bytes(data: bytes, key: KeyInput) -> bytes:
    """
    # 解密字节 / Decrypt bytes

    ## Args
    ```
    data (bytes): # 容器字节。Container bytes.
    key (KeyInput): # 密钥。Key.
    ```

    ## Returns
    ```
    bytes: # 明文字节。Plaintext bytes.
    ```

    ## Raises
    ```
    KaiError: # 密钥/解密失败（H2-8002）。Key/decryption failure (H2-8002).
    ```
    """
    raw = _key_bytes(key, code="H2-8002", message="Decryption failed")
    derived = hashlib.pbkdf2_hmac("sha256", raw, KDF_SALT, KDF_ITERATIONS, dklen=KEY_LEN)
    return unseal(data, derived)


def encrypt_text(text: str, key: KeyInput) -> bytes:
    """
    # 加密文本 / Encrypt text

    ## Args
    ```
    text (str): # 文本。Text.
    key (KeyInput): # 密钥。Key.
    ```

    ## Returns
    ```
    bytes: # 容器字节。Container bytes.
    ```
    """
    if not isinstance(text, str):
        raise KaiError("H2-8001", "Encryption failed", context={"reason": "text must be str"})
    return encrypt_bytes(text.encode("utf-8"), key)


def decrypt_text(data: bytes, key: KeyInput) -> str:
    """
    # 解密文本 / Decrypt text

    ## Args
    ```
    data (bytes): # 容器字节。Container bytes.
    key (KeyInput): # 密钥。Key.
    ```

    ## Returns
    ```
    str: # 文本。Text.
    ```

    ## Raises
    ```
    KaiError: # 解密失败或 UTF-8 非法（H2-8002）。Decrypt/UTF-8 failure (H2-8002).
    ```
    """
    plaintext = decrypt_bytes(data, key)
    try:
        return plaintext.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise KaiError("H2-8002", "Decryption failed", context={"reason": "invalid utf-8"}) from exc


def _default_encrypt_output(source: Path) -> Path:
    """# 默认加密输出路径（内部）。Default encryption output path (internal)."""
    if source.suffix == ".py":
        return source.with_suffix(".kai")
    return source.with_name(source.name + ".kai")


def _default_decrypt_output(source: Path) -> Path:
    """# 默认解密输出路径（内部）。Default decryption output path (internal)."""
    if source.suffix == ".kai":
        return source.with_suffix("")
    return source.with_name(source.name + ".dec")


def _read_file(source: Path, *, code: str, message: str) -> bytes:
    """# 读取文件（内部）。Read a file (internal)."""
    try:
        return source.read_bytes()
    except OSError as exc:
        raise KaiError(code, message, context={"file": source.name}, cause=exc) from exc


def _write_atomic(target: Path, data: bytes, *, code: str, message: str) -> None:
    """# 原子写入输出（内部）。Atomic output write (internal)."""
    if target.exists():
        raise KaiError(code, message, context={"reason": "output exists", "file": target.name})
    temp = target.with_name(f".{target.name}.tmp-{secrets.token_hex(4)}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(data)
        os.replace(temp, target)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise KaiError(code, message, context={"file": target.name}, cause=exc) from exc


def encrypt_file(source: Path | str, key: KeyInput, *, output: Path | str | None = None) -> Path:
    """
    # 加密文件 / Encrypt a file

    ## Args
    ```
    source (Path | str): # 源文件。Source file.
    key (KeyInput): # 密钥。Key.
    output (Path | str | None): # 输出路径；None 用默认。Output path or default.
    ```

    ## Returns
    ```
    Path: # 输出文件路径。Output file path.
    ```

    ## Raises
    ```
    KaiError: # 加密/文件/已存在失败（H2-8001）。Encryption/file/exists failure (H2-8001).
    ```
    """
    src = Path(source)
    target = Path(output) if output is not None else _default_encrypt_output(src)
    plaintext = _read_file(src, code="H2-8001", message="Encryption failed")
    token = encrypt_bytes(plaintext, key)
    _write_atomic(target, token, code="H2-8001", message="Encryption failed")
    return target


def decrypt_file(source: Path | str, key: KeyInput, *, output: Path | str | None = None) -> Path:
    """
    # 解密文件 / Decrypt a file

    ## Args
    ```
    source (Path | str): # 容器文件。Container file.
    key (KeyInput): # 密钥。Key.
    output (Path | str | None): # 输出路径；None 用默认。Output path or default.
    ```

    ## Returns
    ```
    Path: # 输出文件路径。Output file path.
    ```

    ## Raises
    ```
    KaiError: # 解密/文件/已存在失败（H2-8002）。Decryption/file/exists failure (H2-8002).
    ```
    """
    src = Path(source)
    target = Path(output) if output is not None else _default_decrypt_output(src)
    token = _read_file(src, code="H2-8002", message="Decryption failed")
    plaintext = decrypt_bytes(token, key)
    _write_atomic(target, plaintext, code="H2-8002", message="Decryption failed")
    return target


__all__: list[str] = [
    "KDF_ITERATIONS",
    "KDF_SALT",
    "KeyInput",
    "decrypt_bytes",
    "decrypt_file",
    "decrypt_text",
    "derive_key",
    "encrypt_bytes",
    "encrypt_file",
    "encrypt_text",
]
