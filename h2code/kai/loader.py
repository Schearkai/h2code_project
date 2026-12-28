"""
# KAI 源码加载器 / KAI source loader

负责 .kai 加密源码容器的解密：需要调用方显式给 key 或 KeyProvider；不读 master.key/.key。
运行时由 worker 注入 DataKeyProvider（读取 sys/kai/pass + 本机唯一 ID），密钥获取在 keys.py。
Decrypts .kai encrypted source containers: requires an explicit key or KeyProvider; never reads
master.key/.key. The worker injects DataKeyProvider (sys/kai/pass + machine id); key acquisition
lives in keys.py.

Author: Schear.kai
Email: schear.kai@gmail.com

## Classes
```
class KeyProvider: # 粗略密钥提供者协议（按路径返回 key/None）。Rough key provider protocol.
class KaiSourceLoader: # .kai 源码解密器。Decrypts .kai source.
```

## Examples
```
from pathlib import Path
from h2code.kai.loader import KaiSourceLoader

loader = KaiSourceLoader(key="secret")
# loader.decrypt_source(Path("abc.kai"))  # 需要真实 .kai 文件
```
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from h2code.error import KaiError
from h2code.kai.crypto import KeyInput, decrypt_text


@runtime_checkable
class KeyProvider(Protocol):
    """# 粗略密钥提供者协议 / Rough key provider protocol"""

    def get_key(self, path: Path) -> KeyInput | None:
        """# 按容器路径返回密钥或 None。Return key for a container path or None."""
        ...


class KaiSourceLoader:
    """
    # .kai 源码解密器 / .kai source decryptor

    只负责解密为 Python 源码字符串；编译/执行由 module 加载器统一处理。
    Only decrypts to Python source text; compilation/execution is handled by the module loader.

    ## Attributes
    ```
    key (KeyInput | None): # 显式密钥。Explicit key.
    key_provider (KeyProvider | None): # 可选密钥提供者。Optional key provider.
    ```

    ## Examples
    ```
    from pathlib import Path
    from h2code.kai.loader import KaiSourceLoader

    loader = KaiSourceLoader(key="secret")
    loader.key
    # 返回: 'secret'
    ```
    """

    def __init__(
        self,
        *,
        key: KeyInput | None = None,
        key_provider: KeyProvider | None = None,
    ) -> None:
        """
        # 构造 KAI 源码解密器 / Construct the KAI source decryptor

        ## Args
        ```
        key (KeyInput | None): # 显式密钥；None 时尝试 key_provider。Explicit key or None.
        key_provider (KeyProvider | None): # 可选提供者；None 表示无密钥来源。Optional provider.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.key = key
        self.key_provider = key_provider

    def _resolve_key(self, path: Path) -> KeyInput:
        """# 解析密钥（不读 .key/master.key）。Resolve key (no .key/master.key reads)."""
        if self.key is not None:
            return self.key
        provider = self.key_provider
        if provider is not None:
            candidate = provider.get_key(path)
            if candidate is not None:
                return candidate
        raise KaiError(
            "H2-8002",
            "Decryption failed",
            context={"reason": "missing kai key", "file": path.name},
        )

    def decrypt_source(self, path: Path | str) -> str:
        """
        # 解密 .kai 为源码文本 / Decrypt .kai into source text

        ## Args
        ```
        path (Path | str): # .kai 文件。.kai container file.
        ```

        ## Returns
        ```
        str: # UTF-8 源码文本。UTF-8 source text.
        ```

        ## Raises
        ```
        KaiError: # 无密钥/读取/解密失败（H2-8002）。Missing key/read/decrypt failure (H2-8002).
        ```
        """
        file_path = Path(path)
        key = self._resolve_key(file_path)
        try:
            data = file_path.read_bytes()
        except OSError as exc:
            raise KaiError(
                "H2-8002", "Decryption failed", context={"file": file_path.name}, cause=exc
            ) from exc
        return decrypt_text(data, key)


__all__: list[str] = ["KaiSourceLoader", "KeyProvider"]
