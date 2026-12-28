"""
# h2code 依赖安装入口 / h2code dependency installer

在**系统 Python 3.14.x** 上安装 pip 依赖（不创建/不依赖 .venv；**仅支持 3.14.x**，3.15+ 暂不支持——
numpy/onnxruntime/tokenizers 等锁定版本尚无 cp315 wheel，pip 会回退源码编译）：
- 始终安装核心依赖 `requirements-core.txt`（h2code 框架自身）；
- 默认只安装当前 `project/` 下**实际存在**的项目依赖：先处理核心与 `sys`，再扫描 `project/*` 安装
  其余项目（复制到另一台机器只带部分项目时，只装实际存在的项目依赖）；
- 也可显式指定项目：`python install.py sys`（只装核心 + 指定项目，不强制安装 sys）；
- `--dev` 追加测试工具 `requirements-tools.txt`；`--list` 查看项目/依赖；`--dry-run` 只打印计划；
- `--sync-root`：仅把官方项目 `sys` / `example` 聚合写回根 `requirements.txt`，其它项目不写入；
  默认安装时若发现根文件漏引用会警告（不静默改写），`test_docs` 也会强制检查；
- 根 `requirements.txt` 是官方聚合（核心 + example + sys），供全仓/CI/参考；只复制部分项目时不要直接
  用它（`-r` 文件可能不存在），请用本脚本。
- **不把 h2code 注册进 pip**：本脚本只安装 requirements 里的第三方依赖，不执行 `pip install -e .` /
  `pip install .`；`pip show h2code` 不会出现。h2code 从仓库源码运行（`init.py`/仓库根进入 sys.path，
  CLI 根目录默认定位仓库根；项目模块由 ModuleLoader 从 `project/` 加载），因此复制仓库即可运行、多个
  副本不会在同一个系统 Python 里互相覆盖。确需在仓库外 `import h2code` 时，再手动执行
  `python -m pip install -e .`（editable；全局注册，多副本/热加载场景需自行避免冲突）。

Install pip dependencies into the current **system Python 3.14.x** (no .venv required; 3.14.x
only — 3.15+ is rejected because pinned numpy/onnxruntime/tokenizers have no cp315 wheels and pip
would fall back to source builds): always the core `requirements-core.txt`; by default only
projects actually present under `project/`: core and `sys` are installed first, then the remaining
projects are discovered under `project/*`. Explicit project ids select a subset; `--dev` adds test
tools; `--list`/`--dry-run` inspect. The root `requirements.txt` aggregates only core, `example`,
and `sys`; other projects are installed only through this scanner.

Usage:
  python3.14 install.py                # core + sys, then scanned projects
  python3.14 install.py sys example    # core + selected projects
  python3.14 install.py --dev          # + test/dev tools
  python3.14 install.py --list
  python3.14 install.py --dry-run sys
  python3.14 install.py --sync-root    # 同步根 requirements.txt 引用后再安装
  py -3.14 install.py                  # Windows（必须 3.14.x；3.15 上 numpy 无 wheel，会失败）

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PROJECTS_DIR = ROOT / "project"
ROOT_PROJECTS: tuple[str, ...] = ("sys", "example")
NL = chr(10)
CORE_FILE = ROOT / "requirements-core.txt"
TOOLS_FILE = ROOT / "requirements-tools.txt"
MIN_PYTHON = (3, 14)
MAX_PYTHON = (3, 15)  # exclusive: 3.14.x supported; 3.15+ unsupported until deps ship cp315 wheels


def _configure_stdio() -> None:
    """# 尽力把标准输出/错误设为 UTF-8（管道/重定向/Windows 下中文提示不乱码）。Use UTF-8 stdio."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001 - non-reconfigurable streams
            pass


def _root_header(old: str) -> str:
    """# 保留根 requirements.txt 现有头部注释（无则用默认说明）。Keep existing aggregate header."""
    lines = old.splitlines()
    header: list[str] = []
    for line in lines:
        if line.strip().startswith("-r "):
            break
        header.append(line)
    while header and not header[-1].strip():
        header.pop()
    if not header:
        header = [
            "# h2code 官方运行依赖 = 核心 + example + sys（aggregate；全仓开发/CI/参考）",
            "# 其他 project/* 由 install.py 扫描安装；只复制部分项目时用 python install.py（不要直接装根文件）。",
        ]
    return NL.join(header)


