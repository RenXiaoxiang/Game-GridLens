"""图形界面：选屏幕 → 选棋种 → 选我方 → 点「识别」。

和上一版的区别：
- 不再持续跑，点一次识别一次（单帧）；
- 点识别后**先自动定位棋盘**，再识别棋子，不用事先标定；
- 多一个「我方」下拉框，决定棋盘显示方向和"轮到谁"。

只适配网格类棋盘：五子棋、围棋（只读黑白位置，最快）、中国象棋（还要认字）。
"""

from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from . import adapter as adapter_mod
from .board_detect import detect_board_quad, quad_to_pixels
from .calib import pick_quad
from .capture import Grabber, enable_dpi_awareness
from .config import load_config, save_config
from .gui_analysis import build_analysis
from .screens import Monitor, list_monitors
from .watcher import grab_stable

# 网格棋盘类 + 区域类
GAME_ORDER = ["gomoku", "go", "xiangqi", "chess", "mahjong_soul", "balatro"]
GAME_LABELS = {
    "gomoku": "五子棋",
    "go": "围棋",
    "xiangqi": "中国象棋",
    "chess": "国际象棋",
    "mahjong_soul": "雀魂麻将",
    "balatro": "小丑牌",
}
LABEL_TO_GAME = {v: k for k, v in GAME_LABELS.items()}
# (行, 列) —— 只放网格型棋盘
BOARD_SHAPES = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (8, 8)}
# 检测棋盘线时要数的线数（比格数多 1）
DETECT_SHAPES = {"gomoku": (15, 15), "go": (19, 19), "xiangqi": (10, 9), "chess": (9, 9)}
# 我方执子选项
SIDE_OPTIONS = {
    "gomoku": ["黑棋", "白棋"],
    "go": ["黑棋", "白棋"],
    "xiangqi": ["红方", "黑方"],
    "chess": ["白方", "黑方"],
    "mahjong_soul": ["自家"],
    "balatro": ["单人"],
}
# 选这一方时把棋盘转 180°，让己方在下方
FLIP_SIDE = {"gomoku": "白棋", "go": "白棋", "xiangqi": "黑方", "chess": "黑方"}

_PREVIEW_MAX_W = 700
_PREVIEW_MAX_H = 620

_BOARD_MAPS = {
    "gomoku": {".": "·", "B": "●", "W": "○", "?": "?"},
    "go": {".": "·", "B": "●", "W": "○", "?": "?"},
    "xiangqi": {
        ".": "·",
        "K": "帅", "A": "仕", "B": "相", "N": "马", "R": "车", "C": "炮", "P": "兵",
        "k": "将", "a": "士", "b": "象", "n": "马", "r": "车", "c": "炮", "p": "卒",
        "?": "?",
    },
}


