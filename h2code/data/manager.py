"""
# SQLite 数据管理器 / SQLite data manager

DataManager 负责持久数据（SQLite-only）与日志库访问：路径 [项目, 数据库名, 字段...] 映射到
project/<项目>/data/<数据库名>.sqlite3；两段路径为整库，第三段起为字段/嵌套字段。
WAL + busy_timeout + BEGIN IMMEDIATE；每进程每库一个连接；写操作忙重试；不提供旧 API/旧格式兼容。
DataManager owns persistent data (SQLite-only) and the log database: [project, db, field...] maps
to project/<project>/data/<db>.sqlite3; two segments address the whole DB and the third onward
address fields/nested fields. WAL + busy_timeout + BEGIN IMMEDIATE; one connection per DB per
process; busy retries on writes; no legacy API/format compatibility.
WSL1（Microsoft Linux kernel、非 WSL2）跨进程 WAL 锁不可靠，自动回退 TRUNCATE。
WSL1 (Microsoft Linux kernel, not WSL2): cross-process WAL locks fail; use TRUNCATE.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) _MISSING (object): # 区分“未传 default”的哨兵。Sentinel for an omitted default.
```

## Classes
```
class DataManager: # SQLite 持久库与日志库访问器。SQLite persistent/log data access.
```
"""

from __future__ import annotations

import json
import math
import os
import platform
import re
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping, MutableMapping
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

from h2code.data.temp import TempStore
from h2code.error import DataError

_MISSING = object()
_UNSET = object()
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_BUSY_RETRIES = 3
_BUSY_BASE_DELAY = 0.05
_SQLITE_TIMEOUT = 5.0
MAIN_STATE_KEY = "main"
_T = TypeVar("_T")


@lru_cache(maxsize=1)
def _sqlite_journal_mode() -> str:
    """# SQLite 日志模式；仅 Linux 探测 WSL1 并回退 TRUNCATE。SQLite mode; WSL1 TRUNCATE fallback.

    非 Linux 不触发 platform 探测（Windows 首次 platform.uname 可能耗时）。Non-Linux returns WAL
    without platform probing (Windows' first uname probe can be costly).
    """
    if not sys.platform.startswith("linux"):
        return "WAL"
    try:
        release = platform.release().lower()
    except OSError:
        return "WAL"
    if "microsoft" in release and "wsl2" not in release:
        return "TRUNCATE"
    return "WAL"


def _validate_name(value: object, *, kind: str) -> str:
    """# 校验项目/数据库名。Validate a project/database name."""
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise DataError("H2-2001", "Invalid data path", context={"part": kind})
    if "/" in value or "\\" in value or "\x00" in value or not _SAFE_NAME.fullmatch(value):
        raise DataError("H2-2001", "Invalid data path", context={"part": kind, "value": value[:80]})
    return value


def _validate_key(value: object, *, kind: str) -> str:
    """# 校验字段/临时键名。Validate a field/temp key name."""
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise DataError("H2-2001", "Invalid data path", context={"part": kind})
    if "/" in value or "\\" in value or "\x00" in value:
        raise DataError("H2-2001", "Invalid data path", context={"part": kind, "value": value[:80]})
    return value


