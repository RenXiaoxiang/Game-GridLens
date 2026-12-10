"""解说层：把「局面 + 事件」翻译成中文解读和建议。

三层，逐级降级，任何一层不可用都不影响出话：

1. **规则层**（永远可用）：子力、手牌、牌河这些事实，加上事件的文字描述。
2. **引擎层**（可选）：装了 Pikafish / Stockfish 就给最佳着法和形势分。
3. **LLM 层**（可选）：把上面两层的结果压成 2~3 句自然语言解说。

设计原则：解说只描述**已识别到的信息**，不允许 LLM 编造局面。

Commentary layer: turn a position plus its events into Chinese commentary and advice.
Three tiers degrade gracefully: rules (always available: material, hands, discards, plus
the event text), engine (optional Pikafish / Stockfish best move and score), and LLM
(optional 2-3 natural sentences). By design commentary only describes what was
recognized -- the LLM must never invent a position.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .engines import UciEngine, format_score
from .timeline import Event

# 子力价值（象棋子 / 国际象棋兵） / Piece values (xiangqi pieces / chess pieces)
_PIECE_VALUE = {
    "xiangqi": {"K": 0, "A": 2, "B": 2, "N": 4, "R": 9, "C": 4.5, "P": 1},
    "chess": {"K": 0, "Q": 9, "R": 5, "B": 3, "N": 3, "P": 1},
}
_CN_PIECE = {
    "xiangqi": {
        "red": {"K": "帅", "A": "仕", "B": "相", "N": "马", "R": "车", "C": "炮", "P": "兵"},
        "black": {"K": "将", "A": "士", "B": "象", "N": "马", "R": "车", "C": "炮", "P": "卒"},
    },
    "chess": {
        "red": {"K": "王", "Q": "后", "R": "车", "B": "象", "N": "马", "P": "兵"},
        "black": {"K": "王", "Q": "后", "R": "车", "B": "象", "N": "马", "P": "兵"},
    },
}


@dataclass
class Commentary:
    """一次解说的结果：正文 + 分条要点 + 引擎数据。

    The result of one commentary pass: body text, bullet points and engine data.
    """

    text: str
    bullets: list[str] = field(default_factory=list)
    engine: dict | None = None
    source: str = "rule"  # rule / engine / llm

    def to_dict(self) -> dict[str, Any]:
        """转成可 JSON 序列化的字典。

        Convert to a JSON-serializable dict.
        """
        return {
            "text": self.text,
            "bullets": self.bullets,
            "engine": self.engine,
            "source": self.source,
        }


# --------------------------------------------------------------------- LLM
class LLMClient:
    """OpenAI 兼容的 /v1/chat/completions，本地 Ollama 也能直接用。

    OpenAI-compatible /v1/chat/completions; a local Ollama works as-is.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434/v1",
        model: str = "qwen2.5:7b",
        api_key: str = "ollama",
        timeout: float = 60.0,
    ):
        """默认指向本地 Ollama，任何 OpenAI 兼容接口都能用。

        Defaults to local Ollama; any OpenAI-compatible endpoint will do.
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, system: str, user: str) -> str | None:
        """发一次对话请求，返回回复正文；连不上或解析失败返回 None。

        Send one chat request and return the reply text; None if unreachable or
        unparsable.
        """
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
            "max_tokens": 400,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, KeyError, TimeoutError, json.JSONDecodeError):
            return None


# ------------------------------------------------------------------- 解说器 / Coach
class Coach:
    """解说器：规则 → 引擎 → LLM，三级逐级增强，任何一级不可用都能出话。

    设计上只描述「已识别到的信息」，不允许 LLM 编造未提供的牌面或走法。

    Coach: rules, then engine, then LLM -- each tier adds detail and any tier can be
    missing. By design it only describes recognized facts; the LLM may not invent cards
    or moves that were not provided.
    """
    def __init__(
        self,
        game: str,
        engine_path: str | None = None,
        engine_options: dict | None = None,
        depth: int = 12,
        llm: LLMClient | None = None,
    ):
        """``engine_path`` 给了才启动引擎；引擎起不来只记错误、不影响规则解说。

        The engine starts only when ``engine_path`` is given; a failure is recorded but
        never blocks rule commentary.
        """
        self.game = game
        self._llm_unavailable = False
        self.depth = int(depth)
        self.llm = llm
        self.engine: UciEngine | None = None
        self.engine_error: str | None = None
        if engine_path:
            try:
                self.engine = UciEngine(engine_path, options=engine_options)
            except Exception as exc:  # 引擎起不来不该拖垮解说 / keep commentary alive
                self.engine_error = str(exc)

    # ------------------------------------------------------------------ 对外 / Public API
    def analyze(self, state, event: Event | None = None) -> Commentary:
        """给一个局面出解说：先跑规则和引擎拿硬数据，再让 LLM 组织语言。

        Comment on one position: run rules and engine for hard facts, then let the LLM
        shape the wording.
        """
        bullets: list[str] = []
        engine_result: dict | None = None

        # 轮次：配置里的 turn 是静态的，用「上一手是谁走的棋子」推出来更准
        # Turn: config's turn is static, so infer it from the last piece moved
        turn = state.turn
        piece = (event.payload.get("piece") if event else None) or ""
        if isinstance(piece, str) and len(piece) == 1 and piece.isalpha():
            turn = "b" if piece.isupper() else "w"

        if state.board and self.game in _PIECE_VALUE:
            bullets.append(self._material_line(state, turn))
            engine_result = self._engine_line(state, turn, bullets)

        overview = self._overview(state)
        if overview:
            bullets.insert(0, overview)
        if event is not None:
            bullets.append(f"刚刚：{event.detail}")

        text = "".join(f"· {line}\n" for line in bullets).strip()
        if not text:
            # 空盘、未开局、或识别不到有效内容时，至少给一句，别输出空字符串
            # Empty board, game not started, or nothing recognized: say one line rather than output an empty string
            text = "· 当前画面没有可解读的局势（可能是空盘或对局还没开始）。"
        result = Commentary(text=text, bullets=bullets, engine=engine_result, source="rule")

        if self.llm is not None:
            polished = self._polish(state, event, bullets, engine_result)
            if polished:
                result.text = polished
                result.source = "llm"
        return result

    # ------------------------------------------------------------- 规则描述
    # Rule-based description
    def _overview(self, state) -> str:
        if self.game == "mahjong_soul":
            hand = state.extra.get("hand") or []
            melds = state.extra.get("melds") or []
            dora = state.extra.get("dora") or []
            parts = [f"手牌 {len(hand)} 张：{' '.join(hand) if hand else '未识别'}"]
            if melds:
                parts.append(f"副露：{' '.join(melds)}")
            if dora:
                parts.append(f"宝牌指示：{' '.join(dora)}")
            return "；".join(parts)

        if self.game == "hearthstone":
            hand = state.extra.get("hand") or []
            minions = state.extra.get("minions") or []
            heroes = state.extra.get("heroes") or {}
            mana = state.extra.get("mana")
            parts = [f"手牌 {len(hand)} 张", f"场面随从 {len(minions)} 个"]
            if heroes:
                parts.append(
                    "血量：" + "，".join(f"{k}={v}" for k, v in heroes.items() if v is not None)
                )
            if mana is not None:
                parts.append(f"法力 {mana}")
            return "；".join(parts)

        if self.game == "go":
            b = state.extra.get("black_stones", 0)
            w = state.extra.get("white_stones", 0)
            return f"盘面黑 {b} 子、白 {w} 子（子数差 {b - w:+d}）"

        return ""

    def _material_line(self, state, turn: str | None = None) -> str:
        values = _PIECE_VALUE[self.game]
        names = _CN_PIECE[self.game]
        red_name, black_name = names["red"], names["black"]
        red_value = black_value = 0.0
        red_count: dict[str, int] = {}
        black_count: dict[str, int] = {}
        for row in state.board:
            for cell in row:
                if cell == ".":
                    continue
                upper = cell.upper()
                if upper not in values:
                    continue
                is_red = cell.isupper()
                value = values[upper]
                if is_red:
                    red_value += value
                    red_count[upper] = red_count.get(upper, 0) + 1
                else:
                    black_value += value
                    black_count[upper] = black_count.get(upper, 0) + 1

        diff = red_value - black_value
        if abs(diff) < 0.1:
            balance = "双方子力相当"
        elif diff > 0:
            balance = f"红方多 {diff:.1f} 分"
        else:
            balance = f"黑方多 {-diff:.1f} 分"

        red_desc = "、".join(f"{red_name.get(k, k)}×{v}" for k, v in sorted(red_count.items()))
        black_desc = "、".join(
            f"{black_name.get(k, k)}×{v}" for k, v in sorted(black_count.items())
        )
        if turn == "w":
            turn_text = "轮红方"
        elif turn == "b":
            turn_text = "轮黑方"
        else:
            turn_text = "轮到谁未知"
        return f"{balance}；{turn_text}。红：{red_desc or '无'}；黑：{black_desc or '无'}"

    def _engine_line(self, state, turn: str | None, bullets: list[str]) -> dict | None:
        if self.engine is None or not state.fen:
            return None
        fen = state.fen
        if turn:
            fields = fen.split()
            if len(fields) >= 2 and fields[1] in ("w", "b"):
                fields[1] = turn
                fen = " ".join(fields)
        try:
            result = self.engine.evaluate(fen, depth=self.depth)
        except Exception as exc:
            bullets.append(f"引擎调用失败：{exc}")
            return None
        if not result:
            return None
        perspective = "红方" if turn == "w" else "黑方" if turn == "b" else "先手方"
        bullets.append(
            f"引擎建议：{result['bestmove']}，{format_score(result, perspective)}"
        )
        if result.get("pv"):
            bullets.append(f"推荐后续：{' '.join(result['pv'][:5])}")
        return result

    # ------------------------------------------------------------------ LLM
    def _polish(self, state, event, bullets, engine_result) -> str | None:
        assert self.llm is not None
        if self._llm_unavailable:
            return None

        facts = "\n".join(f"- {b}" for b in bullets)
        system = (
            "你是一名棋牌解说。只根据用户给出的事实解说，不要编造任何未提供的"
            "牌面、棋子或走法。用 2~3 句简体中文，先讲局势，再给一条可执行的建议。"
            "语气像在给人复盘，不要用表格和标题。"
        )
        user = (
            f"游戏：{self.game}\n"
            f"已识别事实：\n{facts}\n"
            f"局面字符串：{state.fen or '（无）'}\n"
            "请给出解说和建议。"
        )
        text = self.llm.chat(system, user)
        if text is None and not self._llm_unavailable:
            # 只提示一次，之后静默回退，避免每帧刷屏
            # Warn once, then fall back silently so it does not spam every frame
            self._llm_unavailable = True
            print(
                "提示：LLM 服务连不上，已改用规则解说（不影响任何分析结果）。\n"
                f"      当前地址：{self.llm.base_url}\n"
                "      如需 LLM：装 Ollama 并 `ollama pull qwen2.5:7b`，"
                "或用 --llm-url 指向其他 OpenAI 兼容服务。",
                file=sys.stderr,
            )
        return text

    def close(self) -> None:
        """关掉引擎子进程。可重复调用。

        Stop the engine subprocess. Safe to call more than once.
        """
        if self.engine is not None:
            self.engine.close()
            self.engine = None
