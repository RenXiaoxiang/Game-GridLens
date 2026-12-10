"""下载 KataGo 神经网络权重。

权重文件约 93MB，官方放在 katagotraining.org。这里做四件事：

1. 多个源依次尝试（官方直连 → 镜像），哪个通就用哪个
2. 边下边报进度，界面能显示百分比
3. **校验完整性**：比对 Content-Length、期望字节数、gzip 头，配了 sha256 还要比对摘要
4. 任何一步失败都清掉 ``*.part``，绝不把半截文件扶正成正式模型

下载后放到 ``models/shared/``，自动发现会直接用它。

安全说明
--------
第二个源是第三方 GitHub 代理，理论上存在替换文件的风险。文件名和大小能挡住
截断和乱码，挡不住「体积一致的替换」；要防后者请把官方发布页给出的 sha256
填进 :data:`WEIGHT_SHA256`（留空则跳过摘要校验）。

Download the KataGo neural network weights.

The weight file is about 93MB and the official copy lives at katagotraining.org.
Four things happen here:

1. try the sources in order (official direct -> mirror) and use whichever works
2. report progress while downloading so the GUI can show a percentage
3. **verify integrity**: compare Content-Length, expected byte count and gzip
   header, plus the sha256 digest when one is configured
4. on any failure delete the ``*.part`` file and never promote a truncated file
   to a real model

The file lands in ``models/shared/`` and auto-discovery picks it up from there.

Safety note
-----------
The second source is a third-party GitHub proxy, which in theory could serve a
different file. Name and size catch truncation and garbage, but not a
same-size replacement; to cover that, put the sha256 from the official release
page into :data:`WEIGHT_SHA256` (empty skips the digest check).
"""

from __future__ import annotations

import gzip
import hashlib
import urllib.error
import urllib.request
from pathlib import Path

from .settings import MODELS_DIR

# 官方权重（96 个 block 的经典网络，棋力与体积平衡）
# the classic 96-block network: a good balance of strength and file size
WEIGHT_NAME = "kata1-b18c384nbt.bin.gz"
#: 官方文件的精确字节数。之前的常量写的是 93_360_000（约 93MB），与实际文件
#: 差了 4.5MB，导致所有基于它的判断都只是"大约"，这里改成实测值。
#: The old constant said 93_360_000 (~93MB), 4.5MB off the real file, so every
#: check built on it was only approximate; this is the measured value.
WEIGHT_SIZE = 97_898_094
#: 允许的字节数偏差（网络传输 + CDN 重新打包可能带来极小差异）
#: allowed size deviation; transfers and CDN repackaging can cause tiny differences
WEIGHT_SIZE_TOLERANCE = 0.02

#: 期望的 sha256（小写十六进制）。留空 = 不校验摘要。
#: Expected sha256 as lowercase hex; empty means no digest check.
#:
#: 这个值取自一份已确认可用的官方权重文件；如果你想更严格，请到
#: https://katagotraining.org/ 发布页核对后覆盖它。设为 "" 可关闭摘要校验。
#: The value comes from a weight file confirmed to work -- cross-check the
#: release page and override it if you want to be stricter.
WEIGHT_SHA256 = "9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d"

SOURCES = [
    "https://media.katagotraining.org/uploaded/networks/models/kata1/"
    "kata1-b18c384nbt-s9996604416-d4316597426.bin.gz",
    # 镜像兜底：GitHub 代理转发同一份文件（存在时可用）
    # mirror fallback: a GitHub proxy forwards the same file (usable when it exists)
    "https://gh-proxy.com/https://media.katagotraining.org/uploaded/networks/"
    "models/kata1/kata1-b18c384nbt-s9996604416-d4316597426.bin.gz",
]

TARGET_DIR = MODELS_DIR / "shared"


def target_path() -> Path:
    """权重文件应存放的完整路径。

    Full path where the weight file should be stored.
    """
    return TARGET_DIR / WEIGHT_NAME


def _size_ok(size: int) -> bool:
    """字节数是否落在期望范围内。

    Whether the byte count falls inside the expected range.
    """
    if size <= 0:
        return False
    return abs(size - WEIGHT_SIZE) <= WEIGHT_SIZE * WEIGHT_SIZE_TOLERANCE


