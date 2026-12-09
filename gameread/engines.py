"""UCI 引擎接口（象棋 Pikafish / 国际象棋 Stockfish）。

只用来「找局面的最佳着法并给分」，不做任何自动操作。引擎是可选的：
找不到可执行文件就返回 None，解说层会自动降级成纯规则描述。

用法::

    eng = UciEngine(r"D:\\engine\\pikafish.exe")
    print(eng.evaluate("r1bakabnr/9/... w - - 0 1", depth=12))
    eng.close()
"""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import time
from pathlib import Path


class UciEngineError(RuntimeError):
    """引擎启动失败、超时、或进程意外退出。"""


class UciEngine:
    """UCI 引擎的轻量封装（Pikafish / Stockfish 都能用）。

    后台线程持续读 stdout，主线程按 token 等待（``uciok`` / ``readyok`` /
    ``bestmove``），这样既能设超时又不会死锁。
    """
    def __init__(self, path: str | Path, options: dict | None = None, timeout: float = 15.0):
        resolved = shutil.which(str(path)) or (str(path) if Path(path).exists() else None)
        if not resolved:
            raise UciEngineError(f"找不到引擎可执行文件: {path}")
        self.path = resolved
        self.timeout = float(timeout)
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._proc = subprocess.Popen(
            [resolved],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace",
        )
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

        self._send("uci")
        self._wait_for("uciok", self.timeout)
        for key, value in (options or {}).items():
            self._send(f"setoption name {key} value {value}")
        self._send("isready")
        self._wait_for("readyok", self.timeout)

    # ------------------------------------------------------------------ 内部
    def _read_loop(self) -> None:
        if self._proc.stdout is None:
            return
        for line in self._proc.stdout:
            self._queue.put(line.strip())
        self._queue.put(None)

    def _send(self, command: str) -> None:
        if self._proc.stdin is None:
            raise UciEngineError("引擎进程已退出")
        self._proc.stdin.write(command + "\n")
        self._proc.stdin.flush()

    def _wait_for(self, token: str, timeout: float) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                line = self._queue.get(timeout=0.05)
            except queue.Empty:
                continue
            if line is None:
                raise UciEngineError("引擎进程意外退出")
            if line.startswith(token) or token in line:
                return line
        raise UciEngineError(f"等待 {token!r} 超时")

    # ------------------------------------------------------------------ 对外
    def evaluate(self, fen: str, depth: int = 12, movetime_ms: int | None = None) -> dict | None:
        """让引擎分析局面，返回评分、最佳着法和主要变例；FEN 不合法时返回 None。"""
        if not fen or fen.count("/") < 7:
            return None
        self._send("ucinewgame")
        self._send("isready")
        self._wait_for("readyok", self.timeout)
        self._send(f"position fen {fen}")
        self._send(f"go movetime {movetime_ms}" if movetime_ms else f"go depth {int(depth)}")

        bestmove = None
        score = None
        mate = None
        pv: list[str] = []
        deadline = time.time() + self.timeout + 5.0
        while time.time() < deadline:
            try:
                line = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                break
            if line.startswith("info") and " pv " in line:
                parts = line.split()
                if "score" in parts:
                    idx = parts.index("score")
                    if idx + 2 < len(parts):
                        kind, value = parts[idx + 1], parts[idx + 2]
                        try:
                            if kind == "cp":
                                score = int(value)
                            elif kind == "mate":
                                mate = int(value)
                        except ValueError:
                            pass
                if "pv" in parts:
                    pv = parts[parts.index("pv") + 1 :][:8]
            elif line.startswith("bestmove"):
                parts = line.split()
                bestmove = parts[1] if len(parts) > 1 else None
                break
        if bestmove is None:
            return None
        return {
            "bestmove": bestmove,
            "score_cp": score,
            "mate": mate,
            "pv": pv,
            "depth": depth,
            "engine": Path(self.path).name,
        }

    def close(self) -> None:
        try:
            if self._proc.poll() is None:
                self._send("quit")
                try:
                    self._proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
        except Exception:
            pass

    def __enter__(self) -> "UciEngine":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def format_score(result: dict | None, perspective: str = "红方") -> str:
    """把引擎分数翻译成人话。"""
    if not result:
        return "（无引擎评估）"
    if result.get("mate") is not None:
        n = result["mate"]
        if n > 0:
            return f"{perspective}有杀棋，{n} 步内可以将死"
        return f"{perspective}被将死，{abs(n)} 步内结束"
    cp = result.get("score_cp")
    if cp is None:
        return "（无分数）"
    pawns = cp / 100.0
    side = "占优" if pawns > 0.5 else "略优" if pawns > 0.15 else "均势" if pawns > -0.15 else "略亏" if pawns > -0.5 else "劣势"
    return f"{perspective}{side}（{pawns:+.2f}）"
