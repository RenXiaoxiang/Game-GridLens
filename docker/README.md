# 用 Docker 跑 KataGo

宿主不用装 CUDA、cuDNN、KataGo，只要装 Docker。项目通过 TCP 连容器里的引擎。

## 前提

- 装了 Docker Desktop（Windows 需要开启 WSL2）
- 大概 500MB 磁盘（镜像）+ 93MB 权重

## 启动

```bash
cd docker
docker compose up -d --build
```

第一次构建要下载 KataGo 和 93MB 权重，约 3~5 分钟。

验证容器在跑：

```bash
docker logs katago-gtp
```

## 让项目连它

在「设置」里把 KataGo 路径留空，改用远程地址。或者直接改
`configs/engines.json`：

```json
{
  "katago_remote": "127.0.0.1:12345"
}
```

项目会用 `GtpEngine(remote=("127.0.0.1", 12345))` 连过去。

## 为什么用 socat

KataGo 的 GTP 接口是 **stdin/stdout**，不是网络协议。容器里用 socat 做一层桥：

```
宿主 TCP:12345  →  socat  →  katago 的 stdin/stdout
```

不加 `fork`，一次只服务一个客户端——这样权重只加载一次。多人同时用需要改成分析模式
（KataGo 的 `analysis` 子命令支持 JSON over HTTP），那是另一套接口。

## 想要 GPU 加速？

CPU 版每步约 12 秒，GPU 版 0.3 秒。要 GPU 需要三样东西同时满足：

1. 宿主装了 NVIDIA 驱动
2. 装了 `nvidia-container-toolkit`
3. 镜像基于 `nvidia/cuda` 并下载 cuda 版 KataGo

改 `Dockerfile.katago`：

```dockerfile
FROM nvidia/cuda:12.8.1-runtime-ubuntu22.04
# 下载 cuda 版：
# katago-v1.18.2-cuda12.8-cudnn9.8.0-linux-x64.zip
```

运行：

```bash
docker run -d --gpus all -p 12345:12345 katago-gtp
```

**提醒**：`nvidia-container-toolkit` 在 Windows 上安装比直接装 CUDA 还麻烦。
如果你只是自己用，**本地装 CUDA 版（0.34s/步）反而更省事**。

Docker 的真正价值在于：给那些「不想装任何东西」的用户，提供一个
`docker compose up` 就能用的选择。

## 常见问题

**连不上**
```bash
docker ps                       # 容器在跑吗
docker logs katago-gtp          # 有报错吗
curl -v telnet://127.0.0.1:12345
```

**太慢**
CPU 版 19×19 每步约 12 秒，这是正常的。降低 `default_gtp.cfg` 里的
`maxVisits` 可以快一些，代价是棋力下降。