def _root_missing_refs() -> list[str]:
    """# 根 requirements.txt 中缺失的项目 -r 引用。Missing project refs in root requirements."""
    root_file = ROOT / "requirements.txt"
    try:
        text = root_file.read_text(encoding="utf-8")
    except OSError:
        text = ""
    lines = {line.strip() for line in text.splitlines()}
    missing: list[str] = []
    if "-r requirements-core.txt" not in lines:
        missing.append("-r requirements-core.txt")
    for project_id in ROOT_PROJECTS:
        if not _project_file(project_id).is_file():
            continue
        ref = f"-r project/{project_id}/requirements.txt"
        if ref not in lines:
            missing.append(ref)
    return missing


def _sync_root(*, dry_run: bool = False) -> int:
    """# 用官方项目（sys/example）同步根 requirements.txt 的聚合引用。Sync official aggregate refs."""
    root_file = ROOT / "requirements.txt"
    try:
        old = root_file.read_text(encoding="utf-8")
    except OSError:
        old = ""
    refs = ["-r requirements-core.txt"]
    skipped: list[str] = []
    for project_id in ROOT_PROJECTS:
        if _project_file(project_id).is_file():
            refs.append(f"-r project/{project_id}/requirements.txt")
        else:
            skipped.append(project_id)
    new = _root_header(old) + NL + NL.join(refs) + NL
    for project_id in skipped:
        print(
            f"警告：project/{project_id}/requirements.txt 不存在，未加入根 requirements.txt"
            "（按约定应保留注释声明文件）。",
            file=sys.stderr,
        )
    if new == old:
        print("根 requirements.txt 已是最新（核心 + 官方项目）。")
        return 0
    if dry_run:
        print("将把根 requirements.txt 更新为：")
        for ref in refs:
            print(f"  {ref}")
        return 0
    temp = root_file.with_name(root_file.name + f".tmp-{os.getpid()}")
    try:
        temp.write_text(new, encoding="utf-8")
        os.replace(temp, root_file)
    except OSError as exc:
        print(f"错误：写根 requirements.txt 失败：{exc}", file=sys.stderr)
        return 1
    print(f"已同步根 requirements.txt：核心 + 官方项目 {len(refs) - 1} 个。")
    return 0


def _python_supported(version: tuple[int, int]) -> bool:
    """# 版本是否受支持（仅 3.14.x；3.15+ 暂不支持）。Whether version is supported (3.14.x only)."""
    return MIN_PYTHON <= version < MAX_PYTHON


def _python_problem(version: tuple[int, int] | None = None) -> str | None:
    """# 返回不支持的 Python 版本提示，支持则 None。Unsupported-Python message or None."""
    current = sys.version_info[:2] if version is None else version
    if _python_supported(current):
        return None
    label = f"{current[0]}.{current[1]}"
    if current < MIN_PYTHON:
        return (
            f"错误：需要 Python 3.14.x，当前为 {label}（太旧）。请安装系统 Python 3.14 x64"
            "（Windows: py -3.14 install.py；macOS/Linux: python3.14 install.py），"
            "不要使用 /usr/bin/python3 3.9 等旧解释器。"
        )
    return (
        f"错误：暂不支持 Python {label}；本项目只支持并验证 Python 3.14.x"
        "（pyproject: requires-python >=3.14,<3.15）。"
        "Python 3.15 上 numpy==2.4.2 / onnxruntime==1.32.0 / tokenizers==0.22.2 等尚无可用 wheel，"
        "pip 会退回源码编译（Windows 无 MSVC 时 meson 报 Unknown compiler）并失败。"
        "请安装 Python 3.14 x64 后运行 py -3.14 install.py（或 "
        "...\\Python314\\python.exe install.py）；3.15 可以保留但不要用默认 python 指向它。"
    )


def _python_ok() -> bool:
    """# 检查当前解释器是否为受支持的 Python 3.14.x。Check interpreter is supported 3.14.x."""
    problem = _python_problem()
    if problem is None:
        return True
    print(problem, file=sys.stderr)
    return False


def _requirement_lines(path: Path) -> list[str]:
    """# 读取 requirements 文件中的有效依赖行（忽略空行/注释）。Read effective requirement lines."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _present_projects() -> list[str]:
    """# 当前 project/ 下存在的项目 ID（排序；忽略隐藏目录）。Present project ids."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(
        child.name
        for child in PROJECTS_DIR.iterdir()
        if child.is_dir() and not child.name.startswith((".", "_"))
    )


def _is_valid_project_id(project_id: str) -> bool:
    """# 项目 ID 只允许字母/数字/_/-，防止路径穿越。Validate project id characters."""
    return bool(project_id) and all(char.isalnum() or char in {"_", "-"} for char in project_id)


def _project_file(project_id: str) -> Path:
    """# 项目依赖文件路径 project/<id>/requirements.txt。Project requirements path."""
    return PROJECTS_DIR / project_id / "requirements.txt"


