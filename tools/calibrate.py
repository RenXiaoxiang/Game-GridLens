#!/usr/bin/env python
"""交互式标定：把棋盘四角 / UI 区域标出来，写回 configs/。

用法::

    # 棋盘类：点四个角（左上、右上、右下、左下）
    # board games: click the four corners (top-left, top-right, bottom-right, bottom-left)
    python tools/calibrate.py --game xiangqi --window 中国象棋

    # 麻将 / 炉石：逐个框选区域 / mahjong / hearthstone: box each area
    python tools/calibrate.py --game mahjong_soul --window 雀魂

    # 也可以对一张离线截图标定 / an offline screenshot can be calibrated too
    python tools/calibrate.py --game chess --image tests/chess.png

操作：鼠标点击/框选，Enter 确认，r 重来，Esc 取消。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gameread.calib import pick_area, pick_quad  # noqa: E402
from gameread.capture import Grabber, enable_dpi_awareness  # noqa: E402
from gameread.config import load_config, save_config  # noqa: E402

BOARD_GAMES = {"xiangqi", "chess", "go", "gomoku"}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    enable_dpi_awareness()
    import gameread.games  # noqa: F401
    from gameread import adapter as adapter_mod

    parser = argparse.ArgumentParser(description="交互式标定游戏画面区域")
    parser.add_argument("--game", required=True, help="适配器名，可用 list 查看全部")
    parser.add_argument("--window", help="窗口标题关键字")
    parser.add_argument("--region", help="屏幕区域 left,top,width,height")
    parser.add_argument("--image", help="离线截图")
    parser.add_argument("--config", help="要读写的配置文件")
    parser.add_argument("--out", help="输出配置文件（默认写回 --config 或 configs/<game>.json）")
    args = parser.parse_args(argv)

    if args.game == "list":
        print("\n".join(adapter_mod.available()))
        return 0

    cfg = load_config(args.config or args.game)
    region = None
    if args.region:
        region = tuple(int(float(v)) for v in args.region.replace(" ", "").split(","))

    grabber = Grabber(
        backend="file" if args.image else "auto",
        region=region,
        window=args.window or cfg.get("window"),
        image=args.image,
    )
    try:
        frame = grabber.grab()
    finally:
        grabber.close()

    cls = adapter_mod.get_class(args.game)
    is_board = args.game in BOARD_GAMES

    if is_board:
        quad = pick_quad(frame)
        if quad is None:
            print("已取消")
            return 1
        cfg["quad"] = quad
        print(f"quad = {quad}")
    else:
        defaults = cls.default_config.get("areas", {})
        areas = dict(cfg.get("areas") or defaults)
        for name in defaults:
            print(f"标定区域 {name} ...")
            area = pick_area(frame, name)
            if area is None:
                print(f"  跳过 {name}，保留原值")
                continue
            areas[name] = area
            print(f"  {name} = {area}")
        cfg["areas"] = areas

    path = save_config(args.out or args.config or args.game, cfg)
    print(f"已保存: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
