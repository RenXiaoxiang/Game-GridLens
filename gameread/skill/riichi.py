"""日本麻将（立直麻将）役种与点数。

只做「看得见的牌」能判断的部分：役种成立条件、番数、符数、点数。
不打牌、不猜暗牌——所有判断都基于公开信息和自己的手牌。

术语对照：
    役 (yaku)      —— 和牌时成立的条件
    番 (han)       —— 役的等级，越高点数越大
    符 (fu)        —— 点数计算的基数
    门前清 (menzen) —— 没有吃碰，只有暗杠
"""

from __future__ import annotations

from collections import Counter

from .mahjong import SUITS, tile_index

# 役种表：id -> (中文名, 英文名, 门前番, 副露番, 说明)
YAKU: dict[str, tuple[str, str, int, int, str]] = {
    "riichi": ("立直", "Riichi", 1, 0, "门前清听牌时宣言"),
    "ippatsu": ("一发", "Ippatsu", 1, 0, "立直后一巡内和牌"),
    "tsumo": ("门前清自摸", "Menzen Tsumo", 1, 0, "门前清状态下自摸"),
    "pinfu": ("平和", "Pinfu", 1, 0, "四组顺子 + 非役牌雀头 + 两面听"),
    "tanyao": ("断幺九", "Tanyao", 1, 1, "只含 2~8 的数牌"),
    "iipeikou": ("一杯口", "Iipeikou", 1, 0, "两组相同的顺子"),
    "yakuhai_haku": ("白", "Haku", 1, 1, "白板刻子"),
    "yakuhai_hatsu": ("发", "Hatsu", 1, 1, "发财刻子"),
    "yakuhai_chun": ("中", "Chun", 1, 1, "红中刻子"),
    "yakuhai_round": ("场风", "Round Wind", 1, 1, "场风刻子"),
    "yakuhai_seat": ("自风", "Seat Wind", 1, 1, "自风刻子"),
    "sanshoku": ("三色同顺", "Sanshoku Doujun", 2, 1, "三种花色同数字顺子"),
    "ittsu": ("一气通贯", "Ittsu", 2, 1, "同花色 123+456+789"),
    "chanta": ("混全带幺九", "Chanta", 2, 1, "每组都含幺九牌，且有字牌"),
    "junchan": ("纯全带幺九", "Junchan", 3, 2, "每组都含幺九牌，无字牌"),
    "chiitoi": ("七对子", "Chiitoitsu", 2, 0, "七组不同的对子"),
    "toitoi": ("对对和", "Toitoi", 2, 2, "四组刻子"),
    "sanankou": ("三暗刻", "Sanankou", 2, 2, "三组暗刻"),
    "sanshoku_doukou": ("三色同刻", "Sanshoku Doukou", 2, 2, "三种花色同数字刻子"),
    "honroutou": ("混老头", "Honroutou", 2, 2, "只含幺九和字牌"),
    "shousangen": ("小三元", "Shousangen", 2, 2, "两组三元牌刻子 + 一组三元牌雀头"),
    "honitsu": ("混一色", "Honitsu", 3, 2, "一种花色 + 字牌"),
    "chinitsu": ("清一色", "Chinitsu", 6, 5, "只有一种花色"),
    "ryanpeikou": ("二杯口", "Ryanpeikou", 3, 0, "两组一杯口"),
    "kokushi": ("国士无双", "Kokushi Musou", 13, 0, "十三种幺九牌各一张 + 一张重复"),
    "suuankou": ("四暗刻", "Suuankou", 13, 0, "四组暗刻"),
    "daisangen": ("大三元", "Daisangen", 13, 13, "三组三元牌刻子"),
    "tsuuiisou": ("字一色", "Tsuuiisou", 13, 13, "只有字牌"),
    "ryuuiisou": ("绿一色", "Ryuuiisou", 13, 13, "只含 2/3/4/6/8 索和发"),
    "chinroutou": ("清老头", "Chinroutou", 13, 13, "只有幺九数牌"),
    "chuuren": ("九莲宝灯", "Chuuren Poutou", 13, 0, "清一色 1112345678999 + 任意一张"),
    "shousuushii": ("小四喜", "Shousuushii", 13, 13, "三组风牌刻子 + 风牌雀头"),
    "daisuushii": ("大四喜", "Daisuushii", 26, 26, "四组风牌刻子"),
    "tenhou": ("天和", "Tenhou", 13, 0, "庄家配牌即和"),
    "chiihou": ("地和", "Chiihou", 13, 0, "闲家第一巡自摸"),
}

# 幺九牌（1/9 数牌 + 字牌）
TERMINAL_INDICES = {0, 8, 9, 17, 18, 26} | set(range(27, 34))
# 三元牌 白/发/中
DRAGON_NAMES = {"白", "发", "中"}
# 风牌
WIND_NAMES = {"东", "南", "西", "北"}


def _is_terminal(index: int) -> bool:
    return index in TERMINAL_INDICES


def _is_honor(index: int) -> bool:
    return index >= 27


def _is_simple(index: int) -> bool:
    return not _is_terminal(index)


