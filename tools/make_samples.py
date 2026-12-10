#!/usr/bin/env python
"""生成离线样例：合成截图 + 配套配置 + 模板。

这样不启动任何游戏也能跑通整条链路::

    python tools/make_samples.py
    python run.py --game xiangqi --image tests/samples/xiangqi.png --config tests/samples/xiangqi.json
"""

from __future__ import annotations

import json
import sys
import pathlib
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import selftest  # noqa: E402


def _rel(path) -> str:
    """把路径写成相对项目根的形式。

    直接写 ``str(绝对路径)`` 会把本机用户名带进生成的样例配置——虽然
    ``tests/samples/`` 在 gitignore 里，但这类文件一旦被 `git add -f`
    就会把 ``C:\\Users\\<用户名>`` 推到远端。相对路径则和机器无关。
    """
    try:
        return pathlib.Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return pathlib.Path(path).name


def _dump(name: str, img, cfg: dict, out: Path) -> None:
    cv2.imwrite(str(out / f"{name}.png"), img)
    with open(out / f"{name}.json", "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    print(f"  {name}.png / {name}.json")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    out = ROOT / "tests" / "samples"
    out.mkdir(parents=True, exist_ok=True)
    print("生成样例到", out)

    img, quad, _ = selftest.scene_xiangqi(out)
    _dump("xiangqi", img, {"quad": quad, "out_size": [720, 800], "templates": _rel(out)}, out)

    img, quad, expected = selftest.scene_chess()
    _dump("chess", img, {"quad": quad, "out_size": [800, 800], "templates": _rel(out / "none")}, out)

    img, quad, _ = selftest.scene_go()
    _dump("go", img, {"quad": quad, "board_size": 19, "out_size": [1024, 1024]}, out)

    img, labels = selftest.scene_mahjong()
    W, H = img.shape[1], img.shape[0]
    x0, y0 = int(0.22 * W), int(0.855 * H)
    aw, ah = int(0.56 * W), int(0.115 * H)
    tw = aw / len(labels)
    for i, lab in enumerate(labels):
        x1 = int(round(x0 + i * tw))
        patch = img[y0 : y0 + ah, x1 : x1 + int(tw)]
        cv2.imwrite(str(out / f"{lab}.png"), cv2.resize(patch, (64, 96)))
    _dump(
        "mahjong",
        img,
        {"hand_slots": len(labels), "templates": _rel(out)},
        out,
    )

    img, _count = selftest.scene_hearthstone()
    _dump("hearthstone", img, {"ocr": False}, out)

    print("完成。样例图里的牌/棋子图案是程序画的，只用于自测。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
