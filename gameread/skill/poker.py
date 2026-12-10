"""扑克牌型评估，给 Balatro（小丑牌）用。

牌面写法：点数 + 花色，例如 ``AS``（黑桃 A）、``KH``（红心 K）、``TD``（方块 10）。

点数顺序 2-3-4-5-6-7-8-9-T-J-Q-K-A，花色 C 梅花 / D 方块 / H 红心 / S 黑桃。

Poker hand evaluation, used by Balatro.

Cards are written as rank plus suit, e.g. ``AS`` (ace of spades), ``KH`` (king of
hearts), ``TD`` (ten of diamonds).

Rank order is 2-3-4-5-6-7-8-9-T-J-Q-K-A; suits are C clubs, D diamonds,
H hearts, S spades.
"""

from __future__ import annotations

from collections import Counter

RANKS = "23456789TJQKA"
SUITS = "CDHS"

RANK_NAME = {
    "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7", "8": "8",
    "9": "9", "T": "10", "J": "J", "Q": "Q", "K": "K", "A": "A",
}
SUIT_NAME = {"C": "梅花", "D": "方块", "H": "红心", "S": "黑桃"}


def parse(card: str) -> tuple[int, int] | None:
    """把 ``AS`` 解析成 (点数序号, 花色序号)；非法返回 None。

    Parse ``AS`` into (rank index, suit index), or None when the card is invalid.
    """
    if not isinstance(card, str) or len(card) != 2:
        return None
    rank, suit = card[0].upper(), card[1].upper()
    if rank not in RANKS or suit not in SUITS:
        return None
    return RANKS.index(rank), SUITS.index(suit)


def _is_straight(ranks: list[int]) -> bool:
    if len(set(ranks)) != len(ranks):
        return False
    ordered = sorted(ranks)
    if ordered[-1] - ordered[0] == len(ordered) - 1:
        return True
    # A 可以当 1 用：A-2-3-4-5 / the ace can also play low: A-2-3-4-5
    return ordered == list(range(0, len(ordered) - 1)) + [12]


def evaluate(cards: list[str]) -> dict:
    """评估 1~5 张牌的牌型。

    Evaluate the poker hand made by 1 to 5 cards.
    """
    parsed = [p for p in (parse(c) for c in cards) if p is not None]
    if not parsed:
        return {"name": "无牌", "cards": [], "flush": False, "straight": False}

    ranks = sorted(p[0] for p in parsed)
    suits = [p[1] for p in parsed]
    n = len(parsed)
    groups = sorted(Counter(ranks).values(), reverse=True)

    flush = n == 5 and len(set(suits)) == 1
    straight = n == 5 and _is_straight(ranks)
    royal = flush and straight and ranks == [8, 9, 10, 11, 12]

    if royal:
        name = "皇家同花顺"
    elif flush and straight:
        name = "同花顺"
    elif groups[0] >= 4:
        name = "四条"
    elif n == 5 and groups[0] == 3 and groups[1] == 2:
        name = "葫芦"
    elif flush:
        name = "同花"
    elif straight:
        name = "顺子"
    elif groups[0] == 3:
        name = "三条"
    elif len(groups) >= 2 and groups[0] == 2 and groups[1] == 2:
        name = "两对"
    elif groups[0] == 2:
        name = "对子"
    else:
        name = "高牌"

    return {
        "name": name,
        "cards": list(cards),
        "flush": flush,
        "straight": straight,
        "ranks": ranks,
    }


def describe(card: str) -> str:
    """把牌面翻译成中文。

    Render a card as its Chinese name.
    """
    parsed = parse(card)
    if parsed is None:
        return card
    rank, suit = parsed
    return f"{SUIT_NAME[SUITS[suit]]}{RANK_NAME[RANKS[rank]]}"


# Balatro 的基础筹码分（只用来排序，不含小丑牌加成） / Balatro base chips, used only for sorting; no joker bonuses
HAND_BASE = {
    "高牌": 5,
    "对子": 10,
    "两对": 20,
    "三条": 30,
    "顺子": 30,
    "同花": 35,
    "葫芦": 40,
    "四条": 60,
    "同花顺": 100,
    "皇家同花顺": 100,
}


