"""临时：测从未覆盖过的路径（视频输入、图片序列、overlay、CLI 分析）。"""

import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import selftest  # noqa: E402
import gameread.games  # noqa: E402,F401
from gameread import adapter as mod  # noqa: E402
from gameread.overlay import render, side_by_side  # noqa: E402
from gameread.schema import GameState  # noqa: E402
from gameread.sources import ImageDirSource, StaticSource, VideoSource  # noqa: E402
from gameread.timeline import Timeline  # noqa: E402


def check(name, fn):
    try:
        result = fn()
        print(f"[OK]   {name}: {result}")
    except Exception as exc:
        print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")


def main():
    tmp = Path(tempfile.mkdtemp())

    # ---- 图片序列
    img, quad, _b, _w = selftest.scene_gomoku()
    seq = tmp / "seq"
    seq.mkdir()
    cv2.imwrite(str(seq / "001.png"), img)
    cv2.imwrite(str(seq / "002.png"), img)

    def read_frames():
        frames = list(ImageDirSource(seq))
        return f"{len(frames)} 帧，shape={frames[0].image.shape}"

    check("ImageDirSource", read_frames)

    # ---- 视频
    video = tmp / "v.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30,
                             (img.shape[1], img.shape[0]))
    for _ in range(20):
        writer.write(img)
    writer.release()

    def read_video():
        frames = list(VideoSource(video, sample_fps=2))
        return f"{len(frames)} 帧，t={[round(f.timestamp, 2) for f in frames[:3]]}"

    check("VideoSource", read_video)

    # ---- StaticSource
    single = tmp / "one.png"
    cv2.imwrite(str(single), img)
    check("StaticSource", lambda: len(list(StaticSource(single))))

    # ---- overlay 对空 state / 非棋盘 state
    empty = GameState(game="gomoku")
    check("render 空 state", lambda: render(img, empty).shape)
    check("side_by_side 空 state", lambda: side_by_side(img, empty).shape)

    bal = GameState(game="balatro")
    bal.extra = {"hand": ["AS", "KH"], "jokers": ["Baron"]}
    check("render balatro state", lambda: render(img, bal).shape)

    # ---- timeline 对 balatro（没有 board，只有 hand）
    tl = Timeline(stable_frames=1)
    s1 = GameState(game="balatro")
    s1.extra = {"hand": ["AS", "KH"]}
    s2 = GameState(game="balatro")
    s2.extra = {"hand": ["AS"]}
    tl.push(s1, 0.0)
    ev = tl.push(s2, 1.0)
    check("timeline balatro 出牌", lambda: ev.detail if ev else "无事件")

    # ---- adapter 在序列上跑完整流程
    adapter = mod.create("gomoku", {"quad": quad, "out_size": [1024, 1024]})
    out = []
    for packet in ImageDirSource(seq):
        state = adapter.read(packet.image)
        out.append(state.ok)
    check("图片序列跑识别", lambda: f"{sum(out)}/{len(out)} 成功")


if __name__ == "__main__":
    main()
