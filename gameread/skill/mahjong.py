"""麻将牌型分析：向听数、有效牌、目标役种。

向听数 = 还差几张牌听牌。0 向听就是听牌，-1 是和牌。

只做标准型（顺子/刻子 + 一对雀头），七对子和国士无双单独判。
数据来自手牌字符串：1m-9m 万、1p-9p 筒、1s-9s 索、1z-7z 字牌（东南西北白发中）。
"""

from __future__ import annotations

from functools import lru_cache

# 34 种牌的顺序：万 1-9、筒 1-9、索 1-9、字 1-7
SUITS = "mpsz"
Z_NAMES = ["东", "南", "西", "北", "白", "发", "中"]


def to_counts(hand: list[str]) -> list[int]:
    """把 ["1m","2m","3m"] 变成长度 34 的计数数组。"""
    counts = [0] * 34
    for card in hand:
        idx = tile_index(card)
        if idx is not None:
            counts[idx] += 1
    return counts


def tile_index(card: str) -> int | None:
    if not card or len(card) < 2:
        return None
    try:
        num = int(card[0])
    except ValueError:
        return None
    suit = card[-1]
    if suit not in SUITS:
        return None
    if suit == "z":
        if 1 <= num <= 7:
            return 27 + num - 1
        return None
    if not 1 <= num <= 9:
        return None
    return SUITS.index(suit) * 9 + num - 1


def tile_name(idx: int) -> str:
    if idx < 27:
        return f"{idx % 9 + 1}{SUITS[idx // 9]}"
    return f"{idx - 26}z"


def count_tiles(counts: list[int]) -> int:
    return sum(counts)


def _meld_shanten(counts, melds: int, taatsu: int, pair: int, idx: int, best: list[int]) -> None:
    """递归拆面子/搭子，更新最优向听。"""
    while idx < 34 and counts[idx] == 0:
        idx += 1
    if idx == 34:
        t = min(taatsu, 4 - melds)
        value = 8 - 2 * melds - t - pair
        if value < best[0]:
            best[0] = value
        return

    # 刻子
    if counts[idx] >= 3:
        counts[idx] -= 3
        _meld_shanten(counts, melds + 1, taatsu, pair, idx, best)
        counts[idx] += 3

    # 顺子（字牌不能组成顺子）
    if idx < 27 and idx % 9 <= 6 and counts[idx + 1] and counts[idx + 2]:
        counts[idx] -= 1
        counts[idx + 1] -= 1
        counts[idx + 2] -= 1
        _meld_shanten(counts, melds + 1, taatsu, pair, idx, best)
        counts[idx] += 1
        counts[idx + 1] += 1
        counts[idx + 2] += 1

    # 雀头
    if pair == 0 and counts[idx] >= 2:
        counts[idx] -= 2
        _meld_shanten(counts, melds, taatsu, 1, idx, best)
        counts[idx] += 2

    # 对子当搭子
    if counts[idx] >= 2:
        counts[idx] -= 2
        _meld_shanten(counts, melds, taatsu + 1, pair, idx, best)
        counts[idx] += 2

    # 两面/嵌张搭子
    if idx < 27 and idx % 9 <= 7 and counts[idx + 1]:
        counts[idx] -= 1
        counts[idx + 1] -= 1
        _meld_shanten(counts, melds, taatsu + 1, pair, idx, best)
        counts[idx] += 1
        counts[idx + 1] += 1
    if idx < 27 and idx % 9 <= 6 and counts[idx + 2]:
        counts[idx] -= 1
        counts[idx + 2] -= 1
        _meld_shanten(counts, melds, taatsu + 1, pair, idx, best)
        counts[idx] += 1
        counts[idx + 2] += 1

    # 这张当孤张丢掉
    counts[idx] -= 1
    _meld_shanten(counts, melds, taatsu, pair, idx, best)
    counts[idx] += 1


@lru_cache(maxsize=8192)
def _shanten_cached(counts_tuple: tuple) -> int:
    """按手牌计数缓存向听结果。

    算有效牌时要试 34 种补牌，每次都跑一遍 DFS 太慢（实测 33ms），
    缓存后同一手牌反复查几乎零成本。
    """
    counts = list(counts_tuple)
    best = [8]
    _meld_shanten(counts, 0, 0, 0, 0, best)
    return max(-1, min(best[0], 8))


def shanten_standard(hand: list[str]) -> int:
    return _shanten_cached(tuple(to_counts(hand)))


