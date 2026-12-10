"""UCI 引擎接口（象棋 Pikafish / 国际象棋 Stockfish）。

只用来「找局面的最佳着法并给分」，不做任何自动操作。引擎是可选的：
找不到可执行文件就返回 None，解说层会自动降级成纯规则描述。

用法::

    eng = UciEngine(r"D:\\engine\\pikafish.exe")
    print(eng.evaluate("r1bakabnr/9/... w - - 0 1", depth=12))
    eng.close()

UCI engine interface (Pikafish for xiangqi, Stockfish for chess).

Only used to find the best move and score a position; nothing is automated.
The engine is optional: when no executable is found it returns None and the
commentary layer falls back to rule-based text.
"""

from __future__ import annotations

import logging
import queue
import shutil
import subprocess
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)


class UciEngineError(RuntimeError):
    """引擎启动失败、超时、或进程意外退出。

    Engine failed to start, timed out, or exited unexpectedly.
    """


def _resolve_engine(path: str | Path) -> str:
    """把配置里的引擎路径解析成可执行的绝对路径。

    接受两类写法：

    1. PATH 里的命令名（``pikafish``、``stockfish``）——走 ``shutil.which``；
    2. 显式的文件路径，绝对或相对当前目录都行。

    解析结果会写进 INFO 日志：怀疑「跑错引擎了」时，``-v`` 一眼能看见到底
    执行了哪个二进制。这里刻意**不限制**必须在项目目录内——用自己装在别处的
    Stockfish 是正常用法；自动发现（probe）那条路径才需要收紧。

    Resolve the configured engine path into an executable absolute path.

    Two forms are accepted:

    1. a command name on PATH (``pikafish``, ``stockfish``), via ``shutil.which``;
    2. an explicit file path, absolute or relative to the current directory.

    The result goes to the INFO log: when you suspect the wrong engine ran, ``-v``
    shows exactly which binary was started. Deliberately not limited to the project
    directory - using a Stockfish installed elsewhere is normal usage; only the
    auto-probe path needs to be tight.
    """
    text = str(path)
    resolved = shutil.which(text)
    if resolved is None:
        candidate = Path(text)
        if not candidate.is_file():
            raise UciEngineError(f"找不到引擎可执行文件: {path}")
        resolved = str(candidate.resolve())
    logger.info("启动引擎: %s", resolved)
    return resolved


class UciEngine:
    """UCI 引擎的轻量封装（Pikafish / Stockfish 都能用）。

    后台线程持续读 stdout，主线程按 token 等待（``uciok`` / ``readyok`` /
    ``bestmove``），这样既能设超时又不会死锁。

    Thin UCI engine wrapper (works with Pikafish and Stockfish).

    A background thread keeps reading stdout while the main thread waits on tokens
    (``uciok`` / ``readyok`` / ``bestmove``), so timeouts work without deadlock.
    """
    def __init__(self, path: str | Path, options: dict | None = None, timeout: float = 15.0):
        """启动引擎进程并完成 UCI 握手；握手失败会杀掉进程再抛错。

        Start the engine process and complete the UCI handshake; kill the process and
        re-raise on failure.
        """
        resolved = _resolve_engine(path)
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

        try:
            self._send("uci")
            self._wait_for("uciok", self.timeout)
            for key, value in (options or {}).items():
                self._send(f"setoption name {key} value {value}")
            self._send("isready")
            self._wait_for("readyok", self.timeout)
        except BaseException:
            # 启动握手失败时进程必须杀掉，否则每失败一次就漏一个引擎进程
            # kill the process when the handshake fails, or each failure leaks an engine
            self._kill_quietly()
            raise

    # ------------------------------------------------------------------ 内部 / Internal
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

    # ------------------------------------------------------------------ 对外 / Public
    def evaluate(self, fen: str, depth: int = 12, movetime_ms: int | None = None) -> dict | None:
        """让引擎分析局面，返回评分、最佳着法和主要变例；FEN 不合法时返回 None。

        Analyze the position and return score, best move and principal variation; None
        on an invalid FEN.
        """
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
        """结束引擎进程。可重复调用。

        Stop the engine process; safe to call repeatedly.
        """
        try:
            if self._proc.poll() is None:
                self._send("quit")
                try:
                    self._proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
        except Exception as exc:
            logger.debug("结束引擎进程失败，可能已经退出: %s", exc)

    def _kill_quietly(self) -> None:
        """无条件杀掉子进程，用于构造失败后的收尾。

        Kill the child process unconditionally; used to clean up after a failed
        construction.
        """
        try:
            if self._proc.poll() is None:
                self._proc.kill()
                self._proc.wait(timeout=3)
        except Exception as exc:
            logger.debug("等待引擎进程退出超时，放弃等待: %s", exc)

    def __enter__(self) -> "UciEngine":
        """支持 with 语句，退出时自动关闭。

        Support the with statement; close on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束时关闭引擎。

        Close the engine when the with block ends.
        """
        self.close()


