"""从一张 Balatro 截图里裁出小丑牌，做成模板。

    python tools/cut_jokers.py tests/real/balatro_0.png

输出到 tests/jokers_cut/，按槽位命名 slot0.png ~ slot4.png。
把每张改成小丑牌的名字（如 Baron.png）放进 templates/balatro/jokers/ 即可。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gameread.games  # noqa: E402,F401
from gameread import vision  # noqa: E402
from gameread.config import load_config  # noqa: E402
from gameread.games.balatro import BalatroAdapter  # noqa: E402
from gameread.adapter import region_px  # noqa: E402


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser()
    parser.add_argument("image", help="Balatro 截图路径")
    parser.add_argument("--out", default="tests/jokers_cut", help="输出目录")
    args = parser.parse_args()

    img = cv2.imread(args.image)
    if img is None:
        print(f"读不到图片：{args.image}")
        return 1

    cfg = load_config("balatro")
    adapter = BalatroAdapter(cfg)
    box = region_px(cfg["areas"]["jokers"], img.shape[1], img.shape[0])
    if not box:
        print("配置里没有 jokers 区域")
        return 1

    region = vision.crop(img, box)
    slots = int(cfg.get("joker_slots", 5))
    flags, scores = adapter._occupied_flags(region, slots)
    width = region.shape[1] / float(slots)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    saved = 0
    for i, (occupied, score) in enumerate(zip(flags, scores)):
        if not occupied:
            continue
        patch_box = (int(box[0] + i * width), box[1], int(width), box[3])
        patch = vision.crop(img, patch_box)
        path = out / f"slot{i}.png"
        cv2.imwrite(str(path), patch)
        saved += 1
        print(f"  {path}  (占用分 {score:.1f})")

    print(f"\n裁出 {saved} 张，目录 {out}")
    print("改名为小丑牌名（如 Baron.png）后放进 templates/balatro/jokers/")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
