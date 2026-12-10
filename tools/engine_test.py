"""验证 KataGo(GTP) 与 Mortal(mjai) 的协议层。

用一个假引擎脚本模拟真实进程，确认「发命令 → 收响应 → 解析」这条链路是通的。
不需要真的装 KataGo 或 Mortal。
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.engines import GtpEngine, gtp_to_rc, rc_to_gtp  # noqa: E402
from gameread.skill.mortal import MortalClient  # noqa: E402

FAKE_KATAGO = r'''import sys
for line in sys.stdin:
    cmd = line.strip()
    if cmd == "quit":
        break
    if cmd.startswith("genmove"):
        print("= Q16")
    elif cmd.startswith("kata-analyze"):
        print("info move Q16 visits 200 winrate 0.55 scoreMean 1.2")
        print("=")
    else:
        # 任何其它命令（boardsize/komi/clear_board/play/kata-set-param）都回空成功
        print("=")
    sys.stdout.flush()
'''

FAKE_MORTAL = r'''import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except Exception:
        continue
    if ev.get("type") == "end_kyoku":
        print(json.dumps({"type": "dahai", "pai": "3m", "meta": {"prob": 0.42}}))
        sys.stdout.flush()
'''


def main() -> int:
    results = []
    tmp = Path(tempfile.mkdtemp())

    # ---- GTP 坐标换算 / GTP coordinate conversion
    ok0 = gtp_to_rc("Q16", 19) == (3, 15) and rc_to_gtp(3, 15, 19) == "Q16"
    print(f"[{'PASS' if ok0 else 'FAIL'}] GTP 坐标互转 Q16 <-> (3, 15)")
    results.append(ok0)

    # ---- KataGo 协议 / KataGo protocol
    kg = tmp / "fake_katago.py"
    kg.write_text(FAKE_KATAGO, encoding="utf-8")
    try:
        # 假引擎是 python 脚本：把脚本路径作为额外参数传进去
        # the fake engine is a python script: pass its path as an extra argument
        with GtpEngine(
            sys.executable, size=19, subcommand=None, extra_args=[str(kg)], timeout=10
        ) as engine:
            engine.clear()
            engine.play("B", 3, 15)
            move = engine.genmove("W")
            info = engine.winrate("B")
        ok1 = move == (3, 15)
        ok2 = info.get("winrate") == 0.55 and info.get("move") == (3, 15)
        print(f"[{'PASS' if ok1 else 'FAIL'}] genmove 返回坐标: {move}")
        print(f"[{'PASS' if ok2 else 'FAIL'}] kata-analyze 胜率: {info.get('winrate')}")
        results += [ok1, ok2]
    except Exception as exc:
        print(f"[FAIL] KataGo 协议: {type(exc).__name__}: {exc}")
        results += [False, False]

    # ---- Mortal 协议 / Mortal protocol
    mm = tmp / "fake_mortal.py"
    mm.write_text(FAKE_MORTAL, encoding="utf-8")
    try:
        events = [
            {"type": "start_game"},
            {"type": "start_kyoku"},
            {"type": "end_kyoku"},
        ]
        with MortalClient(f"{sys.executable} {mm}", timeout=10) as client:
            result = client.predict(events)
        ok3 = result is not None and result.get("pai") == "3m" and result.get("prob") == 0.42
        print(f"[{'PASS' if ok3 else 'FAIL'}] Mortal 预测: {result}")
        results.append(ok3)
    except Exception as exc:
        print(f"[FAIL] Mortal 协议: {type(exc).__name__}: {exc}")
        results.append(False)

    # ---- 远程 GTP（模拟 Docker 里的 KataGo） / remote GTP (simulating KataGo inside Docker)
    import socket
    import threading

    def serve(port: int) -> None:
        server = socket.socket()
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", port))
        server.listen(1)
        conn, _ = server.accept()
        buf = b""
        while True:
            data = conn.recv(1024)
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                cmd = line.decode("utf-8", "replace").strip()
                if cmd == "quit":
                    conn.close()
                    return
                conn.sendall(b"= Q16\r\n" if cmd.startswith("genmove") else b"= \r\n")

    port = 18765
    threading.Thread(target=serve, args=(port,), daemon=True).start()
    time.sleep(0.3)
    try:
        with GtpEngine(remote=("127.0.0.1", port), size=19, timeout=10) as engine:
            engine.clear()
            remote_move = engine.genmove("B")
        ok4 = remote_move == (3, 15)
        print(f"[{'PASS' if ok4 else 'FAIL'}] 远程 GTP（Docker 模式）: {remote_move}")
        results.append(ok4)
    except Exception as exc:
        print(f"[FAIL] 远程 GTP: {type(exc).__name__}: {exc}")
        results.append(False)

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
