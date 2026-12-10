"""屏幕采集层：找窗口 + 抓图。

只做图像采集，不碰任何游戏内存/进程。支持三种后端：

- ``dxcam``  : Windows DXGI Desktop Duplication，最快（可选依赖）
- ``mss``    : 跨平台，快，推荐
- ``pillow`` : Pillow 的 ImageGrab，零额外依赖，够用但慢

默认 ``auto``：按 dxcam -> mss -> pillow 的顺序挑第一个可用的。

Screen capture layer: find a window and grab frames. Image acquisition only -- never
touches game memory or processes. Three backends: ``dxcam`` (Windows DXGI Desktop
Duplication, fastest, optional), ``mss`` (cross-platform, fast, recommended), ``pillow``
(Pillow ImageGrab, no extra deps, slow but works). Default ``auto`` picks the first
available in the order dxcam -> mss -> pillow.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    class _POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def enable_dpi_awareness() -> None:
    """必须在创建任何窗口/抓图之前调用，否则高 DPI 下坐标和截图尺寸都会错。

    Call before creating any window or grabbing frames; otherwise DPI scaling skews both
    coordinates and image size.
    """
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception as exc:
            logger.debug("开启 DPI 感知失败（旧系统），继续用默认缩放: %s", exc)


def list_windows(keyword: str | None = None) -> list[tuple[int, str]]:
    """列出可见的顶层窗口标题，可按关键字过滤。

    List visible top-level window titles, optionally filtered by keyword.
    """
    if not IS_WINDOWS:
        return []
    results: list[tuple[int, str]] = []

    def _cb(hwnd, _lparam):
        if not _user32.IsWindowVisible(hwnd):
            return True
        length = _user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if keyword is None or keyword.lower() in title.lower():
            results.append((int(hwnd), title))
        return True

    _user32.EnumWindows(_WNDENUMPROC(_cb), 0)
    return results


def find_window(keyword: str) -> tuple[int, str] | None:
    """按标题子串找窗口，找不到返回 None。

    Find a window whose title contains the keyword; None if there is no match.
    """
    hits = list_windows(keyword)
    return hits[0] if hits else None


def get_client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """返回客户区在屏幕上的 (left, top, width, height)。

    Return the client area's (left, top, width, height) on screen.
    """
    if not IS_WINDOWS:
        raise RuntimeError("窗口定位仅支持 Windows")
    rect = _RECT()
    _user32.GetClientRect(hwnd, ctypes.byref(rect))
    origin = _POINT(0, 0)
    _user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return (
        origin.x,
        origin.y,
        rect.right - rect.left,
        rect.bottom - rect.top,
    )


class Grabber:
    """抓图器。

    region 用 (left, top, width, height) 的屏幕绝对坐标；None 表示整个主屏。
    传 ``window="窗口标题关键字"`` 则每次 grab 都跟随该窗口客户区。

    Screen grabber. ``region`` uses absolute screen coordinates (left, top, width,
    height); None means the whole primary screen. Passing ``window="title keyword"``
    makes every grab follow that window's client area.
    """

    def __init__(
        self,
        backend: str = "auto",
        region: tuple[int, int, int, int] | None = None,
        window: str | None = None,
        image: str | Path | None = None,
        monitor_index: int = 1,
    ):
        """打开采集后端；``image`` 给定时退化为读单张图片。

        Open the capture backend; giving ``image`` degrades to reading a single image.
        """
        self.backend = backend
        self.region = region
        self.window_keyword = window
        self.image_path = Path(image) if image else None
        self.monitor_index = monitor_index

        self._hwnd: int | None = None
        self._sct = None
        self._cam = None
        self._static: np.ndarray | None = None

        if self.image_path is not None:
            self.backend = "file"
            self._static = self._load_image(self.image_path)
            return

        if backend == "auto":
            self.backend = self._pick_backend()
        self._init_backend()
        if window:
            self._resolve_window()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _pick_backend() -> str:
        """按 dxcam -> mss -> pillow 挑第一个能 import 的后端。

        一个都装不上时退回 pillow（Pillow 本身就是 PIL 的模块，几乎必然存在）；
        每个候选失败的原因都记进 debug 日志——"为什么没走 dxcam" 是排查
        采集卡顿的常见第一个问题。

        Pick the first backend in the order dxcam -> mss -> pillow that imports. If none
        is installed, fall back to pillow (Pillow ships with PIL, so it is nearly always
        there). Every failed candidate and its reason goes to the debug log: "why isn't
        dxcam being used" is the usual first question when capture stutters.
        """
        for name in ("dxcam", "mss", "pillow"):
            try:
                __import__(name)
                logger.debug("采集后端选用: %s", name)
                return name
            except Exception as exc:
                logger.debug("采集后端 %s 不可用: %s", name, exc)
                continue
        logger.warning("没有任何采集后端可用，退回 pillow（可能导入失败）")
        return "pillow"

    def _init_backend(self) -> None:
        if self.backend == "mss":
            import mss

            self._sct = mss.mss()
        elif self.backend == "dxcam":
            import dxcam

            self._cam = dxcam.create(output_idx=0, output_color="BGR")
            if self._cam is None:
                raise RuntimeError("dxcam 初始化失败，改用 --backend mss")
        elif self.backend == "pillow":
            from PIL import ImageGrab  # noqa: F401

        elif self.backend == "file":
            pass
        else:
            raise ValueError(f"未知后端: {self.backend}")

    def _resolve_window(self) -> None:
        hit = find_window(self.window_keyword or "")
        if hit is None:
            raise LookupError(
                f"没找到标题包含 {self.window_keyword!r} 的窗口。"
                f"当前可见窗口: {[t for _, t in list_windows()][:20]}"
            )
        self._hwnd = hit[0]

    @staticmethod
    def _load_image(path: Path) -> np.ndarray:
        import cv2

        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f"读不到图片: {path}")
        return img

    # ------------------------------------------------------------------ grab
    def _current_region(self) -> tuple[int, int, int, int]:
        if self._hwnd is not None:
            left, top, width, height = get_client_rect(self._hwnd)
            if width <= 0 or height <= 0:
                raise RuntimeError("目标窗口已最小化或不可见")
            return left, top, width, height
        if self.region is not None:
            return self.region
        return (0, 0, 0, 0)  # 0,0,0,0 表示整个主屏 / 0,0,0,0 means the whole primary screen

    def grab(self) -> np.ndarray:
        """返回 BGR 格式的 numpy 图像。

        Return a BGR numpy image.
        """
        if self.backend == "file":
            if self._static is None:
                self._static = self._load_image(self.image_path)  # type: ignore[arg-type]
            return self._static.copy()

        left, top, width, height = self._current_region()

        if self.backend == "mss":
            if left == 0 and top == 0 and width == 0 and height == 0:
                mon = self._sct.monitors[self.monitor_index]
            else:
                mon = {"left": left, "top": top, "width": width, "height": height}
            shot = self._sct.grab(mon)
            arr = np.asarray(shot)
            return arr[:, :, :3].copy()

        if self.backend == "dxcam":
            if left == 0 and top == 0 and width == 0 and height == 0:
                frame = self._cam.grab()
            else:
                frame = self._cam.grab(region=(left, top, left + width, top + height))
            if frame is None:
                # DXGI 在画面无变化时会返回 None，稍等再取一帧
                # DXGI returns None when the screen did not change; wait and grab again
                time.sleep(0.02)
                frame = self._cam.grab()
                if frame is None:
                    raise RuntimeError("dxcam 未取到帧（画面无更新）")
            return frame

        # pillow
        from PIL import ImageGrab

        if left == 0 and top == 0 and width == 0 and height == 0:
            img = ImageGrab.grab(all_screens=True)
        else:
            img = ImageGrab.grab(
                bbox=(left, top, left + width, top + height), all_screens=True
            )
        return np.asarray(img)[:, :, ::-1].copy()

    def close(self) -> None:
        """释放后台采集句柄。可重复调用。

        Release the background capture handle. Safe to call more than once.
        """
        if self._sct is not None:
            self._sct.close()
            self._sct = None
        if self._cam is not None:
            try:
                self._cam.release()
            except Exception as exc:  # 释放失败不影响退出，但留个记录 / keep going, but log it
                logger.debug("dxcam release 失败: %s", exc)
            self._cam = None

    def __enter__(self) -> "Grabber":
        """支持 ``with Grabber(...) as g:``，退出时自动释放。

        Support ``with Grabber(...) as g:``; the handle is released on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束（含异常）时释放采集句柄。

        Release the capture handle when the with block ends, even on error.
        """
        self.close()
