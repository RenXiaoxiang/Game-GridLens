"""命令行入口。

Command-line entry point.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from . import adapter as adapter_mod
from .capture import enable_dpi_awareness, list_windows
from .coach import Coach, LLMClient
from .config import load_config
from .overlay import render, side_by_side
from .sources import ImageDirSource, StaticSource, VideoSource, WindowSource, open_source
from .timeline import Timeline
from .utils import setup_logging

logger = logging.getLogger(__name__)


def _fix_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass


def _parse_region(text: str) -> tuple[int, int, int, int]:
    parts = [p for p in text.replace(" ", "").split(",") if p]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("region 格式应为 left,top,width,height")
    return tuple(int(float(p)) for p in parts)  # type: ignore[return-value]


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器（供 ``--help`` 和实际解析共用）。

    Build the argument parser (shared by ``--help`` and real parsing).
    """
    p = argparse.ArgumentParser(
        prog="gameread",
        description="纯图像读取游戏画面（不碰内存），支持实时窗口 / 视频 / 图片序列并生成解说",
    )
    p.add_argument("--game", help="适配器名：xiangqi / chess / go / mahjong_soul / hearthstone")

    # 输入源 / Input sources
    p.add_argument("--window", help="窗口标题关键字，自动跟随该窗口客户区")
    p.add_argument("--region", type=_parse_region, help="屏幕区域 left,top,width,height")
    p.add_argument("--image", help="单张图片")
    p.add_argument("--video", help="视频文件（mp4/avi/mkv）")
    p.add_argument("--frames", help="图片序列目录，按文件名排序")
    p.add_argument("--sample-fps", type=float, default=2.0, help="视频抽帧频率，默认 2")
    p.add_argument("--max-frames", type=int, help="最多处理多少帧")
    p.add_argument("--backend", default="auto", choices=["auto", "dxcam", "mss", "pillow", "file"])

    # 解说 / Commentary
    p.add_argument("--commentary", action="store_true", help="输出中文解说")
    p.add_argument("--engine", help="UCI 引擎路径，如 pikafish.exe / stockfish.exe")
    p.add_argument("--engine-depth", type=int, default=12)
    p.add_argument("--llm-url", help="OpenAI 兼容接口，如 http://127.0.0.1:11434/v1")
    p.add_argument("--llm-model", default="qwen2.5:7b")
    p.add_argument("--stable", type=int, help="去抖帧数（默认窗口 2，视频/图片 1）")

    # 输出 / Output
    p.add_argument("--timeline", action="store_true", help="结束时输出事件时间线 JSON")
    p.add_argument("--config", help="配置文件路径，或 configs 下的文件名")
    p.add_argument("--save", help="把最后一帧的标注结果保存为图片")
    p.add_argument("--json-only", action="store_true", help="只输出 JSON，不打印摘要")
    p.add_argument("--list-windows", action="store_true", help="列出当前可见窗口标题")
    p.add_argument("--list-games", action="store_true", help="列出可用适配器")

    # 实时模式 / Live mode
    p.add_argument("--once", action="store_true", help="只读一次（默认）")
    p.add_argument("--loop", action="store_true", help="持续读取")
    p.add_argument("--fps", type=float, default=2.0, help="实时模式的目标帧率")
    p.add_argument("--show", action="store_true", help="实时预览窗口，按 q 退出")

    # 诊断 / Diagnostics
    p.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="输出调试日志（-v 详细，-vv 更详细）",
    )
    p.add_argument("--log-file", help="把日志同时写到文件")
    p.add_argument(
        "--check-config", action="store_true",
        help="只校验配置文件，不启动识别",
    )
    return p


def _setup_logging(verbose: int, log_file: str | None) -> None:
    """按 -v 的个数选日志级别；不加 -v 时只在 WARNING 及以上输出。

    Pick the log level from the number of -v flags; without -v only WARNING and above.
    """
    level = logging.WARNING
    if verbose >= 2:
        level = logging.DEBUG
    elif verbose == 1:
        level = logging.INFO
    setup_logging(level=level, log_file=log_file)


