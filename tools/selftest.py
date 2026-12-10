#!/usr/bin/env python
"""合成图自测：不需要任何游戏客户端，验证整条识别管线。

每个场景都自己画一张"假游戏画面"（棋盘 / 手牌 / 卡牌），再用对应的适配器
去读，最后和期望结果逐格对比。这样在没有真实截图的时候也能回归测试。

运行::

    python tools/selftest.py
    python tools/selftest.py --dump tests/out   # 顺便把合成图存下来看
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gameread.games.chess import ChessAdapter  # noqa: E402
from gameread.games.go import GoAdapter  # noqa: E402
from gameread.games.hearthstone import HearthstoneAdapter  # noqa: E402
from gameread.games.mahjong_soul import MahjongSoulAdapter  # noqa: E402
from gameread.games.xiangqi import XiangqiAdapter  # noqa: E402

FONT = cv2.FONT_HERSHEY_SIMPLEX
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


# --------------------------------------------------------------------- 象棋 / xiangqi
def render_xiangqi(layout, template_dir: Path | None = None):
    """按给定 10x9 布局画一张象棋盘（"." 是空位）。

    Draw a xiangqi board from a given 10x9 layout ("." marks an empty square).
    """
    W, H = 720, 800
    img = np.full((H, W, 3), (210, 228, 242), np.uint8)
    xs = [40 + i * 80 for i in range(9)]
    ys = [40 + j * 80 for j in range(10)]
    for y in ys:
        cv2.line(img, (xs[0], y), (xs[-1], y), (70, 70, 70), 2)
    for x in xs:
        cv2.line(img, (x, ys[0]), (x, ys[-1]), (70, 70, 70), 2)

    for r in range(10):
        for c in range(9):
            ch = layout[r][c]
            if ch == ".":
                continue
            red = ch.isupper()
            color = (40, 40, 210) if red else (45, 45, 45)
            cv2.circle(img, (xs[c], ys[r]), 30, (255, 255, 255), -1)
            cv2.circle(img, (xs[c], ys[r]), 27, color, -1)
            cv2.putText(img, ch, (xs[c] - 12, ys[r] + 9), FONT, 0.7, (255, 255, 255), 2)
            if template_dir is not None:
                patch = img[ys[r] - 35 : ys[r] + 35, xs[c] - 35 : xs[c] + 35]
                name = ("r" if red else "b") + ch.upper()
                cv2.imwrite(str(template_dir / f"{name}.png"), cv2.resize(patch, (48, 48)))

    quad = [
        [xs[0] / W, ys[0] / H],
        [xs[-1] / W, ys[0] / H],
        [xs[-1] / W, ys[-1] / H],
        [xs[0] / W, ys[-1] / H],
    ]
    return img, quad


XIANGQI_OPENING = [
    "rnbakabnr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RNBAKABNR",
]


def scene_xiangqi(tmp: Path):
    img, quad = render_xiangqi(XIANGQI_OPENING, tmp)
    return img, quad, [list(row) for row in XIANGQI_OPENING]


def test_xiangqi(tmp: Path, dump: Path | None) -> None:
    img, quad, expected = scene_xiangqi(tmp)
    if dump:
        cv2.imwrite(str(dump / "xiangqi_synth.png"), img)
    adapter = XiangqiAdapter(
        {
            "quad": quad,
            "out_size": [720, 800],
            "patch_ratio": 0.78,
            "templates": str(tmp),
            "template_min_score": 0.3,
        }
    )
    state = adapter.read(img)
    if state.board is None:
        check("象棋: 读到棋盘", False, "; ".join(state.errors))
        return
    wrong = [
        (r, c, expected[r][c], state.board[r][c])
        for r in range(10)
        for c in range(9)
        if expected[r][c] != state.board[r][c]
    ]
    check(
        "象棋: 32 子逐格识别",
        not wrong,
        f"错 {len(wrong)} 格" + (f"，例 {wrong[:3]}" if wrong else ""),
    )
    check("象棋: 棋子数", state.extra.get("piece_count") == 32, str(state.extra.get("piece_count")))
    check("象棋: FEN 生成", bool(state.fen) and state.fen.count("/") == 9, (state.fen or "")[:40])


# --------------------------------------------------------------------- 围棋 / go
def scene_go(seed: int = 7):
    W = H = 1040
    m = 20
    img = np.full((H, W, 3), (110, 170, 205), np.uint8)
    xs = np.linspace(m, W - 1 - m, 19)
    ys = np.linspace(m, H - 1 - m, 19)
    for x in xs:
        cv2.line(img, (int(x), m), (int(x), H - 1 - m), (60, 60, 60), 1)
    for y in ys:
        cv2.line(img, (m, int(y)), (W - 1 - m, int(y)), (60, 60, 60), 1)

    rng = np.random.default_rng(seed)
    spots = rng.choice(19 * 19, size=60, replace=False)
    expected = [["." for _ in range(19)] for _ in range(19)]
    for k, idx in enumerate(spots):
        r, c = divmod(int(idx), 19)
        color = "B" if k % 2 == 0 else "W"
        expected[r][c] = color
        fill = (25, 25, 25) if color == "B" else (248, 248, 248)
        cv2.circle(img, (int(xs[c]), int(ys[r])), 22, fill, -1)

    quad = [
        [m / W, m / H],
        [(W - 1 - m) / W, m / H],
        [(W - 1 - m) / W, (H - 1 - m) / H],
        [m / W, (H - 1 - m) / H],
    ]
    return img, quad, expected


def test_go(dump: Path | None) -> None:
    img, quad, expected = scene_go()
    if dump:
        cv2.imwrite(str(dump / "go_synth.png"), img)
    adapter = GoAdapter({"quad": quad, "board_size": 19, "out_size": [1024, 1024]})
    state = adapter.read(img)
    if state.board is None:
        check("围棋: 读到棋盘", False, "; ".join(state.errors))
        return
    wrong = [
        (r, c, expected[r][c], state.board[r][c])
        for r in range(19)
        for c in range(19)
        if expected[r][c] != state.board[r][c]
    ]
    black = sum(row.count("B") for row in state.board)
    white = sum(row.count("W") for row in state.board)
    check("围棋: 60 子逐点识别", not wrong, f"错 {len(wrong)} 点" + (f"，例 {wrong[:3]}" if wrong else ""))
    check("围棋: 黑白计数", (black, white) == (30, 30), f"B={black} W={white}")
    check("围棋: SGF 输出", "(;GM[1]" in (state.fen or ""), (state.fen or "")[:30])


# --------------------------------------------------------------------- 象棋（国际） / chess
def scene_chess():
    W = H = 800
    img = np.full((H, W, 3), (255, 255, 255), np.uint8)
    cell = 90
    x0 = y0 = 40
    for r in range(8):
        for c in range(8):
            if (r + c) % 2 == 1:
                cv2.rectangle(
                    img,
                    (x0 + c * cell, y0 + r * cell),
                    (x0 + (c + 1) * cell, y0 + (r + 1) * cell),
                    (90, 90, 90),
                    -1,
                )
    # 只放 4 个棋子，验证"有子/无子"判断；具体兵种靠模板，这里不测
    # only four pieces: verify occupied/empty detection; piece types need templates and are not tested here
    pieces = [(4, 4, "p", (30, 30, 30)), (4, 5, "P", (250, 250, 250))]
    for r, c, _ch, color in pieces:
        cx = x0 + c * cell + cell // 2
        cy = y0 + r * cell + cell // 2
        cv2.circle(img, (cx, cy), 30, color, -1)

    quad = [
        [x0 / W, y0 / H],
        [(x0 + 8 * cell) / W, y0 / H],
        [(x0 + 8 * cell) / W, (y0 + 8 * cell) / H],
        [x0 / W, (y0 + 8 * cell) / H],
    ]
    return img, quad, {(4, 4), (4, 5)}


def test_chess(tmp: Path, dump: Path | None) -> None:
    img, quad, expected_occupied = scene_chess()
    if dump:
        cv2.imwrite(str(dump / "chess_synth.png"), img)
    adapter = ChessAdapter(
        {
            "quad": quad,
            "out_size": [800, 800],
            "patch_ratio": 0.9,
            "templates": str(tmp / "none"),
        }
    )
    state = adapter.read(img)
    if state.board is None:
        check("国象: 读到棋盘", False, "; ".join(state.errors))
        return
    occupied = {(r, c) for r in range(8) for c in range(8) if state.board[r][c] != "."}
    check("国象: 有子格点检测", occupied == expected_occupied, f"检出 {sorted(occupied)}")
    # 这个场景没有模板，认不出兵种 → 契约是不生成 FEN（带 "w?"/"b?" 的串不是合法
    # FEN，发给引擎行为未定义），并把 ok 置 False 让上层别用。
    # no templates in this scene, so piece types are unknown -> the contract is: do not emit FEN (a "w?" / "b?" token is not valid FEN) and set ok=False
    check(
        "国象: 无模板时不生成 FEN",
        state.fen is None and state.extra.get("uncertain_cells", 0) > 0,
        f"fen={state.fen!r} uncertain={state.extra.get('uncertain_cells')}",
    )


# --------------------------------------------------------------------- 雀魂 / mahjong soul
def scene_mahjong():
    """画 14 张牌：统一米白底，用「点数」区分牌面（更接近真实麻将牌靠图案区分）。

    Draw 14 tiles: uniform off-white background, with pip counts distinguishing
    the faces (closer to how real tiles differ by pattern).
    """
    W, H = 1280, 720
    img = np.full((H, W, 3), (35, 42, 48), np.uint8)
    x0, y0 = int(0.22 * W), int(0.855 * H)
    aw, ah = int(0.56 * W), int(0.115 * H)
    labels = ["1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "2p", "3p", "4p", "5p"]
    n = len(labels)
    tw = aw / n
    for i, lab in enumerate(labels):
        x1 = int(x0 + i * tw)
        x2 = int(x0 + (i + 1) * tw) - 1
        cv2.rectangle(img, (x1, y0), (x2, y0 + ah - 1), (238, 238, 232), -1)
        cv2.rectangle(img, (x1, y0), (x2, y0 + ah - 1), (40, 40, 40), 1)
        count = i + 1
        for k in range(count):
            row, col = divmod(k, 4)
            px = x1 + 12 + col * 9
            py = y0 + 24 + row * 12
            cv2.circle(img, (px, py), 2, (30, 30, 30), -1)
        cv2.putText(
            img, str(count), (x1 + 9, y0 + ah // 2 + 10), FONT, 1.0, (20, 20, 20), 2
        )
    return img, labels


def test_mahjong(tmp: Path, dump: Path | None) -> None:
    img, labels = scene_mahjong()
    if dump:
        cv2.imwrite(str(dump / "mahjong_synth.png"), img)
    # 用同一张图裁出模板，验证"切分 + 匹配"链路 / crop templates from the same image to verify the split + match pipeline
    W, H = img.shape[1], img.shape[0]
    x0, y0 = int(0.22 * W), int(0.855 * H)
    aw, ah = int(0.56 * W), int(0.115 * H)
    tw = aw / len(labels)
    for i, lab in enumerate(labels):
        x1 = int(round(x0 + i * tw))
        patch = img[y0 : y0 + ah, x1 : x1 + int(tw)]
        cv2.imwrite(str(tmp / f"{lab}.png"), cv2.resize(patch, (64, 96)))

    adapter = MahjongSoulAdapter({"templates": str(tmp)})
    state = adapter.read(img)
    hand = state.extra.get("hand") or []
    check("雀魂: 手牌切分张数", len(hand) == len(labels), f"{len(hand)}/{len(labels)}")
    check("雀魂: 14 张牌面识别", hand == labels, f"{hand}")
    check("雀魂: 估算张数", state.extra.get("estimated_slots") == 14, str(state.extra.get("estimated_slots")))


# --------------------------------------------------------------------- 炉石 / hearthstone
def scene_hearthstone():
    W, H = 1280, 720
    img = np.full((H, W, 3), (62, 58, 52), np.uint8)
    x0, y0 = int(0.20 * W), int(0.795 * H)
    aw, ah = int(0.60 * W), int(0.195 * H)
    slots = 10
    sw = aw / slots
    for i in range(5):
        x1 = int(x0 + i * sw) + 5
        x2 = int(x0 + (i + 1) * sw) - 5
        top = y0 + 45
        cv2.rectangle(img, (x1, top), (x2, y0 + ah - 2), (190, 170, 130), -1)
        cv2.rectangle(img, (x1, top), (x2, y0 + ah - 2), (250, 250, 250), 2)
        cv2.circle(img, ((x1 + x2) // 2, (top + y0 + ah) // 2), 16, (60, 80, 170), -1)
    return img, 5


def test_hearthstone(tmp: Path, dump: Path | None) -> None:
    img, expected = scene_hearthstone()
    if dump:
        cv2.imwrite(str(dump / "hearthstone_synth.png"), img)
    adapter = HearthstoneAdapter({"templates": str(tmp / "none"), "ocr": False})
    state = adapter.read(img)
    check("炉石: 手牌数量", state.extra.get("hand_count") == expected, str(state.extra.get("hand_count")))


# --------------------------------------------------------------------- 五子棋 / gomoku
def scene_gomoku():
    W = H = 900
    m = 40
    img = np.full((H, W, 3), (120, 175, 205), np.uint8)
    xs = np.linspace(m, W - 1 - m, 15)
    ys = np.linspace(m, H - 1 - m, 15)
    for x in xs:
        cv2.line(img, (int(x), m), (int(x), H - 1 - m), (70, 70, 70), 1)
    for y in ys:
        cv2.line(img, (m, int(y)), (W - 1 - m, int(y)), (70, 70, 70), 1)

    black = [(7, c) for c in range(5, 10)]   # 横五连
    white = [(5, 5), (6, 6), (8, 8)]
    for r, c in black:
        cv2.circle(img, (int(xs[c]), int(ys[r])), 22, (25, 25, 25), -1)
    for r, c in white:
        cv2.circle(img, (int(xs[c]), int(ys[r])), 22, (248, 248, 248), -1)

    quad = [
        [m / W, m / H],
        [(W - 1 - m) / W, m / H],
        [(W - 1 - m) / W, (H - 1 - m) / H],
        [m / W, (H - 1 - m) / H],
    ]
    return img, quad, black, white


def test_gomoku(dump: Path | None) -> None:
    from gameread.games.gomoku import GomokuAdapter

    img, quad, black, white = scene_gomoku()
    if dump:
        cv2.imwrite(str(dump / "gomoku_synth.png"), img)
    adapter = GomokuAdapter({"quad": quad, "board_size": 15, "out_size": [1024, 1024]})
    state = adapter.read(img)
    if state.board is None:
        check("五子棋: 读到棋盘", False, "; ".join(state.errors))
        return
    check("五子棋: 黑子数", state.extra.get("black_stones") == len(black),
          str(state.extra.get("black_stones")))
    check("五子棋: 白子数", state.extra.get("white_stones") == len(white),
          str(state.extra.get("white_stones")))
    check("五子棋: 五连判胜", state.extra.get("winner") == "黑方",
          str(state.extra.get("winner")) + " " + str(state.extra.get("win_reason")))


# ----------------------------------------------------------------- 自动定位 / auto board detection
def _quad_close(a, b, tol: float = 0.015) -> bool:
    if a is None:
        return False
    return all(
        abs(float(p[0]) - float(q[0])) <= tol and abs(float(p[1]) - float(q[1])) <= tol
        for p, q in zip(a, b)
    )


def test_board_detect() -> None:
    from gameread.board_detect import detect_board_quad

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        img, quad, _b, _w = scene_gomoku()
        got = detect_board_quad(img, 15, 15)
        check("自动定位: 五子棋 15×15", _quad_close(got, quad), str(got))

        img, quad, _exp = scene_go()
        got = detect_board_quad(img, 19, 19)
        check("自动定位: 围棋 19×19", _quad_close(got, quad), str(got))

        img, quad, _exp = scene_xiangqi(tmp)
        got = detect_board_quad(img, 10, 9)
        check("自动定位: 象棋 9×10", _quad_close(got, quad), str(got))


# --------------------------------------------------------------------- 小丑牌 / balatro
def scene_balatro():
    """画一张 Balatro 界面：手牌 5 张 + 小丑牌 3 张。

    Draw a Balatro screen: five cards in hand plus three jokers.
    """
    W, H = 1280, 720
    img = np.full((H, W, 3), (30, 40, 50), np.uint8)

    hx, hy = int(0.20 * W), int(0.775 * H)
    hw, hh = int(0.60 * W), int(0.185 * H)
    for i in range(5):
        x1 = hx + int(i * hw / 8) + 4
        x2 = hx + int((i + 1) * hw / 8) - 4
        cv2.rectangle(img, (x1, hy + 20), (x2, hy + hh - 4), (230, 230, 235), -1)
        cv2.rectangle(img, (x1, hy + 20), (x2, hy + hh - 4), (255, 255, 255), 2)

    jx, jy = int(0.285 * W), int(0.44 * H)
    jw, jh = int(0.43 * W), int(0.13 * H)
    for i in range(3):
        x1 = jx + int(i * jw / 5) + 4
        x2 = jx + int((i + 1) * jw / 5) - 4
        cv2.rectangle(img, (x1, jy + 15), (x2, jy + jh - 4), (200, 160, 120), -1)
        cv2.rectangle(img, (x1, jy + 15), (x2, jy + jh - 4), (255, 220, 180), 2)
    return img, 5, 3


def test_balatro(tmp: Path, dump: Path | None) -> None:
    from gameread.games.balatro import BalatroAdapter

    img, hand_n, joker_n = scene_balatro()
    if dump:
        cv2.imwrite(str(dump / "balatro_synth.png"), img)
    adapter = BalatroAdapter({"templates": str(tmp / "none")})
    state = adapter.read(img)
    check("小丑牌: 手牌数量", state.extra.get("hand_count") == hand_n,
          str(state.extra.get("hand_count")))
    check("小丑牌: 小丑牌数量", state.extra.get("joker_count") == joker_n,
          str(state.extra.get("joker_count")))


# --------------------------------------------------------------------- 时间线 / timeline
def test_timeline() -> None:
    from gameread.schema import GameState
    from gameread.timeline import Timeline

    def make(board) -> GameState:
        state = GameState(game="xiangqi", frame_size=(720, 800))
        state.board = [list(row) for row in board]
        return state

    start = selftest_opening()
    after = [list(row) for row in start]
    after[7][4] = after[7][7]
    after[7][7] = "."

    tl = Timeline(stable_frames=1)
    first = tl.push(make(start), 0.0)
    move = tl.push(make(after), 1.0)
    check("时间线: 首帧不产生事件", first is None)
    check("时间线: 检测到走子", move is not None and move.kind == "move",
          move.detail if move else "None")
    check("时间线: 红方视角坐标", bool(move) and "2路" in move.detail and "5路" in move.detail,
          move.detail if move else "")

    # 去抖：stable=3 时只推两次不该提交 / debounce: with stable=3, pushing twice must not commit
    tl2 = Timeline(stable_frames=3)
    tl2.push(make(start), 0.0)
    check("时间线: 去抖未满不提交", len(tl2.snapshots) == 0, str(len(tl2.snapshots)))
    tl2.push(make(start), 0.1)
    tl2.push(make(start), 0.2)
    check("时间线: 连续 3 帧一致才提交", len(tl2.snapshots) == 1, str(len(tl2.snapshots)))

    # 麻将手牌差分 / mahjong hand diff
    mj_before = GameState(game="mahjong_soul")
    mj_before.extra["hand"] = ["1m", "2m", "3m"]
    mj_after = GameState(game="mahjong_soul")
    mj_after.extra["hand"] = ["2m", "3m"]
    tl3 = Timeline(stable_frames=1)
    tl3.push(mj_before, 0.0)
    discard = tl3.push(mj_after, 1.0)
    check("时间线: 雀魂打出牌", discard is not None and discard.kind == "discard",
          discard.detail if discard else "None")


def selftest_opening():
    return [list(row) for row in XIANGQI_OPENING]


# --------------------------------------------------------------------- 其他 / misc
def test_grabber(tmp: Path) -> None:
    from gameread.capture import Grabber

    path = tmp / "frame.png"
    cv2.imwrite(str(path), np.full((64, 96, 3), (10, 20, 30), np.uint8))
    with Grabber(image=path) as g:
        frame = g.grab()
    check("采集: 离线图片后端", frame.shape == (64, 96, 3), str(frame.shape))


def test_registry() -> None:
    from gameread import adapter as mod

    names = mod.available()
    expected = {"xiangqi", "chess", "go", "gomoku", "mahjong_soul", "hearthstone", "balatro"}
    check("注册表: 7 个适配器", set(names) == expected, str(names))


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    parser = argparse.ArgumentParser()
    parser.add_argument("--dump", help="把合成图保存到这个目录")
    args = parser.parse_args(argv)

    dump = None
    if args.dump:
        dump = Path(args.dump)
        dump.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "xiangqi").mkdir()
        (base / "mahjong").mkdir()
        test_registry()
        test_grabber(base)
        test_xiangqi(base / "xiangqi", dump)
        test_chess(base / "xiangqi", dump)
        test_go(dump)
        test_gomoku(dump)
        test_balatro(base / "mahjong", dump)
        test_board_detect()
        test_mahjong(base / "mahjong", dump)
        test_hearthstone(base / "mahjong", dump)
        test_timeline()

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
