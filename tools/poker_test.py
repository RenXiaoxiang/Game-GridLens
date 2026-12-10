"""验证扑克牌型评估。

Verify poker hand evaluation.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.poker import describe, evaluate, suggest  # noqa: E402

CASES = [
    (["AS", "KS", "QS", "JS", "TS"], "皇家同花顺"),
    (["9S", "8S", "7S", "6S", "5S"], "同花顺"),
    (["AS", "AH", "AD", "AC", "2S"], "四条"),
    (["AS", "AH", "AD", "KS", "KH"], "葫芦"),
    (["AS", "KS", "QS", "JS", "9S"], "同花"),
    (["AS", "KH", "QD", "JC", "TS"], "顺子"),
    (["AS", "AH", "AD", "2S", "3H"], "三条"),
    (["AS", "AH", "KS", "KH", "2D"], "两对"),
    (["AS", "AH", "2S", "3H", "4D"], "对子"),
    (["AS", "KH", "2D", "3C", "4S"], "高牌"),
    (["AS", "AH"], "对子"),
    (["AS", "KH"], "高牌"),
    (["2S", "3H", "4D", "5C", "AS"], "顺子"),
]


def main() -> int:
    ok = 0
    for cards, expected in CASES:
        got = evaluate(cards)["name"]
        good = got == expected
        ok += good
        print(f"[{'PASS' if good else 'FAIL'}] {' '.join(cards):24s} -> {got}（期望 {expected}）")
    print(f"\n{ok}/{len(CASES)} 通过")
    print("示例：" + describe("AS") + "，" + suggest(["AS", "AH", "AD", "KS", "KH"]))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
