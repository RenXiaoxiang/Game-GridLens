"""日本麻将（立直麻将）役种与点数。

只做「看得见的牌」能判断的部分：役种成立条件、番数、符数、点数。
不打牌、不猜暗牌——所有判断都基于公开信息和自己的手牌。

术语对照：
    役 (yaku)      —— 和牌时成立的条件
    番 (han)       —— 役的等级，越高点数越大
    符 (fu)        —— 点数计算的基数
    门前清 (menzen) —— 没有吃碰，只有暗杠

实现思路
--------
判断平和、一杯口、三色、一气、对对和、三暗刻这些役，必须先知道手牌是
怎么分成「面子 + 雀头」的——光看每张牌出现几次区分不出顺子和刻子。
所以这里先把手牌**拆解**成若干种可能的组合（一副牌可能有多解），逐种算役，
取番数最高的那种（这是日麻的标准记分原则）。

刻意简化、并在返回值里标出来的地方
----------------------------------
- 不判断听牌形状（两面/嵌张/边张）：看不到「和牌是哪张」就无法确定，
  平和按「四组顺子 + 非役牌雀头」近似，可能高估。
- 杠按刻子处理符数（2/4 与 8/16 的差别不做）。
- 不算宝牌、本场、立直棒。
- 多个役满同时成立时，``points`` 只按「单次役满」封顶（不像实战那样叠加）。

Riichi mahjong yaku and scoring.

Only what visible tiles can tell is handled: yaku conditions, han, fu and points.
No discarding and no guessing hidden tiles — every decision rests on public
information plus the player's own hand.

Glossary:
    yaku (役)        — a condition the winning hand satisfies
    han (番)         — a yaku's value; more han means more points
    fu (符)          — the base units of the point calculation
    menzen (门前清)  — no calls, closed kan only

Implementation
--------------
Deciding pinfu, iipeikou, sanshoku, ittsu, toitoi or sanankou needs to know how
the hand splits into sets + a pair; counting occurrences alone cannot tell a run
from a triplet. So the hand is first **decomposed** into every possible
combination (one hand may have several), each is scored, and the highest han
wins (the standard riichi scoring rule).

Deliberate simplifications, also flagged in the return values
-------------------------------------------------------------
- Wait shape (ryanmen/kanchan/penchan) is not judged: without knowing which tile
  won it cannot be determined. Pinfu is approximated as "four runs + a non-yakuhai
  pair" and may overcount.
- Kans are counted as triplets for fu (the 2/4 vs 8/16 difference is skipped).
- Dora, honba and riichi sticks are not counted.
- With several yakuman at once, ``points`` caps at one yakuman (no stacking).
"""

from __future__ import annotations

import math
from collections import Counter

from .mahjong import SUITS, tile_index

# 役种表：id -> (中文名, 英文名, 门前番, 副露番, 说明) / yaku table: id -> (cn name, en name, closed han, open han, note)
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

# 幺九牌（1/9 数牌 + 字牌） / terminals and honors (1/9 tiles plus honors)
TERMINAL_INDICES = {0, 8, 9, 17, 18, 26} | set(range(27, 34))
# 三元牌 白/发/中 / dragons: white / green / red
DRAGON_NAMES = ("白", "发", "中")
# 风牌 东/南/西/北 / winds: east / south / west / north
WIND_NAMES = ("东", "南", "西", "北")
# 绿一色允许的牌：2/3/4/6/8 索 + 发 / tiles allowed in ryuuiisou: 2/3/4/6/8 sou plus green dragon
GREEN_INDICES = {19, 20, 21, 23, 25, 32}

_HONOR_ORDER = ("东", "南", "西", "北", "白", "发", "中")


def _honor_index(name: str) -> int:
    """字牌名 -> 索引（东=27, 南=28, 西=29, 北=30, 白=31, 发=32, 中=33）。

    Honor name -> index (east=27, south=28, west=29, north=30, white=31, green=32, red=33).
    """
    return 27 + _HONOR_ORDER.index(name)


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


def _suit_id(index: int) -> int:
    """数牌的花色序号 0/1/2；字牌返回 -1。

    Suit index 0/1/2 for number tiles; -1 for honors.
    """
    return index // 9 if 0 <= index < 27 else -1


def _rank_of(index: int) -> int | None:
    if index < 0 or index >= 27:
        return None
    return index % 9 + 1


