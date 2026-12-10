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
    """牌名 -> 0~33 的索引；无法识别的牌返回 None。"""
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
    """索引 -> 牌名（如 5 -> "5m"）。"""
    if idx < 27:
        return f"{idx % 9 + 1}{SUITS[idx // 9]}"
    return f"{idx - 26}z"


def count_tiles(counts: list[int]) -> int:
    """手牌总张数。"""
    return sum(counts)


def _meld_shanten(counts, melds: int, taatsu: int, pair: int, idx: int, best: list[int]) -> None:
    """递归拆面子/搭子，更新最优向听。

    公式（标准型，14 张口径）::

        向听 = 8 - 2×面子 - 搭子 - 雀头，且 搭子 ≤ 4 - 面子

    ``melds`` 是**已成型面子数**，包含副露：调用方传进来的初始值就是副露组数，
    这样"暗牌 11 张 + 一组碰"能被正确算成 4 面子 + 雀头 = 和牌。
    以前从这里传 0，于是碰过之后向听永远偏大。
    """
    while idx < 34 and counts[idx] == 0:
        idx += 1
    if idx == 34:
        t = min(taatsu, max(0, 4 - melds))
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
def _shanten_cached(counts_tuple: tuple, open_melds: int = 0) -> int:
    """按手牌计数缓存向听结果。

    ``open_melds`` 是副露组数，必须进缓存键——同一副暗牌在「碰过」和「没碰过」
    两种情况下向听完全不同，只按暗牌计数做键会串结果。

    算有效牌时要试 34 种补牌，每次都跑一遍 DFS 太慢（实测 33ms），
    缓存后同一手牌反复查几乎零成本。
    """
    counts = list(counts_tuple)
    best = [8]
    _meld_shanten(counts, max(0, int(open_melds)), 0, 0, 0, best)
    return max(-1, min(best[0], 8))


def shanten_standard(hand: list[str], open_melds: int = 0) -> int:
    """标准型（4 面子 + 1 雀头）向听数。

    ``open_melds`` = 已经副露出去的组数，这些面子不需要再从暗牌里凑。
    """
    return _shanten_cached(tuple(to_counts(hand)), max(0, int(open_melds)))


def shanten_chiitoi(hand: list[str]) -> int:
    """七对子向听：还差几组对子。"""
    counts = to_counts(hand)
    pairs = sum(1 for c in counts if c >= 2)
    kinds = sum(1 for c in counts if c >= 1)
    return 6 - pairs + max(0, 7 - kinds)


def shanten_kokushi(hand: list[str]) -> int:
    """国士无双向听：还差几种幺九牌。"""
    counts = to_counts(hand)
    terminals = [0, 8, 9, 17, 18, 26] + [27, 28, 29, 30, 31, 32, 33]
    have = sum(1 for i in terminals if counts[i] >= 1)
    pair = 1 if any(counts[i] >= 2 for i in terminals) else 0
    return 13 - have - pair


def open_meld_count(melds: list[str] | None) -> int:
    """把平铺的副露牌列表折算成「几组面子」。

    每组按 3 张算（顺子/刻子）；杠是 4 张，``len // 3`` 对它仍然给出正确组数
    （4//3=1、7//3=2、11//3=3），只有「四杠」这种不可能凑够张数的情形会偏。
    """
    return max(0, len(melds or []) // 3)


def best_shanten(hand: list[str], open_melds: int = 0) -> dict:
    """三种牌型的向听数取最小。

    有副露时七对子和国士无双不可能成立，把它们记成 99 让标准型胜出——
    仍然保留这三个键，调用方不用改取值方式。
    """
    open_melds = max(0, int(open_melds))
    standard = shanten_standard(hand, open_melds)
    if open_melds:
        values = {"标准型": standard, "七对子": 99, "国士无双": 99}
    else:
        values = {
            "标准型": standard,
            "七对子": shanten_chiitoi(hand),
            "国士无双": shanten_kokushi(hand),
        }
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


def ukeire(
    hand: list[str],
    limit: int = 12,
    seen: dict[str, int] | None = None,
    open_melds: int = 0,
) -> list[dict]:
    """算出能推进向听（听牌时就是能和牌）的有效牌。

    ``seen`` 是「场上还剩几张」的表（来自 :func:`remaining_tiles`）。不传就按
    「自己手里已经有的扣掉」来算——那样会高估，因为没算牌河。
    ``open_melds`` 是副露组数，必须和调用 :func:`best_shanten` 时保持一致，
    否则会拿「没副露」的向听去和「有副露」的向听比较。
    """
    open_melds = max(0, int(open_melds))
    current = best_shanten(hand, open_melds)["shanten"]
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
        after = best_shanten(trial, open_melds)["shanten"]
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
    """给界面用的一站式结果。

    ``hand`` 是**暗牌**，``melds`` 是已副露出去的牌（平铺一张表）。副露组数必须
    参与向听计算，否则碰/吃之后向听永远偏大、和牌也判不出来——这是之前
    最影响正确性的一个 bug。
    """
    valid = [c for c in hand if tile_index(c) is not None]
    open_melds = open_meld_count(melds)
    info = best_shanten(valid, open_melds)
    seen = remaining_tiles(valid, melds, rivers, dora)

    return {
        "tiles": len(valid),
        "open_melds": open_melds,
        "shanten": info["shanten"],
        "type": info["type"],
        "shanten_all": info["all"],
        "ukeire": ukeire(valid, seen=seen, open_melds=open_melds),
        "yaku": suggested_yaku(valid),
        "remaining": seen,
        "seen": {
            name: 4 - left for name, left in seen.items() if left < 4
        },
    }
