"""中国象棋：9 列 x 10 行交叉点，红黑两方。

棋子符号沿用中国象棋 FEN：
    红方（大写） K 帅 A 仕 B 相 N 马 R 车 C 炮 P 兵
    黑方（小写） k 将 a 士 b 象 n 马 r 车 c 炮 p 卒
"""

from __future__ import annotations

import numpy as np

from .. import vision
from ..adapter import GameAdapter, register
from ..schema import GameState
from .chesslike import GridBoardReader, compress_row

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"


@register("xiangqi")
class XiangqiAdapter(GameAdapter):
    """中国象棋。

    9 列 × 10 行交叉点。和围棋不同，这里必须认出具体兵种（帅仕相马车炮兵），
    所以要走模板匹配；没有模板时只能按红/黑颜色粗分，并给出提示。
    """

    default_config = {
        # 棋盘四角（左上、右上、右下、左下），归一化到窗口宽高
        "quad": None,
        "out_size": [720, 800],
        "patch_ratio": 0.78,
        "occupied_threshold": None,
        "templates": "xiangqi",
        "template_min_score": 0.5,
        "turn": "w",
        "board_rows": 10,
        "board_cols": 9,
    }

    def __init__(self, config=None):
        super().__init__(config)
        bank = vision.TemplateBank(
            self.template_dir, size=(48, 48), center_ratio=0.62, use_color=True
        )
        self.bank = bank if bank.ready else None

        self.reader = GridBoardReader(
            rows=self.config["board_rows"],
            cols=self.config["board_cols"],
            quad=self.config["quad"],
            sample="intersection",
            out_size=tuple(self.config["out_size"]),
            patch_ratio=float(self.config["patch_ratio"]),
            checker=False,
            occupied_threshold=self.config["occupied_threshold"],
        )

    # ------------------------------------------------------------------ 识别
    def _side(self, patch: np.ndarray) -> str:
        """无模板时的兜底：按颜色分阵营。红方棋子偏红，黑方偏暗。"""
        hsv = vision.to_hsv(patch)
        h = float(hsv[..., 0].mean())
        s = float(hsv[..., 1].mean())
        v = float(hsv[..., 2].mean())
        if s > 70 and (h < 15 or h > 160):
            return "R"
        if v < 90:
            return "r"
        return "R"

    @staticmethod
    def _map_label(label: str) -> str:
        """模板文件名 -> FEN 符号。

        Windows 文件名大小写不敏感，所以模板用 ``rK`` / ``bk`` 这种前缀命名，
        读出来再转成 FEN 的 ``K`` / ``k``。
        """
        if len(label) == 2 and label[0] in ("r", "b"):
            return label[1].upper() if label[0] == "r" else label[1].lower()
        return label

    def _classify(self, patch, r, c):
        if self.bank is not None:
            label, score = self.bank.match(patch)
            if score >= float(self.config["template_min_score"]):
                return self._map_label(label), score
        return self._side(patch), 0.0

    # ------------------------------------------------------------------ 主流程
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：校正棋盘、逐点识别棋子兵种，输出棋盘、FEN 和子力统计。"""
        state = self._state(frame)
        if not self.config.get("quad"):
            return state.fail(
                "未标定棋盘四角：运行 python tools/calibrate.py --game xiangqi"
            )
        try:
            reading = self.reader.read(frame, self._classify)
        except ValueError as exc:
            return state.fail(str(exc))

        state.board = reading.board
        state.turn = str(self.config.get("turn", "w"))
        state.fen = self._to_fen(reading)
        state.extra["piece_count"] = reading.count()
        state.extra["templated"] = self.bank is not None
        uncertain = sum(
            1
            for row in reading.board
            for cell in row
            if cell not in ".KABNRCPkabnrcp"
        )
        state.extra["uncertain_cells"] = uncertain
        if reading.count() == 0:
            state.ok = False
            state.errors.append("一个棋子都没识别到，检查 quad 是否框在棋盘上")
        if uncertain:
            state.errors.append(f"{uncertain} 个格点只能按颜色猜，建议补模板")
        return state

    def _to_fen(self, reading) -> str:
        rows = [compress_row(reading.board[r]) for r in range(len(reading.board))]
        return "/".join(rows) + f" {self.config.get('turn', 'w')} - - 0 1"
