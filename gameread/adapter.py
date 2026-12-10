"""游戏适配器基类与注册表。

新增一个游戏 = 新建 games/xxx.py，继承 GameAdapter，用 @register("名字") 注册。
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any

import numpy as np

from .config import PROJECT_ROOT, TEMPLATE_DIR
from .schema import GameState
from .utils import deep_merge

logger = logging.getLogger(__name__)

_REGISTRY: dict[str, type["GameAdapter"]] = {}


def register(name: str):
    """装饰器：把适配器类登记到注册表，``name`` 就是命令行/界面里的名字。"""

    def deco(cls: type["GameAdapter"]) -> type["GameAdapter"]:
        """把适配器类登记到注册表，并记下它的名字。"""
        cls.name = name
        _REGISTRY[name] = cls
        return cls

    return deco


def available() -> list[str]:
    """已注册的适配器名（排序后），用于命令行补全和界面下拉框。"""
    return sorted(_REGISTRY)


def create(name: str, config: dict | None = None) -> "GameAdapter":
    """按名字创建适配器；名字不存在时抛 ``KeyError`` 并列出可选项。"""
    if name not in _REGISTRY:
        raise KeyError(f"没有名为 {name!r} 的适配器，可选: {available()}")
    return _REGISTRY[name](config)


def get_class(name: str) -> type["GameAdapter"]:
    """拿到适配器类（不实例化），用于读默认配置。"""
    if name not in _REGISTRY:
        raise KeyError(f"没有名为 {name!r} 的适配器，可选: {available()}")
    return _REGISTRY[name]


def region_px(
    region: dict | None, width: int, height: int
) -> tuple[int, int, int, int] | None:
    """把配置里的归一化区域 {x,y,w,h}（0~1）换成像素 (x,y,w,h)。"""
    if not region:
        return None
    return (
        int(region["x"] * width),
        int(region["y"] * height),
        int(region["w"] * width),
        int(region["h"] * height),
    )


class GameAdapter:
    """所有游戏适配器的基类。

    约定：
    - ``read(frame)`` 必须是纯函数式读取，不修改 frame。
    - 读取不可信时返回 ``state.ok = False``，不要抛异常（异常只用于程序错误）。
    """

    name = "base"
    #: 子类覆盖，作为默认配置
    default_config: dict[str, Any] = {}

    def __init__(self, config: dict | None = None):
        """合并默认配置和用户配置，并做一次配置校验（问题只记日志，不阻止启动）。"""
        self.config = deep_merge(copy.deepcopy(self.default_config), config or {})
        self.template_dir = self._template_dir()
        #: 配置校验发现的问题（不抛异常，只记录，避免一个笔误就让程序起不来）
        self.config_errors: list[str] = self._validate_config()

    def _validate_config(self) -> list[str]:
        """按模式校验合并后的配置，问题写进日志并留给上层展示。"""
        try:
            from .config_schema import validate_config
        except ImportError:  # pragma: no cover - 循环导入时的兜底
            return []
        ok, errors = validate_config(self.config, self.name)
        if not ok:
            logger.warning(
                "%s 的配置有 %d 处可疑：\n%s",
                self.name,
                len(errors),
                "\n".join(f"  - {e}" for e in errors),
            )
        return errors

    def _template_dir(self):
        """决定模板目录：配置项 ``templates`` 优先，缺省用适配器名。

        ``templates`` 支持三种写法，按顺序尝试：

        1. 绝对路径，直接用；
        2. 相对项目根目录**且真实存在**的路径（例如 ``tests/samples``）——
           这样生成样例时不必写死本机绝对路径；
        3. 否则当作 ``templates/`` 下的子目录名。
        """
        sub = self.config.get("templates", self.name)
        candidate = Path(str(sub))
        if candidate.is_absolute():
            return candidate
        from_root = PROJECT_ROOT / candidate
        if from_root.is_dir():
            return from_root
        return TEMPLATE_DIR / candidate

    def read(self, frame: np.ndarray) -> GameState:  # pragma: no cover - 抽象
        """读一帧，返回统一的状态结构。子类必须实现。

        两种失败要区分开：识别不可信（画面糊了、没标定）返回 ``ok=False``；
        程序写错了才抛异常。
        """
        raise NotImplementedError

    def close(self) -> None:
        """释放资源（视频源、引擎进程等），默认什么都不做。"""
        pass

    # ------------------------------------------------------------------ 工具
    def _state(self, frame: np.ndarray) -> GameState:
        h, w = frame.shape[:2]
        return GameState(game=self.name, frame_size=(w, h))
