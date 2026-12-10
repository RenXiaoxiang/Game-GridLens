"""用户设置：大模型 API 连接信息。

存到 ``configs/llm.json``——这个文件在 .gitignore 里，不会被误提交。

支持任何 OpenAI 兼容接口：本地 Ollama、DeepSeek、OpenAI、通义、Kimi 等，
只要填对 base_url 和 model 就行。

User settings: LLM API connection details.

Stored in ``configs/llm.json``, which is in .gitignore so it never gets
committed by accident.

Any OpenAI-compatible endpoint works: local Ollama, DeepSeek, OpenAI, Qwen, Kimi
and so on -- just fill in base_url and model correctly.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

def _project_root() -> Path:
    """项目根目录。

    源码运行是仓库根；打包成 exe 后是 exe 所在目录（PyInstaller 6 把资源
    放在同级的 ``_internal/`` 里）。

    Project root.

    Running from source this is the repository root; frozen as an exe it is the
    directory holding the exe (PyInstaller 6 keeps resources in a sibling
    ``_internal/``).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _resource_root() -> Path:
    """只读资源（configs/templates/models）的根。

    Root of the read-only resources: configs, templates and models.
    """
    if getattr(sys, "frozen", False):
        internal = _project_root() / "_internal"
        return internal if internal.is_dir() else _project_root()
    return Path(__file__).resolve().parent.parent


PROJECT_ROOT = _project_root()
RESOURCE_ROOT = _resource_root()
SETTINGS_PATH = RESOURCE_ROOT / "configs" / "llm.json"

DEFAULTS: dict = {
    "enabled": False,
    "base_url": "http://127.0.0.1:11434/v1",
    "model": "qwen2.5:7b",
    "api_key": "",
    "timeout": 60,
}

# 常见服务商预设：界面上的下拉框据此填充，也允许手写
# presets for common providers: they feed the GUI drop-down, typing your own works too
PRESETS = {
    "Ollama（本地）": {
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "api_key": "ollama",
        "models": ["qwen2.5:7b", "qwen2.5:14b", "llama3.1:8b", "deepseek-r1:7b"],
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "api_key": "",
        "models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"],
    },
    "通义千问": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "api_key": "",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo", "qwen-vl-max"],
    },
    "Kimi": {
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "api_key": "",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
    },
    "智谱 GLM": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "api_key": "",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
    },
    "自定义": {"base_url": "", "model": "", "api_key": "", "models": []},
}


def load_llm() -> dict:
    """读配置，缺的字段用默认值补。

    Read the config, filling missing fields from the defaults.
    """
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
    """写配置，只保留已知字段（避免把界面状态写进文件）。

    Write the config, keeping known fields only so GUI state never ends up in
    the file.
    """
    payload = {k: config.get(k, DEFAULTS[k]) for k in DEFAULTS}
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return SETTINGS_PATH


def is_configured(config: dict | None = None) -> bool:
    """是否已经填得能用了（地址和模型都非空）。

    Whether it is usable yet: both base_url and model are non-empty.
    """
    cfg = config or load_llm()
    return bool(cfg.get("base_url") and cfg.get("model"))


# ------------------------------------------------------------------ 棋类引擎 / board game engines
ENGINE_PATH = RESOURCE_ROOT / "configs" / "engines.json"

ENGINE_DEFAULTS: dict = {
    "katago_path": "",
    "katago_model": "",
    "katago_config": "",
    "katago_visits": 200,
    # 形如 "127.0.0.1:12345"，填了就连 Docker 里的 KataGo
    # e.g. "127.0.0.1:12345"; set it to reach KataGo running inside Docker
    "katago_remote": "",
    "mortal_command": "",
    "xiangqi_engine": "",
    "chess_engine": "",
}


def load_engines() -> dict:
    """读引擎路径配置。

    Read the engine path config.
    """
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
    """保存引擎路径配置到 ``configs/engines.json``。

    Save the engine path config to ``configs/engines.json``.
    """
    payload = {k: config.get(k, ENGINE_DEFAULTS[k]) for k in ENGINE_DEFAULTS}
    ENGINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENGINE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return ENGINE_PATH


def engine_status() -> dict:
    """检查各引擎路径是否真的存在，给设置界面显示用。

    Check that every engine path really exists, for the settings screen.
    """
    cfg = load_engines()
    result = {}
    for key in ("katago_path", "katago_model", "mortal_command", "xiangqi_engine", "chess_engine"):
        value = str(cfg.get(key) or "").strip()
        if not value:
            result[key] = "未配置"
        elif Path(value).exists() or (RESOURCE_ROOT / value).exists():
            result[key] = "可用"
        else:
            result[key] = "文件不存在"
    return result


