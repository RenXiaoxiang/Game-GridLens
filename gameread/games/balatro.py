"""Balatro（小丑牌）：读手牌、小丑牌、出牌区。

Balatro 的界面和炉石类似——没有棋盘，只有几排卡牌。所以走「区域 + 槽位」的路子：

1. 手牌在底部，最多 8 张，横向排开；
2. 小丑牌在中上，最多 5 个槽位；
3. 出牌区在中央。

槽位占用用「边缘能量 + 与底色差」判断，比找旋转矩形稳。
牌面本身（点数/花色）需要模板：templates/balatro/ 下放 AS.png、KH.png 这类图，
文件名就是标签。没有模板时只输出张数和位置。

Balatro: hand, jokers, and played area.

Its UI resembles Hearthstone — no board, just rows of cards — so it uses regions plus
slots:

1. the hand sits at the bottom, up to 8 cards in a row;
2. jokers sit upper-middle, up to 5 slots;
3. the played area is in the center.

Occupancy combines edge energy with distance from the background, which is steadier
than finding rotated rectangles. Card faces (rank/suit) need templates: put AS.png,
KH.png etc. in templates/balatro/, using the file name as the label. Without templates
only counts and positions are reported.
"""

from __future__ import annotations

import numpy as np

from .. import vision
from ..adapter import GameAdapter, register, region_px
from ..schema import Detection, GameState
from . import cards

DEFAULT_AREAS = {
    # 相对窗口的归一化坐标，对不上就跑 calibrate 调
    # Window-normalized coordinates; run calibrate if they do not line up.
    "hand": {"x": 0.20, "y": 0.775, "w": 0.60, "h": 0.185},
    "jokers": {"x": 0.285, "y": 0.44, "w": 0.43, "h": 0.13},
    "played": {"x": 0.285, "y": 0.29, "w": 0.43, "h": 0.12},
}

HAND_SLOTS = 8
JOKER_SLOTS = 5


@register("balatro")
class BalatroAdapter(GameAdapter):
    """Balatro（小丑牌）。

    没有棋盘，只有三排卡牌：底部手牌、中上小丑牌、中央出牌区。
    按槽位等分判断有没有牌，再交给模板匹配认牌面；牌面增强另外用颜色判断。

    Balatro. No board, just three rows of cards: hand at the bottom, jokers
    upper-middle, played area in the center. Fixed slots decide occupancy, templates
    name the face, and card enhancements are classified by color separately.
    """

    default_config = {
        "areas": DEFAULT_AREAS,
        "hand_slots": HAND_SLOTS,
        "joker_slots": JOKER_SLOTS,
        "templates": "balatro",
        "template_min_score": 0.45,
        "occupied_threshold": None,
        "ocr": False,
    }

    def __init__(self, config=None):
        """加载扑克牌与小丑牌两套模板（小丑牌模板缺省时只认扑克牌）。

        Load the playing-card and joker template banks (without joker templates, only
        cards are recognized).
        """
        super().__init__(config)
        bank = vision.TemplateBank(self.template_dir, size=(40, 60))
        self.bank = bank if bank.ready else None
        # 小丑牌单独一套模板：尺寸和扑克牌不同，图案也完全不同
        # Jokers use a separate bank: different size and completely different art.
        joker_bank = vision.TemplateBank(self.template_dir / "jokers", size=(64, 80))
        self.joker_bank = joker_bank if joker_bank.ready else None

    # ------------------------------------------------------------------ 工具 / helpers
    def _occupied_flags(self, region: np.ndarray, slots: int):
        """返回每个槽位是否有牌，以及占用分数。

        Return whether each slot holds a card, plus the occupancy scores.
        """
        return cards.occupied_flags(
            region, slots, self.config.get("occupied_threshold")
        )

    def _identify(self, patch: np.ndarray, bank=None) -> tuple[str, float]:
        bank = bank or self.bank
        if bank is None:
            return "unknown", 0.0
        label, score = bank.match(patch)
        if score < float(self.config["template_min_score"]):
            return "unknown", score
        return label, score

    def _fingerprint(self, patch: np.ndarray) -> list[float]:
        small = vision.resize(vision.to_gray(patch), (6, 8)).astype(np.float32)
        small = (small - small.mean()) / (small.std() + 1e-6)
        return [round(float(v), 2) for v in small.ravel()]

    def _read_row(self, frame, area, slots: int, name: str, bank=None) -> list[str]:
        box = region_px(area, frame.shape[1], frame.shape[0])
        if not box:
            return []
        region = vision.crop(frame, box)
        flags, scores = self._occupied_flags(region, slots)
        width = region.shape[1] / float(max(1, slots))
        labels: list[str] = []
        for i, (has_card, score) in enumerate(zip(flags, scores)):
            if not has_card:
                continue
            patch_box = (int(box[0] + i * width), box[1], int(width), box[3])
            patch = vision.crop(frame, patch_box)
            label, conf = self._identify(patch, bank)
            enhancement = None
            if name == "hand" and label not in ("unknown", "?"):
                from ..skill.enhancement import classify as classify_enhancement

                enh = classify_enhancement(patch)
                if enh["confidence"] >= 0.5:
                    enhancement = enh["id"]
                    self._enhancements[label] = enhancement
                    # 按槽位单独记一份：手里有两张同名牌时，dict 会互相覆盖
                    # Record per slot: a dict would overwrite one of two identical cards.
                    self._enhance_list.append(
                        {"slot": i, "card": label, "enhance": enhancement}
                    )
            labels.append(label)
            state_add = Detection(
                label=label,
                confidence=conf,
                box=patch_box,
                meta={"area": name, "slot": i, "occupancy": round(score, 2),
                      "fingerprint": self._fingerprint(patch)},
            )
            self._pending.append(state_add)
        return labels

    # ------------------------------------------------------------------ 主流程 / main flow
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：手牌、小丑牌、出牌区，外加每张手牌的增强类型。

        Read one frame: hand, jokers, played area, plus each hand card's enhancement.
        """
        state = self._state(frame)
        areas = self.config["areas"]
        self._pending = []
        self._enhancements: dict[str, str] = {}
        self._enhance_list: list[dict] = []

        hand = self._read_row(frame, areas.get("hand"), int(self.config["hand_slots"]), "hand")
        jokers = self._read_row(
            frame, areas.get("jokers"), int(self.config["joker_slots"]), "jokers",
            bank=self.joker_bank,
        )
        played = self._read_row(frame, areas.get("played"), int(self.config["hand_slots"]), "played")

        for det in self._pending:
            state.add(det)

        state.extra.update(
            {
                "hand": hand,
                "hand_count": len(hand),
                "jokers": jokers,
                "joker_count": len(jokers),
                "played": played,
                "played_count": len(played),
                "enhancements": dict(self._enhancements),
                "hand_enhancements": list(self._enhance_list),
                "templated": self.bank is not None,
                "joker_templated": self.joker_bank is not None,
            }
        )

        if not hand and not jokers:
            state.ok = False
            state.errors.append("手牌和小丑牌都没读到，检查 areas 是否对上窗口")
        elif "unknown" in hand or "unknown" in jokers:
            count = hand.count("unknown") + jokers.count("unknown")
            state.errors.append(
                f"有 {count} 张牌没匹配上模板（模板目录: {self.template_dir}）"
            )
        return state
