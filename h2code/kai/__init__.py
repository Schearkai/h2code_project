"""
# KAI 加密解密 / KAI encryption package

只负责文本/文件加解密、.kai 源码解密与运行时密钥组合：传入文本或文件 + 密钥；参数预设固定；
DataKeyProvider 读取 sys/kai/pass 并叠加本机唯一 ID；不读 master.key/.key 文件。
File/text encryption, .kai source decryption and runtime key composition: text/file + explicit
key; fixed preset parameters; DataKeyProvider reads sys/kai/pass and adds the local machine id;
no master.key/.key file reads.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class DataKeyProvider: # sys 口令 + 本机 ID KeyProvider。Data-backed key provider.
class KaiSourceLoader: # .kai 源码解密器。Decrypts .kai source.
class KeyProvider: # 粗略密钥提供者协议。Rough key provider protocol.
```

## Functions
```
def encrypt_text(text, key) -> bytes:
    # 加密文本。Encrypt text.
def decrypt_text(data, key) -> str:
    # 解密文本。Decrypt text.
def encrypt_bytes(data, key) -> bytes:
    # 加密字节。Encrypt bytes.
def decrypt_bytes(data, key) -> bytes:
    # 解密字节。Decrypt bytes.
def encrypt_file(source, key, *, output=None) -> Path:
    # 加密文件。Encrypt a file.
def decrypt_file(source, key, *, output=None) -> Path:
    # 解密文件。Decrypt a file.
def get_machine_id() -> str | None:
    # 本机唯一 ID 摘要。Hashed machine id.
def get_passphrase(data) -> str | None:
    # 读取并校验 sys 口令。Read/validate the sys passphrase.
def runtime_key(passphrase) -> str | None:
    # 口令 + 本机 ID。Passphrase plus machine id.
```
"""

from h2code.kai.container import MAGIC, seal, unseal
from h2code.kai.crypto import (
    KDF_ITERATIONS,
    KDF_SALT,
    KeyInput,
    decrypt_bytes,
    decrypt_file,
    decrypt_text,
    derive_key,
    encrypt_bytes,
    encrypt_file,
    encrypt_text,
)
from h2code.kai.keys import (
    MIN_PASSPHRASE_CHARS,
    PASS_PATH,
    DataKeyProvider,
    get_machine_id,
    get_passphrase,
    runtime_key,
)
from h2code.kai.loader import KaiSourceLoader, KeyProvider

__all__: list[str] = [
    "KDF_ITERATIONS",
    "KDF_SALT",
    "MAGIC",
    "MIN_PASSPHRASE_CHARS",
    "PASS_PATH",
    "DataKeyProvider",
    "KaiSourceLoader",
    "KeyInput",
    "KeyProvider",
    "decrypt_bytes",
    "decrypt_file",
    "decrypt_text",
    "derive_key",
    "encrypt_bytes",
    "encrypt_file",
    "encrypt_text",
    "get_machine_id",
    "get_passphrase",
    "runtime_key",
    "seal",
    "unseal",
]
