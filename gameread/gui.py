"""图形界面：选屏幕 → 选棋种 → 选我方 → 点「识别」。

和上一版的区别：
- 不再持续跑，点一次识别一次（单帧）；
- 点识别后**先自动定位棋盘**，再识别棋子，不用事先标定；
- 多一个「我方」下拉框，决定棋盘显示方向和"轮到谁"。

只适配网格类棋盘：五子棋、围棋（只读黑白位置，最快）、中国象棋（还要认字）。

Graphical UI: screen -> game -> my side -> click Recognize.

What changed from the previous version:
- no continuous loop any more, one click recognizes one frame;
- clicking Recognize locates the board automatically first, so no prior calibration is needed;
- a new "my side" dropdown sets board orientation and whose turn it is.

Only grid boards are supported: Gomoku, Go (black/white positions only, fastest) and
Chinese chess (piece types must also be recognized).
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from . import adapter as adapter_mod
from . import __version__
from .board_detect import (
    BOARD_SHAPES,
    DETECT_SHAPES,
    detect_board_quad,
    quad_to_pixels,
)
from .calib import pick_area, pick_quad
from .capture import Grabber, enable_dpi_awareness
from .config import load_config, save_config
from .gui_analysis import build_analysis
from .i18n import LANGUAGES, get_language, set_language, t
from .screens import Monitor, list_monitors
from .watcher import grab_stable

logger = logging.getLogger(__name__)

# 网格棋盘类 + 区域类 / grid board games + region games
GAME_ORDER = ["gomoku", "go", "xiangqi", "chess", "mahjong_soul", "balatro"]


def game_label(game: str) -> str:
    """游戏显示名，跟随当前语言（不用静态字典，切语言后要能变）。

    Display name of the game in the current UI language; computed on every call so a
    language switch takes effect.
    """
    return t(f"game.{game}")


def game_from_label(label: str) -> str | None:
    """把下拉框里显示的名字反查回适配器名。

    Map the name shown in the dropdown back to the adapter key.
    """
    for key in GAME_ORDER:
        if game_label(key) == label:
            return key
    return None


# 棋盘尺寸与检测线数从 board_detect 引入，命令行和测试共用同一份
# Board shapes and detect shapes come from board_detect, shared with the CLI
#: 区域类游戏「手动标定」时依次让用户框选的区域（按重要性排序）
#: regions the user boxes in manual calibration for region games, most important first
AREA_KEYS = {
    "mahjong_soul": ("hand", "river"),
    "hearthstone": ("hand", "board"),
    "balatro": ("hand", "jokers"),
}
# 我方执子选项 / choices for my side
SIDE_KEYS = {
    "gomoku": ["side.black", "side.white"],
    "go": ["side.black", "side.white"],
    "xiangqi": ["side.red", "side.black_side"],
    "chess": ["side.white_side", "side.black_side"],
    "mahjong_soul": ["side.self"],
    "balatro": ["side.solo"],
}
# 这个选项表示「看到的是对手视角」，棋盘要翻转 / this choice means seeing the opponent's view, so the board is flipped
FLIP_KEY = {
    "gomoku": "side.white",
    "go": "side.white",
    "xiangqi": "side.black_side",
    "chess": "side.black_side",
}
# 选这一方时把棋盘转 180°，让己方在下方 / picking this side rotates the board 180° so my side sits at the bottom
FLIP_SIDE = {"gomoku": "白棋", "go": "白棋", "xiangqi": "黑方", "chess": "黑方"}


def side_label(game: str, key: str) -> str:
    """把 side.* key 翻成当前语言；未知 key 原样返回。

    Translate a side.* key into the current language; unknown keys are returned as-is.
    """
    return t(key) if key.startswith("side.") else key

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

    Main window.

    Three panels: preview top-left, current position top-right, analysis suggestions at the
    bottom. Recognition is one click per run; with "auto follow" checked, ChangeWatcher
    watches for screen changes and triggers it automatically.
    """
    def __init__(self, root: tk.Tk):
        """建窗口、装好跨线程回调队列，然后刷新显示器列表。

        Build the window, wire up the cross-thread callback queue, then refresh the monitor list.
        """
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
        #: 跨线程回调队列（后台线程只往里放，主线程定时取） / cross-thread callback queue: workers only put, the main thread drains
        self._ui_queue: queue.Queue = queue.Queue()

        self.monitors: list[Monitor] = []
        self.config: dict = {}
        #: 配置是否可信。读取失败时为 False，此时**禁止写回**，
        #: 否则一次标定就会把读不出来的配置覆盖成只剩 quad。
        #: Whether the config is trusted; False after a failed load, when writing back is banned,
        #: otherwise one calibration would overwrite the unreadable config with just a quad.
        self._config_trusted = True
        self._config_error = ""
        self._build_ui()
        self._refresh_monitors()
        self._on_game_change()
        # 启动排空循环（必须在主线程里排第一次） / start the drain loop (the first drain must be scheduled on the main thread)
        self.root.after(50, self._drain_ui_queue)

    # ------------------------------------------------------------------ 界面 / UI
    def _build_ui(self) -> None:
        root = self.root
        root.title(f'{t("app.title")}  v{__version__}')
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

        self.lbl_screen = ttk.Label(bar, text=t("label.screen"))
        self.lbl_screen.pack(side="left", padx=(0, 4))
        self.monitor_var = tk.StringVar()
        self.monitor_box = ttk.Combobox(
            bar, textvariable=self.monitor_var, state="readonly", width=30
        )
        self.monitor_box.pack(side="left", padx=(0, 12))
        self.monitor_box.bind("<<ComboboxSelected>>", lambda _e: self._on_monitor_change())

        self.lbl_game = ttk.Label(bar, text=t("label.game"))
        self.lbl_game.pack(side="left", padx=(0, 4))
        self.game_var = tk.StringVar(value=game_label("gomoku"))
        self.game_box = ttk.Combobox(
            bar,
            textvariable=self.game_var,
            state="readonly",
            width=10,
            values=[game_label(g) for g in GAME_ORDER],
        )
        self.game_box.pack(side="left", padx=(0, 12))
        self.game_box.bind("<<ComboboxSelected>>", lambda _e: self._on_game_change())

        self.lbl_side = ttk.Label(bar, text=t("label.side"))
        self.lbl_side.pack(side="left", padx=(0, 4))
        self.side_var = tk.StringVar()
        self.side_box = ttk.Combobox(
            bar, textvariable=self.side_var, state="readonly", width=8
        )
        self.side_box.pack(side="left", padx=(0, 10))

        self.lbl_boss = ttk.Label(bar, text=t("label.boss"))
        self.lbl_boss.pack(side="left", padx=(0, 4))
        self.boss_var = tk.StringVar(value="无")
        self.boss_box = ttk.Combobox(
            bar, textvariable=self.boss_var, state="disabled", width=14
        )
        self.boss_box.pack(side="left", padx=(0, 12))

        self.btn_recognize = ttk.Button(bar, text=t("btn.recognize"), command=self._on_recognize)
        self.btn_recognize.pack(side="left", padx=3)
        self.btn_calib = ttk.Button(bar, text=t("btn.calibrate"), command=self._calibrate)
        self.btn_calib.pack(side="left", padx=3)
        self.btn_save = ttk.Button(bar, text=t("btn.save"), command=self._save_snapshot)
        self.btn_save.pack(side="left", padx=3)
        self.btn_baseline = ttk.Button(
            bar, text=t("btn.baseline"), command=self._record_baseline, state="disabled"
        )
        self.btn_baseline.pack(side="left", padx=3)

        self.auto_var = tk.BooleanVar(value=False)
        self.chk_auto = ttk.Checkbutton(
            bar, text=t("btn.auto"), variable=self.auto_var, command=self._toggle_auto
        )
        self.chk_auto.pack(side="left", padx=(10, 3))

        self.fusion_var = tk.BooleanVar(value=False)
        self.chk_fusion = ttk.Checkbutton(
            bar, text=t("btn.fusion"), variable=self.fusion_var, command=self._toggle_fusion
        )
        self.chk_fusion.pack(side="left", padx=(10, 3))

        self.btn_settings = ttk.Button(bar, text=t("btn.settings"), command=self._open_settings)
        self.btn_settings.pack(side="left", padx=(10, 3))

        body = ttk.Frame(root, padding=(10, 0, 10, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=3)
        body.rowconfigure(1, weight=2)

        # ---- 左上：画面 / top-left: preview
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 4))
        self.preview = tk.Label(
            left,
            text=t("hint.start"),
            anchor="center",
            background="#0e0f13",
            foreground="#8a8f99",
            justify="center",
        )
        self.preview.pack(fill="both", expand=True)

        # ---- 右上：当前局面 / top-right: current position
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 4))
        self.lbl_position = ttk.Label(right, text=t("panel.position"), padding=(4, 2))
        self.lbl_position.pack(anchor="w")
        self.state_text = tk.Text(
            right,
            wrap="none",
            state="disabled",       # 只读：这里只显示识别结果，不该让人往里打字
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

        # ---- 下方：分析建议 / bottom: analysis suggestions
        bottom = ttk.Frame(body)
        bottom.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(4, 8))
        self.lbl_analysis = ttk.Label(bottom, text=t("panel.analysis"), padding=(4, 2))
        self.lbl_analysis.pack(anchor="w")
        self.analysis_text = tk.Text(
            bottom,
            wrap="word",
            state="disabled",       # 只读：建议由分析生成，不接受手动输入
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

        statusbar = ttk.Frame(root)
        statusbar.pack(fill="x")

        self.status = ttk.Label(statusbar, text=t("status.ready"), anchor="w", padding=(12, 5))
        self.status.pack(side="left")

        # 右下角：语言选择 / bottom-right: language selector
        self.lang_var = tk.StringVar(value=LANGUAGES[get_language()])
        self.lang_box = ttk.Combobox(
            statusbar,
            textvariable=self.lang_var,
            state="readonly",
            width=10,
            values=[LANGUAGES[code] for code in LANGUAGES],
        )
        self.lang_box.pack(side="right", padx=(0, 12), pady=3)
        self.lang_box.bind("<<ComboboxSelected>>", lambda _e: self._on_language_change())
        self.lbl_lang = ttk.Label(statusbar, text=t("label.language"), padding=(0, 5))
        self.lbl_lang.pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------------ 设置 / settings
    def _open_settings(self) -> None:
        """大模型 API 设置对话框：填地址、模型、Key，可测试连接。

        LLM API settings dialog: endpoint, model and key, plus a connection test.
        """
        from .settings import PRESETS, load_llm, save_llm

        cfg = load_llm()
        win = tk.Toplevel(self.root)
        win.title(t("settings.title"))
        win.geometry("560x560")
        win.transient(self.root)
        win.grab_set()

        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        preset_var = tk.StringVar(value="自定义")
        url_var = tk.StringVar(value=cfg["base_url"])
        model_var = tk.StringVar(value=cfg["model"])
        key_var = tk.StringVar(value=cfg["api_key"])
        enabled_var = tk.BooleanVar(value=bool(cfg["enabled"]))

        ttk.Label(frame, text=t("settings.preset")).grid(row=0, column=0, sticky="w", pady=4)
        preset_box = ttk.Combobox(
            frame, textvariable=preset_var, state="readonly",
            values=list(PRESETS), width=30,
        )
        preset_box.grid(row=0, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text=t("settings.url")).grid(row=1, column=0, sticky="w", pady=4)
        # 下拉可选、也可手写 / pick from the list or type your own
        url_box = ttk.Combobox(
            frame, textvariable=url_var, width=44,
            values=[v["base_url"] for v in PRESETS.values() if v["base_url"]],
        )
        url_box.grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text=t("settings.model")).grid(row=2, column=0, sticky="w", pady=4)
        model_box = ttk.Combobox(
            frame, textvariable=model_var, width=44,
            values=[v["model"] for v in PRESETS.values() if v["model"]],
        )
        model_box.grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text=t("settings.key")).grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=key_var, width=46, show="*").grid(
            row=3, column=1, sticky="ew", pady=4
        )

        ttk.Checkbutton(frame, text=t("settings.enable"), variable=enabled_var).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(10, 4)
        )

        # ---- 棋类引擎（可选） / board engine (optional)
        from .settings import load_engines, save_engines

        eng = load_engines()
        katago_var = tk.StringVar(value=eng.get("katago_path", ""))
        kata_model_var = tk.StringVar(value=eng.get("katago_model", ""))
        mortal_var = tk.StringVar(value=eng.get("mortal_command", ""))

        ttk.Separator(frame).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        ttk.Label(frame, text=t("settings.engines")).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(0, 2)
        )
        ttk.Label(frame, text=t("settings.katago")).grid(row=7, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=katago_var, width=46).grid(
            row=7, column=1, sticky="ew", pady=3
        )
        ttk.Label(frame, text=t("settings.katago_model")).grid(
            row=8, column=0, sticky="w", pady=3
        )
        ttk.Entry(frame, textvariable=kata_model_var, width=46).grid(
            row=8, column=1, sticky="ew", pady=3
        )
        ttk.Label(frame, text=t("settings.mortal")).grid(row=9, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=mortal_var, width=46).grid(
            row=9, column=1, sticky="ew", pady=3
        )

        remote_var = tk.StringVar(value=eng.get("katago_remote", ""))
        ttk.Label(frame, text=t("settings.katago_remote")).grid(
            row=10, column=0, sticky="w", pady=3
        )
        ttk.Entry(frame, textvariable=remote_var, width=46).grid(
            row=10, column=1, sticky="ew", pady=3
        )
        ttk.Label(frame, text=t("settings.hint_engine"), foreground="#7b818c").grid(
            row=11, column=0, columnspan=2, sticky="w", pady=(2, 2)
        )

        status_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=status_var, foreground="#7b818c").grid(
            row=13, column=0, columnspan=2, sticky="w", pady=4
        )

        def apply_preset(_event=None) -> None:
            """把服务商预设填进地址/模型/API key 三个输入框。

            Fill the provider preset into the endpoint, model and API key fields.
            """
            data = PRESETS.get(preset_var.get())
            if not data:
                return
            url_var.set(data["base_url"])
            model_var.set(data["model"])
            if data["api_key"]:
                key_var.set(data["api_key"])
            # 该服务商常见的模型/地址填进下拉，方便直接挑 / fill the dropdown with this provider's common models and endpoints
            models = data.get("models") or []
            model_box.configure(values=models or [data["model"]])
            urls = [v["base_url"] for v in PRESETS.values() if v["base_url"]]
            url_box.configure(values=urls)

        preset_box.bind("<<ComboboxSelected>>", apply_preset)

        def do_test() -> None:
            """测试连接。

            必须放后台线程：LLMClient 的超时是 15s，在主线程里等就是整整
            15 秒窗口不重绘、拖不动，用户会以为程序死了。

            Test the connection.

            Must run on a worker thread: LLMClient has a 15 s timeout, and waiting on the main
            thread freezes the window for 15 seconds; the user assumes the app is dead.
            """
            from .coach import LLMClient

            base_url = url_var.get().strip()
            model = model_var.get().strip()
            api_key = key_var.get().strip() or "none"

            if not base_url:
                # 空地址会让 urllib 抛 ValueError（unknown url type），先挡住
                # an empty URL makes urllib raise ValueError (unknown url type), reject it early
                status_var.set(t("settings.fail", err="base_url 为空"))
                return

            status_var.set(t("settings.testing"))

            def worker() -> None:
                """后台线程：跑一次 LLM 连接测试，结果排回主线程。

                Worker thread: run one LLM connection test and queue the result back to the main thread.
                """
                reply = None
                error = ""
                try:
                    client = LLMClient(
                        base_url=base_url, model=model, api_key=api_key, timeout=15
                    )
                    reply = client.chat("You are a test.", "Reply with OK only.")
                except Exception as exc:
                    error = str(exc)

                def apply() -> None:
                    """主线程回调：把测试结果写到状态栏。

                    Main-thread callback: write the test result into the status bar.
                    """
                    if reply:
                        status_var.set(t("settings.ok"))
                    else:
                        status_var.set(t("settings.fail", err=error or "no response"))

                self._post(apply)

            threading.Thread(target=worker, daemon=True).start()

        def do_save() -> None:
            """保存设置。写盘失败（只读目录、磁盘满）必须告诉用户，
            不能让对话框静默关掉——用户会以为已经存上了。

            Save settings. A failed write (read-only directory, full disk) must be reported; the
            dialog must not close silently, or the user thinks it was saved.
            """
            try:
                save_llm(
                    {
                        "enabled": enabled_var.get(),
                        "base_url": url_var.get().strip(),
                        "model": model_var.get().strip(),
                        "api_key": key_var.get().strip(),
                        "timeout": cfg.get("timeout", 60),
                    }
                )
                save_engines(
                    {
                        **load_engines(),
                        "katago_path": katago_var.get().strip(),
                        "katago_model": kata_model_var.get().strip(),
                        "katago_remote": remote_var.get().strip(),
                        "mortal_command": mortal_var.get().strip(),
                    }
                )
            except OSError as exc:
                messagebox.showerror(
                    t("msg.title.save"),
                    t("msg.settings_save_failed", err=exc),
                    parent=win,
                )
                self._append(f"{t('msg.title.save')}: {exc}")
                return
            self._append(t("settings.saved"))
            win.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=12, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def do_docker_install() -> None:
            """一键用 Docker 装 KataGo：后台检查 + 构建镜像 + 启动容器。

            连 ``docker_available()`` 一起放进后台：它内部要跑 ``docker info``，
            超时 20s；在主线程里调用就是 20 秒窗口假死。

            One-click KataGo install through Docker: background check, build the image, start the container.

            ``docker_available()`` goes to the background as well: it runs ``docker info`` with a
            20 s timeout, so calling it on the main thread freezes the window for 20 seconds.
            """
            from . import docker_engine

            status_var.set(t("settings.docker_building"))

            def set_status(text: str) -> None:
                # 所有 Tk 变量更新都必须回主线程（走队列，不能直接 after）
                # every Tk variable update must go through the main thread (queue, never after())
                """把一行日志排到主线程写进状态栏（工作线程不能直接碰控件）。

                Queue one log line for the main thread to write into the status bar (worker threads
                must not touch widgets).
                """
                self._post(lambda: status_var.set(text[:90]))

            def worker() -> None:
                """后台线程：检查 Docker 是否可用，然后构建镜像并起容器。

                Worker thread: check whether Docker is available, then build the image and start the container.
                """
                if not docker_engine.docker_available():
                    set_status(t("settings.docker_need"))
                    return
                ok, message = docker_engine.install(log=set_status)
                if ok:
                    # 以前这里直接 remote_var.set(...)，是从工作线程改 Tk 变量
                    # this used to call remote_var.set(...) here, i.e. from a worker thread
                    self._post(
                        lambda: (
                            remote_var.set(f"127.0.0.1:{docker_engine.DEFAULT_PORT}"),
                            status_var.set(t("settings.docker_running")),
                        )
                    )
                else:
                    set_status(t("settings.docker_fail", err=message[:70]))

            threading.Thread(target=worker, daemon=True).start()

        def do_download_model() -> None:
            """一键下载 KataGo 权重，带百分比进度。

            One-click download of KataGo weights with percentage progress.
            """
            from . import downloader

            existing = downloader.existing_weight()
            if existing is not None:
                status_var.set(t("settings.model_ready", name=existing.name))
                return

            def worker() -> None:
                """后台线程：下载权重，进度经队列回主线程。

                Worker thread: download weights and report progress through the queue.
                """
                def on_progress(done: int, total: int) -> None:
                    """下载进度回调：算出百分比排到主线程显示。

                    Download progress callback: compute the percentage and queue it for display.
                    """
                    if total > 0:
                        percent = int(done * 100 / total)
                        self._post(
                            lambda: status_var.set(
                                t("settings.model_downloading", percent=percent)
                            )
                        )

                ok, message = downloader.download(
                    progress=on_progress,
                    log=lambda line: self._post(lambda: status_var.set(line[:90])),
                )
                if ok:
                    path = downloader.existing_weight()
                    size = int(path.stat().st_size / 1024 / 1024) if path else 0
                    self._post(
                        lambda: status_var.set(t("settings.model_done", size=size))
                    )
                else:
                    self._post(
                        lambda: status_var.set(t("settings.model_fail", err=message[:60]))
                    )

            threading.Thread(target=worker, daemon=True).start()

        ttk.Button(
            buttons, text=t("settings.download_model"), command=do_download_model
        ).pack(side="left", padx=4)
        ttk.Button(
            buttons, text=t("settings.docker_install"), command=do_docker_install
        ).pack(side="left", padx=4)
        ttk.Button(buttons, text=t("settings.test"), command=do_test).pack(side="left", padx=4)
        ttk.Button(buttons, text=t("settings.cancel"), command=win.destroy).pack(side="left", padx=4)
        ttk.Button(buttons, text=t("settings.save"), command=do_save).pack(side="left", padx=4)

    # ------------------------------------------------------------------ 多语言 / i18n / multilingual UI
    # multilingual UI
    def _on_language_change(self) -> None:
        """切换语言：换全局语言包，再把界面上所有静态文本刷一遍。

        Switch language: swap the global language pack, then refresh every static label.
        """
        display = self.lang_var.get()
        code = next((c for c, name in LANGUAGES.items() if name == display), None)
        if code is None:
            return
        set_language(code)
        self._retranslate()
        self._append(f"Language → {LANGUAGES[code]}")

    def _retranslate(self) -> None:
        self.root.title(f'{t("app.title")}  v{__version__}')
        self.lbl_screen.configure(text=t("label.screen"))
        self.lbl_game.configure(text=t("label.game"))
        self.lbl_side.configure(text=t("label.side"))
        self.lbl_boss.configure(text=t("label.boss"))
        self.lbl_lang.configure(text=t("label.language"))
        self.lbl_position.configure(text=t("panel.position"))
        self.lbl_analysis.configure(text=t("panel.analysis"))
        self.btn_recognize.configure(text=t("btn.recognize"))
        self.btn_calib.configure(text=t("btn.calibrate"))
        self.btn_save.configure(text=t("btn.save"))
        self.btn_baseline.configure(text=t("btn.baseline"))
        self.chk_auto.configure(text=t("btn.auto"))
        # chk_fusion 以前漏了，切语言后这个复选框会停在旧语言
        # chk_fusion used to be missing, so it stuck to the old language after a switch
        self.chk_fusion.configure(text=t("btn.fusion"))
        self.btn_settings.configure(text=t("btn.settings"))
        self.status.configure(text=t("status.ready"))
        if self._last_frame is None:
            self.preview.configure(text=t("hint.start"))
        # 游戏下拉是翻译过的名字，重建一次；双方选项跟着当前游戏走
        # the game dropdown holds translated names, rebuild it; side options follow the game
        self.game_box.configure(values=[game_label(g) for g in GAME_ORDER])
        self.game_var.set(game_label(self.current_game()))
        self._on_game_change()

    # ------------------------------------------------------------------ 屏幕 / screens
    def _refresh_monitors(self) -> None:
        self.monitors = list_monitors()
        labels = [m.label() for m in self.monitors]
        self.monitor_box.configure(values=labels)
        if labels:
            primary = next((i for i, m in enumerate(self.monitors) if m.primary), 0)
            self.monitor_box.current(primary)
            self._on_monitor_change()

    def current_monitor(self) -> Monitor | None:
        """当前下拉框选中的屏幕；没有可用屏幕时返回 None。

        Screen selected in the dropdown; None when no screen is available.
        """
        idx = self.monitor_box.current()
        return self.monitors[idx] if 0 <= idx < len(self.monitors) else None

    def _on_monitor_change(self) -> None:
        if getattr(self, "auto_var", None) is not None and self.auto_var.get():
            self.auto_var.set(False)
            self._stop_auto()
            self._append(t("st.auto_follow_off"))
        monitor = self.current_monitor()
        if monitor:
            self.status.configure(
                text=t("st.screen_label", device=monitor.device,
                          width=monitor.width, height=monitor.height)
            )

    # ------------------------------------------------------------------ 棋种 / games
    def current_game(self) -> str:
        """当前下拉框选中的适配器名。

        Adapter key selected in the dropdown.
        """
        return game_from_label(self.game_var.get()) or "gomoku"

    def _on_game_change(self) -> None:
        game = self.current_game()
        options = [side_label(game, key) for key in SIDE_KEYS[game]]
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

        # 读配置：只有「文件不存在」算正常（用默认值），其它异常必须让用户知道。
        # 关键点是失败时把 _config_trusted 置 False —— 后面任何写回都会被拒绝，
        # 否则一次手动标定就会把一个读不出来的配置文件覆盖成只剩 quad。
        # Loading config: only "file missing" is normal (use defaults); anything else must be shown.
        # The point is to set _config_trusted=False on failure, so every later write-back is refused;
        # otherwise one manual calibration would reduce an unreadable config to a bare quad.
        self.config = {}
        self._config_trusted = True
        self._config_error = ""
        try:
            self.config = load_config(game)
        except FileNotFoundError:
            # 没有配置文件是正常状态，适配器会用 default_config
            # No config file is normal; the adapter falls back to default_config.
            pass
        except Exception as exc:
            self._config_trusted = False
            self._config_error = str(exc)
            logger.warning("读取 %s 配置失败: %s", game, exc)
            self._append(t("st.cfg_read_failed", game=game, err=exc))
        self._append(t("log.switched", game=game_label(game), mode=self._mode_text(game)))

        # 换游戏时重置麻将追踪，避免把上一局的牌河带过来
        # reset the mahjong tracker on game switch so the last round's river does not leak in
        if game == "mahjong_soul":
            from .skill.mahjong_tracker import MahjongTracker

            self._mahjong_tracker = MahjongTracker()
        else:
            self._mahjong_tracker = None

    @staticmethod
    def _mode_text(game: str) -> str:
        if game in BOARD_SHAPES:
            return t("ui.mode_board", rows=BOARD_SHAPES[game][0],
                     cols=BOARD_SHAPES[game][1])
        return t("ui.mode_areas")

    def is_flipped(self) -> bool:
        """当前选的「我方」是不是对手视角（需要翻转棋盘）。

        Whether the selected side means the opponent's point of view (the board must be flipped).
        """
        game = self.current_game()
        flip_key = FLIP_KEY.get(game)
        if flip_key is None:
            return False
        return self.side_var.get() == side_label(game, flip_key)

    def side_key(self) -> str:
        """当前选中的「我方」对应的 side.* key，供分析层判断黑白。

        side.* key of the selected side, used by the analysis layer to tell black from white.
        """
        game = self.current_game()
        for key in SIDE_KEYS[game]:
            if side_label(game, key) == self.side_var.get():
                return key
        return SIDE_KEYS[game][0]

    # ------------------------------------------------------------------ 识别 / recognition
    def _toggle_fusion(self) -> None:
        """多帧融合开关：开启后每次识别连抓几帧投票，慢但稳。

        Multi-frame fusion switch: when on, each recognition grabs several frames and votes.
        Slower but steadier.
        """
        self._append(t("log.fusion_on") if self.fusion_var.get() else t("log.fusion_off"))

    def _toggle_auto(self) -> None:
        if not self.auto_var.get():
            self._stop_auto()
            self._append(t("log.auto_off"))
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
            messagebox.showerror(t("msg.title.auto_follow"), t("msg.auto_follow_failed", err=exc))
            return

        self._auto_warned = False
        self._append(t("log.auto_on"))
        self.root.after(150, self._auto_tick)

    def _auto_tick(self) -> None:
        if not self.auto_var.get() or self._watcher is None:
            return
        try:
            if self._watcher.poll() and not self._busy:
                self._on_recognize()
            self._auto_warned = False
        except Exception as exc:
            # 每 120ms 轮询一次，持续失败时不能每次都刷日志——一次会话只警告一次
            # polls every 120ms; warn once per auto-follow session, not on every poll
            if not getattr(self, "_auto_warned", False):
                self._auto_warned = True
                logger.warning("自动跟随时识别失败，已跳过这一次（下一轮仍会重试）: %s", exc)
        if self.auto_var.get():
            self.root.after(120, self._auto_tick)

    def _stop_auto(self) -> None:
        if self._watcher is not None:
            try:
                self._watcher.close()
            except Exception as exc:
                logger.debug("关闭变化监听失败: %s", exc)
            self._watcher = None

    def _post(self, fn) -> None:
        """把一个回调交给 Tk 主线程执行。

        **不要**在后台线程里直接调 ``root.after()``：Python 3.11 的 tkinter
        会在 ``_register`` 里调 Tcl，跨线程调用直接抛
        ``RuntimeError: main thread is not in main loop``（实测确认）。
        而工作线程里的异常只会打到 stderr，打包版没有控制台，于是表现为
        「进度条永远不动 / 分析结果永远不出来」这种毫无线索的假死。

        正确做法：塞进队列，由主线程用自己的 after 定时排空。

        Hand a callback to the Tk main thread.

        Never call ``root.after()`` from a worker thread: Python 3.11's tkinter calls into
        Tcl inside ``_register``, and a cross-thread call raises
        ``RuntimeError: main thread is not in main loop`` (confirmed in practice).
        Exceptions in worker threads only reach stderr, and the packaged build has no
        console, so the symptom is a silent hang where the progress bar never moves and
        analysis never returns.

        Correct approach: put it on the queue and let the main thread drain it from its own timer.
        """
        self._ui_queue.put(fn)

    def _drain_ui_queue(self) -> None:
        """在主线程里排空跨线程回调队列（每 50ms 一次）。

        Drain the cross-thread callback queue on the main thread (every 50 ms).
        """
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                logger.exception("界面回调执行失败")
        try:
            self.root.after(50, self._drain_ui_queue)
        except Exception:
            logger.debug("主线程排空循环结束（窗口已销毁）")

    def _finish_busy(self) -> None:
        """解除「识别中」状态。

        Clear the "recognizing" state.
        """
        self._busy = False
        try:
            self.btn_recognize.configure(state="normal")
        except Exception as exc:
            logger.warning("没能把「识别」按钮恢复可用，界面可能卡在禁用状态: %s", exc)

    def _on_recognize(self) -> None:
        if self._busy:
            return
        monitor = self.current_monitor()
        if monitor is None:
            messagebox.showwarning(t("msg.title.hint"), t("msg.no_screen"))
            return
        self._busy = True
        self.btn_recognize.configure(state="disabled")
        self.status.configure(text=t("status.running"))
        self.root.update_idletasks()

        started = False
        try:
            started = self._recognize(monitor)
        except Exception as exc:
            messagebox.showerror(t("msg.title.recognize"), str(exc))
            self._append(f"{t('msg.title.recognize')}: {exc}")
        finally:
            # 提前 return（没找到棋盘 / 缺区域配置）时在这里收尾；
            # 正常路径由异步分析的回调负责解除 busy
            # Early returns (no board / missing area config) clean up here; the normal path is cleared
            # by the async analysis callback.
            if not started:
                self._finish_busy()

    def _recognize(self, monitor: Monitor) -> bool:
        """识别一帧并显示结果。返回是否把「分析」交给了后台线程。

        识别本身很轻（截图 + 定位 + 逐格分类，约 40~200ms），留在主线程；
        耗时的**分析**（麻将要拉 Mortal 最长 20s，围棋要 KataGo genmove 数秒）
        必须丢到后台线程，否则窗口会长时间「未响应」并且无法取消。

        Recognize one frame and show the result. Returns whether analysis was handed to a
        worker thread.

        Recognition itself is cheap (grab + locate + per-cell classify, about 40-200 ms) and
        stays on the main thread. The slow part, analysis (Mortal can take up to 20 s for
        mahjong, KataGo genmove takes seconds for Go), must go to a worker thread, or the
        window shows "not responding" for a long time and cannot be cancelled.
        """
        t0 = time.time()
        frames: list = []
        with Grabber(backend="auto", region=monitor.rect) as grabber:
            # 变动后连抓几张，取「完全不动」的那张，避免抓到动画中间
            # grab a few frames after a change and keep the fully still one, avoiding mid-animation frames
            frame, _shots = grab_stable(grabber)
            if frame is None:
                frame = grabber.grab()
            frames.append(frame)
            # 开了多帧融合就再抓两张，后面逐格投票 / with fusion on, grab two more frames and vote per cell later
            if self.fusion_var.get():
                for _ in range(2):
                    extra, _n = grab_stable(grabber, max_wait_ms=200)
                    if extra is not None:
                        frames.append(extra)
        t1 = time.time()

        game = self.current_game()
        detect_ms = 0.0
        quad = None
        source = t("st.source_areas")

        if game in BOARD_SHAPES:
            det_rows, det_cols = DETECT_SHAPES.get(game, BOARD_SHAPES[game])
            # 自动定位的参数允许在 configs/<游戏>.json 的 "detect" 块里微调
            # auto-locate tuning lives in the "detect" block of configs/<game>.json
            quad = detect_board_quad(
                frame, det_rows, det_cols, tuning=self.config.get("detect")
            )
            detect_ms = (time.time() - t1) * 1000.0
            source = t("st.source_auto")
            if quad is None:
                quad = self.config.get("quad")
                source = t("st.source_manual")
            if quad is None:
                self.status.configure(text=t("status.no_board"))
                self._append(t("st.no_board"))
                return False
        else:
            if not self.config.get("areas"):
                self.status.configure(text=t("status.no_areas"))
                self._append(t("st.no_areas"))
                return False

        cfg = dict(self.config)
        if quad is not None:
            cfg["quad"] = quad
        adapter = adapter_mod.create(game, cfg)
        try:
            state = adapter.read(frame)

            # 多帧融合：同一局面多识别几帧，逐格投票取多数
            # fusion: recognize the same position over several frames and take the per-cell majority
            if self.fusion_var.get() and len(frames) > 1 and state.board:
                from .fusion import unreliable, vote_board

                boards = [state.board]
                for extra_frame in frames[1:]:
                    try:
                        extra_state = adapter.read(extra_frame)
                        if extra_state.board:
                            boards.append(extra_state.board)
                    except Exception as exc:
                        logger.debug("融合取帧失败，跳过: %s", exc)
                        continue
                if len(boards) > 1:
                    merged, confidence = vote_board(boards)
                    state.board = merged
                    state.extra["fusion_frames"] = len(boards)
                    unsure = unreliable(confidence)
                    if unsure:
                        state.extra["fusion_unsure"] = unsure
        finally:
            # GameAdapter.close() 的契约是释放视频源/引擎等资源；GUI 这条路
            # 以前从不调用，只能等 GC
            # GameAdapter.close() should release video sources and engines; the GUI used to never call
            # it and just wait for the GC.
            try:
                adapter.close()
            except Exception as exc:
                logger.debug("适配器关闭失败: %s", exc)

        total_ms = (time.time() - t0) * 1000.0

        self._last_frame = frame
        self._last_state = state
        self._last_quad = quad
        self._last_hint = None
        self._last_opening = ""

        # 麻将：把这次识别喂给追踪器，累计出牌/副露事件
        # mahjong: feed this recognition to the tracker to accumulate discard and meld events
        if game == "mahjong_soul" and state.ok and self._mahjong_tracker is not None:
            try:
                events = self._mahjong_tracker.update(
                    [c for c in (state.extra.get("hand") or []) if c != "?"],
                    state.extra.get("rivers") or {},
                    {"self": state.extra.get("melds") or []},
                )
                for event in events:
                    self._append(f"· {event['text']}")
            except Exception as exc:
                logger.debug("麻将追踪器更新失败: %s", exc)

        # 先把局面画出来，分析结果稍后异步填进去 / draw the position first, fill in analysis asynchronously later
        self._show_result(frame, state, quad, None)
        self._report(state, source, detect_ms, total_ms, None)

        if not state.ok:
            done_text = t("st.recog_incomplete", ms=f"{total_ms:.0f}",
                          err="; ".join(state.errors[:2]))
        else:
            done_text = t("st.recog_done", ms=f"{total_ms:.0f}",
                          shot=f"{(t1 - t0) * 1000:.0f}", detect=f"{detect_ms:.0f}")
        # 分析跑完要恢复成这句，所以先留一份「已完工」文案，别把"正在分析…"也带进去
        # analysis must restore this text, so keep a "done" copy and leave out "analyzing…"
        pending_text = t("st.analyzing", text=done_text) if state.ok else done_text
        self.status.configure(text=pending_text)

        self._start_analysis(game, state, frame, quad, done_text)
        return True

    def _start_analysis(self, game, state, frame, quad, done_text: str) -> None:
        """在后台线程跑分析，回到主线程再更新界面。

        进线程之前先把要用的 Tk 变量读出来——Tk 变量只能在主线程访问。
        ``done_text`` 是分析结束后状态栏要恢复的文案（由调用方在主线程算好）。

        Run analysis on a worker thread, then update the UI back on the main thread.

        Read the Tk variables you need before entering the thread: Tk variables may only be
        touched on the main thread. ``done_text`` is the status-bar text to restore when
        analysis ends (the caller computes it on the main thread).
        """
        side = self.side_key()
        boss = self.boss_var.get()
        baseline = self._balatro_baseline

        def worker() -> None:
            """后台线程：跑分析（可能调 Mortal/KataGo），结果排回主线程。

            Worker thread: run analysis (may call Mortal/KataGo) and queue the result back to the
            main thread.
            """
            result = None
            try:
                result = build_analysis(game, state, side, boss, baseline)
            except Exception as exc:
                logger.warning("生成分析失败: %s", exc)
            self._post(
                lambda: self._finish_analysis(state, result, frame, quad, done_text)
            )

        threading.Thread(target=worker, daemon=True).start()

    def _finish_analysis(self, state, analysis, frame, quad, done_text: str) -> None:
        """分析跑完后的主线程收尾。

        Main-thread wrap-up after analysis finishes.
        """
        if analysis:
            self._last_hint = analysis.get("hint")
            self._last_opening = analysis.get("opening_text") or ""
        try:
            self._render_analysis(state, analysis)
        finally:
            self._lock_text_boxes()
        if analysis and state.ok:
            self._show_result(frame, state, quad, analysis)
        try:
            self.status.configure(text=done_text)
        except Exception as exc:
            logger.debug("更新状态栏失败（窗口可能正在销毁）: %s", exc)
        self._finish_busy()

    def _report(self, state, source: str, detect_ms: float, total_ms: float, analysis=None) -> None:
        """把识别结果画到两个文本框里。

        Paint the result into both text boxes.

        渲染中途出异常时也要恢复只读，否则文本框会停在可编辑状态。
        Both boxes are forced back to read-only even if rendering throws, or they
        would be left editable.
        """
        try:
            self._render_state(state, source, detect_ms, total_ms)
            self._render_analysis(state, analysis or [])
        finally:
            self._lock_text_boxes()

    def _lock_text_boxes(self) -> None:
        """把两个文本框恢复成只读（渲染结束或出错时都调用）。

        Put both text boxes back to read-only (called after rendering, success or not).
        """
        for box in (getattr(self, "state_text", None), getattr(self, "analysis_text", None)):
            if box is None:
                continue
            try:
                box.configure(state="disabled")
            except Exception as exc:
                logger.debug("恢复文本框只读失败（窗口可能正在销毁）: %s", exc)

    def _render_state(self, state, source: str, detect_ms: float, total_ms: float) -> None:
        game = state.game
        side = self.side_var.get()
        extra = state.extra or {}
        box = self.state_text
        box.configure(state="normal")
        box.delete("1.0", "end")

        box.insert("end", f"{game_label(game)} · {side}\n", "good")
        box.insert(
            "end",
            t("ui.timing", source=source, detect=f"{detect_ms:.0f}",
              total=f"{total_ms:.0f}") + "\n\n",
            "dim",
        )

        if game in ("gomoku", "go"):
            black = extra.get("black_stones", 0)
            white = extra.get("white_stones", 0)
            box.insert("end", t("ui.stones", black=black, white=white) + "\n")
            if game == "gomoku" and extra.get("winner"):
                box.insert("end", f"★ {extra['win_reason']}\n", "star")
            turn = t("ui.color_black") if (black + white) % 2 == 0 else t("ui.color_white")
            who = t("ui.who_you") if turn == side else t("ui.who_opp")
            box.insert("end", t("ui.turn_move", turn=turn, who=who) + "\n\n")
        # 多帧融合的「不可靠格子」以前算完就丢，界面上看不到任何融合效果
        # fusion's unreliable cells used to be dropped, so no fusion effect reached the UI
        if extra.get("fusion_frames"):
            unsure = extra.get("fusion_unsure") or []
            box.insert("end", t("ui.fusion_frames", n=extra["fusion_frames"]), "dim")
            if unsure:
                box.insert("end", t("ui.fusion_unsure", n=len(unsure)) + "\n", "warn")
            else:
                box.insert("end", t("ui.fusion_ok") + "\n", "good")

        if game in ("xiangqi", "chess"):
            box.insert("end", t("ui.pieces", n=extra.get("piece_count", 0)) + "\n")
            if extra.get("uncertain_cells"):
                box.insert("end", t("ui.uncertain", n=extra["uncertain_cells"]) + "\n", "warn")
            if game == "xiangqi" and getattr(self, "_last_opening", ""):
                box.insert("end", self._last_opening + "\n")
            if state.fen:
                box.insert("end", f"\n{state.fen}\n", "dim")
            box.insert("end", "\n")
        elif game == "mahjong_soul":
            hand = extra.get("hand") or []
            melds = extra.get("melds") or []
            dora = extra.get("dora") or []
            box.insert("end", t("ui.hand_count", n=len(hand)) + "\n")
            box.insert("end", " ".join(hand) + "\n", "dim")
            if melds:
                box.insert("end", t("ui.melds", list=" ".join(melds)) + "\n")
            if dora:
                box.insert("end", t("ui.dora", list=" ".join(dora)) + "\n")
            if "?" in hand:
                box.insert("end", "\n" + t("ui.no_hand_template") + "\n", "warn")
            box.insert("end", "\n")
        elif game == "balatro":
            hand = extra.get("hand") or []
            jokers = extra.get("jokers") or []
            from collections import defaultdict

            from .skill.enhancement import ENHANCE_NAMES

            # 按槽位记的增强，同名牌按出现顺序各取各的，避免互相覆盖
            # buffs are keyed by slot so duplicate cards keep their own, in order of appearance
            enh_queues: dict[str, list[str]] = defaultdict(list)
            for item in extra.get("hand_enhancements") or []:
                enh_queues[item["card"]].append(item["enhance"])

            box.insert("end", t("ui.hand_count", n=len(hand)) + "\n")
            for card in hand:
                queue = enh_queues.get(card)
                kind = queue.pop(0) if queue else None
                if kind:
                    box.insert("end", f" {card}[{ENHANCE_NAMES.get(kind, kind)}]", "good")
                else:
                    box.insert("end", f" {card}", "dim")
            box.insert("end", "\n")
            box.insert("end", "\n" + t("ui.joker_count", n=len(jokers)) + "\n")
            from .skill.balatro import joker_effects

            for info in joker_effects(jokers):
                tag = "good" if info["tier"] in ("S", "A") else "dim"
                box.insert("end", f"  {info['name']}", tag)
                if info["cn"]:
                    box.insert("end", f"（{info['cn']}）")
                box.insert("end", f"：{info['effect']}\n", "dim")
            if "unknown" in hand:
                box.insert("end", "\n" + t("ui.no_hand_template") + "\n", "warn")
            if "unknown" in jokers:
                box.insert(
                    "end", t("ui.no_joker_template") + "\n", "warn"
                )
            known = [c for c in hand if c != "unknown"]
            if len(known) >= 2:
                from .skill.poker import evaluate

                box.insert("end", "\n" + t("ui.current_hand", hand=evaluate(known)["name"]) + "\n")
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
            box.insert("end", t("ui.incomplete") + "\n", "detail")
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
                box.insert("end", t("an.no_suggestion") + "\n", "detail")
                if state.game == "go":
                    box.insert("end", t("an.hint_engine_go") + "\n", "detail")
                elif state.game in ("xiangqi", "chess"):
                    box.insert(
                        "end", t("an.hint_engine_chess") + "\n", "detail"
                    )
        box.configure(state="disabled")

    # ------------------------------------------------------------------ 显示 / display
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
        """把棋盘坐标换成画面像素（在四角之间做双线性插值）。

        Map board coordinates to screen pixels (bilinear interpolation between the four corners).
        """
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
        except Exception as exc:
            logger.debug("恢复局面文本框状态失败（窗口可能正在销毁）: %s", exc)

    # ------------------------------------------------------------------ 其它 / misc
    def _calibrate(self) -> None:
        """手动标定棋盘四角并写回配置。

        两条硬性保护：
        1. 配置读取失败过（``_config_trusted=False``）时**拒绝写回**——否则会把
           读不出来的原文件覆盖成只剩一个 quad，用户其它配置全丢；
        2. 取帧/标定全程包 try——失败时给出原因，而不是留一个没反应的按钮。

        Manually calibrate the four board corners and write them back to the config.

        Two hard rules:
        1. If loading the config failed before (``_config_trusted=False``), refuse to write:
           otherwise an unreadable config file gets overwritten with just a quad and every
           other user setting is lost;
        2. Wrap frame grab and calibration in try: report the reason on failure instead of
           leaving a button that does nothing.
        """
        monitor = self.current_monitor()
        if monitor is None:
            messagebox.showwarning(t("msg.title.hint"), t("msg.no_screen"))
            return

        if not self._config_trusted:
            messagebox.showerror(
                t("msg.title.cannot_save"),
                t("msg.calib_cfg_untrusted", err=self._config_error),
            )
            return

        try:
            with Grabber(backend="auto", region=monitor.rect) as grabber:
                frame = grabber.grab()
        except Exception as exc:
            messagebox.showerror(t("msg.title.calibrate"), t("msg.screenshot_failed", err=exc))
            return
        if frame is None:
            messagebox.showerror(t("msg.title.calibrate"), t("msg.empty_frame"))
            return

        self.status.configure(text=t("status.calibrating"))
        self.root.update_idletasks()

        game = self.current_game()
        if game in BOARD_SHAPES:
            # 棋盘类：点四个角 / board games: click the four corners
            try:
                quad = pick_quad(frame)
            except Exception as exc:
                messagebox.showerror(t("msg.title.calibrate"), t("msg.calib_window_error", err=exc))
                return
            if quad is None:
                self.status.configure(text=t("status.cancelled"))
                return
            self.config["quad"] = quad
        else:
            # 区域类（雀魂/炉石/小丑牌）：逐个框选手牌、牌河等区域。
            # 以前这里无脑调 pick_quad，区域类游戏根本填不出 areas，
            # 于是永远卡在「缺少区域配置」，而提示还让用户去点手动标定。
            # Region games (Mahjong Soul / Hearthstone / Balatro): box the hand, river and other regions
            # one by one. This used to call pick_quad blindly, so region games could never fill in
            # "areas" and stayed stuck on "missing area config" while the hint still said to calibrate.
            areas = dict(self.config.get("areas") or {})
            for key in AREA_KEYS.get(game, ("hand",)):
                try:
                    picked = pick_area(frame, f"{game} / {key}")
                except Exception as exc:
                    messagebox.showerror(t("msg.title.calibrate"), t("msg.calib_window_error", err=exc))
                    return
                if picked is None:
                    # 用户取消了这个区域，保留原值继续问下一个 / user cancelled this region; keep the old value and ask for the next one
                    continue
                areas[key] = picked
            if not areas:
                self.status.configure(text=t("status.cancelled"))
                return
            self.config["areas"] = areas

        try:
            path = save_config(game, self.config)
        except OSError as exc:
            self.status.configure(text=t("status.cancelled"))
            messagebox.showerror(
                t("msg.title.save"), t("msg.calib_not_saved", err=exc)
            )
            return

        self.status.configure(text=t("st.calib_saved", path=path))
        self._append(t("st.calib_done", path=path))

    def _record_baseline(self) -> None:
        if self._last_state is None or self._last_state.game != "balatro":
            messagebox.showinfo(t("msg.title.hint"), t("msg.need_balatro_first"))
            return
        extra = self._last_state.extra or {}
        self._balatro_baseline = {
            "jokers": extra.get("joker_count", 0),
            "hand": extra.get("hand_count", 0),
            "time": datetime.now().strftime("%m-%d %H:%M"),
        }
        self._append(
            t("st.baseline_recorded", jokers=self._balatro_baseline["jokers"],
              hand=self._balatro_baseline["hand"])
        )

    def _save_snapshot(self) -> None:
        """把当前帧 + 标定框存成 PNG，用于排查或留证。

        路径锚定到程序目录而不是当前工作目录：双击 exe 时 CWD 是 exe 所在
        目录，从快捷方式启动时又可能是别处，写到哪里完全不可预期。
        ``cv2.imwrite`` 会失败并返回 False（只读目录、路径非法），必须检查，
        否则会给用户一个假的「已保存」。

        Save the current frame plus the calibration quad as a PNG, for debugging or as evidence.

        Paths are anchored to the program directory, not the current working directory:
        double-clicking the exe makes the CWD the exe folder, while a shortcut may start it
        elsewhere, so the output location would be unpredictable. ``cv2.imwrite`` fails and
        returns False (read-only directory, bad path) and that must be checked, or the user
        gets a false "saved".
        """
        if self._last_frame is None:
            messagebox.showinfo(t("msg.title.hint"), t("msg.need_recognize_first"))
            return

        from .settings import PROJECT_ROOT

        out_dir = PROJECT_ROOT / "tests"
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(t("msg.title.save"), t("msg.mkdir_failed", path=out_dir, err=exc))
            return

        # 精确到毫秒，避免同一秒连点两次互相覆盖 / keep milliseconds so two clicks in the same second do not overwrite each other
        path = out_dir / f"snapshot_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
        canvas = self._last_frame.copy()
        if self._last_quad is not None:
            pts = quad_to_pixels(
                self._last_quad, canvas.shape[1], canvas.shape[0]
            ).astype(np.int32)
            cv2.polylines(canvas, [pts], True, (0, 255, 120), 2)

        ok = False
        try:
            ok = bool(cv2.imwrite(str(path), canvas))
        except Exception as exc:
            messagebox.showerror(t("msg.title.save"), t("msg.imwrite_failed", err=exc))
            return
        if not ok:
            messagebox.showerror(
                t("msg.title.save"),
                t("msg.imwrite_failed_path", path=path),
            )
            return

        self.status.configure(text=t("st.saved", path=path))
        self._append(t("st.snapshot_saved", path=path))

    def on_close(self) -> None:
        """关窗口时把后台资源收干净。

        ``_GO_ENGINE`` 是模块级缓存的 KataGo（子进程或 TCP 连接 + 读线程），
        不关就会在程序退出后继续驻留，反复开关界面会累积多个进程。

        Release background resources when the window closes.

        ``_GO_ENGINE`` is a module-level KataGo cache (child process or TCP connection plus a
        reader thread); left alone it keeps running after the program exits, and opening and
        closing the UI piles up processes.
        """
        self._stop_auto()
        try:
            from .gui_analysis import close_go_engine

            close_go_engine()
        except Exception as exc:
            logger.debug("关闭 KataGo 失败: %s", exc)
        self.root.destroy()



def main() -> int:
    """启动界面：开 DPI 感知 → 建窗口 → 进主循环。

    Start the UI: enable DPI awareness -> build the window -> enter the main loop.
    """
    enable_dpi_awareness()
    import gameread.games  # noqa: F401  注册适配器 / register adapters

    root = tk.Tk()
    try:
        dpi = root.winfo_fpixels("1i")
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception as exc:
        logger.debug("设置 Tk DPI 缩放失败，用默认值: %s", exc)

    app = GameReaderApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
