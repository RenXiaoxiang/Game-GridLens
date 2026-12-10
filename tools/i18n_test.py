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
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
