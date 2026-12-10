#!/usr/bin/env python
"""项目入口。

    Game-GridLens.exe           # 双击直接进图形界面
    python run.py --gui         # 同上
    python run.py --help        # 命令行用法
    python run.py --image x.png --game gomoku

规则：不带任何参数时进界面；带了参数就走命令行。
"""

import os
import sys
import traceback
from datetime import datetime


def _attach_console() -> None:
    """打包版是窗口程序（console=False），命令行模式下没有 stdout。

    双击进界面时 stdout 本来就该是空的；但用 ``Game-GridLens.exe --image x.png``
    这种命令行用法时，输出得有地方去。这里在**有父控制台**时挂回去。
    挂不上（从资源管理器双击、没有控制台）就保持原样，不影响界面。

    The packaged build is a windowed app (console=False), so command-line mode has
    no stdout. Double-clicking into the UI should stay silent, but
    ``Game-GridLens.exe --image x.png`` needs somewhere to print. Attach back to
    the parent console when there is one; if there is none (launched from Explorer)
    nothing changes and the UI is unaffected.
    """
    if os.name != "nt":
        return
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        import ctypes

        ATTACH_PARENT_PROCESS = -1
        if not ctypes.windll.kernel32.AttachConsole(ATTACH_PARENT_PROCESS):
            return
        for name, mode in (("stdout", "w"), ("stderr", "w")):
            try:
                stream = open("CONOUT$", mode, encoding="utf-8", errors="replace", buffering=1)
            except OSError:
                continue
            setattr(sys, name, stream)
    except Exception:
        # 挂不上就算了，界面照常用 / if attaching fails, the UI still works
        pass


# 必须在任何输出之前：--version / --help 都依赖 stdout
# must run before any output: --version and --help both need stdout
_attach_console()

# 控制台默认是 GBK，输出对勾、日文等字符会崩，统一成 UTF-8
# console defaults to GBK; checkmarks and Japanese text would crash — force UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream is not None:
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _log_crash() -> None:
    """打包成 exe 后没有控制台，异常写进同目录的 error.log 便于排查。

    用追加而不是覆盖：用户连续崩几次时，能看到是不是同一个地方出的问题。

    No console when packaged as an exe, so write the traceback to error.log next to it.
    
    Append rather than overwrite: repeated crashes then show whether it is the same spot.
    """
    try:
        from pathlib import Path

        target = Path(sys.argv[0]).resolve().parent / "error.log"
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        header = (
            f"\n{'=' * 70}\n"
            f"[{stamp}] 未捕获异常\n"
            f"argv: {sys.argv}\n"
            f"python: {sys.version.split()[0]}  平台: {sys.platform}\n"
            f"{'=' * 70}\n"
        )
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(header)
            fh.write(traceback.format_exc())
            fh.write("\n")
    except Exception:
        pass


def _run() -> int:
    # 环境自检：看看引擎能不能用、缺什么 / environment self-check: which engines work, what is missing
    if "--check-env" in sys.argv:
        from gameread.probe import check_environment, format_report

        print(format_report(check_environment()))
        return 0

    # 界面模式也把日志接上：警告写 stderr（打包版本有 error.log 兜底）
    if "--gui" in sys.argv or len(sys.argv) == 1:
        import logging

        from gameread.utils import setup_logging

        setup_logging(level=logging.WARNING)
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
