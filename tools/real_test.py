"""用抓到的真实图跑识别，报告耗时和成功率。

    python tools/real_test.py
"""

from __future__ import annotations

import sys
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

import gameread.games  # noqa: E402,F401
from gameread import adapter as mod  # noqa: E402
from gameread.board_detect import detect_board_quad  # noqa: E402

REAL = ROOT / "tests" / "real"
SHAPES = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (8, 8)}
DETECT = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (9, 9)}
LABELS = {
    "gomoku": "五子棋", "go": "围棋", "xiangqi": "中国象棋", "chess": "国际象棋",
    "mahjong_soul": "雀魂麻将", "hearthstone": "炉石", "balatro": "小丑牌",
}


def shrink(quad, ratio):
    pts = np.asarray(quad, np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    return (center + (pts - center) * ratio).tolist()


def main() -> int:
    if not REAL.is_dir():
        print("先建 tests/real/ 目录，再把真实截图放进去（命名规则见目录里的 README）")
        return 1

    files = sorted(p for p in REAL.iterdir() if p.suffix.lower() in {".jpg", ".png", ".jpeg"})
    if not files:
        print("tests/real 里还没有截图。")
        print("把真实游戏截图放进去，命名成 gomoku_1.png / xiangqi_1.png 这种就能跑。")
        return 1

    expected: dict = {}
    expected_file = REAL / "expected.json"
    if expected_file.exists():
        import json

        try:
            expected = json.loads(expected_file.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"expected.json 解析失败：{exc}")

    stats: dict[str, dict] = {}
    rows: list[tuple] = []

    for path in files:
        game = path.stem.rsplit("_", 1)[0]
        if game not in LABELS:
            continue
        img = cv2.imread(str(path))
        if img is None:
            continue
        entry = stats.setdefault(game, {"total": 0, "locate": 0, "read": 0, "ms": []})
        entry["total"] += 1

        t0 = time.perf_counter()
        quad = None
        if game in SHAPES:
            quad = detect_board_quad(img, *DETECT[game])
        t1 = time.perf_counter()

        cfg: dict = {"templates": str(ROOT / "templates" / game)}
        if quad is not None:
            cfg["quad"] = quad
        state = None
        try:
            adapter = mod.create(game, cfg)
            state = adapter.read(img)
        except Exception as exc:
            state = None
            err = f"{type(exc).__name__}: {exc}"[:60]
        else:
            err = ""
        t2 = time.perf_counter()

        ms = (t2 - t0) * 1000.0
        entry["ms"].append(ms)
        if quad is not None:
            entry["locate"] += 1
        ok = state is not None and state.ok
        if ok:
            entry["read"] += 1

        detail = ""
        if state is not None and state.board:
            detail = f"棋子{state.extra.get('piece_count', '')}"
        elif state is not None:
            detail = f"手牌{state.extra.get('hand_count', '')}"

        exp = expected.get(path.name)
        mark = ""
        if exp:
            ok_exp = True
            if "pieces" in exp:
                ok_exp = ok_exp and state is not None and state.extra.get("piece_count") == exp["pieces"]
            if "hand" in exp:
                ok_exp = ok_exp and state is not None and state.extra.get("hand_count") == exp["hand"]
            if "jokers" in exp:
                ok_exp = ok_exp and state is not None and state.extra.get("joker_count") == exp["jokers"]
            mark = "  期望✓" if ok_exp else "  期望✗"

        rows.append((game, path.name, f"{ms:.0f}ms", quad is not None, ok, detail + mark, err))

    print(f"{'游戏':<10}{'图':<22}{'耗时':>8}{'定位':>6}{'识别':>6}  备注")
    for game, name, ms, located, ok, detail, err in rows:
        print(f"{LABELS[game]:<10}{name:<22}{ms:>8}{'✓' if located else '✗':>6}"
              f"{'✓' if ok else '✗':>6}  {detail}{err}")

    print(f"\n{'游戏':<10}{'张数':>5}{'定位成功':>9}{'识别成功':>9}{'平均耗时':>10}")
    for game, entry in stats.items():
        n = entry["total"]
        avg = sum(entry["ms"]) / n
        print(f"{LABELS[game]:<10}{n:>5}{entry['locate']:>9}{entry['read']:>9}{avg:>9.0f}ms")

    total = sum(e["total"] for e in stats.values())
    loc = sum(e["locate"] for e in stats.values())
    rd = sum(e["read"] for e in stats.values())
    print(f"\n合计 {total} 张，定位成功 {loc}，识别成功 {rd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
