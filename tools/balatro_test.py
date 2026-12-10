"""验证小丑牌 Boss 判断与出牌建议。

Verify Balatro boss detection and hand advice.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill import balatro as bj  # noqa: E402


def main() -> int:
    print(f"Boss {len(bj.bosses())} 种，小丑牌 {len(bj.jokers())} 张，策略 {len(bj.strategy())} 条")

    hand = ["AS", "AH", "AD", "KS", "KH", "2C", "3C"]

    # 无 boss / no boss
    info = bj.advise(hand, None)
    print(f"\n[无 Boss] 最佳：{info['best']['hand']} {info['best']['score']} 分")

    # 梅花削弱：2C/3C 被削弱 / club debuff: 2C/3C are weakened
    info = bj.advise(hand, "the_club")
    debuffed = info["debuffed"]
    print(f"\n[梅花削弱] 被削弱：{debuffed}")
    print(f"  最佳：{info['best']['hand']} {info['best']['score']} 分")
    ok1 = debuffed == ["2C", "3C"]

    # 人头牌削弱：A 不是人头，K/Q/J 是 / face-card debuff: A is not a face card, K/Q/J are
    info = bj.advise(hand, "the_plant")
    print(f"\n[人头削弱] 被削弱：{info['debuffed']}")
    ok2 = set(info["debuffed"]) == {"KS", "KH"}

    # 黑桃削弱：AS/KS 被削弱
    info = bj.advise(hand, "the_goad")
    print(f"\n[黑桃削弱] 被削弱：{info['debuffed']}")
    ok3 = set(info["debuffed"]) == {"AS", "KS"}

    # 全牌削弱 / all cards debuffed
    info = bj.advise(hand, "the_verdant_leaf")
    ok4 = len(info["debuffed"]) == len(hand)

    # 牌面隐藏 / cards hidden
    info = bj.advise(hand, "the_mark")
    has_warn = any("不可见" in w for w in info["warnings"])
    ok5 = has_warn

    # 只能用一次 / usable only once
    info = bj.advise(hand, "the_needle")
    ok6 = any("一次出牌" in w for w in info["warnings"])

    # 收益核对：削弱后最佳不该包含被削弱的牌 / scoring check: after the debuff the best hand must not use debuffed cards
    info = bj.advise(hand, "the_club")
    ok7 = all(
        not any(c in info["debuffed"] for c in p["cards"]) for p in info["plays"]
    )

    checks = [
        ("梅花削弱判定", ok1),
        ("人头牌削弱判定", ok2),
        ("黑桃削弱判定", ok3),
        ("全牌削弱判定", ok4),
        ("隐藏牌提示", ok5),
        ("限一手提示", ok6),
        ("建议不含削弱牌", ok7),
    ]
    print()
    for name, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")

    total = sum(ok for _n, ok in checks)
    print(f"\n{total}/{len(checks)} 通过")
    return 0 if total == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
