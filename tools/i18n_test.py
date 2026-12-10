"""临时：检查翻译的完整性（占位符是否一致、是否有漏翻）。

Temporary: check translation completeness (placeholder consistency and
missing translations).
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.i18n import LANGUAGES, STRINGS  # noqa: E402

PLACEHOLDER = re.compile(r"\{(\w+)")


def check_no_hardcoded_ui() -> list[tuple[str, bool, str]]:
    """界面文件里不应再有写死的中文文案。

    Guard against hardcoded Chinese UI strings creeping back in.

    只查「用户能看到的调用」：messagebox、状态栏 configure(text=)、_append、
    文字框 insert。棋子名、Boss 名这类内容数据不在此列——它们在常量表里，
    不是直接写进这些调用。
    """
    import ast

    cjk = re.compile(r"[\u4e00-\u9fff]")
    ui_calls = {"showerror", "showwarning", "showinfo", "askyesno", "askokcancel"}
    results: list[tuple[str, bool, str]] = []

    for rel in ("gameread/gui.py", "gameread/gui_analysis.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        bad: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "attr", None) or getattr(func, "id", None)

            is_msgbox = (
                name in ui_calls
                and isinstance(func, ast.Attribute)
                and getattr(func.value, "id", "") == "messagebox"
            )
            is_configure = name == "configure" and any(
                kw.arg == "text" for kw in node.keywords
            )
            is_append = name == "_append"
            is_insert = name == "insert"

            if not (is_msgbox or is_configure or is_append or is_insert):
                continue
            for arg in list(node.args) + [kw.value for kw in node.keywords]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                        and cjk.search(arg.value):
                    bad.append(f"{rel}:{arg.lineno} {arg.value[:40]!r}")

        results.append((f"{rel} 无写死的中文界面文案", not bad, "; ".join(bad[:4])))

    return results


def main() -> int:
    problems = 0

    print("=== 占位符不一致 ===")
    for key, entry in STRINGS.items():
        base = set(PLACEHOLDER.findall(entry.get("zh", "")))
        for lang in LANGUAGES:
            text = entry.get(lang)
            if text is None:
                print(f"  [缺] {key} / {lang}")
                problems += 1
                continue
            got = set(PLACEHOLDER.findall(text))
            if got != base:
                print(f"  [占位符] {key} / {lang}: 期望 {sorted(base)}，实际 {sorted(got)}")
                problems += 1

    print("\n=== 疑似漏翻（和中文完全一样，且含汉字）===")
    for key, entry in STRINGS.items():
        for lang in LANGUAGES:
            # 日语和中文共用汉字，「保存」「設定」这种本来就该一样，不算漏翻
            # Chinese and Japanese share kanji; 保存 / 設定 are supposed to match, so that is not a missing translation
            if lang in ("zh", "ja"):
                continue
            text = entry.get(lang, "")
            if text and text == entry.get("zh") and re.search(r"[\u4e00-\u9fff]", text):
                print(f"  {key} / {lang}: {text[:40]}")
                problems += 1

    total = len(STRINGS)
    print(f"\n共 {total} 条 × {len(LANGUAGES)} 语言，问题 {problems} 个")

    print("\n=== 界面不应有写死的中文文案 ===")
    for name, ok, detail in check_no_hardcoded_ui():
        problems += 0 if ok else 1
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))

    return 0 if problems == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
