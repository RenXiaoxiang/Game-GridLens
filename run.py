#!/usr/bin/env python
"""项目入口。

    python run.py --gui        # 图形界面：选屏幕 → 标定 → 开始识别
    python run.py --help       # 命令行用法
"""

import sys

if "--gui" in sys.argv:
    from gameread.gui import main as gui_main

    raise SystemExit(gui_main())

from gameread.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
