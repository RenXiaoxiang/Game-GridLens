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
| `katago-cuda13/` | katago.exe (CUDA 13.2) + 配置 | **最快**，需要 CUDA 13 + cuDNN 9.x |
| `katago-opencl/` | katago.exe (OpenCL) + 配置 | 通用，任何显卡驱动都能跑 |
| `katago-eigen/` | katago.exe (CPU) + 配置 | 零依赖，最慢 |
| `katago/` | katago.exe (CUDA 12.8) + 权重 | 需要 CUDA 12，一般用不上 |
| `mortal/` | Mortal 源码 | 需要 Rust 工具链编译 |

自动发现按 **CUDA 13 > OpenCL > CPU** 的顺序试，选第一个能跑的。

实测速度（19×19）：

| 版本 | 启动 | 每步 |
|---|---|---|
| CUDA 13 | 1.9s | **0.34s** |
| OpenCL | 40s | 0.6s |
| CPU | 2.4s | 12.7s |

## 关于 CUDA 版本的选择

KataGo 的 CUDA 版和 NVIDIA 的 CUDA 版本必须**匹配编译**：

- `katago`（v1.18.2 cuda12.8）→ 需要 `cublas64_12.dll`、`cudart64_12.dll`
- `katago-cuda13`（v1.18.2 cuda13.2）→ 需要 `cublas64_13.dll`、`cudart64_13.dll`

装了 CUDA 13 却用 cuda12.8 那个版本，会报 `0xC0000135`（找不到 DLL）。
这就是为什么这里放了两个 CUDA 版本——按你机器上实际装的 CUDA 选。

## 这些文件为什么不进 git

- 权重 93MB、每个 exe 20MB 左右，仓库会变得很臃肿
- 每个人显卡不同，该用哪个版本不一样

所以 `.gitignore` 里排除了 `models/*`，只保留这个说明文件。