def best_plays(hand: list[str], n: int = 5, max_cards: int = 5) -> list[dict]:
    """枚举可以打出去的组合，按牌型强弱排序。

    手牌最多 8 张，选 1~5 张的组合总量不到 220 种，直接穷举。
    同一种牌型只保留最强的一手，让建议看起来多样而不是一堆重复。

    Enumerate the combinations worth playing, strongest hand type first.

    A hand holds at most 8 cards, so there are fewer than 220 combinations of 1-5
    cards; brute force is fine. Only the best play per hand type is kept, so the
    advice looks varied instead of repeating itself.
    """
    from itertools import combinations

    cards = [c for c in hand if parse(c) is not None]
    if not cards:
        return []

    scored: list[dict] = []
    for size in range(1, min(max_cards, len(cards)) + 1):
        for combo in combinations(cards, size):
            result = evaluate(list(combo))
            scored.append(
                {
                    "cards": list(combo),
                    "hand": result["name"],
                    "base": HAND_BASE.get(result["name"], 0),
                    "count": size,
                    "flush": result["flush"],
                    "straight": result["straight"],
                }
            )

    # 牌型强 > 张数多 > 组合顺序靠前 / stronger hand > more cards > earlier combination
    scored.sort(key=lambda x: (-x["base"], -x["count"]))

    out: list[dict] = []
    seen: set[str] = set()
    for item in scored:
        if item["hand"] in seen:
            continue
        seen.add(item["hand"])
        item["rank"] = len(out) + 1
        item["note"] = _play_note(item)
        out.append(item)
        if len(out) >= n:
            break
    return out


def _play_note(item: dict) -> str:
    hand = item["hand"]
    if hand in ("皇家同花顺", "同花顺", "四条"):
        return f"{hand}，直接打，稳"
    if hand == "葫芦":
        return "葫芦，成型且稳定"
    if hand == "同花":
        return "同花，成型"
    if hand == "顺子":
        return "顺子，成型"
    if hand == "三条":
        return "三条可打，也能继续追葫芦"
    if hand == "两对":
        return "两对能稳拿分"
    if hand == "对子":
        return "对子，可以继续追三条"
    return "散牌，等更好的牌"


# Balatro 基础分：牌型 → (筹码, 倍率) / Balatro base score: hand -> (chips, mult)
BASE_SCORE = {
    "高牌": (5, 1),
    "对子": (10, 2),
    "两对": (20, 2),
    "三条": (30, 3),
    "顺子": (30, 4),
    "同花": (35, 4),
    "葫芦": (40, 4),
    "四条": (60, 7),
    "同花顺": (100, 8),
    "皇家同花顺": (100, 8),
}


def card_chips(card: str) -> int:
    """单张牌贡献的筹码。

    Chips contributed by a single card.
    """
    parsed = parse(card)
    if parsed is None:
        return 0
    rank = RANKS[parsed[0]]
    if rank == "A":
        return 11
    if rank in "JQKT":
        return 10
    return int(rank)


def estimate_score(cards: list[str]) -> dict:
    """估算这一手的基础得分（不含小丑牌加成）。

    Estimate the base score of this play, without joker bonuses.
    """
    result = evaluate(cards)
    chips, mult = BASE_SCORE.get(result["name"], (0, 1))
    chips += sum(card_chips(c) for c in cards if parse(c))
    return {
        "hand": result["name"],
        "chips": chips,
        "mult": mult,
        "score": chips * mult,
        "cards": list(cards),
    }


def remaining_pool(seen: list[str]) -> list[str]:
    """从 52 张标准牌里扣掉已经看到的，剩下就是牌堆里可能还有的。

    Remove the cards already seen from a 52-card deck; the rest may still be in it.
    """
    deck = [r + s for r in RANKS for s in SUITS]
    counter = Counter(c for c in seen if parse(c))
    return [card for card in deck if counter[card] < 1]


