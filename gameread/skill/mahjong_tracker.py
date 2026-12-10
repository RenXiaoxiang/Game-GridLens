"""麻将多帧追踪：推断谁打了什么、谁碰/吃、自己摸到什么。

原理是「同一区域前后对比」——牌河只会变长，多出来的就是新打出的牌。
所以只要每回合识别一次，把四家牌河喂进来，就能还原出整局的出牌顺序。

区域约定（以自己为下方）：

    self  自己的牌河
    right 下家（右边）
    top   对家（上边）
    left  上家（左边）

Multi-frame mahjong tracking: infer who discarded what, who called, and what
you drew.

The trick is comparing the same region across frames: a river only grows, so the
extra tiles are the newly discarded ones. One recognition pass per turn over
the four rivers rebuilds the discard order of the whole game.

Region naming (you sit at the bottom):

    self  your own river
    right next player (right side)
    top   player across (top)
    left  previous player (left side)
"""

from __future__ import annotations

from collections import Counter

from ..i18n import t

PLAYERS = ("self", "right", "top", "left")
WHO_CN = {"self": "自己", "right": "下家", "top": "对家", "left": "上家"}

#: 座位 -> i18n key。事件文本要跟随界面语言，而 WHO_CN 是给数据/调试用的
#: seat -> i18n key; event text follows the UI language, WHO_CN stays for data/debug
WHO_KEY = {"self": "an.who_self", "right": "an.who_right",
           "top": "an.who_across", "left": "an.who_left"}


def who_label(who: str) -> str:
    """座位名按当前语言显示；未知座位原样返回。

    Seat name in the current language; unknown seats pass through.
    """
    key = WHO_KEY.get(who)
    return t(key) if key else who


def _diff(before: list[str], after: list[str]) -> list[str]:
    """多出来的牌（多重集差）。

    Tiles that appeared (multiset difference).
    """
    return list((Counter(after) - Counter(before)).elements())


class MahjongTracker:
    """把逐帧识别结果累加成「谁打了什么」的事件流。

    手牌/牌河做多重集差分来推断摸牌、打牌、副露。注意它跨局不会自动重置，
    切游戏时由界面重建实例。

    Accumulate per-frame recognitions into an event stream of who discarded what.

    Hands and rivers are diffed as multisets to infer draws, discards and calls.
    The tracker does not reset between games; the UI rebuilds it when switching.
    """

    def __init__(self) -> None:
        """初始化空的牌河/手牌状态。

        Initialize empty rivers and hand state.
        """
        self.hand: list[str] = []
        self.rivers: dict[str, list[str]] = {p: [] for p in PLAYERS}
        self.melds: dict[str, list[str]] = {p: [] for p in PLAYERS}
        self.started = False
        self.events: list[dict] = []

    # ------------------------------------------------------------------ 喂数据 / Feed data
    def update(
        self,
        hand: list[str],
        rivers: dict[str, list[str]] | None = None,
        melds: dict[str, list[str]] | None = None,
    ) -> list[dict]:
        """喂一次识别结果，返回这一步发生的事件。

        Feed one recognition result and return the events of this step.
        """
        rivers = rivers or {}
        melds = melds or {}
        new_events: list[dict] = []

        if not self.started:
            self.hand = list(hand)
            self.rivers = {p: list(rivers.get(p, [])) for p in PLAYERS}
            self.melds = {p: list(melds.get(p, [])) for p in PLAYERS}
            self.started = True
            return new_events

        # ---- 别人打牌：牌河变长 / another player discards: the river grows
        for who in ("right", "top", "left"):
            added = _diff(self.rivers[who], rivers.get(who, self.rivers[who]))
            if added:
                new_events.append(
                    {"type": "discard", "who": who, "tiles": added,
                     "text": t("mj.discard", who=who_label(who), tiles=" ".join(added))}
                )

        # ---- 自己打牌：牌河变长 / you discard: your river grows
        self_added = _diff(self.rivers["self"], rivers.get("self", self.rivers["self"]))
        # _diff(before, after) 返回「after 比 before 多的」，所以：
        # returns what is in after but not in before, so:
        hand_removed = _diff(hand, self.hand)  # 旧有今无 → 打出去的
        # gone since last frame -> discarded
        if self_added:
            new_events.append(
                {"type": "discard", "who": "self", "tiles": self_added,
                 "text": t("mj.you_discard", tiles=" ".join(self_added))}
            )
        elif hand_removed:
            new_events.append(
                {"type": "discard", "who": "self", "tiles": hand_removed,
                 "text": t("mj.you_discard", tiles=" ".join(hand_removed))}
            )

        # ---- 副露（碰/吃/杠）：副露区变长 / calls (pon/chi/kan): the meld area grows
        for who in PLAYERS:
            added = _diff(self.melds[who], melds.get(who, self.melds[who]))
            if added:
                new_events.append(
                    {"type": "meld", "who": who, "tiles": added,
                     "text": t("mj.meld", who=who_label(who), tiles=" ".join(added))}
                )

        # ---- 自己摸牌：手牌变长且不是打牌 / you draw: the hand grows and nothing was discarded
        hand_added = _diff(self.hand, hand)  # 新有旧无 → 摸到的 / new since last frame -> drawn
        if hand_added and not self_added:
            new_events.append(
                {"type": "draw", "who": "self", "tiles": hand_added,
                 "text": t("mj.you_draw", tiles=" ".join(hand_added))}
            )

        self.hand = list(hand)
        self.rivers = {p: list(rivers.get(p, self.rivers[p])) for p in PLAYERS}
        self.melds = {p: list(melds.get(p, self.melds[p])) for p in PLAYERS}
        self.events.extend(new_events)
        return new_events

    # ------------------------------------------------------------------ 查询 / Queries
    def all_discards(self) -> list[str]:
        """四家牌河合在一起的全部弃牌。

        All discards from the four rivers combined.
        """
        out: list[str] = []
        for p in PLAYERS:
            out.extend(self.rivers[p])
        return out

    def summary(self) -> dict:
        """给界面用的场况摘要（手牌数、各家牌河/副露张数）。

        State summary for the UI (hand size, river and meld counts per player).
        """
        return {
            "hand": len(self.hand),
            "discards": {p: len(self.rivers[p]) for p in PLAYERS},
            "melds": {p: len(self.melds[p]) for p in PLAYERS},
            "events": len(self.events),
        }

    def recent(self, n: int = 6) -> list[str]:
        """最近几条事件的文字描述。

        Text of the most recent events.
        """
        return [e["text"] for e in self.events[-n:]]
