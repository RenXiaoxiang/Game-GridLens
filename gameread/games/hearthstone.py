"""炉石传说：读手牌、场面随从、双方英雄血量、法力水晶。

炉石的难点是 UI 一直在动：手牌是弧形排布且带旋转，随从有攻击/召唤动画。
所以这里的策略是「先读结构，再读内容」：

1. 手牌固定 10 个槽位，按槽位判断"有没有牌"（比找旋转矩形稳得多）。
2. 场面固定 7 个槽位。
3. 有牌/有随从的槽位再交给模板匹配认具体卡牌。
4. 血量、费用这种纯数字用 OCR（可选依赖 pytesseract），没装就返回 None。

卡牌模板需要自己截：把每张卡单独截成 png 放进 templates/hearthstone/，
文件名就是标签（例如 ``CS2_029.png`` 或中文卡名）。

Hearthstone: hand, board minions, both heroes' health, and mana crystals.

The hard part is the ever-moving UI: the hand is an arc of rotated cards and minions
animate when they attack or are summoned. So the strategy is "structure first, content
second":

1. the hand has 10 fixed slots; per-slot occupancy is far steadier than finding rotated
   rectangles;
2. the board has 7 fixed slots;
3. occupied slots are matched against templates to name the card;
4. pure numbers (health, cost) go through OCR (optional pytesseract) and come back as
   None when it is not installed.

Templates must be cut by hand: one png per card in templates/hearthstone/, with the
file name as the label (e.g. ``CS2_029.png`` or a Chinese card name).
"""

from __future__ import annotations

import re

import numpy as np

from .. import vision
from ..adapter import GameAdapter, register, region_px
from ..schema import Detection, GameState
from . import cards

DEFAULT_AREAS = {
    "hand": {"x": 0.20, "y": 0.795, "w": 0.60, "h": 0.195},
    "board": {"x": 0.10, "y": 0.40, "w": 0.80, "h": 0.19},
    "enemy_hero": {"x": 0.42, "y": 0.075, "w": 0.16, "h": 0.14},
    "own_hero": {"x": 0.42, "y": 0.705, "w": 0.16, "h": 0.14},
    "mana": {"x": 0.40, "y": 0.885, "w": 0.20, "h": 0.05},
    # 原来这里还有个 "enemy_mana"，但 read() 从来没读过它 —— 删掉，
    # 免得用户以为配了就能读到敌方法力。
    # "enemy_mana" used to live here, but read() never touched it — removed so users do
    # not assume that configuring it reads the enemy's mana.
}

HAND_SLOTS = 10
BOARD_SLOTS = 7


