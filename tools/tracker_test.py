"""验证麻将多帧追踪：谁打了什么、谁副露、自己摸牌。

Verify mahjong multi-frame tracking: who discarded what, who melded, and self draws.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.mahjong_tracker import MahjongTracker  # noqa: E402


def main() -> int:
    t = MahjongTracker()
    results = []

    # 第 1 次：初始局面，不该产生事件 / call 1: initial position, no events expected
    ev = t.update(
        ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m"],
        {"self": [], "right": [], "top": [], "left": []},
    )
    ok1 = ev == []
    print(f"[{'PASS' if ok1 else 'FAIL'}] 初始局面无事件")
    results.append(ok1)

    # 第 2 次：自己摸牌 + 打牌 / call 2: we draw and discard
    ev = t.update(
        ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m", "9m"],
        {"self": [], "right": [], "top": [], "left": []},
    )
    ok2 = any(e["type"] == "draw" and "9m" in e["tiles"] for e in ev)
    print(f"[{'PASS' if ok2 else 'FAIL'}] 摸到 9m：{[e['text'] for e in ev]}")

    ev = t.update(
        ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m"],
        {"self": ["9m"], "right": [], "top": [], "left": []},
    )
    ok3 = any(e["type"] == "discard" and e["who"] == "self" for e in ev)
    print(f"[{'PASS' if ok3 else 'FAIL'}] 自己打出 9m：{[e['text'] for e in ev]}")
    results.append(ok2)
    results.append(ok3)

    # 第 3 次：下家打牌 / call 3: the player to our right discards
    ev = t.update(
        ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m"],
        {"self": ["9m"], "right": ["3p"], "top": [], "left": []},
    )
    ok4 = any(e["type"] == "discard" and e["who"] == "right" and "3p" in e["tiles"] for e in ev)
    print(f"[{'PASS' if ok4 else 'FAIL'}] 下家打出 3p：{[e['text'] for e in ev]}")
    results.append(ok4)

    # 第 4 次：对家副露 / call 4: an opponent melds
    ev = t.update(
        ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m"],
        {"self": ["9m"], "right": ["3p"], "top": [], "left": []},
        {"top": ["7p", "7p", "7p"]},
    )
    ok5 = any(e["type"] == "meld" and e["who"] == "top" for e in ev)
    print(f"[{'PASS' if ok5 else 'FAIL'}] 对家副露：{[e['text'] for e in ev]}")
    results.append(ok5)

    print(f"\n场况：{t.summary()}")
    print(f"最近事件：{t.recent(4)}")

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
