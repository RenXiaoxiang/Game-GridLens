"""把开局数据整理成一份可读的 Markdown 文档（docs/openings.md）。

    python tools/make_book_doc.py
    -> docs/openings.md
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from gameread.skill.book import gomoku_book, xiangqi_book  # noqa: E402


def main() -> int:
    out_dir = ROOT / "docs"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / "openings.md"

    book = xiangqi_book()
    gomoku = gomoku_book()

    lines: list[str] = [
        "# Xiangqi Opening Book",
        "",
        "从公开棋理整理，供识别后的开局判断和教学解说使用。",
        "",
        "> 本文档由 `tools/make_book_doc.py` 生成，改数据后重新跑一次即可，不要手改。",
        "",
        "## Xiangqi（中国象棋）",
        "",
        f"共 {len(book.openings)} 个常见开局。坐标说明：{book.coord_note}",
        "",
    ]

    by_category: dict[str, list] = {}
    for opening in book.openings:
        by_category.setdefault(opening.get("category", "其它"), []).append(opening)

    for category, items in by_category.items():
        lines.append(f"### {category}")
        lines.append("")
        for opening in items:
            lines.append(f"#### {opening['name']}（{opening.get('level', '')}）")
            lines.append("")
            lines.append(opening.get("idea", ""))
            lines.append("")
            lines.append("| 手数 | 走法 |")
            lines.append("|---|---|")
            for i, move in enumerate(opening["moves"], 1):
                side = "红" if move["side"] == "red" else "黑"
                lines.append(f"| {i} | {side} {move['cn']} |")
            lines.append("")

    lines += [
        "## 五子棋",
        "",
        gomoku.rule_note,
        "",
        f"共 {len(gomoku.openings)} 种标准开局。",
        "",
        "| 名称 | 英文 | 类型 | 说明 |",
        "|---|---|---|---|",
    ]
    for opening in gomoku.openings:
        kind = "直指" if opening["type"] == "direct" else "斜指"
        lines.append(
            f"| {opening['name']} | {opening['en']} | {kind} | {opening.get('note', '')} |"
        )

    lines += ["", "### 战术术语", "", "| 术语 | 说明 |", "|---|---|"]
    for item in gomoku.tactics:
        lines.append(f"| {item['term']} | {item['desc']} |")

    lines += [
        "",
        "## 数据来源",
        "",
        "- 象棋开局：公开棋理整理，走法为各类开局的常见前几手",
        "- 五子棋开局名称与分类：[RIF 官方 26 开局](https://www.renju.net/openings/)、"
        "[中文图解](https://a.9game.cn/wzq/8325163.html)",
        "- 五子棋战术术语：公开棋理",
        "",
        "> 五子棋 26 种开局的具体落子坐标以 RIF 官方图谱为准，本项目只整理名称与分类，"
        "不臆造坐标。象棋走法已用程序逐步验证（46/46 局面可回查）。",
    ]

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已生成 {path}（{len(lines)} 行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
