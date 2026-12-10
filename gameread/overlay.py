"""把识别结果画回画面上，用于调试和肉眼验证。

只负责可视化，不做任何识别。文字用 ASCII，避免 OpenCV 不支持中文的问题。

Draw recognition results back onto the frame for debugging and eyeballing. Visualization
only, no recognition. Text is ASCII because OpenCV cannot render Chinese.
"""

from __future__ import annotations

import cv2
import numpy as np

from .schema import GameState

_GREEN = (80, 220, 80)
_RED = (60, 60, 230)
_YELLOW = (60, 210, 240)
_WHITE = (245, 245, 245)


def render(frame: np.ndarray, state: GameState, panel: bool = True) -> np.ndarray:
    """把检测框和状态面板画到画面副本上，返回新图（不改原图）。

    Draw detection boxes and a status panel on a copy of the frame; returns a new image
    and leaves the original untouched.
    """
    canvas = frame.copy()
    color = _GREEN if state.ok else _RED

    for det in state.items:
        if det.box is None:
            continue
        x, y, w, h = det.box
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
        label = f"{det.label} {det.confidence:.2f}"
        cv2.putText(
            canvas, label, (x + 2, max(12, y - 4)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.42, _YELLOW, 1, cv2.LINE_AA,
        )

    if panel:
        lines = _panel_lines(state)
        line_h = 16
        width = max((len(t) for t in lines), default=20) * 8 + 12
        height = line_h * len(lines) + 10
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0), (width, height), (15, 15, 15), -1)
        canvas = cv2.addWeighted(overlay, 0.72, canvas, 0.28, 0)
        for i, text in enumerate(lines):
            cv2.putText(
                canvas, text, (6, 15 + i * line_h),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, color if i == 0 else _WHITE, 1, cv2.LINE_AA,
            )
    return canvas


def _panel_lines(state: GameState) -> list[str]:
    lines = [f"{state.game}  ok={state.ok}  {state.frame_size[0]}x{state.frame_size[1]}"]
    if state.fen:
        lines.append(f"fen: {state.fen[:56]}")
        if len(state.fen) > 56:
            lines.append(f"     {state.fen[56:112]}")
    for key in ("hand", "minions", "melds", "piece_count", "hand_count", "minion_count"):
        if key in state.extra:
            value = state.extra[key]
            if isinstance(value, list):
                value = " ".join(str(v) for v in value)
            lines.append(f"{key}: {value}")
    for err in state.errors[:3]:
        lines.append(f"! {err[:60]}")
    return lines


def side_by_side(frame: np.ndarray, state: GameState, height: int = 600) -> np.ndarray:
    """原图和标注图的左右对比，方便存证。

    Original next to the annotated frame, handy for evidence screenshots.
    """
    annotated = render(frame, state)
    scale = height / max(1, frame.shape[0])
    width = int(frame.shape[1] * scale)
    left = cv2.resize(frame, (width, height))
    right = cv2.resize(annotated, (width, height))
    return np.hstack([left, np.full((height, 4, 3), 40, np.uint8), right])
