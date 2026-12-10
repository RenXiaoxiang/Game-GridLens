"""验证模型下载器的判断逻辑（不真的下 93MB）。

Verify the model downloader's decision logic (without actually downloading 93MB).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread import downloader  # noqa: E402


def main() -> int:
    results = []

    # 1. 目标路径在 models/shared 下
    target = downloader.target_path()
    ok1 = target.name.endswith(".bin.gz") and "models" in str(target)
    print(f"[{'PASS' if ok1 else 'FAIL'}] 目标路径: {target.name}")
    results.append(ok1)

    # 2. 已有权重时能识别（不重复下载） / an existing weight file is detected (no re-download)
    existing = downloader.existing_weight()
    ok2 = (existing is not None) == downloader.already_downloaded()
    print(f"[{'PASS' if ok2 else 'FAIL'}] 已有权重检测: {existing.name if existing else '无'}")
    results.append(ok2)

    # 3. 已有权重时 download() 应该直接返回成功，不发网络请求
    logs: list[str] = []
    ok, message = downloader.download(log=logs.append)
    ok3 = ok and "已存在" in message and not logs
    print(f"[{'PASS' if ok3 else 'FAIL'}] 跳过重复下载: {message[:50]}")
    results.append(ok3)

    # 4. 源列表至少一个 / the source list has at least one entry
    ok4 = len(downloader.SOURCES) >= 1 and all(u.startswith("https://") for u in downloader.SOURCES)
    print(f"[{'PASS' if ok4 else 'FAIL'}] 下载源: {len(downloader.SOURCES)} 个")
    results.append(ok4)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
