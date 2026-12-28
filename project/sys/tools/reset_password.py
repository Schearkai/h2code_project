"""
# sys 登录密码应急重置工具 / Break-glass password reset for sys auth

当管理员忘记密码且无法登录 sys/h2agent 页面时，可在服务器本机（能读写 auth.sqlite3 的账户）运行本脚本重置
指定用户密码；这是 sys 管理 API 之外唯一的本地应急通道（不通过网络暴露）。

Usage:
    python project/sys/tools/reset_password.py --list
    python project/sys/tools/reset_password.py admin
    python project/sys/tools/reset_password.py kai --password 'new-password'

注意：重置后旧登录会话（内存 temp）在服务重启/重载前可能仍有效；重置后请尽快登录并改密。
说明：auth.sqlite3 与 sys 后台共享；本脚本只改指定用户哈希并保留角色/邮箱/手机号等资料。

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DEFAULT_DB = REPO / "project" / "sys" / "data" / "auth.sqlite3"
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
PASSWORD_MIN = 8


def _read_users(db: Path) -> dict:
    """# 读取 users 表（只读结构；不打印哈希）。Read users mapping."""
    conn = sqlite3.connect(str(db))
    try:
        row = conn.execute("SELECT value FROM kv WHERE key = 'users'").fetchone()
    finally:
        conn.close()
    if not row or not row[0]:
        return {}
    data = json.loads(row[0])
    users = data.get("users") if isinstance(data, dict) else None
    return users if isinstance(users, dict) else {}


def _write_users(db: Path, users: dict) -> None:
    """# 原子写回 users（保持 kv 其余键与文件权限）。Write users back atomically."""
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE kv SET value = ? WHERE key = 'users'",
            (json.dumps({"users": users}, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def _hash_secret(password: str) -> dict:
    """# 按 sys/admin/auth 同参数生成 scrypt 记录。Hash with the same scrypt parameters."""
    salt = os.urandom(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return {
        "algorithm": "scrypt",
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "salt": salt.hex(),
        "hash": derived.hex(),
        "created_at": time.time(),
    }


def _verify(password: str, record: dict) -> bool:
    """# 校验新密码哈希（用于写前自检）。Verify a password against a hash record."""
    try:
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(str(record["salt"])),
            n=int(record["n"]),
            r=int(record["r"]),
            p=int(record["p"]),
            dklen=len(bytes.fromhex(str(record["hash"]))),
        )
        return hmac.compare_digest(derived, bytes.fromhex(str(record["hash"])))
    except Exception:  # noqa: BLE001 - defensive
        return False


def reset(db: Path, username: str, password: str) -> None:
    """# 重置指定用户密码（保留角色与资料）。Reset one user's password."""
    username = str(username or "").strip()
    if not username:
        raise SystemExit("username 不能为空")
    if len(password) < PASSWORD_MIN:
        raise SystemExit(f"密码至少 {PASSWORD_MIN} 位")
    users = _read_users(db)
    if username not in users:
        known = ", ".join(sorted(users)) or "(none)"
        raise SystemExit(f"用户不存在：{username}；现有用户：{known}")
    record = dict(users[username])
    created = record.get("created_at")
    record.update(_hash_secret(password))
    if isinstance(created, (int, float)) and not isinstance(created, bool):
        record["created_at"] = float(created)
    record["default_password"] = False
    if not _verify(password, record):
        raise SystemExit("内部校验失败，未写入")
    users[username] = record
    _write_users(db, users)
    sys.stdout.write(
        f"已重置用户 {username} 的密码（角色 {record.get('role', 'user')}）。" + chr(10)
    )
    sys.stdout.write("旧登录会话在服务重载/重启前可能仍有效；请登录后立即修改密码。" + chr(10))


def main(argv: list[str] | None = None) -> int:
    """# CLI 入口。CLI entry point."""
    parser = argparse.ArgumentParser(description="sysz 登录密码应急重置（本机运行）")
    parser.add_argument("username", nargs="?", help="要重置的用户名")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="auth.sqlite3 路径")
    parser.add_argument("--password", help="新密码（不建议在共享 shell 历史中使用）")
    parser.add_argument("--list", action="store_true", help="仅列出用户与角色，不修改")
    args = parser.parse_args(argv)
    db = Path(args.db)
    if not db.is_file():
        sys.stderr.write(f"找不到 auth 数据库：{db}" + chr(10))
        return 2
    if args.list:
        users = _read_users(db)
        for name in sorted(users):
            rec = users[name] or {}
            sys.stdout.write(f"{name}	role={rec.get('role', 'user')}" + chr(10))
        return 0
    if not args.username:
        parser.print_help()
        return 2
    password = args.password
    if password is None:
        first = getpass.getpass("新密码（至少 8 位）: ")
        second = getpass.getpass("再次输入新密码: ")
        if first != second:
            sys.stderr.write("两次输入不一致。" + chr(10))
            return 2
        password = first
    reset(db, args.username, password)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
