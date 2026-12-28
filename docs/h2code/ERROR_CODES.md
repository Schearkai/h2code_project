# h2code 错误码表 / Error Codes

> 本表与 `h2code/error/codes.py` 保持一致；错误响应直接输出 `code` + 简短英文 `message`。
> 全新架构重新编号，不做旧错误码/旧字段兼容。

| Code | English (short message) | 中文说明 |
|---|---|---|
| H2-1001 | Invalid configuration | 配置无效（保留；根 config.json 已移除，当前无代码生产者；项目配置用 H2-1002） |
| H2-1002 | Invalid project configuration | 项目配置无效 |
| H2-2001 | Invalid data path | 数据路径无效 |
| H2-2002 | Data storage failure | 数据存储失败 |
| H2-2003 | Invalid data value | 数据值无效 |
| H2-2004 | Invalid temp path | 临时数据路径无效 |
| H2-3001 | Module not found | 模块不存在 |
| H2-3002 | Module load failed | 模块加载失败 |
| H2-3003 | Module class not found | 模块类不存在 |
| H2-3004 | Module execution failed | 模块执行失败 |
| H2-3005 | Invalid module reference | 模块引用无效 |
| H2-4001 | Invalid project | 项目无效 |
| H2-4002 | Project start failed | 项目启动失败 |
| H2-5001 | Thread failure | 线程执行失败 |
| H2-6001 | Process failure | 进程执行失败 |
| H2-6002 | Instance already running | 已有实例在运行 |
| H2-7001 | Server port conflict | 服务器端口冲突 |
| H2-7002 | Server failure | 服务器运行失败 |
| H2-7003 | Invalid HTTP request | HTTP 请求无效 |
| H2-7004 | Route not found | 路由不存在 |
| H2-7005 | Handler failure | 处理器执行失败 |
| H2-7006 | Method not allowed | 请求方法不允许 |
| H2-7007 | Request too large | 请求体过大 |
| H2-7008 | Invalid server declaration | 服务器声明无效 |
| H2-7009 | WebSocket failure | WebSocket 连接失败 |
| H2-7010 | MQTT failure | MQTT 连接/协议失败 |
| H2-7011 | TLS failure | TLS 配置/握手失败 |
| H2-7012 | TCP failure | TCP 服务失败 |
| H2-7013 | UDP failure | UDP 服务失败 |
| H2-7014 | IoT failure | IoT 设备/消息失败 |
| H2-7101 | Invalid credentials | 用户名或密码错误 |
| H2-7102 | Authentication required | 需要登录认证 |
| H2-7103 | Setup already completed | 系统已完成初始化 |
| H2-7104 | Password policy violation | 密码不符合策略 |
| H2-7105 | Session expired | 会话已过期 |
| H2-7106 | Control request failed | 控制请求失败或超时 |
| H2-7107 | Invalid control request | 控制请求无效 |
| H2-7109 | Too many login attempts | 登录尝试过多 |
| H2-8001 | Encryption failed | 加密失败 |
| H2-8002 | Decryption failed | 解密失败 |
| H2-9001 | Runtime lifecycle error | 运行时生命周期错误 |
| H2-9002 | Runtime not running | 运行时未启动 |
| H2-9003 | Unexpected error | 未预期错误 |

## 错误响应示例 / Error response example

```json
{"ok": false, "code": "H2-2001", "message": "Invalid data path"}
```

WARNING 说明：`ctx.log.warning("msg")`（无 error/code）返回的 info 中 `code` 为 `null`；带 `error=` 或 `code=` 时使用对应错误码；纯 `error/critical` 无 error/code 时兜底 `H2-9003`。
Warning note: `ctx.log.warning("msg")` without error/code returns `code: null`; with `error=`/`code=` the code is used; plain error/critical fall back to `H2-9003`.

错误信息（info）完整形状 / Full info shape:

```json
{"ok": false, "level": "ERROR", "code": "H2-2001", "message": "Invalid data path", "context": {}, "timestamp": "..."}
```
