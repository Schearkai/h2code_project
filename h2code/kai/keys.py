"""
# 本机绑定 KAI 密钥 / Machine-bound KAI keys

从本机唯一 ID 派生稳定摘要，并与用户在 sys 设置的口令组合成实际加密密钥；
DataKeyProvider 读取 DataManager 的 ["sys", "kai", "pass"]，供 ModuleLoader 解密 .kai。
Derives a stable digest from the local machine id and combines it with the user passphrase
stored at ["sys", "kai", "pass"]; DataKeyProvider feeds the ModuleLoader that decrypts .kai.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) MIN_PASSPHRASE_CHARS (int): # 口令最少字符数 4。Minimum passphrase length.
(variable) PASS_PATH (tuple[str, str, str]): # sys 口令数据路径。sys passphrase data path.
```

## Classes
```
class DataKeyProvider: # 读取 sys/kai/pass 的 KeyProvider。KeyProvider reading sys/kai/pass.
```

## Functions
```
def get_machine_id() -> str | None:
    # 本机唯一 ID 的 SHA-256；平台不支持/读取失败返回 None。Hashed machine id or None.
def get_passphrase(data) -> str | None:
    # 读取并校验 sys 口令。Read and validate the sys passphrase.
def runtime_key(passphrase) -> str | None:
    # 口令 + 本机 ID 组成实际密钥。Passphrase plus machine id.
```
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    import winreg

MIN_PASSPHRASE_CHARS = 4
PASS_PATH: tuple[str, str, str] = ("sys", "kai", "pass")


def _read_raw_machine_id() -> str | None:
    """# 读取平台原始机器 ID（内部）。Read the raw platform machine id (internal)."""
    if sys.platform.startswith("linux"):
        try:
            return Path("/etc/machine-id").read_text(encoding="utf-8").strip()
        except OSError, UnicodeDecodeError:
            return None
    if sys.platform == "win32":
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography"
            ) as key:
                value, _ = winreg.QueryValueEx(key, "MachineGuid")
        except OSError:
            return None
        return str(value).strip()
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
            )
        except OSError, subprocess.SubprocessError:
            return None
        for line in (result.stdout or "").splitlines():
            if "IOPlatformUUID" in line:
                parts = line.split('"')
                if len(parts) >= 2:
                    return parts[-2].strip()
        return None
    return None


@lru_cache(maxsize=1)
def get_machine_id() -> str | None:
    """
    # 本机唯一 ID 摘要 / Hashed machine id

    平台唯一 ID 取 SHA-256；Linux 读 /etc/machine-id，macOS 读 IOPlatformUUID，
    Windows 读 MachineGuid；不支持或读取失败返回 None。结果按进程缓存。
    Hashes the platform id with SHA-256: Linux /etc/machine-id, macOS IOPlatformUUID,
    Windows MachineGuid; unsupported or unreadable returns None. Cached per process.

    ## Returns
    ```
    str | None: # 64 位十六进制摘要或 None。64-char hex digest or None.
    ```
    """
    raw = _read_raw_machine_id()
    if not raw:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_passphrase(data: Any) -> str | None:
    """
    # 读取并校验 KAI 口令 / Read and validate the KAI passphrase

    从 DataManager 的 ["sys", "kai", "pass"] 读取；非字符串或少于 MIN_PASSPHRASE_CHARS
    字符视为未配置。
    Reads ["sys", "kai", "pass"] from a DataManager-like object; non-strings or values
    shorter than MIN_PASSPHRASE_CHARS are treated as not configured.

    ## Args
    ```
    data (Any): # DataManager（或实现 get(path)）。DataManager-like object with get(path).
    ```

    ## Returns
    ```
    str | None: # 口令或 None。Passphrase or None.
    ```
    """
    value = data.get(PASS_PATH)
    if not isinstance(value, str) or len(value) < MIN_PASSPHRASE_CHARS:
        return None
    return value


def runtime_key(passphrase: Any) -> str | None:
    """
    # 组合机器绑定密钥 / Compose the machine-bound key

    实际密钥为“口令 + 本机唯一 ID 摘要”；口令无效或本机 ID 不可用时返回 None。
    The effective key is "passphrase + machine id digest"; invalid passphrases or an
    unavailable machine id return None.

    ## Args
    ```
    passphrase (Any): # KAI 口令。KAI passphrase.
    ```

    ## Returns
    ```
    str | None: # 实际加密密钥或 None。Effective key or None.
    ```
    """
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_CHARS:
        return None
    machine_id = get_machine_id()
    if not machine_id:
        return None
    return passphrase + machine_id


class DataKeyProvider:
    """
    # 数据口令 KeyProvider / Data-backed key provider

    实现 h2code.kai.KeyProvider：每次 get_key 都从 data 读取当前口令并叠加本机 ID，
    因此页面改口令后下一次 .kai 解密立即使用新值。不读取 .key/master.key。
    Implements h2code.kai.KeyProvider: every get_key reads the current passphrase from data and
    appends the machine id, so a passphrase change applies to the next .kai decryption. Never
    reads .key/master.key.

    ## Examples
    ```
    from h2code.kai import DataKeyProvider

    provider = DataKeyProvider(ctx.data)
    provider.get_key(Path("demo.kai"))
    ```
    """

    def __init__(self, data: Any) -> None:
        """
        # 构造数据口令提供者 / Construct the data-backed provider

        ## Args
        ```
        data (Any): # DataManager（或实现 get(path)）。DataManager-like object.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self._data = data

    def get_key(self, path: Path) -> str | None:
        """
        # 返回当前实际密钥 / Return the current effective key

        忽略 path（密钥全局唯一）；未配置口令或本机 ID 不可用时返回 None。
        Ignores path (one global key); returns None when no passphrase is configured or the
        machine id is unavailable.

        ## Args
        ```
        path (Path): # 容器路径（未使用）。Container path (unused).
        ```

        ## Returns
        ```
        str | None: # 实际密钥或 None。Effective key or None.
        ```
        """
        del path
        passphrase = get_passphrase(self._data)
        if passphrase is None:
            return None
        return runtime_key(passphrase)


__all__: list[str] = [
    "MIN_PASSPHRASE_CHARS",
    "PASS_PATH",
    "DataKeyProvider",
    "get_machine_id",
    "get_passphrase",
    "runtime_key",
]
