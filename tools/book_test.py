"""验证棋谱库。

开局共享前缀是常态（顺炮和列炮第一手都是中炮），所以一个局面可能属于多个
开局。判定标准是：识别结果必须是「能到达该局面的开局之一」，且步数正确。

Verify the opening book. Shared opening prefixes are normal (both the cannon and
the opposite-cannon openings start with the central cannon), so one position may
belong to several openings; the result must be one of them, with the right move count.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.book import (  # noqa: E402
    START_FEN,
    gomoku_book,
    parse_fen,
    xiangqi_book,
)


def walk(opening):
    """产出 (board, step, key) 序列。

    Yield (board, step, key) tuples.
    """
    board = parse_fen(START_FEN)
    for step, move in enumerate(opening["moves"]):
        r0, c0 = move["from"]
        r1, c1 = move["to"]
        board[r1][c1] = board[r0][c0]
        board[r0][c0] = "."
        key = "".join("".join(row) for row in board)
        yield board, step + 1, key


def main() -> int:
    book = xiangqi_book()
    print(f"象棋开局：{len(book.openings)} 个，分类 {list(book.categories())}")

    # 先建真值表：每个局面属于哪些开局 / first build the ground truth: which openings each position belongs to
    truth: dict[str, set[str]] = {}
    for opening in book.openings:
        for _board, step, key in walk(opening):
            truth.setdefault(key, set()).add(opening["id"])
    print(f"局面索引：{len(book._index)} 条，唯一步数表：{len(truth)} 条")

    total = ok_count = 0
    for opening in book.openings:
        for board, step, key in walk(opening):
            got = book.identify(board)
            total += 1
            ok = (
                got is not None
                and got["id"] in truth[key]
                and got["step"] == step
            )
            ok_count += ok
            if not ok:
                print(f"[FAIL] {opening['name']} 第{step}手 -> {got and got['name']}")

    print(f"象棋局面匹配：{ok_count}/{total}")

    none_ok = book.identify(parse_fen(START_FEN)) is None
    print(f"[{'PASS' if none_ok else 'FAIL'}] 初始局面不误报")

    g = gomoku_book()
    direct = g.by_type("direct")
    indirect = g.by_type("indirect")
    print(f"\n五子棋开局：{len(g.openings)} 种（直指 {len(direct)} / 斜指 {len(indirect)}）")
    print(f"战术术语：{len(g.tactics)} 条，例如「活三」= {g.tactic('活三')}")
    shape_ok = len(direct) == 13 and len(indirect) == 13 and len(g.tactics) >= 8
    print(f"[{'PASS' if shape_ok else 'FAIL'}] 五子棋数据完整性")

    # 演示一条完整描述 / show one full description
    board = parse_fen(START_FEN)
    for r0, c0, r1, c1 in [(7, 7, 7, 4), (0, 1, 2, 2), (9, 7, 7, 6), (0, 0, 0, 1)]:
        board[r1][c1] = board[r0][c0]
        board[r0][c0] = "."
    print("\n示例：" + book.describe(board))

    ok_all = ok_count == total and none_ok and shape_ok
    print(f"\n{'全部通过' if ok_all else '有失败项'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
