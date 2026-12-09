# 模板目录

这里的图片就是识别用的"标准答案"。**文件名（不含扩展名）就是输出标签。**

| 目录 | 命名规则 | 需要几张 |
|---|---|---|
| `xiangqi/` | `rK rA rB rN rR rC rP` + `bk ba bb bn br bc bp` | 14 |
| `chess/` | `wK wQ wR wB wN wP` + `bK bQ bR bB bN bP` | 12 |
| `mahjong/` | `1m..9m` `1p..9p` `1s..9s` `1z..7z`（+ 赤 `0m 0p 0s`） | 34（+3） |
| `hearthstone/` | 任意，例如 `CS2_029.png` | 看你要认多少张卡 |
| `balatro/` | 点数+花色，例如 `AS.png`（黑桃A）、`TH.png`（红心10）、`9C.png`（梅花9） | 52 张（+ 小丑牌） |
| `go/` | 不需要 | 0 |

要点：

1. 棋子/牌的截图要**紧贴边缘**，同一游戏里尺寸保持一致
2. 尺寸不用和屏幕完全一样，程序会 resize
3. 先跑 `--save out.png` 确认切分区域对了，再截模板
4. 缺模板不会崩，会输出 `?` 并在 `errors` 里报数量
