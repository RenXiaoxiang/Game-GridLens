"""帧来源：实时窗口 / 视频文件 / 图片目录 / 单张图片。

统一输出 ``FramePacket``，让上层（时间线、解说）不用关心画面是从哪来的。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .capture import Grabber

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


@dataclass
class FramePacket:
    """一帧画面 + 它的序号/时间戳/来源标签。"""

    index: int
    image: np.ndarray
    timestamp: float  # 秒
    source: str = ""


class FrameSource:
    """所有来源的基类。可迭代，迭代完自动释放。"""

    label = "source"

    def __iter__(self) -> Iterator[FramePacket]:  # pragma: no cover - 抽象
        """逐帧产出。子类必须实现。"""
        raise NotImplementedError

    def close(self) -> None:
        """释放底层资源（视频句柄、屏幕句柄）。可重复调用。"""
        pass

    def __enter__(self) -> "FrameSource":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class WindowSource(FrameSource):
    """实时画面：按 fps 抓窗口，抓到 max_frames 为止（None 表示一直抓）。"""

    label = "window"

    def __init__(
        self,
        window: str | None = None,
        region: tuple[int, int, int, int] | None = None,
        backend: str = "auto",
        fps: float = 2.0,
        max_frames: int | None = None,
    ):
        self.grabber = Grabber(backend=backend, region=region, window=window)
        self.interval = 1.0 / max(0.1, fps)
        self.max_frames = max_frames
        self.label = f"window:{window or 'screen'}"

    def __iter__(self):
        index = 0
        start = time.time()
        while self.max_frames is None or index < self.max_frames:
            frame = self.grabber.grab()
            yield FramePacket(index, frame, time.time() - start, self.label)
            index += 1
            time.sleep(self.interval)

    def close(self) -> None:
        self.grabber.close()


class VideoSource(FrameSource):
    """视频文件：按 sample_fps 抽帧，而不是逐帧全解，长视频快很多。"""

    label = "video"

    def __init__(self, path: str | Path, sample_fps: float = 2.0, max_frames: int | None = None):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"视频不存在: {self.path}")
        self.cap = cv2.VideoCapture(str(self.path))
        if not self.cap.isOpened():
            raise RuntimeError(f"打不开视频（缺解码器？）: {self.path}")
        self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if not (1.0 <= self.fps <= 240.0):
            self.fps = 25.0
        self.stride = max(1, int(round(self.fps / max(0.1, sample_fps))))
        self.max_frames = max_frames
        self.label = f"video:{self.path.name}"

    def __iter__(self):
        index = 0
        emitted = 0
        while True:
            ok, frame = self.cap.read()
            if not ok:
                break
            if index % self.stride == 0:
                yield FramePacket(index, frame, index / self.fps, self.label)
                emitted += 1
                if self.max_frames is not None and emitted >= self.max_frames:
                    break
            index += 1

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class ImageDirSource(FrameSource):
    """图片序列：按文件名排序当时间轴。"""

    label = "frames"

    def __init__(self, directory: str | Path, max_frames: int | None = None):
        self.directory = Path(directory)
        if not self.directory.is_dir():
            raise FileNotFoundError(f"目录不存在: {self.directory}")
        self.files = sorted(
            p for p in self.directory.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES
        )
        if not self.files:
            raise FileNotFoundError(f"目录里没有图片: {self.directory}")
        self.max_frames = max_frames
        self.label = f"frames:{self.directory.name}"

    def __iter__(self):
        for i, path in enumerate(self.files[: self.max_frames] if self.max_frames else self.files):
            img = cv2.imread(str(path))
            if img is None:
                continue
            yield FramePacket(i, img, float(i), str(path))


class StaticSource(FrameSource):
    """单张图片：只出一帧。"""

    label = "image"

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def __iter__(self):
        img = cv2.imread(str(self.path))
        if img is None:
            raise FileNotFoundError(f"读不到图片: {self.path}")
        yield FramePacket(0, img, 0.0, str(self.path))


def open_source(
    window: str | None = None,
    region: tuple[int, int, int, int] | None = None,
    image: str | Path | None = None,
    video: str | Path | None = None,
    frames: str | Path | None = None,
    backend: str = "auto",
    fps: float = 2.0,
    sample_fps: float = 2.0,
    max_frames: int | None = None,
) -> FrameSource:
    """按传入的参数挑一个来源，优先级：image > video > frames > window。"""
    if image:
        return StaticSource(image)
    if video:
        return VideoSource(video, sample_fps=sample_fps, max_frames=max_frames)
    if frames:
        return ImageDirSource(frames, max_frames=max_frames)
    return WindowSource(
        window=window, region=region, backend=backend, fps=fps, max_frames=max_frames
    )
