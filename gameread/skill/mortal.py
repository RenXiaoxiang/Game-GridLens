"""Mortal 接入：通过 mjai 协议给「打哪张」打分。

Mortal 是日麻 AI，读 mjai 格式的对局（stdin 一行一个 JSON），
输出对每张候选牌的评分（stdout 一行一个 JSON）。

典型启动方式（取决于你怎么装的）::

    python -m mortal                       # pip 安装
    mortal.exe                             # 打包版
    ./mortal                              # Linux

本模块只负责「喂进去、读出来」，不参与识别。找不到 Mortal 时返回 None，
上层自动降级成本地启发式（向听 + 有效牌）。
"""

from __future__ import annotations

import json
import queue
import shlex
import shutil
import subprocess
import threading
from pathlib import Path


class MortalError(RuntimeError):
    """Mortal 启动失败、超时、或进程意外退出。

    Raised when Mortal fails to start, times out, or exits unexpectedly.
    """


class MortalClient:
    """和 Mortal 进程通信，拿每张候选牌的评分。

    Mortal 是「有状态」的：要先喂完整牌局历史，再问当前该打什么。
    所以每次预测都重放一遍事件流，保证它的内部状态和我们看到的一致。

    Talk to the Mortal process and score every candidate discard.
    
    Mortal is stateful: it needs the full game history before it can answer.
    So each prediction replays the event stream to keep its internal state in sync.
    """

    def __init__(
        self,
        command: str | list[str] | Path,
        timeout: float = 20.0,
        extra_args: list[str] | None = None,
    ):
        """启动 Mortal 子进程并挂一个读线程。

        ``command`` 可以是 PATH 里的命令名、带空格的命令串（``python -m mortal``）
        或可执行文件的完整路径。

        Start the Mortal subprocess and attach a reader thread.
        
        ``command`` may be a command on PATH, a command line with spaces
        (``python -m mortal``), or a full path to an executable.
        """
        if isinstance(command, Path):
            args = [str(command)]
        elif isinstance(command, str):
            # 允许带空格，比如 "python -m mortal" / spaces allowed, e.g. "python -m mortal"
            args = shlex.split(command, posix=False)
        else:
            args = list(command)

        if extra_args:
            args += list(extra_args)

        resolved = shutil.which(args[0])
        if resolved:
            args[0] = resolved
        elif not Path(args[0]).exists():
            raise MortalError(f"找不到 Mortal 可执行文件: {args[0]}")

        self.command = args
        self.timeout = float(timeout)
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace",
        )
        threading.Thread(target=self._read_loop, daemon=True).start()

    # ------------------------------------------------------------------ 通信 / communication
    def _read_loop(self) -> None:
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            self._lines.put(line.rstrip("\n"))
        self._lines.put(None)

    def _write(self, event: dict) -> None:
        if self._proc.poll() is not None:
            raise MortalError("Mortal 进程已退出")
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._proc.stdin.flush()

    def _read_one(self) -> dict | None:
        try:
            line = self._lines.get(timeout=self.timeout)
        except queue.Empty:
            return None
        if line is None:
            return None
        line = line.strip()
        if not line:
            return None
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    # ------------------------------------------------------------------ 调用 / public API
    def predict(self, events: list[dict]) -> dict | None:
        """喂一整局事件流，返回 Mortal 对当前局的预测。

        返回形如::

            {"action": "dahai", "pai": "3m", "prob": 0.42, "raw": {...}}

        Mortal 不可用或超时返回 ``None``。

        Feed one game's event stream and return Mortal's prediction for it.
        """
        try:
            for event in events:
                self._write(event)

            # Mortal 每次决策输出一条；取最后一条有效预测 / Mortal emits one line per decision; keep the last valid prediction
            best: dict | None = None
            for _ in range(6):
                data = self._read_one()
                if data is None:
                    break
                if "meta" in data or data.get("type") == "dahai":
                    best = data
                    if "meta" in data:
                        break

            if best is None:
                return None
            return self._normalize(best)
        except Exception:
            return None

    @staticmethod
    def _normalize(data: dict) -> dict:
        """把 Mortal 的输出整理成统一结构，兼容几种常见格式。

        Normalize Mortal's output into one shape, tolerating several common formats.
        """
        meta = data.get("meta") or {}
        pai = data.get("pai") or meta.get("pai") or ""
        prob = None
        for key in ("prob", "probability", "q_value", "score"):
            if key in meta:
                prob = meta[key]
                break
        return {
            "action": data.get("type") or "dahai",
            "pai": pai,
            "prob": prob,
            "raw": data,
        }

    def close(self) -> None:
        """结束 Mortal 进程。

        Stop the Mortal process.
        """
        try:
            if self._proc.poll() is None:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.wait(timeout=5)
        except Exception:
            self._proc.kill()

    def __enter__(self) -> "MortalClient":
        """支持 with 语句，退出时结束 Mortal 进程。

        Support the with statement; the process is stopped on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束时关闭 Mortal。

        Close Mortal when the with block ends.
        """
        self.close()


def available(command: str | Path) -> bool:
    """快速检查 Mortal 是否可用（不启动进程）。

    Quick check whether Mortal is available (does not start the process).

    Quick check whether Mortal is available (does not start the process).
    """
    text = str(command)
    if Path(text).exists():
        return True
    first = shlex.split(text, posix=False)[0] if text else ""
    return bool(first and shutil.which(first))
