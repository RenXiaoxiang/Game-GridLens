"""验证三张截图策略：变化后能等到稳定帧，静止时很快返回。

Verify the three-shot strategy: wait for a stable frame after a change, and
return quickly when the screen is static.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.watcher import grab_stable  # noqa: E402


class FakeGrabber:
    """按顺序返回预设帧。

    Return preset frames in order.
    """

    def __init__(self, frames):
        self.frames = frames
        self.index = 0

    def grab(self):
        frame = self.frames[min(self.index, len(self.frames) - 1)]
        self.index += 1
        return frame


def frame(value):
    return np.full((120, 160, 3), value, np.uint8)


def main() -> int:
    results = []

    # 1. 一开始就静止：应该 2 张就判定稳定 / static from the start: two frames should already count as stable
    g = FakeGrabber([frame(100)] * 5)
    stable, shots = grab_stable(g, max_wait_ms=100)
    ok1 = stable is not None and shots == 2
    print(f"[{'PASS' if ok1 else 'FAIL'}] 静止直接稳定：截 {shots} 张")
    results.append(ok1)

    # 2. 前两帧在动，第三帧才停 / motion in the first two frames, stops on the third
    g = FakeGrabber([frame(100), frame(180), frame(220), frame(220), frame(220)])
    stable, shots = grab_stable(g, max_wait_ms=300)
    ok2 = stable is not None and int(stable[0, 0, 0]) == 220
    print(f"[{'PASS' if ok2 else 'FAIL'}] 动画后取到稳定帧：值 {int(stable[0,0,0])}，截 {shots} 张")
    results.append(ok2)

    # 3. 一直在动：超时返回最后一帧，不卡死 / always moving: return the last frame on timeout, do not hang
    g = FakeGrabber([frame(60 + (i * 30) % 150) for i in range(30)])
    stable, shots = grab_stable(g, max_wait_ms=120)
    ok3 = stable is not None and shots >= 2
    print(f"[{'PASS' if ok3 else 'FAIL'}] 持续变动超时返回：截 {shots} 张")
    results.append(ok3)

    # 4. 20ms 间隔是否生效（4 张约 60ms） / is the 20ms gap effective (4 frames ~ 60ms)
    import time

    g = FakeGrabber([frame(100), frame(200), frame(200)])
    t0 = time.perf_counter()
    grab_stable(g, gap_ms=20, max_wait_ms=200)
    elapsed = (time.perf_counter() - t0) * 1000
    ok4 = elapsed >= 15
    print(f"[{'PASS' if ok4 else 'FAIL'}] 20ms 间隔生效：耗时 {elapsed:.0f}ms")
    results.append(ok4)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
