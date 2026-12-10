"""边界测试：找崩溃点和误判点。

Boundary tests: find crash points and misdetections.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import selftest  # noqa: E402
from gameread import adapter as adapter_mod  # noqa: E402,F401
from gameread.board_detect import detect_board_quad  # noqa: E402
from gameread.games.gomoku import GomokuAdapter  # noqa: E402


def check(name, fn):
    try:
        result = fn()
        print(f"[OK]   {name}: {result}")
    except Exception as exc:
        print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")


def main() -> int:
    h = w = 600

    check("纯黑图 定位", lambda: detect_board_quad(np.zeros((h, w, 3), np.uint8), 15, 15))
    check("纯白图 定位", lambda: detect_board_quad(np.full((h, w, 3), 255, np.uint8), 15, 15))
    check(
        "随机噪声 定位",
        lambda: detect_board_quad(np.random.randint(0, 255, (h, w, 3), np.uint8), 15, 15),
    )
    check("1x1 图 定位", lambda: detect_board_quad(np.zeros((1, 1, 3), np.uint8), 15, 15))
    check("灰度转三通道 定位", lambda: detect_board_quad(cv2.cvtColor(np.full((400, 400), 128, np.uint8), cv2.COLOR_GRAY2BGR), 15, 15))

    # 空盘 / empty board
    def empty_board():
        img = np.full((700, 700, 3), (120, 175, 205), np.uint8)
        for i in range(15):
            x = int(40 + i * (700 - 80) / 14)
            cv2.line(img, (40, x), (660, x), (70, 70, 70), 1)
            cv2.line(img, (x, 40), (x, 660), (70, 70, 70), 1)
        quad = [[40 / 700, 40 / 700], [660 / 700, 40 / 700], [660 / 700, 660 / 700], [40 / 700, 660 / 700]]
        adapter = GomokuAdapter({"quad": quad, "board_size": 15, "out_size": [1024, 1024]})
        s = adapter.read(img)
        return f"ok={s.ok} B={s.extra.get('black_stones')} W={s.extra.get('white_stones')} err={s.errors[:1]}"

    check("五子棋 空盘", empty_board)

    # 满盘 / full board
    def full_board():
        img = np.full((700, 700, 3), (120, 175, 205), np.uint8)
        xs = [int(40 + i * (700 - 80) / 14) for i in range(15)]
        for r in range(15):
            for c in range(15):
                color = (25, 25, 25) if (r + c) % 2 == 0 else (248, 248, 248)
                cv2.circle(img, (xs[c], xs[r]), 18, color, -1)
        quad = [[40 / 700, 40 / 700], [660 / 700, 40 / 700], [660 / 700, 660 / 700], [40 / 700, 660 / 700]]
        adapter = GomokuAdapter({"quad": quad, "board_size": 15, "out_size": [1024, 1024]})
        s = adapter.read(img)
        return f"ok={s.ok} B={s.extra.get('black_stones')} W={s.extra.get('white_stones')}"

    check("五子棋 满盘", full_board)

    # 极小的棋盘 / tiny board
    def tiny_board():
        img, quad, _b, _w = selftest.scene_gomoku()
        tiny = cv2.resize(img, (120, 120))
        return detect_board_quad(tiny, 15, 15)

    check("五子棋 120px 图", tiny_board)

    # 缺 quad / missing quad
    def no_quad():
        adapter = GomokuAdapter({})
        s = adapter.read(np.zeros((100, 100, 3), np.uint8))
        return f"ok={s.ok} err={s.errors[:1]}"

    check("未标定 quad 的 read", no_quad)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