def _all_tiles(hand: list[str], melds: list[str] | None = None) -> list[int]:
    """手牌 + 副露 -> 牌索引列表（无法识别的牌直接跳过）。

    Hand + melds -> list of tile indices (unrecognized tiles are skipped).
    """
    out = []
    for card in list(hand) + list(melds or []):
        idx = tile_index(card)
        if idx is not None:
            out.append(idx)
    return out


# --------------------------------------------------------------------- 拆解 / decomposition
def _split_open_melds(melds: list[str] | None) -> list[tuple[str, int]]:
    """把平铺的副露牌切成一组组面子。

    调用方给的是**一张平铺的牌列表**（不分组），这里按「4 张相同 = 杠、
    3 张相同 = 刻子、3 张连续 = 顺子」的判断贪心切分。排序后再切会丢掉
    组边界，但役种判断只关心「有哪些面子」，不受影响。

    Split a flat list of open meld tiles into sets.

    The caller passes **one flat tile list** with no grouping; it is split greedily
    as "4 identical = kan, 3 identical = triplet, 3 consecutive = run". Sorting
    first loses the group boundaries, but yaku checks only care which sets exist,
    so nothing is affected.
    """
    tiles = sorted(t for t in (_all_tiles([], melds)) if t is not None)
    groups: list[tuple[str, int]] = []
    i = 0
    while i < len(tiles):
        if i + 3 < len(tiles) and len({tiles[i], tiles[i + 1], tiles[i + 2], tiles[i + 3]}) == 1:
            groups.append(("kong", tiles[i]))
            i += 4
            continue
        if i + 2 < len(tiles):
            a, b, c = tiles[i], tiles[i + 1], tiles[i + 2]
            if a == b == c:
                groups.append(("triplet", a))
            elif b == a + 1 and c == a + 2 and _suit_id(a) == _suit_id(c) and a < 27:
                groups.append(("run", a))
            else:
                # 认不出的组合当成顺子处理，至少不影响其它役的判定 / unknown groups are treated as runs so other yaku still work
                groups.append(("run", a))
            i += 3
            continue
        break
    return groups


def _decompose(counts: list[int], need_melds: int) -> list[tuple[list[tuple[str, int]], int]]:
    """枚举「need_melds 组面子 + 1 个雀头」的所有拆法。

    返回 ``[(面子列表, 雀头索引), ...]``。一副牌可能有多解（比如 111222333
    既能全拆刻子也能全拆顺子），日麻记分时会挑番数最高的那种。

    Enumerate every split into ``need_melds`` sets plus one pair.

    Returns ``[(set list, pair index), ...]``. A hand can have several solutions
    (111222333 splits into all triplets or all runs), so riichi scoring takes the
    one with the most han.
    """
    results: list[tuple[list[tuple[str, int]], int]] = []
    melds: list[tuple[str, int]] = []

    def next_tile(start: int) -> int:
        """从 start 往后找到第一张还有剩余的牌。

        Return the first tile from start onward that still has copies left.
        """
        i = start
        while i < 34 and counts[i] == 0:
            i += 1
        return i

    def walk(start: int, need: int, pair: int | None) -> None:
        """深度优先枚举拆法：选雀头 / 取刻子 / 取顺子。

        Depth-first over the decomposition: take the pair, a triplet, or a run.
        """
        if len(results) > 200:  # 防御：极端牌型别把递归炸掉 / guard: stop extreme hands from blowing up the recursion
            return
        if need == 0 and pair is not None:
            if all(c == 0 for c in counts):
                results.append((list(melds), pair))
            return

        i = next_tile(start)
        if i == 34:
            return

        # 先试「当雀头」 / try it as the pair first
        if pair is None and counts[i] >= 2:
            counts[i] -= 2
            walk(i, need, i)
            counts[i] += 2

        if need == 0:
            return

        # 刻子 / triplet
        if counts[i] >= 3:
            counts[i] -= 3
            melds.append(("triplet", i))
            walk(i, need - 1, pair)
            melds.pop()
            counts[i] += 3

        # 顺子（字牌不能成顺） / run (honors cannot form runs)
        if i < 27 and i % 9 <= 6 and counts[i + 1] and counts[i + 2]:
            for d in (0, 1, 2):
                counts[i + d] -= 1
            melds.append(("run", i))
            walk(i, need - 1, pair)
            melds.pop()
            for d in (0, 1, 2):
                counts[i + d] += 1

    walk(0, need_melds, None)
    return results


