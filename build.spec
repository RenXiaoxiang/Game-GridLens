# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。

    pyinstaller build.spec

产物：dist/Game-GridLens/Game-GridLens.exe

用 onedir 而不是 onefile：启动快很多（onefile 每次运行都要先解压到临时目录，
opencv 这种大依赖会慢 3~5 秒）。分发时整个 Game-GridLens 文件夹一起给。
"""

from pathlib import Path

ROOT = Path(SPECPATH)

# 随程序分发的数据：配置、模板说明、开局库文档、技能数据
datas = [
    (str(ROOT / "configs"), "configs"),
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "docs"), "docs"),
]
for path in (ROOT / "gameread" / "skill" / "data").glob("*.json"):
    datas.append((str(path), "gameread/skill/data"))

hidden = [
    "cv2",
    "mss",
    "PIL.Image",
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
    "numpy",
]

a = Analysis(
    ["run.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "scipy", "pandas", "torch", "PyQt5", "PySide6"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Game-GridLens",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 双击直接进界面，不弹黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Game-GridLens",
)
