"""验证象棋开局识别。

策略：从初始局面走一步，把走法喂给识别器，看能不能认出来。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.xiangqi_book import (  # noqa: E402
    FIRST_MOVES,
    START_FEN,
    identify_opening,
    parse_fen,
)


def apply(board, src, dst):
    b = [row[:] for row in board]
    b[dst[0]][dst[1]] = b[src[0]][src[1]]
    b[src[0]][src[1]] = "."
    return b


def main() -> int:
    start = parse_fen(START_FEN)
    ok_count = 0
    for item in FIRST_MOVES:
        moved = apply(start, tuple(item["from"]), tuple(item["to"]))
        got = identify_opening(moved)
        ok = got is not None and got["name"] == item["name"]
        ok_count += ok
        print(f"[{'PASS' if ok else 'FAIL'}] {item['ui']:8s} -> {(got or {}).get('name', 'None')}")

    # 未动过：应返回 None
    none_ok = identify_opening(start) is None
    # 走了两步：应返回 None
    two = apply(start, (7, 7), (7, 4))
    two = apply(two, (0, 1), (2, 2))
    two_ok = identify_opening(two) is None
    print(f"[{'PASS' if none_ok else 'FAIL'}] 初始局面不误报")
    print(f"[{'PASS' if two_ok else 'FAIL'}] 走了两步不误报")

    total = ok_count + none_ok + two_ok
    print(f"\n{total}/{len(FIRST_MOVES) + 2} 通过")
    return 0 if total == len(FIRST_MOVES) + 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
