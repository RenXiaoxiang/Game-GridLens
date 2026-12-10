"""把识别到的牌局转成 mjai 格式，可喂给 Mortal 等日麻 AI。

mjai 是日麻 AI 圈通用的对局记录格式，每行一个 JSON 事件：

    {"type":"start_game"}
    {"type":"tsumo","actor":0,"pai":"1m"}
    {"type":"dahai","actor":0,"pai":"1m","tsumogiri":true}
    {"type":"pon","actor":1,"target":0,"pai":"1m","consumed":["1m","1m"]}

牌名规则和本项目不同：mjai 用 ``1m/2p/3s`` 表示数牌，字牌用
``E S W N P F C``（东南西北白发中），所以要做一层转换。

参考：https://github.com/Equim-chan/mjai

Convert a recognized game into mjai format, which feeds Mortal and other
riichi AIs.

mjai is the shared game-log format in the riichi AI community: one JSON event
per line.

Tile names differ from this project: mjai writes ``1m/2p/3s`` for number tiles
and ``E S W N P F C`` for honors (east, south, west, north, white, green, red),
so a conversion layer is needed.
"""

from __future__ import annotations

import json
from collections import Counter

from .mahjong import tile_index, tile_name

# 本项目字牌（1z~7z） -> mjai 字母 / project honors (1z~7z) -> mjai letters
HONOR_MAP = {"1z": "E", "2z": "S", "3z": "W", "4z": "N", "5z": "P", "6z": "F", "7z": "C"}
HONOR_BACK = {v: k for k, v in HONOR_MAP.items()}

# 玩家编号约定：0 = 自己（下家 1、对家 2、上家 3） / seat order: 0 = you (right 1, top 2, left 3)
SEAT_INDEX = {"self": 0, "right": 1, "top": 2, "left": 3}


def to_mjai_pai(card: str) -> str | None:
    """本项目牌名 -> mjai 牌名。

    Project tile name -> mjai tile name.
    """
    if card in HONOR_MAP:
        return HONOR_MAP[card]
    if len(card) == 2 and card[0].isdigit() and card[1] in "mps":
        return card
    return None


def from_mjai_pai(pai: str) -> str | None:
    """mjai 牌名 -> 本项目牌名。

    mjai tile name -> project tile name.
    """
    if pai in HONOR_BACK:
        return HONOR_BACK[pai]
    if len(pai) == 2 and pai[0].isdigit() and pai[1] in "mps":
        return pai
    return None


def _clean(cards: list[str]) -> list[str]:
    out = []
    for card in cards:
        pai = to_mjai_pai(card)
        if pai:
            out.append(pai)
    return out


def _normalize_melds(melds) -> dict[str, list[str]]:
    """把副露参数统一成「每家一份列表」的字典。

    以前只接受 ``dict[席位, 牌列表]``，但界面传进来的是**当前玩家副露的平铺
    列表**（``state.extra["melds"]``）。于是只要吃过/碰过，``melds.get(...)``
    就抛 ``AttributeError: 'list' object has no attribute 'get'``，再被上层
    的裸 ``except`` 吞掉 —— 表现是「配了 Mortal 也永远不给建议」，且毫无日志。
    空列表会先被 ``or {}`` 变成字典，所以只有真有副露时才炸，更难查。

    这里对两种形状都做归一化：平铺 list 当作「自己」的副露。

    Normalize the meld argument into a per-seat dict of lists.

    It used to accept only ``dict[seat, tiles]``, but the UI passes a flat list of
    the current player's melds (``state.extra["melds"]``). Then ``melds.get(...)``
    raised ``AttributeError: 'list' object has no attribute 'get'`` and a bare
    ``except`` upstream swallowed it: Mortal was configured but never advised, with
    no log at all. An empty list became ``{}`` through ``or {}``, so it only broke
    once a meld existed, which made it harder to find.

    Both shapes are normalized here; a flat list is treated as your own melds.
    """
    if not melds:
        return {}
    if isinstance(melds, dict):
        return {str(k): list(v) for k, v in melds.items()}
    # 平铺列表：整个当作自己的副露 / flat list: treat it all as your own melds
    return {"self": list(melds)}


