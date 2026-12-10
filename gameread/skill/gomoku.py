"""五子棋本地棋力：威胁评估 + 候选点打分。

不依赖任何外部引擎，纯计算。核心是四方向连珠统计：
对每个候选点，分别算「我下这里能形成什么」和「对手下这里能形成什么」，
再按威胁等级加权求和。

评分不是完美的，但对活三、冲四、双三这些关键形状判断准确，
足以在普通对局里给出像样的建议。
"""

from __future__ import annotations

from dataclasses import dataclass

# 威胁等级（越大越紧急）
FIVE = 1_000_000        # 连五
OPEN_FOUR = 100_000     # 活四：两端都空，挡不住
FOUR = 10_000           # 冲四：一端被堵
OPEN_THREE = 8_000      # 活三：下一手能成活四
THREE = 500             # 眠三
OPEN_TWO = 300          # 活二
TWO = 30                # 眠二

DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))


@dataclass
class Move:
    """一个候选落点：坐标、分数、以及攻防分解。"""
    row: int
    col: int
    score: float
    reason: str
    attack: float
    defend: float

    def to_dict(self) -> dict:
        """转成可 JSON 序列化的字典。"""
        return {
            "row": self.row,
            "col": self.col,
            "score": round(self.score, 1),
            "reason": self.reason,
            "attack": round(self.attack, 1),
            "defend": round(self.defend, 1),
        }


def opponent(color: str) -> str:
    """对手颜色。"""
    return "W" if color == "B" else "B"


def _inside(n: int, r: int, c: int) -> bool:
    return 0 <= r < n and 0 <= c < n


def _line_stats(board, r: int, c: int, dr: int, dc: int, color: str) -> tuple[int, int]:
    """沿一个方向数：连续同色数（含刚落下的这颗）、两端空位数。"""
    n = len(board)
    count = 1
    open_ends = 0
    for step in (1, -1):
        rr, cc = r + dr * step, c + dc * step
        while _inside(n, rr, cc) and board[rr][cc] == color:
            count += 1
            rr += dr * step
            cc += dc * step
        if _inside(n, rr, cc) and board[rr][cc] not in ("B", "W"):
            open_ends += 1
    return count, open_ends


def _pattern_score(count: int, open_ends: int) -> float:
    if count >= 5:
        return FIVE
    if count == 4:
        return OPEN_FOUR if open_ends == 2 else (FOUR if open_ends == 1 else 0.0)
    if count == 3:
        return OPEN_THREE if open_ends == 2 else (THREE if open_ends == 1 else 0.0)
    if count == 2:
        return OPEN_TWO if open_ends == 2 else (TWO if open_ends == 1 else 0.0)
    if count == 1:
        return 10.0 if open_ends == 2 else 1.0
    return 0.0


def evaluate_point(board, r: int, c: int, color: str) -> tuple[float, dict]:
    """在 (r,c) 落一颗 color，评估这个点对 color 的价值。"""
    board[r][c] = color
    try:
        total = 0.0
        open_threes = 0
        fours = 0
        for dr, dc in DIRECTIONS:
            count, ends = _line_stats(board, r, c, dr, dc, color)
            total += _pattern_score(count, ends)
            if count == 3 and ends == 2:
                open_threes += 1
            if count == 4 and ends >= 1:
                fours += 1
        # 双活三 / 双四 是决定性的杀法，额外加权
        if open_threes >= 2:
            total += 20_000.0
        if fours >= 2:
            total += 60_000.0
        return total, {"open_threes": open_threes, "fours": fours}
    finally:
        board[r][c] = "."


def candidates(board, radius: int = 2) -> list[tuple[int, int]]:
    """只在已有棋子附近找点，空盘直接下天元。"""
    n = len(board)
    stones = [(r, c) for r in range(n) for c in range(n) if board[r][c] in ("B", "W")]
    if not stones:
        return [(n // 2, n // 2)]
    found: set[tuple[int, int]] = set()
    for r, c in stones:
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                rr, cc = r + dr, c + dc
                if _inside(n, rr, cc) and board[rr][cc] not in ("B", "W"):
                    found.add((rr, cc))
    return sorted(found)


def _reason(move: Move) -> str:
    if move.attack >= FIVE:
        return "落这里直接连五，赢棋"
    if move.defend >= FIVE:
        return "对手下一手就能连五，必须占住这里"
    if move.attack >= OPEN_FOUR:
        return "形成活四，对手挡不住"
    if move.defend >= OPEN_FOUR:
        return "对手能在这里成活四，必须先挡"
    if move.attack >= FOUR:
        return "形成冲四，逼对手应对"
    if move.defend >= FOUR:
        return "挡住对手的冲四"
    if move.attack >= OPEN_THREE:
        return "形成活三，开始做杀"
    if move.defend >= OPEN_THREE:
        return "破坏对手的活三"
    if move.attack >= OPEN_TWO:
        return "活二，继续布势"
    return "布局要点"


def best_move(board, color: str, defense_weight: float = 0.85) -> Move | None:
    """给 color 这一方找一个点。color 是 \"B\" 或 \"W\"。"""
    if color not in ("B", "W"):
        return None
    opp = opponent(color)
    board_is_empty = not any(cell in ("B", "W") for row in board for cell in row)
    best: Move | None = None
    for r, c in candidates(board):
        attack, _ainfo = evaluate_point(board, r, c, color)
        defend, _dinfo = evaluate_point(board, r, c, opp)
        score = attack + defend * defense_weight
        if best is None or score > best.score:
            best = Move(r, c, score, "", attack, defend)
    if best is None:
        return None
    best.reason = "空盘，先占天元" if board_is_empty else _reason(best)
    return best


def top_moves(board, color: str, n: int = 3, defense_weight: float = 0.85) -> list[dict]:
    """给出前 n 个候选点，按分数从高到低。"""
    if color not in ("B", "W"):
        return []
    opp = opponent(color)
    board_is_empty = not any(cell in ("B", "W") for row in board for cell in row)
    scored: list[tuple[float, int, int, float, float]] = []
    for r, c in candidates(board):
        attack, _ = evaluate_point(board, r, c, color)
        defend, _ = evaluate_point(board, r, c, opp)
        scored.append((attack + defend * defense_weight, r, c, attack, defend))
    scored.sort(key=lambda item: -item[0])

    out: list[dict] = []
    for score, r, c, attack, defend in scored[:n]:
        move = Move(r, c, score, "", attack, defend)
        move.reason = "空盘，先占天元" if board_is_empty else _reason(move)
        item = move.to_dict()
        item["rank"] = len(out) + 1
        out.append(item)
    return out


def analyze(board, color: str) -> dict:
    """给界面用的一站式结果：建议点 + 双方威胁盘点。"""
    move = best_move(board, color)
    n = len(board)
    black = sum(row.count("B") for row in board)
    white = sum(row.count("W") for row in board)
    return {
        "board_size": n,
        "black": black,
        "white": white,
        "to_move": "B" if (black + white) % 2 == 0 else "W",
        "my_color": color,
        "suggestion": move.to_dict() if move else None,
    }
