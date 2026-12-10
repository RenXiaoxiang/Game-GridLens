"""验证「从小丑牌的样子识别持有哪张」的完整链路。

做法：造 3 张小丑模板 + 一张合成图，看能不能按图案认出名字。

Verify the full pipeline that identifies a held joker from its look. Three joker
templates plus one composite image are used to check recognition by pattern.
"""

import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.games.balatro import BalatroAdapter  # noqa: E402
from gameread.skill.balatro import joker_effects  # noqa: E402

W, H = 1280, 720


def make_joker_patch(brightness: int, mark: int) -> np.ndarray:
    """做一张假小丑牌：底色 + 一个暗斑，用来区分不同牌。尺寸和槽位一致。

    Make a fake joker card: base color plus a dark spot to tell cards apart.
    The size matches the slot.
    """
    patch = np.full((93, 110, 3), brightness, np.uint8)
    cv2.circle(patch, (55, 46), 20, (max(0, brightness - 80),) * 3, -1)
    cv2.putText(patch, str(mark), (8, 84), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                (255 - brightness,) * 3, 2)
    return patch


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    jdir = tmp / "jokers"
    jdir.mkdir()

    specs = [("Baron", 220, 1), ("Blueprint", 150, 2), ("Memento", 100, 3)]
    for name, bright, mark in specs:
        cv2.imwrite(str(jdir / f"{name}.png"), make_joker_patch(bright, mark))

    img = np.full((H, W, 3), (28, 36, 46), np.uint8)

    # 小丑区：3 张，铺满各自槽位 / joker area: 3 cards filling their slots
    jx, jy, jw, jh = int(0.285 * W), int(0.44 * H), int(0.43 * W), int(0.13 * H)
    slot_w = jw / 5
    for i, (_name, bright, mark) in enumerate(specs):
        x1 = int(jx + i * slot_w)
        patch = make_joker_patch(bright, mark)
        img[jy : jy + patch.shape[0], x1 + 2 : x1 + 2 + patch.shape[1]] = patch

    # 手牌区：只放 2 张，避免干扰 / hand area: only 2 cards to avoid interference
    hx, hy, hw, hh = int(0.20 * W), int(0.775 * H), int(0.60 * W), int(0.185 * H)
    for i in range(2):
        x1 = hx + int(i * hw / 8)
        cv2.rectangle(img, (x1 + 4, hy + 20), (x1 + int(hw / 8) - 4, hy + hh - 4),
                      (230, 230, 235), -1)

    adapter = BalatroAdapter({"templates": str(tmp)})
    state = adapter.read(img)

    jokers = state.extra.get("jokers") or []
    print("识别到的小丑牌:", jokers)
    for info in joker_effects(jokers):
        print(f"  {info['name']}：{info['effect']}")

    expected = {name for name, _b, _m in specs}
    ok = set(jokers) == expected
    print(f"\n{'PASS' if ok else 'FAIL'} 三张小丑牌全部认对")
    print(f"手牌数 {state.extra.get('hand_count')}，小丑牌数 {state.extra.get('joker_count')}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
