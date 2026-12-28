"""
# h2code 运行时包 / h2code runtime package

init.py 的薄入口调用 h2code.runtime.cli.main；运行循环/CLI 在 cli.py，项目配置在 config.py，
项目上下文在 context.py。本文件只保留包说明，不 import cli/process：process.manager 需要导入
runtime.config，若包根导入 process 会形成循环依赖；循环依赖应通过拆分模块解决，不在函数内 import。
The thin init.py calls h2code.runtime.cli.main; the loop/CLI lives in cli.py, project config in
config.py and project context in context.py. This package root only carries the package docstring
and does not import cli/process: process.manager imports runtime.config, so importing process here
would create a cycle; cycles are resolved by module layout, never by function-local imports.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

__all__: list[str] = []
