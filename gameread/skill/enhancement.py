"""Balatro 牌面增强识别（8 种）。

增强牌的特征是**整张牌换了一套底色/纹路**，不是只改点数颜色。所以判断时
看的是牌面边缘区域的平均色调，而不是中间的图案：

    白/灰底（低饱和）→ Glass / Steel / Stone / 普通牌
    有彩色底        → Bonus(蓝) / Mult(红) / Lucky(绿) / Gold(金) / Wild(彩)

这只是粗分，准确率取决于游戏主题色。要更准就上模板。

Balatro card enhancement recognition (8 kinds).

An enhanced card swaps its whole background and pattern, not just the rank
color, so the check reads the average hue of the card border instead of the
pattern in the middle:

    white/gray, low saturation -> Glass / Steel / Stone / plain card
    colored background         -> Bonus(blue) / Mult(red) / Lucky(green) /
                                  Gold(gold) / Wild(rainbow)

This is coarse work; accuracy depends on the game's theme colors. Templates
do better.
"""

from __future__ import annotations

import numpy as np

from .. import vision

# (id, 中文, 判断函数) / (id, Chinese label, rule)
RULES = [
    ("gold", "黄金", lambda h, s, v: 14 <= h <= 48 and s > 90 and v > 120),
    ("lucky", "幸运", lambda h, s, v: 48 < h < 95 and s > 70),
    ("bonus", "奖励", lambda h, s, v: 95 <= h <= 145 and s > 60),
    ("mult", "倍率", lambda h, s, v: (h < 14 or h > 160) and s > 90),
    ("glass", "玻璃", lambda h, s, v: s < 15 and v > 245),
    ("steel", "钢铁", lambda h, s, v: s < 45 and 110 <= v <= 180),
    ("stone", "石头", lambda h, s, v: s < 60 and v < 110),
    ("wild", "万能", lambda h, s, v: s > 130),
]

ENHANCE_NAMES = {
    "gold": "黄金", "lucky": "幸运", "bonus": "奖励", "mult": "倍率",
    "glass": "玻璃", "steel": "钢铁", "stone": "石头", "wild": "万能",
}


def _border_hsv(patch: np.ndarray) -> tuple[float, float, float]:
    """取牌面边缘一圈的平均色调，避开中间的点数图案。

    Average hue of the card border ring, avoiding the rank pattern in the middle.
    """
    hsv = vision.to_hsv(patch)
    h, w = hsv.shape[:2]
    band = max(2, int(min(h, w) * 0.12))
    strips = [
        hsv[:band, :, :],
        hsv[-band:, :, :],
        hsv[:, :band, :],
        hsv[:, -band:, :],
    ]
    pixels = np.concatenate([s.reshape(-1, 3) for s in strips], axis=0)
    # 色相是环形的，用中位数前先排除低饱和像素
    # hue wraps around: drop low-saturation pixels before the median
    colored = pixels[pixels[:, 1] > 40]
    hue = float(np.median(colored[:, 0])) if len(colored) else float(np.median(pixels[:, 0]))
    return hue, float(pixels[:, 1].mean()), float(pixels[:, 2].mean())


def classify(patch: np.ndarray) -> dict:
    """判断一张牌有没有增强、是哪一种。

    Tell whether a card is enhanced, and which kind it is.
    """
    if patch is None or patch.size == 0:
        return {"id": None, "cn": None, "confidence": 0.0}

    hue, sat, val = _border_hsv(patch)

    # 白底高亮、低饱和：要么是普通牌，要么是玻璃/钢铁
    # white and bright with low saturation: plain card, glass or steel
    for name, cn, rule in RULES:
        if rule(hue, sat, val):
            # 饱和度和亮度的余量越大，越确定
            # the bigger the saturation/lightness margin, the more certain
            margin = 0.0
            if name in ("glass", "steel", "stone"):
                margin = (45 - sat) / 45.0
            else:
                margin = sat / 180.0
            confidence = float(np.clip(0.35 + margin * 0.5, 0.0, 0.95))
            return {"id": name, "cn": cn, "confidence": round(confidence, 2)}

    return {"id": None, "cn": None, "confidence": 0.0}


def augment_scores(cards: list[str], enhancements: dict[str, str]) -> dict:
    """把增强牌的加成算进筹码/倍率。

    ``enhancements`` 形如 ``{"AS": "bonus", "KH": "mult"}``。

    Add enhancement bonuses into chips and mult.

    ``enhancements`` looks like ``{"AS": "bonus", "KH": "mult"}``.
    """
    chips = 0
    mult = 0.0
    x_mult = 1.0
    money = 0
    notes: list[str] = []

    from .balatro import data

    table = {e["id"]: e for e in data().get("enhancements", [])}
    for card in cards:
        kind = enhancements.get(card)
        if not kind:
            continue
        info = table.get(kind)
        if not info:
            continue
        chips += int(info.get("value_chips", 0))
        mult += float(info.get("value_mult", 0))
        x_mult *= float(info.get("x_mult", 1.0))
        money += int(info.get("money", 0))
        if info.get("effect"):
            notes.append(f"{info['cn']}：{info['effect']}")

    return {
        "chips": chips,
        "mult": mult,
        "x_mult": x_mult,
        "money": money,
        "notes": notes,
    }
