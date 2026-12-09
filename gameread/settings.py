"""用户设置：大模型 API 连接信息。

存到 ``configs/llm.json``——这个文件在 .gitignore 里，不会被误提交。

支持任何 OpenAI 兼容接口：本地 Ollama、DeepSeek、OpenAI、通义、Kimi 等，
只要填对 base_url 和 model 就行。
"""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = PROJECT_ROOT / "configs" / "llm.json"

DEFAULTS: dict = {
    "enabled": False,
    "base_url": "http://127.0.0.1:11434/v1",
    "model": "qwen2.5:7b",
    "api_key": "",
    "timeout": 60,
}

# 常见服务商预设，界面上可以一键切换
PRESETS = {
    "Ollama（本地）": {
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "api_key": "ollama",
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "api_key": "",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "",
    },
    "通义千问": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "api_key": "",
    },
    "Kimi": {
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "api_key": "",
    },
    "自定义": {"base_url": "", "model": "", "api_key": ""},
}


def load_llm() -> dict:
    """读配置，缺的字段用默认值补。"""
    config = dict(DEFAULTS)
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                config.update({k: v for k, v in data.items() if k in DEFAULTS})
        except Exception:
            pass
    return config


def save_llm(config: dict) -> Path:
    """写配置，只保留已知字段（避免把界面状态写进文件）。"""
    payload = {k: config.get(k, DEFAULTS[k]) for k in DEFAULTS}
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return SETTINGS_PATH


def is_configured(config: dict | None = None) -> bool:
    """是否已经填得能用了（地址和模型都非空）。"""
    cfg = config or load_llm()
    return bool(cfg.get("base_url") and cfg.get("model"))


# ------------------------------------------------------------------ 棋类引擎
ENGINE_PATH = PROJECT_ROOT / "configs" / "engines.json"

ENGINE_DEFAULTS: dict = {
    "katago_path": "",
    "katago_model": "",
    "katago_config": "",
    "katago_visits": 200,
    "mortal_command": "",
    "xiangqi_engine": "",
    "chess_engine": "",
}


def load_engines() -> dict:
    """读引擎路径配置。"""
    config = dict(ENGINE_DEFAULTS)
    if ENGINE_PATH.exists():
        try:
            data = json.loads(ENGINE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                config.update({k: v for k, v in data.items() if k in ENGINE_DEFAULTS})
        except Exception:
            pass
    return config


def save_engines(config: dict) -> Path:
    payload = {k: config.get(k, ENGINE_DEFAULTS[k]) for k in ENGINE_DEFAULTS}
    ENGINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENGINE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return ENGINE_PATH


def engine_status() -> dict:
    """检查各引擎路径是否真的存在，给设置界面显示用。"""
    cfg = load_engines()
    result = {}
    for key in ("katago_path", "katago_model", "mortal_command", "xiangqi_engine", "chess_engine"):
        value = str(cfg.get(key) or "").strip()
        if not value:
            result[key] = "未配置"
        elif Path(value).exists() or (PROJECT_ROOT / value).exists():
            result[key] = "可用"
        else:
            result[key] = "文件不存在"
    return result