def _check_json_value(value: Any, *, where: str = "$") -> Any:
    """# 校验并返回 JSON 原生值。Validate and return a JSON-native value."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DataError("H2-2003", "Invalid data value", context={"where": where})
        return value
    if isinstance(value, (list, tuple)):
        return [
            _check_json_value(item, where=f"{where}[{index}]") for index, item in enumerate(value)
        ]
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise DataError("H2-2003", "Invalid data value", context={"where": where})
            result[key] = _check_json_value(item, where=f"{where}.{key}")
        return result
    raise DataError(
        "H2-2003",
        "Invalid data value",
        context={"where": where, "type": type(value).__name__},
    )


class DataManager:
    """
    # SQLite 数据管理器 / SQLite data manager

    root 为运行根（仓库根）；项目数据位于 root/project/<id>/data/<db>.sqlite3；sys/log 是
    日志库（logs 表），其余库是 kv 表。跨项目读写允许；所有路径必须显式完整。
    构造只依赖 data（共享数据映射）、temp（共享临时存储）和 root（运行根路径）；主进程状态记录在
    data["main"]（默认 False，退出置 True），save() 保存/落盘 SQLite 文件。
    root is the runtime root; project data lives at root/project/<id>/data/<db>.sqlite3; sys/log is
    the log DB (logs table) and other DBs use the kv table. Cross-project access is allowed; every
    path must be explicit. Construction only needs data (shared data mapping), temp (shared temp
    store) and root; main-process state lives in data["main"] (False by default, True on exit) and
    save() persists SQLite files.

    ## Examples
    ```
    from pathlib import Path
    from h2code.data.manager import DataManager

    manager = DataManager(Path("./h2root"))
    manager.set(["sys", "data", "admin"], "123")
    manager.get(["sys", "data", "admin"])
    # 返回: '123'
    ```
    """

    def __init__(
        self,
        root: str | Path,
        *,
        data: MutableMapping[str, Any] | None = None,
        temp: TempStore | MutableMapping[tuple[str, ...], Any] | None = None,
    ) -> None:
        """
        # 构造数据管理器 / Construct the data manager

        ## Args
        ```
        root (str | Path): # 运行根（仓库根）。Runtime root.
        data (MutableMapping[str, Any] | None): # 共享数据映射；None 用本地 dict。Shared data map.
        temp (TempStore | MutableMapping | None): # 共享临时存储；None 用本地 TempStore。Temp store.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```
        """
        self.root = Path(root).resolve()
        self.project_root = self.root / "project"
        self.data: MutableMapping[str, Any] = data if data is not None else {}
        if isinstance(temp, TempStore):
            self.temp = temp
        elif temp is not None:
            self.temp = TempStore(temp)
        else:
            self.temp = TempStore()
        if MAIN_STATE_KEY not in self.data:
            self.data[MAIN_STATE_KEY] = False
        self._lock = threading.RLock()
        self._connections: dict[tuple[str, str], sqlite3.Connection] = {}
        self._closed = False

    @property
    def main_state(self) -> bool:
        """# 主进程状态：False=正常，True=退出/正在退出。Main state: False normal, True exiting."""
        return bool(self.data.get(MAIN_STATE_KEY, False))

    @main_state.setter
    def main_state(self, value: bool) -> None:
        """# 设置主进程状态。Set main-process state."""
        self.data[MAIN_STATE_KEY] = bool(value)

    # -- paths ----------------------------------------------------------

    def _split(self, path: Iterable[object]) -> tuple[str, str, tuple[str, ...]]:
        """# 拆分并校验 [项目, 数据库, 字段...]。Split/validate [project, db, fields...]."""
        parts = list(path)
        if len(parts) < 2:
            raise DataError("H2-2001", "Invalid data path", context={"reason": "min 2 segments"})
        project = _validate_name(parts[0], kind="project")
        db = _validate_name(parts[1], kind="database")
        keys = tuple(_validate_key(item, kind="field") for item in parts[2:])
        return project, db, keys

    def path_for(self, project: str, db: str) -> Path:
        """
        # 返回数据库文件路径 / Return the database file path

        ## Args
        ```
        project (str): # 项目 ID。Project id.
        db (str): # 数据库名。Database name.
        ```

        ## Returns
        ```
        Path: # project/<id>/data/<db>.sqlite3。Database file path.
        ```
        """
        p = _validate_name(project, kind="project")
        d = _validate_name(db, kind="database")
        return self.project_root / p / "data" / f"{d}.sqlite3"

    # -- connections ----------------------------------------------------

    def _connect(self, project: str, db: str) -> sqlite3.Connection:
        """# 打开/复用连接并初始化 schema。Open/reuse a connection and initialize schema."""
        key = (project, db)
        conn = self._connections.get(key)
        if conn is not None:
            return conn
        path = self.path_for(project, db)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(path.parent, 0o700)
            except OSError:
                pass
            conn = sqlite3.connect(
                str(path), timeout=_SQLITE_TIMEOUT, isolation_level=None, check_same_thread=False
            )
        except (OSError, sqlite3.Error) as exc:
            raise DataError(
                "H2-2002", "Data storage failure", context={"project": project, "db": db}, cause=exc
            ) from exc
        try:
            conn.execute("PRAGMA journal_mode=" + _sqlite_journal_mode())
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA synchronous=NORMAL")
            if (project, db) == ("sys", "log"):
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS logs ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, level TEXT NOT NULL, "
                    "project TEXT NOT NULL, pid INTEGER, thread TEXT, message TEXT NOT NULL, "
                    "context TEXT, code TEXT, trace_id TEXT)"
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_ts ON logs(ts)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_level ON logs(level)")
            else:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS kv ("
                    "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL)"
                )
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
        except sqlite3.Error as exc:
            conn.close()
            raise DataError(
                "H2-2002", "Data storage failure", context={"project": project, "db": db}, cause=exc
            ) from exc
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        self._connections[key] = conn
        return conn

    def _read_conn(self, project: str, db: str) -> sqlite3.Connection | None:
        """# 打开只读目标（库不存在返回 None，不创建文件）。Open for read; None when absent."""
        path = self.path_for(project, db)
        if not path.is_file():
            return None
        return self._connect(project, db)

    def _run(self, operation: Callable[[], _T]) -> _T:
        """# 执行 SQL 操作并处理 busy 重试/错误映射。Run SQL with busy retries and error mapping."""
        last: BaseException | None = None
        for attempt in range(_BUSY_RETRIES):
            try:
                return operation()
            except sqlite3.OperationalError as exc:
                last = exc
                message = str(exc).lower()
                if "locked" not in message and "busy" not in message:
                    break
                time.sleep(_BUSY_BASE_DELAY * (2**attempt))
            except sqlite3.Error as exc:
                last = exc
                break
        raise DataError("H2-2002", "Data storage failure", cause=last) from last

    def _write(self, conn: sqlite3.Connection, work: Callable[[sqlite3.Connection], _T]) -> _T:
        """# 在 BEGIN IMMEDIATE 事务中写并重试。Write inside BEGIN IMMEDIATE with retries."""

        def attempt() -> _T:
            conn.execute("BEGIN IMMEDIATE")
            try:
                result = work(conn)
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
            return result

        return self._run(attempt)

    # -- kv helpers -----------------------------------------------------

    def _read_rows(self, conn: sqlite3.Connection) -> dict[str, Any]:
        """# 读取整个 KV 库。Read all key/value rows of a database."""
        rows = conn.execute("SELECT key, value FROM kv ORDER BY key").fetchall()
        result: dict[str, Any] = {}
        for key, raw in rows:
            try:
                result[str(key)] = json.loads(raw)
            except (TypeError, ValueError) as exc:
                raise DataError(
                    "H2-2002", "Data storage failure", context={"key": str(key)}
                ) from exc
        return result

    def _write_row(self, conn: sqlite3.Connection, key: str, value: Any) -> None:
        """# UPSERT 一行 KV。UPSERT one kv row."""
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        conn.execute(
            "INSERT INTO kv(key, value, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, raw, time.time()),
        )

    # -- public kv API --------------------------------------------------

    def get(self, path: Iterable[object], default: Any = _UNSET) -> Any:
        """
        # 读取数据 / Read data

        两段路径返回整库字段字典（库不存在/为空且显式给了 default 时返回 default；读取不创建库）；
        三段起返回字段/嵌套字段；不存在返回 default（未给 default 时为 None）；sys/log 只支持两段
        读取日志列表。
        Two segments return the whole database dict (missing/empty DB returns an explicit default;
        reads never create a DB); three or more return a field/nested field; missing returns default
        (None when omitted); sys/log only supports two-segment log listing.

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        default (Any): # 不存在时的默认值（缺省 None）。Default when absent (None if omitted).
        ```

        ## Returns
        ```
        Any: # 读取到的值或 default。Value or default.
        ```
        """
        project, db, keys = self._split(path)
        if (project, db) == ("sys", "log") and keys:
            raise DataError(
                "H2-2001",
                "Invalid data path",
                context={"reason": "log only supports two-segment reads"},
            )
        fallback = None if default is _UNSET else default
        with self._lock:
            if (project, db) == ("sys", "log"):
                conn = self._read_conn(project, db)
                if conn is None:
                    return []
                return self._read_logs(conn, limit=None)
            conn = self._read_conn(project, db)
            if conn is None:
                return fallback
            rows = self._run(lambda: self._read_rows(conn))
            if not keys:
                if not rows and default is not _UNSET:
                    return fallback
                return rows
            if keys[0] not in rows:
                return fallback
            value = rows[keys[0]]
            for key in keys[1:]:
                if not isinstance(value, dict) or key not in value:
                    return fallback
                value = value[key]
            return value

    def set(self, path: Iterable[object], value: Any) -> None:
        """
        # 写入数据 / Write data

        两段路径整库替换（value 必须是字典）；三段起写字段/嵌套字段；值必须是 JSON 原生类型。
        Two segments replace the whole database (value must be a dict); three or more write a
        field/nested field; values must be JSON-native.

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        value (Any): # 待写入值。Value to write.
        ```

        ## Returns
        ```
        None: # 无返回值。No return value.
        ```

        ## Raises
        ```
        DataError: # 路径/值非法或存储失败（H2-2001/2003/2002）。Invalid path/value/storage failure.
        ```
        """
        project, db, keys = self._split(path)
        checked = _check_json_value(value)
        if (project, db) == ("sys", "log"):
            raise DataError(
                "H2-2001", "Invalid data path", context={"reason": "log is append-only"}
            )
        with self._lock:
            conn = self._connect(project, db)
            if not keys:
                if not isinstance(checked, dict):
                    raise DataError(
                        "H2-2003",
                        "Invalid data value",
                        context={"reason": "whole database must be a dict"},
                    )
                for key in checked:
                    _validate_key(key, kind="field")

                def replace_all(c: sqlite3.Connection) -> None:
                    c.execute("DELETE FROM kv")
                    for key, item in checked.items():
                        self._write_row(c, key, item)

                self._write(conn, replace_all)
                return

            def write_field(c: sqlite3.Connection) -> None:
                top = keys[0]
                if len(keys) == 1:
                    self._write_row(c, top, checked)
                    return
                row = c.execute("SELECT value FROM kv WHERE key=?", (top,)).fetchone()
                try:
                    root_value: Any = json.loads(row[0]) if row is not None else {}
                except TypeError, ValueError:
                    root_value = {}
                if not isinstance(root_value, dict):
                    root_value = {}
                cursor = root_value
                for part in keys[1:-1]:
                    child = cursor.get(part)
                    if not isinstance(child, dict):
                        child = {}
                        cursor[part] = child
                    cursor = child
                cursor[keys[-1]] = checked
                self._write_row(c, top, root_value)

            self._write(conn, write_field)

    def delete(self, path: Iterable[object]) -> bool:
        """
        # 删除数据 / Delete data

        两段路径清空整库；三段起删除字段/嵌套字段。返回是否确有删除。
        Two segments clear the whole database; three or more delete a field/nested field.
        Returns whether anything was removed.

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        ```

        ## Returns
        ```
        bool: # 是否有数据被删除。Whether something was removed.
        ```
        """
        project, db, keys = self._split(path)
        if (project, db) == ("sys", "log"):
            raise DataError(
                "H2-2001", "Invalid data path", context={"reason": "log is append-only"}
            )
        with self._lock:
            if not self.path_for(project, db).is_file():
                return False
            conn = self._connect(project, db)
            if not keys:

                def clear_all(c: sqlite3.Connection) -> bool:
                    count = c.execute("SELECT COUNT(*) FROM kv").fetchone()[0]
                    c.execute("DELETE FROM kv")
                    return bool(count)

                return self._write(conn, clear_all)

            def remove_field(c: sqlite3.Connection) -> bool:
                top = keys[0]
                row = c.execute("SELECT value FROM kv WHERE key=?", (top,)).fetchone()
                if row is None:
                    return False
                if len(keys) == 1:
                    c.execute("DELETE FROM kv WHERE key=?", (top,))
                    return True
                try:
                    root_value: Any = json.loads(row[0])
                except TypeError, ValueError:
                    return False
                if not isinstance(root_value, dict):
                    return False
                cursor: Any = root_value
                for part in keys[1:-1]:
                    if not isinstance(cursor, dict) or part not in cursor:
                        return False
                    cursor = cursor[part]
                if not isinstance(cursor, dict) or keys[-1] not in cursor:
                    return False
                del cursor[keys[-1]]
                self._write_row(c, top, root_value)
                return True

            return self._write(conn, remove_field)

    def exists(self, path: Iterable[object]) -> bool:
        """
        # 判断路径是否存在 / Check whether a path exists

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        ```

        ## Returns
        ```
        bool: # 是否存在。Whether it exists.
        ```
        """
        project, db, keys = self._split(path)
        if not keys:
            return self.path_for(project, db).is_file()
        if (project, db) == ("sys", "log"):
            raise DataError(
                "H2-2001",
                "Invalid data path",
                context={"reason": "log only supports two-segment reads"},
            )
        with self._lock:
            conn = self._read_conn(project, db)
            if conn is None:
                return False
            rows = self._run(lambda: self._read_rows(conn))
        if keys[0] not in rows:
            return False
        value = rows[keys[0]]
        for key in keys[1:]:
            if not isinstance(value, dict) or key not in value:
                return False
            value = value[key]
        return True

    def keys(self, path: Iterable[object]) -> list[str]:
        """
        # 读取字典的键 / List keys of a mapping

        两段路径返回库内顶层键；三段起返回该字段（字典）的键；非字典返回空列表。
        Two segments list top-level DB keys; three or more list keys of that field when it is a
        dict; non-dict values yield an empty list.

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        ```

        ## Returns
        ```
        list[str]: # 键列表。Key list.
        ```
        """
        project, db, _keys = self._split(path)
        value = self.get(path, _MISSING)
        if value is _MISSING:
            return []
        if value is None and not _keys:
            return []
        if isinstance(value, dict):
            return [str(key) for key in value]
        return []

    def items(self, path: Iterable[object]) -> list[tuple[str, Any]]:
        """
        # 读取字典的键值对 / List key/value pairs of a mapping

        ## Args
        ```
        path (Iterable[object]): # [项目, 数据库, 字段...]。Path.
        ```

        ## Returns
        ```
        list[tuple[str, Any]]: # 键值对列表；非字典为空。Pairs; empty for non-dict.
        ```
        """
        value = self.get(path, _MISSING)
        if isinstance(value, dict):
            return [(str(key), item) for key, item in value.items()]
        return []

    # -- log DB ---------------------------------------------------------

    def append_log(self, record: Mapping[str, Any]) -> int:
        """
        # 追加一行日志 / Append one log row

        ## Args
        ```
        record (Mapping[str, Any]): # 日志字段。Log fields.
        ```

        ## Returns
        ```
        int: # 新行 id。New row id.
        ```

        ## Raises
        ```
        DataError: # 存储失败（H2-2002）。Storage failure.
        ```
        """
        with self._lock:
            conn = self._connect("sys", "log")

            def insert(c: sqlite3.Connection) -> int:
                cursor = c.execute(
                    "INSERT INTO logs(ts, level, project, pid, thread, message, context, code, "
                    "trace_id) VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        float(record.get("ts", time.time())),
                        str(record.get("level", "INFO")),
                        str(record.get("project", "init")),
                        int(record.get("pid", os.getpid())),
                        str(record.get("thread", "")),
                        str(record.get("message", "")),
                        record.get("context"),
                        record.get("code"),
                        str(record.get("trace_id", "")),
                    ),
                )
                return int(cursor.lastrowid or 0)

            return self._write(conn, insert)

    def _read_logs(
        self,
        conn: sqlite3.Connection,
        *,
        limit: int | None = None,
        level: str | None = None,
        project: str | None = None,
        newest_first: bool = False,
    ) -> list[dict[str, Any]]:
        """# 查询日志行（内部）。Query log rows (internal)."""
        clauses: list[str] = []
        params: list[Any] = []
        if level is not None:
            clauses.append("level=?")
            params.append(level.upper())
        if project is not None:
            clauses.append("project=?")
            params.append(project)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        order = "DESC" if newest_first else "ASC"
        sql = (
            "SELECT id, ts, level, project, pid, thread, message, context, code, trace_id "
            f"FROM logs{where} ORDER BY id {order}"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.Error as exc:
            raise DataError(
                "H2-2002", "Data storage failure", context={"db": "sys/log"}, cause=exc
            ) from exc
        result: list[dict[str, Any]] = []
        for row in rows:
            context_value: Any = None
            if row[7]:
                try:
                    context_value = json.loads(row[7])
                except TypeError, ValueError:
                    context_value = None
            result.append(
                {
                    "id": int(row[0]),
                    "ts": float(row[1]),
                    "level": str(row[2]),
                    "project": str(row[3]),
                    "pid": row[4],
                    "thread": row[5],
                    "message": row[6],
                    "context": context_value,
                    "code": row[8],
                    "trace_id": row[9],
                }
            )
        return result

    def read_logs(
        self,
        *,
        limit: int | None = None,
        level: str | None = None,
        project: str | None = None,
        newest_first: bool = False,
    ) -> list[dict[str, Any]]:
        """
        # 查询日志 / Query logs

        ## Args
        ```
        limit (int | None): # 最多返回行数；None 全部。Max rows or None.
        level (str | None): # 按级别过滤。Level filter.
        project (str | None): # 按来源项目过滤。Project filter.
        newest_first (bool): # True 时按新到旧；默认旧到新。Newest first when True.
        ```

        ## Returns
        ```
        list[dict[str, Any]]: # 日志行列表。Log rows.
        ```
        """
        with self._lock:
            conn = self._read_conn("sys", "log")
            if conn is None:
                return []
            return self._run(
                lambda: self._read_logs(
                    conn, limit=limit, level=level, project=project, newest_first=newest_first
                )
            )

    def read_recent_logs(
        self,
        *,
        limit: int | None = 100,
        level: str | None = None,
        project: str | None = None,
        newest_first: bool = True,
    ) -> list[dict[str, Any]]:
        """
        # 读取 temp 最近日志环 / Read recent temp log ring

        读取 LogWriter 维护在 temp['sys','log'] 的环形缓存（所有级别，默认 300→裁剪 150）；不查 SQLite。
        Reads the ring kept by LogWriter in temp['sys','log'] (all levels; cap 300 -> last 150);
        does not touch SQLite.

        ## Args
        ```
        limit (int | None): # 最多返回条数；None 不截断。Max rows; None returns all.
        level (str | None): # 级别过滤（大写匹配）；None 不过滤。Level filter or None.
        project (str | None): # 项目过滤；None 不过滤。Project filter or None.
        newest_first (bool): # 新→旧或旧→新。Newest-first or oldest-first.
        ```

        ## Returns
        ```
        list[dict[str, Any]]: # 日志行（含 ts/level/project/message/context/code 等）。Log rows.
        ```
        """
        raw = self.temp.get(["sys", "log"], [])
        rows = (
            [dict(item) for item in raw if isinstance(item, Mapping)]
            if isinstance(raw, list)
            else []
        )
        if level is not None:
            wanted = str(level).upper()
            rows = [row for row in rows if str(row.get("level", "")).upper() == wanted]
        if project is not None:
            rows = [row for row in rows if str(row.get("project", "")) == str(project)]
        rows.sort(key=lambda row: float(row.get("ts") or 0.0), reverse=bool(newest_first))
        if limit is not None:
            rows = rows[: max(0, int(limit))]
        return rows

    def save(self) -> None:
        """
        # 保存数据文件 / Save data files

        提交并 WAL checkpoint 所有已打开的 SQLite 连接（不关闭）；退出前由运行时调用。
        Commits and WAL-checkpoints all open SQLite connections (without closing); called by runtime
        before exit.

        ## Returns
        ```
        None: # 无返回值；幂等。No return value; idempotent.
        ```
        """
        with self._lock:
            for conn in list(self._connections.values()):
                try:
                    conn.commit()
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                except sqlite3.Error:
                    pass

    def close(self) -> None:
        """
        # 保存并关闭所有连接 / Save and close all connections

        ## Returns
        ```
        None: # 无返回值；幂等。No return value; idempotent.
        ```
        """
        with self._lock:
            if self._closed:
                return
            self.save()
            self._closed = True
            for conn in self._connections.values():
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._connections.clear()
