"""游戏适配器基类与注册表。

新增一个游戏 = 新建 games/xxx.py，继承 GameAdapter，用 @register("名字") 注册。

Game adapter base class and registry.

Adding a game = create games/xxx.py, subclass GameAdapter and register it with
@register("name").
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
    """装饰器：把适配器类登记到注册表，``name`` 就是命令行/界面里的名字。

    Decorator that registers an adapter class under ``name``, the name used on
    the command line and in the GUI.
    """

    def deco(cls: type["GameAdapter"]) -> type["GameAdapter"]:
        """把适配器类登记到注册表，并记下它的名字。

        Register the adapter class and remember its name.
        """
        cls.name = name
        _REGISTRY[name] = cls
        return cls

    return deco


def available() -> list[str]:
    """已注册的适配器名（排序后），用于命令行补全和界面下拉框。

    Registered adapter names, sorted; used for shell completion and the GUI drop-down.
    """
    return sorted(_REGISTRY)


def create(name: str, config: dict | None = None) -> "GameAdapter":
    """按名字创建适配器；名字不存在时抛 ``KeyError`` 并列出可选项。

    Create an adapter by name; an unknown name raises ``KeyError`` listing the
    valid ones.
    """
    if name not in _REGISTRY:
        raise KeyError(f"没有名为 {name!r} 的适配器，可选: {available()}")
    return _REGISTRY[name](config)


def get_class(name: str) -> type["GameAdapter"]:
    """拿到适配器类（不实例化），用于读默认配置。

    Return the adapter class without instantiating it, e.g. to read defaults.
    """
    if name not in _REGISTRY:
        raise KeyError(f"没有名为 {name!r} 的适配器，可选: {available()}")
    return _REGISTRY[name]


def region_px(
    region: dict | None, width: int, height: int
) -> tuple[int, int, int, int] | None:
    """把配置里的归一化区域 {x,y,w,h}（0~1）换成像素 (x,y,w,h)。

    Convert a normalized {x,y,w,h} region from the config into pixel (x,y,w,h).
    """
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

    Base class for every game adapter.

    Rules:
    - ``read(frame)`` must read without side effects and must not modify frame.
    - Return ``state.ok = False`` when the reading is unreliable; raise only for
      programming errors.
    """

    name = "base"
    #: 子类覆盖，作为默认配置 / overridden by subclasses as the default config
    default_config: dict[str, Any] = {}

    def __init__(self, config: dict | None = None):
        """合并默认配置和用户配置，并做一次配置校验（问题只记日志，不阻止启动）。

        Merge the default and user config, then validate it; problems are only
        logged so a typo cannot block startup.
        """
        self.config = deep_merge(copy.deepcopy(self.default_config), config or {})
        self.template_dir = self._template_dir()
        #: 配置校验发现的问题（不抛异常，只记录，避免一个笔误就让程序起不来）
        #: problems found by config validation; only recorded, so a typo cannot
        #: keep the program from starting
        self.config_errors: list[str] = self._validate_config()

    def _validate_config(self) -> list[str]:
        """按模式校验合并后的配置，问题写进日志并留给上层展示。

        Validate the merged config against the schema; problems are logged and
        handed back for the caller to show.
        """
        try:
            from .config_schema import validate_config
        except ImportError:  # pragma: no cover - 循环导入时的兜底 / fallback for circular imports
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

        Decide the template directory: the ``templates`` option wins, otherwise
        the adapter name is used.

        ``templates`` is tried in this order:

        1. an absolute path, used as is;
        2. a path relative to the project root that really exists (e.g.
           ``tests/samples``), so sample generation need not hard-code a local
           absolute path;
        3. otherwise a sub-directory name under ``templates/``.
        """
        sub = self.config.get("templates", self.name)
        candidate = Path(str(sub))
        if candidate.is_absolute():
            return candidate
        from_root = PROJECT_ROOT / candidate
        if from_root.is_dir():
            return from_root
        return TEMPLATE_DIR / candidate

    def read(self, frame: np.ndarray) -> GameState:  # pragma: no cover - 抽象 / abstract
        """读一帧，返回统一的状态结构。子类必须实现。

        两种失败要区分开：识别不可信（画面糊了、没标定）返回 ``ok=False``；
        程序写错了才抛异常。

        Read one frame and return the unified state; subclasses must implement
        this.

        Keep the two failure modes apart: unreliable recognition (blurred frame,
        not calibrated) returns ``ok=False``; only programming errors raise.
        """
        raise NotImplementedError

    def set_quad(self, quad) -> None:
        """运行中更新棋盘四角。

        标定结果有时是"拿到第一帧之后"才有的（自动定位就是这样），而象棋/国象
        在 ``__init__`` 里就把 quad 交给了 ``GridBoardReader``，之后改 config
        不会生效。这里一并更新 reader，命令行才不用在构造前就知道四角。
        """
        self.config["quad"] = quad
        reader = getattr(self, "reader", None)
        if reader is not None and hasattr(reader, "quad"):
            reader.quad = quad

    def close(self) -> None:
        """释放资源（视频源、引擎进程等），默认什么都不做。

        Release resources (video source, engine processes); no-op by default.
        """
        pass

    # ------------------------------------------------------------------ 工具 / tools
    def _state(self, frame: np.ndarray) -> GameState:
        h, w = frame.shape[:2]
        return GameState(game=self.name, frame_size=(w, h))