@register("hearthstone")
class HearthstoneAdapter(GameAdapter):
    """炉石传说。

    手牌和场面都按固定槽位等分（手牌 10 格、场面 7 格），用边缘能量判断有没有牌，
    再对占用的格子做模板匹配认卡。血量/费用是数字，走可选 OCR。

    Hearthstone. Hand and board are split into fixed slots (10 and 7); edge energy
    decides occupancy, then templates name the card. Health/cost are numbers and use
    optional OCR.
    """

    default_config = {
        "areas": DEFAULT_AREAS,
        "hand_slots": HAND_SLOTS,
        "board_slots": BOARD_SLOTS,
        "templates": "hearthstone",
        "template_min_score": 0.45,
        "occupied_threshold": None,
        "ocr": True,
    }

    def __init__(self, config=None):
        """建模板库并尝试加载可选 OCR 依赖（没装就用不到血量/法力）。

        Build the template bank and try to import the optional OCR dependency; without
        it health and mana are unavailable.
        """
        super().__init__(config)
        bank = vision.TemplateBank(self.template_dir, size=(64, 88))
        self.bank = bank if bank.ready else None
        self._ocr = None
        if self.config.get("ocr"):
            try:
                import pytesseract  # noqa: F401

                self._ocr = pytesseract
            except Exception:
                self._ocr = None

    # ------------------------------------------------------------------ 工具 / helpers
    def _occupied_flags(self, region: np.ndarray, slots: int) -> tuple[list[bool], list[float]]:
        return cards.occupied_flags(
            region, slots, self.config.get("occupied_threshold")
        )

    def _identify(self, patch: np.ndarray) -> tuple[str, float]:
        if self.bank is None:
            return "unknown", 0.0
        label, score = self.bank.match(patch)
        if score < float(self.config["template_min_score"]):
            return "unknown", score
        return label, score

    def _read_number(self, region: np.ndarray) -> int | None:
        if self._ocr is None or region.size == 0:
            return None
        gray = vision.to_gray(region)
        gray = vision.resize(gray, (gray.shape[1] * 3, gray.shape[0] * 3))
        try:
            text = self._ocr.image_to_string(
                gray, config="--psm 7 -c tessedit_char_whitelist=0123456789"
            ).strip()
        except Exception:
            return None
        # 只取**第一段连续数字**。以前是把区域里所有数字拼成一个整数：
        # 英雄区同时显示攻击力和血量时 "30" + "5" 会变成 305，法力区的刻度 / e.g. 30 + 5 becomes 305
        # 也会被算进去，得到一个不可能的数值而且不报错。
        # Take only the **first run of digits**. The old code concatenated every digit
        # in the region: a hero panel showing attack and health together turned
        # "30" + "5" into 305, mana ticks were counted too, and the impossible value
        # was returned with no error.
        match = re.search(r"\d+", text)
        if not match:
            return None
        value = int(match.group())
        # 再按游戏常识夹一下：炉石血/攻/法力都在 0~99
        # Clamp to game knowledge: Hearthstone health/attack/mana all sit in 0..99.
        return value if 0 <= value <= 99 else None

    # ------------------------------------------------------------------ 主流程 / main flow
    def read(self, frame: np.ndarray) -> GameState:
        """读一帧：手牌、场面随从、双方血量、法力水晶。

        Read one frame: hand, board minions, both heroes' health, and mana crystals.
        """
        state = self._state(frame)
        h, w = frame.shape[:2]
        areas = self.config["areas"]

        # ---- 手牌 / hand
        hand_area = region_px(areas.get("hand"), w, h)
        hand: list[str] = []
        if hand_area:
            region = vision.crop(frame, hand_area)
            slots = int(self.config["hand_slots"])
            flags, scores = self._occupied_flags(region, slots)
            width = region.shape[1] / max(1, slots)
            for i, (has_card, score) in enumerate(zip(flags, scores)):
                if not has_card:
                    continue
                box = (
                    int(hand_area[0] + i * width),
                    hand_area[1],
                    int(width),
                    hand_area[3],
                )
                patch = vision.crop(frame, box)
                label, conf = self._identify(patch)
                hand.append(label)
                state.add(
                    Detection(
                        label=label,
                        confidence=conf,
                        box=box,
                        meta={"area": "hand", "slot": i, "occupancy": round(score, 2)},
                    )
                )

        # ---- 场面随从 / board minions
        board_area = region_px(areas.get("board"), w, h)
        minions: list[str] = []
        if board_area:
            region = vision.crop(frame, board_area)
            slots = int(self.config["board_slots"])
            flags, scores = self._occupied_flags(region, slots)
            width = region.shape[1] / max(1, slots)
            for i, (has_minion, score) in enumerate(zip(flags, scores)):
                if not has_minion:
                    continue
                box = (
                    int(board_area[0] + i * width),
                    board_area[1],
                    int(width),
                    board_area[3],
                )
                patch = vision.crop(frame, box)
                label, conf = self._identify(patch)
                minions.append(label)
                state.add(
                    Detection(
                        label=label,
                        confidence=conf,
                        box=box,
                        meta={"area": "board", "slot": i, "occupancy": round(score, 2)},
                    )
                )

        # ---- 血量、法力 / health and mana
        heroes = {}
        for key in ("enemy_hero", "own_hero"):
            box = region_px(areas.get(key), w, h)
            if box:
                heroes[key] = self._read_number(vision.crop(frame, box))
        mana = self._read_number(
            vision.crop(frame, region_px(areas.get("mana"), w, h) or (0, 0, 0, 0))
        )

        state.extra.update(
            {
                "hand": hand,
                "hand_count": len(hand),
                "minions": minions,
                "minion_count": len(minions),
                "heroes": heroes,
                "mana": mana,
                "templated": self.bank is not None,
                "ocr_available": self._ocr is not None,
            }
        )
        if not hand and not minions:
            state.ok = False
            state.errors.append("手牌和随从都没读到，检查 areas 配置是否对上窗口")
        return state