def _suit_of(index: int) -> str | None:
    if index < 0 or index >= 27:
        return None
    return SUITS[index // 9]


def _rank_of(index: int) -> int | None:
    if index < 0 or index >= 27:
        return None
    return index % 9 + 1


def _all_tiles(hand: list[str], melds: list[str] | None = None) -> list[int]:
    out = []
    for card in list(hand) + list(melds or []):
        idx = tile_index(card)
        if idx is not None:
            out.append(idx)
    return out


def detect_yaku(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    riichi: bool = False,
) -> dict:
    """判断和牌时成立了哪些役。

    这是「能看出来的部分」——只根据手牌、副露和几个已知状态判断，
    不推断对手、不算宝牌（宝牌要额外看指示牌）。
    """
    tiles = _all_tiles(hand, melds)
    if not tiles:
        return {"yaku": [], "han": 0, "closed": closed}

    counts = Counter(tiles)
    suits = Counter(_suit_of(i) for i in tiles if _suit_of(i))
    honors = sum(1 for i in tiles if _is_honor(i))
    found: list[str] = []
    han = 0

    def add(yaku_id: str) -> None:
        """记下一个成立的役，并按门清/副露累加番数。"""
        nonlocal han
        info = YAKU[yaku_id]
        value = info[2] if closed else info[3]
        if value > 0:
            found.append(yaku_id)
            han += value

    # ---- 门前清限定的役
    if closed and riichi:
        add("riichi")
    if closed and tsumo:
        add("tsumo")

    # ---- 断幺九：全部是 2~8
    if all(_is_simple(i) for i in tiles):
        add("tanyao")

    # ---- 幺九系
    if all(_is_terminal(i) for i in tiles):
        add("honroutou")
        if honors == 0:
            add("chinroutou")

    # ---- 清一色 / 混一色
    if len(suits) == 1:
        if honors > 0:
            add("honitsu")
        else:
            add("chinitsu")

    # ---- 字牌系
    if honors == len(tiles):
        add("tsuuiisou")

    dragon_triplets = sum(1 for n in DRAGON_NAMES if counts.get(_honor_index(n), 0) >= 3)
    if dragon_triplets == 3:
        add("daisangen")

    wind_triplets = sum(1 for n in WIND_NAMES if counts.get(_honor_index(n), 0) >= 3)
    if wind_triplets == 4:
        add("daisuushii")
    elif wind_triplets == 3:
        add("shousuushii")

    # ---- 七对子
    pairs = sum(1 for n in counts.values() if n == 2)
    if closed and pairs == 7 and len(counts) == 7:
        add("chiitoi")

    # ---- 国士无双
    if closed and len(counts) == 13 and all(_is_terminal(i) for i in counts) and any(
        n >= 2 for n in counts.values()
    ):
        add("kokushi")

    # ---- 三元牌刻子（每种单独算役牌）
    for name, key in (("白", "yakuhai_haku"), ("发", "yakuhai_hatsu"), ("中", "yakuhai_chun")):
        if counts.get(_honor_index(name), 0) >= 3:
            add(key)

    yaku_list = [
        {
            "id": y,
            "cn": YAKU[y][0],
            "en": YAKU[y][1],
            "han": YAKU[y][2] if closed else YAKU[y][3],
            "note": YAKU[y][4],
        }
        for y in found
    ]
    yaku_list.sort(key=lambda x: -x["han"])
    return {"yaku": yaku_list, "han": han, "closed": closed}


def _honor_index(name: str) -> int:
    """字牌名 -> 索引（东=27, 南=28, 西=29, 北=30, 白=31, 发=32, 中=33）。"""
    order = ["东", "南", "西", "北", "白", "发", "中"]
    return 27 + order.index(name)


def fu(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    pair_is_yakuhai: bool = False,
    wait_type: str = "ryanmen",
) -> int:
    """算符数（简化版，覆盖常见情况）。

    ``wait_type`` 取值：``ryanmen`` 两面、``kanchan`` 嵌张、``penchan`` 边张、
    ``shampon`` 双碰、``tanki`` 单骑。
    """
    base = 20
    if closed and tsumo:
        base += 2
    elif not closed and not tsumo:
        base += 0
    if closed and not tsumo:
        base += 10  # 门前清荣和
    if wait_type in ("kanchan", "penchan", "tanki"):
        base += 2
    if pair_is_yakuhai:
        base += 2
    return base


def points(han: int, fu_count: int, *, dealer: bool = False, tsumo: bool = False) -> int:
    """番 + 符 → 点数（只算总和，不含本场/立直棒）。

    规则：满贯以上按番数封顶，其余按「符 × 2^(2+番)」计算。
    """
    if han >= 13:
        base = 8000  # 累计役满
    elif han >= 11:
        base = 6000
    elif han >= 8:
        base = 4000
    elif han >= 6:
        base = 3000
    elif han >= 5:
        base = 2000
    else:
        base = fu_count * (2 ** (2 + han))
        base = min(base, 2000)

    if dealer:
        return base * 6 if tsumo else base * 6
    return base * 2 if tsumo else base * 4


def analyze_hand(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    riichi: bool = False,
    dealer: bool = False,
) -> dict:
    """一站式：役 + 番 + 符 + 点数估算。"""
    info = detect_yaku(hand, melds, closed=closed, tsumo=tsumo, riichi=riichi)
    fu_count = fu(hand, melds, closed=closed, tsumo=tsumo)
    total = points(info["han"], fu_count, dealer=dealer, tsumo=tsumo) if info["han"] else 0
    return {
        "yaku": info["yaku"],
        "han": info["han"],
        "fu": fu_count,
        "points": total,
        "closed": closed,
    }


def tile_readable(index: int) -> str:
    """索引 -> 可读牌名（给界面用）。"""
    from .mahjong import tile_name

    return tile_name(index) if 0 <= index < 34 else "?"


__all__ = [
    "YAKU",
    "detect_yaku",
    "analyze_hand",
    "fu",
    "points",
    "tile_readable",
]
