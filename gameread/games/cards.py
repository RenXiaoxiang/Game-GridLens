"""卡牌类界面的公共逻辑：区域背景估计 + 槽位占用判断。

炉石、雀魂、小丑牌都是「一排卡牌放在固定槽位里」，判断某一格有没有牌的方法
完全一样，所以抽到这里，避免三份拷贝各改各的。
"""

from __future__ import annotations

import numpy as np

from .. import vision


def background_color(region: np.ndarray) -> np.ndarray:
    """用区域最上面几行估背景色（卡牌区上方通常是空的）。"""
    strip = region[: max(2, region.shape[0] // 12)]
    return vision.mean_color(strip) if strip.size else np.zeros(3)


def occupied_flags(
    region: np.ndarray,
    slots: int,
    threshold: float | None = None,
) -> tuple[list[bool], list[float]]:
    """返回 (每个槽位是否有牌, 占用分数)。

    打分用「边缘能量 + 与背景色的差」：卡牌有很强的竖直边缘，比纯颜色判断稳。
    阈值默认按当前分数自适应（0.35 分位），也可以从配置里固定。
    """
    if region is None or region.size == 0 or slots <= 0:
        return [], []

    bg = background_color(region)
    width = region.shape[1] / float(slots)
    scores: list[float] = []
    for i in range(slots):
        patch = region[:, int(i * width) : int((i + 1) * width)]
        if patch.size == 0:
            scores.append(0.0)
            continue
        gray = vision.to_gray(patch)
        edge = float(np.abs(np.diff(gray.astype(np.float32), axis=0)).mean())
        color = vision.color_distance(vision.mean_color(patch), bg)
        scores.append(edge * 0.5 + color * 0.05)

    if threshold is None:
        lo, hi = min(scores), max(scores)
        threshold = lo + (hi - lo) * 0.35 if hi - lo > 1e-6 else hi + 1.0
    return [s > float(threshold) for s in scores], scores