def format_score(result: dict | None, perspective: str = "红方") -> str:
    """把引擎分数翻译成人话。

    Turn the engine score into plain words.
    """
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


# ---------------------------------------------------------------- KataGo (GTP)
GTP_COLUMNS = "ABCDEFGHJKLMNOPQRST"  # GTP 协议跳过字母 I / GTP skips the letter I


def gtp_to_rc(coord: str, size: int) -> tuple[int, int] | None:
    """GTP 坐标 ``Q16`` -> 棋盘 ``(row, col)``（行 0 在上）。

    GTP coord ``Q16`` -> board ``(row, col)`` (row 0 at the top).
    """
    coord = coord.strip().upper()
    if not coord or coord in ("PASS", "RESIGN"):
        return None
    col = GTP_COLUMNS.find(coord[0])
    if col < 0 or col >= size:
        return None
    try:
        number = int(coord[1:])
    except ValueError:
        return None
    if not 1 <= number <= size:
        return None
    return size - number, col


def rc_to_gtp(row: int, col: int, size: int) -> str:
    """棋盘 ``(row, col)`` -> GTP 坐标。

    Board ``(row, col)`` -> GTP coord.
    """
    if not (0 <= row < size and 0 <= col < size):
        return "pass"
    return f"{GTP_COLUMNS[col]}{size - row}"


