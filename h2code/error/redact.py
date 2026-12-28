"""
# 错误/日志脱敏 / Error and log redaction

对敏感字段（password/token/secret/key/cookie/authorization 等）与常见 key=value 文本做脱敏；
用于日志 context 与错误返回，避免泄漏密钥。
Redacts sensitive fields (password/token/secret/key/cookie/authorization etc.) and common
key=value text; used for log context and error output to avoid leaking secrets.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) REDACTED (str): # 替换文本 "[REDACTED]"。Replacement text "[REDACTED]".
```

## Functions
```
def redact_text(text: str) -> str:
    # 脱敏文本中的 key=value 密钥片段。Redact secret key=value fragments in text.
def redact_value(value) -> Any:
    # 递归脱敏 JSON 结构中的敏感字段。Recursively redact sensitive fields in JSON-like data.
```

## Examples
```
from h2code.error.redact import redact_value

redact_value({"password": "admin", "user": "admin"})
# 返回: {'password': '[REDACTED]', 'user': 'admin'}
```
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

REDACTED = "[REDACTED]"
_SENSITIVE_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "credential",
    "csrf",
    "api_key",
    "apikey",
    "private",
    "master_key",
)
_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|cookie)\b\s*[:=]\s*[^\s,;]+"
)


def _is_sensitive_key(key: object) -> bool:
    """# 判断字段名是否敏感。Return whether a key name is sensitive."""
    name = str(key).lower()
    return any(part in name for part in _SENSITIVE_PARTS)


def redact_text(text: str) -> str:
    """
    # 脱敏文本 / Redact text

    ## Args
    ```
    text (str): # 原始文本。Raw text.
    ```

    ## Returns
    ```
    str: # 脱敏后的文本。Redacted text.
    ```
    """
    return _PATTERN.sub(lambda match: f"{match.group(1)}={REDACTED}", text)


def redact_value(value: Any) -> Any:
    """
    # 递归脱敏数据 / Recursively redact data

    ## Args
    ```
    value (Any): # 待脱敏数据（JSON 原生结构）。Data to redact (JSON-like).
    ```

    ## Returns
    ```
    Any: # 脱敏后的副本。Redacted copy.
    ```
    """
    if isinstance(value, Mapping):
        return {
            str(key): REDACTED if _is_sensitive_key(key) else redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


__all__: list[str] = ["REDACTED", "redact_text", "redact_value"]
