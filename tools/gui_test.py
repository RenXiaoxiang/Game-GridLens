"""界面层回归：线程安全、退出清理、标定分流。

不需要真的开游戏，也不弹窗口：Tk 在无头环境里能建 root（withdraw 隐藏），
直接把关键的几条路径跑一遍。

覆盖：
1. ``_post`` 把回调排到主线程（跨线程更新控件的唯一正确方式）
2. ``_finish_busy`` 能恢复按钮状态
3. 异步分析的完整链路：``_start_analysis`` → 工作线程 → 主线程 ``_finish_analysis``
4. ``_finish_analysis`` 在主线程更新控件不炸，且会解除 busy
5. 区域类游戏标定走 ``pick_area`` 而不是 ``pick_quad``
6. ``on_close`` 会关掉缓存的 KataGo 引擎
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


def _pump(root, seconds: float = 2.0) -> None:
    """跑 Tk 事件循环若干秒，让 after 回调有机会执行。

    Pump the Tk event loop for a few seconds so scheduled callbacks can run.
    """
    deadline = time.time() + seconds
    while time.time() < deadline:
        root.update()
        time.sleep(0.01)


def main() -> int:
    import tkinter as tk

    from gameread import gui_analysis
    from gameread.gui import AREA_KEYS, GameReaderApp
    from gameread.schema import GameState

    try:
        root = tk.Tk()
        root.withdraw()
    except Exception as exc:
        print(f"[SKIP] 无图形环境，跳过界面测试：{exc}")
        return 0

    try:
        app = GameReaderApp(root)

        # ---- 0. 两个文本框必须只读 / both text boxes must be read-only
        # 以前创建时没设 state，默认是 normal，所以首次识别之前用户能往里打字，
        # 渲染中途抛异常时也会停在可编辑状态。
        # The widgets used to default to "normal", so you could type into them before
        # the first recognition and they stayed editable if rendering threw.
        check(
            "文本框: 启动时局面框就是只读（修复前可编辑）",
            str(app.state_text.cget("state")) == "disabled",
            str(app.state_text.cget("state")),
        )
        check(
            "文本框: 启动时建议框就是只读",
            str(app.analysis_text.cget("state")) == "disabled",
            str(app.analysis_text.cget("state")),
        )

        probe = GameState(game="gomoku", board=[["."] * 15 for _ in range(15)])
        probe.extra["black_stones"] = 0
        probe.extra["white_stones"] = 0
        app._report(probe, "test", 1.0, 2.0, {"metrics": ["m"], "plans": []})
        check(
            "文本框: 渲染后仍只读",
            str(app.state_text.cget("state")) == "disabled"
            and str(app.analysis_text.cget("state")) == "disabled",
        )

        def _boom(*_a, **_k):
            """故意抛异常，验证 finally 会把文本框恢复只读。

            Raise on purpose to prove the finally block restores read-only.
            """
            raise RuntimeError("渲染炸了")

        original_render = app._render_state
        app._render_state = _boom
        try:
            app._report(probe, "test", 1.0, 2.0, None)
        except RuntimeError:
            pass
        finally:
            app._render_state = original_render
        check(
            "文本框: 渲染抛异常后仍恢复成只读",
            str(app.state_text.cget("state")) == "disabled"
            and str(app.analysis_text.cget("state")) == "disabled",
        )

        # ---- 1. _post 能跨线程把回调排到主线程 / _post can queue a callback onto the main thread from another thread
        marker: list[str] = []
        import threading

        t = threading.Thread(target=lambda: app._post(lambda: marker.append("ran")))
        t.start()
        t.join()
        _pump(root, 1.0)
        check("_post: 后台线程排的回调被执行", marker == ["ran"], str(marker))

        # ---- 2. busy 状态的置位/解除 / setting and clearing the busy flag
        app._busy = True
        app.btn_recognize.configure(state="disabled")
        app._finish_busy()
        check(
            "_finish_busy: 恢复按钮且清除 busy",
            app._busy is False and str(app.btn_recognize["state"]) == "normal",
            f"busy={app._busy} state={app.btn_recognize['state']}",
        )

        # ---- 3/4. 异步分析链路 / the async analysis pipeline
        state = GameState(game="gomoku", board=[["B", ".", "."], [".", "W", "."]])
        state.extra["black_stones"] = 1
        state.extra["white_stones"] = 1
        frame = np.zeros((120, 160, 3), np.uint8)
        app._busy = True
        app.btn_recognize.configure(state="disabled")
        app._render_analysis(state, {"metrics": ["旧内容"], "plans": []})

        done = "识别完成 42ms（截图 10 / 定位 12）"
        app.status.configure(text=done + "，正在分析…")
        app._start_analysis("gomoku", state, frame, None, done)
        _pump(root, 3.0)
        check("异步分析: 跑完会解除 busy", app._busy is False, str(app._busy))
        check(
            "异步分析: 状态栏恢复成「已完工」文案（不留正在分析…）",
            str(app.status.cget("text")) == done,
            str(app.status.cget("text")),
        )
        boxed = app.analysis_text.get("1.0", "end").strip()
        check("异步分析: 结果写进了分析面板", bool(boxed), boxed[:30].replace("\n", " "))

        # 分析抛异常也不能卡在 busy（用非法的 game 触发内部报错路径）
        # an exception during analysis must not leave busy stuck (an invalid game triggers the error path)
        app._busy = True
        app.btn_recognize.configure(state="disabled")
        app._start_analysis("__no_such_game__", state, frame, None, "识别完成")
        _pump(root, 2.0)
        check("异步分析: 出错也会解除 busy", app._busy is False, str(app._busy))

        # ---- 5. 标定分流 / calibration routing
        check(
            "标定: 区域类游戏有自己的区域清单",
            set(AREA_KEYS) == {"mahjong_soul", "hearthstone", "balatro"},
            str(sorted(AREA_KEYS)),
        )
        src = __import__("inspect").getsource(GameReaderApp._calibrate)
        check("标定: 棋盘类仍走 pick_quad", "pick_quad(" in src)
        check("标定: 区域类走 pick_area", "pick_area(" in src)
        check("标定: 有「配置不可信拒绝写回」保护", "_config_trusted" in src)

        # ---- 6. 退出时关闭缓存的引擎 / cached engine is closed on exit
        class FakeEngine:
            closed = False

            def close(self):
                FakeEngine.closed = True

        gui_analysis._GO_ENGINE = FakeEngine()
        app.on_close()
        check("退出: 缓存的 KataGo 被 close()", FakeEngine.closed)
        check("退出: 缓存被清空", gui_analysis._GO_ENGINE is None)
    finally:
        try:
            root.destroy()
        except Exception:
            pass

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
