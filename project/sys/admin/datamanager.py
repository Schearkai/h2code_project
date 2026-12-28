"""
# DataManager 信息浏览后端 / DataManager info browser backend

DataManagerService：仅 system 角色的 DataManager 浏览/编辑服务。发现 project/ 下项目与
data/*.sqlite3（kv 字段、sys/log 日志行、其他表只读），以及每个项目命名空间的 Manager temp
条目；kv 写入走 ctx.data（JSON 校验 + updated_at），日志行编辑/删除在受控 SQLite 事务内完成，
temp 写入/删除走 ctx.temp。仅 system 可调用；不提供裸 SQL 或 schema 修改。
DataManagerService: system-only DataManager browser/editor. Discovers projects and data/*.sqlite3
under project/ (kv fields, sys/log rows, other tables read-only) plus Manager temp entries by
project namespace. kv writes go through ctx.data (JSON validation + updated_at); log row edits and
deletes use controlled SQLite transactions; temp writes/deletes go through ctx.temp. No raw SQL or
schema edits.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from h2code.error import H2Error
from h2code.server import Response

LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
LOG_COLUMNS: tuple[str, ...] = (
    "id",
    "ts",
    "level",
    "project",
    "pid",
    "thread",
    "message",
    "context",
    "code",
    "trace_id",
)
ALLOWED_LOG_FIELDS: frozenset[str] = frozenset(
    {"ts", "level", "project", "pid", "thread", "message", "context", "code", "trace_id"}
)
_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_NO_STORE = {"cache-control": "no-store"}
_DB_LIMIT_MAX = 500


def _json_object(request: Any) -> dict[str, Any]:
    """# 解析 JSON 对象请求体（非法 → H2-7003）。Parse a JSON object body (H2-7003 on error)."""
    body = request.json()
    if not isinstance(body, dict):
        raise H2Error(
            "H2-7003", "Invalid HTTP request", context={"reason": "JSON body must be an object"}
        )
    return body


def _ok(payload: dict[str, Any]) -> Response:
    """# 成功 JSON 响应（no-store）。Success JSON response (no-store)."""
    return Response.json({"ok": True, **payload}, headers=_NO_STORE)


def _db_files(root: Path, data_dir: Path) -> list[Path]:
    """# 安全发现 data 下的普通 DB 文件（拒绝 symlink/越界/非法名；内部）。Discover DB files safely."""
    if data_dir.is_symlink() or not data_dir.is_dir():
        return []
    try:
        if not data_dir.resolve().is_relative_to(root):
            return []
        candidates = sorted(data_dir.iterdir(), key=lambda item: item.name)
    except OSError:
        return []
    result: list[Path] = []
    for item in candidates:
        if not item.name.endswith(".sqlite3") or item.name == ".sqlite3":
            continue
        stem = item.name[: -len(".sqlite3")]
        if stem in {"", ".", ".."} or not _NAME_RE.fullmatch(stem):
            continue
        if item.is_symlink() or not item.is_file():
            continue
        try:
            if not item.resolve().is_relative_to(root):
                continue
        except OSError:
            continue
        result.append(item)
    return result


