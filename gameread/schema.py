"""统一识别结果数据结构。

设计原则
--------
1. 所有游戏适配器都返回同一个 :class:`GameState`，上层 CLI / 可视化 / 后续
   决策层只依赖这个结构，不依赖具体游戏。
2. 棋盘类游戏把盘面放进 ``board``（二维 list，空位用 ``"."``），同时尽量给出
   标准文本表示（``fen`` / ``sgf``），方便直接喂给现成引擎。
3. 非棋盘类目标（手牌、随从、按钮、提示）放进 ``items``。
4. ``ok=False`` 表示这一次读取不可信，上层应当丢弃而不是硬用。宁可报错也不要
   把错状态交给决策层——这是这类项目最常见的翻车原因。

Unified recognition result structure. Design rules: every game adapter returns the same
GameState, and the CLI / visualization / decision layers depend only on it, not on a
specific game; board games put the board in ``board`` (2-D list, "." for empty) and
provide a standard text form (``fen`` / ``sgf``) that engines accept; non-board targets
(hands, minions, buttons, prompts) go into ``items``; ``ok=False`` means this read is
untrustworthy and must be dropped rather than used -- handing a bad state to the
decision layer is the most common way these projects go wrong.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Detection:
    """一个被识别出来的目标。

    One recognized target.
    """

    label: str
    confidence: float = 1.0
    # 像素坐标 (x, y, w, h)，相对于整帧图像 / Pixel box (x, y, w, h) relative to the full frame
    box: tuple[int, int, int, int] | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """转成可 JSON 序列化的字典。

        Convert to a JSON-serializable dict.
        """
        return asdict(self)


@dataclass
class GameState:
    """一次识别的完整结果，所有游戏适配器的统一出口。

    上层（CLI / 界面 / 解说 / 决策）只依赖这个结构，不依赖具体游戏。
    ``ok=False`` 表示这次读取不可信，上层应当丢弃而不是硬用。

    The complete result of one recognition pass and the single exit point for all game
    adapters. Upper layers (CLI / UI / commentary / decisions) depend on this structure,
    not on a specific game. ``ok=False`` means the read is untrustworthy and should be
    dropped rather than used.
    """
    game: str
    frame_size: tuple[int, int] = (0, 0)
    timestamp: float = field(default_factory=time.time)

    # 棋盘类游戏：board[r][c]，"." 表示空 / Board games: board[r][c], "." means empty
    board: list[list[str]] | None = None
    # 标准文本表示：国际象棋 FEN / 中国象棋 FEN / 围棋 SGF 点位串
    # Standard text form: chess FEN / xiangqi FEN / go SGF point string
    fen: str | None = None
    # 当前该谁走："w" / "b" / None
    # Side to move: "w" / "b" / None
    turn: str | None = None

    # 非棋盘目标 / Non-board targets
    items: list[Detection] = field(default_factory=list)

    # 读取是否可信 / Whether this read is trustworthy
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    # 适配器自定义信息（牌河、宝牌、血量、耗时等）
    # Adapter-specific extras (discards, dora, health, timings)...
    extra: dict[str, Any] = field(default_factory=dict)

    def fail(self, reason: str) -> "GameState":
        """标记本次读取不可信，并记下原因；返回 self 便于链式调用。

        Mark this read as untrustworthy and record why; returns self for chaining.
        """
        self.ok = False
        self.errors.append(reason)
        return self

    def add(self, detection: Detection) -> "GameState":
        """追加一个识别目标；返回 self 便于链式调用。

        Append a recognized target; returns self for chaining.
        """
        self.items.append(detection)
        return self

    def to_dict(self) -> dict[str, Any]:
        """转成可 JSON 序列化的字典（``frame_size`` 元组变成列表）。

        Convert to a JSON-serializable dict (the ``frame_size`` tuple becomes a list).
        """
        data = asdict(self)
        data["frame_size"] = list(self.frame_size)
        return data


def box_center(box: tuple[int, int, int, int]) -> tuple[int, int]:
    """取矩形框 (x, y, w, h) 的中心点。

    Return the center point of an (x, y, w, h) box.
    """
    x, y, w, h = box
    return x + w // 2, y + h // 2


def iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """两个 (x, y, w, h) 框的交并比，用于去重。

    Intersection-over-union of two (x, y, w, h) boxes, used for deduplication.
    """
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    return inter / float(aw * ah + bw * bh - inter)
