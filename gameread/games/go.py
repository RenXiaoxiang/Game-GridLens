"""围棋：纯颜色判断，不需要任何模板。

思路和象棋一样，只是采样点在棋盘线交点上：

1. 所有交点 patch 平均色的中位数当作"棋盘底色"（空点通常最多）。
2. 每点算与底色的 Lab 距离，用最大间隔二分出 空 / 有子。
3. 有子的点按亮度 V 分黑白：比底色暗的是黑子，亮的是白子。

不用 KMeans：棋子的开场/残局数量差异很大，聚类中心容易漂移，把白子和
棋盘底色合并到一簇里。

Go: pure color classification, no templates needed. The approach mirrors the other
board games, but samples sit on line intersections:

1. the median of all intersection mean colors is the board background (usually the
   most common tone, since empty points dominate);
2. each point's Lab distance to the background is split into empty / occupied at the
   widest gap;
3. occupied points are split by brightness V: darker than the background is black,
   brighter is white.

KMeans is not used: stone counts vary hugely between opening and endgame, so cluster
centers drift and white stones merge with the board background.
"""

from __future__ import annotations

import cv2
import numpy as np

from .. import vision
from ..adapter import GameAdapter, register
from ..schema import GameState
from .chesslike import resolve_quad

SGF_LETTERS = "abcdefghijklmnopqrstuvwxyz"