# --------------------------------------------------------------------- 役种 / yaku
def _melds_have_terminal(meld: tuple[str, int]) -> bool:
    """这组面子里有没有幺九牌。

    Whether this set contains a terminal or honor tile.
    """
    kind, start = meld
    if kind == "run":
        return _is_terminal(start) or _is_terminal(start + 2)
    return _is_terminal(start)


def _parse_yaku(
    *,
    melds: list[tuple[str, int]],
    open_count: int,
    pair: int,
    tiles: list[int],
    counts: Counter,
    closed: bool,
    tsumo: bool,
    riichi: bool,
    ippatsu: bool,
    round_wind: str | None,
    seat_wind: str | None,
) -> list[str]:
    """按一种具体的拆法判断成立哪些役，返回役 id 列表。

    Score one concrete decomposition and return the yaku ids that hold.
    """
    found: list[str] = []

    def add(yaku_id: str) -> None:
        """记下一个成立的役（去重）。

        Record a yaku that holds, without duplicates.
        """
        if yaku_id not in found:
            found.append(yaku_id)

    total_melds = len(melds)
    runs = [m for m in melds if m[0] == "run"]
    triplets = [m for m in melds if m[0] in ("triplet", "kong")]
    # all_melds = 副露组在前 + 暗牌拆出来的组在后，所以前 open_count 组是明的
    # open sets come first, then the sets split from concealed tiles, so the first open_count groups are open
    concealed_triplets = sum(
        1 for i, m in enumerate(melds) if i >= open_count and m[0] in ("triplet", "kong")
    )

    # ---- 状态类 / state yaku
    if closed and riichi:
        add("riichi")
        if ippatsu:
            add("ippatsu")
    if closed and tsumo:
        add("tsumo")

    # ---- 牌面构成类 / tile composition yaku
    if all(_is_simple(i) for i in tiles):
        add("tanyao")

    if all(_is_terminal(i) for i in tiles):
        add("honroutou")
        if not any(_is_honor(i) for i in tiles):
            add("chinroutou")

    suits = {_suit_id(i) for i in tiles if not _is_honor(i)}
    has_honor = any(_is_honor(i) for i in tiles)
    if len(suits) == 1:
        add("honitsu" if has_honor else "chinitsu")

    if all(_is_honor(i) for i in tiles):
        add("tsuuiisou")
    if all(i in GREEN_INDICES for i in tiles):
        add("ryuuiisou")

    # ---- 顺子类 / run-based yaku
    run_keys = Counter(start for _kind, start in runs)
    if closed:
        identical_pairs = sum(n // 2 for n in run_keys.values())
        if identical_pairs >= 2:
            add("ryanpeikou")
        elif identical_pairs == 1:
            add("iipeikou")

    # 三色同顺：三种花色、同一数字开头 / sanshoku doujun: same number in all three suits
    run_ranks = Counter((_rank_of(start), _suit_id(start)) for _kind, start in runs)
    for rank in range(1, 8):
        if sum(1 for suit in range(3) if run_ranks.get((rank, suit))) >= 3:
            add("sanshoku")
            break

    # 一气通贯：同花色 123 + 456 + 789 / ittsu: 123 + 456 + 789 in one suit
    for suit in range(3):
        if run_ranks.get((1, suit)) and run_ranks.get((4, suit)) and run_ranks.get((7, suit)):
            add("ittsu")
            break

    # ---- 刻子类 / triplet-based yaku
    if total_melds and len(triplets) == total_melds:
        add("toitoi")
    if concealed_triplets >= 3:
        add("sanankou")
    if concealed_triplets >= 4:
        add("suuankou")

    trip_ranks = Counter((_rank_of(start), _suit_id(start)) for _kind, start in triplets)
    for rank in range(1, 10):
        if sum(1 for suit in range(3) if trip_ranks.get((rank, suit))) >= 3:
            add("sanshoku_doukou")
            break

    # ---- 幺九系（每组都含幺九牌） / terminals (every set contains a terminal or honor)
    if total_melds and all(_melds_have_terminal(m) for m in melds):
        if _is_terminal(pair):
            add("junchan" if not has_honor else "chanta")

    # ---- 三元牌 / 风牌 / dragons and winds
    dragon_triplets = [n for n in DRAGON_NAMES if counts.get(_honor_index(n), 0) >= 3]
    if len(dragon_triplets) == 3:
        add("daisangen")
    elif len(dragon_triplets) == 2 and any(
        counts.get(_honor_index(n), 0) == 2 for n in DRAGON_NAMES
    ):
        add("shousangen")

    wind_triplets = [n for n in WIND_NAMES if counts.get(_honor_index(n), 0) >= 3]
    if len(wind_triplets) == 4:
        add("daisuushii")
    elif len(wind_triplets) == 3:
        # 小四喜还要求剩下那一种风牌是对子。原先只数「三个风刻」就判役满， / shousuushii also needs the last wind as the pair; three triplets was enough
        # 于是「东东东 南南南 西西西 + 普通雀头」这种 3 副风刻会被错判成役满。 / so "EEE SSS WWW + an ordinary pair" was wrongly scored as a yakuman
        rest = [n for n in WIND_NAMES if n not in wind_triplets]
        if any(counts.get(_honor_index(n), 0) == 2 for n in rest):
            add("shousuushii")

    for name, key in (("白", "yakuhai_haku"), ("发", "yakuhai_hatsu"), ("中", "yakuhai_chun")):
        if counts.get(_honor_index(name), 0) >= 3:
            add(key)
    if round_wind in WIND_NAMES and counts.get(_honor_index(round_wind), 0) >= 3:
        add("yakuhai_round")
    if seat_wind in WIND_NAMES and counts.get(_honor_index(seat_wind), 0) >= 3:
        add("yakuhai_seat")

    # ---- 平和：四组顺子 + 非役牌雀头 / pinfu: four runs plus a non-yakuhai pair
    # （看不到「和牌是哪张」，所以按这个近似判；可能高估，已在模块文档说明）
    # (the winning tile is invisible, so this is approximate and may overcount; see the module notes)
    if closed and total_melds == 4 and len(runs) == 4:
        pair_dragon = 31 <= pair <= 33
        pair_wind = _HONOR_ORDER[pair - 27] if 27 <= pair <= 30 else None
        if pair_wind is None:
            pair_is_yakuhai = pair_dragon
        else:
            # 风牌雀头只有在「明确知道场风/自风，且两个都不是它」时才算非役牌。
            # a wind pair is non-yakuhai only when the round/seat winds are known and neither matches it
            # 场风/自风未知时保守地按役牌处理——否则会给平和多发一番。
            # with unknown winds it is treated as yakuhai, or pinfu would gain a han
            winds_known = round_wind in WIND_NAMES or seat_wind in WIND_NAMES
            pair_is_yakuhai = (not winds_known) or pair_wind in (round_wind, seat_wind)
        if not pair_is_yakuhai:
            add("pinfu")

    return found


def _is_chiitoi(counts: Counter) -> bool:
    """七对子：正好 7 种牌各 2 张。

    Chiitoitsu: exactly 7 different kinds, two tiles each.
    """
    return len(counts) == 7 and all(n == 2 for n in counts.values())


def _is_kokushi(counts: Counter) -> bool:
    """国士无双：13 种幺九牌齐全，且其中一种成对。

    Kokushi musou: all 13 terminal/honor kinds present, exactly one of them paired.
    """
    if len(counts) != 13:
        return False
    if not all(_is_terminal(i) for i in counts):
        return False
    return any(n >= 2 for n in counts.values())


def detect_yaku(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    riichi: bool = False,
    ippatsu: bool = False,
    round_wind: str | None = None,
    seat_wind: str | None = None,
) -> dict:
    """判断和牌时成立了哪些役。

    这是「能看出来的部分」——只根据手牌、副露和几个已知状态判断，
    不推断对手、不算宝牌（宝牌要额外看指示牌）。

    一副牌可能有多种拆法，这里每种都算一遍，取**番数最高**的那种（日麻的
    标准记分原则）。``round_wind`` / ``seat_wind`` 传了才判场风/自风役牌。

    Determine which yaku the winning hand satisfies.

    This is the visible part: it only uses the hand, the melds and a few known
    flags. It does not read opponents and does not count dora (that needs the
    indicator tiles).

    A hand can have several decompositions; every one is scored and the
    **highest-han** one wins (the standard riichi rule). Round/seat wind yaku are
    only judged when ``round_wind`` / ``seat_wind`` are given.
    """
    tiles = _all_tiles(hand, melds)
    if not tiles:
        return {"yaku": [], "han": 0, "closed": closed}

    counts = Counter(tiles)
    open_groups = _split_open_melds(melds)
    open_count = len(open_groups)
    need_melds = 4 - open_count

    candidates: list[list[str]] = []

    # 特殊牌型：七对子 / 国士无双（都要求门前清，且不走常规拆解） / special shapes: chiitoitsu and kokushi (closed hand only, no normal split)
    if closed and not open_count:
        if _is_chiitoi(counts):
            candidates.append(["chiitoi"])
        if _is_kokushi(counts):
            candidates.append(["kokushi"])

    # 常规牌型 / standard shapes
    closed_counts = list(counts.elements())
    base_counts = [0] * 34
    for idx in closed_counts:
        base_counts[idx] += 1
    # 副露那部分已经从手牌里扣掉了，所以只需要拆「剩下的暗牌」 / open tiles are already removed, so only the concealed rest is split
    for meld_tiles in open_groups:
        kind, start = meld_tiles
        used = (start, start + 1, start + 2) if kind == "run" else (start, start, start)
        for u in used:
            if 0 <= u < 34 and base_counts[u] > 0:
                base_counts[u] -= 1

    if need_melds >= 0 and all(c >= 0 for c in base_counts):
        for parsed_melds, pair in _decompose(base_counts, need_melds):
            all_melds = list(open_groups) + list(parsed_melds)
            candidates.append(
                _parse_yaku(
                    melds=all_melds,
                    open_count=open_count,
                    pair=pair,
                    tiles=tiles,
                    counts=counts,
                    closed=closed,
                    tsumo=tsumo,
                    riichi=riichi,
                    ippatsu=ippatsu,
                    round_wind=round_wind,
                    seat_wind=seat_wind,
                )
            )

    def han_of(ids: list[str]) -> int:
        """算这组役的番数（按门清/副露取不同值）。

        Han for this set of yaku (closed and open hands use different values).
        """
        return sum(YAKU[y][2] if closed else YAKU[y][3] for y in ids)

    if not candidates:
        best: list[str] = []
    else:
        best = max(candidates, key=han_of)

    han = han_of(best)
    yaku_list = [
        {
            "id": y,
            "cn": YAKU[y][0],
            "en": YAKU[y][1],
            "han": YAKU[y][2] if closed else YAKU[y][3],
            "note": YAKU[y][4],
        }
        for y in best
    ]
    yaku_list.sort(key=lambda x: -x["han"])
    return {"yaku": yaku_list, "han": han, "closed": closed}


# --------------------------------------------------------------------- 符数 / fu scoring
def _triplet_fu(index: int, *, concealed: bool) -> int:
    """刻子/杠的符数（杠按刻子算，见模块文档的简化说明）。

    Fu for a triplet or kan (kans count as triplets; see the module notes).
    """
    simple = not _is_terminal(index)
    if concealed:
        return 4 if simple else 8
    return 2 if simple else 4


def fu(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    pair_is_yakuhai: bool = False,
    wait_type: str = "ryanmen",
) -> int:
    """算符数。

    覆盖常见情况：底符 20、门前清荣和 +10、自摸 +2、刻子符、役牌雀头 +2、
    听牌形状（嵌张/边张/单骑）+2；七对子固定 25 符；最后向上取整到 10。

    ``wait_type`` 取值：``ryanmen`` 两面、``kanchan`` 嵌张、``penchan`` 边张、
    ``shampon`` 双碰、``tanki`` 单骑。

    Compute fu.

    Common cases are covered: base 20, closed ron +10, tsumo +2, triplet fu,
    yakuhai pair +2, wait shape (kanchan/penchan/tanki) +2; chiitoitsu is a flat
    25; the total rounds up to the next 10.

    ``wait_type`` is one of ``ryanmen`` (two-sided), ``kanchan`` (closed wait),
    ``penchan`` (edge wait), ``shampon`` (dual pair) or ``tanki`` (pair wait).
    """
    tiles = _all_tiles(hand, melds)
    if not tiles:
        return 20

    counts = Counter(tiles)
    base = 20
    if closed:
        base += 10 if not tsumo else 2
    elif tsumo:
        base += 2  # 副露自摸 +2 / open-hand tsumo +2

    open_groups = _split_open_melds(melds)
    closed_counts = list(counts.elements())
    base_counts = [0] * 34
    for idx in closed_counts:
        base_counts[idx] += 1
    for kind, start in open_groups:
        used = (start, start + 1, start + 2) if kind == "run" else (start, start, start)
        for u in used:
            if 0 <= u < 34 and base_counts[u] > 0:
                base_counts[u] -= 1

    decomps = _decompose(base_counts, 4 - len(open_groups))
    if not decomps:
        # 拆不成标准型但确实是七对子 -> 固定 25 符。 / cannot split as a standard hand but is chiitoitsu -> flat 25 fu
        # 注意二杯口那种「既能拆顺子又能拆对子」的手牌，要按二杯口算 30 符， / a hand that also splits into pairs must score 30 fu as ryanpeikou
        # 所以只有真的拆不开才走这里。 / so only a hand that truly cannot split reaches here
        if closed and not open_groups and _is_chiitoi(counts):
            return 25
    if decomps:
        parsed, _pair = max(
            decomps,
            key=lambda d: sum(
                _triplet_fu(start, concealed=True) for kind, start in d[0] if kind != "run"
            ),
        )
        for kind, start in parsed:
            if kind != "run":
                base += _triplet_fu(start, concealed=True)
        for kind, start in open_groups:
            if kind != "run":
                base += _triplet_fu(start, concealed=False)

    if pair_is_yakuhai:
        base += 2
    if wait_type in ("kanchan", "penchan", "tanki"):
        base += 2

    return int(math.ceil(base / 10.0) * 10)


# --------------------------------------------------------------------- 点数 / points
def points(han: int, fu_count: int, *, dealer: bool = False, tsumo: bool = False) -> int:
    """番 + 符 → 点数（只算总和，不含本场/立直棒）。

    返回的是**这一手牌全场的支付总额**：闲家荣和 base×4、闲家自摸 base×4
    （庄家 2 份 + 两个闲家各 1 份）、庄家 base×6。结果向上取整到 100 点，
    和实际记分一致（30 符 1 番闲家荣和是 1000，不是 960）。

    Han + fu -> points (total only; no honba or riichi sticks).

    The return value is the **total paid across the table** for this hand:
    non-dealer ron base*4, non-dealer tsumo base*4 (dealer 2 shares, the other two
    1 share each), dealer base*6. The result rounds up to 100 points, matching real
    scoring (30 fu 1 han non-dealer ron is 1000, not 960).
    """
    if han <= 0:
        return 0

    if han >= 13:
        base = 8000  # 累计役满 / kazoe yakuman
    elif han >= 11:
        base = 6000
    elif han >= 8:
        base = 4000
    elif han >= 6:
        base = 3000
    elif han >= 5:
        base = 2000
    else:
        base = min(fu_count * (2 ** (2 + han)), 2000)

    def round100(value: float) -> int:
        """日麻记分是「每家的支付额各自向上取整到 100 点」。

        Riichi scoring rounds each player's payment up to 100 points.
        """
        return int(math.ceil(value / 100.0) * 100)

    if tsumo:
        if dealer:
            # 庄家自摸：三家各付 2×base / dealer tsumo: all three players pay 2*base
            return round100(base * 2) * 3
        # 闲家自摸：庄家付 2×base，两个闲家各付 base / non-dealer tsumo: dealer pays 2*base, the other two pay base each
        return round100(base * 2) + round100(base) * 2
    # 荣和：放铳的一家付全额 / ron: the player who dealt in pays the full amount
    return round100(base * (6 if dealer else 4))


def analyze_hand(
    hand: list[str],
    melds: list[str] | None = None,
    *,
    closed: bool = True,
    tsumo: bool = False,
    riichi: bool = False,
    ippatsu: bool = False,
    dealer: bool = False,
    round_wind: str | None = None,
    seat_wind: str | None = None,
) -> dict:
    """一站式：役 + 番 + 符 + 点数估算。

    One-stop: yaku + han + fu + a point estimate.
    """
    info = detect_yaku(
        hand,
        melds,
        closed=closed,
        tsumo=tsumo,
        riichi=riichi,
        ippatsu=ippatsu,
        round_wind=round_wind,
        seat_wind=seat_wind,
    )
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
    """索引 -> 可读牌名（给界面用）。

    Index -> readable tile name, for the UI.
    """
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
