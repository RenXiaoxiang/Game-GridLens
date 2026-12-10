"""验证 8 种增强牌的识别。

做法：按各增强的典型色调造牌，看分类器能不能分对。

Verify recognition of the 8 enhancement types. Cards are generated from each
enhancement's typical hue to see whether the classifier gets them right.
"""

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill import enhancement as enh  # noqa: E402

# (期望 id, HSV) / (expected id, HSV)
CASES = [
    ("gold", (30, 200, 220)),
    ("lucky", (70, 150, 180)),
    ("bonus", (120, 150, 200)),
    ("mult", (0, 180, 180)),
    ("glass", (0, 10, 250)),
    ("steel", (0, 20, 140)),
    ("stone", (0, 20, 70)),
]

# 普通白牌：中高亮、低饱和，不属于任何增强 / plain white card: mid-high brightness, low saturation — no enhancement
NORMAL = (0, 6, 222)


def make_card(hsv_value) -> np.ndarray:
    h, s, v = hsv_value
    hsv = np.full((93, 110, 3), (h, s, v), np.uint8)
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    cv2.rectangle(bgr, (12, 12), (98, 80), (255, 255, 255), 2)
    return bgr


def main() -> int:
    ok = 0
    for expected, hsv in CASES:
        result = enh.classify(make_card(hsv))
        good = result["id"] == expected
        ok += good
        print(f"[{'PASS' if good else 'FAIL'}] {enh.ENHANCE_NAMES[expected]:4s} "
              f"HSV{hsv} -> {result['id']} (conf {result['confidence']})")

    normal = enh.classify(make_card(NORMAL))
    normal_ok = normal["id"] is None
    print(f"[{'PASS' if normal_ok else 'FAIL'}] 普通牌 HSV{NORMAL} -> {normal['id']}")

    # 加成计算 / bonus calculation
    aug = enh.augment_scores(
        ["AS", "KH", "2C"],
        {"AS": "bonus", "KH": "mult", "2C": "steel"},
    )
    print(f"\n增强加成：+{aug['chips']} 筹码，+{aug['mult']} 倍率，"
          f"×{aug['x_mult']}，${aug['money']}")
    aug_ok = aug["chips"] == 30 and aug["mult"] == 4 and aug["x_mult"] == 1.5

    total = ok + int(normal_ok) + int(aug_ok)
    print(f"\n{total}/{len(CASES) + 2} 通过")
    return 0 if total == len(CASES) + 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
