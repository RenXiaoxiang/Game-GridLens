"""验证五子棋 AI 在几种关键形状上的判断。

Verify the Gomoku AI's judgment on several key shapes.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.gomoku import best_move  # noqa: E402

N = 15


def board_with(stones):
    b = [["." for _ in range(N)] for _ in range(N)]
    for r, c, color in stones:
        b[r][c] = color
    return b


def run(name, stones, color, expect_row=None, expect_cols=None):
    b = board_with(stones)
    m = best_move(b, color)
    ok = m is not None
    if ok and expect_row is not None:
        ok = m.row == expect_row and m.col in (expect_cols or [])
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: ({m.row},{m.col}) {m.reason}" if m else f"[FAIL] {name}: 无建议")
    return ok


def main() -> int:
    results = []

    # 1. 空盘：天元 / empty board: tengen
    b = [["."] * N for _ in range(N)]
    m = best_move(b, "B")
    ok = m is not None and (m.row, m.col) == (7, 7)
    print(f"[{'PASS' if ok else 'FAIL'}] 空盘下天元: ({m.row},{m.col}) {m.reason}")
    results.append(ok)

    # 2. 自己的四连，应直接连五 / our four in a row should become five
    results.append(run(
        "我方四连", [(7, c, "B") for c in range(3, 7)], "B", 7, [2, 7]
    ))

    # 3. 对手四连，必须挡 / opponent has four — must block
    results.append(run(
        "对手四连必须挡", [(7, c, "W") for c in range(3, 7)], "B", 7, [2, 7]
    ))

    # 4. 我方活三，应做活四 / we have an open three — make an open four
    results.append(run(
        "我方活三做活四", [(7, c, "B") for c in range(4, 7)], "B", 7, [3, 7]
    ))

    # 5. 对手活三，应破坏 / opponent open three — must break it
    results.append(run(
        "破坏对手活三", [(7, c, "W") for c in range(4, 7)], "B", 7, [3, 7]
    ))

    print(f"\n{sum(results)}/{len(results)} 通过")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
