"""项目审计：无用文件、注释覆盖、隐私泄露、测试产物。

    python tools/audit.py

提交前跑一遍，确认没有把临时文件、绝对路径或测试产物带进仓库。
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 允许出现在文档里的敏感词（不是真的泄露） / words that may appear in docs (not real leaks)
SAFE = {"ren770459557@qq.com"}  # 这是作者自己的邮箱，是有意留的

PRIVACY_PATTERNS = [
    (r"C:\\\\Users\\\\[A-Za-z0-9_]+", "Windows 绝对路径"),
    (r"C:/Users/[A-Za-z0-9_]+", "Windows 绝对路径"),
    (r"/home/[a-z0-9_]+/", "Linux 绝对路径"),
    (r"sk-[A-Za-z0-9]{20,}", "疑似 API Key"),
    (r"ghp_[A-Za-z0-9]{20,}", "GitHub Token"),
    (r"password\s*=\s*['\"][^'\"]+", "疑似密码"),
]

TEST_ARTIFACT_GLOBS = [
    "tests/real/*.png", "tests/real/*.jpg", "tests/samples/*",
    "tests/jokers_cut/*", "*.snapshot*", "tests/*.mp4",
]


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, cwd=ROOT,
        encoding="utf-8", errors="replace",
    ).stdout
    return [line for line in out.splitlines() if line.strip()]


def check_temp_files() -> list[str]:
    """临时脚本 / 缓存 / 备份。

    Temporary scripts, caches, and backups.
    """
    issues = []
    for path in ROOT.rglob("*"):
        if any(x in path.parts for x in (".git", "dist", "build")):
            continue
        name = path.name
        if path.is_dir() and name == "__pycache__":
            issues.append(f"缓存目录: {path.relative_to(ROOT)}")
        elif path.is_file() and name.startswith("_") and name.endswith(".py") and name != "__init__.py":
            issues.append(f"临时脚本: {path.relative_to(ROOT)}")
        elif path.is_file() and name.endswith((".pyc", ".pyo", ".bak", ".orig", ".tmp")):
            issues.append(f"临时文件: {path.relative_to(ROOT)}")
        elif path.is_file() and name.endswith(".log"):
            issues.append(f"日志文件: {path.relative_to(ROOT)}")
    return issues


def check_privacy(files: list[str]) -> list[str]:
    issues = []
    for rel in files:
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        if path.suffix not in {".py", ".json", ".md", ".txt", ".yml", ".yaml", ".spec", ".gitignore"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for pattern, label in PRIVACY_PATTERNS:
            for match in re.finditer(pattern, text):
                value = match.group(0)
                if value in SAFE:
                    continue
                line = text[: match.start()].count("\n") + 1
                issues.append(f"{rel}:{line} {label}: {value[:50]}")
    return issues


def check_test_artifacts(files: list[str]) -> list[str]:
    issues = []
    for rel in files:
        for pattern in TEST_ARTIFACT_GLOBS:
            from fnmatch import fnmatch
            if fnmatch(rel, pattern):
                issues.append(rel)
    return issues


def check_docs() -> tuple[int, int, list[str]]:
    """注释覆盖：模块/类/公共函数。

    Docstring coverage: modules, classes, and public functions.
    """
    total_fn = missing_fn = 0
    missing: list[str] = []
    for path in ROOT.rglob("*.py"):
        if any(p in {".git", "__pycache__", "tests", "dist", "build"} for p in path.parts):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rel = path.relative_to(ROOT)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("_"):
                    continue
                total_fn += 1
                if ast.get_docstring(node) is None:
                    missing_fn += 1
                    missing.append(f"{rel}:{node.lineno} {node.name}")
    return total_fn, missing_fn, missing


def check_unused_tools() -> list[str]:
    """tools/ 下没人引用的脚本。

    Scripts under tools/ that nothing references.
    """
    tools_dir = ROOT / "tools"
    if not tools_dir.is_dir():
        return []
    names = {p.stem for p in tools_dir.glob("*.py")}
    used: set[str] = set()
    for path in ROOT.rglob("*.py"):
        if any(p in {".git", "__pycache__", "dist", "build"} for p in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in names:
            if name != path.stem and name in text:
                used.add(name)
    return sorted(names - used)


def main() -> int:
    files = tracked_files()
    print(f"git 跟踪文件: {len(files)} 个\n")

    print("=== 1. 临时文件 ===")
    temp = check_temp_files()
    print("\n".join(temp) if temp else "  （无）")

    print("\n=== 2. 隐私泄露 ===")
    privacy = check_privacy(files)
    print("\n".join(privacy[:20]) if privacy else "  （无）")
    if len(privacy) > 20:
        print(f"  ...共 {len(privacy)} 处")

    print("\n=== 3. 提交的测试产物 ===")
    artifacts = check_test_artifacts(files)
    print("\n".join(artifacts) if artifacts else "  （无）")

    print("\n=== 4. 注释覆盖（公共函数）===")
    total, miss, missing = check_docs()
    print(f"  {total - miss}/{total} 有 docstring")
    if missing:
        print("  缺注释：")
        print("\n".join("    " + m for m in missing[:15]))
        if len(missing) > 15:
            print(f"    ...共 {len(missing)} 个")

    print("\n=== 5. tools/ 未被引用的脚本 ===")
    unused = check_unused_tools()
    print("\n".join("  " + u + ".py" for u in unused) if unused else "  （无）")

    print("\n=== 6. 大文件（>1MB，git 跟踪的）===")
    big = []
    for rel in files:
        path = ROOT / rel
        if path.is_file() and path.stat().st_size > 1_000_000:
            big.append((path.stat().st_size / 1024 / 1024, rel))
    for size, rel in sorted(big, reverse=True)[:10]:
        print(f"  {size:6.1f} MB  {rel}")
    if not big:
        print("  （无）")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
