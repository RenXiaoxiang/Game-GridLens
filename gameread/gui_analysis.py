"""从识别结果生成分析：指标、备选方案、开局文本。

从 gui.py 里拆出来的纯逻辑部分，不碰任何 Tk 控件，方便单独测试。
"""

from __future__ import annotations

from typing import Any

from .i18n import t


def build_analysis(
    game: str,
    state: Any,
    side: str,
    boss_name: str | None = None,
    baseline: dict | None = None,
) -> dict:
    """返回 ``{"metrics": [...], "plans": [...], "opening_text": str, "hint": dict|None}``。"""
    metrics: list[str] = []
    plans: list[dict] = []
    opening_text = ""
    hint: dict | None = None

    if not state.ok:
        return {"metrics": metrics, "plans": plans, "opening_text": opening_text, "hint": hint}

    try:
        if game == "gomoku" and state.board:
            metrics, plans, hint = _gomoku(state, side)
        elif game == "go" and state.board:
            metrics = _go(state)
        elif game in ("xiangqi", "chess") and state.board:
            metrics, plans, opening_text = _chess_family(game, state)
        elif game == "mahjong_soul":
            metrics = _mahjong(state)
        elif game == "balatro":
            metrics, plans = _balatro(state, boss_name, baseline)
    except Exception as exc:  # 分析失败不该影响识别结果展示
        metrics.append(f"分析失败：{exc}")

    return {"metrics": metrics, "plans": plans, "opening_text": opening_text, "hint": hint}


def _gomoku(state, side: str):
    from .skill import eval as ev
    from .skill.gomoku import top_moves

    colors = {"side.black": "B", "side.white": "W"}
    my_color = colors.get(side, "B")

    metrics: list[str] = []
    plans: list[dict] = []
    moves = top_moves(state.board, my_color, 3)
    for move in moves:
        plans.append(
            {
                "rank": move["rank"],
                "title": f"({move['row']}, {move['col']})",
                "detail": move["reason"],
                "row": move["row"],
                "col": move["col"],
            }
        )

    rate = ev.gomoku_win_rate(state.board, my_color)
    metrics.append(t("an.winrate", a=f"你 {rate['mine']:.0%}", b=f"对手 {rate['theirs']:.0%}"))
    steps = ev.gomoku_steps_to_win(state.board, my_color)
    if steps.get("steps"):
        metrics.append(f"最快 {steps['steps']} 手赢：{steps['reason']}")
    else:
        metrics.append(f"杀棋：{steps['reason']}")

    return metrics, plans, (moves[0] if moves else None)


def _go(state) -> list[str]:
    from .skill import eval as ev

    terr = ev.go_territory(state.board)
    return [
        f"目数：黑 {terr['black_score']} / 白 {terr['white_score']}（贴目 {terr['komi']}）",
        f"胜率估算：黑 {terr['black']:.0%} / 白 {terr['white']:.0%}",
    ]


def _chess_family(game: str, state):
    from .skill import eval as ev

    metrics: list[str] = []
    plans: list[dict] = []
    opening_text = ""

    if game == "xiangqi":
        rate = ev.xiangqi_win_rate(state.board)
        metrics.append(
            f"子力差 {rate['advantage']:+.1f}，"
            f"胜率估算：红 {rate['red']:.0%} / 黑 {rate['black']:.0%}"
        )
        from .skill.book import xiangqi_book

        book = xiangqi_book()
        info = book.identify(state.board)
        opening_text = book.describe(state.board)
        if info and info.get("next_move"):
            plans.append(
                {
                    "rank": 1,
                    "title": info["next_move"],
                    "detail": f"{info['name']} 的常见下一手（第 {info['step'] + 1} 手）",
                }
            )
    else:
        rate = ev.chess_win_rate(state.board)
        metrics.append(
            f"子力差 {rate['advantage']:+.1f}，"
            f"胜率估算：白 {rate['white']:.0%} / 黑 {rate['black']:.0%}"
        )

    return metrics, plans, opening_text


def _mahjong(state) -> list[str]:
    from .skill import mahjong as mj
    from .skill.mahjong_tracker import WHO_CN

    # 注意用 is not None：1m 的索引是 0，直接 if 会被当假值过滤掉
    hand = [c for c in (state.extra.get("hand") or []) if mj.tile_index(c) is not None]
    if not hand:
        return []

    rivers = state.extra.get("rivers") or {}
    melds = state.extra.get("melds") or []
    dora = state.extra.get("dora") or []

    info = mj.analyze(hand, melds=melds, rivers=rivers, dora=dora)
    shanten = info["shanten"]
    label = "已和牌" if shanten < 0 else "听牌" if shanten == 0 else f"{shanten} 向听"

    metrics = [f"手牌 {info['tiles']} 张，{label}（{info['type']}）"]
    if info["ukeire"]:
        tiles = " ".join(f"{u['tile']}×{u['left']}" for u in info["ukeire"][:6])
        metrics.append(t("an.remaining", tiles=tiles))
    metrics.append(f"目标牌型：{'、'.join(info['yaku'])}")

    counted = {who: len(tiles) for who, tiles in rivers.items() if tiles}
    if counted:
        parts = "，".join(f"{WHO_CN.get(who, who)} {n} 张" for who, n in counted.items())
        metrics.append(f"牌河：{parts}")

    total_seen = sum(1 for v in rivers.values() for _ in v)
    if total_seen:
        metrics.append(f"场上已见 {total_seen} 张废牌，剩余牌按公开信息计算")

    return metrics


