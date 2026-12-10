"""环境自检：判断哪些引擎能用、缺什么。

普通用户不需要懂 CUDA/cuDNN——这里帮他探一遍，能用的直接用，不能用的
说清楚缺什么、影响是什么。

    python run.py --check-env

Environment self-check: which engines work and what is missing. Users should not need to
understand CUDA/cuDNN; this probes once, uses what works and explains what is missing
and what it affects.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .settings import PROJECT_ROOT, MODELS_DIR, effective_engines

# KataGo 各版本需要的运行环境 / Runtime requirements per KataGo build
BACKEND_NEEDS = {
    "cuda": "CUDA + cuDNN（NVIDIA 显卡专用，最快）",
    "opencl": "显卡驱动自带的 OpenCL（NVIDIA/AMD/Intel 都行，通用）",
    "eigen": "无依赖（纯 CPU，最慢）",
}


def _within(path: Path, root: Path) -> bool:
    """``path`` 是否真的位于 ``root`` 目录树内（解析软链接与 ``..`` 之后判断）。

    Whether ``path`` really lies inside the ``root`` tree (checked after resolving
    symlinks and ``..``).
    """
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def probe_exe(path: str | Path, timeout: float = 40.0) -> tuple[bool, str]:
    """试跑 ``exe version``，返回 ``(能否运行, 说明)``。

    **只执行 models/ 目录树内的可执行文件**。这个方法会被 ``--check-env`` 和
    启动自检自动调用，属于「用户没主动点也会跑」的路径，所以不能信任配置里
    随手填的路径：``configs/engines.json`` 是纯文本、可以被随手分享，
    里面写个 ``..\\..\\Windows\\System32\\calc.exe`` 就能借自检执行任意程序。
    真要运行外部引擎，走 ``GtpEngine`` / ``UciEngine`` 的显式配置路径。

    Run ``exe version`` and return ``(runs, detail)``. **Only executables inside the
    models/ tree are run.** ``--check-env`` and the startup self-check call this
    automatically, so a path from config cannot be trusted: ``configs/engines.json`` is
    plain text and easy to share, and a value that escapes the project would otherwise
    run arbitrary programs through the self-check. Real external engines go through the
    explicit ``GtpEngine`` / ``UciEngine`` config path.
    """
    target = Path(path)
    if not target.is_absolute():
        target = PROJECT_ROOT / target

    if not _within(target, PROJECT_ROOT):
        return False, "路径不在项目目录内，已拒绝自动执行"
    if not target.is_file():
        return False, "文件不存在"

    try:
        result = subprocess.run(
            [str(target), "version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, "启动超时"
    except OSError as exc:
        return False, f"无法启动：{exc}"

    if result.returncode == 0:
        output = (result.stdout or "") + (result.stderr or "")
        for line in output.splitlines():
            if "Using" in line:
                return True, line.strip()
        return True, "可运行"

    code = result.returncode
    if code == 0xC0000135:
        return False, "缺少 DLL（CUDA 版通常缺 cuDNN）"
    return False, f"退出码 {code}（0x{code & 0xFFFFFFFF:X}）"


def detect_katago() -> dict:
    """在 models/ 下找所有 KataGo，试跑并挑出最快的可用版本。

    Find every KataGo under models/, probe them and pick the fastest working build.
    """
    candidates = []
    for exe in MODELS_DIR.rglob("katago.exe"):
        if not exe.is_file():
            continue
        name = str(exe).lower()
        if "cuda" in name:
            backend, priority = "cuda", 0
        elif "opencl" in name:
            backend, priority = "opencl", 1
        elif "eigen" in name:
            backend, priority = "eigen", 2
        else:
            # 目录名里没写后端，试跑后据输出判断
            # Backend not in the directory name; decide from the probe output
            backend, priority = "unknown", 3
        ok, detail = probe_exe(exe)
        candidates.append(
            {
                "path": str(exe.relative_to(PROJECT_ROOT)),
                "backend": backend,
                "priority": priority,
                "ok": ok,
                "detail": detail,
            }
        )

    candidates.sort(key=lambda c: (not c["ok"], c["priority"]))
    chosen = candidates[0] if candidates and candidates[0]["ok"] else None
    return {"chosen": chosen, "all": candidates}


def check_environment() -> dict:
    """汇总环境情况，给界面/命令行显示。

    Summarize the environment for the UI / command line.
    """
    katago = detect_katago()
    engines = effective_engines()

    mortal_dir = MODELS_DIR / "mortal"
    mortal_present = mortal_dir.is_dir() and any(mortal_dir.iterdir())

    return {
        "python": sys.version.split()[0],
        "katago": katago,
        "mortal": {
            "present": mortal_present,
            "command": engines.get("mortal_command", ""),
        },
        "models_dir": str(MODELS_DIR),
    }


def format_report(info: dict) -> str:
    """把自检结果排成人话。

    Lay the self-check results out as readable text.
    """
    lines = [f"Python {info['python']}", ""]

    lines.append("KataGo（围棋）:")
    katago = info["katago"]
    if not katago["all"]:
        lines.append("  · 未找到，围棋只用本地目数估算")
    else:
        for item in katago["all"]:
            mark = "✓" if item["ok"] else "✗"
            backend = item["backend"]
            need = BACKEND_NEEDS.get(backend, "")
            lines.append(f"  {mark} {item['path']}")
            lines.append(f"      {item['detail']}")
            if need and not item["ok"]:
                lines.append(f"      需要：{need}")
        chosen = katago["chosen"]
        if chosen:
            lines.append(f"  → 将使用 {chosen['backend']} 版")
        else:
            lines.append("  → 没有可用版本，围棋只用本地估算")

    lines.append("")
    lines.append("Mortal（麻将）:")
    if info["mortal"]["present"]:
        lines.append(f"  ✓ 已下载，命令：{info['mortal']['command']}")
        lines.append("     还需要装依赖：pip install -r models/mortal/requirements.txt")
    else:
        lines.append("  · 未找到，麻将只用本地向听/进张分析")

    lines.append("")
    lines.append("说明：所有分析都有本地降级，引擎只是把估算变成精确值。")
    lines.append("      没有显卡也能用，只是围棋的引擎分析会慢一些。")
    return "\n".join(lines)
