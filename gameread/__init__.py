"""gameread —— 纯图像读取游戏画面。

不读取任何游戏内存、不注入进程、不改数据包，只对屏幕像素做识别。
"""

from . import vision  # noqa: F401
from .adapter import available, create
from .schema import Detection, GameState

__version__ = "0.1.0"
__all__ = ["GameState", "Detection", "available", "create", "vision"]
