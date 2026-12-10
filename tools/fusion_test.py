"""验证多帧融合：投票能纠正单帧误判，并能标出不可靠的格子。

Verify multi-frame fusion: voting corrects single-frame errors and flags
unreliable cells.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.fusion import unreliable, vote_board, vote_labels  # noqa: E402


def main() -> int:
    results = []

    # 1. 三帧里两帧一致：取多数 / two of three frames agree: take the majority
    b1 = [["B", ".", "W"], [".", "W", "."]]
    b2 = [["B", ".", "."], [".", "W", "."]]
    b3 = [["B", ".", "W"], [".", "W", "."]]
    merged, conf = vote_board([b1, b2, b3])
    ok1 = merged == [["B", ".", "W"], [".", "W", "."]] and conf[0][2] == 0.667
    print(f"[{'PASS' if ok1 else 'FAIL'}] 多数投票: {merged}")
    results.append(ok1)

    # 2. 两帧有分歧：一致度 1.0 和 0.5 要能区分 / two frames disagree: confidence 1.0 and 0.5 must be distinguishable
    m2, c2 = vote_board([[["B", "W"]], [["B", "."]]])
    ok2 = m2 == [["B", "W"]] and c2[0][1] == 0.5
    print(f"[{'PASS' if ok2 else 'FAIL'}] 分歧一致度: {c2}")
    results.append(ok2)

    # 3. 标出不可靠格子 / mark unreliable cells
    bad = unreliable([[1.0, 0.5], [0.4, 1.0]], threshold=0.66)
    ok3 = bad == [(0, 1), (1, 0)]
    print(f"[{'PASS' if ok3 else 'FAIL'}] 可疑格子: {bad}")
    results.append(ok3)

    # 4. 卡牌排列投票 / vote over a row of cards
    cards, cconf = vote_labels([["AS", "KH"], ["AS", "KH"], ["AS", "QH"]])
    ok4 = cards == ["AS", "KH"] and cconf == [1.0, 0.667]
    print(f"[{'PASS' if ok4 else 'FAIL'}] 卡牌投票: {cards} {cconf}")
    results.append(ok4)

    # 5. 单帧直接返回，不做无谓计算 / a single frame returns immediately, no wasted work
    single, sconf = vote_board([b1])
    ok5 = single == b1 and sconf == [[1.0, 1.0, 1.0], [1.0, 1.0, 1.0]]
    print(f"[{'PASS' if ok5 else 'FAIL'}] 单帧直接返回")
    results.append(ok5)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
