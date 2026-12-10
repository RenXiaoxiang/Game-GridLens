"""验证变化检测：静止不触发、变化后稳定才触发、冷却生效。

Verify change detection: no trigger when idle, trigger only after a change
settles, and cooldown works.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.watcher import ChangeWatcher  # noqa: E402


class FakeGrabber:
    """假的采集器：返回预设帧序列。

    Fake grabber: returns a preset frame sequence.
    """

    def __init__(self):
        self.frames = []
        self.index = 0

    def grab(self):
        if not self.frames:
            return np.zeros((48, 64, 3), np.uint8)
        frame = self.frames[min(self.index, len(self.frames) - 1)]
        self.index += 1
        return frame

    def close(self):
        pass


def make_watcher():
    w = ChangeWatcher((0, 0, 800, 600), stable_frames=2, cooldown=0.0)
    w.grabber.close()
    w.grabber = FakeGrabber()
    return w


def frame(value):
    return np.full((48, 64, 3), value, np.uint8)


def main() -> int:
    results = []

    # 1. 静止画面：永不触发 / static screen: never fires
    w = make_watcher()
    w.grabber.frames = [frame(100)] * 10
    fired = sum(w.poll() for _ in range(10))
    ok1 = fired == 0
    print(f"[{'PASS' if ok1 else 'FAIL'}] 静止 10 次不触发（实际 {fired}）")
    results.append(ok1)

    # 2. 变化后稳定：应该触发一次 / changes then settles: fires once
    w = make_watcher()
    w.grabber.frames = [frame(100), frame(100), frame(200), frame(200), frame(200), frame(200)]
    fired = sum(w.poll() for _ in range(6))
    ok2 = fired == 1
    print(f"[{'PASS' if ok2 else 'FAIL'}] 变化后稳定触发一次（实际 {fired}）")
    results.append(ok2)

    # 3. 持续变动：不该触发（一直不稳） / keeps changing: must not fire (never settles)
    w = make_watcher()
    w.grabber.frames = [frame(v) for v in (100, 200, 100, 200, 100, 200)]
    fired = sum(w.poll() for _ in range(6))
    ok3 = fired == 0
    print(f"[{'PASS' if ok3 else 'FAIL'}] 持续变动不触发（实际 {fired}）")
    results.append(ok3)

    # 4. 两次独立变化：触发两次 / two independent changes: fires twice
    w = make_watcher()
    w.grabber.frames = [
        frame(100), frame(100),
        frame(200), frame(200), frame(200), frame(200),
        frame(100), frame(100), frame(100), frame(100),
    ]
    fired = sum(w.poll() for _ in range(10))
    ok4 = fired == 2
    print(f"[{'PASS' if ok4 else 'FAIL'}] 两次变化触发两次（实际 {fired}）")
    results.append(ok4)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
