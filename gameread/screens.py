"""枚举本机显示器，供 GUI 下拉框选择。

只用 ctypes 调 Win32 API，不依赖第三方库。坐标是物理像素，
调用前必须已经 enable_dpi_awareness()，否则高 DPI 下会缩水。
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

import ctypes
import sys
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"


@dataclass
class Monitor:
    """一个显示器：编号、标签、左上角坐标和尺寸。"""
    index: int          # 从 0 开始
    device: str         # 例如 \\\\.\\DISPLAY1
    left: int
    top: int
    width: int
    height: int
    primary: bool

    @property
    def rect(self) -> tuple[int, int, int, int]:
        """返回 (left, top, width, height)，直接喂给抓图器。"""
        return (self.left, self.top, self.width, self.height)

    def label(self) -> str:
        """下拉框里显示的名字，带编号和分辨率。"""
        tag = "  [主屏]" if self.primary else ""
        return f"{self.index + 1}. {self.device}  {self.width}×{self.height}{tag}"


def list_monitors() -> list[Monitor]:
    """枚举所有显示器；枚举失败时返回一个标了「枚举失败」的兜底项。"""
    if not IS_WINDOWS:
        return [Monitor(0, "screen", 0, 0, 1920, 1080, True)]

    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)

    class RECT(ctypes.Structure):
        """Win32 的 RECT 结构。"""
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    class MONITORINFOEXW(ctypes.Structure):
        """Win32 的 MONITORINFOEXW 结构（含设备名）。"""
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", RECT),
            ("rcWork", RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32),
        ]

    monitors: list[Monitor] = []

    def _callback(hmonitor, hdc, lprect, lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            r = info.rcMonitor
            monitors.append(
                Monitor(
                    index=len(monitors),
                    device=info.szDevice,
                    left=int(r.left),
                    top=int(r.top),
                    width=int(r.right - r.left),
                    height=int(r.bottom - r.top),
                    primary=bool(info.dwFlags & 0x1),
                )
            )
        return True

    proc = ctypes.WINFUNCTYPE(
        ctypes.c_int,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(RECT),
        wintypes.LPARAM,
    )(_callback)
    user32.EnumDisplayMonitors(0, 0, proc, 0)

    if not monitors:
        # 枚举失败（远程会话、驱动异常）时给一个兜底项，但明确标出来：
        # 以前伪造的是 "screen 1920x1080"，用户会以为那是真实主屏，
        # 然后截图一直从错误的矩形抓，表现成"识别不到棋盘"却毫无线索。
        logger.warning("EnumDisplayMonitors 没有返回任何显示器，使用兜底区域")
        monitors.append(Monitor(0, "screen(枚举失败)", 0, 0, 1920, 1080, True))
    if not any(m.primary for m in monitors):
        monitors[0].primary = True
    return monitors
