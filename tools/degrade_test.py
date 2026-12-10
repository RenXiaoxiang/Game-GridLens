"""退化测试：给合成画面加噪声/压缩/缩放/遮挡/旋转，看识别还能不能撑住。

    python tools/degrade_test.py
"""

from __future__ import annotations

import sys
import tempfile
import time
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
import gameread.games  # noqa: E402,F401
from gameread import adapter as mod  # noqa: E402
from gameread.board_detect import detect_board_quad  # noqa: E402

SHAPES = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (8, 8)}
DETECT = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (9, 9)}


def add_noise(img, sigma):
    noise = np.random.normal(0, sigma, img.shape).astype(np.float32)
    return np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def jpeg_compress(img, quality):
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if ok else img


def scale(img, ratio):
    h, w = img.shape[:2]
    return cv2.resize(img, (int(w * ratio), int(h * ratio)), interpolation=cv2.INTER_AREA)


def occlude(img, ratio):
    out = img.copy()
    h, w = out.shape[:2]
    cv2.rectangle(out, (0, 0), (int(w * ratio), int(h * 0.12)), (45, 45, 55), -1)
    return out


def rotate(img, angle):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), borderValue=(30, 30, 30))


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    boards = {
        "gomoku": selftest.scene_gomoku()[0],
        "go": selftest.scene_go()[0],
        "xiangqi": selftest.scene_xiangqi(tmp)[0],
    }
    # 国际象棋用它的合成图 / chess uses its own synthetic image
    chess_img = selftest.scene_chess()[0]
    boards["chess"] = cv2.resize(chess_img, (800, 800))

    cases = {
        "原图": lambda x: x,
        "噪声 sigma=8": lambda x: add_noise(x, 8),
        "噪声 sigma=20": lambda x: add_noise(x, 20),
        "JPEG q=50": lambda x: jpeg_compress(x, 50),
        "JPEG q=25": lambda x: jpeg_compress(x, 25),
        "缩放 50%": lambda x: scale(x, 0.5),
        "遮挡顶部 12%": lambda x: occlude(x, 1.0),
        "旋转 3 度": lambda x: rotate(x, 3),
    }

    print(f"{'退化':<14}" + "".join(f"{g:>10}" for g in boards))
    print("-" * (14 + 10 * len(boards)))

    totals = {name: 0 for name in cases}
    passed = {name: 0 for name in cases}
    times: list[float] = []

    for case_name, fn in cases.items():
        row = f"{case_name:<14}"
        for game, img in boards.items():
            degraded = fn(img)
            t0 = time.perf_counter()
            quad = detect_board_quad(degraded, *DETECT[game])
            ok = False
            if quad is not None:
                try:
                    cfg = {"quad": quad, "templates": str(tmp)}
                    state = mod.create(game, cfg).read(degraded)
                    ok = state.ok and (state.extra.get("piece_count", 0) > 0 or
                                       state.extra.get("black_stones", 0) +
                                       state.extra.get("white_stones", 0) > 0)
                except Exception:
                    ok = False
            elapsed = (time.perf_counter() - t0) * 1000
            times.append(elapsed)
            totals[case_name] += 1
            passed[case_name] += ok
            row += f"{'✓' if ok else '✗':>10}"
        print(row)

    print()
    for name in cases:
        print(f"{name:<14} {passed[name]}/{totals[name]}")

    print(f"\n平均单次耗时（定位+识别）：{sum(times)/len(times):.0f}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
