"""
# 系统后台认证与会话 / System admin authentication and sessions

仅使用 Python 标准库：scrypt 密码哈希（n=16384、r=8、p=1、dklen=32、16 字节随机盐）、
hmac.compare_digest 常量时间校验、用户存储（ctx.data ['sys','auth','users']）与会话
（ctx.temp ['sys','sessions',token]，30 天滑动有效期：每次成功校验续到 now+30 天）。
不引入第三方哈希库，不做旧哈希兼容。
Stdlib only: scrypt password hashing (n=16384, r=8, p=1, dklen=32, 16-byte random salt),
constant-time verification with hmac.compare_digest, user storage (ctx.data ['sys','auth','users'])
and sessions (ctx.temp ['sys','sessions',token], 30-day sliding TTL renewed to now+30d on each
successful check). No third-party hashers and no legacy hash compatibility.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) COOKIE_NAME (str): # 会话 Cookie 名 h2sid。Session cookie name.
(variable) SESSION_TTL (int): # 会话滑动有效期 2592000 秒（30 天）。Sliding TTL seconds (30d).
(variable) COOKIE_MAX_AGE (int): # Cookie 保留上限 400 天（浏览器上限）。Cookie retention cap.
(variable) SCRYPT_N (int): # scrypt 代价参数 2**14。scrypt cost parameter.
```

## Functions
```
def validate_username(value) -> str:
    # 校验并规范化用户名。Validate and normalize a username.
def validate_password(value) -> str:
    # 校验密码策略（>= 8 字符）。Validate password policy.
def hash_password(password) -> dict[str, Any]:
    # 生成 scrypt 密码记录。Build a scrypt password record.
def verify_password(password, record) -> bool:
    # 常量时间校验密码。Constant-time password verification.
def load_users(ctx) -> dict[str, dict[str, Any]]:
    # 读取用户表。Load users.
def save_users(ctx, users) -> None:
    # 写回用户表。Persist users.
def needs_setup(ctx) -> bool:
    # 是否尚无用户。Whether no users exist.
def setup_user(ctx, username, password) -> str:
    # 首次初始化创建管理员。Create the first admin user.
def authenticate(ctx, username, password) -> str | None:
    # 校验登录凭据。Verify login credentials.
def create_session(ctx, username) -> str:
    # 创建会话并返回 token。Create a session and return its token.
def session_state(ctx, token) -> tuple[str | None, str]:
    # 解析会话：ok / missing / expired。Resolve session state.
def delete_session(ctx, token) -> bool:
    # 删除单个会话。Delete one session.
def revoke_user_sessions(ctx, username, *, keep=None) -> int:
    # 撤销某用户的其它会话。Revoke a user's other sessions.
def change_password(ctx, username, old_password, new_password, current_token) -> tuple[str, int]:
    # 改密、撤销其它会话并轮换当前会话。Change password and rotate the current session.
```
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Any

from h2code.error import H2Error

COOKIE_NAME = "h2sid"
SESSION_TTL = 30 * 24 * 60 * 60
COOKIE_MAX_AGE = 400 * 24 * 60 * 60
ALGORITHM = "scrypt"
SCRYPT_N = 16_384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16
PASSWORD_MIN = 8
USERNAME_MAX = 64
ROLES: tuple[str, ...] = ("system", "admin", "developer", "user")
ROLE_LABELS: dict[str, str] = {
    "system": "系统管理员",
    "admin": "管理员",
    "developer": "开发者",
    "user": "用户",
}
ROLE_ORDER: dict[str, int] = {role: index for index, role in enumerate(ROLES)}
DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin"
DEFAULT_ADMIN_ROLE = "system"
SYSTEM_USER_LIMIT = 5
EMAIL_MAX = 254
PHONE_MAX = 32
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-() ]{3,32}$")
_USERS_PATH: tuple[str, ...] = ("sys", "auth", "users")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
# 用户名不存在时仍执行一次 scrypt，降低按响应耗时枚举用户名的风险。
# Run one scrypt even for unknown users to reduce username enumeration through timing.
_DUMMY_RECORD: dict[str, Any] = {
    "algorithm": ALGORITHM,
    "n": SCRYPT_N,
    "r": SCRYPT_R,
    "p": SCRYPT_P,
    "salt": "00" * SALT_BYTES,
    "hash": "00" * SCRYPT_DKLEN,
    "created_at": 0.0,
}


def validate_username(value: Any) -> str:
    """
    # 校验并规范化用户名 / Validate and normalize a username

    去首尾空白；要求 1..64 个字符且不含控制字符。失败抛 H2-7003（不记录原始输入）。
    Trims surrounding whitespace; requires 1..64 characters without control characters. Raises
    H2-7003 on failure (raw input is not logged).

    ## Args
    ```
    value (Any): # 原始输入。Raw input.
    ```

    ## Returns
    ```
    str: # 规范化后的用户名。Normalized username.
    ```
    """
    if not isinstance(value, str):
        raise H2Error("H2-7003", "Invalid username", context={"field": "username"})
    username = value.strip()
    if not username or len(username) > USERNAME_MAX:
        raise H2Error(
            "H2-7003",
            "Invalid username",
            context={"field": "username", "max_length": USERNAME_MAX},
        )
    if any(ord(char) < 32 or ord(char) == 127 for char in username):
        raise H2Error("H2-7003", "Invalid username", context={"field": "username"})
    return username


def role_label(role: Any) -> str:
    """# 角色中文名（未知角色按普通用户）。Role label; unknown roles fall back to user."""
    return ROLE_LABELS.get(str(role or ""), ROLE_LABELS["user"])


