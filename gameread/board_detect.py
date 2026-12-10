"""自动定位棋盘在画面里的位置。

不预设游戏，只按「棋盘类型」找：任何由横竖等距线组成的矩形网格都适用
（五子棋 15×15、围棋 19×19、象棋 9×10…）。

流程：
    1. 霍夫直线：长直线分成横/竖两组，相近坐标合并去重；
    2. **等距拟合**：开局时棋子会整排盖住线（象棋最外圈、兵卒那一行），检不到
       很正常。既然棋盘线等距，就把检到的线拟合到整数序号，再按行/列数算出
       最外圈的位置；
    3. 候选逐个「拉正 → 数线」，行列数对不上就拒绝；
    4. 霍夫全都失败时退回轮廓法（最大的四边形轮廓）。

宁可返回 None 让上层去手动标定，也不返回一个错的框——错框会让后面的棋子
识别全错，比没有更糟。

Find the board automatically inside a frame.

Game-agnostic: any rectangular grid of evenly spaced horizontal and vertical
lines works (gomoku 15x15, go 19x19, xiangqi 9x10...).

Pipeline:
    1. Hough lines: split long lines into horizontal/vertical groups and merge
       close coordinates;
    2. even-spacing fit: stones cover whole runs of lines in the opening (the
       outer rank in xiangqi, the pawn row in chess), so misses are normal.
       Since board lines are evenly spaced, fit the detected lines to integer
       indices and extrapolate the outer edge from the row/column count;
    3. warp each candidate and count its lines; reject count mismatches;
    4. fall back to contour detection (largest quadrilateral) if Hough fails.

Returning None so the caller can calibrate by hand beats returning a wrong box:
a wrong box corrupts every stone read afterwards.
"""

from __future__ import annotations

import cv2
import numpy as np

from . import vision


def order_quad(points) -> np.ndarray:
    """把四个点排成 左上、右上、右下、左下。

    Order four points as top-left, top-right, bottom-right, bottom-left.
    """
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = pts.sum(axis=1)
    diffs = pts[:, 0] - pts[:, 1]
    tl = pts[int(np.argmin(sums))]
    br = pts[int(np.argmax(sums))]
    tr = pts[int(np.argmax(diffs))]
    bl = pts[int(np.argmin(diffs))]
    return np.array([tl, tr, br, bl], dtype=np.float32)


def _merge_close(values: list[float]) -> list[float]:
    """合并挨得很近的坐标。

    一条粗线在 Canny 里会变成两条边（差 2~3 px），必须合掉，否则会被当成
    两根相邻的线。阈值按"最小正间距"放大，而不是按中位数——中位数会被这些
    成对的小差值带偏。

    Merge coordinates that sit very close together.

    One thick line becomes two Canny edges 2-3 px apart and must be merged,
    otherwise it reads as two adjacent lines. The threshold scales off the
    smallest positive gap rather than the median, which these paired small gaps
    would skew.
    """
    values = sorted(values)
    if len(values) < 2:
        return values
    diffs = np.diff(np.asarray(values, dtype=np.float64))
    positive = diffs[diffs > 0.5]
    base = float(np.min(positive)) if len(positive) else 2.0
    gap = max(2.5, base * 2.5)

    merged = [values[0]]
    for value in values[1:]:
        if value - merged[-1] > gap:
            merged.append(value)
        else:
            merged[-1] = (merged[-1] + value) / 2.0
    return merged


def _extract_lines(img: np.ndarray) -> tuple[list[float], list[float]]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 30, 100)
    min_len = int(min(img.shape[:2]) * 0.15)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=35, minLineLength=min_len, maxLineGap=12
    )
    if lines is None:
        return [], []

    segments = np.asarray(lines, dtype=np.float32).reshape(-1, 4)
    horizontals: list[float] = []
    verticals: list[float] = []
    for x1, y1, x2, y2 in segments:
        dx, dy = abs(float(x2) - float(x1)), abs(float(y2) - float(y1))
        if dy <= dx * 0.2 and dx >= min_len:
            horizontals.append((float(y1) + float(y2)) / 2.0)
        elif dx <= dy * 0.2 and dy >= min_len:
            verticals.append((float(x1) + float(x2)) / 2.0)
    return _merge_close(horizontals), _merge_close(verticals)


