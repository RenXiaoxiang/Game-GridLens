"""局面评估：把棋盘/手牌变成「胜率、目数、几步赢」这类能看懂的数字。

没有引擎时用启发式估算，误差不小，所以所有结果都带 ``estimate=True`` 标记，
界面上要区分「引擎算的」和「估的」。

Position evaluation: turn a board or hand into readable numbers such as win
rate, territory and moves to win.

Without an engine these are heuristic estimates with real error, so every
result carries ``estimate=True``; the UI must tell engine numbers apart from
guesses.
"""

from __future__ import annotations

import math

from .gomoku import FIVE, FOUR, OPEN_FOUR, OPEN_THREE, opponent, top_moves

PIECE_VALUE = {
    "xiangqi": {"K": 0, "A": 2, "B": 2, "N": 4, "R": 9, "C": 4.5, "P": 1},
    "chess": {"K": 0, "Q": 9, "R": 5, "B": 3, "N": 3, "P": 1},
}


def logistic(advantage: float, scale: float) -> float:
    """把分差换成胜率（0~1）。scale 越大，同样的分差影响越小。

    Map a score gap to a win rate (0-1); a larger scale flattens the same gap.
    """
    if scale <= 0:
        return 0.5
    return 1.0 / (1.0 + math.exp(-advantage / scale))


def material_diff(board, game: str) -> float:
    """子力差，红/白方为正。

    Material balance, positive for red/white.
    """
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
    """象棋胜率：只按子力差做 logistic 折算，属于粗估。

    Xiangqi win rate: logistic on material only, a rough estimate.
    """
    diff = material_diff(board, "xiangqi")
    rate = logistic(diff, 4.0)
    return {
        "advantage": round(diff, 2),
        "red": round(rate, 3),
        "black": round(1 - rate, 3),
        "estimate": True,
    }


def chess_win_rate(board) -> dict:
    """国际象棋胜率：只按子力差做 logistic 折算，属于粗估。

    Chess win rate: logistic on material only, a rough estimate.
    """
    diff = material_diff(board, "chess")
    rate = logistic(diff, 3.0)
    return {
        "advantage": round(diff, 2),
        "white": round(rate, 3),
        "black": round(1 - rate, 3),
        "estimate": True,
    }


def _flood(board, start_r: int, start_c: int, visited: list[list[bool]]):
    """从一个空点出发，找出整片空域和它接触到的棋子颜色。

    ``border`` 里除了 ``"B"`` / ``"W"``，还可能含 ``"?"``（识别不确定的点）——
    调用方必须把带 ``"?"`` 的空域当作中立，不能算成任何一方的地方。

    From one empty point, collect the whole empty region and the colors it touches.

    Besides ``B`` / ``W``, ``border`` may hold ``?`` (uncertain points); callers
    must treat a region touching ``?`` as neutral.
    """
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
            if cell in ("B", "W", "?"):
                border.add(cell)
            elif not visited[rr][cc]:
                visited[rr][cc] = True
                stack.append((rr, cc))
    return region, border


def _count_wall(board, region: list[tuple[int, int]], color: str) -> int:
    """数这片空域周围有多少颗 ``color`` 的棋子（去重）。

    用来做「围这么大一片地，墙够不够长」的下界判断。

    Count distinct ``color`` stones touching an empty region.

    Used as a lower bound on whether the wall is long enough to enclose an area.
    """
    n = len(board)
    seen: set[tuple[int, int]] = set()
    for r, c in region:
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < n and 0 <= cc < n and board[rr][cc] == color:
                seen.add((rr, cc))
    return len(seen)


def _enclosed_enough(area: int, wall_stones: int) -> bool:
    """这片空域是否真的被围住了（启发式）。

    只判断"相邻棋子是不是同一个颜色"是不够的：空盘上放一颗黑子，整块 360 点
    空域都只和这颗黑子相邻，于是被判成黑方 360 目、胜率 100%。真正的围空需要
    一圈棋子，所以再加一条面积/围墙比的下界：围住 A 点至少要约 sqrt(A) 颗子。

    这是个刻意保守的估计（宁可少算地，也不要把整盘白送），真实死活仍然要靠
    KataGo；``go_territory`` 返回的 ``estimate`` 一直是 True。

    Whether this empty region is really enclosed (heuristic).

    Adjacency alone is not enough: one black stone on an empty board touches the
    whole 360-point area, so black would get 360 points and a 100% win rate. Real
    enclosure needs a ring of stones, so add an area/wall lower bound: enclosing
    A points takes about sqrt(A) stones.

    This is deliberately conservative (better to undercount than to hand over the
    board); real life and death still needs KataGo, and ``go_territory`` always
    returns ``estimate=True``.
    """
    if area <= 0:
        return False
    if wall_stones < 2:  # 一颗子永远围不住任何东西 / a single stone can never enclose anything
        return False
    return wall_stones >= area ** 0.5


def go_territory(board, komi: float = 6.5) -> dict:
    """粗估目数：棋子数 + 被单方完全围住的空点。

    面积计分法的粗略近似。空域要同时满足三个条件才计入某一方：

    1. 边界上只出现这一种颜色（``border == {"B"}`` / ``{"W"}``）；
    2. 边界上没有识别不确定点 ``"?"``（有就当中立）；
    3. 围墙棋子数与空域面积相称（见 :func:`_enclosed_enough`）。

    第 3 条是关键：没有它，一颗子就能"围住"整盘。真正的死活判断要靠引擎，
    这里只是给界面一个量级正确的数字。

    Rough territory: stones plus empty points fully enclosed by one side.

    A crude approximation of area scoring. An empty region counts for a side only
    when all three hold:

    1. the border holds only that color (``border == {"B"}`` / ``{"W"}``);
    2. no uncertain ``?`` point on the border (otherwise neutral);
    3. wall stones are proportional to the area (see :func:`_enclosed_enough`).

    The third one matters: without it a single stone encloses the whole board.
    Real life and death needs an engine; this only gives the UI a number of the
    right magnitude.
    """
    n = len(board)
    visited = [[False] * n for _ in range(n)]
    black_area = white_area = 0
    neutral_area = 0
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
            if board[r][c] in ("B", "W", "?") or visited[r][c]:
                continue
            region, border = _flood(board, r, c, visited)
            if border not in ({"B"}, {"W"}):
                # 同时挨着黑白、或挨着不确定点 → 中立
                # touches both colors, or an uncertain point -> neutral
                neutral_area += len(region)
                continue
            color = next(iter(border))
            wall = _count_wall(board, region, color)
            if not _enclosed_enough(len(region), wall):
                neutral_area += len(region)
                continue
            if color == "B":
                black_area += len(region)
            else:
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
    """估算最快几手能赢。只看自己的进攻威胁，不做完整搜索。

    Estimate the fewest moves to win; only own attack threats, no full search.
    """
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
    """用攻防分差粗略折算胜率。

    Rough win rate from the attack/defense score gap.
    """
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