def _meld_events(seat: int, cards: list[str]) -> list[dict]:
    """把一组副露牌翻译成 mjai 事件。

    以前不分类型，一律写成 ``pon``：吃 ``4m5m6m`` 会被写成「碰」且
    ``consumed`` 只放两张，mjai 消费端会判非法；杠的第 4 张则被直接丢掉。
    这里按「4 张相同 = 杠 / 3 张相同 = 碰 / 3 张连续 = 吃」来区分。

    Translate one meld group into mjai events.

    It used to label everything ``pon``: a chi such as ``4m5m6m`` became a pon with
    only two tiles in ``consumed``, which mjai consumers reject, and the 4th kan
    tile was dropped. Now 4 identical = kan, 3 identical = pon, 3 consecutive = chi.
    """
    target = (seat + 3) % 4  # 假设牌来自上家，这是画面能看到的最常见情形
    # assume the tile came from the left player, the case we usually see

    # 杠：4 张相同 / kan: four identical tiles
    if len(cards) >= 4 and len(set(cards[:4])) == 1:
        return [
            {
                "type": "ankan" if seat == SEAT_INDEX.get("self", 0) else "daiminkan",
                "actor": seat,
                "target": target,
                "pai": cards[0],
                "consumed": cards[1:4],
            }
        ]

    first, second, third = cards[0], cards[1], cards[2]
    if first == second == third:
        kind = "pon"
    else:
        kind = "chi"

    return [
        {
            "type": kind,
            "actor": seat,
            "target": target,
            "pai": first if kind == "chi" else cards[0],
            "consumed": cards[1:3] if kind != "chi" else cards[0:2],
        }
    ]


def build_game(
    hand: list[str],
    rivers: dict[str, list[str]] | None = None,
    melds: "dict[str, list[str]] | list[str] | None" = None,
    *,
    dora: list[str] | None = None,
    bakaze: str = "E",
    kyoku: int = 1,
    honba: int = 0,
    scores: list[int] | None = None,
) -> list[dict]:
    """从当前画面生成一段最小可用的 mjai 对局。

    只包含「已经发生、且能从画面看到」的部分：配牌、摸切、副露。
    别人的暗牌和山牌无法得知，所以不做补充——mjai 消费端能接受不完整的记录，
    Mortal 这类工具主要看「当前手牌 + 牌河 + 副露」来评分。

    Build a minimal usable mjai game from the current screen.

    Only what already happened and is visible is included: the deal, draws and
    discards, melds. Other players' concealed tiles and the wall are unknown, so
    they are not filled in; mjai consumers accept incomplete logs, and tools like
    Mortal mainly look at the current hand, rivers and melds to score a position.
    """
    rivers = rivers or {}
    melds = _normalize_melds(melds)

    events: list[dict] = [{"type": "start_game", "names": ["self", "right", "top", "left"]}]

    tehais = [[] for _ in range(4)]
    tehais[0] = _clean(hand)
    for who, seat in SEAT_INDEX.items():
        if who == "self":
            continue
        # 别人的手牌看不到，用占位未知牌补齐（mjai 允许 "?"）
        # other hands are hidden, so fill unknown placeholders (mjai allows ?)
        tehais[seat] = ["?"] * 13

    events.append(
        {
            "type": "start_kyoku",
            "bakaze": bakaze,
            "kyoku": kyoku,
            "honba": honba,
            "kyotaku": 0,
            "oya": 0,
            "dora_marker": (to_mjai_pai(dora[0]) if dora else "?"),
            "scores": scores or [25000, 25000, 25000, 25000],
            "tehais": tehais,
        }
    )

    # 按打出顺序补事件：牌河能看出顺序，但看不出中间有没有摸牌，
    # Events follow discard order: a river shows the order,
    # 所以按「摸 → 打」循环补，这对 AI 判断局面足够。
    # but not the draws in between, so loop draw -> discard; good enough for the AI.
    max_len = max((len(rivers.get(w) or []) for w in SEAT_INDEX), default=0)
    for turn in range(max_len):
        for who, seat in SEAT_INDEX.items():
            river = rivers.get(who) or []
            if turn >= len(river):
                continue
            pai = to_mjai_pai(river[turn])
            if not pai:
                continue
            # 自己的回合：先摸一张未知牌再打 / your turn: draw an unknown tile first, then discard
            if who == "self":
                events.append({"type": "tsumo", "actor": seat, "pai": "?"})
            events.append(
                {"type": "dahai", "actor": seat, "pai": pai, "tsumogiri": False}
            )

    # 副露 / melds
    for who, seat in SEAT_INDEX.items():
        cards = _clean(melds.get(who) or [])
        if len(cards) < 3:
            continue
        events.extend(_meld_events(seat, sorted(cards)))

    events.append({"type": "end_kyoku"})
    return events


def to_jsonl(events: list[dict]) -> str:
    """转成 mjai 的 JSONL 文本（每行一个事件）。

    Render mjai JSONL text (one event per line).
    """
    return "\n".join(json.dumps(e, ensure_ascii=False) for e in events)


def from_events(tracker_events: list[dict], hand: list[str], rivers: dict, melds: dict) -> list[dict]:
    """把 :class:`MahjongTracker` 的事件流直接转成 mjai。

    Convert a :class:`MahjongTracker` event stream straight to mjai.
    """
    return build_game(hand, rivers, melds)


def summarize(events: list[dict]) -> dict:
    """给界面用的统计。

    Counters for the UI.
    """
    counts = Counter(e.get("type") for e in events)
    return {
        "events": len(events),
        "tsumo": counts.get("tsumo", 0),
        "dahai": counts.get("dahai", 0),
        "pon": counts.get("pon", 0),
    }
