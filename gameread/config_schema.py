"""配置模式与校验。

设计取舍：模式**从适配器的 ``default_config`` 自动推导**，只在这张表里手工补
数值范围和枚举。这样新增/改名一个配置项时，模式会自动跟上，不会出现「代码改了
配置项、schema 忘了改，于是合法配置被判成非法」这种最难查的问题。

想加范围限制就在 :data:`CONSTRAINTS` 里补一条；没写的字段只做类型校验。

Config schema and validation.

Trade-off: the schema is **derived from the adapter's ``default_config``**; only
numeric ranges and enums are added by hand in the tables below. A new or renamed
option therefore picks up its schema automatically, which rules out the nastiest
kind of bug: the code changed an option, the schema did not follow, and a valid
config was rejected.

Add a range limit in :data:`CONSTRAINTS`; fields left out only get a type check.
"""

from __future__ import annotations

from typing import Any

from . import adapter as adapter_mod
from .utils import validate_config as _validate

#: 所有游戏共用的字段说明与限制
#: field docs and limits shared by every game
COMMON_CONSTRAINTS: dict[str, dict[str, Any]] = {
    "window": {"type": "string"},
    "backend": {
        "type": "string",
        "enum": ["auto", "dxcam", "mss", "pillow", "file"],
    },
    "templates": {"type": "string"},
    "template_min_score": {
        "type": "number",
        "min": 0.0,
        "max": 1.0,
    },
    "occupied_threshold": {
        # None 表示"自动找最大间隔"，所以允许 null
        # None means "find the largest gap automatically", so null is allowed
        "type": "number",
        "min": 0.0,
        "max": 1.0,
        "nullable": True,
    },
    "patch_ratio": {"type": "number", "min": 0.3, "max": 1.0},
    "expand": {"type": "number", "min": 0.0, "max": 0.5},
    "out_size": {"type": "array", "items": {"type": "integer", "min": 64, "max": 8192}},
    "areas": {"type": "object", "regions": True},
    "ocr": {"type": "boolean"},
    # 自动定位棋盘的参数，见 board_detect.DETECT_DEFAULTS
    # auto-detection tunables, see board_detect.DETECT_DEFAULTS
    "detect": {
        "type": "object",
        "properties": {
            "min_area_ratio": {"type": "number", "min": 0.001, "max": 0.9},
            "max_candidates": {"type": "integer", "min": 1, "max": 50},
            "zooms": {"type": "array", "items": {"type": "number", "min": 0.1, "max": 4.0}},
        },
    },
}

#: 各游戏特有的限制
#: limits specific to each game
CONSTRAINTS: dict[str, dict[str, dict[str, Any]]] = {
    "gomoku": {
        "board_size": {"type": "integer", "min": 5, "max": 25},
        "black_delta": {"type": "number", "min": 1.0, "max": 120.0},
        "white_delta": {"type": "number", "min": 1.0, "max": 120.0},
        "min_gap": {"type": "number", "min": 1.0, "max": 80.0},
        "empty_margin": {"type": "number", "min": 0.0, "max": 0.45},
        "allow_empty_board": {"type": "boolean"},
        # 五子棋的模板目录默认跟着围棋走，这里不额外限制
        # gomoku follows the go template directory by default, so no extra limit
        "quad": {"type": "array", "nullable": True},
    },
    "go": {
        "board_size": {"type": "integer", "enum": [9, 13, 19]},
        "black_delta": {"type": "number", "min": 1.0, "max": 120.0},
        "white_delta": {"type": "number", "min": 1.0, "max": 120.0},
        "min_gap": {"type": "number", "min": 1.0, "max": 80.0},
        "empty_margin": {"type": "number", "min": 0.0, "max": 0.45},
        "allow_empty_board": {"type": "boolean"},
        "quad": {"type": "array", "nullable": True},
    },
    "xiangqi": {
        "board_rows": {"type": "integer", "min": 2, "max": 30},
        "board_cols": {"type": "integer", "min": 2, "max": 30},
        "turn": {"type": "string", "enum": ["w", "b"]},
        "quad": {"type": "array", "nullable": True},
    },
    "chess": {
        "board_rows": {"type": "integer", "min": 2, "max": 30},
        "board_cols": {"type": "integer", "min": 2, "max": 30},
        "turn": {"type": "string", "enum": ["w", "b"]},
        "checker": {"type": "boolean"},
        "quad": {"type": "array", "nullable": True},
    },
    "mahjong_soul": {
        "hand_slots": {"type": "integer", "min": 1, "max": 30},
        "river_rows": {"type": "integer", "min": 1, "max": 12},
        "river_cols": {"type": "integer", "min": 1, "max": 12},
        "tile_aspect": {"type": "number", "min": 0.3, "max": 1.5},
        "tight_crop": {"type": "boolean"},
        "require_four_rivers": {"type": "boolean"},
        "fingerprint_size": {"type": "integer", "min": 1, "max": 64},
    },
    "hearthstone": {
        "hand_slots": {"type": "integer", "min": 1, "max": 30},
        "board_slots": {"type": "integer", "min": 1, "max": 30},
    },
    "balatro": {
        "hand_slots": {"type": "integer", "min": 1, "max": 30},
        "joker_slots": {"type": "integer", "min": 1, "max": 30},
    },
}

