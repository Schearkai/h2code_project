"""
# 跨平台原子文件写 / Cross-platform atomic file write

Windows 上目标文件被其它进程并发读取（如 sys/进程监控或 h2agent 读取 run/status.json）或被杀软
短暂占用时，`os.replace` 会抛 PermissionError（rename 需要删除/替换权限，而读取方不共享 delete）；
这里对 replace 重试，仍失败则降级为直接覆盖写，避免运行期状态/控制文件持续写失败。
On Windows, readers or antivirus handles can make `os.replace` fail with PermissionError; retry the
replace and fall back to an in-place write so runtime status/control files keep updating.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import os
import time
from pathlib import Path


def write_text_atomic(target: Path, text: str, *, retries: int = 6) -> None:
    """
    # 原子写文本；Windows 占用时重试并降级直接写。Write text atomically with Windows fallback.

    ## Args
    ```
    target (Path): # 目标文件。Target file.
    text (str): # UTF-8 文本内容。UTF-8 text content.
    retries (int): # replace 重试次数。Replace retries.
    ```

    ## Raises
    ```
    OSError: # 所有尝试均失败时抛出最后的错误。Raised when all attempts fail.
    ```
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + f".tmp-{os.getpid()}")
    temp.write_text(text, encoding="utf-8")
    last: OSError | None = None
    try:
        for attempt in range(max(1, retries)):
            try:
                os.replace(temp, target)
                return
            except PermissionError as exc:
                last = exc
                if attempt + 1 < retries:
                    time.sleep(0.04 * (attempt + 1))
            except OSError as exc:
                last = exc
                break
        try:
            # 读取方通常以共享读写打开；单次 write 覆盖可比 rename 成功，尽量缩短读者看到半截内容的窗口。
            with open(target, "wb", buffering=0) as handle:
                handle.write(text.encode("utf-8"))
        except OSError as exc:
            raise (last or exc) from exc
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
