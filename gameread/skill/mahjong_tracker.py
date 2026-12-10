"""麻将多帧追踪：推断谁打了什么、谁碰/吃、自己摸到什么。

原理是「同一区域前后对比」——牌河只会变长，多出来的就是新打出的牌。
所以只要每回合识别一次，把四家牌河喂进来，就能还原出整局的出牌顺序。

区域约定（以自己为下方）：

    self  自己的牌河
    right 下家（右边）
    top   对家（上边）
    left  上家（左边）
"""

from __future__ import annotations

from collections import Counter

PLAYERS = ("self", "right", "top", "left")
WHO_CN = {"self": "自己", "right": "下家", "top": "对家", "left": "上家"}


def _diff(before: list[str], after: list[str]) -> list[str]:
    """多出来的牌（多重集差）。"""
    return list((Counter(after) - Counter(before)).elements())


class MahjongTracker:
    """把逐帧识别结果累加成「谁打了什么」的事件流。

    手牌/牌河做多重集差分来推断摸牌、打牌、副露。注意它跨局不会自动重置，
    切游戏时由界面重建实例。
    """

    def __init__(self) -> None:
        """初始化空的牌河/手牌状态。"""
        self.hand: list[str] = []
        self.rivers: dict[str, list[str]] = {p: [] for p in PLAYERS}
        self.melds: dict[str, list[str]] = {p: [] for p in PLAYERS}
        self.started = False
        self.events: list[dict] = []

    # ------------------------------------------------------------------ 喂数据
    def update(
        self,
        hand: list[str],
        rivers: dict[str, list[str]] | None = None,
        melds: dict[str, list[str]] | None = None,
    ) -> list[dict]:
        """喂一次识别结果，返回这一步发生的事件。"""
        rivers = rivers or {}
        melds = melds or {}
        new_events: list[dict] = []

        if not self.started:
            self.hand = list(hand)
            self.rivers = {p: list(rivers.get(p, [])) for p in PLAYERS}
            self.melds = {p: list(melds.get(p, [])) for p in PLAYERS}
            self.started = True
            return new_events

        # ---- 别人打牌：牌河变长
        for who in ("right", "top", "left"):
            added = _diff(self.rivers[who], rivers.get(who, self.rivers[who]))
            if added:
                new_events.append(
                    {"type": "discard", "who": who, "tiles": added,
                     "text": f"{WHO_CN[who]}打出 {' '.join(added)}"}
                )

        # ---- 自己打牌：牌河变长
        self_added = _diff(self.rivers["self"], rivers.get("self", self.rivers["self"]))
        # _diff(before, after) 返回「after 比 before 多的」，所以：
        hand_removed = _diff(hand, self.hand)  # 旧有今无 → 打出去的
        if self_added:
            new_events.append(
                {"type": "discard", "who": "self", "tiles": self_added,
                 "text": f"你打出 {' '.join(self_added)}"}
            )
        elif hand_removed:
            new_events.append(
                {"type": "discard", "who": "self", "tiles": hand_removed,
                 "text": f"你打出 {' '.join(hand_removed)}"}
            )

        # ---- 副露（碰/吃/杠）：副露区变长
        for who in PLAYERS:
            added = _diff(self.melds[who], melds.get(who, self.melds[who]))
            if added:
                new_events.append(
                    {"type": "meld", "who": who, "tiles": added,
                     "text": f"{WHO_CN[who]}副露 {' '.join(added)}"}
                )

        # ---- 自己摸牌：手牌变长且不是打牌
        hand_added = _diff(self.hand, hand)  # 新有旧无 → 摸到的
        if hand_added and not self_added:
            new_events.append(
                {"type": "draw", "who": "self", "tiles": hand_added,
                 "text": f"你摸到 {' '.join(hand_added)}"}
            )

        self.hand = list(hand)
        self.rivers = {p: list(rivers.get(p, self.rivers[p])) for p in PLAYERS}
        self.melds = {p: list(melds.get(p, self.melds[p])) for p in PLAYERS}
        self.events.extend(new_events)
        return new_events

    # ------------------------------------------------------------------ 查询
    def all_discards(self) -> list[str]:
        """四家牌河合在一起的全部弃牌。"""
        out: list[str] = []
        for p in PLAYERS:
            out.extend(self.rivers[p])
        return out

    def summary(self) -> dict:
        """给界面用的场况摘要（手牌数、各家牌河/副露张数）。"""
        return {
            "hand": len(self.hand),
            "discards": {p: len(self.rivers[p]) for p in PLAYERS},
            "melds": {p: len(self.melds[p]) for p in PLAYERS},
            "events": len(self.events),
        }

    def recent(self, n: int = 6) -> list[str]:
        """最近几条事件的文字描述。"""
        return [e["text"] for e in self.events[-n:]]
