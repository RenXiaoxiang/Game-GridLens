#!/usr/bin/env python
"""项目入口。

    Game-GridLens.exe           # 双击直接进图形界面
    python run.py --gui         # 同上
    python run.py --help        # 命令行用法
    python run.py --image x.png --game gomoku

规则：不带任何参数时进界面；带了参数就走命令行。
"""

import sys
import traceback


def _log_crash() -> None:
    """打包成 exe 后没有控制台，异常写进同目录的 error.log 便于排查。"""
    try:
        from pathlib import Path

        target = Path(sys.argv[0]).resolve().parent / "error.log"
        target.write_text(traceback.format_exc(), encoding="utf-8")
    except Exception:
        pass


def _run() -> int:
    # 双击 exe 时 argv 只有程序本身，默认进界面
    if "--gui" in sys.argv or len(sys.argv) == 1:
        from gameread.gui import main as gui_main

        return gui_main()

    from gameread.cli import main

    return main()


if __name__ == "__main__":
    try:
        raise SystemExit(_run())
    except SystemExit:
        raise
    except BaseException:
        _log_crash()
        raise
