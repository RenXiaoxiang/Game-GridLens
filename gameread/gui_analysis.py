"""从识别结果生成分析：指标、备选方案、开局文本。

从 gui.py 里拆出来的纯逻辑部分，不碰任何 Tk 控件，方便单独测试。

Build analysis from a recognition result: metrics, candidate plans, opening text.

Pure logic split out of gui.py; it touches no Tk widgets, so it can be tested on its own.
"""

from __future__ import annotations

import logging
from typing import Any

from .i18n import t

logger = logging.getLogger(__name__)


def build_analysis(
    game: str,
    state: Any,
    side: str,
    boss_name: str | None = None,
    baseline: dict | None = None,
) -> dict:
    """返回 ``{"metrics": [...], "plans": [...], "opening_text": str, "hint": dict|None}``。

    Return ``{"metrics": [...], "plans": [...], "opening_text": str, "hint": dict|None}``.
    """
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
    except Exception as exc:  # 分析失败不该影响识别结果展示 / analysis failure must not break result display
        metrics.append(t("an.failed", err=exc))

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
    metrics.append(
        t("an.winrate",
          a=t("an.who_you", rate=f"{rate['mine']:.0%}"),
          b=t("an.who_opp", rate=f"{rate['theirs']:.0%}"))
    )
    steps = ev.gomoku_steps_to_win(state.board, my_color)
    if steps.get("steps"):
        metrics.append(t("an.fastest_win", n=steps["steps"], reason=steps["reason"]))
    else:
        metrics.append(t("an.kill", reason=steps["reason"]))

    return metrics, plans, (moves[0] if moves else None)


_GO_ENGINE = None  # KataGo 实例缓存：启动一次用到底，别每次都拉进程 / KataGo cache: start once and reuse, no process per analysis


def close_go_engine() -> None:
    """关闭缓存的 KataGo 引擎。

    ``_GO_ENGINE`` 是模块级缓存（启动一次用到底），必须由宿主在退出时显式关闭：
    ``GtpEngine`` 背后是一个子进程（或一条 TCP 连接）+ 一个读线程，不关就会在
    程序退出后继续驻留，反复开关界面会累积多个进程占内存和端口。

    Close the cached KataGo engine.

    ``_GO_ENGINE`` is a module-level cache (start once, use until exit), and the host must
    close it explicitly on exit: ``GtpEngine`` wraps a child process (or a TCP connection)
    plus a reader thread; left alone it keeps running after the program exits, and opening
    and closing the UI accumulates processes that eat memory and ports.
    """
    global _GO_ENGINE
    engine = _GO_ENGINE
    _GO_ENGINE = None
    if engine is None:
        return
    try:
        engine.close()
    except Exception as exc:
        logger.debug("关闭缓存的 KataGo 失败: %s", exc)


def _go_engine():
    """按配置懒加载 KataGo。不可用返回 None。

    优先连远程（Docker 里的 KataGo），没有再启动本地进程。

    Lazily start KataGo from config. Returns None when unavailable.

    Try remote first (KataGo in Docker); only start a local process if there is none.
    """
    global _GO_ENGINE
    if _GO_ENGINE is not None:
        return _GO_ENGINE
    from .settings import effective_engines

    cfg = effective_engines()
    try:
        from .engines import GtpEngine

        remote = str(cfg.get("katago_remote") or "").strip()
        if remote:
            host, _, port = remote.partition(":")
            _GO_ENGINE = GtpEngine(remote=(host, int(port or 12345)))
            return _GO_ENGINE

        path = str(cfg.get("katago_path") or "").strip()
        if not path:
            return None
        _GO_ENGINE = GtpEngine(
            path,
            model=str(cfg.get("katago_model") or "").strip() or None,
            config=str(cfg.get("katago_config") or "").strip() or None,
        )
    except Exception as exc:
        # 只说一次，别每次分析都刷屏；用 INFO 让 -v 能看到原因 / log once, not on every analysis; INFO so -v shows the reason
        logger.info("KataGo 不可用，改用本地目数估算: %s", exc)
        _GO_ENGINE = None
    return _GO_ENGINE


