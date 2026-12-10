"""卡牌类界面的公共逻辑：区域背景估计 + 槽位占用判断。

炉石、雀魂、小丑牌都是「一排卡牌放在固定槽位里」，判断某一格有没有牌的方法
完全一样，所以抽到这里，避免三份拷贝各改各的。

关于打分信号的选择（踩过坑，写在这里免得后人再走一遍）
------------------------------------------------------
占用分数**只用水平方向的差分能量**，即 ``np.diff(gray, axis=1)``——它对应
「竖直边」，也就是相邻两张牌之间的分界。原因：

- 只算 ``axis=0``（竖直差分，测上下边框）时，如果把区域裁得刚好贴住牌顶和
  牌底，整排分数会变成 0，所有槽位都被判成空；
- 颜色项不可靠：背景色只能用「区域最上面几行」估，当卡牌顶满整个区域高度时
  那几行本身就是卡牌像素，估出来的背景偏亮，于是**空槽反而离背景更远**，
  分数比有牌的槽还高。所以这里不再把色差计进分数。

已知局限：整排都满、且各张牌对比度差异很大时，「对比度最低的那张」可能被相对
阈值判成空。要根治得有一张「空槽」参考图，不在当前数据范围内。
"""


from __future__ import annotations

import numpy as np

from .. import vision

#: 分数绝对下限。整排分数几乎一致时用它区分「全空」和「全满」。
_MIN_SCORE = 0.6

#: 绝对下限与相对阈值取小，避免「有牌但对比度低」的那格被相对阈值扔掉
_RELATIVE_RATIO = 0.35
_ABSOLUTE_RATIO = 0.5


def _vertical_edge_energy(gray: np.ndarray) -> float:
    """竖直边的强度（沿 x 求差分）。卡牌之间的分界就是这种边。"""
    if gray.shape[1] <= 1:
        return 0.0
    return float(np.abs(np.diff(gray, axis=1)).mean())


def _threshold(scores: list[float]) -> float:
    """从这一排分数里定一个「有牌 / 空」的分界。

    两种情形：

    - 分数有区分度：取区间 35% 位置作为相对阈值，再用绝对阈值（最高分的
      一半）兜底取小值，避免对比度低的那张真牌被扔掉；
    - 分数几乎一样（``hi - lo`` 趋近 0）：说明整排状态一致，只能靠绝对值
      判断——全空时分数接近 0，全满时明显大于 0。旧实现在这里直接返回
      ``hi + 1.0``，导致「满手牌」必然全判空。
    """
    if not scores:
        return float("inf")
    lo, hi = min(scores), max(scores)
    if hi - lo <= 1e-6:
        return hi * 0.5 if hi > _MIN_SCORE else float("inf")
    relative = lo + (hi - lo) * _RELATIVE_RATIO
    absolute = hi * _ABSOLUTE_RATIO
    return min(relative, absolute)


def occupied_flags(
    region: np.ndarray,
    slots: int,
    threshold: float | None = None,
) -> tuple[list[bool], list[float]]:
    """返回 (每个槽位是否有牌, 占用分数)。

    ``threshold`` 传了就按固定值比较，否则按当前这一排的分数自适应。
    """
    if region is None or region.size == 0 or slots <= 0:
        return [], []

    width = region.shape[1] / float(slots)
    scores: list[float] = []
    for i in range(slots):
        patch = region[:, int(i * width) : int((i + 1) * width)]
        if patch.size == 0:
            scores.append(0.0)
            continue
        gray = vision.to_gray(patch).astype(np.float32)
        scores.append(_vertical_edge_energy(gray))

    if threshold is None:
        cut = _threshold(scores)
    else:
        cut = float(threshold)
    return [s > cut for s in scores], scores
