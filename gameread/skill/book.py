"""棋谱库：加载本地整理的开局数据，按当前局面匹配。

象棋的开局数据是可执行的——每个局面都能从初始局面一步步走出来，所以可以
建立「局面 → 开局名 + 第几手 + 下一手常走」的索引。识别出的局面直接查表即可。

五子棋的 26 种开局只整理了名称和分类（RIF 官方图谱没给坐标，不编造），
另外附了一份战术术语表，用于解说。

Opening book: loads locally curated opening data and matches it to the current board.

The xiangqi opening data is executable — every position can be reached from the
start position move by move — so we can index "position -> opening name + move
number + usual next move". A recognised position is then just a table lookup.

For gomoku only the names and categories of the 26 openings are recorded (the
official RIF charts give no coordinates, and we do not invent them), plus a
glossary of tactical terms for commentary.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "data"
START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"


def parse_fen(fen: str) -> list[list[str]]:
    """把象棋 FEN 的盘面段解析成 10×9 的二维列表（空位为 ``"."``）。

    非法输入（空串、只有空白、行数/列数不对）返回空列表——以前空串会让
    ``fen.split()[0]`` 抛 ``IndexError``，而这个函数是从画面识别结果里被调用的，
    一个识别失败就能把整条分析链路炸掉。

    Parse the board part of a xiangqi FEN into a 10x9 grid (empty squares are ``"."``).

    Invalid input (empty string, whitespace only, wrong row/column count) returns
    an empty list. An empty string used to make ``fen.split()[0]`` raise
    ``IndexError``, and this function is called on screen-recognition output, so a
    single failed read could take down the whole analysis chain.
    """
    if not fen or not fen.strip():
        return []

    board: list[list[str]] = []
    for row in fen.split()[0].split("/"):
        line: list[str] = []
        for ch in row:
            if ch.isdigit():
                line.extend(["."] * int(ch))
            else:
                line.append(ch)
        board.append(line)

    # 只接受标准象棋盘面：10 行、每行 9 列。其它形状说明上游数据有问题， / only a standard 10x9 board is valid; other shapes mean bad upstream data
    # 与其返回一个永远匹配不上的键，不如明确返回空。 / so return empty rather than a key that can never match
    if len(board) != 10 or any(len(line) != 9 for line in board):
        return []
    return board


def _board_key(board: list[list[str]]) -> str:
    return "".join("".join(row) for row in board)


def _load_json(name: str) -> dict:
    path = DATA_DIR / name
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class XiangqiBook:
    """象棋开局库。

    Xiangqi opening book.
    """

    def __init__(self) -> None:
        """用建好的索引对象初始化。

        Build the instance from the prepared index objects.
        """
        data = _load_json("xiangqi_openings.json")
        self.coord_note: str = data.get("coord_note", "")
        self.openings: list[dict[str, Any]] = data.get("openings", [])
        self._index: dict[str, dict] = {}
        self._build()

    def _build(self) -> None:
        start = parse_fen(START_FEN)
        for opening in self.openings:
            board = [row[:] for row in start]
            for step, move in enumerate(opening["moves"]):
                r0, c0 = move["from"]
                r1, c1 = move["to"]
                board[r1][c1] = board[r0][c0]
                board[r0][c0] = "."
                key = _board_key(board)
                next_move = (
                    opening["moves"][step + 1]["cn"]
                    if step + 1 < len(opening["moves"])
                    else None
                )
                candidate = {
                    "id": opening["id"],
                    "name": opening["name"],
                    "category": opening.get("category", ""),
                    "level": opening.get("level", ""),
                    "idea": opening.get("idea", ""),
                    "step": step + 1,
                    "total": len(opening["moves"]),
                    "last_move": move["cn"],
                    "next_move": next_move,
                }
                # 开局共享前缀很常见（比如「顺炮」和「列炮」第一手都是中炮）， / shared prefixes are common (Shunpao and Liepao share the same first move)
                # 所以一个局面可能对应多个开局，全部留下 / so one position may map to several openings; keep them all
                self._index.setdefault(key, []).append(candidate)

    def identify(self, board: list[list[str]]) -> dict | None:
        """按 FEN 查局面，返回它属于哪个开局/套路；查不到返回 None。

        Look the position up by FEN and return the opening/line it belongs to,
        or None when there is no match.
        """
        if not board or len(board) != 10 or any(len(row) != 9 for row in board):
            return None
        candidates = self._index.get(_board_key(board))
        if not candidates:
            return None
        deepest = max(c["step"] for c in candidates)
        best = [c for c in candidates if c["step"] == deepest]
        result = dict(best[0])
        if len(best) > 1:
            result["alternatives"] = [c["name"] for c in best[1:]]
        return result

    def candidates_for(self, board: list[list[str]]) -> list[dict]:
        """这个局面可能属于哪些开局（按步数从深到浅）。

        Which openings this position may belong to, deepest move first.
        """
        if not board:
            return []
        items = self._index.get(_board_key(board), [])
        return sorted(items, key=lambda c: -c["step"])

    def categories(self) -> dict[str, list[str]]:
        """所有分类名。

        Every category name, mapped to the openings under it.
        """
        out: dict[str, list[str]] = {}
        for opening in self.openings:
            out.setdefault(opening.get("category", "其它"), []).append(opening["name"])
        return out

    def describe(self, board: list[list[str]]) -> str:
        """把开局名翻译成一段可读说明。

        Turn the opening name into one readable sentence.
        """
        info = self.identify(board)
        if not info:
            return ""
        text = f"开局：{info['name']}（第 {info['step']} 手，{info['last_move']}）"
        if info.get("alternatives"):
            text += f" 或 {'/'.join(info['alternatives'])}"
        if info.get("next_move"):
            text += f"，常见的下一手是 {info['next_move']}"
        if info.get("idea"):
            text += f"。{info['idea']}"
        return text


class GomokuBook:
    """五子棋开局与战术术语。

    Gomoku openings and tactical terms.
    """

    def __init__(self) -> None:
        """用数据和索引初始化。

        Initialize from the data files and the lookup index.
        """
        data = _load_json("gomoku_openings.json")
        self.rule_note: str = data.get("rule_note", "")
        self.openings: list[dict[str, Any]] = data.get("openings", [])
        self.tactics: list[dict[str, str]] = data.get("tactics", [])

    def by_type(self, kind: str) -> list[dict]:
        """按类型筛出条目。

        Filter the entries by their type field.
        """
        return [o for o in self.openings if o.get("type") == kind]

    def find(self, name: str) -> dict | None:
        """按局面键精确查找。

        Look up an opening by its name, in Chinese or English.
        """
        for opening in self.openings:
            if name in (opening.get("name"), opening.get("en")):
                return opening
        return None

    def tactic(self, term: str) -> str:
        """按局面给出战术提示。

        Return the tactical hint for one term.
        """
        for item in self.tactics:
            if item["term"] == term:
                return item["desc"]
        return ""


_xiangqi: XiangqiBook | None = None
_gomoku: GomokuBook | None = None


def xiangqi_book() -> XiangqiBook:
    """中国象棋开局库（从 skill/data/xiangqi_openings.json 加载）。

    Shared xiangqi opening book, loaded from skill/data/xiangqi_openings.json.
    """
    global _xiangqi
    if _xiangqi is None:
        _xiangqi = XiangqiBook()
    return _xiangqi


def gomoku_book() -> GomokuBook:
    """五子棋开局库（从 skill/data/gomoku_openings.json 加载）。

    Shared gomoku opening book, loaded from skill/data/gomoku_openings.json.
    """
    global _gomoku
    if _gomoku is None:
        _gomoku = GomokuBook()
    return _gomoku