def _go(state) -> list[str]:
    from .skill import eval as ev

    terr = ev.go_territory(state.board)
    metrics = [
        t("an.territory_line", black=terr["black_score"], white=terr["white_score"],
          komi=terr["komi"]),
        t("an.winrate", a=f"{terr['black']:.0%}", b=f"{terr['white']:.0%}"),
    ]

    # 配了 KataGo 就用引擎算一步推荐着法 / with KataGo configured, ask the engine for one recommended move
    engine = _go_engine()
    if engine is not None and state.board:
        try:
            from .engines import rc_to_gtp

            engine.clear()
            size = len(state.board)
            for r, row in enumerate(state.board):
                for c, cell in enumerate(row):
                    if cell in ("B", "W"):
                        engine.play(cell, r, c)
            move = engine.genmove("B")
            if move is not None:
                metrics.append(t("an.kata_move", move=rc_to_gtp(move[0], move[1], size)))
            else:
                metrics.append(t("an.kata_pass"))
        except Exception as exc:
            metrics.append(t("an.kata_error", err=str(exc)[:60]))

    return metrics


def _chess_family(game: str, state):
    from .skill import eval as ev

    metrics: list[str] = []
    plans: list[dict] = []
    opening_text = ""

    if game == "xiangqi":
        rate = ev.xiangqi_win_rate(state.board)
        metrics.append(
            t("an.material", diff=rate["advantage"],
              a=f"{rate['red']:.0%}", b=f"{rate['black']:.0%}")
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
                    "detail": t("an.next_move", name=info["name"],
                                step=info["step"] + 1),
                }
            )
    else:
        rate = ev.chess_win_rate(state.board)
        metrics.append(
            t("an.material", diff=rate["advantage"],
              a=f"{rate['white']:.0%}", b=f"{rate['black']:.0%}")
        )

    return metrics, plans, opening_text


def _mahjong(state) -> list[str]:
    from .skill import mahjong as mj
    from .skill.mahjong_tracker import who_label

    # 注意用 is not None：1m 的索引是 0，直接 if 会被当假值过滤掉 / note the is not None: the 1m index is 0, a plain if would drop it
    hand = [c for c in (state.extra.get("hand") or []) if mj.tile_index(c) is not None]
    if not hand:
        return []

    rivers = state.extra.get("rivers") or {}
    melds = state.extra.get("melds") or []
    dora = state.extra.get("dora") or []

    info = mj.analyze(hand, melds=melds, rivers=rivers, dora=dora)
    shanten = info["shanten"]
    if shanten < 0:
        label = t("state.agari")
    elif shanten == 0:
        label = t("state.tenpai")
    else:
        label = t("state.n_shanten", n=shanten)

    kind = {
        "标准型": "type.standard",
        "七对子": "type.chiitoi",
        "国士无双": "type.kokushi",
    }.get(info["type"], "type.standard")

    metrics = [t("an.shanten", n=info["tiles"], state=label, type=t(kind))]
    if info["ukeire"]:
        tiles = " ".join(f"{u['tile']}×{u['left']}" for u in info["ukeire"][:6])
        metrics.append(t("an.remaining", tiles=tiles))
    metrics.append(t("an.yaku", yaku="、".join(info["yaku"])))

    # 已经和牌：给出役种、番数、符数、点数 / already won: show yaku, han, fu and points
    if shanten < 0:
        from .i18n import get_language
        from .skill.riichi import analyze_hand

        result = analyze_hand(hand, melds, closed=not melds, tsumo=False)
        if result["yaku"]:
            use_zh = get_language() == "zh"
            names = "、".join(
                f"{(y['cn'] if use_zh else y['en'])}({y['han']})"
                for y in result["yaku"][:4]
            )
            metrics.insert(
                0,
                t(
                    "mahjong.win",
                    yaku=names,
                    han=result["han"],
                    fu=result["fu"],
                    points=result["points"],
                ),
            )

    counted = {who: len(tiles) for who, tiles in rivers.items() if tiles}
    if counted:
        parts = t("an.river_sep").join(
            t("an.river_item", who=who_label(who), n=n)
            for who, n in counted.items()
        )
        metrics.append(t("an.river", parts=parts))

    total_seen = sum(1 for v in rivers.values() for _ in v)
    if total_seen:
        metrics.append(t("an.seen_discards", n=total_seen))

    # 配了 Mortal 就让它给建议，没有就停在本地估算 / with Mortal configured ask it for advice, otherwise stop at the local estimate
    mortal_advice = _mortal_advice(hand, rivers, melds, dora)
    if mortal_advice:
        metrics.insert(0, mortal_advice)

    return metrics


