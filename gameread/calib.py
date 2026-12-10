"""交互式标定：在一张截图上点四个角，或者框选一块区域。

CLI 的 tools/calibrate.py 和 GUI 都复用这里的函数。

Interactive calibration: click four corners or drag out a region on a screenshot. Both
tools/calibrate.py and the GUI reuse these helpers.
"""

from __future__ import annotations

import cv2
import numpy as np

MAX_DISP_W, MAX_DISP_H = 1280, 820


def fit_for_screen(img: np.ndarray) -> tuple[np.ndarray, float]:
    """把截图缩到适合标定的显示尺寸，返回 ``(缩小后的图, 缩放比例)``。

    坐标要换算回原图，所以比例必须跟着一起返回。

    Shrink the screenshot for display and return the resized image plus its scale.
    Clicks must be mapped back to the original, so the scale comes back too.
    """
    h, w = img.shape[:2]
    scale = min(1.0, MAX_DISP_W / w, MAX_DISP_H / h)
    if scale >= 1.0:
        return img.copy(), 1.0
    return cv2.resize(img, (int(w * scale), int(h * scale))), scale


def pick_quad(img: np.ndarray, title: str | None = None) -> list[list[float]] | None:
    """点四个角（左上、右上、右下、左下），返回归一化坐标。Esc 取消。

    Click the four corners (top-left, top-right, bottom-right, bottom-left) and return
    normalized coordinates. Esc cancels.
    """
    disp, scale = fit_for_screen(img)
    points: list[tuple[int, int]] = []
    win = title or "依次点击四个角：左上 → 右上 → 右下 → 左下｜Enter 确认，r 重来，Esc 取消"

    def on_mouse(event, x, y, flags, param):
        """鼠标左键点一下记录一个角点，最多 4 个。

        Each left click records one corner, up to four.
        """
        if event == cv2.EVENT_LBUTTONDOWN and len(points) < 4:
            points.append((int(x / scale), int(y / scale)))

    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(win, on_mouse)

    while True:
        canvas = disp.copy()
        for i, (px, py) in enumerate(points):
            cv2.circle(canvas, (int(px * scale), int(py * scale)), 5, (0, 0, 255), -1)
            cv2.putText(
                canvas, str(i + 1), (int(px * scale) + 8, int(py * scale) - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2,
            )
        if len(points) > 1:
            poly = np.array([[int(x * scale), int(y * scale)] for x, y in points])
            cv2.polylines(canvas, [poly], len(points) == 4, (0, 255, 0), 2)
        cv2.imshow(win, canvas)

        key = cv2.waitKey(20) & 0xFF
        if key in (13, 10) and len(points) == 4:
            break
        if key == 27:
            cv2.destroyWindow(win)
            return None
        if key in (ord("r"), ord("R")):
            points.clear()
    cv2.destroyWindow(win)

    h, w = img.shape[:2]
    return [[round(x / w, 5), round(y / h, 5)] for x, y in points]


def pick_area(img: np.ndarray, name: str) -> dict | None:
    """框选一块区域，返回归一化 {x, y, w, h}。c 取消。

    Drag a rectangle and return normalized {x, y, w, h}. Press c to cancel.
    """
    win = f"{name}：拖动框选，Enter 确认，c 取消"
    x, y, w, h = cv2.selectROI(win, img, showCrosshair=True, fromCenter=False)
    cv2.destroyWindow(win)
    if w <= 0 or h <= 0:
        return None
    ih, iw = img.shape[:2]
    return {
        "x": round(x / iw, 5),
        "y": round(y / ih, 5),
        "w": round(w / iw, 5),
        "h": round(h / ih, 5),
    }
