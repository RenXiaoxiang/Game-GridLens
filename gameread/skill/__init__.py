"""本地棋力模块。

目前包含：
- gomoku: 五子棋威胁评估与选点（纯算法，不需要引擎）

Local game-strength helpers: gomoku threats, poker hands, mahjong shanten, riichi scoring and opening books.
"""

from . import gomoku  # noqa: F401

__all__ = ["gomoku"]