def shanten_chiitoi(hand: list[str]) -> int:
    counts = to_counts(hand)
    pairs = sum(1 for c in counts if c >= 2)
    kinds = sum(1 for c in counts if c >= 1)
    return 6 - pairs + max(0, 7 - kinds)


def shanten_kokushi(hand: list[str]) -> int:
    counts = to_counts(hand)
    terminals = [0, 8, 9, 17, 18, 26] + [27, 28, 29, 30, 31, 32, 33]
    have = sum(1 for i in terminals if counts[i] >= 1)
    pair = 1 if any(counts[i] >= 2 for i in terminals) else 0
    return 13 - have - pair


def best_shanten(hand: list[str]) -> dict:
    standard = shanten_standard(hand)
    chiitoi = shanten_chiitoi(hand)
    kokushi = shanten_kokushi(hand)
    values = {"标准型": standard, "七对子": chiitoi, "国士无双": kokushi}
    kind = min(values, key=lambda k: values[k])
    return {"shanten": values[kind], "type": kind, "all": values}


def remaining_tiles(
    hand: list[str],
    melds: list[str] | None = None,
    rivers: dict[str, list[str]] | None = None,
    dora: list[str] | None = None,
) -> dict[str, int]:
    """算每种牌场上还剩几张（共 4 张）。

    只统计公开信息：自己的手牌、自己副露、四家牌河、宝牌指示牌。
    别人的手牌看不见，所以这是「已知剩余」，不是绝对剩余——麻将本来就是这么算的。
    """
    counts: dict[int, int] = {}
    for group in [hand, melds or [], dora or []]:
        for card in group:
            idx = tile_index(card)
            if idx is not None:
                counts[idx] = counts.get(idx, 0) + 1
    for river in (rivers or {}).values():
        for card in river:
            idx = tile_index(card)
            if idx is not None:
                counts[idx] = counts.get(idx, 0) + 1

    return {tile_name(i): max(0, 4 - counts.get(i, 0)) for i in range(34)}


def ukeire(hand: list[str], limit: int = 12, seen: dict[str, int] | None = None) -> list[dict]:
    """算出能推进向听（听牌时就是能和牌）的有效牌。

    ``seen`` 是「场上还剩几张」的表（来自 :func:`remaining_tiles`）。不传就按
    「自己手里已经有的扣掉」来算——那样会高估，因为没算牌河。
    """
    current = best_shanten(hand)["shanten"]
    if current < 0:
        return []
    known = to_counts(hand)
    results: list[dict] = []
    for idx in range(34):
        if known[idx] >= 4:
            continue
        counts = known[:]
        counts[idx] += 1
        trial = [tile_name(i) for i, n in enumerate(counts) for _ in range(n)]
        after = best_shanten(trial)["shanten"]
        if after < current:
            name = tile_name(idx)
            left_total = 4 - known[idx]
            if seen is not None:
                left_total = min(left_total, seen.get(name, left_total))
            results.append({"tile": name, "left": int(left_total), "shanten": after})
    results.sort(key=lambda x: (-x["left"], x["shanten"]))
    return results[:limit]


def suggested_yaku(hand: list[str]) -> list[str]:
    """根据手牌给一个粗略的役种方向。"""
    counts = to_counts(hand)
    suits = [sum(counts[i * 9 : i * 9 + 9]) for i in range(3)]
    honors = sum(counts[27:])
    out: list[str] = []
    if max(suits) >= 11 and honors <= 1:
        out.append("清一色（同一种花色为主）")
    elif max(suits) >= 9 and honors <= 3:
        out.append("混一色（一种花色 + 字牌）")
    pairs = sum(1 for c in counts if c >= 2)
    if pairs >= 5:
        out.append("七对子")
    if any(counts[i] >= 3 for i in range(27)):
        out.append("对对和（刻子为主）")
    if not out:
        out.append("平和（顺子为主）")
    return out


def analyze(
    hand: list[str],
    melds: list[str] | None = None,
    rivers: dict[str, list[str]] | None = None,
    dora: list[str] | None = None,
) -> dict:
    """给界面用的一站式结果。"""
    valid = [c for c in hand if tile_index(c) is not None]
    info = best_shanten(valid)
    seen = remaining_tiles(valid, melds, rivers, dora)

    return {
        "tiles": len(valid),
        "shanten": info["shanten"],
        "type": info["type"],
        "shanten_all": info["all"],
        "ukeire": ukeire(valid, seen=seen),
        "yaku": suggested_yaku(valid),
        "remaining": seen,
        "seen": {
            name: 4 - left for name, left in seen.items() if left < 4
        },
    }