def _balatro(state, boss_name: str | None, baseline: dict | None):
    from .skill import balatro as bj
    from .skill.enhancement import ENHANCE_NAMES, augment_scores
    from .skill.poker import keep_advice

    metrics: list[str] = []
    plans: list[dict] = []

    known = [c for c in (state.extra.get("hand") or []) if c != "unknown"]
    boss_id = None
    if boss_name and boss_name != "无":
        boss_id = next((b["id"] for b in bj.bosses() if b["cn"] == boss_name), None)

    info = bj.advise(
        known,
        boss_id,
        jokers=[j for j in (state.extra.get("jokers") or []) if j != "unknown"],
        enhancements=state.extra.get("enhancements") or {},
    )

    joker_count = state.extra.get("joker_count", 0)
    hand_count = state.extra.get("hand_count", 0)

    # 隐藏牌面的 Boss：识别不到就转成概率建议
    if not known and info["boss"] and str(info["boss"].get("kind", "")).startswith("hide"):
        blind = bj.cached_blind_advice()
        metrics.append(f"盲选期望：出 {blind['best_count']} 张约 {blind['best_ev']} 分")
        top = blind["odds"][:4]
        metrics.append(
            "牌型概率：" + "、".join(f"{o['hand']} {o['prob']:.0%}" for o in top)
        )
        metrics.extend(blind["tips"])
        plans.append(
            {
                "rank": 1,
                "title": f"出满 5 张（期望 {blind['best_ev']} 分）",
                "detail": blind["tips"][1],
            }
        )

    if info["current_hand"]:
        metrics.append(t("an.current_hand", hand=info["current_hand"]))
    if info["debuffed"]:
        metrics.append(f"被削弱（不计分）：{' '.join(info['debuffed'])}")
    metrics.extend(info["tips"])
    metrics.extend(f"⚠ {w}" for w in info["warnings"])

    ph = bj.phase(joker_count)
    metrics.append(t("an.phase", name=ph["name"], desc=ph["desc"]))
    metrics.extend(f"　{tip}" for tip in ph["advice"][:2])
    metrics.extend(bj.reminders(hand_count, joker_count, info["debuffed"]))

    keep = keep_advice(known)
    if keep["target"]:
        metrics.append(f"留牌：保留 {' '.join(keep['keep'])} —— {keep['reason']}")
    else:
        metrics.append(f"留牌：{keep['reason']}")

    targets = bj.joker_target(ph["name"])
    if targets:
        metrics.append("该找的小丑：" + "；".join(targets[:2]))

    enh_map = state.extra.get("enhancements") or {}
    if enh_map:
        aug = augment_scores(known, enh_map)
        detail = "、".join(
            f"{card}={ENHANCE_NAMES.get(kind, kind)}" for card, kind in enh_map.items()
        )
        metrics.append(f"增强牌：{detail}")
        metrics.append(
            f"增强加成：+{aug['chips']} 筹码、+{aug['mult']:g} 倍率、×{aug['x_mult']:g}"
        )

    if baseline:
        delta = joker_count - baseline["jokers"]
        metrics.append(
            f"对比开局（{baseline['time']}）：小丑牌 "
            f"{baseline['jokers']} → {joker_count}（{'+' if delta >= 0 else ''}{delta}）"
        )

    # 用已知牌（手牌 + 出牌区）估牌堆，算下一手能成什么牌型的概率
    from .skill.poker import next_hand_odds

    played = [c for c in (state.extra.get("played") or []) if c != "unknown"]
    seen_cards = known + played
    if seen_cards:
        odds = next_hand_odds(seen_cards, 8, 250)
        if odds["odds"]:
            top = odds["odds"][:3]
            metrics.append(
                f"下一手概率（牌池 {odds['pool']} 张）："
                + "、".join(f"{o['hand']} {o['prob']:.0%}" for o in top)
            )

    for item in info["plays"]:
        detail = f"{' '.join(item['cards'])} · {item['chips']} 筹码 × {item['mult']:g}"
        if item.get("x_mult", 1) not in (1, 1.0):
            detail += f" × {item['x_mult']:g} 倍乘"
        plans.append(
            {
                "rank": item["rank"],
                "title": f"{item['hand']}　{item['score']} 分",
                "detail": detail,
            }
        )
    if info["plays"]:
        best = info["plays"][0]
        metrics.insert(0, f"本手最高：{best['score']} 分（{best['hand']}）")

    return metrics, plans