#: 允许为 null 的字段（值为 None 表示"还没标定/用自动值"，跳过校验）
#: fields allowed to be null; None means "not calibrated / use the automatic
#: value", so the check is skipped
_NULLABLE_KEYS = {"quad", "occupied_threshold", "turn", "region", "window"}


def _spec_from_default(key: str, default: Any) -> dict[str, Any]:
    """按默认值的类型推断一个最小模式。

    Infer a minimal schema from the type of the default value.
    """
    if default is None:
        return {"nullable": True}
    if isinstance(default, bool):
        return {"type": "boolean"}
    if isinstance(default, int):
        return {"type": "integer"}
    if isinstance(default, float):
        return {"type": "number"}
    if isinstance(default, str):
        return {"type": "string"}
    if isinstance(default, list):
        return {"type": "array"}
    if isinstance(default, dict):
        return {"type": "object"}
    return {}


def build_schema(game: str) -> dict[str, Any] | None:
    """生成某个游戏的完整配置模式；未知游戏返回 None（不校验）。

    Build the full config schema for one game; unknown games return None so they
    are not validated.
    """
    try:
        cls = adapter_mod.get_class(game)
    except KeyError:
        return None

    schema: dict[str, Any] = {}
    for key, default in cls.default_config.items():
        schema[key] = _spec_from_default(key, default)

    for key, spec in COMMON_CONSTRAINTS.items():
        schema.setdefault(key, {}).update(spec)
    for key, spec in CONSTRAINTS.get(game, {}).items():
        schema.setdefault(key, {}).update(spec)

    return schema


#: 兼容旧接口：静态模式表（内容按需生成）
#: legacy interface: the static schema table (its content is generated on demand)
def get_schema(game: str) -> dict[str, Any] | None:
    """获取指定游戏的配置模式。

    Get the config schema of the given game.
    """
    return build_schema(game)


def _validate_region(region: Any, path: str) -> list[str]:
    """校验一块归一化区域 {x,y,w,h} 是否落在 0~1 且宽高为正。

    Validate one normalized {x,y,w,h} region: coordinates in 0~1 and a positive
    width and height.
    """
    if not isinstance(region, dict):
        return [f"区域格式错误: {path} 应为 {{x, y, w, h}} 字典"]
    errors: list[str] = []
    for key in ("x", "y"):
        if key in region and isinstance(region[key], (int, float)):
            if not 0.0 <= float(region[key]) <= 1.0:
                errors.append(f"区域坐标越界: {path}.{key}={region[key]} 应在 0~1")
    for key in ("w", "h"):
        if key in region and isinstance(region[key], (int, float)):
            if not 0.0 < float(region[key]) <= 1.0:
                errors.append(f"区域尺寸非法: {path}.{key}={region[key]} 应在 (0, 1]")
    return errors


def validate_config(config: dict, game: str) -> tuple[bool, list[str]]:
    """验证配置是否符合该游戏的模式。

    返回 ``(是否通过, 错误信息列表)``。未知游戏一律通过——不该因为没登记模式
    就拦住用户。

    Validate a config against the schema for this game.

    Returns ``(passed, errors)``. Unknown games always pass: a missing schema
    should never block the user.
    """
    schema = build_schema(game)
    if not schema:
        return True, []

    # 值为 None 表示"没设置/用自动值"（见 _NULLABLE_KEYS），跳过类型检查
    # None means "not set / use the automatic value" (see _NULLABLE_KEYS), so the
    # type check is skipped
    config_for_check = {k: v for k, v in config.items() if v is not None}
    errors = _validate(config_for_check, schema)

    # 区域类字段单独做归一化范围检查
    # area fields get their own normalized-range check
    for key, spec in schema.items():
        if spec.get("regions") and config.get(key) is not None:
            areas = config[key]
            if not isinstance(areas, dict):
                errors.append(f"区域集合格式错误: {key} 应为字典")
                continue
            for area_name, region in areas.items():
                errors.extend(_validate_region(region, f"{key}.{area_name}"))

    return len(errors) == 0, errors


def format_errors(errors: list[str]) -> str:
    """把校验错误拼成一段便于展示的文本。

    Join the validation errors into one block of text that is easy to display.
    """
    if not errors:
        return ""
    return "\n".join(f"  - {e}" for e in errors)
