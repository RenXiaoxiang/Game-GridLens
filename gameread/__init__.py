"""gameread —— 纯图像读取游戏画面。

不读取任何游戏内存、不注入进程、不改数据包，只对屏幕像素做识别。
"""

from . import vision  # noqa: F401
from .adapter import available, create
from .schema import Detection, GameState

#: 版本号。**唯一来源**：界面标题、`--version`、exe 文件属性都从这里取
#: The version. **Single source of truth**: the window title, ``--version`` and the
#: exe file properties all read this.
__version__ = "0.2.0"
__all__ = ["GameState", "Detection", "available", "create", "vision", "__version__"]
