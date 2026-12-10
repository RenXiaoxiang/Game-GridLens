"""游戏适配器包。

导入这个包就会把所有适配器注册到注册表里。

Game adapter package. Importing it registers every adapter in the registry.
"""

from . import balatro, chess, go, gomoku, hearthstone, mahjong_soul, xiangqi  # noqa: F401
from .chesslike import BoardReading, GridBoardReader  # noqa: F401

__all__ = ["GridBoardReader", "BoardReading"]
