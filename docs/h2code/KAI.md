# KAI / KAI encryption

范围：`h2code/kai/` 的加解密、容器格式、运行时密钥来源、`.kai` 模块加载，以及 sys `/kai` 页面与数据。**只做文本/文件加密解密 + .kai 解密加载 + 机器绑定密钥**；不读取 `.key`/master.key/keyring。

## API

```python
from h2code import (
    encrypt_text,
    decrypt_text,
    encrypt_bytes,
    decrypt_bytes,
    encrypt_file,
    decrypt_file,
)

token = encrypt_text("hello", "explicit-key")  # bytes
text = decrypt_text(token, "explicit-key")  # "hello"
blob = encrypt_bytes(b"data", "explicit-key")
encrypt_file(source_path, "explicit-key")  # .py -> 同名 .kai；其他 -> name.kai
decrypt_file(kai_path, "explicit-key")  # 默认去掉 .kai
```

- key 由调用方显式传（str/bytes）；`KeyProvider` 仅粗略协议；`KaiSourceLoader(key=..., key_provider=...)` 供模块加载使用；缺 key → H2-8002。
- 文件输出默认：`.py` → 同名 `.kai`；其他文件 → `name.kai`；解密默认去掉 `.kai`（因此 `abc.kai` 的默认输出是无扩展名的 `abc`）；输出已存在拒绝覆盖（H2-8001/H2-8002 语义见错误码表）。
- 篡改/错密钥/容器非法 → H2-8001/H2-8002；不静默降级到明文/其他文件。

## 运行时密钥（sys 口令 + 本机唯一 ID）

- 口令：`data["sys","kai","pass"]`（sys 后台 `/kai` 页面设置；至少 4 个字符、长度不限，不做 trim）；读取/校验用 `get_passphrase(data)`。
- 本机 ID：`get_machine_id()` 取平台原始 ID 后做 SHA-256；Linux 读 `/etc/machine-id`，macOS 用 `ioreg -rd1 -c IOPlatformExpertDevice` 的 IOPlatformUUID，Windows 读 `HKLM\SOFTWARE\Microsoft\Cryptography` 的 MachineGuid；其它平台/读取失败返回 None（进程内 lru_cache）。
- 实际密钥：`runtime_key(passphrase) = passphrase + machine_id`（字符串拼接；口令/机器 ID 任一缺失返回 None）。
- `DataKeyProvider(data)` 每次 `get_key` 重新读取当前口令并组合，因此改口令后下一次 `.kai` 解析立即使用新口令；不读 `.key`/master.key。
- worker 用 `ModuleLoader(root, kai_key_provider=DataKeyProvider(data))`（`h2code/process/worker.py`）；项目入口、`.kai` 页面/API/服务模块自动解密后在内存加载。
- 已加载的模块实例不会因改口令重新解密；更换口令前需先解密全部已加密文件（`/kai` 页面在仍有记录时拒绝改口令）。
- `.kai` 指纹来自密文文件内容（mtime/size/sha256）；密文变化后下一次 `ctx.module` 调用重新解密加载，旧引用保持旧对象；文件路由每次请求按指纹加载。

## sys `/kai` 页面与数据

- 页面：`GET /kai`（仅 system）；口令表单、懒加载文件树（`/api/files/list`）、批量加密/解密按钮、已加密记录表（可勾选一键解密）。操作成功后页面刷新；单请求最多 500 个文件，前端按 200 个/批自动分批。
- API（全部仅 system + 登录；写接口 JSON 同源守卫；未登录 401、非 system 403 H2-7108）：
  - `POST /api/kai/pass {pass}`：至少 4 字符；写 `data["sys","kai","pass"]`。已有加密记录时只允许保持原值，否则 409 H2-7112。
  - `POST /api/kai/encrypt {paths}`：批量加密 root 内普通文件，成功后写记录并删除原文件；`.py` → 同名 `.kai`，其它 → `name.kai`；拒绝 `.kai`、符号链接、root 外路径、已记录文件；逐文件结果 `{ok, results, succeeded, failed}`。
  - `POST /api/kai/decrypt {paths}`：路径可为记录的密文路径或原始路径；有记录时按记录还原原始文件名并移除 `.kai`/记录；未记录但以 `.kai` 结尾的文件按去掉 `.kai` 还原；目标存在 409，错密钥 H2-8002 且保留密文；逐文件结果。
- 数据：`data["sys","kai","pass"]` 口令；`data["sys","kai","encrypted"]` 为列表，元素 `{source, encrypted, size, created_at}`（相对 root 的 POSIX 路径）。
- 加密语义：先写 `.kai`，再持久化记录，再删除原文件；失败时尽量回滚记录/密文/原文件。检查-使用式校验的 TOCTOU 仍未消除。

## 模块加载与自定义 404

- HTTP/API/WS 等 handler 由文件路由经 `ctx.module` 按 `.py → .pyc → .kai` 解析并加载；失败不降级。
- 自定义 404 同样走 `ctx.module`：`<root>/404`（如 `http/404`）可按 `.py → .pyc → .kai` 选取；加载/解密失败或无该模块时回退 JSON H2-7004。`404.kai` 可作为自定义 404 模块。
- 页面菜单/面包屑/落地页扫描（`sys/admin/pages`）目前仍只解析 `.py` 的 `PAGE` 元数据；普通页面加密为 `.kai` 后直接路由可加载，但菜单扫描不会识别该页（`404` 本身不进菜单）。需要加密后的普通页面继续进入菜单时，需再扩展页面扫描（读取 `.kai` 的 PAGE；注意不要为扫描执行页面代码）。

## 容器格式（新，不与旧备份兼容）

- 头：magic `H2KAI001` + 版本 1 + 12B 随机 nonce + AES-256-GCM 密文（AAD 绑定头）。
- 密钥派生：PBKDF2-HMAC-SHA256（固定 salt、120000 次）→ 32B key；固定预设，不在文件里存可协商参数。
- 历史版本的 `.kai` 容器不兼容；不搬旧 keyring/argon2/audit/builder/cli/selfcheck。

## 限制

- 未实现 `.key`/master.key/keyring、口令轮换/批量重加密、旧容器兼容、签名/审计、并发写同一输出的 TOCTOU 修复；不防本机账号读取、内存转储或 sys 数据访问（口令明文存于 sys SQLite，文件权限 0600，目录 0700）。
- 机器 ID 不可用（不支持的平台/读取失败）时加密、解密与 `.kai` 加载失败。
- 丢失口令或迁移电脑后已有 `.kai` 无法恢复；迁移前用 `/kai` 页面一键解密。
- 测试：`tests/unit/test_kai.py`（加解密/错密钥/篡改/文件/机器绑定/DataKeyProvider/.kai 加载与热加载）、`test_module.py`（.kai 在优先级中的行为）、`test_sys_kai.py`（真实 init：`/kai` 权限/API/加密解密/记录/worker 加载 .kai 项目入口）。
