"""帧来源：实时窗口 / 视频文件 / 图片目录 / 单张图片。

统一输出 ``FramePacket``，让上层（时间线、解说）不用关心画面是从哪来的。

Frame sources: live window / video file / image directory / single image.

All of them yield ``FramePacket``, so upper layers (timeline, commentary) do not
care where the frames come from.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .capture import Grabber

logger = logging.getLogger(__name__)

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


@dataclass
class FramePacket:
    """一帧画面 + 它的序号/时间戳/来源标签。

    One frame plus its index, timestamp and source label.
    """

    index: int
    image: np.ndarray
    timestamp: float  # 秒 / seconds
    source: str = ""


class FrameSource:
    """所有来源的基类。可迭代，迭代完自动释放。

    Base class for every source; iterable and released after iteration.
    """

    label = "source"

    def __iter__(self) -> Iterator[FramePacket]:  # pragma: no cover - 抽象 / abstract
        """逐帧产出。子类必须实现。

        Yield frames one by one; subclasses must implement this.
        """
        raise NotImplementedError

    def close(self) -> None:
        """释放底层资源（视频句柄、屏幕句柄）。可重复调用。

        Release underlying resources (video or screen handle); safe to call repeatedly.
        """
        pass

    def __enter__(self) -> "FrameSource":
        """支持 with 语句，退出时自动 close。

        Support the with statement; close on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束时释放资源。

        Release resources when the with block ends.
        """
        self.close()


class WindowSource(FrameSource):
    """实时画面：按 fps 抓窗口，抓到 max_frames 为止（None 表示一直抓）。

    Live screen: grab the window at fps until max_frames (None keeps going).
    """

    label = "window"

    def __init__(
        self,
        window: str | None = None,
        region: tuple[int, int, int, int] | None = None,
        backend: str = "auto",
        fps: float = 2.0,
        max_frames: int | None = None,
    ):
        """打开窗口或区域采集器；``fps`` 决定两帧之间的间隔。

        Open a window or region grabber; ``fps`` sets the gap between frames.
        """
        self.grabber = Grabber(backend=backend, region=region, window=window)
        self.interval = 1.0 / max(0.1, fps)
        self.max_frames = max_frames
        self.label = f"window:{window or 'screen'}"

    def __iter__(self):
        """按 fps 持续抓帧，直到 max_frames（None 表示一直抓）。

        Grab frames at fps until max_frames (None keeps going).
        """
        index = 0
        start = time.time()
        while self.max_frames is None or index < self.max_frames:
            frame = self.grabber.grab()
            yield FramePacket(index, frame, time.time() - start, self.label)
            index += 1
            time.sleep(self.interval)

    def close(self) -> None:
        """释放屏幕句柄。

        Release the screen handle.
        """
        if getattr(self, "grabber", None) is not None:
            self.grabber.close()


class VideoSource(FrameSource):
    """视频文件：按 sample_fps 抽帧，而不是逐帧全解，长视频快很多。

    Video file: sample at sample_fps instead of decoding every frame; much faster
    on long videos.
    """

    label = "video"

    def __init__(self, path: str | Path, sample_fps: float = 2.0, max_frames: int | None = None):
        """打开视频文件；``sample_fps`` 决定抽帧密度。

        Open a video file; ``sample_fps`` sets the sampling density.
        """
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
        """按 stride 抽帧产出（注意解码仍是逐帧的，见类文档）。

        Yield sampled frames by stride (decoding is still frame by frame, see the
        class doc).
        """
        if self.cap is None:
            logger.warning("视频已关闭，不再产出帧: %s", self.path.name)
            return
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
        """释放视频句柄。

        Release the video handle.
        """
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class ImageDirSource(FrameSource):
    """图片序列：按文件名排序当时间轴。

    Image sequence: sort by file name and use that as the timeline.
    """

    label = "frames"

    def __init__(self, directory: str | Path, max_frames: int | None = None):
        """收集目录下所有图片，按文件名排序当时间轴。

        Collect every image in the directory and sort by file name as the timeline.
        """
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
        """按文件名顺序逐张产出。

        Yield images in file-name order.
        """
        files = (
            self.files[: self.max_frames]
            if self.max_frames is not None
            else self.files
        )
        broken = 0
        for i, path in enumerate(files):
            img = cv2.imread(str(path))
            if img is None:
                broken += 1
                continue
            yield FramePacket(i, img, float(i), str(path))
        if broken:
            logger.warning("%s 里有 %d 张图读不出来，已跳过", self.directory.name, broken)


class StaticSource(FrameSource):
    """单张图片：只出一帧。

    Single image: yields one frame.
    """

    label = "image"

    def __init__(self, path: str | Path):
        """只记下路径，真正读图推迟到迭代时。

        Only record the path; reading the image waits until iteration.
        """
        self.path = Path(path)

    def __iter__(self):
        """只产出一帧。

        Yield exactly one frame.
        """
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
    """按传入的参数挑一个来源，优先级：image > video > frames > window。

    Pick a source from the arguments; priority: image > video > frames > window.
    """
    if image:
        return StaticSource(image)
    if video:
        return VideoSource(video, sample_fps=sample_fps, max_frames=max_frames)
    if frames:
        return ImageDirSource(frames, max_frames=max_frames)
    return WindowSource(
        window=window, region=region, backend=backend, fps=fps, max_frames=max_frames
    )