@register("go")
class GoAdapter(GameAdapter):
    """围棋。

    19×19（可配 9/13）交叉点，只判断每个点是黑、白还是空，不需要模板。
    做法是取所有格点颜色的中位数当棋盘底色，再按 Lab 距离和亮度分黑白。

    Go. 19x19 (9/13 configurable) intersections; each point is classified black, white,
    or empty without templates. The median of all point colors is the background, and
    Lab distance plus brightness separate black from white.
    """

    default_config = {
        "quad": None,
        "board_size": 19,
        "out_size": [1024, 1024],
        "patch_ratio": 0.78,
        "expand": 0.05,
        "templates": "go",
        "min_gap": 8.0,
        "empty_margin": 0.0,
        "black_delta": 30.0,
        "white_delta": 15.0,
        "allow_empty_board": True,
    }

    def __init__(self, config=None):
        """记录棋盘边长（9/13/19）。

        Record the board size (9/13/19).
        """
        super().__init__(config)
        self.size_n = int(self.config["board_size"])

    # ---------------------------------------------------------------- 采样 / sampling
    def _patches(self, frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        quad = resolve_quad(self.config["quad"], *frame.shape[1::-1])
        warped, _matrix, margin = vision.warp_quad_expanded(
            frame,
            quad,
            self.config["out_size"][0],
            self.config["out_size"][1],
            expand=float(self.config["expand"]),
        )
        xs, ys = vision.grid_intersections(
            self.size_n, self.size_n, *self.config["out_size"], margin
        )
        patches, _pw, _ph = vision.sample_grid(
            warped, xs, ys, float(self.config["patch_ratio"])
        )
        return warped, patches

    # ---------------------------------------------------------------- 分类 / classification
    def _classify(self, patches: np.ndarray):
        n = self.size_n
        colors = patches.reshape(n, n, -1, 3).mean(axis=2)
        background = np.median(colors.reshape(-1, 3), axis=0)
        background_lab = cv2.cvtColor(
            np.uint8([[background]]), cv2.COLOR_BGR2Lab
        )[0, 0].astype(np.float32)

        lab = cv2.cvtColor(
            colors.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2Lab
        ).reshape(n, n, 3).astype(np.float32)
        dist = np.linalg.norm(lab - background_lab[None, None, :], axis=2)

        values = np.sort(dist.ravel())
        gaps = np.diff(values)
        if len(gaps) == 0:
            low = high = 0.0
        else:
            idx = int(np.argmax(gaps))
            low, high = float(values[idx]), float(values[idx + 1])
        if high - low >= float(self.config["min_gap"]):
            threshold = (low + high) / 2.0
        else:
            threshold = float("inf")  # 分不开，就当全空 / cannot split, treat all as empty

        # 只看每格中心区域：棋子在中心，棋盘线只擦过边缘。
        # 原来逐格算 median(max(通道))，整盘 19×19 要 361 次小数组运算；
        # 这里一次性切片再沿 (块高, 块宽) 归约，数学上完全等价。
        # Only the center of each cell is used: stones sit in the middle and board
        # lines only clip the edges. The old code took median(max(channel)) per cell,
        # 361 small-array operations on a 19x19 board; slicing once and reducing over
        # (block height, block width) is mathematically equivalent.
        n = self.size_n
        ph, pw = patches.shape[2], patches.shape[3]
        ch, cw = max(1, int(ph * 0.6)), max(1, int(pw * 0.6))
        y0, x0 = (ph - ch) // 2, (pw - cw) // 2
        core = patches[:, :, y0 : y0 + ch, x0 : x0 + cw, :]
        center_v = np.median(core.max(axis=-1), axis=(2, 3)).astype(np.float32)

        background_v = float(np.max(background))
        black_cut = background_v - float(self.config["black_delta"])
        white_cut = min(background_v + float(self.config["white_delta"]), 250.0)

        board = [["." for _ in range(n)] for _ in range(n)]
        confidence = [[0.0] * n for _ in range(n)]

        is_black = center_v < black_cut
        is_white = center_v > white_cut
        is_unknown = (~is_black) & (~is_white) & (
            dist > float(self.config["min_gap"]) * 3
        )

        # 置信度沿用原来的线性折算；除零靠 max(1.0, ...) 兜住
        # Confidence keeps the old linear scaling; max(1.0, ...) guards the division.
        black_conf = np.clip(
            (black_cut - center_v) / np.maximum(1.0, black_cut), 0.0, 1.0
        )
        white_conf = np.clip(
            (center_v - white_cut) / np.maximum(1.0, 255.0 - white_cut), 0.0, 1.0
        )

        for r in range(n):
            for c in range(n):
                if is_black[r, c]:
                    board[r][c] = "B"
                    confidence[r][c] = float(black_conf[r, c])
                elif is_white[r, c]:
                    board[r][c] = "W"
                    confidence[r][c] = float(white_conf[r, c])
                elif is_unknown[r, c]:
                    # 明显不是底色，但又不够黑也不够白
                    # Clearly not background, yet neither black nor white.
                    board[r][c] = "?"
        unknown = int(is_unknown.sum())

        stats = {
            "background_bgr": [int(x) for x in background],
            "background_v": background_v,
            "distance_threshold": None if threshold == float("inf") else float(threshold),
            "black_cut": float(black_cut),
            "white_cut": float(white_cut),
            "unknown_points": unknown,
        }
        occupied = sum(1 for row in board for cell in row if cell in ("B", "W"))
        stats["occupied_ratio"] = occupied / float(n * n)
        if stats["occupied_ratio"] > 0.85:
            # 背景色是用"所有格点的中位数"估的，棋盘快满时中位数会变成棋子色
            # The background is the median of all points; on a nearly full board the
            # median turns into stone color.
            stats["dense_board"] = True
        return board, confidence, stats

    # ---------------------------------------------------------------- 主流程 / main flow
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：采样所有交叉点，按颜色分黑白，输出棋盘和 SGF 点位。

        Read one frame: sample every intersection, classify colors, and emit the board
        and SGF points.
        """
        state = self._state(frame)
        if not self.config.get("quad"):
            return state.fail(
                f"未标定棋盘四角：运行 python tools/calibrate.py --game {self.name}"
            )
        try:
            _warped, patches = self._patches(frame)
        except ValueError as exc:
            return state.fail(str(exc))

        board, confidence, stats = self._classify(patches)
        blacks = sum(row.count("B") for row in board)
        whites = sum(row.count("W") for row in board)

        state.board = board
        state.fen = self._to_sgf(board)
        state.extra.update(stats)
        state.extra.update(
            {
                "board_size": self.size_n,
                "black_stones": blacks,
                "white_stones": whites,
                "mean_confidence": float(np.mean(confidence)) if confidence else 0.0,
            }
        )
        if blacks + whites == 0:
            # 空盘（开局）是合法局面，不算识别失败，但要标出来方便排查
            # An empty board (opening) is legal, not a failure, but flag it for debugging.
            state.extra["empty_board"] = True
            if not self.config.get("allow_empty_board", True):
                state.ok = False
                state.errors.append(
                    f"{self.name}：没有识别到任何棋子，检查 quad 是否贴合棋盘外沿"
                )
        if stats["unknown_points"]:
            state.errors.append(f"{stats['unknown_points']} 个点分不清黑白")
        if stats.get("dense_board"):
            state.errors.append("棋盘接近满盘，背景色估计可能失真，黑白结果建议人工核对")
        return state

    def _to_sgf(self, board) -> str:
        ab, aw = [], []
        for r in range(self.size_n):
            for c in range(self.size_n):
                cell = board[r][c]
                if cell == "B":
                    ab.append(f"{SGF_LETTERS[c]}{SGF_LETTERS[r]}")
                elif cell == "W":
                    aw.append(f"{SGF_LETTERS[c]}{SGF_LETTERS[r]}")
        parts = [f"(;GM[1]FF[4]CA[UTF-8]SZ[{self.size_n}]"]
        if ab:
            parts.append("AB" + "".join(f"[{p}]" for p in ab))
        if aw:
            parts.append("AW" + "".join(f"[{p}]" for p in aw))
        parts.append(")")
        return "".join(parts)
