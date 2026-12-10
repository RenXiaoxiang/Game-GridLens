"""小丑牌（Balatro）出牌决策：结合 Boss 效果判断哪些牌无效。

Balatro 的关键规则：**被削弱的牌不计分、也不触发效果**。所以遇到「梅花削弱」
这类 Boss 时，出梅花等于白出。这里先把 Boss 效果翻译成「哪些牌不能用」，
再在剩下的牌里挑最佳组合。

牌面不可见（The Mark / The House）时识别不到点数，只能提示用户手动确认。

Balatro play decision: read the boss effect, then skip the cards it debuffs.

The key rule: a debuffed card scores nothing and triggers nothing. Against a
boss such as debuffed clubs, playing a club is a wasted hand. This module
first turns the boss effect into which cards cannot be used, then picks the
best play from the rest.

When faces are hidden (The Mark / The House) ranks cannot be read, so the
user has to confirm them by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

from .poker import best_scores, evaluate, parse

DATA = Path(__file__).parent / "data" / "balatro.json"
FACE_RANKS = "JQK"


def load() -> dict:
    """惰性加载 balatro.json，只读一次。

    Load balatro.json lazily; it is read only once.
    """
    if not DATA.exists():
        return {"bosses": [], "jokers": [], "strategy": [], "hands": {}}
    with open(DATA, "r", encoding="utf-8") as fh:
        return json.load(fh)


_DATA: dict | None = None


def data() -> dict:
    """整份数据（小丑牌、Boss、盲注表等）。

    Whole data set (jokers, bosses, blind table).
    """
    global _DATA
    if _DATA is None:
        _DATA = load()
    return _DATA


def bosses() -> list[dict]:
    """全部 Boss 盲注条目。

    Every boss blind entry.
    """
    return data().get("bosses", [])


def boss_by_id(boss_id: str | None) -> dict | None:
    """按 id 找 Boss，找不到返回 None。

    Find a boss by id; None when it is missing.
    """
    if not boss_id:
        return None
    for boss in bosses():
        if boss["id"] == boss_id:
            return boss
    return None


def is_debuffed(card: str, boss: dict | None, played: set[str] | None = None) -> bool:
    """这张牌在当前 Boss 下会不会被削弱。

    Whether this card gets debuffed by the current boss.
    """
    if boss is None:
        return False
    parsed = parse(card)
    if parsed is None:
        return False
    rank_idx, suit_idx = parsed
    kind = boss.get("kind")

    if kind == "debuff_all":
        return True
    if kind == "debuff_suit":
        return "CDHS"[suit_idx] == boss.get("param")
    if kind == "debuff_face":
        return "23456789TJQKA"[rank_idx] in FACE_RANKS
    if kind == "debuff_played":
        return played is not None and card in played
    return False


def advise(
    hand: list[str],
    boss_id: str | None = None,
    played: set[str] | None = None,
    jokers: list[str] | None = None,
    enhancements: dict[str, str] | None = None,
) -> dict:
    """给出当前 Boss 下的出牌建议（计入小丑牌和增强牌）。

    Suggest a play under the current boss (jokers and enhancements included).
    """
    boss = boss_by_id(boss_id)
    cards = [c for c in hand if parse(c) is not None]

    debuffed = [c for c in cards if is_debuffed(c, boss, played)]
    usable = [c for c in cards if c not in debuffed]

    plays = (
        best_scores(usable, 4, jokers=jokers, enhancements=enhancements)
        if usable
        else []
    )
    for item in plays:
        item["usable"] = True

    warnings: list[str] = []
    tips: list[str] = []

    if boss:
        tips.append(f"Boss：{boss['name']}（{boss['cn']}）—— {boss['effect']}")
        tips.append(boss.get("counter", ""))
        kind = boss.get("kind")
        if kind in ("hide_all", "hide_first", "hide_draw", "hide_partial"):
            warnings.append("牌面不可见，识别不到点数。请手动确认或靠牌组记忆")
        if kind == "limit_hands":
            warnings.append("只有一次出牌机会，必须一次打满")
        if kind == "must_five":
            warnings.append("必须出满 5 张，凑不齐也要硬凑")
        if kind == "no_discard":
            warnings.append("不能弃牌，只能用手上这些")
        if kind == "base_halved":
            warnings.append("基础筹码和倍率减半，分数会明显低于平时")
        if kind == "big_score":
            warnings.append("分数要求很高，优先堆倍率而不是换牌型")
        if kind == "unique_hand":
            warnings.append("每种牌型只能出一次，注意保留不同牌型")
        if kind == "same_hand":
            warnings.append("只能重复第一次的牌型，开局就要选对")
        if kind == "hand_level_down":
            warnings.append("牌型等级 -1，常用牌型被降级")
        if kind == "joker_disable":
            warnings.append("每手随机禁用一张小丑，分数波动会很大")

    if debuffed:
        warnings.append(f"被削弱的牌 {len(debuffed)} 张：{' '.join(debuffed)}，不要出")

    best = plays[0] if plays else None
    return {
        "boss": boss,
        "debuffed": debuffed,
        "usable": usable,
        "plays": plays,
        "tips": [t for t in tips if t],
        "warnings": warnings,
        "best": best,
        "current_hand": evaluate(cards)["name"] if cards else "未识别",
    }


def debuff_summary(boss_id: str | None) -> str:
    """把 Boss 的负面效果翻译成一句话。

    Turn the boss penalty into a single sentence.
    """
    boss = boss_by_id(boss_id)
    if not boss:
        return "无 Boss 限制"
    return f"{boss['cn']}：{boss['effect']}"


# ---------------------------------------------------------------- 盲选概率 / Blind-pick odds
# 牌型基础分（筹码, 倍率） / base score per hand type (chips, mult)
_HAND_BASE = {
    "高牌": (5, 1), "对子": (10, 2), "两对": (20, 2), "三条": (30, 3),
    "顺子": (30, 4), "同花": (35, 4), "葫芦": (40, 4), "四条": (60, 7),
    "同花顺": (100, 8), "皇家同花顺": (100, 8),
}
_AVG_PIP = 7.5


def _random_hand_odds(trials: int = 600, hand_size: int = 8) -> dict:
    """蒙特卡洛：随机手牌里，最优 5 张能组成什么牌型的概率。

    Monte Carlo: how often the best 5 of a random hand form each hand type.
    """
    import random
    from itertools import combinations

    from .poker import evaluate

    deck = [r + s for r in "23456789TJQKA" for s in "CDHS"]
    counter: dict[str, int] = {}
    for _ in range(trials):
        hand = random.sample(deck, hand_size)
        best_name, best_score = "高牌", -1
        for combo in combinations(hand, 5):
            result = evaluate(list(combo))
            score = _HAND_BASE.get(result["name"], (0, 1))[0]
            if score > best_score:
                best_score, best_name = score, result["name"]
        counter[best_name] = counter.get(best_name, 0) + 1
    return {name: count / trials for name, count in counter.items()}


def _expected_points(odds: dict, cards_played: int) -> float:
    total = 0.0
    for name, prob in odds.items():
        chips, mult = _HAND_BASE.get(name, (5, 1))
        chips += _AVG_PIP * cards_played
        total += prob * chips * mult
    return total


def blind_advice(trials: int = 600) -> dict:
    """牌面全被遮住时，算「怎么出期望最高」。

    看不到牌就没法算具体组合，只能按牌组构成算概率：
    8 张随机牌里，最优 5 张的牌型分布，再用「基础分 × 概率」求期望。

    When every card is hidden, work out which play size has the best expected value.

    Without visible cards only the deck composition helps: sample the best 5-card
    hand distribution from 8 random cards, then average base score times odds.
    """
    odds = _random_hand_odds(trials)
    odds_sorted = sorted(odds.items(), key=lambda kv: -kv[1])

    ev5 = _expected_points(odds, 5)
    ev1 = 5 + _AVG_PIP  # 出 1 张：高牌 + 平均点数 / 1 card: high card + average pip
    ev3 = _expected_points(odds, 3)

    options = [
        {"count": 5, "ev": round(ev5, 1), "note": "赌牌型，对子起步就回本"},
        {"count": 3, "ev": round(ev3, 1), "note": "折中，留余地"},
        {"count": 1, "ev": round(ev1, 1), "note": "保底高牌，几乎不亏"},
    ]
    options.sort(key=lambda x: -x["ev"])

    return {
        "trials": trials,
        "odds": [{"hand": name, "prob": round(prob, 4)} for name, prob in odds_sorted],
        "options": options,
        "best_count": options[0]["count"],
        "best_ev": options[0]["ev"],
        "tips": [
            f"盲选 8 张，最优 5 张的期望约 {ev5:.0f} 分；只出 1 张约 {ev1:.0f} 分",
            "概率最高的是两对和对子，合计六成以上，所以出满 5 张最划算",
            "如果有弃牌次数，先弃 3 张再赌，概率会明显提高",
            "盲选阶段别指望同花顺，那是千分之一级别",
        ],
    }


_BLIND_CACHE: dict | None = None


# ------------------------------------------------------------------ 阶段判断 / Phase detection
PHASES = {
    "开局": {
        "desc": "小丑牌 0~1 张，还没成型",
        "advice": [
            "优先买经济类小丑（Golden Joker 之类），攒钱吃利息",
            "别急着买贵的，先确定这一局走什么流派",
            "前期分数要求低，能过就行",
        ],
    },
    "前期": {
        "desc": "小丑牌 2~3 张，流派开始成型",
        "advice": [
            "确定主牌型：同花 / 顺子 / 高牌，挑一个堆",
            "开始找乘区小丑（×Mult），别只堆加算",
            "牌型等级可以开始升了",
        ],
    },
    "中期": {
        "desc": "小丑牌 4 张，已有核心组合",
        "advice": [
            "补协同牌：Blueprint / Brainstorm 复制核心",
            "优先升级主牌型的等级",
            "Boss 前留好弃牌次数",
        ],
    },
    "后期": {
        "desc": "小丑牌 5 张以上，进入冲分阶段",
        "advice": [
            "全力堆倍率，别再买加算小丑",
            "提前看 Boss 效果，针对性调整出牌",
            "分数要求暴涨，一手要打满",
        ],
    },
}


def phase(joker_count: int, ante: int | None = None) -> dict:
    """判断当前处在哪一阶段。

    优先用 Ante（如果 OCR 读到了），否则按小丑牌张数推断——这是单帧识图
    唯一能稳定拿到的进度信号。

    Tell which stage the run is in.

    Prefer Ante when OCR read it; otherwise infer from the joker count, the only
    progress signal a single frame gives reliably.
    """
    if ante is not None:
        if ante <= 2:
            name = "开局"
        elif ante <= 5:
            name = "中期"
        else:
            name = "后期"
        reason = f"Ante {ante}"
    else:
        if joker_count <= 1:
            name = "开局"
        elif joker_count <= 3:
            name = "前期"
        elif joker_count == 4:
            name = "中期"
        else:
            name = "后期"
        reason = f"小丑牌 {joker_count} 张"

    info = PHASES[name]
    return {
        "name": name,
        "reason": reason,
        "desc": info["desc"],
        "advice": info["advice"],
        "joker_count": joker_count,
        "ante": ante,
    }


# 各阶段该找什么小丑（不知道玩家已有什么时的通用路线）
# jokers to look for per phase (generic route when the loadout is unknown)
JOKER_TARGETS = {
    "开局": ["Golden Joker（回合 +$4，经济核心）", "Abstract Joker（每张丑牌 +3 倍率）"],
    "前期": ["The Duo / The Trio（含对子/三条 ×倍率）", "Supernova（重复出同一牌型）"],
    "中期": ["Blueprint / Brainstorm（复制强小丑）", "Hologram / Campfire（越用越强）"],
    "后期": ["Baron + Mime（手中 K 每张 ×1.5，乘区流）", "Triboulet（K/Q 每张 ×2）"],
}


def joker_target(phase_name: str) -> list[str]:
    """判断这张小丑牌是不是「指哪打哪」类，需要指定目标。

    Whether this joker needs a chosen target.
    """
    return JOKER_TARGETS.get(phase_name, [])


def reminders(
    hand_count: int,
    joker_count: int,
    debuffed: list[str] | None = None,
    max_hand: int = 8,
    max_jokers: int = 5,
) -> list[str]:
    """根据当前状态给几条主动提醒（不是建议，是「别踩坑」）。

    Active warnings for the current state (pitfalls, not strategy).
    """
    out: list[str] = []

    if hand_count >= max_hand:
        out.append(f"手牌已满（{hand_count}/{max_hand}），先出牌再摸")
    elif hand_count < max_hand - 2 and joker_count < max_jokers:
        out.append(f"手牌只有 {hand_count} 张，还能摸 {max_hand - hand_count} 张")

    if joker_count >= max_jokers:
        out.append(f"小丑槽已满（{joker_count}/{max_jokers}），买新的要先卖一张")
    elif joker_count == 0:
        out.append("还没有小丑牌，尽快买一张")

    if debuffed:
        names = " ".join(debuffed[:5])
        more = f" 等 {len(debuffed)} 张" if len(debuffed) > 5 else ""
        out.append(f"⚠ 这些牌被削弱、不计分：{names}{more}")

    if not out:
        out.append("暂无风险提示，正常打即可")
    return out


def cached_blind_advice() -> dict:
    """带缓存的开局盲选建议（计算量偏大）。

    Cached blind-pick advice for the opening (expensive to compute).
    """
    global _BLIND_CACHE
    if _BLIND_CACHE is None:
        _BLIND_CACHE = blind_advice(600)
    return _BLIND_CACHE


def jokers() -> list[dict]:
    """全部小丑牌定义。

    Every joker definition.
    """
    return data().get("jokers", [])


def joker_info(name: str) -> dict | None:
    """按名称查小丑牌的效果。识别出来的标签就是这里的 name。

    Look up a joker by name; the recognized label is the name used here.
    """
    if not name:
        return None
    for item in jokers():
        if item["name"].lower() == name.lower() or item.get("cn") == name:
            return item
    return None


def joker_effects(names: list[str]) -> list[dict]:
    """把识别到的小丑牌名换成「名称 + 效果」，查不到的保留原名。

    Turn recognized joker names into name + effect; unknown names are kept.
    """
    out = []
    for name in names:
        info = joker_info(name)
        if info:
            out.append(
                {
                    "name": info["name"],
                    "cn": info.get("cn", ""),
                    "effect": info.get("effect", ""),
                    "tier": info.get("tier", ""),
                }
            )
        else:
            out.append({"name": name, "cn": "", "effect": "未知效果", "tier": ""})
    return out


def strategy() -> list[dict]:
    """按阶段给一条总体策略提示。

    Overall strategy hint per phase.
    """
    return data().get("strategy", [])
