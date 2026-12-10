"""一键用 Docker 跑 KataGo。

用户点一下，程序自己做：检查 Docker → 构建镜像 → 启动容器 → 填好远程地址。

构建要下载 93MB 权重，所以放在后台线程，进度通过回调抛给界面。

One-click KataGo via Docker. The user clicks once; the program checks Docker, builds the
image, starts the container and fills in the remote address. The build downloads a 93MB
weight file, so it runs on a background thread and reports progress through a callback.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from .settings import RESOURCE_ROOT

logger = logging.getLogger(__name__)

DEFAULT_PORT = 12345
CONTAINER_NAME = "katago-gtp"
IMAGE_NAME = "katago-gtp"


def docker_command() -> str | None:
    """找到 docker 可执行文件；没装返回 None。

    Locate the docker executable; None if it is not installed.
    """
    for name in ("docker", "docker.exe"):
        found = shutil.which(name)
        if found:
            return found
    # Windows 默认安装路径兜底（有时 PATH 没刷新）
    # Fallback to the default Windows install path (PATH is sometimes stale)
    fallback = Path(r"C:\Program Files\Docker\Docker\resources\bin\docker.exe")
    if fallback.exists():
        return str(fallback)
    return None


def docker_available() -> bool:
    """Docker 是否已安装且正在运行。

    Whether Docker is installed and running.
    """
    path = docker_command()
    if not path:
        return False
    try:
        result = subprocess.run(
            [path, "info"], capture_output=True, text=True, timeout=20,
            encoding="utf-8", errors="replace",
        )
        return result.returncode == 0
    except Exception:
        return False


def container_running() -> bool:
    """容器是不是已经在跑了。

    Whether the container is already running.
    """
    path = docker_command()
    if not path:
        return False
    try:
        result = subprocess.run(
            [path, "ps", "--filter", f"name={CONTAINER_NAME}", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace",
        )
        return CONTAINER_NAME in (result.stdout or "")
    except Exception:
        return False


def _run(path: str, args: list[str], log) -> int:
    """跑一条 docker 命令，逐行把输出抛给 log 回调。

    Run one docker command and stream its output line by line to the log callback.
    """
    log("$ docker " + " ".join(args))
    proc = subprocess.Popen(
        [path] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip()
        if text:
            log(text)
    return proc.wait()


def install(log=None) -> tuple[bool, str]:
    """一键安装：构建镜像 + 启动容器。

    返回 ``(成功?, 说明)``。``log`` 是 ``Callable[[str], None]``，
    用于把构建日志实时抛给界面。

    One-click install: build the image and start the container. Returns a success flag
    and a message. ``log`` is ``Callable[[str], None]`` and receives build logs live for
    the UI.
    """
    logs: list[str] = []

    def emit(text: str) -> None:
        """把一行日志记下来，同时转发给界面回调。

        Record one log line and forward it to the UI callback.
        """
        logs.append(text)
        if log is not None:
            try:
                log(text)
            except Exception as exc:
                logger.debug("调用方的日志回调抛异常，忽略: %s", exc)

    path = docker_command()
    if not path:
        return False, "没找到 docker，请先安装 Docker Desktop"

    if not docker_available():
        return False, "Docker 已安装但没启动，请先打开 Docker Desktop"

    if container_running():
        emit("容器已在运行，跳过构建")
        return True, f"容器已在运行，远程地址 127.0.0.1:{DEFAULT_PORT}"
    docker_dir = RESOURCE_ROOT / "docker"
    if not docker_dir.is_dir():
        # 打包后的兜底位置 / Fallback location in a packaged build
        docker_dir = Path(__file__).resolve().parent.parent / "docker"
    if not docker_dir.is_dir():
        return False, "找不到 docker/ 目录（打包时没带上）"

    code = _run(
        path,
        [
            "build",
            "-f", str(docker_dir / "Dockerfile.katago"),
            "-t", IMAGE_NAME,
            str(docker_dir),
        ],
        emit,
    )
    if code != 0:
        return False, f"镜像构建失败（退出码 {code}），看下方日志"

    code = _run(
        path,
        [
            "run", "-d",
            "--name", CONTAINER_NAME,
            # 必须显式绑 127.0.0.1：Docker 的 ``-p 12345:12345`` 默认发布到
            # Bind 127.0.0.1 explicitly: Docker's ``-p 12345:12345`` publishes to
            # 0.0.0.0，而 GTP 协议没有任何鉴权 —— 不写主机地址等于把引擎
            # 0.0.0.0 by default, and GTP has no auth at all -- omitting the host
            # 白送给同一局域网的任何人操作。
            # hands the engine to anyone on the same LAN.
            "-p", f"127.0.0.1:{DEFAULT_PORT}:12345",
            "--restart", "unless-stopped",
            IMAGE_NAME,
        ],
        emit,
    )
    if code != 0:
        return False, f"容器启动失败（退出码 {code}）"

    return True, f"容器已启动，远程地址已填好：127.0.0.1:{DEFAULT_PORT}"
