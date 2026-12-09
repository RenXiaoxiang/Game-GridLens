"""基准测试：测识别各阶段的耗时，找性能瓶颈。

    python tools/bench.py
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import selftest  # noqa: E402
from gameread import adapter as adapter_mod  # noqa: E402
from gameread.board_detect import detect_board_quad  # noqa: E402


def bench(fn, rounds: int = 8) -> float:
    fn()  # 预热
    t0 = time.perf_counter()
    for _ in range(rounds):
        fn()
    return (time.perf_counter() - t0) / rounds * 1000.0


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    cases = []

    img, quad, _b, _w = selftest.scene_gomoku()
    cases.append(("五子棋 15x15", "gomoku", img, quad, 15, 15))

    img, quad, _exp = selftest.scene_go()
    cases.append(("围棋 19x19", "go", img, quad, 19, 19))

    img, quad, _exp = selftest.scene_xiangqi(tmp)
    cases.append(("象棋 9x10", "xiangqi", img, quad, 10, 9))

    print(f"{'棋种':<14}{'定位':>9}{'建适配器':>11}{'识别':>9}{'合计':>9}")
    for name, game, img, quad, rows, cols in cases:
        t_detect = bench(lambda: detect_board_quad(img, rows, cols), 5)

        cfg = {"quad": quad, "out_size": [1024, 1024], "templates": str(tmp)}
        if game == "xiangqi":
            cfg["out_size"] = [720, 800]

        t_create = bench(lambda: adapter_mod.create(game, cfg), 5)
        adapter = adapter_mod.create(game, cfg)
        state = adapter.read(img)
        t_read = bench(lambda: adapter.read(img), 8)

        print(f"{name:<14}{t_detect:>8.1f}ms{t_create:>10.1f}ms{t_read:>8.1f}ms{t_detect + t_read:>8.1f}ms")
        print(f"    ok={state.ok} errors={state.errors[:2]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
