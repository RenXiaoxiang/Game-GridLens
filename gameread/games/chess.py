"""国际象棋：8x8 格心采样，格子黑白交替所以要按奇偶分组取基准色。

Chess: 8x8 cell-center sampling. Cells alternate black and white, so the empty-cell
reference color is estimated separately per (row + col) parity.
"""

from __future__ import annotations

import numpy as np

from .. import vision
from ..adapter import GameAdapter, register
from ..schema import GameState
from .chesslike import GridBoardReader, compress_row

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


@register("chess")
class ChessAdapter(GameAdapter):
    """国际象棋。

    8×8 格心采样。格子黑白交替，所以估空格基准色时按 (行+列) 的奇偶分成两组，
    否则浅色格和深色格会被平均成中间色，棋子就分不出来了。

    Chess. 8x8 cell-center sampling; the empty-cell reference color is estimated in two
    groups by (row + col) parity, otherwise light and dark cells average into mid-grey
    and pieces cannot be told apart.
    """

    default_config = {
        "quad": None,
        "out_size": [800, 800],
        "patch_ratio": 0.9,
        "occupied_threshold": None,
        "templates": "chess",
        "template_min_score": 0.5,
        "turn": "w",
        "board_rows": 8,
        "board_cols": 8,
    }

    def __init__(self, config=None):
        """建立棋盘读取器和模板库；没有模板时只能判断「这一格有没有子」。

        Build the board reader and template bank; without templates only occupancy is
        known, not the piece type.
        """
        super().__init__(config)
        bank = vision.TemplateBank(
            self.template_dir, size=(48, 48), center_ratio=0.62, use_color=True
        )
        self.bank = bank if bank.ready else None
        self.reader = GridBoardReader(
            rows=self.config["board_rows"],
            cols=self.config["board_cols"],
            quad=self.config["quad"],
            sample="center",
            out_size=tuple(self.config["out_size"]),
            patch_ratio=float(self.config["patch_ratio"]),
            checker=True,
            occupied_threshold=self.config["occupied_threshold"],
        )

    def _side(self, patch, r, c) -> str:
        """兜底：只看格心区域的中位亮度，判断是白子还是黑子。

        Fallback: use the median brightness of the cell center to guess white or black.
        """
        gray = vision.to_gray(patch)
        h, w = gray.shape
        center = gray[int(h * 0.28) : int(h * 0.72), int(w * 0.28) : int(w * 0.72)]
        if center.size == 0:
            center = gray
        v = float(np.median(center))
        light_cell = (r + c) % 2 == 0
        if v > (200 if light_cell else 170):
            return "w?"
        if v < (120 if light_cell else 95):
            return "b?"
        return "?"

    @staticmethod
    def _map_label(label: str) -> str:
        """模板文件名 ``wK`` / ``bq`` -> FEN 的 ``K`` / ``q``（Windows 文件名不区分大小写）。

        Map template names ``wK`` / ``bq`` to FEN symbols ``K`` / ``q``; Windows file
        names are case-insensitive, hence the prefix.
        """
        if len(label) == 2 and label[0] in ("w", "b"):
            return label[1].upper() if label[0] == "w" else label[1].lower()
        return label

    def _classify(self, patch, r, c):
        if self.bank is not None:
            label, score = self.bank.match(patch)
            if score >= float(self.config["template_min_score"]):
                return self._map_label(label), score
        return self._side(patch, r, c), 0.0

    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：校正棋盘、逐格采样、识别棋子，输出棋盘和 FEN。

        Read one frame: rectify the board, sample each cell, classify pieces, and emit
        the board and FEN.
        """
        state = self._state(frame)
        if not self.config.get("quad"):
            return state.fail(
                "未标定棋盘四角：运行 python tools/calibrate.py --game chess"
            )
        try:
            reading = self.reader.read(frame, self._classify)
        except ValueError as exc:
            return state.fail(str(exc))

        state.board = reading.board
        state.turn = str(self.config.get("turn", "w"))
        state.extra["piece_count"] = reading.count()
        state.extra["templated"] = self.bank is not None
        uncertain = sum(
            1 for row in reading.board for cell in row if cell not in ".KQRBNPkqrbnp"
        )
        state.extra["uncertain_cells"] = uncertain

        if reading.count() == 0:
            state.ok = False
            state.errors.append("一个棋子都没识别到，检查 quad 是否框在棋盘格心范围上")
            return state

        # 有认不出的格子就不要 FEN：``w?`` / ``b?`` 是两字符，拼进 FEN 直接非法，
        # UciEngine 只检查斜杠数量就会把它发给引擎，得到的行为未定义。
        # Do not emit a FEN when any cell is unknown: ``w?`` / ``b?`` are two-character
        # tokens that make the FEN invalid, and UciEngine only counts slashes, so it
        # would ship it to the engine with undefined behavior.
        if uncertain:
            state.fen = None
            state.errors.append(
                f"{uncertain} 个格点没匹配上模板，未生成 FEN（建议补 templates/chess/）"
            )
        else:
            state.fen = self._to_fen(reading)

        if self.bank is None:
            state.ok = False
            state.errors.append(
                "没有可用模板，只能判断有没有棋子、认不出兵种。"
                "把 12 种棋子的截图放进 templates/chess/ 后重新识别。"
            )
        return state

    def _to_fen(self, reading) -> str:
        rows = [compress_row(reading.board[r]) for r in range(len(reading.board))]
        return "/".join(rows) + f" {self.config.get('turn', 'w')} - - 0 1"
