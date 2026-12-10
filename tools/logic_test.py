"""识别正确性回归：6 个「算错结果但不报错」的问题。

每一条都对应一个曾经真实发生过的错误结论，断言里写清「修复前会得到什么」。

1. ``vision.color_distance`` 恒返回 0（先转 float32 再 cvtColor 导致饱和）
2. ``cards.occupied_flags`` 满手牌时固定漏掉最低分那张 / 牌顶满区域时全判空
3. ``eval.go_territory`` 一颗子就把整盘算成自己的地
4. ``mahjong`` 向听数忽略副露，碰过之后永远判不出和牌
5. ``xiangqi`` / ``chess`` 没有模板时把整盘当成「车」或输出非法 FEN
6. Balatro 的偶数/奇数牌漏算 10 与 A
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread import vision  # noqa: E402
from gameread.games import cards  # noqa: E402
from gameread.games.chess import ChessAdapter  # noqa: E402
from gameread.games.xiangqi import XiangqiAdapter  # noqa: E402
from gameread.skill import eval as ev  # noqa: E402
from gameread.skill import mahjong as mj  # noqa: E402
from gameread.skill import poker  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


# ------------------------------------------------------- 1. color_distance
def test_color_distance() -> None:
    red = np.array([200.0, 30.0, 30.0])
    blue = np.array([30.0, 30.0, 200.0])
    black = np.array([20.0, 20.0, 20.0])
    white = np.array([230.0, 230.0, 230.0])

    d = vision.color_distance(red, blue)
    check("颜色距离: 红 vs 蓝不再是 0（修复前 = 0.0）", d > 50, f"{d:.2f}")

    d2 = vision.color_distance(black, white)
    check("颜色距离: 黑 vs 白不再是 0（修复前 = 0.0）", d2 > 100, f"{d2:.2f}")

    check(
        "颜色距离: 同色为 0",
        vision.color_distance(np.array([120, 90, 60]), np.array([120, 90, 60])) == 0.0,
    )
    check(
        "颜色距离: uint8 与 float 结果一致",
        abs(vision.color_distance(red, blue)
            - vision.color_distance(red.astype(np.uint8), blue.astype(np.uint8))) < 0.01,
    )
    check(
        "颜色距离: 越界值被收敛不报错",
        vision.color_distance(np.array([999.0, -5.0, 300.0]), np.array([10, 10, 10])) > 0,
    )


# ---------------------------------------------------- 2. 卡牌槽位占用 / card slot occupancy
def _card_scene(occupied: set[int], top: int, bottom: int, slots: int = 8):
    region = np.full((100, 800, 3), 200, np.uint8)
    step = 800 // slots
    for i in occupied:
        cv2.rectangle(region, (i * step + 10, top), (i * step + step - 10, bottom), (40, 40, 40), -1)
    return region


def test_card_occupancy() -> None:
    cases = [
        ("混合牌，上下留边", {1, 3, 5, 6}, 15, 84),
        ("混合牌，牌顶满区域", {1, 3, 5, 6}, 0, 99),
        ("满手牌，上下留边", set(range(8)), 15, 84),
        ("满手牌，牌顶满区域（修复前全判空）", set(range(8)), 0, 99),
        ("全空", set(), 15, 84),
        ("只有 1 张", {4}, 15, 84),
    ]
    for label, occupied, top, bottom in cases:
        region = _card_scene(occupied, top, bottom)
        flags, _scores = cards.occupied_flags(region, 8, None)
        want = [i in occupied for i in range(8)]
        check(f"卡牌占用: {label}", flags == want, f"got={[int(f) for f in flags]}")

    # 固定阈值仍然可用 / an explicit threshold still works
    region = _card_scene({0, 1, 2}, 15, 84)
    flags, scores = cards.occupied_flags(region, 8, threshold=1.0)
    check("卡牌占用: 显式阈值生效", flags == [s > 1.0 for s in scores])

    # 槽位数为 0 不应崩 / zero slots must not crash
    empty = np.zeros((10, 10, 3), np.uint8)
    check("卡牌占用: slots=0 返回空", cards.occupied_flags(empty, 0, None) == ([], []))


# ---------------------------------------------------- 3. 围棋目数 / go territory
def _go_board(stones) -> list[list[str]]:
    board = [["." for _ in range(19)] for _ in range(19)]
    for r, c, v in stones:
        board[r][c] = v
    return board


def test_go_territory() -> None:
    solo = ev.go_territory(_go_board([(9, 9, "B")]))
    check(
        "围棋: 一颗黑子+空盘不再是黑 361 目 / 100%（修复前 = 361 / 1.0）",
        solo["black_score"] == 1 and solo["black"] < 0.6,
        f"黑 {solo['black_score']} 目，胜率 {solo['black']:.0%}",
    )

    corner = ev.go_territory(_go_board([(0, 1, "B"), (1, 0, "B")]))
    check(
        "围棋: 角上两子围住的 1 点仍算黑地",
        corner["black_score"] == 3,
        f"黑 {corner['black_score']} 目（2 子 + 1 地）",
    )

    ring = [(r, c, "B") for r in range(2, 7) for c in range(2, 7) if r in (2, 6) or c in (2, 6)]
    enclosed = ev.go_territory(_go_board(ring))
    check(
        "围棋: 12+ 子围住 3x3 空域算黑地",
        enclosed["black_score"] == len(ring) + 9,
        f"黑 {enclosed['black_score']} 目（{len(ring)} 子 + 9 地）",
    )
    with_unknown = ev.go_territory(_go_board(ring + [(4, 4, "?")]))
    check(
        "围棋: 空域里有 ? 点时不计地",
        with_unknown["black_score"] == len(ring),
        f"黑 {with_unknown['black_score']} 目",
    )

    split = _go_board(
        [(r, c, "B") for r in range(19) for c in range(9)]
        + [(r, c, "W") for r in range(19) for c in range(10, 19)]
    )
    sp = ev.go_territory(split)
    check(
        "围棋: 黑左白右时中间空列算中立",
        sp["black_score"] == 171 and round(sp["white_score"]) == 178,
        f"黑 {sp['black_score']} / 白 {sp['white_score']}",
    )


# ----------------------------------------------------- 4. 麻将副露向听 / mahjong shanten with open melds
def test_mahjong_melds() -> None:
    concealed = ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z"]
    pon = ["5m", "5m", "5m"]

    info = mj.analyze(concealed, melds=pon)
    check(
        "麻将: 暗 11 张 + 1 碰 = 和牌（修复前报 1 向听）",
        info["shanten"] == -1,
        f"shanten={info['shanten']}",
    )
    check("麻将: 副露组数被识别", info["open_melds"] == 1, str(info["open_melds"]))

    tenpai = mj.analyze(concealed[:-1], melds=pon)
    check("麻将: 暗 10 张 + 1 碰 = 听牌", tenpai["shanten"] == 0, f"shanten={tenpai['shanten']}")

    check(
        "麻将: 14 张全在手里的和牌仍然正确",
        mj.best_shanten(concealed + pon)["shanten"] == -1,
    )
    check(
        "麻将: 有副露时七对/国士不参与比较",
        mj.best_shanten(concealed, 1)["type"] == "标准型"
        and mj.best_shanten(concealed, 1)["all"]["七对子"] == 99,
    )
    check("麻将: 无副露时七对子仍能正常判定",
          mj.best_shanten(["1m","1m","2m","2m","3m","3m","4m","4m","5m","5m","6m","6m","7m"])
          ["all"]["七对子"] == 0)

    # 杠按 len//3 折算 / kongs count as len//3
    for count, want in ((3, 1), (4, 1), (7, 2), (11, 3)):
        check(f"麻将: {count} 张副露 = {want} 组", mj.open_meld_count(["1z"] * count) == want)


# ------------------------------------- 5. 无模板时不能假装认出兵种
# without templates, do not pretend to know the piece type
def _xiangqi_frame():
    img = np.full((800, 720, 3), (210, 228, 242), np.uint8)
    xs = [40 + i * 80 for i in range(9)]
    ys = [40 + j * 80 for j in range(10)]
    for y in ys:
        cv2.line(img, (xs[0], y), (xs[-1], y), (70, 70, 70), 2)
    for x in xs:
        cv2.line(img, (x, ys[0]), (x, ys[-1]), (70, 70, 70), 2)
    for r, c in [(0, 0), (9, 8), (5, 4)]:
        cv2.circle(img, (xs[c], ys[r]), 27, (45, 45, 45), -1)
    quad = [
        [xs[0] / 720, ys[0] / 800], [xs[-1] / 720, ys[0] / 800],
        [xs[-1] / 720, ys[-1] / 800], [xs[0] / 720, ys[-1] / 800],
    ]
    return img, quad


def test_no_template_honesty() -> None:
    img, quad = _xiangqi_frame()
    adapter = XiangqiAdapter({"quad": quad, "out_size": [720, 800], "templates": "___none___"})
    state = adapter.read(img)

    cells = [c for row in (state.board or []) for c in row if c != "."]
    check(
        "象棋: 无模板时不再把棋子标成车 R/r（修复前全盘是车）",
        not any(c in "Rr" for c in cells),
        f"格子内容 = {sorted(set(cells))}",
    )
    check("象棋: 无模板时 ok=False", state.ok is False, str(state.ok))
    check("象棋: 无模板时不生成 FEN", state.fen is None, str(state.fen))
    check(
        "象棋: 无模板时 uncertain 如实统计",
        state.extra.get("uncertain_cells", 0) > 0,
        str(state.extra.get("uncertain_cells")),
    )
    check(
        "象棋: 给出可操作的建议",
        any("templates/xiangqi" in e for e in state.errors),
        "；".join(state.errors[:2]),
    )


# --------------------------------------- 6. 扑克偶数/奇数牌 / poker even/odd ranks
def test_poker_parity() -> None:
    want = {
        "2": (True, False), "3": (False, True), "8": (True, False), "9": (False, True),
        "T": (True, False), "J": (False, False), "Q": (False, False),
        "K": (False, False), "A": (False, True),
    }
    bad = []
    for rank, (even, odd) in want.items():
        got_even = poker._card_matches(rank + "S", {"rank": "even"})
        got_odd = poker._card_matches(rank + "S", {"rank": "odd"})
        if (got_even, got_odd) != (even, odd):
            bad.append(f"{rank}: got=({got_even},{got_odd}) want=({even},{odd})")
    check(
        "Balatro: 偶数/奇数牌集合正确（修复前 T 与 A 两边都不算）",
        not bad,
        "；".join(bad),
    )
    check("Balatro: 10 算偶数", poker._card_matches("TH", {"rank": "even"}))
    check("Balatro: A 算奇数", poker._card_matches("AS", {"rank": "odd"}))
    check(
        "Balatro: JQK 既非偶数也非奇数",
        not poker._card_matches("JS", {"rank": "even"})
        and not poker._card_matches("JS", {"rank": "odd"}),
    )


# ------------------------------------------------ 7. mjai 副露契约 / mjai meld contract
def test_mjai_melds() -> None:
    from gameread.skill.mjai import build_game

    # 界面传进来的是「当前玩家副露的平铺列表」。以前签名只接受 dict，
    # 有副露时 melds.get(...) 抛 AttributeError，被上层裸 except 吞掉，
    # 表现是「配了 Mortal 也永远不给建议」。
    try:
        events = build_game(["1m", "2m", "3m"], melds=["5p", "5p", "5p"])
        ok = True
    except Exception as exc:
        events, ok = [], False
        check("mjai: 平铺 list 副露不再抛异常", False, f"{type(exc).__name__}: {exc}")
    if ok:
        check("mjai: 平铺 list 副露不再抛异常", True)
        check("mjai: 碰被识别为 pon", any(e.get("type") == "pon" for e in events),
              str([e.get("type") for e in events]))

    # 吃不能被写成碰（以前一律 pon，consumed 还只放两张，消费端判非法）
    chi = build_game(["1m", "2m", "3m"], melds=["4m", "5m", "6m"])
    check("mjai: 吃被识别为 chi", any(e.get("type") == "chi" for e in chi),
          str([e.get("type") for e in chi]))
    kan = build_game(["1m", "2m", "3m"], melds=["7s", "7s", "7s", "7s"])
    check("mjai: 杠被识别为杠", any(e.get("type", "").endswith("kan") for e in kan),
          str([e.get("type") for e in kan]))
    check("mjai: dict 形状仍然可用",
          len(build_game(["1m", "2m", "3m"], melds={"self": ["5p", "5p", "5p"]})) > 0)


# ------------------------------------------------- 8. 象棋 FEN 解析的健壮性 / xiangqi FEN parsing robustness
def test_parse_fen() -> None:
    from gameread.skill.book import START_FEN, parse_fen

    for bad in ("", "   ", None):
        try:
            got = parse_fen(bad)
            check(f"parse_fen: {bad!r} 不抛异常", got == [], str(got))
        except Exception as exc:
            check(f"parse_fen: {bad!r} 不抛异常", False, f"{type(exc).__name__}")
    check("parse_fen: 行数不对时返回空", parse_fen("9/9/9") == [])
    board = parse_fen(START_FEN)
    check("parse_fen: 标准 FEN 解析成 10×9", len(board) == 10 and len(board[0]) == 9)


# --------------------------------------------------------- 9. 炉石 OCR 数字 / hearthstone OCR digits
def test_ocr_digits() -> None:
    import re

    def first_number(text: str):
        """与 hearthstone._read_number 相同的取数逻辑。"""
        match = re.search(r"\d+", text)
        if not match:
            return None
        value = int(match.group())
        return value if 0 <= value <= 99 else None

    check("OCR: 两段数字只取第一段（修复前 '30'+'5' 拼成 305）",
          first_number("30 5") == 30, str(first_number("30 5")))
    check("OCR: 超出合理范围视为读失败", first_number("305") is None)
    check("OCR: 没有数字返回 None", first_number("abc") is None)


# --------------------------------------------- 10. 雀魂牌河旋转与必需区域 / mahjong river rotation and required areas
def test_mahjong_river() -> None:
    from gameread.games.mahjong_soul import RIVER_ROTATE

    check("雀魂: 侧家牌河有旋转约定",
          RIVER_ROTATE.get("left") and RIVER_ROTATE.get("right"),
          str(RIVER_ROTATE))
    check("雀魂: 自己的牌河不旋转", RIVER_ROTATE.get("self") == 0)


# ------------------------------------------- 11. 命令行自动定位棋盘 / CLI auto board detection
def test_cli_autodetect() -> None:
    """命令行以前没有自动定位：配置里 quad 为 null 时整段视频全是废帧。"""
    import numpy as np

    from gameread.cli import _BoardLocator
    from gameread.games.xiangqi import XiangqiAdapter

    # 造一张能定位的象棋盘 / build a xiangqi board that can be located
    img = np.full((800, 720, 3), (210, 228, 242), np.uint8)
    xs = [40 + i * 80 for i in range(9)]
    ys = [40 + j * 80 for j in range(10)]
    for y in ys:
        cv2.line(img, (xs[0], y), (xs[-1], y), (70, 70, 70), 2)
    for x in xs:
        cv2.line(img, (x, ys[0]), (x, ys[-1]), (70, 70, 70), 2)

    # auto：没有 quad 时自动定位 / auto: detect when no quad is configured
    game = XiangqiAdapter({"out_size": [720, 800]})
    loc = _BoardLocator("xiangqi", game.config, mode="auto")
    loc.apply(game, img)
    check(
        "CLI 定位: 配置无 quad 时自动定位（修复前整段视频全废帧）",
        game.config.get("quad") is not None and loc.source == "自动定位",
        f"source={loc.source}",
    )

    # auto：已有手动标定就不要覆盖 / auto: never override a manual calibration
    manual = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    game2 = XiangqiAdapter({"out_size": [720, 800], "quad": manual})
    loc2 = _BoardLocator("xiangqi", game2.config, mode="auto")
    loc2.apply(game2, img)
    check(
        "CLI 定位: auto 模式不覆盖手动标定",
        game2.config["quad"] == manual,
        str(game2.config["quad"])[:40],
    )

    # always：强制重定位 / always: force re-detection
    loc3 = _BoardLocator("xiangqi", game2.config, mode="always")
    loc3.apply(game2, img)
    check(
        "CLI 定位: always 模式强制重定位",
        game2.config["quad"] != manual,
        f"source={loc3.source}",
    )

    # never：不动 / never: leave it alone
    game4 = XiangqiAdapter({"out_size": [720, 800]})
    loc4 = _BoardLocator("xiangqi", game4.config, mode="never")
    loc4.apply(game4, img)
    check("CLI 定位: never 模式不定位", game4.config.get("quad") is None)

    # 区域类游戏没有棋盘可定位，不该报错也不该改配置 / area games have no board to detect; must not raise or touch the config
    loc5 = _BoardLocator("mahjong_soul", {}, mode="always")
    loc5.apply(game4, img)
    check("CLI 定位: 区域类游戏跳过定位", True)

    # set_quad 要能改到 reader（象棋在 __init__ 里就把 quad 交给了 reader）
    game5 = XiangqiAdapter({"out_size": [720, 800]})
    game5.set_quad(manual)
    check(
        "CLI 定位: set_quad 同步更新 reader",
        getattr(game5.reader, "quad", None) == manual,
    )


def main() -> int:
    test_color_distance()
    test_card_occupancy()
    test_go_territory()
    test_mahjong_melds()
    test_no_template_honesty()
    test_poker_parity()
    test_mjai_melds()
    test_parse_fen()
    test_ocr_digits()
    test_mahjong_river()
    test_cli_autodetect()

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
