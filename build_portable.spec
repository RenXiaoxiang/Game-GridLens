# -*- mode: python ; coding: utf-8 -*-
"""便携完整版打包：把引擎也打进 dist，做到「解压即用」。

    pyinstaller build_portable.spec --noconfirm

产物 dist/Game-GridLens-Portable/，双击 exe 直接跑，不需要装 Python、
不需要配 CUDA——程序启动时会自己探测哪个 KataGo 版本能跑。

体积约 300MB（Python 运行时 179MB + 三个 KataGo 变体 + 权重 93MB）。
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
MODELS = ROOT / "models"

datas = [
    (str(ROOT / "configs"), "configs"),
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "docs"), "docs"),
]
for path in (ROOT / "gameread" / "skill" / "data").glob("*.json"):
    datas.append((str(path), "gameread/skill/data"))

# 引擎一起带上：只带不依赖 CUDA 运行库的两个版本。
# 为什么不带 cuda13 版：它需要 cublasLt64_13.dll（459MB）等运行时，
# 全塞进来包会变成 900MB+；有 N 卡的用户自己装了 CUDA 后再放进去即可。
if MODELS.is_dir():
    for name in ("katago-opencl", "katago-eigen"):
        src = MODELS / name
        if src.is_dir():
            datas.append((str(src), f"models/{name}"))
    # 权重只放一份，各版本共用
    for weight in MODELS.rglob("*.bin.gz"):
        datas.append((str(weight), "models/shared"))
        break
    for cfg in MODELS.rglob("default_gtp.cfg"):
        datas.append((str(cfg), "models/shared"))
        break

hidden = [
    "cv2", "mss", "PIL.Image", "tkinter", "tkinter.ttk",
    "tkinter.filedialog", "tkinter.messagebox", "numpy",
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
    excludes=[
        "matplotlib", "scipy", "pandas", "torch", "PyQt5", "PySide6",
        # 不要把 pip 装的 CUDA 运行库打进来（单个 cublasLt 就 459MB）
        "nvidia", "nvidia.cublas", "nvidia.cuda_runtime", "nvidia.cudnn",
        "nvidia.cuda_nvrtc",
    ],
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
    console=False,
    version=version_info,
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
    name="Game-GridLens-Portable",
)
