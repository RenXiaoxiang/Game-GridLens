"""工具函数集：通用辅助功能。

这个模块集中放所有跨模块的工具函数，避免重复代码。

Utility functions: general helpers.

Every cross-module helper lives here so no code gets duplicated.
"""
from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any


def deep_merge(base: dict, override: dict) -> dict:
    """深合并两个字典。

    ``override`` 中的键会覆盖 ``base`` 中的同名键，
    如果两个值都是字典，则递归合并。

    Args:
        base: 基础字典
        override: 覆盖字典

    Returns:
        合并后的新字典

    Deep-merge two dicts.

    Keys in ``override`` win over ``base``, and when both values are dicts they
    are merged recursively.

    Returns a new dict; neither input is modified.
    """
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def get_project_root() -> Path:
    """获取项目根目录路径。

    假设此文件位于 gameread/utils.py，项目结构为：
        Game-GridLens/
            gameread/
                utils.py
            configs/
            templates/

    Returns:
        项目根目录的 Path 对象

    Return the project root path.

    Assumes this file is gameread/utils.py in the layout shown above.

    Returns the project root as a Path.
    """
    return Path(__file__).resolve().parent.parent


def setup_logging(level: int = logging.INFO, log_file: str | None = None) -> None:
    """配置日志系统。

    Args:
        level: 日志级别，默认 INFO
        log_file: 可选的日志文件路径，不指定则只输出到控制台

    Configure logging.

    ``level`` is the log level (INFO by default). ``log_file`` optionally adds a
    file handler; without it everything goes to the console only.
    """
    # 清除已存在的 handlers，避免重复
    # clear existing handlers so nothing is logged twice
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    # 日志格式：时间 模块名 级别 消息
    # format: time, module name, level, message
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)-7s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 控制台输出
    # console output
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # 文件输出（可选）
    # file output (optional)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    root_logger.setLevel(level)


def load_json_file(path: str | Path, required: bool = True) -> dict | None:
    """加载 JSON 文件。

    Args:
        path: 文件路径
        required: 是否必需，非必需时文件不存在返回 None

    Returns:
        JSON 数据字典，或 None（非必需且文件不存在）

    Raises:
        FileNotFoundError: 文件不存在（当 required=True）
        json.JSONDecodeError: JSON 格式错误

    Load a JSON file.

    With ``required=False`` a missing file returns None instead of raising; a
    malformed file still raises ``json.JSONDecodeError``.
    """
    import json

    p = Path(path)
    if not p.exists():
        if required:
            raise FileNotFoundError(f"配置文件不存在: {path}")
        return None

    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


_TYPE_MAP: dict[str, Any] = {
    "str": str,
    "string": str,
    "int": int,
    "integer": int,
    "number": (int, float),
    "float": (int, float),
    "bool": bool,
    "boolean": bool,
    "dict": dict,
    "object": dict,
    "list": list,
    "array": list,
}


def _type_matches(value: Any, expected_type: str) -> bool:
    """判断值的类型是否匹配。bool 是 int 的子类，需要单独排掉。

    Whether the value matches the expected type; bool subclasses int and has to
    be ruled out explicitly.
    """
    if expected_type in ("bool", "boolean"):
        return isinstance(value, bool)
    if expected_type in ("int", "integer", "number", "float"):
        # True/False 不该被当成数字
        # True/False must not count as numbers
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    expected = _TYPE_MAP.get(expected_type)
    if expected is None:
        return True  # 未知类型名不做限制 / unknown type name, no restriction
    return isinstance(value, expected)


def _check_value(value: Any, spec: dict, path: str) -> list[str]:
    """校验单个值是否符合 spec，返回错误列表。

    Check one value against its spec and return the list of errors.
    """
    errors: list[str] = []
    expected_type = spec.get("type")

    if expected_type and not _type_matches(value, expected_type):
        return [
            f"字段类型错误: {path} 应为 {expected_type}，实际为 {type(value).__name__}"
        ]

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        min_val = spec.get("min")
        max_val = spec.get("max")
        if min_val is not None and value < min_val:
            errors.append(f"字段值过小: {path} 应 >= {min_val}，实际为 {value}")
        if max_val is not None and value > max_val:
            errors.append(f"字段值过大: {path} 应 <= {max_val}，实际为 {value}")

    enum_values = spec.get("enum")
    if enum_values and value not in enum_values:
        errors.append(f"字段值不在允许范围内: {path} 应为 {enum_values}，实际为 {value}")

    # 字典：按字段名递归
    # dict: recurse by field name
    properties = spec.get("properties")
    if isinstance(value, dict) and isinstance(properties, dict):
        errors.extend(validate_config(value, properties, path))

    # 列表：按索引模式或统一的 items 模式递归
    # list: recurse through the index schema or the shared items schema
    if isinstance(value, list):
        if isinstance(properties, dict):
            indexed = {
                str(i): value[i] for i in range(len(value)) if str(i) in properties
            }
            errors.extend(validate_config(indexed, properties, path))
        item_spec = spec.get("items")
        if isinstance(item_spec, dict):
            for i, item in enumerate(value):
                errors.extend(_check_value(item, item_spec, f"{path}[{i}]"))

    return errors


def validate_config(config: dict, schema: dict, path_prefix: str = "") -> list[str]:
    """验证配置是否符合模式。

    模式是一个很薄的描述，支持这些键：

    - ``type``        ``str`` / ``int`` / ``number`` / ``bool`` / ``dict`` / ``list``
    - ``required``    缺失时是否报错
    - ``min`` / ``max``   数值范围（含端点）
    - ``enum``        允许的取值集合
    - ``properties``  字典的子字段模式；列表则按索引（``"0"``、``"1"``…）校验
    - ``items``       列表里每个元素共用的模式

    Args:
        config: 待验证的配置字典
        schema: 模式定义字典
        path_prefix: 当前路径前缀（用于错误信息）

    Returns:
        错误信息列表，空列表表示验证通过

    Validate a config against a schema.

    The schema is a thin description; the supported keys are listed above.

    Returns the list of error messages; an empty list means the config is valid.
    """
    errors: list[str] = []

    for key, spec in schema.items():
        if not isinstance(spec, dict):
            continue
        full_path = f"{path_prefix}.{key}" if path_prefix else key

        if spec.get("required", False) and key not in config:
            errors.append(f"缺少必需字段: {full_path}")
            continue

        if key not in config:
            continue

        errors.extend(_check_value(config[key], spec, full_path))

    return errors
