"""雀魂麻将：读手牌、牌河、副露、宝牌指示牌。

识别思路
--------
1. 雀魂的牌面是固定的 34 种图案（+ 赤宝牌），属于**闭集分类**，用模板匹配，
   不要用 OCR —— OCR 会把"一筒"认成"1"。
2. 手牌在底部居中排列，先用列方差找"有内容"的横向范围，再等分成 N 张。
3. 牌河是 6 列 x 3 行网格。
4. 没有模板时仍然输出结构和每张牌的指纹，方便你之后补模板。

牌面标签约定（模板文件名就是标签）::

    1m..9m  一万..九万
    1p..9p  一筒..九筒
    1s..9s  一索..九索
    1z..7z  东南西北白发中
    0m 0p 0s  赤宝牌
"""

from __future__ import annotations

import numpy as np

from .. import vision
from ..adapter import GameAdapter, register, region_px
from ..schema import Detection, GameState

DEFAULT_AREAS = {
    # 以下都是相对窗口的归一化坐标，换分辨率不用改；对不上就跑 calibrate
    "hand": {"x": 0.22, "y": 0.855, "w": 0.56, "h": 0.115},
    "river": {"x": 0.30, "y": 0.44, "w": 0.40, "h": 0.20},
    "melds": {"x": 0.68, "y": 0.795, "w": 0.30, "h": 0.10},
    "dora": {"x": 0.44, "y": 0.055, "w": 0.12, "h": 0.06},
}


@register("mahjong_soul")
class MahjongSoulAdapter(GameAdapter):
    """雀魂麻将。

    读四块：底部手牌（13/14 张）、四家牌河、右下副露、顶部宝牌指示牌。
    牌是 34 种固定图案的闭集，用模板匹配而不是 OCR（OCR 会把「一筒」认成「1」）。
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
        super().__init__(config)
        bank = vision.TemplateBank(self.template_dir, size=(64, 96))
        self.bank = bank if bank.ready else None

    # ------------------------------------------------------------------ 工具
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
        """
        if n <= 0:
            # 配置里 hand_slots=0 之类会让下面的 span/n 直接 ZeroDivisionError；
            # 按基类约定，配置问题不该抛异常，返回空列表让上层报「没读到牌」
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

    def _read_river(self, frame: np.ndarray, area: dict) -> list[str]:
        """读一块牌河，按「从左到右、从上到下」返回牌（就是打出顺序）。"""
        box = region_px(area, frame.shape[1], frame.shape[0])
        if not box:
            return []
        rows = int(self.config["river_rows"])
        cols = int(self.config["river_cols"])
        cell_w = box[2] / float(cols)
        cell_h = box[3] / float(rows)
        tiles: list[str] = []
        for r in range(rows):
            for c in range(cols):
                cell = (
                    int(box[0] + c * cell_w),
                    int(box[1] + r * cell_h),
                    int(cell_w),
                    int(cell_h),
                )
                label, score = self._identify(vision.crop(frame, cell))
                if label != "?" and score > 0:
                    tiles.append(label)
        return tiles

    # ------------------------------------------------------------------ 主流程
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：手牌、四家牌河、副露、宝牌指示牌。"""
        state = self._state(frame)
        h, w = frame.shape[:2]
        areas = self.config["areas"]
        missing = [k for k in ("hand", "river") if not areas.get(k)]
        if missing:
            return state.fail(f"配置缺少区域: {missing}")

        # ---- 手牌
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

        # ---- 四家牌河（按打出顺序）
        rivers: dict[str, list[str]] = {}
        for who in ("self", "right", "top", "left"):
            area = areas.get(f"river_{who}")
            if area:
                rivers[who] = self._read_river(frame, area)
        if not rivers and areas.get("river"):
            rivers["self"] = self._read_river(frame, areas["river"])

        # ---- 副露：用轮廓找牌，按 x 排序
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

        # ---- 宝牌指示牌
        dora: list[str] = []
        dora_box = region_px(areas.get("dora"), w, h)
        if dora_box:
            patch = vision.crop(frame, dora_box)
            label, score = self._identify(patch)
            dora.append(label)
            state.add(
                Detection(
                    label=label,
                    confidence=score,
                    box=dora_box,
                    meta={"area": "dora"},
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
        """按区域整宽和牌宽高比反推手牌张数，用来核对 hand_slots 配置。"""
        if region.size == 0:
            return None
        span = region.shape[1]
        height = region.shape[0]
        ratio = float(self.config.get("tile_aspect", 0.63))
        if height <= 0 or ratio <= 0:
            return None
        return int(round(span / (height * ratio)))
