"""中国象棋：9 列 x 10 行交叉点，红黑两方。

棋子符号沿用中国象棋 FEN：
    红方（大写） K 帅 A 仕 B 相 N 马 R 车 C 炮 P 兵
    黑方（小写） k 将 a 士 b 象 n 马 r 车 c 炮 p 卒

Chinese chess (xiangqi): 9 columns x 10 rows of intersections, red and black.

Piece symbols follow xiangqi FEN: uppercase is red (general, advisor, elephant, horse,
chariot, cannon, soldier) and lowercase is black.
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

    Chinese chess. 9 columns x 10 rows of intersections. Unlike Go, the piece type
    matters (general, advisor, elephant, horse, chariot, cannon, soldier), so templates
    are required; without them only a rough red/black split is possible, with a warning.
    """

    default_config = {
        # 棋盘四角（左上、右上、右下、左下），归一化到窗口宽高
        # Board corners (top-left, top-right, bottom-right, bottom-left), normalized
        # to the window size.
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
        """建立棋盘读取器和模板库；无模板时整盘只能标成「有子但不知是什么」。

        Build the board reader and template bank; without templates every occupied
        point is marked as a piece of unknown type.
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
            sample="intersection",
            out_size=tuple(self.config["out_size"]),
            patch_ratio=float(self.config["patch_ratio"]),
            checker=False,
            occupied_threshold=self.config["occupied_threshold"],
        )

    # ------------------------------------------------------------------ 识别 / recognition
    def _side(self, patch: np.ndarray) -> str:
        """无模板时的兜底：只能判断这一格**有没有子**，判断不了兵种。

        返回 ``"?"`` 而不是猜一个具体棋子。以前这里红方分支返回 ``"R"``、
        默认分支也返回 ``"R"``（两个分支同值，等于色相/饱和度判断完全没生效），
        而 ``R`` / ``r`` 本身是合法 FEN 符号 —— 于是「没装模板」时整盘 32 个
        棋子全被当成车，``uncertain_cells`` 恒为 0，既没有告警，还会让子力
        评估（车 = 9 分）把局面算得面目全非。

        现在统一返回 ``"?"``：``uncertain_cells`` 会如实统计，``read()`` 据此
        拒绝生成 FEN 并把 ``ok`` 置 False。

        Fallback without templates: only tells whether a cell has a piece, not which
        type.

        It returns ``"?"`` instead of guessing. The red branch used to return ``"R"``
        and the default branch also ``"R"`` (same value, so the hue/saturation test had
        no effect), and ``R`` / ``r`` are legal FEN symbols — so with no templates all
        32 pieces read as chariots, ``uncertain_cells`` stayed 0, no warning was
        raised, and the material evaluation (chariot = 9) produced a wildly wrong
        position.

        Now ``"?"`` is returned: ``uncertain_cells`` counts it honestly, and ``read()``
        refuses to build a FEN and sets ``ok`` to False.
        """
        return "?"

    @staticmethod
    def _map_label(label: str) -> str:
        """模板文件名 -> FEN 符号。

        Windows 文件名大小写不敏感，所以模板用 ``rK`` / ``bk`` 这种前缀命名，
        读出来再转成 FEN 的 ``K`` / ``k``。

        Map template file names to FEN symbols. Windows file names are
        case-insensitive, so templates use prefixes like ``rK`` / ``bk``, converted to
        the FEN symbols ``K`` / ``k`` on read.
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

    # ------------------------------------------------------------------ 主流程 / main flow
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：校正棋盘、逐点识别棋子兵种，输出棋盘、FEN 和子力统计。

        Read one frame: rectify the board, classify each point's piece type, and emit
        the board, FEN, and material stats.
        """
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
            return state

        # 有认不出的格子就不生成 FEN：带 "?" 的串不是合法 FEN，喂给引擎 / no FEN with "?"
        # 会得到未定义行为（子力评估也会把未知格当 0 分）。
        # Do not build a FEN when any cell is unknown: a "?" string is not valid FEN,
        # and feeding it to the engine gives undefined behavior (material evaluation
        # also scores unknown cells as 0).
        if uncertain:
            state.fen = None
            state.errors.append(
                f"{uncertain} 个格点无法确定兵种，未生成 FEN（建议补 templates/xiangqi/）"
            )
        else:
            state.fen = self._to_fen(reading)

        # 完全没模板时，棋盘上全是"有子但不知是什么"，这种状态交给决策层
        # 只会得到错误结论，按 schema 的约定标记为不可信。
        # With no templates at all, every point is "occupied, type unknown"; handing
        # that to the decision layer only yields wrong conclusions, so mark it
        # untrusted per the schema contract.
        if self.bank is None:
            state.ok = False
            state.errors.append(
                "没有可用模板，只能判断有没有棋子、认不出兵种。"
                "把 32 个棋子的截图放进 templates/xiangqi/ 后重新识别。"
            )
        return state

    def _to_fen(self, reading) -> str:
        rows = [compress_row(reading.board[r]) for r in range(len(reading.board))]
        return "/".join(rows) + f" {self.config.get('turn', 'w')} - - 0 1"
