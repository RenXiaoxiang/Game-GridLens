"""临时：打包后的自检，确认数据文件和模块都进包了。

Temporary post-build self-check: confirm the data files and modules are bundled.
"""

import subprocess
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist" / "Game-GridLens"
EXE = DIST / "Game-GridLens.exe"


def main() -> int:
    print(f"exe 存在: {EXE.exists()}  ({EXE.stat().st_size / 1024 / 1024:.1f} MB)" if EXE.exists()
          else f"exe 不存在: {EXE}")
    if not EXE.exists():
        return 1

    total = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(f"整个目录: {total / 1024 / 1024:.0f} MB")

    for name in ("configs", "templates", "docs", "gameread"):
        path = DIST / ("_internal" if (DIST / "_internal").exists() else "") / name
        print(f"  {name}: {'✓' if path.exists() else '✗'}")

    data = DIST / "_internal" / "gameread" / "skill" / "data"
    if data.exists():
        print(f"  技能数据: {len(list(data.glob('*.json')))} 个 json")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