def validate_role(value: Any) -> str:
    """# 校验角色名。Validate one role name (system/admin/developer/user)."""
    if not isinstance(value, str) or value.strip().lower() not in ROLES:
        raise H2Error(
            "H2-7003",
            "Invalid role",
            context={"field": "role", "allowed": list(ROLES)},
        )
    return value.strip().lower()


def validate_email(value: Any) -> str:
    """# 校验可选邮箱；空值归一为空串。Validate optional email; empty -> empty string."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise H2Error("H2-7003", "Invalid email", context={"field": "email"})
    email = value.strip()
    if not email:
        return ""
    if len(email) > EMAIL_MAX or not _EMAIL_RE.fullmatch(email):
        raise H2Error("H2-7003", "Invalid email", context={"field": "email"})
    return email


def validate_phone(value: Any) -> str:
    """# 校验可选手机号；空值归一为空串。Validate optional phone; empty -> empty string."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise H2Error("H2-7003", "Invalid phone", context={"field": "phone"})
    phone = value.strip()
    if not phone:
        return ""
    if len(phone) > PHONE_MAX or not _PHONE_RE.fullmatch(phone):
        raise H2Error("H2-7003", "Invalid phone", context={"field": "phone"})
    return phone


def assignable_roles(actor_role: Any, actor_username: Any = "") -> tuple[str, ...]:
    """# 某角色可分配/管理的角色集合（仅默认 admin 可分配 system）。Assignable roles."""
    if actor_role == "system":
        if actor_username == DEFAULT_ADMIN_USERNAME:
            return ("system", "admin", "developer", "user")
        return ("admin", "developer", "user")
    if actor_role == "admin":
        return ("developer", "user")
    return ()


def validate_password(value: Any) -> str:
    """
    # 校验密码策略 / Validate password policy

    密码必须为字符串且至少 8 个字符；过短/非字符串抛 H2-7104（策略）或 H2-7003（类型）。
    Passwords must be strings of at least 8 characters; too short -> H2-7104, wrong type -> H2-7003.

    ## Args
    ```
    value (Any): # 原始输入。Raw input.
    ```

    ## Returns
    ```
    str: # 符合策略的密码。Accepted password.
    ```
    """
    if not isinstance(value, str):
        raise H2Error("H2-7003", "Invalid password", context={"field": "password"})
    if len(value) < PASSWORD_MIN:
        raise H2Error(
            "H2-7104",
            "Password must be at least 8 characters",
            context={"min_length": PASSWORD_MIN},
        )
    return value