def next_hand_odds(seen: list[str], hand_size: int = 8, trials: int = 300) -> dict:
    """猜「下一手能成什么牌型」。

    小丑牌看不到弃牌堆，所以只能按「52 - 手牌 - 出牌区」估牌堆，再模拟抽牌。
    这不是精确值，是概率参考。

    Guess what hand type the next draw is likely to make.

    Balatro does not show the discard pile, so the deck is estimated as "52 minus
    hand minus played cards" and draws are simulated. This is a rough probability,
    not an exact value.
    """
    import random
    from itertools import combinations

    pool = remaining_pool(seen)
    if len(pool) < hand_size:
        return {"pool": len(pool), "trials": 0, "odds": []}

    counter: Counter[str] = Counter()
    for _ in range(trials):
        hand = random.sample(pool, hand_size)
        best_name, best_chips = "高牌", -1
        for combo in combinations(hand, 5):
            result = evaluate(list(combo))
            chips = BASE_SCORE.get(result["name"], (0, 1))[0]
            if chips > best_chips:
                best_chips, best_name = chips, result["name"]
        counter[best_name] += 1

    odds = sorted(
        ({"hand": name, "prob": round(count / trials, 4)} for name, count in counter.items()),
        key=lambda x: -x["prob"],
    )
    return {
        "pool": len(pool),
        "seen": len([c for c in seen if parse(c)]),
        "trials": trials,
        "odds": odds,
    }


def _card_matches(card: str, calc: dict) -> bool:
    """按 calc 里的 suit / rank 条件判断这张牌算不算数。

    Check whether this card meets the suit/rank conditions in ``calc``.
    """
    parsed = parse(card)
    if parsed is None:
        return False
    rank_idx, suit_idx = parsed
    rank = RANKS[rank_idx]
    suit = SUITS[suit_idx]

    want_suit = calc.get("suit")
    if want_suit and suit != want_suit:
        return False

    want_rank = calc.get("rank")
    if want_rank is None:
        return True
    if want_rank == "face":
        return rank in "JQK"
    if want_rank == "even":
        # 用显式集合而不是 isdigit()：RANKS 是 "23456789TJQKA"，10 和 A 都不是
        # explicit sets, not isdigit(): RANKS has no digit characters for 10 or A
        # 数字字符，旧写法让 Even Steven 漏算 10、Odd Todd 漏算 A。 / the old code made Even Steven skip 10 and Odd Todd skip A
        return rank in "2468T"
    if want_rank == "odd":
        return rank in "A3579"
    if isinstance(want_rank, (list, tuple)):
        return rank in want_rank
    return rank == want_rank


def estimate_full(
    cards: list[str],
    jokers: list[str] | None = None,
    enhancements: dict[str, str] | None = None,
    hand: list[str] | None = None,
) -> dict:
    """把小丑牌和增强牌都算进去的得分估算。

    公式：``(基础筹码 + 牌面 + 增强 + 小丑加算) × (基础倍率 + 加算倍率) × 乘算倍率``

    Score estimate that includes jokers and enhanced cards.

    Formula: ``(base chips + card chips + enhancement + joker chips) * (base mult + added mult) * x mult``
    """
    result = evaluate(cards)
    base_chips, base_mult = BASE_SCORE.get(result["name"], (0, 1))

    chips = float(base_chips) + sum(card_chips(c) for c in cards)
    add_mult = 0.0
    x_mult = 1.0
    notes: list[str] = []

    # ---- 增强牌 / enhanced cards
    if enhancements:
        from .enhancement import augment_scores

        aug = augment_scores(cards, enhancements)
        chips += aug["chips"]
        add_mult += aug["mult"]
        x_mult *= aug["x_mult"]
        notes.extend(aug["notes"])

    # ---- 小丑牌 / jokers
    from .balatro import joker_info

    jokers = jokers or []
    for name in jokers:
        info = joker_info(name)
        calc = info.get("calc") if info else None
        if not calc:
            continue
        if "hands" in calc and result["name"] not in calc["hands"]:
            continue
        if "max_cards" in calc and len(cards) > calc["max_cards"]:
            continue

        chips += float(calc.get("chips", 0))
        add_mult += float(calc.get("mult", 0))
        x_mult *= float(calc.get("x_mult", 1.0))
        if calc.get("per_joker_mult"):
            add_mult += float(calc["per_joker_mult"]) * len(jokers)

        if calc.get("in_hand") and hand:
            for card in hand:
                if _card_matches(card, calc):
                    x_mult *= float(calc.get("per_card_x", 1.0))
        else:
            for card in cards:
                if not _card_matches(card, calc):
                    continue
                chips += float(calc.get("per_card_chips", 0))
                add_mult += float(calc.get("per_card_mult", 0))
                x_mult *= float(calc.get("per_card_x", 1.0))

    total_mult = base_mult + add_mult
    score = int(round(chips * total_mult * x_mult))
    return {
        "hand": result["name"],
        "chips": int(round(chips)),
        "mult": round(total_mult, 2),
        "x_mult": round(x_mult, 2),
        "score": score,
        "cards": list(cards),
        "notes": notes,
    }


