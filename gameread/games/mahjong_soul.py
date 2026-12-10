"""雀魂麻将：读手牌、牌河、副露、宝牌指示牌。

识别思路
--------
1. 雀魂的牌面是固定的 34 种图案（+ 赤宝牌），属于**闭集分类**，用模板匹配，
   不要用 OCR —— OCR 会把"一筒"认成"1"。
2. 手牌在底部居中排列，先用列方差找"有内容"的横向范围，再等分成 N 张。
3. 牌河是 6 列 x 3 行网格。
4. 没有模板时仍然输出结构和每张牌的指纹，方便你之后补模板。

牌面标签约定（模板文件名就是标签）::

    1m..9m  一万..九万   characters
    1p..9p  一筒..九筒   dots
    1s..9s  一索..九索   bamboo
    1z..7z  东南西北白发中   east/south/west/north/white/green/red
    0m 0p 0s  赤宝牌   red fives

Mahjong Soul: hand, river, melds, and dora indicators.

How it reads
------------
1. Tiles are a fixed set of 34 designs (+ red fives), a closed-set classification, so
   template matching is used instead of OCR — OCR reads a 1-pin as "1".
2. The hand sits centered at the bottom; column variance first finds the occupied
   horizontal span, which is then split into N tiles.
3. The river is a 6-column x 3-row grid.
4. Without templates it still outputs the structure and per-tile fingerprints, so
   templates can be added later.
"""

from __future__ import annotations

import cv2
import numpy as np

from .. import vision
from ..adapter import GameAdapter, register, region_px
from ..schema import Detection, GameState

DEFAULT_AREAS = {
    # 以下都是相对窗口的归一化坐标，换分辨率不用改；对不上就跑 calibrate
    # All coordinates are relative to the window, so resolution changes need no edit;
    # run calibrate if they do not line up.
    "hand": {"x": 0.22, "y": 0.855, "w": 0.56, "h": 0.115},
    "river": {"x": 0.30, "y": 0.44, "w": 0.40, "h": 0.20},
    "melds": {"x": 0.68, "y": 0.795, "w": 0.30, "h": 0.10},
    "dora": {"x": 0.44, "y": 0.055, "w": 0.12, "h": 0.06},
}


#: 各家牌河相对「自己的视角」要旋转多少度。 / per-player rotation
#: 侧家（左右）的牌河在画面里是竖着排的，先旋正再用同一套行列网格切，
#: 逻辑就只用写一遍。可通过 ``areas.river_left.rotate`` 之类逐块覆盖。
#: Degrees each player's river must rotate to reach a self-view orientation.
#: Side rivers run vertically on screen; rotating them upright first lets one grid
#: implementation serve all four. Override per area via ``areas.river_left.rotate``.
RIVER_ROTATE = {"self": 0, "right": -90, "top": 180, "left": 90}


