"""立直麻将役种与点数回归。

核心是两件事：

1. **役种判定**：以前只有 13 种役能被认出来，平和/一杯口/二杯口/三色/一气/
   对对和/三暗刻/小三元/混全带幺九/纯全带幺九/绿一色 这些 YAKU 表里写着、
   代码里却从没 ``add()`` 过的役全部判不出来（平和手直接 0 番 0 点）。
2. **点数计算**：闲家自摸少算一半、不按 100 点取整。

每条断言的期望值都按日麻标准记分表核对。

Riichi mahjong yaku and scoring regression.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.riichi import analyze_hand, detect_yaku, fu, points  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


def tiles(*groups) -> list[str]:
    """把若干组牌拼成一整手牌。

    Flatten several tile groups into a single hand.
    """
    out: list[str] = []
    for group in groups:
        out.extend(group)
    return out


def ids(hand, melds=None, **kw) -> set[str]:
    return {y["id"] for y in detect_yaku(hand, melds, **kw)["yaku"]}


# ------------------------------------------------------------------ 役种 / yaku
def test_yaku() -> None:
    # ---- 平和：四组顺子 + 非役牌雀头 / pinfu: four runs + non-yakuhai pair
    pinfu = tiles(
        ["1m", "2m", "3m"], ["4p", "5p", "6p"], ["7s", "8s", "9s"],
        ["2s", "3s", "4s"], ["5m", "5m"],
    )
    check("平和: 能判出来了（修复前 0 番）", "pinfu" in ids(pinfu))
    r = analyze_hand(pinfu)
    check("平和: 1 番 30 符 1000 点", (r["han"], r["fu"], r["points"]) == (1, 30, 1000),
          f"{r['han']}番{r['fu']}符{r['points']}点")

    # 平和 + 断幺九 / pinfu + tanyao
    tanyao_pinfu = tiles(
        ["2m", "3m", "4m"], ["4p", "5p", "6p"], ["3s", "4s", "5s"],
        ["6s", "7s", "8s"], ["5m", "5m"],
    )
    check("平和+断幺九: 2 番", analyze_hand(tanyao_pinfu)["han"] == 2)

    # 雀头是役牌 -> 不是平和 / a yakuhai pair -> not pinfu
    yakuhai_pair = tiles(
        ["1m", "2m", "3m"], ["4p", "5p", "6p"], ["7s", "8s", "9s"],
        ["2s", "3s", "4s"], ["5z", "5z"],
    )
    check("平和: 役牌雀头不成立", "pinfu" not in ids(yakuhai_pair))

    # ---- 一杯口 / 二杯口 / Iipeikou / Ryanpeikou
    # 用字牌雀头把平和排除掉，单独验证一杯口是 1 番
    iipeikou = tiles(
        ["1m", "2m", "3m"], ["1m", "2m", "3m"], ["4p", "5p", "6p"],
        ["7s", "8s", "9s"], ["5z", "5z"],
    )
    check("一杯口: 判出（修复前判不出）", "iipeikou" in ids(iipeikou))
    check("一杯口: 1 番", analyze_hand(iipeikou)["han"] == 1,
          str(analyze_hand(iipeikou)["han"]))

    ryanpeikou = tiles(
        ["1m", "2m", "3m"], ["1m", "2m", "3m"], ["4p", "5p", "6p"],
        ["4p", "5p", "6p"], ["5m", "5m"],
    )
    info = ids(ryanpeikou)
    check("二杯口: 判出且不重复算一杯口", "ryanpeikou" in info and "iipeikou" not in info)
    check("二杯口: 符数按 30（不是七对子的 25）", fu(ryanpeikou) == 30, str(fu(ryanpeikou)))

    # ---- 三色同顺 / 一气通贯 / sanshoku / ittsu
    sanshoku = tiles(
        ["1m", "2m", "3m"], ["1p", "2p", "3p"], ["1s", "2s", "3s"],
        ["4m", "5m", "6m"], ["5z", "5z"],
    )
    check("三色同顺: 判出（修复前判不出）", "sanshoku" in ids(sanshoku))
    check("三色同顺: 2 番", analyze_hand(sanshoku)["han"] == 2,
          str(analyze_hand(sanshoku)["han"]))

    ittsu = tiles(
        ["1m", "2m", "3m"], ["4m", "5m", "6m"], ["7m", "8m", "9m"],
        ["2p", "3p", "4p"], ["5z", "5z"],
    )
    check("一气通贯: 判出（修复前判不出）", "ittsu" in ids(ittsu))
    check("一气通贯: 2 番", analyze_hand(ittsu)["han"] == 2,
          str(analyze_hand(ittsu)["han"]))

    # ---- 对对和 / 三暗刻（四组刻子全暗 = 四暗刻） / toitoi / sanankou (four concealed triplets = suuankou)
    toitoi = tiles(
        ["1m", "1m", "1m"], ["2p", "2p", "2p"], ["3s", "3s", "3s"],
        ["4m", "4m", "4m"], ["5p", "5p"],
    )
    info = ids(toitoi)
    check("对对和: 判出", "toitoi" in info)
    check("四暗刻: 全暗四刻子判役满", "suuankou" in info, str(sorted(info)))

    # 三组暗刻 + 一组副露顺子 -> 三暗刻（且不是对对和、不是四暗刻）
    # three concealed triplets + one open run -> sanankou (not toitoi, not suuankou)
    sans_ankou = tiles(
        ["1m", "1m", "1m"], ["2p", "2p", "2p"], ["3s", "3s", "3s"], ["5p", "5p"]
    )
    info = ids(sans_ankou, melds=["4m", "5m", "6m"], closed=False)
    check("三暗刻: 三组暗刻 + 副露顺子判出", "sanankou" in info, str(sorted(info)))
    check("三暗刻: 不是四暗刻", "suuankou" not in info)
    check("三暗刻: 也不是对对和（有一组顺子）", "toitoi" not in info)

    # ---- 小三元 / shousangen
    shousangen = tiles(
        ["5z", "5z", "5z"], ["6z", "6z", "6z"], ["1m", "2m", "3m"],
        ["4p", "5p", "6p"], ["7z", "7z"],
    )
    info = ids(shousangen)
    check("小三元: 判出（修复前判不出）", "shousangen" in info, str(sorted(info)))

    # ---- 混全带幺九 / 纯全带幺九 / chanta / junchan
    chanta = tiles(
        ["1m", "2m", "3m"], ["7p", "8p", "9p"], ["1s", "1s", "1s"],
        ["7z", "7z", "7z"], ["9m", "9m"],
    )
    check("混全带幺九: 判出", "chanta" in ids(chanta))
    junchan = tiles(
        ["1m", "2m", "3m"], ["7p", "8p", "9p"], ["1s", "1s", "1s"],
        ["9m", "9m", "9m"], ["9p", "9p"],
    )
    check("纯全带幺九: 判出", "junchan" in ids(junchan))

    # ---- 绿一色 / ryuuiisou
    ryuuiisou = tiles(
        ["2s", "3s", "4s"], ["2s", "3s", "4s"], ["6s", "6s", "6s"],
        ["8s", "8s", "8s"], ["6z", "6z"],
    )
    check("绿一色: 判出", "ryuuiisou" in ids(ryuuiisou))

    # ---- 七对子（纯七对拆不成标准型） / chiitoi (a pure seven-pair hand cannot be parsed as the standard form)
    chiitoi = tiles(
        ["1m", "1m"], ["2m", "2m"], ["3m", "3m"], ["4p", "4p"],
        ["5p", "5p"], ["6s", "6s"], ["7s", "7s"],
    )
    r = analyze_hand(chiitoi)
    check("七对子: 2 番 25 符 1600 点",
          (r["han"], r["fu"], r["points"]) == (2, 25, 1600),
          f"{r['han']}番{r['fu']}符{r['points']}点")

    # ---- 国士无双 / kokushi
    kokushi = tiles(
        ["1m", "9m"], ["1p", "9p"], ["1s", "9s"],
        ["1z", "2z", "3z", "4z", "5z", "6z", "7z"], ["1m"],
    )
    check("国士无双: 13 番", analyze_hand(kokushi)["han"] >= 13)


# ------------------------------------------------------- 小四喜的误判 / shousuushii false positive
def test_shousuushii() -> None:
    three_winds_pair = tiles(
        ["1z", "1z", "1z"], ["2z", "2z", "2z"], ["3z", "3z", "3z"],
        ["4z", "4z"], ["5p", "5p", "5p"],
    )
    check("小四喜: 三风刻 + 第四风雀头才成立", "shousuushii" in ids(three_winds_pair))

    # 三个风刻 + 普通雀头：这是三暗刻/对对和，**不是**役满。
    # 修复前只要数到 3 个风刻就 add("shousuushii")，直接按 13 番报出去。
    normal_pair = tiles(
        ["1z", "1z", "1z"], ["2z", "2z", "2z"], ["3z", "3z", "3z"],
        ["5p", "5p", "5p"], ["6m", "6m"],
    )
    info = ids(normal_pair)
    check("小四喜: 三风刻 + 普通雀头不成立（修复前的误判）",
          "shousuushii" not in info, str(sorted(info)))

    four_winds = tiles(
        ["1z", "1z", "1z"], ["2z", "2z", "2z"], ["3z", "3z", "3z"],
        ["4z", "4z", "4z"], ["5p", "5p"],
    )
    check("大四喜: 四风刻成立", "daisuushii" in ids(four_winds))


# ------------------------------------------------------------------ 点数 / points
def test_points() -> None:
    table = [
        # (番, 符, 闲荣, 闲自摸, 庄荣, 庄自摸) / (han, fu, non-dealer ron, non-dealer tsumo, dealer ron, dealer tsumo)
        (1, 30, 1000, 1100, 1500, 1500),
        (2, 30, 2000, 2000, 2900, 3000),
        (2, 20, 1300, 1500, 2000, 2100),
        (3, 30, 3900, 4000, 5800, 6000),
        (4, 30, 7700, 7900, 11600, 11700),
        (5, 30, 8000, 8000, 12000, 12000),
        (6, 30, 12000, 12000, 18000, 18000),
        (13, 30, 32000, 32000, 48000, 48000),
    ]
    bad = []
    for han, f, a, b, c, d in table:
        got = (points(han, f), points(han, f, tsumo=True),
               points(han, f, dealer=True), points(han, f, dealer=True, tsumo=True))
        if got != (a, b, c, d):
            bad.append(f"{han}番{f}符 得{got} 期望{(a, b, c, d)}")
    check("点数: 全部符合标准记分表", not bad, "；".join(bad))

    check(
        "点数: 闲家自摸不再少一半（修复前 30符1番自摸返回 480）",
        points(1, 30, tsumo=True) == 1100,
        str(points(1, 30, tsumo=True)),
    )
    check(
        "点数: 结果都是 100 的整数倍",
        all(points(h, 30) % 100 == 0 for h in range(1, 14))
        and all(points(h, 30, tsumo=True) % 100 == 0 for h in range(1, 14)),
    )
    check("点数: 0 番返回 0", points(0, 30) == 0)


def main() -> int:
    test_yaku()
    test_shousuushii()
    test_points()

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
