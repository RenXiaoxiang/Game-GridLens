"""局面评估：把棋盘/手牌变成「胜率、目数、几步赢」这类能看懂的数字。

没有引擎时用启发式估算，误差不小，所以所有结果都带 ``estimate=True`` 标记，
界面上要区分「引擎算的」和「估的」。
"""

from __future__ import annotations

import math

from .gomoku import FIVE, FOUR, OPEN_FOUR, OPEN_THREE, opponent, top_moves

PIECE_VALUE = {
    "xiangqi": {"K": 0, "A": 2, "B": 2, "N": 4, "R": 9, "C": 4.5, "P": 1},
    "chess": {"K": 0, "Q": 9, "R": 5, "B": 3, "N": 3, "P": 1},
}


def logistic(advantage: float, scale: float) -> float:
    """把分差换成胜率（0~1）。scale 越大，同样的分差影响越小。"""
    if scale <= 0:
        return 0.5
    return 1.0 / (1.0 + math.exp(-advantage / scale))


def material_diff(board, game: str) -> float:
    """子力差，红/白方为正。"""
    values = PIECE_VALUE.get(game)
    if not values:
        return 0.0
    diff = 0.0
    for row in board:
        for cell in row:
            if cell == ".":
                continue
            upper = cell.upper()
            if upper not in values:
                continue
            diff += values[upper] if cell.isupper() else -values[upper]
    return diff


def xiangqi_win_rate(board) -> dict:
    diff = material_diff(board, "xiangqi")
    rate = logistic(diff, 4.0)
    return {
        "advantage": round(diff, 2),
        "red": round(rate, 3),
        "black": round(1 - rate, 3),
        "estimate": True,
    }


def chess_win_rate(board) -> dict:
    diff = material_diff(board, "chess")
    rate = logistic(diff, 3.0)
    return {
        "advantage": round(diff, 2),
        "white": round(rate, 3),
        "black": round(1 - rate, 3),
        "estimate": True,
    }


def _flood(board, start_r: int, start_c: int, visited: list[list[bool]]):
    """从一个空点出发，找出整片空域和它接触到的棋子颜色。"""
    n = len(board)
    stack = [(start_r, start_c)]
    visited[start_r][start_c] = True
    region: list[tuple[int, int]] = []
    border: set[str] = set()
    while stack:
        r, c = stack.pop()
        region.append((r, c))
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if not (0 <= rr < n and 0 <= cc < n):
                continue
            cell = board[rr][cc]
            if cell in ("B", "W"):
                border.add(cell)
            elif not visited[rr][cc]:
                visited[rr][cc] = True
                stack.append((rr, cc))
    return region, border


def go_territory(board, komi: float = 6.5) -> dict:
    """粗估目数：棋子数 + 被单方完全包围的空点。"""
    n = len(board)
    visited = [[False] * n for _ in range(n)]
    black_area = white_area = 0
    black_stones = white_stones = 0

    for r in range(n):
        for c in range(n):
            cell = board[r][c]
            if cell == "B":
                black_stones += 1
            elif cell == "W":
                white_stones += 1

    for r in range(n):
        for c in range(n):
            if board[r][c] in ("B", "W") or visited[r][c]:
                continue
            region, border = _flood(board, r, c, visited)
            if border == {"B"}:
                black_area += len(region)
            elif border == {"W"}:
                white_area += len(region)

    black_score = black_stones + black_area
    white_score = white_stones + white_area + komi
    diff = black_score - white_score
    rate = logistic(diff, 12.0)
    return {
        "black_score": black_score,
        "white_score": round(white_score, 1),
        "diff": round(diff, 1),
        "black": round(rate, 3),
        "white": round(1 - rate, 3),
        "komi": komi,
        "estimate": True,
    }


def gomoku_steps_to_win(board, color: str) -> dict:
    """估算最快几手能赢。只看自己的进攻威胁，不做完整搜索。"""
    moves = top_moves(board, color, 6)
    if not moves:
        return {"steps": None, "reason": "没有可下的点"}
    best = moves[0]
    attack = best["attack"]
    if attack >= FIVE:
        return {"steps": 1, "reason": "下一手直接连五", "point": [best["row"], best["col"]]}
    if attack >= OPEN_FOUR:
        return {"steps": 2, "reason": "能造活四，对手挡不住", "point": [best["row"], best["col"]]}
    if attack >= FOUR:
        return {"steps": 3, "reason": "能造冲四，先逼一手", "point": [best["row"], best["col"]]}
    if attack >= OPEN_THREE:
        return {"steps": 4, "reason": "能成活三，三手内见杀", "point": [best["row"], best["col"]]}
    return {"steps": None, "reason": "暂时没有杀棋手段"}


def gomoku_win_rate(board, color: str) -> dict:
    """用攻防分差粗略折算胜率。"""
    mine = top_moves(board, color, 1)
    theirs = top_moves(board, opponent(color), 1)
    my_score = mine[0]["score"] if mine else 0.0
    their_score = theirs[0]["score"] if theirs else 0.0
    diff = math.log1p(my_score) - math.log1p(their_score)
    rate = logistic(diff, 1.0)
    return {
        "mine": round(rate, 3),
        "theirs": round(1 - rate, 3),
        "my_threat": round(my_score, 0),
        "their_threat": round(their_score, 0),
        "estimate": True,
    }