def _fit_bounds(values: list[float], expected: int, shift: int = 0) -> tuple[float, float] | None:
    """把检到的线拟合到 0..expected-1 的序号上，返回最外两条线的位置。

    直接用中位间距不行：棋子会盖掉某几根线，导致间距序列里混进 2 倍、3 倍的
    空档，中位数就偏了。这里枚举一个间距系数，要求"每条线映射到不同序号"，
    再按残差挑最整齐的那个。``shift`` 用来在拟合中心不确定时挪一格再试。

    Fit detected lines to indices 0..expected-1 and return the two outermost
    positions.

    The median gap alone fails: stones hide some lines, putting 2x and 3x gaps
    into the series and skewing the median. So try a range of gap factors,
    require distinct indices per line, and keep the most regular fit. ``shift``
    nudges the fit by one line when its center is uncertain.
    """
    if len(values) < 2:
        return None
    arr = np.asarray(sorted(values), dtype=np.float64)
    diffs = np.diff(arr)
    base = float(np.median(diffs))
    if base <= 1.0:
        return None

    min_points = max(3, expected // 2)
    best: tuple[float, float, np.ndarray, float] | None = None
    for ratio in np.arange(0.85, 1.40, 0.02):
        gap = base * ratio
        if gap <= 1.0:
            continue
        index = np.round((arr - arr[0]) / gap)
        if len(set(index.tolist())) < min_points:
            continue

        start0 = float(np.mean(arr - index * gap))
        residual = np.abs(arr - (start0 + index * gap))
        keep = residual <= max(2.0, gap * 0.15)  # 丢掉被棋子带偏的杂线 / drop lines pushed off by stones
        if int(keep.sum()) < min_points:
            continue

        idx = index[keep]
        pts = arr[keep]
        start = float(np.mean(pts - idx * gap))
        resid = np.abs(pts - (start + idx * gap))
        score = float(np.median(resid))
        if best is None or score < best[0]:
            best = (score, gap, idx, start)

    if best is None:
        return None
    _score, gap, index, start0 = best
    offset = round((expected - 1) / 2.0 - float(index.mean())) + shift
    start = start0 - offset * gap
    end = start + (expected - 1) * gap
    return start, end


def _profile_peaks(gray: np.ndarray, axis: int, expected: int) -> list[int]:
    """返回横线（axis=0）或竖线（axis=1）的峰值位置。

    Peak positions of horizontal (axis=0) or vertical (axis=1) lines.
    """
    if axis == 0:
        grad = np.abs(np.diff(gray, axis=0))
        profile = grad.mean(axis=1)
    else:
        grad = np.abs(np.diff(gray, axis=1))
        profile = grad.mean(axis=0)

    n = len(profile)
    if n < 8:
        return []
    k = max(3, n // 120)
    profile = np.convolve(profile, np.ones(k, np.float32) / k, mode="same")
    top = float(profile.max())
    if top <= 1e-6:
        return []

    # 跳过两端：外扩后 quad 可能超出原图，warp 会留黑边，黑边会产生假峰
    # skip both ends: the expanded quad can fall outside the frame, warping pads
    # a black border, and the black border produces fake peaks
    edge = int(n * 0.03)
    threshold = top * 0.2
    min_distance = max(2, int(n / max(1, expected) / 1.6))
    peaks: list[int] = []
    for i in range(max(1, edge), min(n - 1, n - edge)):
        if (
            profile[i] > threshold
            and profile[i] >= profile[i - 1]
            and profile[i] > profile[i + 1]
            and (not peaks or i - peaks[-1] >= min_distance)
        ):
            peaks.append(i)
    return peaks


def _peaks_exact(peaks: list[int], expected: int, size: int) -> bool:
    """最严判据：峰数几乎精确等于棋盘线数。

    Strictest test: the peak count is almost exactly the number of board lines.
    """
    if abs(len(peaks) - expected) > 1:
        return False
    if len(peaks) < 2:
        return True
    return (peaks[-1] - peaks[0]) / float(size) >= 0.65


def _peaks_plausible(peaks: list[int], expected: int, size: int) -> bool:
    """宽松判据：数量大致对、峰横跨画面，且最外圈线落在棋盘边上。

    ``_validate`` 会先把四边形外扩 6% 再拉正，所以最外圈线应该稳定落在
    6% 和 94% 附近。位置偏了说明这个四边形不是真正的棋盘外框。

    Loose test: plausible count, peaks spanning the frame, outermost lines on
    the board edge.

    ``_validate`` expands the quad by 6% before warping, so the outer lines
    should sit near 6% and 94%. Anything else means the quad is not the real
    board frame.
    """
    low = max(3, int(expected * 0.55))
    high = int(expected * 1.5) + 1
    if len(peaks) < low or len(peaks) > high:
        return False
    if len(peaks) < 2:
        return True
    first = peaks[0] / float(size)
    last = peaks[-1] / float(size)
    if abs(first - 0.06) > 0.05 or abs(last - 0.94) > 0.05:
        return False
    return (peaks[-1] - peaks[0]) / float(size) >= 0.65


def _peaks_gridlike(peaks: list[int], expected: int, size: int) -> bool:
    """中等判据：间距必须是基本间距的整数倍，总格数也要对得上。

    漏检一根线，间距会变成两倍——这个比例关系比"数目精确相等"稳得多。

    Middle test: every gap is an integer multiple of the base gap and the total
    cell count lines up.

    A missed line doubles one gap, and this ratio check is far more robust than
    an exact count.
    """
    if not _peaks_plausible(peaks, expected, size):
        return False
    gaps = np.diff(np.asarray(peaks, dtype=np.float64))
    base = float(np.median(gaps))
    if base <= 0:
        return False
    ratios = gaps / base
    rounds = np.round(ratios)
    close = np.abs(ratios - rounds) <= 0.3
    if int(close.sum()) < len(ratios) - 1:  # 最多容忍一个离群间距 / tolerate one outlier gap at most
        return False
    return abs(float(rounds.sum()) - (expected - 1)) <= 2


def _peaks_quality(peaks: list[int]) -> float:
    """峰的"等距程度"，越小越整齐。用来在多个候选里挑最像棋盘的。

    How evenly spaced the peaks are; lower is more regular. Used to rank
    candidates.
    """
    if len(peaks) < 3:
        return 1.0
    gaps = np.diff(np.asarray(peaks, dtype=np.float64))
    base = float(np.median(gaps))
    if base <= 0:
        return 1.0
    ratios = gaps / base
    rounds = np.round(ratios)
    residual = np.abs(gaps - rounds * base) / base
    return float(residual.mean())


def _validate(
    img: np.ndarray, quad, rows: int, cols: int, mode: str = "grid"
) -> tuple[bool, float, int, int]:
    """返回 (是否通过, 等距质量分, 横线数, 竖线数)。质量分越小越好。

    ``mode``: ``exact`` 峰数几乎精确，``grid`` 间距整数倍，``loose`` 只看数量。

    Returns (passed, spacing quality, horizontal lines, vertical lines); a
    lower quality score means more regular spacing.

    ``mode``: ``exact`` wants an almost exact peak count, ``grid`` wants gaps
    that are integer multiples of the base gap, ``loose`` only checks the count.
    """
    size = 480
    warped, _matrix, _margin = vision.warp_quad_expanded(img, quad, size, size, expand=0.06)
    gray = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h_peaks = _profile_peaks(gray, 0, rows)
    v_peaks = _profile_peaks(gray, 1, cols)
    judge = {"exact": _peaks_exact, "loose": _peaks_plausible}.get(mode, _peaks_gridlike)
    ok = judge(h_peaks, rows, size) and judge(v_peaks, cols, size)
    quality = _peaks_quality(h_peaks) + _peaks_quality(v_peaks)
    return ok, quality, len(h_peaks), len(v_peaks)


def validate_quad(
    img: np.ndarray, quad, rows: int, cols: int, tol: int = 2
) -> tuple[bool, int, int]:
    """判断四边形是不是棋盘：透视校正后数某个方向的等间距暗线。

    返回 ``(是否通过, 横向线数, 纵向线数)``。``tol`` 是允许的线数误差。

    Is this quad a board? Warp it and count evenly spaced dark lines along one
    direction.

    Returns ``(passed, horizontal lines, vertical lines)``. ``tol`` is the
    allowed line-count error.
    """
    ok, _diff, h_lines, v_lines = _validate(img, quad, rows, cols)
    return ok, h_lines, v_lines


def _contour_quads(img: np.ndarray, min_area_ratio: float, limit: int) -> list[np.ndarray]:
    # 先补一圈边：Canny 的边缘如果碰到画面边界，findContours 会沿边界把轮廓
    # "补"成一条贴着图像角的假边，出来的四边形会从 (0,0) 开始
    # Pad first: if a Canny edge touches the frame border, findContours closes the
    # contour along the border, and the resulting quad starts at (0,0)
    pad = 8
    padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    gray = cv2.cvtColor(padded, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    h, w = padded.shape[:2]
    total = float(h * w)
    found: list[tuple[float, np.ndarray]] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < total * min_area_ratio or area > total * 0.98:
            continue
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.01 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            quad = order_quad(approx) - float(pad)
            found.append((area, quad))
            continue
        # 实体棋盘（拍照/斜视角）的外沿经常不是干净的四点，用最小外接矩形兜底
        # A photographed solid board rarely gives four clean corners; fall back to
        # minAreaRect
        if area > total * max(min_area_ratio * 4, 0.08):
            rect = cv2.minAreaRect(contour)
            box = cv2.boxPoints(rect)
            quad = order_quad(box) - float(pad)
            found.append((area, quad))
    found.sort(key=lambda item: -item[0])
    return [quad for _area, quad in found[:limit]]


def _polygon_area(quad) -> float:
    pts = np.asarray(quad, dtype=np.float64).reshape(4, 2)
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _detect_once(
    img: np.ndarray,
    rows: int,
    cols: int,
    min_area_ratio: float,
    max_candidates: int,
) -> list[list[float]] | None:
    sh, sw = img.shape[:2]
    horizontals, verticals = _extract_lines(img)

    # ---- 霍夫候选：按拟合中心直接试，不行再上下/左右挪一格
    # ---- hough candidates: try the fitted center first, then shift by one line
    hough_quads: list[np.ndarray] = []
    for shift_h, shift_v in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, 1)):
        hb = _fit_bounds(horizontals, rows, shift_h)
        vb = _fit_bounds(verticals, cols, shift_v)
        if hb is None or vb is None:
            continue
        if hb[1] - hb[0] < 20 or vb[1] - vb[0] < 20:
            continue
        hough_quads.append(
            np.array(
                [[vb[0], hb[0]], [vb[1], hb[0]], [vb[1], hb[1]], [vb[0], hb[1]]],
                dtype=np.float32,
            )
        )

    # ---- 候选来源：霍夫拟合出来的框 + 轮廓法找出来的框
    # ---- candidates: quads from hough fits plus quads from contours
    contour_quads = _contour_quads(img, min_area_ratio, max_candidates)
    # 霍夫线和轮廓都没结果时，才动用更重的自适应阈值回退（开销明显更大）
    # only when both hough and contour come up empty, run the heavier
    # adaptive-threshold fallback (clearly more expensive)
    if not hough_quads and not contour_quads:
        contour_quads = detect_board_with_contours(
            img, rows, cols, min_area_ratio, max_candidates
        )

    def pick(quads: list[np.ndarray], mode: str) -> np.ndarray | None:
        """在候选里挑出最像棋盘的四边形：先过严格判据，再看等距质量和面积。

        Pick the most board-like quad: pass the strict test first, then compare
        spacing quality and area.
        """
        best: tuple[tuple[float, float], np.ndarray] | None = None
        tol = 2.0  # 只容忍 2px 的越界，外推多出来的一律当错误候选
        # allow 2px overflow only; anything extrapolated further is a bad candidate
        for quad in quads:
            quad = np.asarray(quad, np.float32)
            if (
                float(quad[:, 0].min()) < -tol
                or float(quad[:, 0].max()) > sw - 1 + tol
                or float(quad[:, 1].min()) < -tol
                or float(quad[:, 1].max()) > sh - 1 + tol
            ):
                continue
            quad = np.clip(quad, [0, 0], [sw - 1, sh - 1])
            if float(np.ptp(quad[:, 0])) < 20 or float(np.ptp(quad[:, 1])) < 20:
                continue
            ok, quality, _h, _v = _validate(img, quad, rows, cols, mode=mode)
            if not ok:
                continue
            area = _polygon_area(quad)
            key = (round(quality, 4), -area)  # 线越等距越好，其次面积越大越好
            # even spacing first, then larger area
            if best is None or key < best[0]:
                best = (key, quad)
        return best[1] if best is not None else None

    # 先用最严的判据（峰数精确），全部不行再放宽到"间距整数倍"
    # strictest test first (exact peak count), then relax to integer-multiple gaps
    quad = None
    for mode in ("exact", "grid"):
        quad = pick(hough_quads, mode)
        if quad is None:
            quad = pick(contour_quads, mode)
        if quad is not None:
            break
    if quad is None:
        return None

    clipped = np.clip(quad, [0, 0], [sw - 1, sh - 1])
    return [[float(x) / sw, float(y) / sh] for x, y in clipped]


#: 各棋盘类游戏的尺寸 ``(rows, cols)``，用于采样与显示。
#: 放在这里而不是 GUI 里：命令行、测试脚本和界面都要用同一份。
BOARD_SHAPES: dict[str, tuple[int, int]] = {
    "gomoku": (15, 15),
    "go": (19, 19),
    "xiangqi": (10, 9),   # 10 条横线 x 9 条竖线，交叉点 10x9
    "chess": (8, 8),
}

#: 数棋盘线时要数的线数（交叉点比格子多 1，国象按格心采样所以线数也是 9）
#: lines to count when detecting the grid (one more than cells; chess is sampled per cell, hence 9)
DETECT_SHAPES: dict[str, tuple[int, int]] = {
    "gomoku": (15, 15),
    "go": (19, 19),
    "xiangqi": (10, 9),
    "chess": (9, 9),
}

#: 自动定位的可调参数与默认值。配置里写 ``"detect": {...}`` 就能逐项覆盖，
#: 用于「棋盘太暗/太小/画面里有别的大矩形干扰」这类默认值不合适的场景。
#: Tunables for auto-detection and their defaults. Override them key by key via
#: ``"detect": {...}`` in the config, e.g. for boards that are too dark, too
#: small, or compete with another large rectangle in the frame.
DETECT_DEFAULTS: dict[str, object] = {
    #: 候选棋盘至少要占全画面的比例（越小越敢在角落里找）
    #: minimum fraction of the frame a candidate must cover; smaller values
    #: search harder, including the corners
    "min_area_ratio": 0.04,
    #: 轮廓法最多保留几个候选
    #: how many contour candidates to keep
    "max_candidates": 6,
    #: 依次尝试的放大倍率（放大后线变粗，霍夫更容易检出）
    #: zoom levels to try in order; upscaling thickens the lines so Hough
    #: detects them more easily
    "zooms": (1.0, 1.8),
}


def resolve_detect_tuning(tuning: dict | None = None, **overrides) -> dict:
    """合并默认值、配置覆盖和显式参数，顺便把类型收拾干净。

    优先级：显式参数 > ``tuning`` 字典 > 默认值。配置来自 JSON，所以
    ``zooms`` 会是 list、数字可能是 int，这里统一成计算要用 tuple/float。

    Merge defaults, config overrides and explicit arguments, and clean up the
    types along the way.

    Precedence: explicit arguments > ``tuning`` dict > defaults. The values come
    from JSON, so ``zooms`` arrives as a list and numbers may be ints; everything
    is normalized to the tuple/float the math expects.
    """
    out = dict(DETECT_DEFAULTS)
    for source in (tuning or {}, overrides):
        for key, value in source.items():
            if value is not None:
                out[key] = value

    out["min_area_ratio"] = float(out["min_area_ratio"])
    out["max_candidates"] = max(1, int(out["max_candidates"]))
    zooms = out["zooms"]
    if isinstance(zooms, (int, float)):
        zooms = [zooms]
    out["zooms"] = tuple(float(z) for z in zooms if float(z) > 0) or (1.0,)
    return out


def detect_board_quad(
    frame: np.ndarray,
    rows: int,
    cols: int,
    min_area_ratio: float | None = None,
    max_candidates: int | None = None,
    zooms: tuple[float, ...] | None = None,
    tuning: dict | None = None,
) -> list[list[float]] | None:
    """在画面里找棋盘，返回归一化四角；找不到返回 None。

    棋盘在画面里可能很小（比如窗口化游戏只占一角），线细到 Canny 都抓不稳，
    所以按 1x、1.8x 两档尺度各试一次——放大后线变粗，霍夫更容易检出。
    归一化坐标和尺度无关，放大不影响返回值。

    ``tuning`` 可以整体替换这些参数（见 :data:`DETECT_DEFAULTS`），
    配置里写 ``"detect": {"zooms": [1.0, 2.0]}`` 即可生效。

    Find the board in the frame and return its normalized corners, or None.

    The board may be small in the frame (a windowed game can use one corner
    only) and its lines too thin for Canny, so every zoom level is tried (1x and
    1.8x by default): upscaling thickens the lines and Hough finds them more
    easily. Normalized coordinates are scale-free, so zooming does not change
    the result.

    ``tuning`` replaces all of these parameters at once (see
    :data:`DETECT_DEFAULTS`); ``"detect": {"zooms": [1.0, 2.0]}`` in the config
    does the same.
    """
    params = resolve_detect_tuning(
        tuning, min_area_ratio=min_area_ratio, max_candidates=max_candidates, zooms=zooms
    )
    min_area_ratio = params["min_area_ratio"]
    max_candidates = params["max_candidates"]

    h, w = frame.shape[:2]
    base_scale = min(1.0, 1200.0 / max(h, w))
    base = (
        cv2.resize(frame, (int(w * base_scale), int(h * base_scale)), interpolation=cv2.INTER_AREA)
        if base_scale < 1.0
        else frame
    )

    for zoom in params["zooms"]:
        if zoom == 1.0:
            work = base
        else:
            if max(base.shape[:2]) * zoom > 2800:
                continue
            work = cv2.resize(
                base, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC
            )
        quad = _detect_once(work, rows, cols, min_area_ratio, max_candidates)
        if quad is not None:
            return quad
    return None


def quad_to_pixels(quad, width: int, height: int) -> np.ndarray:
    """把归一化坐标（0~1）的四边形换算成像素坐标；已经是像素则原样返回。

    Convert a normalized (0~1) quad to pixels; a quad already in pixels is
    returned as is.
    """
    q = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    if float(q.max()) <= 1.0 + 1e-6:
        q = q * np.array([width, height], dtype=np.float32)
    return q


def detect_board_with_contours(
    img: np.ndarray,
    rows: int,
    cols: int,
    min_area_ratio: float = 0.04,
    max_candidates: int = 6,
) -> list[np.ndarray]:
    """仅用轮廓法找棋盘候选（霍夫直线完全失败时的回退方案）。

    和 ``_contour_quads`` 的区别：这里先做自适应阈值 + 形态学闭运算，把细线
    连成整块，再按「拉正后数线数」筛选，能救回霍夫检不到线的低对比度棋盘。

    返回像素坐标四边形列表（已按面积从大到小排序），找不到返回空列表。
    刻意不在这里做最终决策——交给 ``_detect_once`` 的 ``pick`` 统一裁决，
    免得回退路径用一套不同的判定标准。

    Contour-only fallback for when Hough lines fail completely.

    Unlike ``_contour_quads``, this runs adaptive thresholding plus a
    morphological close to join thin lines into blobs, then filters by warping
    and counting lines, which rescues low-contrast boards.

    Returns pixel-space quads sorted by area, largest first, or an empty list.
    The final decision is deliberately left to ``_detect_once``'s ``pick`` so the
    fallback path does not use a different standard.
    """
    h, w = img.shape[:2]
    total = float(h * w)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    morph = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel, iterations=1)

    contours, _ = cv2.findContours(morph, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    size = 480
    found: list[tuple[float, float, np.ndarray]] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < total * min_area_ratio or area > total * 0.95:
            continue

        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            quad = order_quad(approx.reshape(4, 2))
        else:
            quad = order_quad(cv2.boxPoints(cv2.minAreaRect(contour)))

        quad = np.clip(quad, [0, 0], [w - 1, h - 1]).astype(np.float32)
        if float(np.ptp(quad[:, 0])) < 30 or float(np.ptp(quad[:, 1])) < 30:
            continue

        # 粗筛：拉正后线数大致对得上，才值得往后面的严格校验送
        # coarse filter: the warped line count must roughly match before the
        # quad is worth sending to the stricter check
        try:
            warped, _matrix, _margin = vision.warp_quad_expanded(
                img, quad, size, size, expand=0.06
            )
        except ValueError:
            continue
        gray_warped = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32)
        h_peaks = _profile_peaks(gray_warped, 0, rows)
        v_peaks = _profile_peaks(gray_warped, 1, cols)
        if abs(len(h_peaks) - rows) > 2 or abs(len(v_peaks) - cols) > 2:
            continue

        found.append((area, _peaks_quality(h_peaks) + _peaks_quality(v_peaks), quad))

    found.sort(key=lambda item: (-item[0], item[1]))
    return [quad for _area, _quality, quad in found[: max(1, int(max_candidates))]]
