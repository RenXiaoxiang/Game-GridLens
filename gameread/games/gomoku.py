"""五子棋：15×15 交叉点，黑白子，复用围棋的颜色判定，再加一个五连检测。

五子棋和围棋的差别只在盘面大小和"连成五子就结束"，所以直接继承 GoAdapter，
只覆盖 board_size 和末尾的胜负判断。

Gomoku: 15x15 intersections, black and white stones, reusing Go's color
classification plus a five-in-a-row check.

It differs from Go only in board size and in ending at five in a row, so it subclasses
GoAdapter and overrides just board_size and the final winner check.
"""

from __future__ import annotations

import numpy as np

from ..adapter import register
from ..schema import GameState
from .go import GoAdapter


@register("gomoku")
class GomokuAdapter(GoAdapter):
    """五子棋。

    和围棋共用同一套「格点采样 + 颜色分类」，只是盘面小（15×15）、格子间距大，
    另外多了一步五连检测，用来判断谁赢了。

    Gomoku. Shares Go's point sampling and color classification, with a smaller board
    (15x15) and wider spacing, plus a five-in-a-row check that decides the winner.
    """

    default_config = {
        **GoAdapter.default_config,
        "board_size": 15,
        "quad": None,
        "out_size": [1024, 1024],
        "patch_ratio": 0.72,
        "expand": 0.06,
        "min_gap": 6.0,
        "black_delta": 28.0,
        "white_delta": 14.0,
    }

    def __init__(self, config=None):
        """复用围棋的颜色判定，额外做五连检测。

        Reuse Go's color classification and add the five-in-a-row check.
        """
        super().__init__(config)
        self.size_n = int(self.config["board_size"])

    # ------------------------------------------------------------------ 胜负 / winner
    def _find_five(self, board) -> list[dict]:
        """找所有连成五子以上的线段。

        Find every run of five or more stones.
        """
        n = len(board)
        directions = [(0, 1), (1, 0), (1, 1), (1, -1)]
        found = []
        for r in range(n):
            for c in range(n):
                stone = board[r][c]
                if stone not in ("B", "W"):
                    continue
                for dr, dc in directions:
                    pr, pc = r - dr, c - dc
                    if 0 <= pr < n and 0 <= pc < n and board[pr][pc] == stone:
                        continue  # 只从线段起点开始数 / count only from the start of a run
                    length = 0
                    rr, cc = r, c
                    while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == stone:
                        length += 1
                        rr += dr
                        cc += dc
                    if length >= 5:
                        found.append(
                            {
                                "color": stone,
                                "start": [r, c],
                                "end": [r + dr * (length - 1), c + dc * (length - 1)],
                                "length": length,
                            }
                        )
        return found

    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：先按围棋的方式认黑白子，再检查有没有五连。

        Read one frame: classify stones the Go way, then check for five in a row.
        """
        state = super().read(frame)
        if not state.ok or not state.board:
            return state

        lines = self._find_five(state.board)
        state.extra["five_lines"] = lines
        if lines:
            winner = "黑方" if lines[0]["color"] == "B" else "白方"
            state.extra["winner"] = winner
            state.extra["win_reason"] = f"{winner}连成 {lines[0]['length']} 子"
            state.extra["move_count"] = sum(
                1 for row in state.board for cell in row if cell in ("B", "W")
            )
        else:
            state.extra["winner"] = None
            state.extra["move_count"] = sum(
                1 for row in state.board for cell in row if cell in ("B", "W")
            )
        return state

    def _to_sgf(self, board) -> str:
        # 五子棋没有标准 SGF 局面，给一个可读的坐标串
        # Gomoku has no standard SGF position, so emit a readable coordinate string.
        cells = []
        for r in range(self.size_n):
            for c in range(self.size_n):
                if board[r][c] in ("B", "W"):
                    cells.append(f"{board[r][c]}{r},{c}")
        return " ".join(cells)
