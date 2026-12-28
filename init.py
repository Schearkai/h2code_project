"""
# h2code 启动入口 / h2code launcher

薄入口：只用当前解释器把 CLI 交给 h2code.runtime.cli.main；启动、DataManager、项目循环都在 h2code/runtime/。
**不再自动切换 .venv**：h2code 使用系统 Python 3.14+，依赖通过根目录 `install.py` 安装到当前解释器
（`python install.py` 默认只装核心 + 当前存在的项目；`python install.py sys h2agent` 只装指定项目）。
如果自行使用了虚拟环境，直接用该环境的 python 运行本文件即可，项目本身不依赖 .venv。

Thin launcher: delegates the CLI to h2code.runtime.cli.main using the current interpreter. It no
longer auto-switches to a .venv: h2code targets system Python 3.14+, with dependencies installed
into that interpreter by `install.py` (core + present projects by default; positional project ids
for a subset). A user-managed virtualenv works by invoking its python directly; .venv is not
required by the project.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import sys

from h2code.runtime.cli import main

if __name__ == "__main__":
    code = main()
    if code:
        sys.exit(code)