def hash_password(password: str) -> dict[str, Any]:
    """
    # 生成 scrypt 密码记录 / Build a scrypt password record

    使用 os.urandom(16) 盐与 hashlib.scrypt(n=2**14, r=8, p=1, dklen=32)；记录字段：
    algorithm/n/r/p/salt/hash/created_at，可整体写入 JSON。
    Uses an os.urandom(16) salt and hashlib.scrypt(n=2**14, r=8, p=1, dklen=32); record fields:
    algorithm/n/r/p/salt/hash/created_at, JSON-serializable as a whole.

    ## Args
    ```
    password (str): # 明文密码。Plaintext password.
    ```

    ## Returns
    ```
    dict[str, Any]: # 可持久化的密码记录。Persistable password record.
    ```
    """
    return _hash_secret(validate_password(password))


def _hash_secret(password: str) -> dict[str, Any]:
    """# 生成 scrypt 记录（不校验策略；仅用于默认密码/内部）。Hash without policy validation."""
    salt = os.urandom(SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return {
        "algorithm": ALGORITHM,
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "salt": salt.hex(),
        "hash": derived.hex(),
        "created_at": time.time(),
    }


def _int_in_range(value: Any, *, low: int, high: int) -> int | None:
    """# 校验整数参数范围（内部）。Validate an integer parameter range (internal)."""
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        return None
    return value


def verify_password(password: str, record: Any) -> bool:
    """
    # 常量时间校验密码 / Verify a password in constant time

    校验记录类型与 scrypt 参数范围（限制内存/CPU 上限），按记录参数重算并用 hmac.compare_digest
    比较；任何非法记录或异常一律返回 False。
    Validates the record shape and scrypt parameter bounds (bounded memory/CPU), recomputes with
    the stored parameters and compares with hmac.compare_digest; invalid records or errors yield
    False.

    ## Args
    ```
    password (str): # 待校验明文密码。Plaintext candidate.
    record (Any): # 存储的密码记录。Stored password record.
    ```

    ## Returns
    ```
    bool: # 是否匹配。Whether the password matches.
    ```
    """
    if not isinstance(password, str) or not isinstance(record, dict):
        return False
    if record.get("algorithm") != ALGORITHM:
        return False
    n = _int_in_range(record.get("n"), low=2**12, high=SCRYPT_N)
    r = _int_in_range(record.get("r"), low=1, high=SCRYPT_R)
    p = _int_in_range(record.get("p"), low=1, high=4)
    if n is None or r is None or p is None or n & (n - 1):
        return False
    salt_hex = record.get("salt")
    hash_hex = record.get("hash")
    if not isinstance(salt_hex, str) or not isinstance(hash_hex, str):
        return False
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False
    if len(salt) != SALT_BYTES or len(expected) != SCRYPT_DKLEN:
        return False
    try:
        derived = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=SCRYPT_DKLEN
        )
    except ValueError, TypeError, OverflowError, MemoryError:
        return False
    return hmac.compare_digest(derived, expected)


def _raw_users(ctx: Any) -> dict[str, dict[str, Any]]:
    """# 读取用户表原始记录（内部）。Read raw user records (internal)."""
    raw = ctx.data.get(list(_USERS_PATH), None)
    if not isinstance(raw, dict):
        return {}
    users = raw.get("users")
    if not isinstance(users, dict):
        return {}
    return {
        name: dict(record)
        for name, record in users.items()
        if isinstance(name, str) and isinstance(record, dict)
    }