def main(argv: list[str] | None = None) -> int:
    """命令行入口：解析参数 → 打开输入源 → 识别 → 输出 JSON/图/解说。

    CLI entry: parse args -> open source -> recognize -> emit JSON / image / commentary.
    """
    _fix_stdout()
    enable_dpi_awareness()
    import gameread.games  # noqa: F401  触发适配器注册 / trigger adapter registration

    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose, args.log_file)

    if args.list_windows:
        for hwnd, title in list_windows():
            print(f"{hwnd:>10}  {title}")
        return 0
    if args.list_games:
        for name in adapter_mod.available():
            print(name)
        return 0
    if not args.game:
        print("需要 --game，可选值见 --list-games", file=sys.stderr)
        return 2

    try:
        cfg = load_config(args.config)
    except FileNotFoundError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"配置不是合法 JSON: {exc}", file=sys.stderr)
        return 2
    if args.window:
        cfg["window"] = args.window
    if args.region:
        cfg["region"] = list(args.region)

    # --check-config：只体检配置，不真的去截图 / only validate the config, do not grab frames
    if args.check_config:
        from .config_schema import format_errors, validate_config

        ok, errors = validate_config(cfg, args.game)
        if ok:
            print(f"{args.game}: 配置校验通过")
            return 0
        print(f"{args.game}: 配置有 {len(errors)} 处问题", file=sys.stderr)
        print(format_errors(errors), file=sys.stderr)
        return 2

    try:
        game = adapter_mod.create(args.game, cfg)
    except KeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    # 配置可疑时不阻止运行（adapter 已经用 WARNING 写进日志了），
    # A suspicious config must not block startup (the adapter already logged a WARNING),
    # 先提示一句，免得用户以为警告是针对别的游戏。
    # so print one hint first, or users may think the warning is about another game.

    # 输入源 / Input source
    try:
        source = open_source(
            window=cfg.get("window"),
            region=tuple(cfg["region"]) if cfg.get("region") else None,  # type: ignore[arg-type]
            image=args.image,
            video=args.video,
            frames=args.frames,
            backend=args.backend,
            fps=args.fps,
            sample_fps=args.sample_fps,
            max_frames=args.max_frames,
        )
    except (LookupError, RuntimeError, FileNotFoundError) as exc:
        print(f"输入源初始化失败: {exc}", file=sys.stderr)
        return 3

    # 解说器 / Commentator
    coach: Coach | None = None
    if args.commentary:
        llm = None
        if args.llm_url:
            llm = LLMClient(base_url=args.llm_url, model=args.llm_model)
        coach = Coach(
            args.game,
            engine_path=args.engine,
            depth=args.engine_depth,
            llm=llm,
        )
        if coach.engine_error:
            print(f"⚠ 引擎不可用，降级为规则解说：{coach.engine_error}", file=sys.stderr)

    # 去抖帧数：视频/图片序列每帧往往只出现一次，窗口画面则要连续稳定几帧
    # Debounce frames: video/image frames usually appear once, a window needs several stable frames
    if args.stable is not None:
        stable = args.stable
    elif isinstance(source, (VideoSource, ImageDirSource, StaticSource)):
        stable = 1
    else:
        stable = 2
    timeline = Timeline(stable_frames=stable)

    analysis_mode = bool(args.commentary or args.timeline or args.video or args.frames)

    try:
        if analysis_mode:
            return _analyze(game, source, timeline, coach, args)
        return _live(game, source, timeline, args)
    finally:
        source.close()
        game.close()
        if coach is not None:
            coach.close()


# ------------------------------------------------------------------ 分析模式 / Analysis mode
def _analyze(game, source, timeline: Timeline, coach: Coach | None, args) -> int:
    import cv2

    is_single = isinstance(source, StaticSource)
    last_frame = None
    last_state = None
    printed_events = 0
    final_printed = False

    for packet in source:
        last_frame = packet.image
        state = game.read(packet.image)
        event = timeline.push(state, packet.timestamp)
        last_state = state

        if event is None and not state.ok and not args.json_only:
            if timeline.skipped <= 1:
                print(f"[{packet.timestamp:6.1f}s] 识别失败：{'; '.join(state.errors[:2])}",
                      file=sys.stderr)
            continue

        if event is not None:
            printed_events += 1
            print(f"[{event.t:6.1f}s] {event.kind}: {event.detail}")
            if coach is not None:
                commentary = coach.analyze(state, event)
                for line in commentary.text.splitlines():
                    print("    " + line)
                print()

    # 收尾：给出「当前局面」的整体解读（单图模式下这就是唯一输出）
    # Wrap up with an overall read of the current position (the only output in single-image mode)
    if coach is not None and last_state is not None and last_state.ok:
        final = coach.analyze(last_state, None)
        print("\n=== 当前局面 ===")
        for line in final.text.splitlines():
            print("    " + line)
        print()
        final_printed = True

    if last_state is not None and args.save and last_frame is not None:
        canvas = side_by_side(last_frame, last_state)
        Path(args.save).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(args.save, canvas)
        print(f"已保存标注图: {args.save}", file=sys.stderr)

    summary = timeline.summary()
    if args.timeline or args.commentary:
        print()
        print(json.dumps(summary, ensure_ascii=False, indent=2))

    if printed_events == 0 and not final_printed and not is_single:
        print(
            "没有检测到局面变化。可能是：视频太短、抽帧太稀（--sample-fps 4）、"
            "去抖帧数太大（--stable 1），或者区域没标定对。",
            file=sys.stderr,
        )
        return 1
    if last_state is not None and not last_state.ok and printed_events == 0:
        return 1
    return 0


# ------------------------------------------------------------------ 实时模式 / Live mode
def _live(game, source, timeline: Timeline, args) -> int:
    import cv2

    if not isinstance(source, WindowSource):
        # 单图：读一次 / Single image: read once
        for packet in source:
            state = game.read(packet.image)
            print(json.dumps(state.to_dict(), ensure_ascii=False, indent=2))
            if args.save:
                cv2.imwrite(args.save, side_by_side(packet.image, state))
            return 0 if state.ok else 1
        return 1

    interval = 1.0 / max(0.1, args.fps)
    last = 0.0
    for packet in source:
        state = game.read(packet.image)
        timeline.push(state, packet.timestamp)
        if time.time() - last >= interval:
            last = time.time()
            print(json.dumps(state.to_dict(), ensure_ascii=False), flush=True)
        if args.show:
            cv2.imshow("gameread", render(packet.image, state))
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        # --once 以前解析了却从没用过，行为全靠 not args.loop 决定；
        # --once used to be parsed but ignored; behavior came entirely from not args.loop;
        # 现在让它真的有约束力：只要没显式 --loop，就只读一帧退出。
        # now it is binding: without an explicit --loop, read one frame and exit.
        if args.once or not args.loop:
            break
        time.sleep(0.005)
    cv2.destroyAllWindows()
    return 0
