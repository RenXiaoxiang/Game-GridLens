# 真实截图回归

把真实游戏截图放进这个目录，`python tools/real_test.py` 会自动跑识别并出报告。

## 命名规则

```
{适配器名}_{序号}.{png|jpg}
```

例如：

```
gomoku_1.png       五子棋
go_1.png           围棋
xiangqi_1.png      中国象棋
chess_1.png        国际象棋
mahjong_soul_1.png 雀魂
hearthstone_1.png  炉石
balatro_1.png      小丑牌
```

序号随意，能区分就行。

## 可选：写期望结果

同目录放一个 `expected.json`，声明每张图应该识别出什么：

```json
{
  "gomoku_1.png": {"pieces": 9, "ok": true},
  "xiangqi_1.png": {"pieces": 32, "ok": true},
  "balatro_1.png": {"hand": 8, "jokers": 3}
}
```

不写也能跑，只是报告里只显示「识别成功/失败」；写了就能对照期望，直接看出对错。

## 为什么要真实截图

`tools/selftest.py` 用的全是程序画的图，能保证算法正确，但证明不了**真实 UI 下能不能用**。
真实截图能暴露：主题色差异、字体、抗锯齿、窗口边框、UI 遮挡这些问题。

## 注意

- 截图时保持游戏窗口大小固定，和标定时的比例一致
- 图里不要有敏感信息（账号名、聊天框），这些会随报告一起出现在本地
- 这个目录在 `.gitignore` 里，不会被提交
