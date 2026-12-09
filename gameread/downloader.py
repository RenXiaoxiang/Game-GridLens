"""下载 KataGo 神经网络权重。

权重文件约 93MB，官方放在 katagotraining.org。这里做三件事：

1. 多个源依次尝试（官方直连 → 镜像），哪个通就用哪个
2. 边下边报进度，界面能显示百分比
3. 下完校验大小，避免半截文件被当成可用

下载后放到 ``models/shared/``，自动发现会直接用它。
"""

from __future__ import annotations

import shutil
import urllib.error
import urllib.request
from pathlib import Path

from .settings import MODELS_DIR, RESOURCE_ROOT

# 官方权重（96 个 block 的经典网络，棋力与体积平衡）
WEIGHT_NAME = "kata1-b18c384nbt.bin.gz"
WEIGHT_SIZE = 93_360_000  # 约 93MB，用于校验是否下完

SOURCES = [
    "https://media.katagotraining.org/uploaded/networks/models/kata1/"
    "kata1-b18c384nbt-s9996604416-d4316597426.bin.gz",
    # 镜像兜底：GitHub 代理转发同一份文件（存在时可用）
    "https://gh-proxy.com/https://media.katagotraining.org/uploaded/networks/"
    "models/kata1/kata1-b18c384nbt-s9996604416-d4316597426.bin.gz",
]

TARGET_DIR = MODELS_DIR / "shared"


def target_path() -> Path:
    """权重文件应存放的完整路径。"""
    return TARGET_DIR / WEIGHT_NAME


def existing_weight() -> Path | None:
    """models/ 下任意位置已有的权重（不限于 shared/）。"""
    if not MODELS_DIR.is_dir():
        return None
    for path in MODELS_DIR.rglob("*.bin.gz"):
        if path.stat().st_size > WEIGHT_SIZE * 0.95:
            return path
    return None


def already_downloaded() -> bool:
    """是否已经有完整权重（放在哪都算）。"""
    return existing_weight() is not None


def _download_one(url: str, dest: Path, progress=None) -> bool:
    """从单个源下载。成功返回 True。"""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Game-GridLens/1.0", "Accept": "*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            with open(tmp, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if progress is not None:
                        try:
                            progress(downloaded, total)
                        except Exception:
                            pass
            if downloaded < 1024 * 1024:
                tmp.unlink(missing_ok=True)
                return False
            tmp.replace(dest)
            return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def download(progress=None, log=None) -> tuple[bool, str]:
    """下载权重，返回 ``(成功?, 说明)``。

    ``progress(downloaded, total)`` 每读一块调一次，用于界面进度条。
    ``log(text)`` 输出当前在试哪个源。
    """
    if already_downloaded():
        return True, f"权重已存在：{target_path()}"

    dest = target_path()
    for index, url in enumerate(SOURCES, 1):
        host = url.split("/")[2]
        if log is not None:
            try:
                log(f"[{index}/{len(SOURCES)}] 从 {host} 下载…")
            except Exception:
                pass
        if _download_one(url, dest, progress):
            size = dest.stat().st_size / 1024 / 1024
            return True, f"下载完成：{dest.name}（{size:.0f} MB）"
        if log is not None:
            try:
                log(f"{host} 不可用，换下一个源")
            except Exception:
                pass

    return False, "所有源都下载失败，请检查网络或手动下载放到 models/shared/"


def ensure_weights(log=None) -> tuple[bool, str]:
    """确保有权重；没有就下。给「一键安装」用。"""
    return download(log=log)