# ------------------------------------------------------------------ 自动发现 / auto-discovery
MODELS_DIR = RESOURCE_ROOT / "models"

_PROBE_CACHE: dict[str, bool] = {}


def _probe_runs(exe: Path) -> bool:
    """试跑 ``exe version``，确认这个二进制在当前机器上真能启动。

    CUDA 版缺 cuDNN 时退出码是 0xC0000135，直接返回 False。
    结果缓存，避免每次调用都拉进程。

    Run ``exe version`` once to confirm the binary really starts on this machine.

    A CUDA build missing cuDNN exits with 0xC0000135, which counts as False. The
    result is cached so no process is spawned on every call.
    """
    key = str(exe)
    if key in _PROBE_CACHE:
        return _PROBE_CACHE[key]
    try:
        result = subprocess.run(
            [str(exe), "version"],
            capture_output=True,
            text=True,
            timeout=40,
            encoding="utf-8",
            errors="replace",
        )
        ok = result.returncode == 0
    except Exception:
        ok = False
    _PROBE_CACHE[key] = ok
    return ok


def discover_models() -> dict:
    """扫描 ``models/`` 目录，找出可用的引擎。

    约定：把引擎放进来就能用，不用手动填路径。::

        models/katago/katago.exe
        models/katago/*.bin.gz
        models/katago/*gtp*.cfg
        models/mortal/            (Mortal 仓库)

    找不到的项返回空字符串。

    Scan ``models/`` for usable engines.

    The convention is that dropping an engine in is enough; no manual paths are
    needed. Anything not found comes back as an empty string.
    """
    found = {"katago_path": "", "katago_model": "", "katago_config": "", "mortal_command": ""}

    # 试跑每个 KataGo，按「能跑 + 后端快慢」排：
    #   cuda（最快，要 cuDNN）> opencl（通用，首次启动慢）> eigen（纯 CPU，最慢）
    # probe each KataGo build and rank by "runs + backend speed":
    #   cuda (fastest, needs cuDNN) > opencl (portable, slow first start) > eigen
    #   (CPU only, slowest)
    candidates = [p for p in MODELS_DIR.rglob("katago.exe") if p.is_file()]

    def rank(path: Path) -> tuple[int, int]:
        """按后端类型排序：cuda 最快，eigen 最慢。

        Sort by backend: cuda is fastest, eigen slowest.
        """
        text = str(path).lower()
        if "cuda" in text:
            priority = 0
        elif "opencl" in text:
            priority = 1
        elif "eigen" in text:
            priority = 2
        else:
            priority = 3
        return (priority, len(text))

    chosen = None
    for exe in sorted(candidates, key=rank):
        if _probe_runs(exe):
            chosen = exe
            break

    if chosen is not None:
        # 相对资源根保存，后续用 RESOURCE_ROOT 拼回来
        # store it relative to the resource root and rejoin it with RESOURCE_ROOT later
        found["katago_path"] = str(chosen.relative_to(RESOURCE_ROOT))

    if found["katago_path"]:
        # katago_path 是相对项目根目录的，不是相对 models/
        # katago_path is relative to the project root, not to models/
        base = RESOURCE_ROOT / Path(found["katago_path"]).parent
        weights = sorted(base.glob("*.bin.gz")) or sorted(MODELS_DIR.rglob("*.bin.gz"))
        if weights:
            found["katago_model"] = str(weights[0].relative_to(RESOURCE_ROOT))
        configs = sorted(base.glob("*gtp*.cfg")) or sorted(MODELS_DIR.rglob("*gtp*.cfg"))
        if configs:
            found["katago_config"] = str(configs[0].relative_to(RESOURCE_ROOT))

    mortal_dir = MODELS_DIR / "mortal"
    if mortal_dir.is_dir() and any(mortal_dir.iterdir()):
        found["mortal_command"] = f"{sys.executable} -m mortal"

    return found


def effective_engines() -> dict:
    """配置优先，没填的用自动发现补上。

    Configured values win; anything left empty is filled in by auto-discovery.
    """
    cfg = dict(load_engines())
    found = discover_models()
    for key, value in found.items():
        if not str(cfg.get(key) or "").strip():
            cfg[key] = value
    return cfg
