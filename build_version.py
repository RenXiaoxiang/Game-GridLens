# -*- coding: utf-8 -*-
"""两个 spec 共用的版本信息（PyInstaller 的 ``version=`` 参数）。

Shared version info for both specs (PyInstaller's ``version=`` argument).

版本号只从 ``gameread/__init__.py`` 读，不在这里另写一份——以前打包出来的
exe 属性永远是 "1.0.0"，和实际代码对不上。

The version comes only from ``gameread/__init__.py``; there is no second copy.
Packaged exes used to carry a permanent "1.0.0" that did not match the code.
"""

import re
from pathlib import Path


def read_version(root: Path) -> str:
    """从 gameread/__init__.py 读出 ``__version__``。

    Read ``__version__`` from gameread/__init__.py.

    用正则而不是 import：打包时 import 会把 cv2/numpy 一起拉起来，没必要。
    A regex instead of an import: importing during a build would drag in
    cv2/numpy for no reason.
    """
    text = (Path(root) / "gameread" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not match:
        raise SystemExit("gameread/__init__.py 里找不到 __version__")
    return match.group(1)


def version_tuple(version: str) -> tuple[int, int, int, int]:
    """``"0.2.0"`` -> ``(0, 2, 0, 0)``；Windows 文件属性只吃四段数字。

    Turn ``"0.2.0"`` into ``(0, 2, 0, 0)``; Windows file properties need four
    numeric fields.
    """
    parts = [int(p) for p in re.findall(r"\d+", version)[:4]]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])  # type: ignore[return-value]
