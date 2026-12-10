"""变化检测：轻量轮询，只在画面"变了又稳定下来"时触发一次识别。

为什么不用固定频率做完整识别：一次完整流程（截图 + 定位 + 识别）要 100~200ms，
每秒跑几次既费 CPU 又没必要——棋盘在两次落子之间根本不变。

所以拆成两级：

    快路径（4ms）：只截屏幕中心一小块，差分判断有没有动
    慢路径（200ms）：确认稳定后才做完整识别

「稳定」指变化之后连续 N 次没有新变化，用来等动画播完，避免抓到半张牌。

Change detection: poll cheaply and run full recognition only when the picture changed
and then settled. A full pass (grab + locate + recognize) costs 100-200ms, and running
it several times a second wastes CPU -- the board does not change between two moves. So
the work is split in two: a fast path (~4ms) diffs a small patch at screen center, and a
slow path (~200ms) confirms stability before full recognition. "Settled" means no new
change for N polls, so animations finish and half-drawn cards are not captured.
"""

from __future__ import annotations

import logging
import time

import cv2
import numpy as np

from .capture import Grabber

logger = logging.getLogger(__name__)


class ChangeWatcher:
    """轮询屏幕中心一小块，判断画面「变了并稳定下来」。

    两级路径的慢的那一半：``poll()`` 返回 True 时才值得跑一次完整识别。
    用 ``with ChangeWatcher(...) as w`` 可以保证屏幕句柄被释放。

    Poll a small patch at screen center to tell when the picture changed and settled.
    This is the slow half of the two-tier design: a full recognition pass is worth
    running only when ``poll()`` returns True. Use ``with ChangeWatcher(...) as w`` to
    guarantee the capture handle is released.
    """

    def __init__(
        self,
        monitor_rect: tuple[int, int, int, int],
        probe_ratio: float = 0.32,
        threshold: float = 3.0,
        stable_frames: int = 3,
        cooldown: float = 0.5,
        backend: str = "mss",
    ):
        """按监视器矩形算出探测区，并打开一个小采集器。

        Compute the probe rect from the monitor rect and open a small grabber.
        """
        width, height = monitor_rect[2], monitor_rect[3]
        pw = max(32, int(width * probe_ratio))
        ph = max(32, int(height * probe_ratio))
        left = monitor_rect[0] + (width - pw) // 2
        top = monitor_rect[1] + (height - ph) // 2

        self.probe_rect = (left, top, pw, ph)
        self.grabber = Grabber(backend=backend, region=self.probe_rect)
        self.threshold = float(threshold)
        self.stable_frames = max(1, int(stable_frames))
        self.cooldown = float(cooldown)

        self._prev: np.ndarray | None = None
        self._quiet = 0
        self._dirty = False
        self._last_fire = 0.0
        self.polls = 0
        self.fires = 0

    # ------------------------------------------------------------------ 采集 / Capture
    def _probe(self) -> np.ndarray | None:
        try:
            frame = self.grabber.grab()
        except Exception as exc:
            logger.debug("变化检测取帧失败: %s", exc)
            return None
        if frame is None or frame.size == 0:
            return None
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
        # 再缩到 64x48，差分更便宜也更能忽略单像素噪声
        # Downscale to 64x48: cheaper diffs, and single-pixel noise matters less
        return cv2.resize(gray, (64, 48))

    # ------------------------------------------------------------------ 轮询 / Polling
    def poll(self) -> bool:
        """返回 True 表示「画面刚变化并稳定下来」，该做一次完整识别了。

        True means the picture just changed and settled; time for a full recognition
        pass.
        """
        gray = self._probe()
        if gray is None:
            return False
        self.polls += 1

        if self._prev is None:
            self._prev = gray
            return False

        diff = float(np.abs(gray - self._prev).mean())
        self._prev = gray

        if diff > self.threshold:
            self._dirty = True
            self._quiet = 0
        else:
            self._quiet += 1

        if self._dirty and self._quiet >= self.stable_frames:
            now = time.time()
            if now - self._last_fire >= self.cooldown:
                self._dirty = False
                self._quiet = 0
                self._last_fire = now
                self.fires += 1
                return True
        return False

    def close(self) -> None:
        """关闭采集器，释放屏幕句柄。

        Close the grabber and release the screen handle.
        """
        self.grabber.close()

    def __enter__(self) -> "ChangeWatcher":
        """支持 with 语句，退出时关闭采集器。

        Support the with statement; close the grabber on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束时关闭采集器。

        Close the grabber when the with block ends.
        """
        self.close()


def grab_stable(
    grabber: Grabber,
    gap_ms: int = 20,
    max_wait_ms: int = 400,
    threshold: float = 1.0,
) -> tuple[np.ndarray | None, int]:
    """抓三张图，返回「完全不动」的那一张。

    节奏和人工确认一样：

        T=0ms   变动后立刻截第 1 张（可能还在动画里）
        T=20ms  截第 2 张
        之后每 20ms 续截，直到相邻两张几乎一样，停手

    返回值 ``(稳定帧, 实际截了几张)``。前两张只是过程，真正拿去识别的是最后一张。

    Grab a few frames and return the one that is completely still. The rhythm mimics a
    human confirming by eye: shot 1 right after the change (possibly still animating),
    shot 2 20ms later, then keep shooting every 20ms until two consecutive frames match.
    Returns ``(stable frame, shots taken)``; the early shots are scaffolding, the last
    one is what gets recognized.
    """
    prev = grabber.grab()
    shots = 1
    deadline = time.time() + max_wait_ms / 1000.0

    while time.time() < deadline:
        time.sleep(gap_ms / 1000.0)
        current = grabber.grab()
        shots += 1
        if current is None or current.size == 0:
            continue
        if prev is not None and prev.shape == current.shape:
            a = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY).astype(np.float32)
            b = cv2.cvtColor(current, cv2.COLOR_BGR2GRAY).astype(np.float32)
            if float(np.abs(a - b).mean()) <= threshold:
                return current, shots
        prev = current

    return prev, shots