def _select_projects(requested: list[str], *, all_projects: bool) -> tuple[list[str], list[str]]:
    """# 解析要安装的项目集合（返回 project ids 与错误信息）。Resolve selected projects."""
    present = _present_projects()
    if requested and all_projects:
        return [], ["不能同时使用 --all 与显式项目 ID。"]
    if requested:
        errors: list[str] = []
        selected: list[str] = []
        for project_id in requested:
            if not _is_valid_project_id(project_id):
                errors.append(f"非法项目 ID：{project_id!r}")
            elif project_id not in present:
                errors.append(
                    f"项目不存在：project/{project_id}（当前存在：{', '.join(present) or '无'}）"
                )
            elif project_id not in selected:
                selected.append(project_id)
        return (selected, errors) if not errors else ([], errors)
    # 默认 / --all：当前 project/ 下实际存在的项目；复制部分项目时只装这些。
    return present, []


def _build_plan(
    selected: list[str], *, dev: bool, include_core: bool = True
) -> tuple[list[Path], list[str]]:
    """# 构造本次要传给 pip 的 requirements 文件列表与提示信息。Build install plan."""
    files: list[Path] = []
    warnings: list[str] = []
    if include_core:
        if not CORE_FILE.is_file():
            warnings.append(f"缺少核心依赖文件：{CORE_FILE.name}")
        else:
            files.append(CORE_FILE)
    for project_id in selected:
        path = _project_file(project_id)
        if not path.is_file():
            warnings.append(
                f"project/{project_id}/requirements.txt 不存在（按无第三方依赖处理；"
                "按约定应保留注释说明文件）"
            )
            continue
        files.append(path)
    if dev:
        if TOOLS_FILE.is_file():
            files.append(TOOLS_FILE)
        else:
            warnings.append(f"缺少开发工具依赖文件：{TOOLS_FILE.name}")
    return files, warnings


def _print_list(selected: list[str], *, dev: bool) -> None:
    """# 打印当前 Python、核心/项目/工具依赖清单（不安装）。Print dependency inventory."""
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    core = _requirement_lines(CORE_FILE)
    print(f"核心依赖: {CORE_FILE.name}（{len(core)} 项）")
    for line in core:
        print(f"  - {line}")
    present = _present_projects()
    print("项目依赖（当前 project/ 下存在；默认只装这些）:")
    if not present:
        print("  （无项目）")
    for project_id in present:
        path = _project_file(project_id)
        lines = _requirement_lines(path)
        suffix = "" if project_id in selected else "  [本次不安装]"
        if path.is_file():
            detail = f"{len(lines)} 项" if lines else "无第三方依赖"
            print(f"  - {project_id}: {path.relative_to(ROOT).as_posix()}（{detail}）{suffix}")
        else:
            print(f"  - {project_id}: 缺少 requirements.txt（按无第三方依赖）{suffix}")
    tools = _requirement_lines(TOOLS_FILE)
    print(
        f"测试/开发工具: {TOOLS_FILE.name}（{len(tools)} 项）"
        + (" [--dev 启用]" if not dev else "")
    )
    for line in tools:
        print(f"  - {line}")
    print("提示: python install.py            # 核心 + sys，随后扫描 project/*")
    print("      python install.py example    # 只装指定项目")
    print("      python install.py --dev      # 追加测试/开发工具")


def _install(files: list[Path], *, user: bool = False) -> int:
    """# 用当前解释器的 pip 安装计划中的 requirements 文件（可加 --user）。Run pip install."""
    if not files:
        print("错误：没有可安装的依赖文件。", file=sys.stderr)
        return 2
    command = [sys.executable, "-m", "pip", "install"]
    if user:
        command.append("--user")
    for path in files:
        command.extend(["-r", str(path)])
    print("执行:", shlex.join(command))
    try:
        completed = subprocess.run(command, cwd=str(ROOT), check=False)
    except OSError as exc:
        print(f"错误：无法启动 pip：{exc}", file=sys.stderr)
        return 1
    if completed.returncode != 0:
        print(
            "pip 安装失败。若提示 No module named pip，请先执行："
            f" {shlex.join([sys.executable, '-m', 'ensurepip', '--upgrade'])}",
            file=sys.stderr,
        )
    return int(completed.returncode)