@register("mahjong_soul")
class MahjongSoulAdapter(GameAdapter):
    """雀魂麻将。

    读四块：底部手牌（13/14 张）、四家牌河、右下副露、顶部宝牌指示牌。
    牌是 34 种固定图案的闭集，用模板匹配而不是 OCR（OCR 会把「一筒」认成「1」）。

    Mahjong Soul. Reads four areas: the bottom hand (13/14 tiles), all four rivers, the
    bottom-right melds, and the top dora indicators. The 34 fixed tile designs form a
    closed set, so template matching beats OCR (which reads a 1-pin as "1").
    """

    default_config = {
        "areas": DEFAULT_AREAS,
        "hand_slots": 14,
            "tight_crop": False,
        "tile_aspect": 0.63,
        "river_rows": 3,
        "river_cols": 6,
        "templates": "mahjong",
        "template_min_score": 0.52,
        "fingerprint_size": 8,
    }

    def __init__(self, config=None):
        """建模板库；``auto_slots`` 之类的历史键已移除。

        Build the template bank; legacy keys such as ``auto_slots`` are gone.
        """
        super().__init__(config)
        bank = vision.TemplateBank(self.template_dir, size=(64, 96))
        self.bank = bank if bank.ready else None

    # ------------------------------------------------------------------ 工具 / helpers
    def _fingerprint(self, patch: np.ndarray) -> list[float]:
        n = int(self.config["fingerprint_size"])
        small = vision.resize(vision.to_gray(patch), (n, n)).astype(np.float32)
        small = (small - small.mean()) / (small.std() + 1e-6)
        return [round(float(v), 3) for v in small.ravel()]

    def _identify(self, patch: np.ndarray) -> tuple[str, float]:
        if self.bank is None:
            return "?", 0.0
        label, score = self.bank.match(patch)
        if score < float(self.config["template_min_score"]):
            return "?", score
        return label, score

    @staticmethod
    def _content_span(region: np.ndarray) -> tuple[int, int]:
        """找这条区域里"真正有牌"的横向范围。

        用水平方向梯度而不是方差：牌与牌、牌与背景的交界处有强竖直边缘，
        牌面本身可能是一整块纯色，方差法会漏判。

        Find the horizontal span that actually holds tiles.

        Horizontal gradients beat variance here: tile/tile and tile/background borders
        are strong vertical edges, while a tile face may be one flat color that
        variance misses.
        """
        if region.size == 0:
            return 0, 0
        gray = vision.to_gray(region).astype(np.float32)
        if gray.shape[1] < 2:
            return 0, region.shape[1] - 1
        col_energy = np.abs(np.diff(gray, axis=1)).mean(axis=0)
        if float(col_energy.max()) < 1.0:
            return 0, region.shape[1] - 1
        threshold = max(float(col_energy.max()) * 0.3, 1.5)
        idx = np.where(col_energy > threshold)[0]
        if len(idx) < 2:
            return 0, region.shape[1] - 1
        return int(idx[0]), int(idx[-1])

    def _split_strip(
        self, region: np.ndarray, region_box, n: int
    ) -> list[tuple[np.ndarray, tuple[int, int, int, int]]]:
        """把一条手牌区域等分成 n 张，返回 (patch, 整帧坐标框)。

        默认直接用区域整宽等分——标定时把手牌框紧就行，比自动检测稳。
        如果区域里手牌两侧留白较多，打开 ``tight_crop`` 用梯度找内容范围。

        Split a hand strip into n tiles, returning (patch, full-frame box).

        By default the whole region width is divided evenly — crop the hand tightly
        during calibration and this is steadier than auto-detection. If there is much
        padding on both sides, enable ``tight_crop`` to find the content span from
        gradients.
        """
        if n <= 0:
            # 配置里 hand_slots=0 之类会让下面的 span/n 直接 ZeroDivisionError；
            # 按基类约定，配置问题不该抛异常，返回空列表让上层报「没读到牌」
            # hand_slots=0 would make span/n below raise ZeroDivisionError; per the
            # base-class contract, config problems must not raise, so return an empty
            # list and let the caller report that nothing was read.
            return []
        if self.config.get("tight_crop"):
            x0, x1 = self._content_span(region)
        else:
            x0, x1 = 0, region.shape[1] - 1
        span = x1 - x0 + 1
        if span < n:
            return []
        width = span / float(n)
        ox, oy = region_box[0], region_box[1]
        out = []
        for i in range(n):
            left = int(round(x0 + i * width))
            right = int(round(x0 + (i + 1) * width))
            patch = region[:, left:right]
            if patch.size == 0:
                continue
            out.append((patch, (ox + left, oy, right - left, region.shape[0])))
        return out

    def _tile_count(self, width: int, height: int) -> int:
        """按牌的宽高比估一块区域里有几张横排的牌（至少 1 张）。

        Estimate how many tiles in a row fit in a region from the tile aspect ratio
        (at least 1).
        """
        aspect = float(self.config.get("tile_aspect") or 0.63)
        if width <= 0 or height <= 0:
            return 1
        tile_w = height * aspect  # 竖放的牌：宽 ≈ 高 × 宽高比 / upright tile: width = height x aspect
        if tile_w <= 1:
            return 1
        return max(1, min(8, int(round(width / tile_w))))

    def _read_river(self, frame: np.ndarray, area: dict, who: str = "self") -> list[str]:
        """读一块牌河，按「从左到右、从上到下」返回牌（就是打出顺序）。

        左右两家的牌河在画面里是竖着的：把整块区域旋正之后再用同一套行列
        网格去切。以前四家共用横向 3×6 网格，侧家切出来的是残片，标签和张数
        都不可信。

        每块区域可以自带 ``rows`` / ``cols`` / ``rotate`` 覆盖默认值。

        Read one river, returning tiles left-to-right then top-to-bottom (discard order).

        The left and right rivers run vertically on screen: rotate the region upright
        first, then cut it with the same row/column grid. The old code used one
        horizontal 3x6 grid for all four players, so side rivers were cut into
        fragments with unreliable labels and counts.

        Each area may override the defaults with ``rows`` / ``cols`` / ``rotate``.
        """
        box = region_px(area, frame.shape[1], frame.shape[0])
        if not box:
            return []

        angle = area.get("rotate")
        if angle is None:
            angle = RIVER_ROTATE.get(who, 0)
        region = vision.crop(frame, box)
        try:
            angle = int(angle) % 360
        except (TypeError, ValueError):
            angle = 0
        if angle == 90:
            region = cv2.rotate(region, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif angle == 180:
            region = cv2.rotate(region, cv2.ROTATE_180)
        elif angle == 270:
            region = cv2.rotate(region, cv2.ROTATE_90_CLOCKWISE)

        rows = int(area.get("rows") or self.config["river_rows"])
        cols = int(area.get("cols") or self.config["river_cols"])
        if rows <= 0 or cols <= 0:
            return []

        cell_w = region.shape[1] / float(cols)
        cell_h = region.shape[0] / float(rows)
        tiles: list[str] = []
        for r in range(rows):
            for c in range(cols):
                cell = (
                    int(c * cell_w),
                    int(r * cell_h),
                    int(cell_w),
                    int(cell_h),
                )
                patch = vision.crop(region, cell)
                if patch.size == 0:
                    continue
                label, score = self._identify(patch)
                if label != "?" and score > 0:
                    tiles.append(label)
        return tiles

    # ------------------------------------------------------------------ 主流程 / main flow
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：手牌、四家牌河、副露、宝牌指示牌。

        Read one frame: hand, all four rivers, melds, and dora indicators.
        """
        state = self._state(frame)
        h, w = frame.shape[:2]
        areas = self.config["areas"]
        # hand 必需；river 只在「四家分区域一个都没配」时才要求总区域
        # hand is required; river is only required when none of the four per-player
        # areas is configured.
        if not areas.get("hand"):
            return state.fail("配置缺少区域: ['hand']")
        has_any_river = any(areas.get(f"river_{who}") for who in ("self", "right", "top", "left"))
        if not has_any_river and not areas.get("river"):
            return state.fail("配置缺少区域: ['river']（或分别配 river_self/right/top/left）")

        # ---- 手牌 / hand
        hand_box = region_px(areas["hand"], w, h)
        hand_region = vision.crop(frame, hand_box)
        n_hand = int(self.config["hand_slots"])
        hand_labels: list[str] = []
        for i, (patch, box) in enumerate(self._split_strip(hand_region, hand_box, n_hand)):
            label, score = self._identify(patch)
            hand_labels.append(label)
            state.add(
                Detection(
                    label=label,
                    confidence=score,
                    box=box,
                    meta={
                        "area": "hand",
                        "slot": i,
                        "fingerprint": self._fingerprint(patch),
                    },
                )
            )

        # ---- 四家牌河（按打出顺序） / four rivers, in discard order
        rivers: dict[str, list[str]] = {}
        for who in ("self", "right", "top", "left"):
            area = areas.get(f"river_{who}")
            if area:
                rivers[who] = self._read_river(frame, area, who)
        if not rivers and areas.get("river"):
            rivers["self"] = self._read_river(frame, areas["river"], "self")

        # ---- 副露：用轮廓找牌，按 x 排序 / melds: find tiles by contour, sort by x
        melds: list[str] = []
        melds_box = region_px(areas.get("melds"), w, h)
        if melds_box:
            melds_region = vision.crop(frame, melds_box)
            rects = vision.find_rect_contours(melds_region, 0.002, 0.5)
            rects.sort(key=lambda b: b[0])
            for (x, y, bw, bh) in rects:
                patch = vision.crop(melds_region, (x, y, bw, bh))
                label, score = self._identify(patch)
                melds.append(label)
                state.add(
                    Detection(
                        label=label,
                        confidence=score,
                        box=(melds_box[0] + x, melds_box[1] + y, bw, bh),
                        meta={"area": "melds"},
                    )
                )

        # ---- 宝牌指示牌 / dora indicators
        dora: list[str] = []
        dora_box = region_px(areas.get("dora"), w, h)
        if dora_box:
            # 宝牌指示区一般有 1~5 张牌，以前把整块当一张牌去匹配，几乎必错。
            # 用一张牌的宽高比估出张数，再等分逐张识别。
            # The dora area usually holds 1-5 tiles; the old code matched the whole
            # block as one tile, which almost always failed. Estimate the count from one
            # tile's aspect ratio, then split and identify each tile.
            count = self._tile_count(dora_box[2], dora_box[3])
            dora_region = vision.crop(frame, dora_box)
            for i, (patch, box) in enumerate(
                self._split_strip(dora_region, dora_box, count)
            ):
                label, score = self._identify(patch)
                if label == "?" or score <= 0:
                    continue
                dora.append(label)
                state.add(
                    Detection(
                        label=label,
                        confidence=score,
                        box=box,
                        meta={"area": "dora", "slot": i},
                    )
                )

        state.extra.update(
            {
                "hand": hand_labels,
                "hand_count": len(hand_labels),
                "river": rivers.get("self", []),
                "rivers": rivers,
                "melds": melds,
                "dora": dora,
                "templated": self.bank is not None,
                "estimated_slots": self._estimate_slots(hand_region),
            }
        )

        if not hand_labels:
            state.ok = False
            state.errors.append("手牌区域没切出任何一张牌，检查 areas.hand")
        if "?" in hand_labels:
            state.errors.append(
                f"有 {hand_labels.count('?')} 张手牌没匹配上模板（模板目录: {self.template_dir}）"
            )
        return state

    def _estimate_slots(self, region: np.ndarray) -> int | None:
        """按区域整宽和牌宽高比反推手牌张数，用来核对 hand_slots 配置。

        Infer the hand size from the region width and tile aspect ratio, to cross-check
        the hand_slots config.
        """
        if region.size == 0:
            return None
        span = region.shape[1]
        height = region.shape[0]
        ratio = float(self.config.get("tile_aspect", 0.63))
        if height <= 0 or ratio <= 0:
            return None
        return int(round(span / (height * ratio)))
