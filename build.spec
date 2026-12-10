# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。

    pyinstaller build.spec

产物：dist/Game-GridLens/Game-GridLens.exe

用 onedir 而不是 onefile：启动快很多（onefile 每次运行都要先解压到临时目录，
opencv 这种大依赖会慢 3~5 秒）。分发时整个 Game-GridLens 文件夹一起给。
"""

import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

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

# 版本号：从 gameread/__init__.py 读，不另写一份
# version comes from gameread/__init__.py; there is no second copy
sys.path.insert(0, str(ROOT))
from build_version import read_version, version_tuple  # noqa: E402

VERSION = read_version(ROOT)
VERSION_4 = version_tuple(VERSION)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=VERSION_4,
        prodvers=VERSION_4,
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "080404B0",              # 简体中文 / zh-CN, Unicode
                    [
                        StringStruct("CompanyName", "Game-GridLens"),
                        StringStruct("FileDescription", "Game-GridLens 游戏画面识别"),
                        StringStruct("FileVersion", VERSION),
                        StringStruct("InternalName", "Game-GridLens"),
                        StringStruct("OriginalFilename", "Game-GridLens.exe"),
                        StringStruct("ProductName", "Game-GridLens"),
                        StringStruct("ProductVersion", VERSION),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [0x0804, 1200])]),
    ],
)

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
    version=version_info,   # exe 右键属性里的版本号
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
