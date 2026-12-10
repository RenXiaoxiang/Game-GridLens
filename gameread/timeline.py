"""时间线：把逐帧识别结果聚合成「局面快照 + 事件」。

单帧识别有两个天然问题：
1. 抖动——动画期间会读到半张牌/半个棋子；
2. 没有历史——只看一帧不知道刚刚发生了什么。

所以这里做两件事：
- **去抖**：连续 N 帧状态一致才提交成快照；
- **差分**：相邻快照对比，推出「落子 / 移动 / 吃子 / 打牌 / 摸牌」这类事件。

Timeline: aggregate per-frame recognition into position snapshots and events. A single
frame has two natural problems: jitter (half-drawn cards or pieces are read
mid-animation) and no history (one frame says nothing about what just happened). So this
module debounces -- a snapshot is committed only after N identical frames -- and then
diffs adjacent snapshots to infer events such as place, move, capture, draw or discard.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .schema import GameState

_PLAYER = {"w": "白方", "b": "黑方"}


@dataclass
class Snapshot:
    """一次「稳定下来」的局面快照。

    A position snapshot taken once the picture settled.
    """

    index: int
    t: float
    state: GameState
    signature: tuple


@dataclass
class Event:
    """两个相邻快照之间的差异，翻译成一句人话。

    ``kind`` 取 place / move / capture / remove / change / draw / discard /
    swap / hand_change。

    The difference between two adjacent snapshots, phrased as one readable sentence.
    ``kind`` is one of place, move, capture, remove, change, draw, discard, swap or
    hand_change.
    """

    kind: str
    t: float
    detail: str
    payload: dict[str, Any] = field(default_factory=dict)
    before: Snapshot | None = None
    after: Snapshot | None = None


def signature(state: GameState) -> tuple:
    """用来判断「画面有没有变化」的摘要。

    A digest used to tell whether the picture changed.
    """
    if state.board:
        return ("board", tuple(tuple(row) for row in state.board))
    hand = state.extra.get("hand")
    if isinstance(hand, list):
        return ("hand", tuple(hand))
    if "hand_count" in state.extra or "minion_count" in state.extra:
        return ("counts", state.extra.get("hand_count"), state.extra.get("minion_count"))
    return ("items", tuple(sorted(d.label for d in state.items)))


def square_name(game: str, r: int, c: int, piece: str = "") -> str:
    """把行列坐标转成中国人习惯的叫法。

    象棋：红方路数从右往左数（9-c），黑方从左往右（c+1），线数同理两侧不同。

    Turn row/column coordinates into the names Chinese players use. For xiangqi, red
    files count right to left (9-c) and black files left to right (c+1); ranks likewise
    differ per side.
    """
    if game == "chess":
        files = "abcdefgh"
        if 0 <= r < 8 and 0 <= c < 8:
            return f"{files[c]}{8 - r}"
        return f"({r},{c})"
    if game == "xiangqi":
        if piece and piece.isupper():
            return f"{9 - c}路{10 - r}线"
        return f"{c + 1}路{r + 1}线"
    if game == "go":
        letters = "ABCDEFGHJKLMNOPQRST"
        col = letters[c] if c < len(letters) else str(c + 1)
        return f"{col}{19 - r}"
    return f"({r},{c})"


def _board_diff(before: list[list[str]], after: list[list[str]]):
    removed, added, changed = [], [], []
    for r in range(min(len(before), len(after))):
        for c in range(min(len(before[r]), len(after[r]))):
            b, a = before[r][c], after[r][c]
            if b == a:
                continue
            if b != "." and a == ".":
                removed.append((r, c, b))
            elif b == "." and a != ".":
                added.append((r, c, a))
            else:
                changed.append((r, c, b, a))
    return removed, added, changed


def detect_event(before: Snapshot, after: Snapshot) -> Event | None:
    """对比两个快照，推出发生了什么；没有可描述的变化返回 None。

    棋盘类看盘面差分（落子/走子/吃子/提子），卡牌类看手牌多重集差分
    （摸牌/打牌/交换），其余退化成手牌数变化。

    Diff two snapshots and describe what happened; return None when there is nothing to
    report. Board games are compared cell by cell (place, move, capture, remove), card
    games by hand multiset (draw, discard, swap), everything else by hand count.
    """
    game = after.state.game
    bb, ab = before.state.board, after.state.board

    if bb and ab and len(bb) == len(ab):
        removed, added, changed = _board_diff(bb, ab)
        if changed and not removed and not added:
            r, c, b, a = changed[0]
            return Event(
                kind="change", t=after.t,
                detail=f"{square_name(game, r, c, a)} 的棋子从「{b}」变成了「{a}」",
                payload={"from": [r, c, b], "to": [r, c, a]},
                before=before, after=after,
            )
        if not removed and not added:
            return None
        if len(added) == 1 and len(removed) == 1:
            (r0, c0, b0), (r1, c1, a1) = removed[0], added[0]
            return Event(
                kind="move", t=after.t,
                detail=(
                    f"{square_name(game, r0, c0, b0)} 的「{b0}」走到 "
                    f"{square_name(game, r1, c1, a1)}"
                ),
                payload={"piece": b0, "from": [r0, c0], "to": [r1, c1]},
                before=before, after=after,
            )
        if len(added) == 1 and len(removed) >= 2:
            r1, c1, a1 = added[0]
            mover = next((x for x in removed if x[2].upper() == a1.upper()), None)
            captured = [x for x in removed if x is not mover]
            if mover:
                detail = (
                    f"{square_name(game, mover[0], mover[1], a1)} 的「{a1}」"
                    f"吃掉 {square_name(game, r1, c1, a1)} 的「{captured[0][2]}」"
                    if captured else f"{square_name(game, r1, c1, a1)} 出现「{a1}」"
                )
            else:
                detail = f"{square_name(game, r1, c1, a1)} 出现「{a1}」"
            return Event(
                kind="capture", t=after.t, detail=detail,
                payload={"to": [r1, c1], "piece": a1,
                         "captured": [[r, c, p] for r, c, p in captured]},
                before=before, after=after,
            )
        if len(added) == 1 and not removed:
            r1, c1, a1 = added[0]
            return Event(
                kind="place", t=after.t,
                detail=f"{square_name(game, r1, c1, a1)} 落下「{a1}」",
                payload={"to": [r1, c1], "piece": a1},
                before=before, after=after,
            )
        if len(removed) >= 1 and not added:
            names = "、".join(square_name(game, r, c, p) for r, c, p in removed)
            return Event(
                kind="remove", t=after.t,
                detail=f"{names} 的棋子被提掉",
                payload={"removed": [[r, c, p] for r, c, p in removed]},
                before=before, after=after,
            )

    bh = before.state.extra.get("hand")
    ah = after.state.extra.get("hand")
    if isinstance(bh, list) and isinstance(ah, list) and bh != ah:
        added_cards = list((Counter(ah) - Counter(bh)).elements())
        removed_cards = list((Counter(bh) - Counter(ah)).elements())
        if added_cards and not removed_cards:
            return Event(
                kind="draw", t=after.t,
                detail=f"摸到 {' '.join(added_cards)}",
                payload={"drew": added_cards},
                before=before, after=after,
            )
        if removed_cards and not added_cards:
            return Event(
                kind="discard", t=after.t,
                detail=f"打出 {' '.join(removed_cards)}",
                payload={"discarded": removed_cards},
                before=before, after=after,
            )
        if added_cards and removed_cards:
            return Event(
                kind="swap", t=after.t,
                detail=f"打出 {' '.join(removed_cards)}，摸到 {' '.join(added_cards)}",
                payload={"drew": added_cards, "discarded": removed_cards},
                before=before, after=after,
            )

    bc, ac = before.state.extra.get("hand_count"), after.state.extra.get("hand_count")
    if bc is not None and ac is not None and bc != ac:
        delta = ac - bc
        return Event(
            kind="hand_change", t=after.t,
            detail=f"手牌数 {bc} → {ac}（{'+' if delta > 0 else ''}{delta}）",
            payload={"before": bc, "after": ac},
            before=before, after=after,
        )
    return None


class Timeline:
    """把状态流变成快照流 + 事件流。

    Turn a stream of states into a stream of snapshots and events.
    """

    def __init__(self, stable_frames: int = 2):
        """``stable_frames`` 是「连续几帧一致才提交」的阈值（至少 1）。

        ``stable_frames`` is how many consecutive identical frames are required before
        committing (at least 1).
        """
        self.stable_frames = max(1, int(stable_frames))
        self.snapshots: list[Snapshot] = []
        self.events: list[Event] = []
        self.skipped = 0
        self._pending_sig: tuple | None = None
        self._pending_count = 0
        self._pending_state: GameState | None = None
        self._pending_t = 0.0

    @property
    def last(self) -> Snapshot | None:
        """最近一次提交的快照；还没有快照时返回 None。

        The most recently committed snapshot; None before the first one.
        """
        return self.snapshots[-1] if self.snapshots else None

    def push(self, state: GameState, t: float = 0.0) -> Event | None:
        """喂一帧识别结果，返回因此产生的事件（还没有就返回 None）。

        连续 ``stable_frames`` 帧签名一致才算稳定，避免抓到动画中间态。

        Feed one recognition result and return the event it produced, or None. A
        position counts as stable after ``stable_frames`` identical signatures, which
        keeps mid-animation frames out.
        """
        if not state.ok:
            self.skipped += 1
            return None

        sig = signature(state)
        if sig == self._pending_sig:
            self._pending_count += 1
        else:
            self._pending_sig = sig
            self._pending_count = 1
            self._pending_state = state
            self._pending_t = t

        if self._pending_count < self.stable_frames:
            return None
        if self._pending_state is None:
            return None

        previous = self.last
        if previous is not None and previous.signature == sig:
            return None

        snapshot = Snapshot(index=len(self.snapshots), t=self._pending_t,
                            state=self._pending_state, signature=sig)
        self.snapshots.append(snapshot)

        event = None
        if previous is not None:
            event = detect_event(previous, snapshot)
            if event is not None:
                self.events.append(event)
        return event

    # ------------------------------------------------------------------ 汇总 / Summary
    def summary(self) -> dict:
        """整体统计，用于 ``--timeline`` 的 JSON 输出。

        Overall statistics, used for the ``--timeline`` JSON output.
        """
        return {
            "snapshots": len(self.snapshots),
            "events": len(self.events),
            "skipped_frames": self.skipped,
            "timeline": [
                {"t": round(e.t, 2), "kind": e.kind, "detail": e.detail}
                for e in self.events
            ],
        }


def player_name(turn: str | None) -> str:
    """把 ``"w"`` / ``"b"`` 翻成中文名；未知返回「未知方」。

    Map ``"w"`` / ``"b"`` to the Chinese side name; unknown turns return an unknown-side
    label.
    """
    return _PLAYER.get(turn or "", "未知方")
