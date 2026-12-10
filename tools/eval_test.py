"""验证麻将向听与胜率/目数估算。

Verify mahjong shanten and win-rate/territory estimates.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill import eval as ev  # noqa: E402
from gameread.skill import mahjong as mj  # noqa: E402
from gameread.skill import poker  # noqa: E402


def check(name, got, want):
    ok = got == want
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {got}（期望 {want}）")
    return ok


def main() -> int:
    results = []

    # 麻将：听牌（0 向听） / mahjong: tenpai (0 shanten)
    tenpai = ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "5m", "5m"]
    results.append(check("听牌手牌向听", mj.best_shanten(tenpai)["shanten"], 0))

    # 麻将：已和牌（-1 向听） / mahjong: complete hand (-1 shanten)
    agari = ["1m", "2m", "3m", "4p", "5p", "6p", "7s", "8s", "9s", "2z", "2z", "2z", "5m", "5m"]
    results.append(check("和牌手牌向听", mj.best_shanten(agari)["shanten"], -1))

    # 麻将：七对子一向听 / mahjong: chiitoi one-away
    chiitoi = ["1m", "1m", "2m", "2m", "3m", "3m", "4m", "4m", "5m", "5m", "6m", "6m", "7m"]
    info = mj.best_shanten(chiitoi)
    results.append(check("七对子向听", min(info["all"].values()), 0))

    # 有效牌 / ukeire
    uke = mj.ukeire(tenpai)
    print(f"     听牌有效牌 {len(uke)} 种：{[u['tile'] for u in uke[:6]]}")

    # 小丑牌得分 / balatro scoring
    score = poker.estimate_score(["AS", "AH", "AD", "KS", "KH"])
    print(f"     葫芦得分：{score['chips']} 筹码 × {score['mult']} 倍 = {score['score']}")
    results.append(check("葫芦牌型", score["hand"], "葫芦"))
    results.append(check("葫芦筹码", score["chips"], 40 + 11 + 11 + 11 + 10 + 10))

    top = poker.best_scores(["AS", "AH", "AD", "KS", "KH", "2C"], 2)
    print(f"     最佳打法：{[t['hand'] for t in top]}")

    # 象棋胜率 / xiangqi win rate
    board = mj_board = [["." for _ in range(9)] for _ in range(10)]
    board[9][4] = "K"
    board[0][4] = "k"
    board[9][0] = "R"
    board[9][8] = "R"
    rate = ev.xiangqi_win_rate(board)
    print(f"     象棋（红多两车）：红 {rate['red']:.0%} / 黑 {rate['black']:.0%}")
    results.append(check("象棋红方占优", rate["red"] > 0.5, True))

    # 围棋目数 / go territory
    go_board = [["." for _ in range(19)] for _ in range(19)]
    for r in range(19):
        go_board[r][0] = "B"
        go_board[r][18] = "W"
    terr = ev.go_territory(go_board)
    print(f"     围棋：黑 {terr['black_score']} 目 / 白 {terr['white_score']} 目")
    results.append(check("围棋黑方更大", terr["black_score"] > 0, True))

    print(f"\n{sum(results)}/{len(results)} 通过")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
