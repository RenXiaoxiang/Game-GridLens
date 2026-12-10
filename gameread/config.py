"""配置加载。

配置就是一个 JSON 文件，结构完全自由，由各游戏适配器自己解释。
这里只负责：查找文件、深合并默认值、解析相对路径。

Config loading.

A config is just a JSON file whose structure is free-form and interpreted by
each game adapter. This module only locates the file, deep-merges the defaults
and resolves relative paths.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from .utils import deep_merge, get_project_root

PROJECT_ROOT = get_project_root()
CONFIG_DIR = PROJECT_ROOT / "configs"
TEMPLATE_DIR = PROJECT_ROOT / "templates"


def load_config(path: str | Path | None, defaults: dict | None = None) -> dict:
    """加载配置。

    ``path`` 可以是绝对路径、相对当前目录的路径，或者 configs/ 下的文件名
    （可省略 .json 后缀）。传 None 则只返回 defaults 的深拷贝。

    Load a config.

    ``path`` may be absolute, relative to the current directory, or a file name
    under configs/ (the .json suffix is optional). Passing None returns a deep
    copy of ``defaults`` only.
    """
    cfg: dict[str, Any] = copy.deepcopy(defaults or {}) if defaults else {}
    if path is None:
        return cfg

    p = Path(path)
    if not p.exists() and not p.is_absolute():
        candidate = CONFIG_DIR / p
        if not candidate.suffix:
            candidate = candidate.with_suffix(".json")
        if candidate.exists():
            p = candidate
    if not p.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")

    with open(p, "r", encoding="utf-8") as fh:
        user = json.load(fh)
    return deep_merge(cfg, user)


def load_config_with_validation(
    path: str | Path | None, game: str, defaults: dict | None = None
) -> tuple[dict, list[str]]:
    """加载配置并验证格式。

    Args:
        path: 配置文件路径
        game: 游戏名称
        defaults: 默认配置

    Returns:
        (配置字典, 错误信息列表)

    Load a config and validate its format.

    Args:
        path: config file path
        game: game name
        defaults: default config

    Returns:
        (config dict, error list)
    """
    from .config_schema import validate_config

    config = load_config(path, defaults)
    ok, errors = validate_config(config, game)
    return config, errors


def resolve_path(path: str | Path, base: Path = PROJECT_ROOT) -> Path:
    """相对路径按项目根目录展开，绝对路径原样返回。

    Resolve a relative path against the project root; absolute paths are
    returned unchanged.
    """
    p = Path(path)
    return p if p.is_absolute() else (base / p)


def save_config(path: str | Path, cfg: dict) -> Path:
    """把配置（通常是标定结果）写成 JSON，父目录不存在会自动建。

    **原子写入**：先写同目录下的 ``*.tmp``，落盘并 fsync 之后再 ``os.replace``
    换过去。以前的写法是直接 ``open(p, "w")`` 截断原文件再 dump——写到一半崩溃、
    断电、或磁盘满，就地留下半截 JSON，下次启动读不出来，用户配置全丢。

    Write a config (usually a calibration result) as JSON, creating parent
    directories.

    **Atomic write**: write ``*.tmp`` next to the target, fsync it, then
    ``os.replace`` it into place. The old code truncated the file with
    ``open(p, "w")`` and dumped into it, so a crash, power loss or full disk
    mid-write left half a JSON file behind, unreadable on the next start and the
    user's config lost for good.
    """
    p = Path(path)
    if not p.is_absolute():
        p = CONFIG_DIR / p
    if not p.suffix:
        p = p.with_suffix(".json")
    p.parent.mkdir(parents=True, exist_ok=True)

    tmp = p.with_name(p.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)  # 同分区上的原子替换 / atomic on the same filesystem
    except BaseException:
        # 失败时不要留下半截临时文件
        # never leave a half-written temp file behind on failure
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return p