def _sha256_of(path: Path) -> str:
    """算文件摘要，分块读避免一次吃进 90MB。

    Hash the file in chunks so ~90MB is never loaded at once.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _looks_like_gzip(path: Path) -> bool:
    """粗略验证是不是一个完整的 gzip：文件头 + 能读出内容。

    Rough check that this is a complete gzip: magic header plus readable content.
    """
    try:
        with open(path, "rb") as handle:
            if handle.read(2) != b"\x1f\x8b":
                return False
        with gzip.open(path, "rb") as handle:
            return bool(handle.read(64))
    except (OSError, EOFError):
        return False


def existing_weight() -> Path | None:
    """models/ 下任意位置已有的权重（不限于 shared/）。

    Any weight already present under models/, not only in shared/.
    """
    if not MODELS_DIR.is_dir():
        return None
    for path in MODELS_DIR.rglob("*.bin.gz"):
        try:
            if _size_ok(path.stat().st_size):
                return path
        except OSError:
            continue
    return None


def already_downloaded() -> bool:
    """是否已经有完整权重（放在哪都算）。

    Whether a complete weight already exists, wherever it lives.
    """
    return existing_weight() is not None


def _download_one(
    url: str,
    dest: Path,
    progress=None,
    expected_sha256: str = "",
) -> tuple[bool, str]:
    """从单个源下载并校验。返回 ``(成功?, 失败原因)``。

    Download from a single source and verify it. Returns ``(ok, failure reason)``.
    """
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Game-GridLens/1.0", "Accept": "*/*"},
    )
    tmp = dest.with_suffix(dest.suffix + ".part")
    replaced = False
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            dest.parent.mkdir(parents=True, exist_ok=True)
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

        # ---- 校验。任何一项不过都删掉 .part，绝不 replace 成正式文件
        # ---- verify: any failed check drops the .part file, which is never
        # ---- replaced into place as the real model
        if total and downloaded != total:
            return False, f"传输不完整（{downloaded}/{total} 字节）"
        if not _size_ok(downloaded):
            return False, f"文件大小异常（{downloaded} 字节，期望约 {WEIGHT_SIZE}）"
        if not _looks_like_gzip(tmp):
            return False, "下载内容不是有效的 gzip，可能被中间层替换"
        if expected_sha256:
            actual = _sha256_of(tmp)
            if actual.lower() != expected_sha256.lower():
                return False, f"sha256 不匹配（实际 {actual[:16]}…）"

        tmp.replace(dest)
        replaced = True
        return True, ""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, str(exc)
    finally:
        # 只在没成功扶正时清理，避免把已经落地的文件删掉
        # clean up only when the rename did not happen, so a landed file is never
        # deleted
        if not replaced:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def download(progress=None, log=None) -> tuple[bool, str]:
    """下载权重，返回 ``(成功?, 说明)``。

    ``progress(downloaded, total)`` 每读一块调一次，用于界面进度条。
    ``log(text)`` 输出当前在试哪个源。

    Download the weights. Returns ``(ok, message)``.

    ``progress(downloaded, total)`` is called after every chunk, for the GUI
    progress bar. ``log(text)`` reports which source is being tried.
    """
    if already_downloaded():
        return True, f"权重已存在：{target_path()}"

    dest = target_path()
    reasons: list[str] = []
    for index, url in enumerate(SOURCES, 1):
        host = url.split("/")[2]
        if log is not None:
            try:
                log(f"[{index}/{len(SOURCES)}] 从 {host} 下载…")
            except Exception:
                pass

        ok, reason = _download_one(url, dest, progress, WEIGHT_SHA256)
        if ok:
            size = dest.stat().st_size / 1024 / 1024
            return True, f"下载完成：{dest.name}（{size:.0f} MB，已校验）"

        reasons.append(f"{host}: {reason}")
        if log is not None:
            try:
                log(f"{host} 失败（{reason}），换下一个源")
            except Exception:
                pass

    detail = "；".join(reasons) if reasons else "没有可用源"
    return False, f"所有源都失败（{detail}），请检查网络或手动下载放到 models/shared/"


def ensure_weights(log=None) -> tuple[bool, str]:
    """确保有权重；没有就下。给「一键安装」用。

    Make sure the weight exists, downloading it if needed; used by one-click install.
    """
    return download(log=log)
