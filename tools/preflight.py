"""推送前门禁：泄露 / 注释 / 更新信息 / README 同步 / 编译 / 测试。

对应工作约定的「推送前必做（四查）」。任何一项不通过就返回非 0，
并把问题逐条列出来。

    python tools/preflight.py           # 全量（含跑测试，较慢）
    python tools/preflight.py --fast    # 只查文本类，跳过编译和测试
    python tools/preflight.py --why     # 顺带解释每条检查在防什么

设计取向
--------
宁可漏报也不误报：报假警会让人直接无视门禁，那比没有门禁更糟。所以检测器
自身（tools/preflight.py、tools/audit.py）、规则文档里的示例、以及回环地址
都会被排除。
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: 不参与泄漏扫描的文件：检测器自身与规则文档（里面必然有示例字符串）
# files skipped by the leak scan: the checker itself and the rules doc (they necessarily contain sample strings)
LEAK_SCAN_EXCLUDE = {
    "tools/preflight.py",
    "tools/audit.py",
    "AGENTS.md",
    "WORKFLOW.md",
}

#: 泄漏模式 (正则, 说明)。回环/占位符在下面单独排除。
# leak patterns (regex, description); loopback and placeholders are excluded below
LEAK_PATTERNS = [
    (re.compile(r"[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9_.\-]+"), "Windows 用户目录绝对路径"),
    (re.compile(r"/home/[a-z0-9_]+/"), "Linux 用户目录绝对路径"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}"), "OpenAI 风格 API key"),
    (re.compile(r"\bghp_[A-Za-z0-9]{16,}"), "GitHub personal access token"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key id"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "私钥"),
    (re.compile(r"(?i)\b(password|passwd|secret)\s*[:=]\s*[\"'][^\"']{6,}[\"']"), "硬编码口令"),
    (re.compile(r"\bRTX\s?\d{4}\b|GTX\s?\d{4}\b|Radeon\s?RX\s?\d{4}\b"), "显卡型号（环境指纹）"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "IP 地址"),
]

#: 不算泄露的 IP：回环、全零、内网段、广播，以及版本号常见的 x.y.z.0 写法
#: IPs that are not leaks: loopback, all-zero, private ranges, broadcast, and the
#: x.y.z.0 shape that version strings use
_SAFE_IP = re.compile(
    r"^(?:127\.|0\.|10\.|192\.168\.|169\.254\.|255\.)"
    r"|^172\.(?:1[6-9]|2\d|3[01])\."
    r"|\.0$"
)

#: 允许出现的占位/回环写法（命中后如果只含这些就放过）
# allowed placeholder / loopback spellings (pass when the hit only contains these)
ALLOWED_HINTS = ("127.0.0.1", "0.0.0.0", "localhost", "用户名", "<user>", "example", "示例")

#: 判断是否含中文 / detect CJK characters
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
#: 判断是否含「像样的英文」。
#:
#: 认三种形态，避免把 JSON / FEN / UCI / DPI / KataGo 这类专有名词当成英文对照
#: （它们不是翻译，不该让检查通过）：
#:   - 两个以上英文单词：``read config``
#:   - 一个长英文单词：``Fallback`` / ``detection``
#:   - 显式的双语分隔符：``界面 / UI``（本项目约定的行内写法）
EN_RE = re.compile(
    r"[A-Za-z]{3,}[^A-Za-z\n]{1,3}[A-Za-z]{3,}"  # 两个英文词，中间允许空格/标点
    r"|[A-Za-z]{8,}"                              # 或一个长英文词
    r"|/[ \t]*[A-Za-z]{2,}"                      # 或本项目约定的双语分隔符 ` / xx`
)

#: 不该被 git 跟踪的运行时产物后缀 / runtime artifact suffixes that must not be tracked by git
RUNTIME_SUFFIXES = {".log", ".tmp", ".part", ".bak"}
#: 这些目录整体不该被跟踪 / directories that must not be tracked at all
RUNTIME_DIRS = ("gtp_logs/", "dist/", "build/", "__pycache__/")

#: .gitignore 必须包含的条目
REQUIRED_IGNORES = ["configs/llm.json", "configs/engines.json", "error.log", "gtp_logs/"]

#: 只改这些路径时，允许不更新 README 的更新记录（纯内部/脚本改动）
# paths that may change without a README changelog entry (internal tooling only)
README_EXEMPT_PREFIXES = ("tools/", ".gitignore", "AGENTS.md")
#: 这些文件即使改了代码也不要求同步 README（纯工具/规则类改动） / files that may change without README sync (tooling / rules only)


class Report:
    """收集检查结果，最后统一输出。

    Collect check results and print them all at the end.
    """

    def __init__(self) -> None:
        self.items: list[tuple[str, bool, list[str]]] = []

    def add(self, name: str, ok: bool, problems: list[str] | None = None) -> None:
        self.items.append((name, ok, problems or []))

    @property
    def ok(self) -> bool:
        return all(ok for _n, ok, _p in self.items)

    def render(self) -> None:
        print()
        for name, ok, problems in self.items:
            mark = "OK  " if ok else "FAIL"
            print(f"[{mark}] {name}")
            for p in problems[:12]:
                print(f"         - {p}")
            if len(problems) > 12:
                print(f"         ... 还有 {len(problems) - 12} 条")
        print()
        if self.ok:
            print("四查 + 编译 + 测试全部通过，可以推送。")
        else:
            print("有检查未通过，先修好再推。")


# ------------------------------------------------------------------ git 工具 / git helpers
def _git(*args: str) -> str:
    """跑一条 git 命令，失败返回空串（检查里不因为 git 报错就整体崩）。

    Run one git command; return an empty string on failure, so a git error
    never crashes the whole check.
    """
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            encoding="utf-8",
            errors="replace",
        )
        return out.stdout if out.returncode == 0 else ""
    except Exception:
        return ""


def _tracked_files() -> list[str]:
    return [line for line in _git("ls-files").splitlines() if line.strip()]


def _changed_paths() -> list[str]:
    """本次相对远端（或 HEAD）改动过的路径：已提交 + 工作区 + 暂存。

    Paths changed relative to the remote (or HEAD): committed + staged + working tree.
    """
    paths: set[str] = set()
    for line in _git("diff", "--name-only", "origin/main...HEAD").splitlines():
        if line.strip():
            paths.add(line.strip())
    for line in _git("status", "--porcelain").splitlines():
        name = line[3:].strip()
        if " -> " in name:  # 重命名
            name = name.split(" -> ", 1)[1]
        if name:
            paths.add(name)
    return sorted(paths)


def _is_text(path: pathlib.Path) -> bool:
    """粗略判断是不是文本文件（二进制一律跳过扫描）。

    Roughly decide whether a file is text (binary files are always skipped).
    """
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return False
        path.read_text(encoding="utf-8")
        return True
    except (OSError, UnicodeDecodeError):
        return False


# ------------------------------------------------------------------ 1. 泄露 / leaks
def check_leaks(report: Report, explain: bool) -> None:
    if explain:
        print("· 泄露检查：防止把本机路径/密钥/环境指纹/运行时产物推上去")

    problems: list[str] = []

    # a) 扫描被跟踪的文本文件 / scan tracked text files
    for rel in _tracked_files():
        if rel in LEAK_SCAN_EXCLUDE:
            continue
        path = ROOT / rel
        if not path.is_file() or not _is_text(path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if any(hint in line for hint in ALLOWED_HINTS):
                continue
            for pattern, label in LEAK_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                if label == "IP 地址" and _SAFE_IP.search(match.group(0)):
                    continue
                problems.append(f"{rel}:{lineno} {label}")
                break

    # b) 不该被跟踪的运行时产物 / runtime artifacts that must not be tracked
    for rel in _tracked_files():
        low = rel.replace("\\", "/")
        if any(low.startswith(d) for d in RUNTIME_DIRS):
            problems.append(f"{rel} 属于运行时/构建产物，不该被 git 跟踪")
        elif pathlib.Path(low).suffix.lower() in RUNTIME_SUFFIXES:
            problems.append(f"{rel} 是运行时产物后缀，不该被跟踪")

    # c) .gitignore 关键条目
    gitignore = ROOT / ".gitignore"
    ignore_text = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
    for entry in REQUIRED_IGNORES:
        if entry not in ignore_text:
            problems.append(f".gitignore 缺少规则: {entry}")

    report.add("1. 泄露检查", not problems, problems)


# ------------------------------------------------------------ 2. 注释完整性 / comment completeness
def check_docstrings(report: Report, explain: bool) -> None:
    if explain:
        print("· 注释检查：公开 API 与模块必须有 docstring（私有函数不强制）")

    problems: list[str] = []
    public = documented = 0

    for path in sorted((ROOT / "gameread").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if "mortal/mortal" in rel:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            problems.append(f"{rel} 语法错误: {exc}")
            continue

        if ast.get_docstring(tree) is None:
            problems.append(f"{rel} 缺模块级 docstring")

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if node.name.startswith("_") and not node.name.startswith("__"):
                continue  # 私有辅助函数不强制
            public += 1
            if ast.get_docstring(node) is None:
                problems.append(f"{rel}:{node.lineno} {node.name} 缺 docstring")
            else:
                documented += 1

    if public:
        ratio = documented / public * 100
        # 340/341 不该显示成 100%，未达标时保留一位小数
        # 340/341 should not read as 100% — keep one decimal until it is complete
        shown = "100%" if ratio >= 100 else f"{ratio:.1f}%"
        pct = f"{documented}/{public} ({shown})"
    else:
        pct = "0/0"
    if documented != public:
        problems.insert(0, f"公开 API docstring 覆盖 {pct}，要求 100%")
    # 双语检查：docstring 要中文 + 英文；中文行内注释要有英文对照
    bilingual = _check_bilingual()
    problems.extend(bilingual)

    report.add(
        f"2. 注释完整性（公开 API {pct}，双语 {len(bilingual)} 处待补）",
        not problems,
        problems,
    )


def _project_py_files() -> list[pathlib.Path]:
    """项目自己的 Python 文件（排除打包产物、模型源码、测试产物）。

    The project's own Python files (excluding build output, model sources, test artifacts).
    """
    out = []
    for path in sorted(ROOT.rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if any(rel.startswith(x) for x in ("dist/", "build/", "models/", "tests/")):
            continue
        if "mortal/mortal" in rel:
            continue
        out.append(path)
    return out


def _check_bilingual() -> list[str]:
    """检查注释是否为「中文 + 英文」。

    规则（见工作约定）：
    - 每条 docstring 要么纯英文，要么中文里带英文对照；
    - 中文行内 ``#`` 注释，同一行或紧邻上一行要有英文。

    只报「有中文但没有英文」的情况，纯英文注释一律放行。
    """
    problems: list[str] = []

    for path in _project_py_files():
        rel = path.relative_to(ROOT).as_posix()
        try:
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src)
        except (OSError, SyntaxError):
            continue

        nodes = [tree] + [
            n
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        for node in nodes:
            doc = ast.get_docstring(node, clean=True)
            if not doc:
                continue
            if CJK_RE.search(doc) and not EN_RE.search(doc):
                lineno = getattr(node, "lineno", 1)
                name = getattr(node, "name", "<module>")
                problems.append(f"{rel}:{lineno} {name} 的 docstring 缺英文")

        # 行内注释：按「连续注释块」判定。
        # 一条解释常常写成好几行（中文一写就三四行），逐行要求英文不现实；
        # 只要这一块里有一句英文对照就算过。
        # inline comments are judged per consecutive block; one explanation often spans several lines, so requiring English on every line is unrealistic — one English sentence in the block is enough
        lines = src.splitlines()
        i = 0
        while i < len(lines):
            stripped = lines[i].strip()
            if not stripped.startswith("#") or stripped.startswith("#!"):
                i += 1
                continue
            start = i
            block: list[str] = []
            while i < len(lines):
                cur = lines[i].strip()
                if not cur.startswith("#") or cur.startswith("#!"):
                    break
                block.append(cur)
                i += 1
            text = " ".join(block)
            if CJK_RE.search(text) and not EN_RE.search(text):
                problems.append(f"{rel}:{start + 1} 行内注释块缺英文")

    return problems


# -------------------------------------------------------- 3. 更新记录 / README
def _readme_text() -> str:
    path = ROOT / "README.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def check_changelog(report: Report, explain: bool) -> None:
    if explain:
        print("· 更新信息：README 的「更新记录」要有一条本次改动")

    problems: list[str] = []
    text = _readme_text()

    if "## 更新记录" not in text:
        problems.append("README 缺少「## 更新记录」章节")
    else:
        tail = text.split("## 更新记录", 1)[1]
        # 第一条条目：标题后第一个 ### 开头 / first entry: the first ### heading after the section title
        first = re.search(r"^###\s+(.+)$", tail, re.M)
        if not first:
            problems.append("「更新记录」下面没有任何条目")
        else:
            title = first.group(1).strip()
            if len(title) < 6:
                problems.append(f"更新记录条目过于笼统: {title!r}")

    report.add("3. 更新信息", not problems, problems)


def check_readme_sync(report: Report, explain: bool) -> None:
    if explain:
        print("· 主页同步：改了代码就要求 README 也有改动")

    changed = _changed_paths()
    if not changed:
        report.add("4. 主页同步（本次无改动）", True, [])
        return

    touched_code = [
        p for p in changed
        if p.startswith("gameread/") or p.endswith(".spec") or p in ("run.py",)
    ]
    touched_readme = "README.md" in changed
    only_exempt = all(p.startswith(README_EXEMPT_PREFIXES) for p in changed)

    problems: list[str] = []
    if touched_code and not touched_readme and not only_exempt:
        problems.append(
            "改动包含 " + ", ".join(touched_code[:3])
            + " 等代码文件，但 README 没有一起更新（更新记录 / 已知边界 / 性能表）"
        )

    report.add("4. 主页（README）同步", not problems, problems)


# --------------------------------------------------------------- 5/6. 编译与测试 / compilation and tests
def check_compile(report: Report) -> None:
    try:
        out = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", "gameread", "tools", "run.py"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=300,
            encoding="utf-8",
            errors="replace",
        )
        problems = []
        if out.returncode != 0:
            problems = [line for line in (out.stderr or out.stdout).splitlines() if line.strip()]
        report.add("5. 编译", out.returncode == 0, problems[:10])
    except Exception as exc:
        report.add("5. 编译", False, [f"执行失败: {exc}"])


def check_tests(report: Report) -> None:
    scripts = sorted((ROOT / "tools").glob("*_test.py")) + [ROOT / "tools" / "selftest.py"]
    failed: list[str] = []
    for script in scripts:
        if not script.is_file():
            continue
        rel = script.relative_to(ROOT).as_posix()
        # real_test 需要真实截图，缺素材时失败属预期
        if script.name == "real_test.py":
            continue
        try:
            out = subprocess.run(
                [sys.executable, str(script)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=600,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as exc:
            failed.append(f"{rel}: 执行失败 {exc}")
            continue
        if out.returncode != 0:
            tail = [l for l in (out.stdout or "").splitlines() if "FAIL" in l][:3]
            failed.append(f"{rel}: 退出码 {out.returncode}" + ("；" + " / ".join(tail) if tail else ""))

    report.add(f"6. 测试（{len(scripts) - 1} 个工具）", not failed, failed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="推送前门禁")
    parser.add_argument("--fast", action="store_true", help="只查文本类，跳过编译和测试")
    parser.add_argument("--why", action="store_true", help="说明每条检查在防什么")
    args = parser.parse_args(argv)

    report = Report()
    print(f"仓库: {ROOT}")
    changed = _changed_paths()
    print(f"本次改动: {len(changed)} 个文件" + (f"（{', '.join(changed[:5])}…）" if changed else ""))

    check_leaks(report, args.why)
    check_docstrings(report, args.why)
    check_changelog(report, args.why)
    check_readme_sync(report, args.why)
    if not args.fast:
        check_compile(report)
        check_tests(report)

    report.render()
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
