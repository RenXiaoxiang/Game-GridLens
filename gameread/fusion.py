"""多帧融合：同一局面识别多次，逐格投票，降低误判。

什么时候值得用：单帧识别某些格子拿不准（棋子半透明、牌面被特效盖住、动画没停）。
代价是延迟翻倍，所以默认关闭，只在识别报错或关键局面时开启。

做法很朴素——多次识别的结果逐格投票，取多数：

    frame1: [B, ., W, .]
    frame2: [B, ., ., .]
    frame3: [B, ., W, .]
    --------------------
    结果:   [B, ., W, .]   ← 每格取出现最多的

注意：投票按「格子」而不是按「整张图」。整图投票只要有一格不同就分票，没用。

Multi-frame fusion: recognize the same position several times and vote cell by cell to
cut misreads. Worth it when single frames are unsure about some cells (translucent
pieces, effects covering a card, animation still running). It doubles latency, so it is
off by default and used only on errors or key positions. The method is plain: vote per
cell, take the majority. Voting is per cell, not per image -- one differing cell would
split the vote and the whole image would be wasted.
"""

from __future__ import annotations

from collections import Counter


def vote_board(boards: list[list[list[str]]]) -> tuple[list[list[str]], list[list[float]]]:
    """多帧棋盘投票。

    返回 ``(融合后的棋盘, 每格一致度)``。一致度 1.0 表示所有帧都相同，
    越低说明该格争议越大，可以拿来标出「不可靠的位置」。

    Vote across several board frames. Returns ``(fused board, per-cell agreement)``. 1.0
    means every frame agreed; lower values mark contested cells worth flagging as
    unreliable.
    """
    boards = [b for b in boards if b]
    if not boards:
        return [], []
    if len(boards) == 1:
        return [row[:] for row in boards[0]], [[1.0] * len(boards[0][0]) for _ in range(len(boards[0]))]

    rows = min(len(b) for b in boards)
    cols = min(len(row) for b in boards for row in b)

    merged: list[list[str]] = []
    confidence: list[list[float]] = []

    for r in range(rows):
        merged_row: list[str] = []
        conf_row: list[float] = []
        for c in range(cols):
            votes = Counter(b[r][c] for b in boards if r < len(b) and c < len(b[r]))
            value, count = votes.most_common(1)[0]
            merged_row.append(value)
            conf_row.append(round(count / len(boards), 3))
        merged.append(merged_row)
        confidence.append(conf_row)

    return merged, confidence


def vote_labels(labels: list[list[str]]) -> tuple[list[str], list[float]]:
    """多帧「一排卡牌」投票，返回融合结果和每张的一致度。

    Vote across several frames of one card row; return the fused row and per-card
    agreement.
    """
    labels = [l for l in labels if l is not None]
    if not labels:
        return [], []
    if len(labels) == 1:
        return list(labels[0]), [1.0] * len(labels[0])

    length = max(len(l) for l in labels)
    merged: list[str] = []
    conf: list[float] = []
    for i in range(length):
        votes = Counter(l[i] for l in labels if i < len(l))
        if not votes:
            continue
        value, count = votes.most_common(1)[0]
        merged.append(value)
        conf.append(round(count / len(labels), 3))
    return merged, conf


def unreliable(confidence: list[list[float]], threshold: float = 0.66) -> list[tuple[int, int]]:
    """返回一致度低于阈值的格子坐标，界面上可以标黄提示。

    Return coordinates of cells whose agreement is below the threshold, so the UI can
    mark them.
    """
    out = []
    for r, row in enumerate(confidence):
        for c, value in enumerate(row):
            if value < threshold:
                out.append((r, c))
    return out
