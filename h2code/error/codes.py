"""
# 错误码表 / Error code table

全新 h2code 错误码表：每个错误码对应简短英文描述（API 输出用）与中文说明；
所有错误码集中定义在这里，docs/h2code/ERROR_CODES.md 与之保持一致。
Fresh h2code error code table: each code maps to a short English description (used by API output)
and a Chinese explanation; codes live here and docs/h2code/ERROR_CODES.md stays in sync.

Author: Schear.kai
Email: schear.kai@gmail.com

## Variables
```
(variable) ERROR_CODES (dict[str, ErrorCode]): # 错误码到元数据的映射。Code -> metadata mapping.
```

## Classes
```
class ErrorCode: # 单个错误码的英文短句与中文说明。Code metadata with English short text and Chinese note.
```

## Functions
```
def get_error_code(code: str) -> ErrorCode | None:
    # 查询错误码元数据；未知返回 None。Look up code metadata; None when unknown.
```

## Examples
```
from h2code.error.codes import get_error_code

info = get_error_code("H2-2001")
(info.code, info.english)
# 返回: ('H2-2001', 'Invalid data path')
```
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorCode:
    """
    # 错误码元数据 / Error code metadata

    ## Attributes
    ```
    code (str): # 错误码，如 H2-2001。Error code such as H2-2001.
    english (str): # 简短英文描述（API 输出）。Short English message (API output).
    chinese (str): # 中文说明（文档）。Chinese description (documentation).
    ```
    """

    code: str
    english: str
    chinese: str


ERROR_CODES: dict[str, ErrorCode] = {
    "H2-1001": ErrorCode("H2-1001", "Invalid configuration", "配置无效"),
    "H2-1002": ErrorCode("H2-1002", "Invalid project configuration", "项目配置无效"),
    "H2-2001": ErrorCode("H2-2001", "Invalid data path", "数据路径无效"),
    "H2-2002": ErrorCode("H2-2002", "Data storage failure", "数据存储失败"),
    "H2-2003": ErrorCode("H2-2003", "Invalid data value", "数据值无效"),
    "H2-2004": ErrorCode("H2-2004", "Invalid temp path", "临时数据路径无效"),
    "H2-3001": ErrorCode("H2-3001", "Module not found", "模块不存在"),
    "H2-3002": ErrorCode("H2-3002", "Module load failed", "模块加载失败"),
    "H2-3003": ErrorCode("H2-3003", "Module class not found", "模块类不存在"),
    "H2-3004": ErrorCode("H2-3004", "Module execution failed", "模块执行失败"),
    "H2-3005": ErrorCode("H2-3005", "Invalid module reference", "模块引用无效"),
    "H2-4001": ErrorCode("H2-4001", "Invalid project", "项目无效"),
    "H2-4002": ErrorCode("H2-4002", "Project start failed", "项目启动失败"),
    "H2-5001": ErrorCode("H2-5001", "Thread failure", "线程执行失败"),
    "H2-6001": ErrorCode("H2-6001", "Process failure", "进程执行失败"),
    "H2-6002": ErrorCode("H2-6002", "Instance already running", "已有实例在运行"),
    "H2-7001": ErrorCode("H2-7001", "Server port conflict", "服务器端口冲突"),
    "H2-7002": ErrorCode("H2-7002", "Server failure", "服务器运行失败"),
    "H2-7003": ErrorCode("H2-7003", "Invalid HTTP request", "HTTP 请求无效"),
    "H2-7004": ErrorCode("H2-7004", "Route not found", "路由不存在"),
    "H2-7005": ErrorCode("H2-7005", "Handler failure", "处理器执行失败"),
    "H2-7006": ErrorCode("H2-7006", "Method not allowed", "请求方法不允许"),
    "H2-7007": ErrorCode("H2-7007", "Request too large", "请求体过大"),
    "H2-7008": ErrorCode("H2-7008", "Invalid server declaration", "服务器声明无效"),
    "H2-7009": ErrorCode("H2-7009", "WebSocket failure", "WebSocket 连接失败"),
    "H2-7010": ErrorCode("H2-7010", "MQTT failure", "MQTT 连接/协议失败"),
    "H2-7011": ErrorCode("H2-7011", "TLS failure", "TLS 配置/握手失败"),
    "H2-7012": ErrorCode("H2-7012", "TCP failure", "TCP 服务失败"),
    "H2-7013": ErrorCode("H2-7013", "UDP failure", "UDP 服务失败"),
    "H2-7014": ErrorCode("H2-7014", "IoT failure", "IoT 设备/消息失败"),
    "H2-7101": ErrorCode("H2-7101", "Invalid credentials", "用户名或密码错误"),
    "H2-7102": ErrorCode("H2-7102", "Authentication required", "需要登录认证"),
    "H2-7103": ErrorCode("H2-7103", "Setup already completed", "系统已完成初始化"),
    "H2-7104": ErrorCode("H2-7104", "Password policy violation", "密码不符合策略"),
    "H2-7105": ErrorCode("H2-7105", "Session expired", "会话已过期"),
    "H2-7106": ErrorCode("H2-7106", "Control request failed", "控制请求失败或超时"),
    "H2-7107": ErrorCode("H2-7107", "Invalid control request", "控制请求无效"),
    "H2-7109": ErrorCode("H2-7109", "Too many login attempts", "登录尝试过多"),
    "H2-8001": ErrorCode("H2-8001", "Encryption failed", "加密失败"),
    "H2-8002": ErrorCode("H2-8002", "Decryption failed", "解密失败"),
    "H2-9001": ErrorCode("H2-9001", "Runtime lifecycle error", "运行时生命周期错误"),
    "H2-9002": ErrorCode("H2-9002", "Runtime not running", "运行时未启动"),
    "H2-9003": ErrorCode("H2-9003", "Unexpected error", "未预期错误"),
}


def get_error_code(code: str) -> ErrorCode | None:
    """
    # 查询错误码元数据 / Look up error code metadata

    ## Args
    ```
    code (str): # 错误码。Error code.
    ```

    ## Returns
    ```
    ErrorCode | None: # 元数据；未知为 None。Metadata or None.
    ```
    """
    return ERROR_CODES.get(code)
