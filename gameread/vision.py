"""视觉工具集：透视校正、格点采样、模板匹配、颜色分类。

这里刻意只放与具体游戏无关的原子操作，游戏语义放在 games/ 下面。

Vision helpers: perspective correction, grid sampling, template matching and
color classification. Only game-agnostic atoms live here; game semantics stay
under games/.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

EPS = 1e-8


# --------------------------------------------------------------------- 基础 / basics
def to_gray(img: np.ndarray) -> np.ndarray:
    """转灰度；已经是单通道就原样返回（避免多余拷贝）。

    Convert to grayscale; single-channel input is returned as-is to avoid a copy.
    """
    if img.ndim == 2:
        return img
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_hsv(img: np.ndarray) -> np.ndarray:
    """BGR 转 HSV。按颜色分阵营时比 RGB 稳。

    Convert BGR to HSV; more stable than RGB when separating sides by color.
    """
    return cv2.cvtColor(img, cv2.COLOR_BGR2HSV)


def crop(img: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """(x, y, w, h) 安全裁剪，越界用边缘像素补齐，**返回尺寸永远等于 (h, w)**。

    注意实现细节：以前是先把**整张图** copyMakeBorder 一圈再切，边缘格每次越界
    都要复制一整帧（1024×1024 时单次要几毫秒，361 个格点就是几秒）。现在只对
    真正越界的那条边做补齐，图内的情况直接返回切片视图，结果完全等价。

    Safe crop by (x, y, w, h): out-of-range pixels are replicated from the edges
    and the result is always (h, w). Only the edges that actually overflow are
    padded now; the old code copied the whole frame per overflowing cell, which
    cost seconds over 361 grid points.
    """
    x, y, w, h = [int(v) for v in box]
    w, h = max(1, w), max(1, h)
    img_h, img_w = img.shape[:2]

    sx0, sx1 = max(0, x), min(img_w, x + w)
    sy0, sy1 = max(0, y), min(img_h, y + h)

    # 整个框都在图外：按 clamp 索引取，等价于 BORDER_REPLICATE
    # whole box outside the image: clamp the indices, equivalent to BORDER_REPLICATE
    if sx0 >= sx1 or sy0 >= sy1:
        yi = np.clip(np.arange(y, y + h), 0, img_h - 1)
        xi = np.clip(np.arange(x, x + w), 0, img_w - 1)
        return img[yi][:, xi]

    out = img[sy0:sy1, sx0:sx1]

    pad_left = max(0, -x)
    pad_top = max(0, -y)
    pad_right = max(0, x + w - img_w)
    pad_bottom = max(0, y + h - img_h)
    if pad_left or pad_top or pad_right or pad_bottom:
        out = cv2.copyMakeBorder(
            out, pad_top, pad_bottom, pad_left, pad_right, cv2.BORDER_REPLICATE
        )
    return out


def resize(img: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """缩放到 ``size=(width, height)``；尺寸不变时直接返回原图。

    缩小用 ``INTER_AREA``（抗锯齿），放大用 ``INTER_LINEAR``。

    Resize to ``size=(width, height)``; the input is returned untouched when the
    size already matches. Shrinking uses ``INTER_AREA`` (antialiased), enlarging
    uses ``INTER_LINEAR``.
    """
    w, h = int(size[0]), int(size[1])
    if img.shape[1] == w and img.shape[0] == h:
        return img
    interp = cv2.INTER_AREA if img.shape[0] > h else cv2.INTER_LINEAR
    return cv2.resize(img, (w, h), interpolation=interp)


def normalize_brightness(img: np.ndarray) -> np.ndarray:
    """把亮度拉到统一范围，抵消不同游戏主题/光照差异。

    Stretch brightness to a common range to cancel theme and lighting differences.
    """
    gray = to_gray(img).astype(np.float32)
    lo, hi = np.percentile(gray, 2), np.percentile(gray, 98)
    if hi - lo < 1e-3:
        return img.copy()
    out = (img.astype(np.float32) - lo) * (255.0 / (hi - lo))
    return np.clip(out, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------- 透视校正 / perspective
def warp_quad(
    img: np.ndarray,
    quad: list[list[float]] | np.ndarray,
    out_w: int,
    out_h: int,
) -> tuple[np.ndarray, np.ndarray]:
    """把画面里的一个四边形拉成正视图。

    ``quad`` 顺序必须是 左上、右上、右下、左下。
    返回 (校正图, 3x3 变换矩阵)。

    Warp one quad in the frame to a front-on view. ``quad`` must be ordered
    top-left, top-right, bottom-right, bottom-left. Returns (warped image, 3x3
    transform).
    """
    src = np.asarray(quad, dtype=np.float32)
    if src.shape != (4, 2):
        raise ValueError("quad 必须是 4 个点，顺序 左上->右上->右下->左下")
    dst = np.float32([[0, 0], [out_w, 0], [out_w, out_h], [0, out_h]])
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(img, matrix, (int(out_w), int(out_h)))
    return warped, matrix


def apply_matrix(point: tuple[float, float], matrix: np.ndarray) -> tuple[float, float]:
    """用 3x3 透视矩阵把一个点映射过去（含齐次坐标归一化）。

    Map a point through a 3x3 perspective matrix, normalizing homogeneous coordinates.
    """
    vec = np.array([point[0], point[1], 1.0], dtype=np.float64)
    out = matrix @ vec
    out /= out[2] if abs(out[2]) > EPS else 1.0
    return float(out[0]), float(out[1])


def expand_quad(quad, expand: float) -> np.ndarray:
    """把四边形绕中心放大/缩小。用来给棋盘四周留一点背景，避免边缘格被裁掉。

    Scale the quad about its center to keep some background around the board so
    edge cells are not cut off.
    """
    q = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    center = q.mean(axis=0)
    return (center + (q - center) * (1.0 + 2.0 * expand)).astype(np.float32)


def warp_quad_expanded(
    img: np.ndarray,
    quad,
    out_w: int,
    out_h: int,
    expand: float = 0.05,
) -> tuple[np.ndarray, np.ndarray, float]:
    """外扩一点再透视校正。

    直接按棋盘四角 warp 的话，最外圈的格点会贴在校正图的边界上，采样时越界被
    复制像素污染，导致边线整排误判成"有棋子"。外扩 5% 就够了。

    返回 (校正图, 变换矩阵, margin)，``margin`` 要传给 grid_centers /
    grid_intersections，才能把采样点对回原来的棋盘坐标。

    Expand the quad a little, then warp it to a front-on view.

    Warping straight from the board corners puts the outermost grid points on
    the edge of the warped image, where out-of-range sampling replicates edge
    pixels and makes an entire border row read as "occupied". A 5% expansion is
    enough.

    Returns (warped image, transform, margin); pass ``margin`` to grid_centers /
    grid_intersections so sample points map back to board coordinates.
    """
    quad_expanded = expand_quad(quad, expand)
    warped, matrix = warp_quad(img, quad_expanded, out_w, out_h)
    margin = expand / (1.0 + 2.0 * expand)
    return warped, matrix, margin


# ------------------------------------------------------------------- 格点 / grid points
def grid_centers(
    rows: int,
    cols: int,
    out_w: int,
    out_h: int,
    margin: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """在校正图里均匀取 rows x cols 个格子的中心坐标。

    ``margin`` 是四边收缩比例（0~0.45）。棋盘图想取"交叉点"时用 0，
    想取"格子中心"时用 0。

    Sample the centers of a rows x cols grid in the warped image. ``margin`` is
    the inset ratio applied to all four sides (0~0.45).
    """
    if rows <= 0 or cols <= 0:
        raise ValueError("rows/cols 必须为正")
    lo = margin
    hi = 1.0 - margin
    xs = [(lo + (hi - lo) * (c + 0.5) / cols) * out_w for c in range(cols)]
    ys = [(lo + (hi - lo) * (r + 0.5) / rows) * out_h for r in range(rows)]
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32)


def grid_intersections(
    rows: int,
    cols: int,
    out_w: int,
    out_h: int,
    margin: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """取 rows x cols 个"交叉点"的坐标（棋盘线交点），用于围棋/象棋。

    Coordinates of the rows x cols line intersections, for go and xiangqi.
    """
    lo, hi = margin, 1.0 - margin
    xs = [(lo + (hi - lo) * c / (cols - 1)) * out_w for c in range(cols)] if cols > 1 else [out_w / 2]
    ys = [(lo + (hi - lo) * r / (rows - 1)) * out_h for r in range(rows)] if rows > 1 else [out_h / 2]
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32)


def cell_size_from_grid(xs: np.ndarray, ys: np.ndarray, scale: float = 0.8) -> tuple[int, int]:
    """按相邻格点间距估出采样块的 (宽, 高)。

    ``scale`` 是块占格子的比例（0.7~0.8 比较稳：够大能盖住棋子，又不会吃进
    隔壁格）。

    Estimate the (width, height) of the sampling patch from the spacing between
    neighbours. ``scale`` is the fraction of a cell it covers; 0.7~0.8 works
    well, big enough to cover a stone without eating the next cell.
    """
    dx = float(np.median(np.diff(xs))) if len(xs) > 1 else 32.0
    dy = float(np.median(np.diff(ys))) if len(ys) > 1 else 32.0
    return max(2, int(dx * scale)), max(2, int(dy * scale))


def sample_grid(
    img: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    scale: float = 0.8,
) -> tuple[np.ndarray, int, int]:
    """按格点坐标批量取出每格周围的小块，堆成 ``(ny, nx, ph, pw, 3)``。

    棋盘识别最内层的一步，所有棋盘类游戏都走这里。两种实现：

    - 采样点全在图内（绝大多数情况）：逐行切横带再切格，纯视图拷贝，很快；
    - 有格子越界：退回 :func:`crop` 逐个补边，保证边缘格和以前完全一致。

    返回 ``(块堆, 块宽, 块高)``。

    Collect one small patch around every grid point and stack them as
    ``(ny, nx, ph, pw, 3)``.

    This is the innermost step of board recognition and every board game goes
    through it. Two implementations:

    - all sample points inside the image (the common case): slice horizontal
      strips row by row and then cells, pure views, fast;
    - some cells out of range: fall back to :func:`crop` per cell so edge cells
      match the old behavior exactly.

    Returns ``(patches, patch width, patch height)``.
    """
    pw, ph = cell_size_from_grid(xs, ys, scale)
    lefts = np.trunc(np.asarray(xs, dtype=np.float64) - pw / 2.0).astype(np.intp)
    tops = np.trunc(np.asarray(ys, dtype=np.float64) - ph / 2.0).astype(np.intp)
    height, width = img.shape[:2]

    if (
        lefts.size
        and tops.size
        and lefts.min() >= 0
        and tops.min() >= 0
        and lefts.max() + pw <= width
        and tops.max() + ph <= height
    ):
        patches = np.empty((tops.size, lefts.size, ph, pw, 3), np.uint8)
        for ri, top in enumerate(tops):
            strip = img[top : top + ph]
            for ci, left in enumerate(lefts):
                patches[ri, ci] = strip[:, left : left + pw]
        return patches, pw, ph

    patches = np.zeros((tops.size, lefts.size, ph, pw, 3), np.uint8)
    for ri in range(tops.size):
        for ci in range(lefts.size):
            patches[ri, ci] = crop(img, (int(lefts[ci]), int(tops[ri]), pw, ph))
    return patches, pw, ph


# ----------------------------------------------------------------- 颜色特征 / color features
def mean_color(patch: np.ndarray) -> np.ndarray:
    """一块图像的平均颜色（BGR，0~255 浮点）。

    Mean color of a patch as float BGR in 0~255.
    """
    return patch.reshape(-1, patch.shape[-1]).mean(axis=0)


def _to_bgr8(value: np.ndarray) -> np.ndarray:
    """把任意数值的颜色向量收敛成 cv2 认的 BGR uint8 形状 ``(1, 1, 3)``。

    Coerce any numeric color vector into the BGR uint8 ``(1, 1, 3)`` shape that
    cv2 expects.
    """
    arr = np.asarray(value).reshape(1, 1, -1)
    return np.clip(np.rint(arr), 0, 255).astype(np.uint8)


def color_distance(a: np.ndarray, b: np.ndarray) -> float:
    """CIE Lab 空间下的距离，比 RGB 更接近人眼感知。

    坑：``cv2.cvtColor`` 对 **float32** 输入按 0~1 解释，传 0~255 的浮点值会被
    整体饱和成同一个值——之前的实现先 ``astype(float32)`` 再转 Lab，于是任何
    两组颜色算出来的距离都是 0.0（红 vs 蓝、黑 vs 白全是 0），调用方那个
    "与背景色的差" 项从来没生效过。这里统一先落到 uint8 再转。

    Distance in CIE Lab space, closer to human perception than RGB.

    Pitfall: ``cv2.cvtColor`` interprets **float32** input as 0~1, so float
    values in 0~255 saturate to a single value. The old code cast to float32
    before converting, so every pair of colors got distance 0.0 (red vs blue,
    black vs white: all 0.0) and the caller's "difference from the background"
    term never worked. Here everything is cast to uint8 first.
    """
    aa = _to_bgr8(a)
    bb = _to_bgr8(b)
    if aa.shape[-1] == 3:
        aa = cv2.cvtColor(aa, cv2.COLOR_BGR2Lab)
        bb = cv2.cvtColor(bb, cv2.COLOR_BGR2Lab)
    # uint8 相减会回绕，必须先转浮点 / uint8 subtraction wraps, so cast to float first
    return float(
        np.linalg.norm(aa.astype(np.float32).ravel() - bb.astype(np.float32).ravel())
    )


def kmeans1d(values: np.ndarray, k: int = 3, iters: int = 30) -> tuple[np.ndarray, np.ndarray]:
    """一维 KMeans，用于把亮度自动分成"黑/空/白"之类。返回 (聚类中心, 标签)。

    1-D KMeans, e.g. to split brightness into black/empty/white. Returns
    (centers, labels).
    """
    x = np.asarray(values, dtype=np.float32).ravel()
    if len(x) == 0:
        return np.zeros(0, np.float32), np.zeros(0, np.int32)
    if len(x) < k:
        order = np.argsort(x)
        centers = np.zeros(k, np.float32)
        centers[: len(x)] = x[order]
        centers[len(x):] = x[order][-1]
        labels = np.zeros(len(x), np.int32)
        for i, idx in enumerate(order):
            labels[idx] = i
        return centers, labels
    centers = np.linspace(x.min(), x.max(), k).astype(np.float32)
    labels = np.zeros(len(x), np.int32)
    for _ in range(iters):
        dist = np.abs(x[:, None] - centers[None, :])
        labels = dist.argmin(axis=1)
        new = centers.copy()
        for i in range(k):
            sel = x[labels == i]
            if len(sel):
                new[i] = sel.mean()
        if np.allclose(new, centers, atol=1e-4):
            break
        centers = new
    return centers, labels


# --------------------------------------------------------------- 模板匹配 / template matching
class TemplateBank:
    """从目录加载模板，做归一化互相关匹配。

    文件名（去掉扩展名）就是标签，例如 ``1m.png`` -> ``"1m"``。
    全部模板统一 resize 到 ``size``，匹配时只比较单窗口，速度很快。

    ``center_ratio`` 小于 1 时只比较中心那块，用来排除棋盘线、边框这类
    位置相关但和棋子/牌无关的干扰。象棋和国际象棋建议 0.6 左右。

    Load templates from a directory and match by normalized cross-correlation.
    The file stem is the label (``1m.png`` -> ``"1m"``); templates are all
    resized to ``size`` and only one window is compared, so matching is fast.

    A ``center_ratio`` below 1 compares only the central part, which filters out
    position-dependent noise such as board lines and borders. Around 0.6 suits
    xiangqi and chess.
    """

    def __init__(
        self,
        directory: str | Path | None,
        size: tuple[int, int] = (64, 64),
        center_ratio: float = 1.0,
        use_color: bool = False,
    ):
        """从目录加载模板；文件名的前半段就是标签。

        Load templates from a directory; the label is the file stem.
        """
        self.size = (int(size[0]), int(size[1]))
        self.center_ratio = float(center_ratio)
        self.use_color = bool(use_color)
        self.labels: list[str] = []
        self._matrix: np.ndarray | None = None
        self.directory = Path(directory) if directory else None
        if self.directory and self.directory.is_dir():
            self._load()

    def _prepare(self, img: np.ndarray) -> np.ndarray:
        if self.center_ratio < 1.0:
            h, w = img.shape[:2]
            ch = max(1, int(h * self.center_ratio))
            cw = max(1, int(w * self.center_ratio))
            y0, x0 = (h - ch) // 2, (w - cw) // 2
            img = img[y0 : y0 + ch, x0 : x0 + cw]
        return resize(img, self.size)

    def _input(self, img: np.ndarray) -> np.ndarray:
        return img if self.use_color else to_gray(img)

    def _load(self) -> None:
        vectors, labels = [], []
        flag = cv2.IMREAD_COLOR if self.use_color else cv2.IMREAD_GRAYSCALE
        for path in sorted(self.directory.glob("*")):  # type: ignore[union-attr]
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
                continue
            img = cv2.imread(str(path), flag)
            if img is None:
                continue
            vectors.append(self._vector(self._prepare(img)))
            labels.append(path.stem)
        self.labels = labels
        self._matrix = np.stack(vectors) if vectors else None

    def _vector(self, img: np.ndarray) -> np.ndarray:
        vec = img.astype(np.float32).ravel()
        vec -= vec.mean()
        norm = float(np.linalg.norm(vec)) + EPS
        return vec / norm

    @property
    def ready(self) -> bool:
        """模板是否已加载（没加载时 match 一律返回 unknown）。

        Whether templates are loaded; ``match`` answers ``unknown`` until then.
        """
        return self._matrix is not None and len(self.labels) > 0

    def match(self, patch: np.ndarray) -> tuple[str, float]:
        """在模板里找最像的一个，返回 (标签, 相似度)。

        Return the closest template as (label, similarity).
        """
        if not self.ready:
            return "unknown", 0.0
        vec = self._vector(self._prepare(self._input(patch)))
        scores = self._matrix @ vec  # type: ignore[operator]
        idx = int(np.argmax(scores))
        return self.labels[idx], float(scores[idx])

    def match_all(self, patch: np.ndarray) -> list[tuple[str, float]]:
        """返回按相似度降序排列的全部候选，用于调试或取前 N。

        All candidates sorted by similarity, for debugging or top-N picks.
        """
        if not self.ready:
            return []
        vec = self._vector(self._prepare(self._input(patch)))
        scores = self._matrix @ vec  # type: ignore[operator]
        return sorted(
            ((self.labels[i], float(s)) for i, s in enumerate(scores)),
            key=lambda kv: kv[1],
            reverse=True,
        )


# ------------------------------------------------------------- 几何小工具 / geometry helpers
def quadrilateral_area(quad: np.ndarray) -> float:
    """四边形面积（鞋带公式，返回绝对值）。

    Quad area via the shoelace formula, returned as an absolute value.
    """
    pts = np.asarray(quad, dtype=np.float32).reshape(-1, 2)
    return float(abs(cv2.contourArea(pts)))


def is_sane_quad(quad, min_area: float = 1000.0) -> bool:
    """四边形是否合理：正好 4 个点且面积不小于 ``min_area``。

    Whether the quad is sane: exactly 4 points and an area of at least
    ``min_area``.
    """
    pts = np.asarray(quad, dtype=np.float32).reshape(-1, 2)
    if pts.shape != (4, 2):
        return False
    return quadrilateral_area(pts) >= min_area


def find_rect_contours(
    img: np.ndarray, min_area_ratio: float = 0.0005, max_ratio: float = 0.9
) -> list[tuple[int, int, int, int]]:
    """找近似矩形的轮廓，返回 (x, y, w, h)。用于找牌、棋子、按钮。

    Find rectangle-like contours as (x, y, w, h); used for cards, pieces and
    buttons.
    """
    gray = to_gray(img)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h, w = gray.shape[:2]
    total = float(h * w)
    boxes = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < total * min_area_ratio or area > total * max_ratio:
            continue
        x, y, cw, ch = cv2.boundingRect(cnt)
        if cw < 4 or ch < 4:
            continue
        boxes.append((x, y, cw, ch))
    return boxes


def save_json(data, path: str | Path) -> None:
    """把数据写成 UTF-8 JSON（父目录自动创建）。

    Write data as UTF-8 JSON, creating parent directories as needed.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