def _mortal_advice(hand, rivers, melds, dora) -> str | None:
    """调 Mortal 拿一句建议；没配置或失败就返回 None。

    Ask Mortal for one suggestion; return None when unconfigured or on failure.
    """
    from .settings import effective_engines

    cfg = effective_engines()
    command = str(cfg.get("mortal_command") or "").strip()
    if not command:
        return None

    try:
        from .skill.mjai import build_game
        from .skill.mortal import MortalClient

        events = build_game(hand, rivers, melds, dora=dora)
        with MortalClient(command, timeout=20) as client:
            result = client.predict(events)
        if not result:
            return None
        pai = result.get("pai") or "?"
        prob = result.get("prob")
        if isinstance(prob, (int, float)):
            return t("an.mortal_suggest", tile=pai, prob=f"{prob:.0%}")
        return t("an.mortal_suggest_plain", tile=pai)
    except Exception as exc:
        # 以前是裸 except，配了 Mortal 却没建议时完全查不到原因
        # used to be a bare except, so a configured Mortal returning nothing left no clue
        logger.warning("Mortal 调用失败，改用本地估算: %s", exc)
        return None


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

    # 隐藏牌面的 Boss：识别不到就转成概率建议 / Boss hiding its tiles: fall back to probability advice when unrecognized
    if not known and info["boss"] and str(info["boss"].get("kind", "")).startswith("hide"):
        blind = bj.cached_blind_advice()
        metrics.append(t("bal.blind", n=blind["best_count"], ev=blind["best_ev"]))
        top = blind["odds"][:4]
        metrics.append(
            t("bal.blind_odds", list="、".join(f"{o['hand']} {o['prob']:.0%}" for o in top))
        )
        metrics.extend(blind["tips"])
        plans.append(
            {
                "rank": 1,
                "title": t("bal.best_play", ev=blind["best_ev"]),
                "detail": blind["tips"][1],
            }
        )

    if info["current_hand"]:
        metrics.append(t("an.current_hand", hand=info["current_hand"]))
    if info["debuffed"]:
        metrics.append(t("bal.debuffed", cards=" ".join(info["debuffed"])))
    metrics.extend(info["tips"])
    metrics.extend(f"⚠ {w}" for w in info["warnings"])

    ph = bj.phase(joker_count)
    metrics.append(t("an.phase", name=ph["name"], desc=ph["desc"]))
    metrics.extend(f"　{tip}" for tip in ph["advice"][:2])
    metrics.extend(bj.reminders(hand_count, joker_count, info["debuffed"]))

    keep = keep_advice(known)
    if keep["target"]:
        metrics.append(t("bal.keep", cards=" ".join(keep["keep"]), reason=keep["reason"]))
    else:
        metrics.append(t("bal.keep_hint", reason=keep["reason"]))

    targets = bj.joker_target(ph["name"])
    if targets:
        metrics.append(t("bal.joker_target", list="；".join(targets[:2])))

    enh_map = state.extra.get("enhancements") or {}
    if enh_map:
        aug = augment_scores(known, enh_map)
        detail = "、".join(
            f"{card}={ENHANCE_NAMES.get(kind, kind)}" for card, kind in enh_map.items()
        )
        metrics.append(t("bal.enhance", list=detail))
        metrics.append(
            t("bal.enhance_bonus", chips=aug["chips"], mult=aug["mult"], x=aug["x_mult"])
        )

    if baseline:
        delta = joker_count - baseline["jokers"]
        metrics.append(
            t("bal.baseline", time=baseline["time"], before=baseline["jokers"],
              after=joker_count, delta=f"{'+' if delta >= 0 else ''}{delta}")
        )

    # 用已知牌（手牌 + 出牌区）估牌堆，算下一手能成什么牌型的概率
    # estimate the wall from known tiles (hand + discards) and the odds for each next hand
    from .skill.poker import next_hand_odds

    played = [c for c in (state.extra.get("played") or []) if c != "unknown"]
    seen_cards = known + played
    if seen_cards:
        odds = next_hand_odds(seen_cards, 8, 250)
        if odds["odds"]:
            top = odds["odds"][:3]
            metrics.append(
                t("bal.next_odds", pool=odds["pool"],
                  list="、".join(f"{o['hand']} {o['prob']:.0%}" for o in top))
            )

    for item in info["plays"]:
        detail = t("bal.play_detail", cards=" ".join(item["cards"]),
                   chips=item["chips"], mult=f"{item['mult']:g}")
        if item.get("x_mult", 1) not in (1, 1.0):
            detail = t("bal.play_xmult", detail=detail, x=f"{item['x_mult']:g}")
        plans.append(
            {
                "rank": item["rank"],
                "title": t("bal.play_title", hand=item["hand"], score=item["score"]),
                "detail": detail,
            }
        )
    if info["plays"]:
        best = info["plays"][0]
        metrics.insert(0, t("an.best", score=best["score"], hand=best["hand"]))

    return metrics, plans
