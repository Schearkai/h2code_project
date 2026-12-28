"""
# 临时数据存储 / Temporary data store (ctx.temp)

ctx.temp 后端：数据只存在 Manager 内存，不落盘；路径 [项目, 键...] 显式完整，无隐式前缀；
不禁止跨项目访问。使用扁平 tuple 键存于共享映射，避免嵌套代理写入歧义。
Backend of ctx.temp: data lives only in Manager memory, never on disk; paths [project, key...]
are fully explicit with no implicit prefix; cross-project access is allowed. Flat tuple keys in a
shared mapping avoid nested-proxy write ambiguity.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) _MISSING (object): # 未提供 default 的哨兵。Sentinel for omitted default.
```

## Classes
```
class TempStore: # temp 读写器（Manager/内存映射）。Temp reader/writer (Manager or mapping).
```

## Examples
```
from h2code.data.temp import TempStore

temp = TempStore()
temp.set(["abc", "mode"], "fast")
temp.get(["abc", "mode"])
# 返回: 'fast'
```
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping, MutableMapping
from typing import Any

from h2code.error import DataError

_MISSING = object()


def _check_value(value: Any) -> Any:
    """# 校验 temp 值为 JSON 原生类型。Validate a temp value as JSON-native."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_check_value(item) for item in value]
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise DataError(
                    "H2-2004", "Invalid temp path", context={"reason": "key must be str"}
                )
            result[key] = _check_value(item)
        return result
    raise DataError("H2-2003", "Invalid data value", context={"type": type(value).__name__})


class TempStore:
    """
    # 临时数据存储 / Temporary data store

    ## Examples
    ```
    from h2code.data.temp import TempStore

    temp = TempStore()
    temp.set(["sys", "pid"], 123)
    temp.get(["sys", "pid"])
    # 返回: 123
    ```
    """

    def __init__(
        self,
        mapping: MutableMapping[tuple[str, ...], Any] | None = None,
        *,
        lock: Any | None = None,
    ) -> None:
        """
        # 构造 temp 存储 / Construct the temp store

        ## Args
        ```
        mapping (MutableMapping[tuple[str, ...], Any] | None): # Manager 映射；None 用内置 dict。
            # Manager mapping; None uses an in-process dict.
        lock (Any | None): # 可选共享锁；None 用内置 RLock。Optional shared lock or None.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self._mapping: MutableMapping[tuple[str, ...], Any] = mapping if mapping is not None else {}
        self._lock = lock if lock is not None else threading.RLock()

    def _split(self, path: Iterable[object]) -> tuple[str, ...]:
        """# 校验并转换显式 temp 路径。Validate and convert an explicit temp path."""
        parts = list(path)
        if len(parts) < 2:
            raise DataError("H2-2004", "Invalid temp path", context={"reason": "min 2 segments"})
        result: list[str] = []
        for index, item in enumerate(parts):
            if not isinstance(item, str) or not item or item in {".", ".."}:
                raise DataError("H2-2004", "Invalid temp path", context={"index": index})
            if "/" in item or "\\" in item or "\x00" in item:
                raise DataError("H2-2004", "Invalid temp path", context={"index": index})
            result.append(item)
        return tuple(result)

    def get(self, path: Iterable[object], default: Any = None) -> Any:
        """
        # 读取临时数据 / Read temp data

        ## Args
        ```
        path (Iterable[object]): # [项目, 键...]。Path.
        default (Any): # 不存在时的默认值。Default when absent.
        ```

        ## Returns
        ```
        Any: # 值或 default。Value or default.
        ```
        """
        key = self._split(path)
        with self._lock:
            return self._mapping.get(key, default)

    def set(self, path: Iterable[object], value: Any) -> None:
        """
        # 写入临时数据 / Write temp data

        ## Args
        ```
        path (Iterable[object]): # [项目, 键...]。Path.
        value (Any): # JSON 原生值。JSON-native value.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```

        ## Raises
        ```
        DataError: # 路径/值非法（H2-2004/2003）。Invalid path/value.
        ```
        """
        key = self._split(path)
        checked = _check_value(value)
        with self._lock:
            self._mapping[key] = checked

    def delete(self, path: Iterable[object]) -> bool:
        """
        # 删除临时数据 / Delete temp data

        ## Args
        ```
        path (Iterable[object]): # [项目, 键...]。Path.
        ```

        ## Returns
        ```
        bool: # 是否存在并删除。Whether it existed and was removed.
        ```
        """
        key = self._split(path)
        with self._lock:
            if key in self._mapping:
                del self._mapping[key]
                return True
            return False

    def exists(self, path: Iterable[object]) -> bool:
        """
        # 判断临时数据是否存在 / Check whether temp data exists

        ## Args
        ```
        path (Iterable[object]): # [项目, 键...]。Path.
        ```

        ## Returns
        ```
        bool: # 是否存在。Whether it exists.
        ```
        """
        key = self._split(path)
        with self._lock:
            return key in self._mapping

    def keys(self, path: Iterable[object]) -> list[tuple[str, ...]]:
        """
        # 列出某项目/前缀下的临时键 / List temp keys under a project/prefix

        ## Args
        ```
        path (Iterable[object]): # [项目, ...] 前缀。Prefix path.
        ```

        ## Returns
        ```
        list[tuple[str, ...]]: # 匹配的完整键（升序）。Matching full keys (sorted).
        ```
        """
        prefix = tuple(self._split(list(path) + ["_"]))[:-1]
        with self._lock:
            keys = [key for key in self._mapping if key[: len(prefix)] == prefix]
        return sorted(keys)
