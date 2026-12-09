"""棋盘类游戏的通用读取器。

象棋 / 国际象棋 / 围棋都走这一套：
    四边形标定 -> 透视校正 -> 按行列采样 -> 判断占用 -> 分类符号

三种棋的差异只在 ``rows/cols``、采样方式（交叉点 or 格心）、符号表，
具体放在各自模块里。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .. import vision


@dataclass
class BoardReading:
    """一次棋盘读取的完整结果。

    ``board`` 是二维符号表（"." 为空），``occupied`` 是每个格点有没有子，
    ``scores`` 是判断用的异常像素占比，``warped`` 是透视校正后的图，方便调试。
    """

    board: list[list[str]]
    occupied: list[list[bool]]
    scores: list[list[float]]
    colors: list[list[np.ndarray]] = field(default_factory=list)
    warped: np.ndarray | None = None
    matrix: np.ndarray | None = None
    confidence: list[list[float]] = field(default_factory=list)

    def count(self, symbols: str = "") -> int:
        """统计棋盘上出现了多少个字符（不传参数就数所有非空点）。"""
        n = 0
        for row in self.board:
            for cell in row:
                if cell == ".":
                    continue
                if not symbols or cell in symbols:
                    n += 1
        return n


def resolve_quad(quad, width: int, height: int) -> np.ndarray:
    """配置里的四边形：归一化（0~1）或像素都能吃。"""
    q = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    if float(q.max()) <= 1.0 + 1e-6:
        q = q * np.array([width, height], dtype=np.float32)
    return q.astype(np.float32)


class GridBoardReader:
    """棋盘类游戏的通用读取器：透视校正 → 格点采样 → 判断占用 → 分类。

    象棋、国际象棋、围棋都走这一套，差异只在行列数、采样位置（交叉点还是格心）
    和符号表。围棋/象棋用交叉点，国际象棋用格心。
    """
    def __init__(
        self,
        rows: int,
        cols: int,
        quad=None,
        sample: str = "intersection",
        out_size: tuple[int, int] = (640, 640),
        patch_ratio: float = 0.72,
        checker: bool = False,
        occupied_threshold: float | None = None,
        anomaly_threshold: float = 22.0,
        expand: float = 0.05,
        margin: float = 0.0,
    ):
        self.rows = int(rows)
        self.cols = int(cols)
        self.quad = quad
        self.sample = sample
        self.out_size = (int(out_size[0]), int(out_size[1]))
        self.patch_ratio = float(patch_ratio)
        self.checker = bool(checker)
        self.occupied_threshold = occupied_threshold
        self.anomaly_threshold = float(anomaly_threshold)
        self.expand = float(expand)
        self.margin = float(margin)

    # ------------------------------------------------------------------ 采样
    def _grid(self, margin: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
        total_margin = float(np.clip(margin + self.margin, 0.0, 0.45))
        if self.sample == "intersection":
            return vision.grid_intersections(
                self.rows, self.cols, self.out_size[0], self.out_size[1], total_margin
            )
        return vision.grid_centers(
            self.rows, self.cols, self.out_size[0], self.out_size[1], total_margin
        )

    def _sample(
        self, warped: np.ndarray, xs: np.ndarray, ys: np.ndarray
    ) -> tuple[np.ndarray, int, int]:
        pw, ph = vision.cell_size_from_grid(xs, ys, self.patch_ratio)
        patches = np.zeros((len(ys), len(xs), ph, pw, 3), dtype=np.uint8)
        for ri, y in enumerate(ys):
            for ci, x in enumerate(xs):
                patches[ri, ci] = vision.crop(
                    warped, (int(x - pw / 2), int(y - ph / 2), pw, ph)
                )
        return patches, pw, ph

    # -------------------------------------------------------------- 占用判断
    def _background(self, colors: np.ndarray, parity: int = -1) -> np.ndarray:
        if parity < 0:
            sample = colors.reshape(-1, 3)
        else:
            mask = np.zeros(colors.shape[:2], dtype=bool)
            for r in range(self.rows):
                for c in range(self.cols):
                    if (r + c) % 2 == parity:
                        mask[r, c] = True
            sample = colors[mask]
        return np.median(sample, axis=0)

    def _scores(self, colors: np.ndarray) -> np.ndarray:
        """每格平均色与"空格基准色"的 Lab 距离（仅用于面板展示）。"""
        flat = colors.reshape(-1, 1, 3).astype(np.uint8)
        lab = cv2.cvtColor(flat, cv2.COLOR_BGR2Lab).reshape(self.rows, self.cols, 3)

        scores = np.zeros((self.rows, self.cols), dtype=np.float32)
        if self.checker:
            bgs = self._bg_labs(colors)
            for r in range(self.rows):
                for c in range(self.cols):
                    scores[r, c] = float(
                        np.linalg.norm(lab[r, c] - bgs[(r + c) % 2])
                    )
        else:
            bg = self._bg_labs(colors)[0]
            scores = np.linalg.norm(lab - bg[None, None, :], axis=2).astype(np.float32)
        return scores

    def _bg_labs(self, colors: np.ndarray) -> dict[int, np.ndarray]:
        """空格基准色（Lab）。国象按格子奇偶分组，象棋/围棋只有一组。"""
        out: dict[int, np.ndarray] = {}
        parities = (0, 1) if self.checker else (-1,)
        for parity in parities:
            bgr = np.uint8([[self._background(colors, parity)]])
            out[parity] = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab)[0, 0].astype(np.float32)
        return out

    def _anomaly_ratios(self, patches: np.ndarray, colors: np.ndarray) -> np.ndarray:
        """每格里"明显偏离空格基准色"的像素占比。

        这是判断"有没有棋子"的关键：棋盘线只占几个像素，比例很低（<10%），
        棋子会占掉一大块（>35%）。只比平均色的话，细线会把空格也拉高分。
        """
        bgs = self._bg_labs(colors)
        ratios = np.zeros((self.rows, self.cols), dtype=np.float32)
        threshold = float(self.anomaly_threshold)
        for r in range(self.rows):
            for c in range(self.cols):
                bg = bgs[(r + c) % 2] if self.checker else bgs[-1]
                lab = cv2.cvtColor(patches[r, c], cv2.COLOR_BGR2Lab).astype(np.float32)
                diff = np.linalg.norm(lab - bg[None, None, :], axis=2)
                ratios[r, c] = float((diff > threshold).mean())
        return ratios

    def _occupied(self, ratios: np.ndarray) -> np.ndarray:
        """把"异常像素占比"二分成 空 / 有子。

        不用 Otsu：这里的分布是"一小簇低值 + 一大簇高值"，Otsu 会在多个等价
        阈值里挑到最小的那个，把空格也划成有子。直接找最大的间隔最稳。
        """
        if self.occupied_threshold is not None:
            return ratios > float(self.occupied_threshold)
        values = np.sort(ratios.ravel())
        if len(values) < 2:
            return np.zeros_like(ratios, dtype=bool)
        gaps = np.diff(values)
        idx = int(np.argmax(gaps))
        low, high = float(values[idx]), float(values[idx + 1])
        if high - low < 0.12:
            return np.zeros_like(ratios, dtype=bool)
        threshold = (low + high) / 2.0
        return ratios > threshold

    # ------------------------------------------------------------------- 主流程
    def read(self, frame: np.ndarray, classify=None) -> BoardReading:
        """读一帧棋盘：校正 → 采样 → 判断占用 → 分类，返回 :class:`BoardReading`。

        ``classify`` 是可选的分类回调，签名 ``(patch, row, col) -> str``；
        不传就用子类默认的符号规则。
        """
        h, w = frame.shape[:2]
        quad = resolve_quad(self.quad, w, h) if self.quad is not None else None
        if quad is None:
            raise ValueError("没有配置棋盘四边形 quad，请先运行 tools/calibrate.py")

        warped, matrix, auto_margin = vision.warp_quad_expanded(
            frame, quad, self.out_size[0], self.out_size[1], expand=self.expand
        )
        xs, ys = self._grid(auto_margin)
        patches, _pw, _ph = self._sample(warped, xs, ys)

        colors = patches.reshape(self.rows, self.cols, -1, 3).mean(axis=2)
        ratios = self._anomaly_ratios(patches, colors)
        occupied = self._occupied(ratios)

        board = [["." for _ in range(self.cols)] for _ in range(self.rows)]
        confidence = [[0.0] * self.cols for _ in range(self.rows)]
        for r in range(self.rows):
            for c in range(self.cols):
                if not occupied[r, c]:
                    continue
                if classify is not None:
                    label, conf = classify(patches[r, c], r, c)
                else:
                    label, conf = "?", 0.0
                board[r][c] = label or "?"
                confidence[r][c] = float(conf)

        return BoardReading(
            board=board,
            occupied=occupied.tolist(),
            scores=ratios.tolist(),
            warped=warped,
            matrix=matrix,
            confidence=confidence,
        )


def compress_row(row: list[str], empty: str = ".") -> str:
    """FEN 行压缩：连续空位用数字表示。"""
    out, run = [], 0
    for cell in row:
        if cell == empty:
            run += 1
        else:
            if run:
                out.append(str(run))
                run = 0
            out.append(cell)
    if run:
        out.append(str(run))
    return "".join(out) or "1"