class GtpEngine:
    """GTP 引擎（KataGo / GNU Go）。

    KataGo 启动参数一般是::

        katago gtp -model kata1-b18c384nbt.bin.gz -config gtp.cfg

    也支持连**远程**引擎（比如跑在 Docker 里的 KataGo）::

        GtpEngine(remote=("127.0.0.1", 12345))

    GTP engine (KataGo / GNU Go).

    Start it with the usual ``katago gtp`` command line plus a model and config, or
    connect to a remote engine such as KataGo in Docker over TCP.
    """

    def __init__(
        self,
        path: str | Path | None = None,
        model: str | Path | None = None,
        config: str | Path | None = None,
        size: int = 19,
        komi: float = 6.5,
        timeout: float = 60.0,
        subcommand: str | None = "gtp",
        extra_args: list[str] | None = None,
        remote: tuple[str, int] | None = None,
    ):
        """连本地进程或远程 TCP；握手失败会收尾，不留下孤儿进程。

        Connect to a local process or a remote TCP port; clean up on handshake failure
        so no orphan process is left behind.
        """
        self.size = int(size)
        self.timeout = float(timeout)
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._sock = None
        self._proc = None

        if remote is not None:
            # 连远程：容器里跑 socat/gtp 服务，这里走 TCP
            # remote: a socat/gtp service in a container, reached over TCP
            import socket

            host, port = remote
            self._sock = socket.create_connection((host, int(port)), timeout=self.timeout)
            threading.Thread(target=self._read_socket_loop, daemon=True).start()
            self.path = f"tcp://{host}:{port}"
        else:
            if path is None:
                raise UciEngineError("必须给 path 或 remote")
            resolved = _resolve_engine(path)

            cmd = [resolved]
            if subcommand:
                cmd.append(subcommand)
            if extra_args:
                cmd += list(extra_args)
            if model:
                cmd += ["-model", str(model)]
            if config:
                cmd += ["-config", str(config)]

            self.path = resolved
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
            )
            threading.Thread(target=self._read_loop, daemon=True).start()

        try:
            self.boardsize(self.size)
            self.komi(komi)
        except BaseException:
            # 握手失败要收尾：杀进程 / 关 socket，否则每次失败漏一个引擎
            # Clean up after a failed handshake, or each failure leaks an engine.
            self._kill_quietly()
            raise

    def _kill_quietly(self) -> None:
        """构造失败后的收尾：进程杀掉、socket 关掉，不抛异常。

        Cleanup after a failed construction: kill the process, close the socket, never
        raise.
        """
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception as exc:
                logger.debug("关闭引擎 socket 失败: %s", exc)
            self._sock = None
        try:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.kill()
                self._proc.wait(timeout=3)
        except Exception as exc:
            logger.debug("等待引擎进程退出超时，放弃等待: %s", exc)

    def _read_loop(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:
            self._lines.put(line.rstrip("\n"))
        self._lines.put(None)

    def _read_socket_loop(self) -> None:
        """从 TCP 连接按行读，塞进同一个队列。

        Read the TCP connection line by line into the same queue.
        """
        try:
            assert self._sock is not None
            buffer = b""
            while True:
                chunk = self._sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    self._lines.put(line.decode("utf-8", "replace").rstrip("\r"))
        except Exception as exc:
            logger.debug("读引擎输出失败，线程退出: %s", exc)
        self._lines.put(None)

    # ------------------------------------------------------------------ 通信 / Communication
    def _command(self, text: str) -> str:
        if self._sock is not None:
            try:
                self._sock.sendall((text + "\r\n").encode("utf-8"))
            except OSError as exc:
                raise UciEngineError(f"发送失败: {exc}") from exc
        else:
            if self._proc is None or self._proc.poll() is not None:
                raise UciEngineError("KataGo 进程已退出")
            assert self._proc.stdin
            self._proc.stdin.write(text + "\n")
            self._proc.stdin.flush()

        lines: list[str] = []
        deadline = time.time() + self.timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise UciEngineError(f"等待 {text!r} 响应超时")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                raise UciEngineError(f"等待 {text!r} 响应超时") from None
            if line is None:
                raise UciEngineError("KataGo 连接已断开")
            if line.startswith("?") or line.startswith("="):
                first = line[1:].strip()
                if first:
                    lines.append(first)
                if line.startswith("?"):
                    raise UciEngineError(f"KataGo 报错: {first}")
                break
            lines.append(line)
        return "\n".join(lines)

    # ------------------------------------------------------------------ 命令 / Commands
    def boardsize(self, size: int) -> None:
        """设置棋盘大小（GTP ``boardsize``）。

        Set the board size (GTP ``boardsize``).
        """
        self._command(f"boardsize {size}")

    def komi(self, value: float) -> None:
        """设置贴目（GTP ``komi``）。

        Set komi (GTP ``komi``).
        """
        self._command(f"komi {value}")

    def clear(self) -> None:
        """清空棋盘（GTP ``clear_board``）。

        Clear the board (GTP ``clear_board``).
        """
        self._command("clear_board")

    def play(self, color: str, row: int, col: int) -> None:
        """按棋盘坐标落子。

        Play a stone by board coordinates.
        """
        coord = rc_to_gtp(row, col, self.size)
        self._command(f"play {'B' if color.upper().startswith('B') else 'W'} {coord}")

    def genmove(self, color: str) -> tuple[int, int] | None:
        """让引擎走一步，返回棋盘坐标。

        Ask the engine for a move and return board coordinates.
        """
        reply = self._command(f"genmove {'B' if color.upper().startswith('B') else 'W'}")
        return gtp_to_rc(reply.strip(), self.size)

    def winrate(self, color: str, visits: int = 200) -> dict:
        """让引擎分析当前局面，返回胜率与推荐点。

        KataGo 的 ``kata-analyze`` 会持续输出，这里只取第一行报告。

        Analyze the current position and return the win rate plus a suggested point.

        KataGo keeps streaming ``kata-analyze`` output; only the first report line is
        used.
        """
        self._command(f"kata-set-param maxVisits {int(visits)}")
        reply = self._command("kata-analyze interval 1000")
        best = None
        rate = None
        for line in reply.splitlines():
            if not line.startswith("info"):
                continue
            parts = line.split()
            for i, token in enumerate(parts):
                if token == "winrate" and i + 1 < len(parts):
                    rate = float(parts[i + 1])
                elif token == "move" and i + 1 < len(parts) and best is None:
                    best = parts[i + 1]
            break
        return {
            "winrate": rate,
            "move": gtp_to_rc(best, self.size) if best else None,
            "move_gtp": best,
        }

    def close(self) -> None:
        """关闭连接或结束引擎进程。可重复调用。

        Close the connection or stop the engine process; safe to call repeatedly.
        """
        if self._sock is not None:
            try:
                self._sock.sendall(b"quit\r\n")
                self._sock.close()
            except Exception as exc:
                logger.debug("关闭远程引擎 socket 失败: %s", exc)
            self._sock = None
            return
        try:
            if self._proc is not None and self._proc.poll() is None:
                self._command("quit")
                self._proc.wait(timeout=5)
        except Exception:
            if self._proc is not None:
                self._proc.kill()

    def __enter__(self) -> "GtpEngine":
        """支持 with 语句，退出时自动关闭。

        Support the with statement; close on exit.
        """
        return self

    def __exit__(self, *exc) -> None:
        """with 块结束时关闭引擎。

        Close the engine when the with block ends.
        """
        self.close()
