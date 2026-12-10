"""输入源回归：视频 / 图片序列 / 单图 / 优先级 / 关闭行为。

Input source regression: video, image sequence, single image, priority, closing.

以前 sources.py 完全没有测试，而所有输入都要经过它。这里盯的是几类
「出错时不报错、只是安静地少产出」的问题——那比抛异常更难查。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from gameread.sources import (  # noqa: E402
    FramePacket,
    ImageDirSource,
    StaticSource,
    VideoSource,
    open_source,
)

DEMO_VIDEO = ROOT / "tests" / "demo_xiangqi.mp4"
results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    """记录一项断言并打印。

    Record one assertion and print it.
    """
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


def _png(directory: str | Path, name: str, value: int = 0) -> Path:
    """写一张纯色小图，返回路径。

    Write a small solid-colour image and return its path.
    """
    path = Path(directory) / name
    ok = cv2.imwrite(str(path), np.full((8, 8, 3), value, np.uint8))
    assert ok, f"写图失败: {path}"
    return path


def test_image_dir() -> None:
    """图片序列：排序、上限、坏图。

    Image sequence: ordering, frame limit, broken files.
    """
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(3):
            _png(tmp, f"{i}.png", i * 40)
        # 混入一个非图片文件，必须被忽略 / a non-image file must be ignored
        (Path(tmp) / "notes.txt").write_text("x", encoding="utf-8")

        packets = list(ImageDirSource(tmp))
        check("图片序列只收图片，按文件名排序", len(packets) == 3, f"{len(packets)} 帧")
        check(
            "图片序列时间轴单调递增",
            all(b.timestamp >= a.timestamp for a, b in zip(packets, packets[1:])),
        )

        check(
            "图片序列 max_frames=2 只出 2 帧",
            len(list(ImageDirSource(tmp, max_frames=2))) == 2,
        )
        # 修复点：以前 max_frames=0 被当成「不限」，会产出全部
        check(
            "图片序列 max_frames=0 出 0 帧（以前会产出全部）",
            len(list(ImageDirSource(tmp, max_frames=0))) == 0,
        )

    # 空目录 / 目录不存在 / empty or missing directory
    with tempfile.TemporaryDirectory() as empty:
        try:
            ImageDirSource(empty)
            check("空目录应报错", False)
        except FileNotFoundError:
            check("空目录报 FileNotFoundError", True)
    try:
        ImageDirSource(ROOT / "不存在的目录")
        check("目录不存在应报错", False)
    except FileNotFoundError:
        check("不存在的目录报 FileNotFoundError", True)

    # 全是坏图：跳过但不抛异常 / all images broken: skipped, no exception
    with tempfile.TemporaryDirectory() as bad:
        (Path(bad) / "x.png").write_bytes(b"not an image")
        src = ImageDirSource(bad)
        check("坏图被跳过而不是抛异常", len(list(src)) == 0)


def test_static() -> None:
    """单图：只出一帧，读不到就报错。

    Single image: exactly one frame; unreadable input raises.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = _png(tmp, "one.png")
        packets = list(StaticSource(path))
        check("单图只出 1 帧", len(packets) == 1)
        check("单图帧序号为 0", packets and packets[0].index == 0)

    try:
        list(StaticSource(ROOT / "不存在.png"))
        check("读不到图片应报错", False)
    except FileNotFoundError:
        check("读不到图片报 FileNotFoundError", True)


def test_video() -> None:
    """视频：抽帧、上限、关闭后迭代。

    Video: sampling, frame limit, iterating after close.
    """
    if not DEMO_VIDEO.exists():
        check("跳过视频用例（缺 tests/demo_xiangqi.mp4）", True)
        return

    src = VideoSource(DEMO_VIDEO, sample_fps=1.0)
    packets = list(src)
    src.close()
    check("视频能产出帧", len(packets) > 0, f"{len(packets)} 帧")
    check(
        "视频帧是 3 通道彩色图",
        packets and packets[0].image.ndim == 3 and packets[0].image.shape[2] == 3,
        str(packets[0].image.shape) if packets else "",
    )

    src2 = VideoSource(DEMO_VIDEO, sample_fps=1.0, max_frames=2)
    n = len(list(src2))
    src2.close()
    check("视频 max_frames=2 生效", n == 2, f"{n} 帧")

    # 修复点：以前关闭后再迭代会 AttributeError: 'NoneType' has no attribute 'read'
    src3 = VideoSource(DEMO_VIDEO, sample_fps=1.0)
    src3.close()
    try:
        after = list(src3)
        check("视频关闭后再迭代返回空而不是崩", after == [])
    except AttributeError as exc:
        check("视频关闭后再迭代返回空而不是崩", False, str(exc))

    try:
        VideoSource(ROOT / "不存在.mp4")
        check("视频不存在应报错", False)
    except FileNotFoundError:
        check("视频不存在报 FileNotFoundError", True)


def test_open_source() -> None:
    """来源选择优先级：image > video > frames > window。"""
    check(
        "同时给 image 和 video 时选 image",
        isinstance(open_source(image="a.png", video="b.mp4"), StaticSource),
    )

    with tempfile.TemporaryDirectory() as tmp:
        _png(tmp, "a.png")
        check(
            "只给 frames 时选图片序列",
            isinstance(open_source(frames=tmp), ImageDirSource),
        )


def test_frame_packet() -> None:
    """FramePacket 是纯数据，字段名别改（各适配器和 GUI 都依赖）。"""
    pkt = FramePacket(3, np.zeros((4, 4, 3), np.uint8), 1.5, "video:x.mp4")
    check(
        "FramePacket 字段齐全",
        pkt.index == 3 and pkt.timestamp == 1.5 and pkt.source == "video:x.mp4",
    )


def main() -> int:
    """跑全部用例。

    Run every case.
    """
    test_frame_packet()
    test_static()
    test_image_dir()
    test_video()
    test_open_source()

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