def _normalize_record(name: str, record: dict[str, Any]) -> dict[str, Any]:
    """# 归一化用户记录（迁移旧数据；内部）。Normalize a user record (migrate legacy data)."""
    out = dict(record)
    role = out.get("role")
    if name == DEFAULT_ADMIN_USERNAME:
        out["role"] = DEFAULT_ADMIN_ROLE
    elif not isinstance(role, str) or role not in ROLES:
        out["role"] = "user"
    email = out.get("email")
    out["email"] = email.strip() if isinstance(email, str) else ""
    phone = out.get("phone")
    out["phone"] = phone.strip() if isinstance(phone, str) else ""
    out["default_password"] = out.get("default_password") is True
    return out


def _system_user_count(users: dict[str, dict[str, Any]]) -> int:
    """# 统计 system 角色用户数（含内置 admin；内部）。Count system-role users."""
    return sum(
        1
        for record in users.values()
        if isinstance(record, dict) and record.get("role") == "system"
    )


def _limit_system_users(users: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """# 保留默认 admin 和最多 5 个 system 账号，超出者归并为 admin（内部）。Cap system users."""
    system_names = sorted(
        name
        for name, record in users.items()
        if isinstance(record, dict) and record.get("role") == "system"
    )
    if len(system_names) <= SYSTEM_USER_LIMIT:
        return users
    keep: list[str] = []
    if DEFAULT_ADMIN_USERNAME in system_names:
        keep.append(DEFAULT_ADMIN_USERNAME)
    for name in system_names:
        if name not in keep and len(keep) < SYSTEM_USER_LIMIT:
            keep.append(name)
    keep_set = set(keep)
    for name in system_names:
        if name in keep_set:
            continue
        record = dict(users[name])
        record["role"] = "admin"
        users[name] = record
    return users


def load_users(ctx: Any) -> dict[str, dict[str, Any]]:
    """# 读取并归一化用户表（不落盘；system 超限归并）。Load and normalize users without writing."""
    users = {name: _normalize_record(name, record) for name, record in _raw_users(ctx).items()}
    return _limit_system_users(users)


def save_users(ctx: Any, users: dict[str, dict[str, Any]]) -> None:
    """# 写回用户表。Persist users to ctx.data ['sys','auth','users']."""
    ctx.data.set(list(_USERS_PATH), {"users": users})


def _new_record(
    password: str,
    role: str,
    email: str = "",
    phone: str = "",
    *,
    default_password: bool = False,
) -> dict[str, Any]:
    """# 构造新用户记录（内部）。Build a new user record (internal)."""
    record = _hash_secret(password)
    record.update(
        {
            "role": role,
            "email": email,
            "phone": phone,
            "default_password": default_password,
        }
    )
    return record


def ensure_default_admin(ctx: Any) -> dict[str, dict[str, Any]]:
    """
    # 确保默认管理员并迁移旧数据 / Ensure the default admin and migrate legacy records

    无用户时自动创建 admin/admin（system，default_password=True）；已有用户时保留原密码，按旧记录
    补齐 role（admin → system，其余无效值 → user；其它 system 保留到最多 5 个）、email、phone 与
    default_password，变化时写回。
    Seeds admin/admin (system, default_password=True) when no users exist; otherwise keeps
    existing passwords and backfills role (admin fixed to system; invalid values -> user; extra
    system accounts preserved up to five), email, phone and default_password, persisting only
    when records change.

    ## Returns
    ```
    dict[str, dict[str, Any]]: # 归一化后的用户表。Normalized users.
    ```
    """
    raw = _raw_users(ctx)
    if not raw:
        record = _new_record(DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_ROLE, default_password=True)
        users = {DEFAULT_ADMIN_USERNAME: record}
        save_users(ctx, users)
        return users
    users = _limit_system_users(
        {name: _normalize_record(name, record) for name, record in raw.items()}
    )
    if users != raw:
        save_users(ctx, users)
    return users


def needs_setup(ctx: Any) -> bool:
    """# 兼容字段：默认管理员自动创建，不再需要初始化。Never needs setup (auto-seeded)."""
    ensure_default_admin(ctx)
    return False


def setup_user(ctx: Any, username: Any, password: Any) -> str:
    """# 兼容旧调用：初始化已改为自动创建 admin；恒抛 H2-7103。Legacy setup, always H2-7103."""
    ensure_default_admin(ctx)
    raise H2Error("H2-7103", "Setup already completed")


def public_user(username: str, record: dict[str, Any]) -> dict[str, Any]:
    """# 用户公开信息（不含密码哈希）。Public user profile without password hashes."""
    role = record.get("role") if record.get("role") in ROLES else "user"
    return {
        "username": username,
        "role": role,
        "role_label": ROLE_LABELS[role],
        "email": record.get("email", ""),
        "phone": record.get("phone", ""),
        "default_password": record.get("default_password") is True,
    }


def get_user(ctx: Any, username: Any) -> dict[str, Any] | None:
    """# 读取单个用户公开信息。Read one public user profile (None when absent)."""
    if not isinstance(username, str):
        return None
    users = ensure_default_admin(ctx)
    record = users.get(username)
    return public_user(username, record) if isinstance(record, dict) else None


def list_users(ctx: Any) -> list[dict[str, Any]]:
    """# 列出全部用户（按角色与用户名排序）。List users ordered by role then username."""
    users = ensure_default_admin(ctx)
    names = sorted(
        users,
        key=lambda name: (ROLE_ORDER.get(str(users[name].get("role")), 99), name),
    )
    return [public_user(name, users[name]) for name in names]


def default_login_active(ctx: Any) -> bool:
    """# 默认 admin 是否仍在使用默认密码。Whether default admin still uses default password."""
    users = ensure_default_admin(ctx)
    record = users.get(DEFAULT_ADMIN_USERNAME)
    return isinstance(record, dict) and record.get("default_password") is True


def create_user(
    ctx: Any,
    username: Any,
    password: Any,
    role: Any,
    email: Any = "",
    phone: Any = "",
) -> dict[str, Any]:
    """# 创建用户（校验字段与唯一性）。Create a user with validation and uniqueness."""
    users = ensure_default_admin(ctx)
    clean_username = validate_username(username)
    clean_password = validate_password(password)
    clean_role = validate_role(role)
    clean_email = validate_email(email)
    clean_phone = validate_phone(phone)
    if clean_username in users:
        raise H2Error("H2-7003", "User already exists", context={"field": "username"})
    if clean_role == "system" and _system_user_count(users) >= SYSTEM_USER_LIMIT:
        raise H2Error(
            "H2-7003",
            "At most 5 system users are allowed",
            context={"field": "role", "limit": SYSTEM_USER_LIMIT},
        )
    users[clean_username] = _new_record(clean_password, clean_role, clean_email, clean_phone)
    save_users(ctx, users)
    return public_user(clean_username, users[clean_username])


def delete_user(ctx: Any, username: Any) -> int | None:
    """# 删除用户并撤销其全部会话；内置 admin 不可删；不存在返回 None。Delete a user."""
    if not isinstance(username, str) or username == DEFAULT_ADMIN_USERNAME:
        return None
    users = ensure_default_admin(ctx)
    if username not in users:
        return None
    users.pop(username)
    save_users(ctx, users)
    return revoke_user_sessions(ctx, username)


def reset_password(ctx: Any, username: Any, new_password: Any) -> int:
    """# 重置指定用户密码并撤销其全部会话；内置 admin 只能本人改密。Reset password."""
    users = ensure_default_admin(ctx)
    if not isinstance(username, str) or username not in users:
        raise H2Error("H2-7003", "User not found", context={"field": "username"})
    if username == DEFAULT_ADMIN_USERNAME:
        raise H2Error(
            "H2-7003",
            "The built-in admin password can only be changed by admin itself",
            context={"field": "username"},
        )
    clean_password = validate_password(new_password)
    record = dict(users[username])
    old_created = record.get("created_at")
    record.update(_hash_secret(clean_password))
    if isinstance(old_created, (int, float)) and not isinstance(old_created, bool):
        record["created_at"] = float(old_created)
    record["default_password"] = False
    users[username] = record
    save_users(ctx, users)
    return revoke_user_sessions(ctx, username)


def update_profile(ctx: Any, username: Any, email: Any = None, phone: Any = None) -> dict[str, Any]:
    """# 更新用户自己的邮箱/手机号（可选字段）。Update a user's optional email/phone."""
    users = ensure_default_admin(ctx)
    if not isinstance(username, str) or username not in users:
        raise H2Error("H2-7003", "User not found", context={"field": "username"})
    clean_email = validate_email(email)
    clean_phone = validate_phone(phone)
    record = dict(users[username])
    record["email"] = clean_email
    record["phone"] = clean_phone
    users[username] = record
    save_users(ctx, users)
    return public_user(username, record)


def authenticate(ctx: Any, username: Any, password: Any) -> str | None:
    """
    # 校验登录凭据 / Verify login credentials

    用户不存在时仍对哑记录执行一次 scrypt（降低按耗时枚举用户名）；任何失败返回 None。
    Runs one scrypt against a dummy record when the user is absent (reduces timing enumeration);
    returns None on any failure.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    username (Any): # 用户名。Username.
    password (Any): # 密码。Password.
    ```

    ## Returns
    ```
    str | None: # 校验通过的用户名；失败为 None。Username on success, else None.
    ```
    """
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    clean_username = username.strip()
    if not clean_username or len(clean_username) > USERNAME_MAX:
        return None
    record = ensure_default_admin(ctx).get(clean_username)
    if not isinstance(record, dict):
        verify_password(password, _DUMMY_RECORD)
        return None
    if not verify_password(password, record):
        return None
    return clean_username


def _valid_token(token: Any) -> bool:
    """# 校验会话 token 形状（避免把任意 Cookie 拼入 temp 路径）。Validate session-token shape."""
    return isinstance(token, str) and bool(_TOKEN_RE.fullmatch(token))


def _session_path(token: str) -> list[str]:
    """# 会话 temp 路径。Session temp path."""
    return ["sys", "sessions", token]


def create_session(ctx: Any, username: str) -> str:
    """
    # 创建会话 / Create a session

    生成 secrets.token_urlsafe(32) token，写入 ctx.temp ['sys','sessions',token]：
    {"user": username, "expires": now + SESSION_TTL}（30 天滑动）。
    Generates a secrets.token_urlsafe(32) token and stores {"user", "expires"} in ctx.temp
    (30-day sliding TTL).

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    username (str): # 用户名。Username.
    ```

    ## Returns
    ```
    str: # 会话 token（写入 Cookie）。Session token (for the cookie).
    ```
    """
    token = secrets.token_urlsafe(32)
    ctx.temp.set(_session_path(token), {"user": username, "expires": time.time() + SESSION_TTL})
    return token


def session_state(ctx: Any, token: str | None) -> tuple[str | None, str]:
    """
    # 解析会话状态 / Resolve session state

    非法形状返回 missing；不存在返回 missing；过期或损坏的会话立即删除并返回 expired/missing；
    有效会话把 expires 续到 now + SESSION_TTL（30 天，活动即延期）。
    Invalid shape -> missing; absent -> missing; expired or corrupt sessions are deleted and
    reported as expired/missing; valid sessions renew expires to now + SESSION_TTL (30 days).

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    token (str | None): # Cookie 中的 token。Token from the cookie.
    ```

    ## Returns
    ```
    tuple[str | None, str]: # (用户名, "ok"/"missing"/"expired")。Username and state.
    ```
    """
    if not isinstance(token, str) or not _valid_token(token):
        return None, "missing"
    path = _session_path(token)
    data = ctx.temp.get(path, None)
    if not isinstance(data, dict):
        if data is not None:
            ctx.temp.delete(path)
        return None, "missing"
    user = data.get("user")
    expires = data.get("expires")
    if (
        not isinstance(user, str)
        or not user
        or isinstance(expires, bool)
        or not isinstance(expires, (int, float))
    ):
        ctx.temp.delete(path)
        return None, "missing"
    now = time.time()
    if float(expires) <= now:
        ctx.temp.delete(path)
        return None, "expired"
    data["expires"] = now + SESSION_TTL
    ctx.temp.set(path, data)
    return user, "ok"


def delete_session(ctx: Any, token: str | None) -> bool:
    """# 删除单个会话。Delete one session; returns whether it existed."""
    if not isinstance(token, str) or not _valid_token(token):
        return False
    return bool(ctx.temp.delete(_session_path(token)))


def revoke_user_sessions(ctx: Any, username: str, *, keep: str | None = None) -> int:
    """
    # 撤销某用户的其它会话 / Revoke a user's other sessions

    遍历 ctx.temp ['sys','sessions',*]，删除 user 匹配且 token != keep 的会话；其它用户会话不受影响。
    Scans ctx.temp ['sys','sessions',*], deletes sessions of the user except keep; other users'
    sessions are untouched.

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    username (str): # 用户名。Username.
    keep (str | None): # 保留的当前 token。Current token to keep.
    ```

    ## Returns
    ```
    int: # 被撤销的会话数量。Number of revoked sessions.
    ```
    """
    revoked = 0
    for key in ctx.temp.keys(["sys", "sessions"]):
        if len(key) != 3 or key[2] == keep:
            continue
        data = ctx.temp.get(list(key), None)
        if isinstance(data, dict) and data.get("user") == username and ctx.temp.delete(list(key)):
            revoked += 1
    return revoked


def change_password(
    ctx: Any,
    username: str,
    old_password: Any,
    new_password: Any,
    current_token: str | None,
) -> tuple[str, int]:
    """
    # 修改密码并轮换当前会话 / Change the password and rotate the current session

    校验旧密码（错误 H2-7101）→ 校验新密码策略（H2-7104）→ 更新哈希（保留 created_at）→
    撤销该用户其它会话 → 创建新会话并删除旧 token；返回 (新 token, 撤销数量)。
    Verifies the old password (H2-7101) -> validates the new policy (H2-7104) -> updates the hash
    (keeping created_at) -> revokes the user's other sessions -> creates a new session and deletes
    the old token; returns (new token, revoked count).

    ## Args
    ```
    ctx (Any): # 项目上下文。Project context.
    username (str): # 已认证用户名。Authenticated username.
    old_password (Any): # 旧密码。Old password.
    new_password (Any): # 新密码。New password.
    current_token (str | None): # 当前会话 token。Current session token.
    ```

    ## Returns
    ```
    tuple[str, int]: # (新会话 token, 撤销的其它会话数)。New session token and revoked count.
    ```
    """
    if not isinstance(old_password, str) or not isinstance(new_password, str):
        raise H2Error(
            "H2-7003",
            "Invalid HTTP request",
            context={"reason": "old and new passwords must be strings"},
        )
    users = ensure_default_admin(ctx)
    record = users.get(username)
    if not isinstance(record, dict):
        raise H2Error("H2-7101", "Invalid credentials")
    if not verify_password(old_password, record):
        raise H2Error("H2-7101", "Invalid credentials", context={"field": "old_password"})
    clean_password = validate_password(new_password)
    new_record = dict(record)
    created_at = record.get("created_at")
    new_record.update(_hash_secret(clean_password))
    if isinstance(created_at, (int, float)) and not isinstance(created_at, bool):
        new_record["created_at"] = float(created_at)
    new_record["default_password"] = False
    users[username] = new_record
    save_users(ctx, users)
    revoked = revoke_user_sessions(ctx, username, keep=current_token)
    new_token = create_session(ctx, username)
    if current_token:
        delete_session(ctx, current_token)
    return new_token, revoked
