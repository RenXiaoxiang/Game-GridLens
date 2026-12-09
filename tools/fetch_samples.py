"""抓一些公开的游戏画面/棋盘图，用来测真实场景的识别率。

    python tools/fetch_samples.py            # 抓图到 tests/real/
    python tools/real_test.py                # 跑识别，出报告

只用作本地测试，抓到的图不随项目分发。
"""

from __future__ import annotations

import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "real"

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

KEYWORDS = {
    "gomoku": "gomoku game board screenshot",
    "go": "go game board screenshot computer",
    "xiangqi": "xiangqi game screenshot board",
    "chess": "chess game screenshot board",
    "mahjong_soul": "mahjong souls game screenshot",
    "hearthstone": "hearthstone gameplay screenshot",
    "balatro": "balatro game screenshot",
}

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def search(query: str, want: int = 4) -> list[str]:
    url = "https://cn.bing.com/images/search?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
    except Exception as exc:
        print(f"  搜索失败：{exc}")
        return []
    urls = re.findall(r'murl&quot;:&quot;(https?://[^&]+)', html)
    seen, out = set(), []
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        out.append(u)
        if len(out) >= want:
            break
    return out


def download(url: str, path: Path) -> bool:
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Referer": "https://cn.bing.com/"}
    )
    try:
        data = urllib.request.urlopen(req, timeout=20).read()
    except Exception as exc:
        print(f"  下载失败：{type(exc).__name__}")
        return False
    if len(data) < 8000:
        return False
    path.write_bytes(data)
    return True


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for game, query in KEYWORDS.items():
        print(f"[{game}] {query}")
        urls = search(query, want=5)
        saved = 0
        for i, url in enumerate(urls):
            ext = ".png" if url.lower().split("?")[0].endswith(".png") else ".jpg"
            path = OUT / f"{game}_{i}{ext}"
            if download(url, path):
                saved += 1
                print(f"  saved {path.name} ({path.stat().st_size // 1024} KB)")
        total += saved
    print(f"\n共保存 {total} 张到 {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