def _run_plan(
    files: list[Path],
    warnings: list[str],
    scope: str,
    *,
    dry_run: bool,
    user: bool,
) -> int:
    """# 打印并执行一次 pip 依赖安装计划。Print and run one install plan."""
    for message in warnings:
        print(f"警告：{message}", file=sys.stderr)
    print(f"安装范围：{scope}")
    print("依赖文件：")
    for path in files:
        print(f"  - {path.relative_to(ROOT).as_posix()}")
    if dry_run:
        command = [sys.executable, "-m", "pip", "install"]
        if user:
            command.append("--user")
        for path in files:
            command.extend(["-r", str(path)])
        print("将执行:", shlex.join(command))
        return 0
    code = _install(files, user=user)
    if code == 0:
        print(f"完成：已安装 {scope}（解释器 {sys.executable}）。")
    return code


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """# 解析命令行参数。Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        prog="install.py",
        description=(
            "h2code 依赖安装（系统 Python 3.14.x，仅 3.14；3.15+ 暂不支持；无需 .venv）："
            "默认先装核心 + sys，再扫描 project/* 安装其余项目（或只装指定项目）"
        ),
        epilog=(
            "示例：python install.py | python install.py sys | "
            "python install.py --dev | python install.py --list | "
            "python install.py --dry-run sys | python install.py --sync-root。"
            "注意：只安装第三方依赖，不把 h2code 注册进 pip（不执行 pip install -e .）；"
            "h2code 由仓库源码运行，如确需仓库外 import 可手动 python -m pip install -e ."
        ),
    )
    parser.add_argument(
        "projects",
        nargs="*",
        metavar="PROJECT",
        help="只安装这些项目（project/<id>）；缺省为当前 project/ 下存在的全部项目",
    )
    parser.add_argument("--all", action="store_true", help="显式安装当前存在的全部项目（默认行为）")
    parser.add_argument(
        "--dev", action="store_true", help="追加 requirements-tools.txt（pytest/ruff/debugpy）"
    )
    parser.add_argument(
        "--user",
        action="store_true",
        help="传给 pip --user（系统 site-packages 不可写时安装到当前用户 site-packages）",
    )
    parser.add_argument("--list", action="store_true", help="列出依赖清单，不安装")
    parser.add_argument(
        "--sync-root",
        action="store_true",
        help="把官方项目 sys/example 的 -r 引用同步写回根 requirements.txt（默认只警告不自动改）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印将执行的 pip 命令，不安装")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """# 安装入口：校验环境 → 解析项目 → 安装。Installer entry point."""
    _configure_stdio()
    args: Any = _parse_args(sys.argv[1:] if argv is None else argv)
    if not _python_ok():
        return 2
    selected, errors = _select_projects(args.projects, all_projects=args.all)
    if errors:
        for message in errors:
            print(f"错误：{message}", file=sys.stderr)
        return 2
    if args.list:
        _print_list(selected, dev=bool(args.dev))
        missing_refs = _root_missing_refs()
        if missing_refs:
            print("根 requirements.txt 未引用（可运行 python install.py --sync-root）:")
            for ref in missing_refs:
                print(f"  - {ref}")
        return 0
    if args.sync_root:
        code = _sync_root(dry_run=bool(args.dry_run))
        if code != 0 or args.dry_run:
            return code
    else:
        missing_refs = _root_missing_refs()
        if missing_refs:
            print(
                "警告：根 requirements.txt 缺少以下引用（可运行 python install.py --sync-root 自动聚合；"
                "test_docs 会检查）：" + "、".join(missing_refs),
                file=sys.stderr,
            )
    if args.projects:
        files, warnings = _build_plan(selected, dev=bool(args.dev))
        scope = "核心" if not selected else "核心 + 项目 " + ", ".join(selected)
        if args.dev:
            scope += " + 测试工具"
        return _run_plan(
            files, warnings, scope, dry_run=bool(args.dry_run), user=bool(args.user)
        )
    phase1_projects = [pid for pid in selected if pid == "sys"]
    phase1_files, phase1_warnings = _build_plan(phase1_projects, dev=False)
    phase1_scope = "核心" + (" + sys" if phase1_projects else "")
    code = _run_plan(
        phase1_files,
        phase1_warnings,
        phase1_scope,
        dry_run=bool(args.dry_run),
        user=bool(args.user),
    )
    if code != 0:
        return code
    remaining = [pid for pid in _present_projects() if pid not in phase1_projects]
    phase2_files, phase2_warnings = _build_plan(
        remaining, dev=bool(args.dev), include_core=False
    )
    if phase2_files:
        parts: list[str] = []
        if remaining:
            parts.append("扫描 project/* 安装项目 " + ", ".join(remaining))
        if args.dev:
            parts.append("测试工具")
        return _run_plan(
            phase2_files,
            phase2_warnings,
            " + ".join(parts),
            dry_run=bool(args.dry_run),
            user=bool(args.user),
        )
    for message in phase2_warnings:
        print(f"警告：{message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
