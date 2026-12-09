"""象棋开局识别。

不依赖完整走子历史：只对比「初始局面」和「当前局面」，如果只差红方一个子
移动了一步，就能判断出第一手是什么开局。这个方法对单帧识别很友好，
不需要追踪整盘棋。

坐标系与 UCCI 一致：列 a-i 从左到右，行 0-9 从红方底线往上。
棋盘数组 board[r][c]：r=0 是黑方底线，c=0 是最左边。
"""

from __future__ import annotations

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"

_CN_PIECE = {
    "K": "帅", "A": "仕", "B": "相", "N": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "b": "象", "n": "马", "r": "车", "c": "炮", "p": "卒",
}

# 红方常见的开局第一手（board 坐标）
FIRST_MOVES = [
    {"piece": "C", "from": [7, 7], "to": [7, 4], "name": "中炮", "ui": "炮二平五",
     "note": "最主流的开局，炮镇中路，直接威慑对方中卒"},
    {"piece": "C", "from": [7, 1], "to": [7, 4], "name": "中炮", "ui": "炮八平五",
     "note": "同中炮，只是从另一侧架炮"},
    {"piece": "P", "from": [6, 2], "to": [5, 2], "name": "仙人指路", "ui": "兵七进一",
     "note": "先挺兵试探，保留多种变化，弹性很大"},
    {"piece": "P", "from": [6, 6], "to": [5, 6], "name": "仙人指路", "ui": "兵三进一",
     "note": "同仙人指路，从另一侧挺兵"},
    {"piece": "B", "from": [9, 6], "to": [7, 4], "name": "飞相局", "ui": "相三进五",
     "note": "先稳固中路再出车，稳健型开局"},
    {"piece": "B", "from": [9, 2], "to": [7, 4], "name": "飞相局", "ui": "相七进五",
     "note": "同飞相局"},
    {"piece": "N", "from": [9, 7], "to": [7, 6], "name": "起马局", "ui": "马二进三",
     "note": "先出马占要道，灵活，便于转成各种阵型"},
    {"piece": "N", "from": [9, 1], "to": [7, 2], "name": "起马局", "ui": "马八进七",
     "note": "同起马局"},
    {"piece": "C", "from": [7, 7], "to": [7, 3], "name": "过宫炮", "ui": "炮二平六",
     "note": "炮移到六路，避开中路对攻，路子偏稳"},
    {"piece": "C", "from": [7, 1], "to": [7, 3], "name": "过宫炮", "ui": "炮八平六",
     "note": "同过宫炮"},
    {"piece": "C", "from": [7, 7], "to": [7, 5], "name": "士角炮", "ui": "炮二平四",
     "note": "炮放士角，配合出车，属于柔性开局"},
    {"piece": "C", "from": [7, 1], "to": [7, 5], "name": "士角炮", "ui": "炮八平四",
     "note": "同士角炮"},
]


def parse_fen(fen: str) -> list[list[str]]:
    board: list[list[str]] = []
    for row in fen.split()[0].split("/"):
        line: list[str] = []
        for ch in row:
            if ch.isdigit():
                line.extend(["."] * int(ch))
            else:
                line.append(ch)
        board.append(line)
    return board


def to_fen(board: list[list[str]], turn: str = "w") -> str:
    rows = []
    for row in board:
        out, run = [], 0
        for cell in row:
            if cell == ".":
                run += 1
            else:
                if run:
                    out.append(str(run))
                    run = 0
                out.append(cell)
        if run:
            out.append(str(run))
        rows.append("".join(out) or "9")
    return "/".join(rows) + f" {turn} - - 0 1"


def piece_name(symbol: str) -> str:
    return _CN_PIECE.get(symbol, symbol)


def identify_opening(board: list[list[str]]) -> dict | None:
    """只差红方一步时，判断第一手开局；否则返回 None。"""
    if not board or len(board) != 10 or any(len(row) != 9 for row in board):
        return None
    start = parse_fen(START_FEN)

    removed: list[tuple[int, int, str]] = []
    added: list[tuple[int, int, str]] = []
    for r in range(10):
        for c in range(9):
            before, after = start[r][c], board[r][c]
            if before != "." and after == ".":
                removed.append((r, c, before))
            elif before == "." and after != ".":
                added.append((r, c, after))

    if len(removed) != 1 or len(added) != 1:
        return None
    r0, c0, piece = removed[0]
    r1, c1, new_piece = added[0]
    if piece.islower() or new_piece != piece:
        return None

    for item in FIRST_MOVES:
        if (
            item["piece"] == piece
            and item["from"] == [r0, c0]
            and item["to"] == [r1, c1]
        ):
            return dict(item)
    return None


def describe(board: list[list[str]]) -> str:
    """给界面用的一句话描述。"""
    opening = identify_opening(board)
    if opening:
        return f"开局：{opening['name']}（{opening['ui']}）—— {opening['note']}"
    return ""