class _DmError(Exception):
    """# 内部 DataManager 操作错误（转项目级 JSON 响应）。Internal DM error to JSON response."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class DataManagerService:
    """
    # DataManager 信息浏览服务 / DataManager info browser service

    data：project/<id>/data/<db>.sqlite3。kv 库的字段值通过 ctx.data 读写；带 logs 表的库
    （sys/log）支持筛选与受控行编辑/删除；其他表只读。temp：ctx.temp 中按项目命名空间分组
    （每个完整键首段是项目 id）；值必须是 JSON 原生类型；不落盘。
    """

    def _fail(self, ctx: Any, status: int, code: str, message: str) -> Response:
        """# 构造项目级错误响应（403/404/409/400）。Build a project-level error response."""
        try:
            ctx.log.warning("datamanager request failed", code=code, message=message, status=status)
        except Exception:  # noqa: BLE001 - logging must not mask the response
            pass
        return Response.json(
            {"ok": False, "code": code, "message": message},
            status=status,
            headers=_NO_STORE,
        )

    def _system(self, ctx: Any, request: Any) -> tuple[str | None, Response | None]:
        """# 认证并要求 system 角色（内部）。Authenticate and require the system role (internal)."""
        access = ctx.module.load_module("sys/admin/access")
        user, _token = access.require_api(ctx, request)
        profile = access.current_profile(ctx, request) or {}
        if profile.get("role") != "system":
            return None, self._fail(ctx, 403, "H2-7108", "Permission denied")
        return str(user), None

    def _root(self, ctx: Any) -> Path:
        """# 解析 root（内部）。Resolve the runtime root (internal)."""
        return Path(ctx.paths.root).resolve()

    def _projects(self, ctx: Any) -> list[dict[str, Any]]:
        """# 发现项目与数据库（仅 root 内真实目录/普通 DB 文件；内部）。Discover projects (internal)."""
        root = self._root(ctx)
        base = root / "project"
        projects: list[dict[str, Any]] = []
        try:
            children = sorted(base.iterdir(), key=lambda item: item.name)
        except OSError:
            return []
        for child in children:
            if child.name.startswith(".") or not _NAME_RE.fullmatch(child.name):
                continue
            if child.is_symlink() or not child.is_dir():
                continue
            try:
                if not child.resolve().is_relative_to(root):
                    continue
            except OSError:
                continue
            db_files = _db_files(root, child / "data")
            config_path = child / "config.json"
            if config_path.is_symlink() or not config_path.is_file():
                config_ok = False
            else:
                try:
                    config_ok = config_path.resolve().is_relative_to(root)
                except OSError:
                    config_ok = False
            if not config_ok and not db_files:
                continue
            name = child.name
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                if isinstance(config, dict) and isinstance(config.get("name"), str):
                    candidate = config["name"].strip()
                    if candidate:
                        name = candidate
            except OSError, ValueError:
                pass
            projects.append(
                {
                    "id": child.name,
                    "name": name,
                    "root": root,
                    "db_files": db_files,
                }
            )
        return projects

    def _find_project(self, projects: list[dict[str, Any]], project: Any) -> dict[str, Any]:
        """# 校验并返回项目条目（内部）。Validate and return a project entry (internal)."""
        if not isinstance(project, str) or not _NAME_RE.fullmatch(project):
            raise _DmError(404, "H2-7111", "Project not found")
        for item in projects:
            if item["id"] == project:
                return item
        raise _DmError(404, "H2-7111", "Project not found")

    def _db_path(self, project: dict[str, Any], db: Any) -> Path:
        """# 校验并返回数据库文件路径（内部）。Validate and return a DB file path (internal)."""
        if not isinstance(db, str) or db in {"", ".", ".."} or not _NAME_RE.fullmatch(db):
            raise _DmError(404, "H2-7111", "Database not found")
        expected = f"{db}.sqlite3"
        for path in project["db_files"]:
            if path.name != expected:
                continue
            try:
                if path.is_symlink() or not path.resolve().is_relative_to(project["root"]):
                    continue
            except OSError:
                continue
            return path
        raise _DmError(404, "H2-7111", "Database not found")

    def _tables(self, path: Path) -> list[str]:
        """# 列出 SQLite 表名（只读；内部）。List SQLite tables read-only (internal)."""
        try:
            conn = sqlite3.connect(str(path), timeout=5)
        except sqlite3.Error as exc:
            raise _DmError(400, "H2-7003", "Cannot open database") from exc
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
            return [str(row[0]) for row in rows]
        except sqlite3.Error as exc:
            raise _DmError(400, "H2-7003", "Cannot read database schema") from exc
        finally:
            conn.close()

    def _count(self, conn: sqlite3.Connection, table: str) -> int:
        """# 统计表行数（内部）。Count rows of a table (internal)."""
        quoted = table.replace('"', '""')
        return int(conn.execute(f'SELECT COUNT(*) FROM "{quoted}"').fetchone()[0])

    def _db_info(self, path: Path) -> dict[str, Any]:
        """# 读取数据库摘要（kind/size/rows/error；内部）。Read DB summary (internal)."""
        try:
            info = path.stat()
            size = int(info.st_size)
            modified = float(info.st_mtime)
        except OSError:
            size = 0
            modified = 0.0
        payload: dict[str, Any] = {
            "name": path.stem,
            "file": path.name,
            "kind": "other",
            "size": size,
            "modified": modified,
            "rows": None,
        }
        try:
            tables = self._tables(path)
            conn = sqlite3.connect(str(path), timeout=5)
            try:
                conn.execute("PRAGMA busy_timeout=5000")
                if "kv" in tables:
                    payload["kind"] = "kv"
                    payload["rows"] = self._count(conn, "kv")
                elif "logs" in tables:
                    payload["kind"] = "logs"
                    payload["rows"] = self._count(conn, "logs")
                else:
                    payload["kind"] = "other"
            finally:
                conn.close()
        except _DmError, sqlite3.Error:
            payload["error"] = True
        return payload

    def _temp_entries(self, ctx: Any, project_id: str) -> list[dict[str, Any]]:
        """# 列出某项目命名空间的 temp 条目（内部）。List temp entries for a project namespace."""
        try:
            keys = ctx.temp.keys([project_id])
        except Exception:  # noqa: BLE001 - temp inspection must not break the overview
            return []
        entries: list[dict[str, Any]] = []
        for key in keys:
            parts = [str(part) for part in key]
            if len(parts) < 2:
                continue
            entries.append({"path": "/".join(parts[1:])})
        entries.sort(key=lambda item: item["path"])
        return entries

    def _validate_key(self, key: Any) -> str:
        """# 校验 kv 字段名（内部）。Validate a kv key (internal)."""
        if (
            not isinstance(key, str)
            or not key
            or key in {".", ".."}
            or "/" in key
            or "\\" in key
            or "\x00" in key
        ):
            raise _DmError(400, "H2-7003", "Invalid key")
        return key

    def _temp_segments(self, project: Any, path: Any) -> tuple[str, list[str]]:
        """# 校验 temp 项目与相对路径段（内部）。Validate temp project and relative path parts."""
        if not isinstance(path, str) or not path:
            raise _DmError(400, "H2-7003", "Invalid temp path")
        if path.startswith("/") or path.endswith("/") or "\\" in path or "\x00" in path:
            raise _DmError(400, "H2-7003", "Invalid temp path")
        parts = path.split("/")
        for part in parts:
            if not part or part in {".", ".."}:
                raise _DmError(400, "H2-7003", "Invalid temp path")
        if not isinstance(project, str) or not _NAME_RE.fullmatch(project):
            raise _DmError(404, "H2-7111", "Project not found")
        return project, parts

    def _kv_updated_at(self, path: Path, key: str) -> float:
        """# 读取 kv 行更新时间（内部）。Read a kv row's updated_at (internal)."""
        try:
            conn = sqlite3.connect(str(path), timeout=5)
            try:
                conn.execute("PRAGMA busy_timeout=5000")
                row = conn.execute("SELECT updated_at FROM kv WHERE key = ?", (key,)).fetchone()
            finally:
                conn.close()
        except sqlite3.Error:
            return 0.0
        return float(row[0]) if row else 0.0

    def overview(self, ctx: Any, request: Any) -> Response:
        """# GET /api/datamanager/overview：项目/data/temp 概览。Projects, DBs and temp overview."""
        _user, denied = self._system(ctx, request)
        if denied is not None:
            return denied
        try:
            projects = self._projects(ctx)
            payload_projects: list[dict[str, Any]] = []
            dbs_total = 0
            temp_total = 0
            for project in projects:
                dbs = [self._db_info(path) for path in project["db_files"]]
                temp = self._temp_entries(ctx, project["id"])
                dbs_total += len(dbs)
                temp_total += len(temp)
                payload_projects.append(
                    {
                        "id": project["id"],
                        "name": project["name"],
                        "dbs": dbs,
                        "temp": temp,
                    }
                )
            return _ok(
                {
                    "projects": payload_projects,
                    "counts": {
                        "projects": len(payload_projects),
                        "dbs": dbs_total,
                        "temp": temp_total,
                    },
                }
            )
        except _DmError as exc:
            return self._fail(ctx, exc.status, exc.code, exc.message)

    def _kv_keys(self, path: Path) -> list[dict[str, Any]]:
        """# 列出 kv 字段（key/大小/更新时间；内部）。List kv keys (internal)."""
        try:
            conn = sqlite3.connect(str(path), timeout=5)
            try:
                conn.execute("PRAGMA busy_timeout=5000")
                rows = conn.execute(
                    "SELECT key, length(value), updated_at FROM kv ORDER BY key"
                ).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise _DmError(400, "H2-7003", "Cannot read kv table") from exc
        return [
            {
                "key": str(row[0]),
                "size": int(row[1] or 0),
                "updated_at": float(row[2] or 0.0),
            }
            for row in rows
        ]

    def db(self, ctx: Any, request: Any) -> Response:
        """# GET /api/datamanager/db：kv 字段列表 / 日志行 / 其他表只读。DB details."""
        _user, denied = self._system(ctx, request)
        if denied is not None:
            return denied
        try:
            projects = self._projects(ctx)
            query = request.query or {}
            project = self._find_project(projects, query.get("project"))
            path = self._db_path(project, query.get("db"))
            info = self._db_info(path)
            kind = info["kind"]
            if kind == "kv":
                keys = self._kv_keys(path)
                return _ok(
                    {
                        "kind": "kv",
                        "project": project["id"],
                        "db": path.stem,
                        "keys": keys,
                        "total": len(keys),
                    }
                )
            if kind == "logs":
                return self._logs_view(project["id"], path, query)
            tables: list[dict[str, Any]] = []
            try:
                conn = sqlite3.connect(str(path), timeout=5)
                try:
                    conn.execute("PRAGMA busy_timeout=5000")
                    for table in self._tables(path):
                        if table.startswith("sqlite_"):
                            continue
                        tables.append({"name": table, "rows": self._count(conn, table)})
                finally:
                    conn.close()
            except sqlite3.Error:
                tables = []
            return _ok(
                {
                    "kind": "other",
                    "project": project["id"],
                    "db": path.stem,
                    "tables": tables,
                    "read_only": True,
                }
            )
        except _DmError as exc:
            return self._fail(ctx, exc.status, exc.code, exc.message)

    def _logs_view(self, project_id: str, path: Path, query: dict[str, Any]) -> Response:
        """# 读取日志行（筛选/分页；内部）。Read log rows with filters/pagination (internal)."""
        level = query.get("level") or ""
        project_filter = query.get("project_filter") or ""
        if not isinstance(level, str) or (level and level not in LOG_LEVELS):
            raise _DmError(400, "H2-7003", "Invalid level")
        if not isinstance(project_filter, str):
            raise _DmError(400, "H2-7003", "Invalid project filter")
        limit = self._parse_int(query.get("limit"), default=20, minimum=1, maximum=_DB_LIMIT_MAX)
        offset = self._parse_int(query.get("offset"), default=0, minimum=0, maximum=10**9)
        where: list[str] = []
        params: list[Any] = []
        if level:
            where.append("level = ?")
            params.append(level)
        if project_filter:
            where.append("project = ?")
            params.append(project_filter)
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        try:
            conn = sqlite3.connect(str(path), timeout=5)
            try:
                conn.execute("PRAGMA busy_timeout=5000")
                total = int(
                    conn.execute(f"SELECT COUNT(*) FROM logs{clause}", params).fetchone()[0]
                )
                rows = conn.execute(
                    f"SELECT * FROM logs{clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                    [*params, limit, offset],
                ).fetchall()
                descriptions = [
                    str(item[0])
                    for item in conn.execute("SELECT * FROM logs LIMIT 0").description or []
                ]
                distinct_projects = [
                    str(row[0])
                    for row in conn.execute(
                        "SELECT DISTINCT project FROM logs ORDER BY project"
                    ).fetchall()
                ]
            finally:
                conn.close()
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                raise _DmError(409, "H2-7112", "Database is busy") from exc
            raise _DmError(400, "H2-7003", "Cannot read logs") from exc
        except sqlite3.Error as exc:
            raise _DmError(400, "H2-7003", "Cannot read logs") from exc
        output: list[dict[str, Any]] = []
        for row in rows:
            item = {name: row[index] for index, name in enumerate(descriptions)}
            output.append(item)
        return _ok(
            {
                "kind": "logs",
                "project": project_id,
                "db": path.stem,
                "total": total,
                "limit": limit,
                "offset": offset,
                "rows": output,
                "levels": list(LOG_LEVELS),
                "projects": distinct_projects,
            }
        )

    def _parse_int(self, raw: Any, *, default: int, minimum: int, maximum: int) -> int:
        """# 解析并夹取整数参数（内部）。Parse/clamp an integer query parameter (internal)."""
        if raw is None or raw == "":
            return default
        if not isinstance(raw, str):
            raise _DmError(400, "H2-7003", "Invalid numeric parameter")
        try:
            value = int(raw.strip())
        except ValueError as exc:
            raise _DmError(400, "H2-7003", "Invalid numeric parameter") from exc
        return max(minimum, min(value, maximum))

    def kv(self, ctx: Any, request: Any) -> Response:
        """# GET /api/datamanager/kv：读取 kv 字段 JSON 值。Read a kv field value."""
        _user, denied = self._system(ctx, request)
        if denied is not None:
            return denied
        try:
            projects = self._projects(ctx)
            query = request.query or {}
            project = self._find_project(projects, query.get("project"))
            path = self._db_path(project, query.get("db"))
            info = self._db_info(path)
            if info["kind"] != "kv":
                raise _DmError(400, "H2-7003", "Not a kv database")
            key = self._validate_key(query.get("key"))
            try:
                exists = bool(ctx.data.exists([project["id"], path.stem, key]))
            except Exception as exc:  # noqa: BLE001 - normalize data errors below
                raise _DmError(400, "H2-7003", "Invalid key") from exc
            if not exists:
                raise _DmError(404, "H2-7111", "Field not found")
            try:
                value = ctx.data.get([project["id"], path.stem, key])
            except Exception as exc:  # noqa: BLE001 - normalize data errors below
                raise _DmError(400, "H2-7003", "Cannot read field") from exc
            return _ok(
                {
                    "project": project["id"],
                    "db": path.stem,
                    "key": key,
                    "value": value,
                    "updated_at": self._kv_updated_at(path, key),
                }
            )
        except _DmError as exc:
            return self._fail(ctx, exc.status, exc.code, exc.message)

    def temp(self, ctx: Any, request: Any) -> Response:
        """# GET /api/datamanager/temp：读取 temp 条目值。Read a temp entry value."""
        _user, denied = self._system(ctx, request)
        if denied is not None:
            return denied
        try:
            projects = self._projects(ctx)
            query = request.query or {}
            project = self._find_project(projects, query.get("project"))
            project_id, parts = self._temp_segments(project["id"], query.get("path"))
            key = [project_id, *parts]
            try:
                exists = bool(ctx.temp.exists(key))
            except Exception as exc:  # noqa: BLE001 - normalize temp errors below
                raise _DmError(400, "H2-7003", "Invalid temp path") from exc
            if not exists:
                raise _DmError(404, "H2-7111", "Temp entry not found")
            try:
                value = ctx.temp.get(key)
            except Exception as exc:  # noqa: BLE001 - normalize temp errors below
                raise _DmError(400, "H2-7003", "Cannot read temp entry") from exc
            return _ok(
                {"project": project_id, "path": "/".join(parts), "segments": key, "value": value}
            )
        except _DmError as exc:
            return self._fail(ctx, exc.status, exc.code, exc.message)

    def mutate(self, ctx: Any, request: Any) -> Response:
        """# POST /api/datamanager/mutate：kv/日志/temp 写入与删除。KV/log/temp mutations."""
        _user, denied = self._system(ctx, request)
        if denied is not None:
            return denied
        guard = ctx.module.load_module("sys/admin/webguard")
        rejected = guard.check_mutation(request)
        if rejected is not None:
            return self._fail(ctx, rejected[0], rejected[1], rejected[2])
        try:
            body = _json_object(request)
            action = body.get("action")
            projects = self._projects(ctx)
            if action in {"kv_save", "kv_delete", "log_update", "log_delete"}:
                project = self._find_project(projects, body.get("project"))
                path = self._db_path(project, body.get("db"))
                info = self._db_info(path)
                if action in {"kv_save", "kv_delete"}:
                    if info["kind"] != "kv":
                        raise _DmError(400, "H2-7003", "Not a kv database")
                    key = self._validate_key(body.get("key"))
                    if action == "kv_save":
                        if "value" not in body:
                            raise _DmError(400, "H2-7003", "value is required")
                        try:
                            existed = bool(ctx.data.exists([project["id"], path.stem, key]))
                        except Exception as exc:  # noqa: BLE001 - normalize data errors
                            raise _DmError(400, "H2-7003", "Invalid key") from exc
                        try:
                            ctx.data.set([project["id"], path.stem, key], body["value"])
                        except Exception as exc:  # noqa: BLE001 - normalize data errors
                            raise _DmError(400, "H2-7003", "Invalid data value") from exc
                        return _ok(
                            {
                                "key": key,
                                "value": ctx.data.get([project["id"], path.stem, key]),
                                "updated_at": self._kv_updated_at(path, key),
                                "created": not existed,
                            }
                        )
                    try:
                        deleted = bool(ctx.data.delete([project["id"], path.stem, key]))
                    except Exception as exc:  # noqa: BLE001 - normalize data errors
                        raise _DmError(400, "H2-7003", "Cannot delete field") from exc
                    return _ok({"key": key, "deleted": deleted})
                if info["kind"] != "logs":
                    raise _DmError(400, "H2-7003", "Not a logs database")
                return self._mutate_logs(project["id"], path, body, action)
            if action in {"temp_save", "temp_delete"}:
                project = self._find_project(projects, body.get("project"))
                project_id, parts = self._temp_segments(project["id"], body.get("path"))
                key = [project_id, *parts]
                if action == "temp_save":
                    if "value" not in body:
                        raise _DmError(400, "H2-7003", "value is required")
                    try:
                        existed = bool(ctx.temp.exists(key))
                        ctx.temp.set(key, body["value"])
                    except Exception as exc:  # noqa: BLE001 - normalize temp errors
                        raise _DmError(400, "H2-7003", "Invalid temp value") from exc
                    return _ok(
                        {
                            "project": project_id,
                            "path": "/".join(parts),
                            "value": ctx.temp.get(key),
                            "created": not existed,
                        }
                    )
                try:
                    deleted = bool(ctx.temp.delete(key))
                except Exception as exc:  # noqa: BLE001 - normalize temp errors
                    raise _DmError(400, "H2-7003", "Cannot delete temp entry") from exc
                return _ok({"deleted": deleted})
            raise _DmError(400, "H2-7003", "Unknown action")
        except _DmError as exc:
            return self._fail(ctx, exc.status, exc.code, exc.message)

    def _mutate_logs(
        self, project_id: str, path: Path, body: dict[str, Any], action: str
    ) -> Response:
        """# 受控日志行更新/删除（内部；直接 SQLite 参数化事务）。Controlled log row mutations."""
        raw_id = body.get("id")
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
            raise _DmError(400, "H2-7003", "Invalid log id")
        if action == "log_delete":
            try:
                conn = sqlite3.connect(str(path), timeout=5)
                try:
                    conn.execute("PRAGMA busy_timeout=5000")
                    conn.execute("BEGIN IMMEDIATE")
                    cursor = conn.execute("DELETE FROM logs WHERE id = ?", (raw_id,))
                    deleted = cursor.rowcount > 0
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    raise _DmError(409, "H2-7112", "Database is busy") from exc
                raise _DmError(400, "H2-7003", "Cannot delete log row") from exc
            except sqlite3.Error as exc:
                raise _DmError(400, "H2-7003", "Cannot delete log row") from exc
            return _ok({"id": raw_id, "deleted": deleted})
        fields = body.get("fields")
        if not isinstance(fields, dict) or not fields:
            raise _DmError(400, "H2-7003", "fields must be a non-empty object")
        if set(fields) - ALLOWED_LOG_FIELDS:
            raise _DmError(400, "H2-7003", "Unsupported log field")
        checks = self._validated_log_fields(fields)
        columns = list(checks)
        assignments = ", ".join(f'"{column}" = ?' for column in columns)
        params = [checks[column] for column in columns]
        try:
            conn = sqlite3.connect(str(path), timeout=5)
            try:
                conn.execute("PRAGMA busy_timeout=5000")
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.execute(
                    f"UPDATE logs SET {assignments} WHERE id = ?", [*params, raw_id]
                )
                updated = cursor.rowcount > 0
                conn.commit()
                if not updated:
                    raise _DmError(404, "H2-7111", "Log row not found")
                row = conn.execute("SELECT * FROM logs WHERE id = ?", (raw_id,)).fetchone()
                descriptions = [
                    str(item[0])
                    for item in conn.execute("SELECT * FROM logs LIMIT 0").description or []
                ]
            except _DmError:
                conn.rollback()
                raise
            except BaseException:
                conn.rollback()
                raise
            finally:
                conn.close()
        except _DmError:
            raise
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                raise _DmError(409, "H2-7112", "Database is busy") from exc
            raise _DmError(400, "H2-7003", "Cannot update log row") from exc
        except sqlite3.Error as exc:
            raise _DmError(400, "H2-7003", "Cannot update log row") from exc
        row_payload = {name: row[index] for index, name in enumerate(descriptions)} if row else None
        return _ok({"row": row_payload})

    def _validated_log_fields(self, fields: dict[str, Any]) -> dict[str, Any]:
        """# 校验允许编辑的日志字段（内部）。Validate editable log fields (internal)."""
        result: dict[str, Any] = {}
        for column, value in fields.items():
            if column == "level":
                if not isinstance(value, str) or value not in LOG_LEVELS:
                    raise _DmError(400, "H2-7003", "Invalid log level")
            elif column == "ts":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise _DmError(400, "H2-7003", "Invalid timestamp")
                if not math.isfinite(float(value)):
                    raise _DmError(400, "H2-7003", "Invalid timestamp")
                value = float(value)
            elif column == "pid":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise _DmError(400, "H2-7003", "Invalid pid")
            elif column == "thread":
                if isinstance(value, bool) or not isinstance(value, (str, int)):
                    raise _DmError(400, "H2-7003", "Invalid thread")
            elif column in {"project", "message", "context", "code", "trace_id"}:
                if not isinstance(value, str):
                    raise _DmError(400, "H2-7003", "Invalid log text field")
            else:
                raise _DmError(400, "H2-7003", "Unsupported log field")
            result[column] = value
        return result