def best_scores(
    hand: list[str],
    n: int = 3,
    jokers: list[str] | None = None,
    enhancements: dict[str, str] | None = None,
) -> list[dict]:
    """挑出得分最高的几种打法（已计入小丑牌和增强牌）。

    先枚举所有 1~5 张组合、算**实际得分**，再按牌型去重。不能先去重再算分：
    同一种牌型里，换一张点数更高的牌可能多几十分（四条 AS AH AD AC KS 和
    AS AH AD AC KH 概率一样但分不同），先去重会丢掉更优解。

    Pick the highest-scoring plays, jokers and enhancements included.

    Enumerate every 1-5 card combination, compute the **actual score**, then dedupe
    by hand type. Deduping first would be wrong: within one hand type, swapping in
    a higher rank can be worth dozens of points (four of a kind AS AH AD AC KS and
    AS AH AD AC KH are equally likely but score differently), so the better line
    would be dropped.
    """
    from itertools import combinations

    cards = [c for c in hand if parse(c)]
    if not cards:
        return []

    scored: list[dict] = []
    for size in range(1, min(5, len(cards)) + 1):
        for combo in combinations(cards, size):
            scored.append(estimate_full(list(combo), jokers, enhancements, hand=cards))

    scored.sort(key=lambda x: -x["score"])

    out: list[dict] = []
    seen: set[str] = set()
    for item in scored:
        if item["hand"] in seen:
            continue
        seen.add(item["hand"])
        item["rank"] = len(out) + 1
        item["note"] = _play_note(item)
        out.append(item)
        if len(out) >= n:
            break
    return out


def keep_advice(hand: list[str]) -> dict:
    """Balatro 不只是「这手打什么」，还要「哪些牌值得留着等成型」。

    In Balatro it is not only about what to play now, but also which cards are
    worth keeping for a future hand.
    """
    from collections import Counter

    cards = [c for c in hand if parse(c)]
    if not cards:
        return {"keep": [], "reason": "没有可用的牌", "target": None}

    suits = Counter(SUITS[parse(c)[1]] for c in cards)
    ranks = Counter(RANKS[parse(c)[0]] for c in cards)

    for suit, count in suits.most_common():
        if count >= 3:
            keep = [c for c in cards if SUITS[parse(c)[1]] == suit]
            return {
                "keep": keep,
                "reason": f"{SUIT_NAME[suit]}已握 {count} 张，只差 {5 - count} 张就是同花",
                "target": "同花",
            }

    for rank, count in ranks.most_common():
        if count >= 2:
            keep = [c for c in cards if RANKS[parse(c)[0]] == rank]
            target = "三条"
            return {
                "keep": keep,
                "reason": f"{RANK_NAME[rank]} 有 {count} 张，再摸一张就是三条",
                "target": target,
            }

    return {"keep": [], "reason": "还没有成型的苗头，优先弃掉散牌换牌", "target": None}


def suggest(cards: list[str]) -> str:
    """给一句简单的组牌建议（Balatro 里选哪几张打出去）。

    Give one short line of advice on which cards to play in Balatro.
    """
    result = evaluate(cards)
    name = result["name"]
    if name in ("皇家同花顺", "同花顺", "四条", "葫芦", "同花", "顺子"):
        return f"已经成型：{name}，直接打出去"
    if name == "三条":
        return "三条在手，可以再凑葫芦或四条，也可以直接打三条"
    if name == "两对":
        return "两对，打出去能稳拿分；想追葫芦就等一张"
    if name == "对子":
        return "对子，可以继续追三条或两对"
    return "散牌，优先追同花或顺子"