class GameReaderApp:
    """主窗口。

    界面分三块：左上画面预览、右上当前局面、下方分析建议。
    识别是「点一次跑一次」，勾上「自动跟随」后由 :class:`ChangeWatcher`
    检测画面变化自动触发。
    """
    def __init__(self, root: tk.Tk):
        self.root = root
        self._photo: ImageTk.PhotoImage | None = None
        self._last_frame: np.ndarray | None = None
        self._last_state = None
        self._last_quad = None
        self._last_hint = None
        self._last_opening = ""
        self._log: list[str] = []
        self._balatro_baseline: dict | None = None
        self._watcher = None
        self._mahjong_tracker = None
        self._busy = False

        self.monitors: list[Monitor] = []
        self.config: dict = {}
        self._build_ui()
        self._refresh_monitors()
        self._on_game_change()

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        root = self.root
        root.title("Game-GridLens · 观局")
        root.geometry("1180x760")
        root.minsize(960, 620)
        root.configure(background="#14151a")

        style = ttk.Style()
        for theme in ("vista", "clam"):
            try:
                style.theme_use(theme)
                break
            except tk.TclError:
                continue
        root.option_add("*Font", ("Microsoft YaHei UI", 9))

        bar = ttk.Frame(root, padding=(10, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="屏幕").pack(side="left", padx=(0, 4))
        self.monitor_var = tk.StringVar()
        self.monitor_box = ttk.Combobox(
            bar, textvariable=self.monitor_var, state="readonly", width=30
        )
        self.monitor_box.pack(side="left", padx=(0, 12))
        self.monitor_box.bind("<<ComboboxSelected>>", lambda _e: self._on_monitor_change())

        ttk.Label(bar, text="棋种").pack(side="left", padx=(0, 4))
        self.game_var = tk.StringVar(value=GAME_LABELS["gomoku"])
        self.game_box = ttk.Combobox(
            bar,
            textvariable=self.game_var,
            state="readonly",
            width=10,
            values=[GAME_LABELS[g] for g in GAME_ORDER],
        )
        self.game_box.pack(side="left", padx=(0, 12))
        self.game_box.bind("<<ComboboxSelected>>", lambda _e: self._on_game_change())

        ttk.Label(bar, text="我方").pack(side="left", padx=(0, 4))
        self.side_var = tk.StringVar()
        self.side_box = ttk.Combobox(
            bar, textvariable=self.side_var, state="readonly", width=8
        )
        self.side_box.pack(side="left", padx=(0, 10))

        ttk.Label(bar, text="Boss").pack(side="left", padx=(0, 4))
        self.boss_var = tk.StringVar(value="无")
        self.boss_box = ttk.Combobox(
            bar, textvariable=self.boss_var, state="disabled", width=14
        )
        self.boss_box.pack(side="left", padx=(0, 12))

        self.btn_recognize = ttk.Button(bar, text="识别", command=self._on_recognize)
        self.btn_recognize.pack(side="left", padx=3)
        self.btn_calib = ttk.Button(bar, text="手动标定", command=self._calibrate)
        self.btn_calib.pack(side="left", padx=3)
        self.btn_save = ttk.Button(bar, text="保存截图", command=self._save_snapshot)
        self.btn_save.pack(side="left", padx=3)
        self.btn_baseline = ttk.Button(
            bar, text="记录开局", command=self._record_baseline, state="disabled"
        )
        self.btn_baseline.pack(side="left", padx=3)

        self.auto_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            bar, text="自动跟随", variable=self.auto_var, command=self._toggle_auto
        ).pack(side="left", padx=(10, 3))

        body = ttk.Frame(root, padding=(10, 0, 10, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=3)
        body.rowconfigure(1, weight=2)

        # ---- 左上：画面
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 4))
        self.preview = tk.Label(
            left,
            text="选好屏幕和游戏，点「识别」\n棋盘会自动定位；卡牌类走区域识别",
            anchor="center",
            background="#0e0f13",
            foreground="#8a8f99",
            justify="center",
        )
        self.preview.pack(fill="both", expand=True)

        # ---- 右上：当前局面
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 4))
        ttk.Label(right, text="当前局面", padding=(4, 2)).pack(anchor="w")
        self.state_text = tk.Text(
            right,
            wrap="none",
            font=("Consolas", 10),
            background="#0e0f13",
            foreground="#d5d8de",
            insertbackground="#d5d8de",
            relief="flat",
            padx=8,
            pady=6,
        )
        self.state_text.pack(fill="both", expand=True)
        self.state_text.tag_configure("warn", foreground="#ffb454")
        self.state_text.tag_configure("good", foreground="#5ad67d")
        self.state_text.tag_configure("dim", foreground="#7b818c")

        # ---- 下方：分析建议
        bottom = ttk.Frame(body)
        bottom.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(4, 8))
        ttk.Label(bottom, text="分析建议", padding=(4, 2)).pack(anchor="w")
        self.analysis_text = tk.Text(
            bottom,
            wrap="word",
            font=("Microsoft YaHei UI", 10),
            background="#11141b",
            foreground="#d5d8de",
            insertbackground="#d5d8de",
            relief="flat",
            padx=10,
            pady=6,
        )
        self.analysis_text.pack(fill="both", expand=True)
        self.analysis_text.tag_configure("title", foreground="#ffd75e",
                                         font=("Microsoft YaHei UI", 11, "bold"))
        self.analysis_text.tag_configure("rank", foreground="#6ea8fe")
        self.analysis_text.tag_configure("detail", foreground="#9aa1ac")
        self.analysis_text.tag_configure("star", foreground="#ffd75e")
        self.analysis_text.tag_configure("metric", foreground="#8fd3ff")

        self.status = ttk.Label(root, text="就绪", anchor="w", padding=(12, 5))
        self.status.pack(fill="x")

    # ------------------------------------------------------------------ 屏幕
    def _refresh_monitors(self) -> None:
        self.monitors = list_monitors()
        labels = [m.label() for m in self.monitors]
        self.monitor_box.configure(values=labels)
        if labels:
            primary = next((i for i, m in enumerate(self.monitors) if m.primary), 0)
            self.monitor_box.current(primary)
            self._on_monitor_change()

    def current_monitor(self) -> Monitor | None:
        """当前下拉框选中的屏幕；没有可用屏幕时返回 None。"""
        idx = self.monitor_box.current()
        return self.monitors[idx] if 0 <= idx < len(self.monitors) else None

    def _on_monitor_change(self) -> None:
        if getattr(self, "auto_var", None) is not None and self.auto_var.get():
            self.auto_var.set(False)
            self._stop_auto()
            self._append("切换了屏幕，自动跟随已关闭，需要重新勾选")
        monitor = self.current_monitor()
        if monitor:
            self.status.configure(
                text=f"屏幕 {monitor.device}  {monitor.width}×{monitor.height}"
            )

    # ------------------------------------------------------------------ 棋种
    def current_game(self) -> str:
        return LABEL_TO_GAME.get(self.game_var.get(), "gomoku")

    def _on_game_change(self) -> None:
        game = self.current_game()
        options = SIDE_OPTIONS[game]
        self.side_box.configure(values=options)
        self.side_var.set(options[0])

        if game == "balatro":
            from .skill.balatro import bosses

            labels = ["无"] + [b["cn"] for b in bosses()]
            self.boss_box.configure(values=labels, state="readonly")
            self.boss_var.set("无")
            self.btn_baseline.configure(state="normal")
        else:
            self.boss_box.configure(values=["无"], state="disabled")
            self.boss_var.set("无")
            self.btn_baseline.configure(state="disabled")

        try:
            self.config = load_config(game)
        except Exception:
            self.config = {}
        self._append(f"已切到 {GAME_LABELS[game]}（{self._mode_text(game)}）")

        # 换游戏时重置麻将追踪，避免把上一局的牌河带过来
        if game == "mahjong_soul":
            from .skill.mahjong_tracker import MahjongTracker

            self._mahjong_tracker = MahjongTracker()
        else:
            self._mahjong_tracker = None

    @staticmethod
    def _mode_text(game: str) -> str:
        if game in BOARD_SHAPES:
            return f"棋盘 {BOARD_SHAPES[game][0]}×{BOARD_SHAPES[game][1]}，自动定位"
        return "区域识别，需先标定 areas"

    def is_flipped(self) -> bool:
        return FLIP_SIDE.get(self.current_game()) == self.side_var.get()

    # ------------------------------------------------------------------ 识别
    def _toggle_auto(self) -> None:
        if not self.auto_var.get():
            self._stop_auto()
            self._append("自动跟随已关闭")
            return

        monitor = self.current_monitor()
        if monitor is None:
            self.auto_var.set(False)
            return
        try:
            from .watcher import ChangeWatcher

            self._watcher = ChangeWatcher(monitor.rect)
        except Exception as exc:
            self.auto_var.set(False)
            messagebox.showerror("自动跟随", f"初始化失败：{exc}")
            return

        self._append("自动跟随已开启：画面有变化并稳定后会自动识别")
        self.root.after(150, self._auto_tick)

    def _auto_tick(self) -> None:
        if not self.auto_var.get() or self._watcher is None:
            return
        try:
            if self._watcher.poll() and not self._busy:
                self._on_recognize()
        except Exception:
            pass
        if self.auto_var.get():
            self.root.after(120, self._auto_tick)

    def _stop_auto(self) -> None:
        if self._watcher is not None:
            try:
                self._watcher.close()
            except Exception:
                pass
            self._watcher = None

    def _on_recognize(self) -> None:
        if self._busy:
            return
        monitor = self.current_monitor()
        if monitor is None:
            messagebox.showwarning("提示", "请先选择一个屏幕")
            return
        self._busy = True
        self.btn_recognize.configure(state="disabled")
        self.status.configure(text="识别中……")
        self.root.update_idletasks()
        try:
            self._recognize(monitor)
        except Exception as exc:
            messagebox.showerror("识别失败", str(exc))
            self._append(f"识别失败：{exc}")
        finally:
            self._busy = False
            self.btn_recognize.configure(state="normal")

    def _recognize(self, monitor: Monitor) -> None:
        t0 = time.time()
        with Grabber(backend="auto", region=monitor.rect) as grabber:
            # 变动后连抓几张，取「完全不动」的那张，避免抓到动画中间
            frame, _shots = grab_stable(grabber)
            if frame is None:
                frame = grabber.grab()
        t1 = time.time()

        game = self.current_game()
        detect_ms = 0.0
        quad = None
        source = "区域配置"

        if game in BOARD_SHAPES:
            det_rows, det_cols = DETECT_SHAPES.get(game, BOARD_SHAPES[game])
            quad = detect_board_quad(frame, det_rows, det_cols)
            detect_ms = (time.time() - t1) * 1000.0
            source = "自动定位"
            if quad is None:
                quad = self.config.get("quad")
                source = "手动标定"
            if quad is None:
                self.status.configure(text="没找到棋盘")
                self._append(
                    "\n✗ 没能自动找到棋盘，也没有手动标定。\n"
                    "  办法：点「手动标定」，在那张截图上点四个角。"
                )
                return
        else:
            if not self.config.get("areas"):
                self.status.configure(text="缺少区域配置")
                self._append(
                    "\n✗ 这个游戏需要区域配置（configs/<游戏>.json 里的 areas）。\n"
                    "  办法：点「手动标定」逐个框选。"
                )
                return

        cfg = dict(self.config)
        if quad is not None:
            cfg["quad"] = quad
        adapter = adapter_mod.create(game, cfg)
        state = adapter.read(frame)
        total_ms = (time.time() - t0) * 1000.0

        result = build_analysis(
            game, state, self.side_var.get(), self.boss_var.get(), self._balatro_baseline
        )
        hint = result["hint"]
        opening_text = result["opening_text"]
        analysis = result

        self._last_frame = frame
        self._last_state = state
        self._last_quad = quad
        self._last_hint = hint
        self._last_opening = opening_text

        # 麻将：把这次识别喂给追踪器，累计出牌/副露事件
        if game == "mahjong_soul" and state.ok and self._mahjong_tracker is not None:
            try:
                events = self._mahjong_tracker.update(
                    [c for c in (state.extra.get("hand") or []) if c != "?"],
                    state.extra.get("rivers") or {},
                    {"self": state.extra.get("melds") or []},
                )
                for event in events:
                    self._append(f"· {event['text']}")
            except Exception:
                pass
        self._show_result(frame, state, quad, analysis)

        if not state.ok:
            self.status.configure(text=f"识别不完整（{total_ms:.0f}ms）：{'; '.join(state.errors[:2])}")
        else:
            self.status.configure(
                text=f"识别完成 {total_ms:.0f}ms（截图 {(t1-t0)*1000:.0f} / 定位 {detect_ms:.0f}）"
            )
        self._report(state, source, detect_ms, total_ms, analysis)

    def _report(self, state, source: str, detect_ms: float, total_ms: float, analysis=None) -> None:
        self._render_state(state, source, detect_ms, total_ms)
        self._render_analysis(state, analysis or [])

    def _render_state(self, state, source: str, detect_ms: float, total_ms: float) -> None:
        game = state.game
        side = self.side_var.get()
        extra = state.extra or {}
        box = self.state_text
        box.configure(state="normal")
        box.delete("1.0", "end")

        box.insert("end", f"{GAME_LABELS[game]} · {side}\n", "good")
        box.insert(
            "end",
            f"{source}  {detect_ms:.0f}ms · 总计 {total_ms:.0f}ms\n\n",
            "dim",
        )

        if game in ("gomoku", "go"):
            black = extra.get("black_stones", 0)
            white = extra.get("white_stones", 0)
            box.insert("end", f"黑 {black} 子 / 白 {white} 子\n")
            if game == "gomoku" and extra.get("winner"):
                box.insert("end", f"★ {extra['win_reason']}\n", "star")
            turn = "黑棋" if (black + white) % 2 == 0 else "白棋"
            box.insert("end", f"该{turn}走{'（你）' if turn == side else '（对手）'}\n\n")
        elif game in ("xiangqi", "chess"):
            box.insert("end", f"棋子 {extra.get('piece_count', 0)} 个\n")
            if extra.get("uncertain_cells"):
                box.insert("end", f"⚠ {extra['uncertain_cells']} 格没认出\n", "warn")
            if game == "xiangqi" and getattr(self, "_last_opening", ""):
                box.insert("end", self._last_opening + "\n")
            if state.fen:
                box.insert("end", f"\n{state.fen}\n", "dim")
            box.insert("end", "\n")
        elif game == "mahjong_soul":
            hand = extra.get("hand") or []
            melds = extra.get("melds") or []
            dora = extra.get("dora") or []
            box.insert("end", f"手牌 {len(hand)} 张\n")
            box.insert("end", " ".join(hand) + "\n", "dim")
            if melds:
                box.insert("end", f"副露：{' '.join(melds)}\n")
            if dora:
                box.insert("end", f"宝牌指示：{' '.join(dora)}\n")
            if "?" in hand:
                box.insert("end", "\n⚠ 有手牌没匹配上模板\n", "warn")
            box.insert("end", "\n")
        elif game == "balatro":
            hand = extra.get("hand") or []
            jokers = extra.get("jokers") or []
            from collections import defaultdict

            from .skill.enhancement import ENHANCE_NAMES

            # 按槽位记的增强，同名牌按出现顺序各取各的，避免互相覆盖
            enh_queues: dict[str, list[str]] = defaultdict(list)
            for item in extra.get("hand_enhancements") or []:
                enh_queues[item["card"]].append(item["enhance"])

            box.insert("end", f"手牌 {len(hand)} 张\n")
            for card in hand:
                queue = enh_queues.get(card)
                kind = queue.pop(0) if queue else None
                if kind:
                    box.insert("end", f" {card}[{ENHANCE_NAMES.get(kind, kind)}]", "good")
                else:
                    box.insert("end", f" {card}", "dim")
            box.insert("end", "\n")
            box.insert("end", f"\n小丑牌 {len(jokers)} 张\n")
            from .skill.balatro import joker_effects

            for info in joker_effects(jokers):
                tag = "good" if info["tier"] in ("S", "A") else "dim"
                box.insert("end", f"  {info['name']}", tag)
                if info["cn"]:
                    box.insert("end", f"（{info['cn']}）")
                box.insert("end", f"：{info['effect']}\n", "dim")
            if "unknown" in hand:
                box.insert("end", "\n⚠ 有手牌没匹配上模板\n", "warn")
            if "unknown" in jokers:
                box.insert(
                    "end", "\n⚠ 有小丑牌没认出来，模板放 templates/balatro/jokers/\n", "warn"
                )
            known = [c for c in hand if c != "unknown"]
            if len(known) >= 2:
                from .skill.poker import evaluate

                box.insert("end", f"\n当前牌型：{evaluate(known)['name']}\n")
            box.insert("end", "\n")

        board = self._board_text(state)
        if board:
            box.insert("end", board + "\n", "dim")

        for err in state.errors[:3]:
            box.insert("end", f"⚠ {err}\n", "warn")
        if self._log:
            box.insert("end", "\n" + "\n".join(self._log[-2:]) + "\n", "dim")
        box.configure(state="disabled")

    def _render_analysis(self, state, analysis) -> None:
        box = self.analysis_text
        box.configure(state="normal")
        box.delete("1.0", "end")

        metrics = (analysis or {}).get("metrics", []) if isinstance(analysis, dict) else []
        plans = (analysis or {}).get("plans", []) if isinstance(analysis, dict) else []

        if not state.ok:
            box.insert("end", "识别不完整，先修正上面的问题再看建议。\n", "detail")
        else:
            for line in metrics:
                box.insert("end", f"· {line}\n", "metric")
            if metrics:
                box.insert("end", "\n")
            for item in plans:
                star = "  ★" if item.get("rank") == 1 else ""
                box.insert("end", f"{item.get('rank', 1)}. ", "rank")
                box.insert("end", f"{item['title']}{star}\n", "title")
                box.insert("end", f"    {item.get('detail', '')}\n\n", "detail")
            if not metrics and not plans:
                box.insert("end", "当前没有可用的建议。\n", "detail")
                if state.game == "go":
                    box.insert("end", "围棋胜率靠估算，接 KataGo 会更准（--engine）。\n", "detail")
                elif state.game in ("xiangqi", "chess"):
                    box.insert(
                        "end", "中残局的多步变化要接 Pikafish / Stockfish（--engine）。\n", "detail"
                    )
        box.configure(state="disabled")

    # ------------------------------------------------------------------ 显示
    def _board_text(self, state) -> str:
        if not state.board:
            return ""
        board = state.board
        if self.is_flipped():
            board = [list(reversed(row)) for row in reversed(board)]
        mapping = _BOARD_MAPS.get(state.game, {})
        return "\n".join(
            "".join(mapping.get(cell, cell) for cell in row) for row in board
        )

    def _show_result(self, frame: np.ndarray, state, quad, analysis=None) -> None:
        canvas = frame.copy()
        if quad is not None:
            pts = quad_to_pixels(quad, frame.shape[1], frame.shape[0]).astype(np.int32)
            cv2.polylines(canvas, [pts], True, (0, 255, 120), 2)
            cv2.putText(
                canvas, "board", (int(pts[0][0]), max(12, int(pts[0][1]) - 6)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 120), 1, cv2.LINE_AA,
            )
        best = None
        if isinstance(analysis, dict) and analysis.get("plans"):
            candidate = analysis["plans"][0]
            if "row" in candidate:
                best = candidate
        if best and quad is not None:
            rows, cols = BOARD_SHAPES[self.current_game()]
            x, y = self._cell_center(
                quad, rows, cols, best["row"], best["col"],
                frame.shape[1], frame.shape[0],
            )
            cv2.circle(canvas, (x, y), 22, (0, 220, 255), 2)
            cv2.putText(
                canvas, "AI", (x + 24, y + 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 220, 255), 2, cv2.LINE_AA,
            )
        self._show(canvas)

    @staticmethod
    def _cell_center(quad, rows: int, cols: int, r: int, c: int, width: int, height: int):
        """把棋盘坐标换成画面像素（在四角之间做双线性插值）。"""
        pts = quad_to_pixels(quad, width, height)
        u = c / (cols - 1) if cols > 1 else 0.5
        v = r / (rows - 1) if rows > 1 else 0.5
        top = pts[0] + (pts[1] - pts[0]) * u
        bottom = pts[3] + (pts[2] - pts[3]) * u
        point = top + (bottom - top) * v
        return int(point[0]), int(point[1])

    def _show(self, bgr: np.ndarray) -> None:
        h, w = bgr.shape[:2]
        scale = min(_PREVIEW_MAX_W / w, _PREVIEW_MAX_H / h, 1.0)
        small = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else bgr
        self._photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)))
        self.preview.configure(image=self._photo, text="")

    def _append(self, text: str) -> None:
        self._log.append(text)
        if len(self._log) > 6:
            self._log = self._log[-6:]
        try:
            self.state_text.configure(state="normal")
            self.state_text.insert("end", text + "\n", "dim")
            self.state_text.see("end")
            self.state_text.configure(state="disabled")
        except Exception:
            pass

    # ------------------------------------------------------------------ 其它
    def _calibrate(self) -> None:
        monitor = self.current_monitor()
        if monitor is None:
            messagebox.showwarning("提示", "请先选择一个屏幕")
            return
        with Grabber(backend="auto", region=monitor.rect) as grabber:
            frame = grabber.grab()

        self.status.configure(text="手动标定：在弹出的窗口里点四个角（Esc 取消）")
        self.root.update_idletasks()
        quad = pick_quad(frame)
        if quad is None:
            self.status.configure(text="已取消标定")
            return
        self.config["quad"] = quad
        path = save_config(self.current_game(), self.config)
        self.status.configure(text=f"标定已保存 {path}")
        self._append(f"手动标定完成：{path}")

    def _record_baseline(self) -> None:
        if self._last_state is None or self._last_state.game != "balatro":
            messagebox.showinfo("提示", "先识别一次小丑牌画面")
            return
        extra = self._last_state.extra or {}
        self._balatro_baseline = {
            "jokers": extra.get("joker_count", 0),
            "hand": extra.get("hand_count", 0),
            "time": datetime.now().strftime("%m-%d %H:%M"),
        }
        self._append(
            f"已记录开局基准：小丑牌 {self._balatro_baseline['jokers']} 张，"
            f"手牌 {self._balatro_baseline['hand']} 张"
        )

    def _save_snapshot(self) -> None:
        if self._last_frame is None:
            messagebox.showinfo("提示", "先识别一次再保存")
            return
        out_dir = Path("tests")
        out_dir.mkdir(exist_ok=True)
        path = out_dir / f"snapshot_{datetime.now():%Y%m%d_%H%M%S}.png"
        canvas = self._last_frame.copy()
        if self._last_quad is not None:
            pts = quad_to_pixels(
                self._last_quad, canvas.shape[1], canvas.shape[0]
            ).astype(np.int32)
            cv2.polylines(canvas, [pts], True, (0, 255, 120), 2)
        cv2.imwrite(str(path), canvas)
        self.status.configure(text=f"已保存 {path}")
        self._append(f"已保存截图：{path}")

    def on_close(self) -> None:
        self._stop_auto()
        self.root.destroy()


def _shrink_quad(quad, ratio: float) -> list[list[float]]:
    """围绕中心缩放四边形，用来把「线框」变成「格心包络」。"""
    pts = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    return (center + (pts - center) * ratio).tolist()


def main() -> int:
    """启动界面：开 DPI 感知 → 建窗口 → 进主循环。"""
    enable_dpi_awareness()
    import gameread.games  # noqa: F401  注册适配器

    root = tk.Tk()
    try:
        dpi = root.winfo_fpixels("1i")
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass

    app = GameReaderApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
