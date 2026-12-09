# models/ —— 引擎放这里就会被自动发现

程序启动时会扫这个目录，找到的引擎自动启用，不用手动填路径。
（设置里填了路径的话，以设置为准。）

## 目录约定

```
models/
├── katago/                 KataGo（推荐）
│   ├── katago.exe
│   ├── *.bin.gz            神经网络权重
│   └── *gtp*.cfg           GTP 配置
└── mortal/                 Mortal 仓库
```

## 已经放了什么

| 目录 | 内容 | 说明 |
|---|---|---|
| `katago/` | kata.exe (CUDA) + 权重 93MB + 配置 | **CUDA 版**，需要 cuDNN 9.8 |
| `katago-eigen/` | katago.exe (CPU) + 配置 | **CPU 版**，不依赖显卡，慢但能用 |
| `mortal/` | Mortal 仓库 | 需要额外装 Python 依赖 |

自动发现会**优先选 CPU 版**（`katago-eigen`），因为它不依赖 CUDA 运行库，
在任何机器上都能跑。想让 CUDA 版生效，把 `models/katago/katago.exe`
的路径写进设置里即可。

## 为什么 GPU 版跑不起来

KataGo 的 CUDA 版需要 **cuDNN 9.8**，如果系统只装了 CUDA Toolkit 但不含 cuDNN，
启动会直接报 `0xC0000135`（找不到 DLL）。

装 cuDNN 后就能用 GPU 版，速度会快一个数量级（CPU 版走一步要十几秒，
GPU 版通常 1 秒内）。

## 这些文件为什么不进 git

- 权重 93MB、exe 21MB，仓库会变得很臃肿
- 每个人显卡不同，该用哪个版本不一样

所以 `.gitignore` 里排除了 `models/*`，只保留这个说明文件。
