#!/usr/bin/env python
"""生成一个演示视频：象棋开局走三步，用来验证「视频 → 事件 → 解说」整条链路。

    python tools/make_demo_video.py
    python run.py --game xiangqi --video tests/demo_xiangqi.mp4 \
        --config tests/samples/xiangqi.json --commentary

视频内容（红先）：
    1. 红炮二平五   (7,7) -> (7,4)
    2. 黑马 8 进 7   (0,7) -> (2,6)
    3. 红马二进三    (9,7) -> (7,6)
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import selftest  # noqa: E402


def _move(layout: list[str], src, dst) -> list[str]:
    grid = [list(row) for row in layout]
    r0, c0 = src
    r1, c1 = dst
    grid[r1][c1] = grid[r0][c0]
    grid[r0][c0] = "."
    return ["".join(row) for row in grid]


def main() -> int:
    import argparse

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", help="改成导出图片序列到这个目录，而不是生成视频")
    cli_args = parser.parse_args()

    out_dir = ROOT / "tests" / "samples"
    out_dir.mkdir(parents=True, exist_ok=True)
    video_path = ROOT / "tests" / "demo_xiangqi.mp4"

    layout = selftest.XIANGQI_OPENING
    # 先写模板（识别要用） / write the templates first (recognition needs them)
    selftest.render_xiangqi(layout, out_dir)

    layouts = [layout]
    layout = _move(layout, (7, 7), (7, 4))   # 炮二平五
    layouts.append(layout)
    layout = _move(layout, (0, 7), (2, 6))   # 马8进7
    layouts.append(layout)
    layout = _move(layout, (9, 7), (7, 6))   # 马二进三
    layouts.append(layout)

    frames = [selftest.render_xiangqi(l, None)[0] for l in layouts]

    if cli_args.frames:
        import pathlib

        seq_dir = pathlib.Path(cli_args.frames)
        seq_dir.mkdir(parents=True, exist_ok=True)
        for i, img in enumerate(frames):
            cv2.imwrite(str(seq_dir / f"{i:03d}.png"), img)
        print(f"已导出 {len(frames)} 张图片到 {seq_dir}")
        return 0

    H, W = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (W, H))
    if not writer.isOpened():
        print("VideoWriter 打不开，检查 OpenCV 是否带 mp4 编码", file=sys.stderr)
        return 1
    for img in frames:
        for _ in range(20):  # 每个局面约 0.66 秒
            writer.write(img)
    writer.release()
    print(f"已生成: {video_path}  ({len(frames)} 个局面 x 20 帧 @30fps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
