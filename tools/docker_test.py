"""验证 Docker 一键安装的检测逻辑（不需要真装 Docker）。

Verify the Docker one-click install detection (Docker need not be installed).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread import docker_engine  # noqa: E402


def main() -> int:
    results = []

    # 1. 本机没装 Docker 时：检测返回 False，install 给出明确提示而不是抛异常
    # Docker not installed: detection returns False and install explains instead of raising
    found = docker_engine.docker_command()
    available = docker_engine.docker_available()
    print(f"[INFO] docker 路径: {found}")
    print(f"[INFO] docker 可用: {available}")

    ok1 = available == (found is not None and available)
    if found is None:
        ok1 = not available
    print(f"[{'PASS' if ok1 else 'FAIL'}] 检测结果自洽")
    results.append(ok1)

    # 2. 没有 docker 时 install 要返回 (False, 原因)，不能崩
    # without docker, install must return (False, reason) instead of crashing
    ok, message = docker_engine.install()
    expected = found is None or not available
    ok2 = (not ok and bool(message)) if expected else True
    print(f"[{'PASS' if ok2 else 'FAIL'}] install 返回: ok={ok} msg={message[:40]}")
    results.append(ok2)

    # 3. 容器名/端口常量存在且合理 / container name / port constants exist and look sane
    ok3 = docker_engine.CONTAINER_NAME and 1024 < docker_engine.DEFAULT_PORT < 65536
    print(f"[{'PASS' if ok3 else 'FAIL'}] 常量: {docker_engine.CONTAINER_NAME}:{docker_engine.DEFAULT_PORT}")
    results.append(ok3)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
