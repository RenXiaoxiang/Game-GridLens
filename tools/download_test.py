"""验证模型下载器的判断逻辑（完全不碰网络，也不写真实模型目录）。

Verify the model downloader's decision logic (no network, no real model dir touched).

这个测试原本依赖「本机已经下载过权重」：`download()` 在有权重时才走"跳过"分支，
干净克隆里则会真的发网络请求去下 93MB。CI 用的是干净克隆，于是暴露出来——
既慢又不确定，还依赖 runner 能不能上网。现在用临时目录 + 假文件 + 打桩替代。
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread import downloader  # noqa: E402


def _fake_weight(models_dir: Path, size: int | None = None) -> Path:
    """在临时 models 目录里造一个大小合格的假权重。

    用 ``truncate`` 做稀疏文件：97MB 只占元数据，不会真的写 97MB 数据。
    """
    path = models_dir / "shared" / downloader.WEIGHT_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.truncate(size if size is not None else downloader.WEIGHT_SIZE)
    return path


def main() -> int:
    results = []
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    # 1. 目标路径在 models/shared 下
    target = downloader.target_path()
    check(
        "目标路径在 models 下且是 .bin.gz",
        target.name.endswith(".bin.gz") and "models" in str(target),
        target.name,
    )

    originals = downloader.MODELS_DIR
    try:
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp)
            downloader.MODELS_DIR = models

            # 2. 空目录：没有权重 / empty dir: no weight at all
            check(
                "空目录时不认为已有权重",
                downloader.existing_weight() is None and not downloader.already_downloaded(),
            )

            # 3. 大小明显不对的文件不算权重（以前只查 >1MB，残缺文件会被当成可用）
            # a file with the wrong size is not a valid weight (the old check only required >1MB)
            _fake_weight(models, size=2 * 1024 * 1024)
            check(
                "残缺文件（2MB）不被当成完整权重",
                downloader.existing_weight() is None,
                "应为 None",
            )

            # 4. 大小合格：能被识别，且 download() 直接跳过、不发请求
            # correct size: recognised, and download() returns early without a request
            _fake_weight(models)
            found = downloader.existing_weight()
            check(
                "大小合格的文件被识别为已有权重",
                found is not None and found.name == downloader.WEIGHT_NAME,
                str(found),
            )

            logs: list[str] = []
            ok, message = downloader.download(log=logs.append)
            check(
                "已有权重时 download() 直接返回、不发请求",
                ok and "已存在" in message and not logs,
                message[:60],
            )

            # 5. 没有权重时：所有源都失败要把原因带回来，而不是抛异常
            # no weight: when every source fails the reasons come back, no exception
            downloader.MODELS_DIR = models / "empty"
            (models / "empty").mkdir(exist_ok=True)

            original_download_one = downloader._download_one

            def stub_fail(url, dest, progress=None, expected_sha256=""):
                return False, "stub 源不可用"

            downloader._download_one = stub_fail
            try:
                ok, message = downloader.download()
            finally:
                downloader._download_one = original_download_one
            check(
                "所有源失败时返回 (False, 原因) 而不抛异常",
                (not ok) and "stub 源不可用" in message,
                message[:70],
            )
    finally:
        downloader.MODELS_DIR = originals

    # 6. 源列表至少一个，且都是 https / at least one https source
    check(
        "下载源列表非空且全部为 https",
        len(downloader.SOURCES) >= 1
        and all(u.startswith("https://") for u in downloader.SOURCES),
        f"{len(downloader.SOURCES)} 个",
    )

    # 7. 期望大小与容差是自洽的（以前常量写错，所谓"校验大小"从未生效）
    # expected size and tolerance are consistent (the old constant was wrong, so the size check never fired)
    check(
        "WEIGHT_SIZE 与容差自洽",
        downloader._size_ok(downloader.WEIGHT_SIZE)
        and not downloader._size_ok(downloader.WEIGHT_SIZE // 2),
        f"{downloader.WEIGHT_SIZE} ±{downloader.WEIGHT_SIZE_TOLERANCE:.0%}",
    )

    for name, ok, detail in checks:
        results.append(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
