"""安全与数据安全回归测试。

覆盖本轮修的四个问题，每条都尽量造出「会真的出错」的场景：

1. ``save_config`` 原子写入：序列化失败时原文件不能被破坏、不留 .tmp
2. ``probe_exe`` 拒绝执行项目目录外的可执行文件（堵住配置注入执行）
3. ``downloader`` 的完整性校验：小文件/非 gzip/大小不符都必须拒绝
4. Docker 端口必须绑 127.0.0.1，不能发布到 0.0.0.0
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import gameread.config as config_mod  # noqa: E402
import gameread.probe as probe_mod  # noqa: E402
from gameread import docker_engine, downloader  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


# ------------------------------------------------------- save_config 原子写入
def test_save_config_atomic() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "game.json"

        # 先写一份「用户原配置」 / write the user's original config first
        original = {"quad": [[0, 0]], "areas": {"hand": {"x": 0.1}}, "custom": 42}
        config_mod.save_config(target, original)
        check("保存: 正常写入", json.loads(target.read_text(encoding="utf-8")) == original)
        check("保存: 不残留 .tmp", not list(Path(tmp).glob("*.tmp")))

        # 再写一份不可序列化的对象：必须抛错，且原文件保持完好 / write an unserializable object: it must raise, leaving the original file intact
        try:
            config_mod.save_config(target, {"bad": object()})
            raised = False
        except TypeError:
            raised = True
        except Exception:
            raised = True
        check("保存: 序列化失败会报错", raised)
        check(
            "保存: 失败后原文件内容未被破坏",
            json.loads(target.read_text(encoding="utf-8")) == original,
        )
        check("保存: 失败后不留 .tmp", not list(Path(tmp).glob("*.tmp")))

        # 覆盖写要真的换掉内容 / an overwrite must really replace the content
        config_mod.save_config(target, {"quad": [[1, 1]]})
        check(
            "保存: 覆盖写生效",
            json.loads(target.read_text(encoding="utf-8")) == {"quad": [[1, 1]]},
        )


# ------------------------------------------------ probe_exe 拒绝目录外可执行文件
def test_probe_rejects_outside() -> None:
    escape = ROOT / ".." / ".." / "Windows" / "System32" / "calc.exe"
    ok, reason = probe_mod.probe_exe(escape)
    check("probe: 拒绝 .. 逃逸的路径", not ok and "项目目录" in reason, reason)

    outside = Path(tempfile.gettempdir()) / "not_ours.exe"
    ok, reason = probe_mod.probe_exe(outside)
    check("probe: 拒绝系统临时目录下的程序", not ok and "项目目录" in reason, reason)

    inside_missing = ROOT / "models" / "__definitely_not_here__.exe"
    ok, reason = probe_mod.probe_exe(inside_missing)
    check("probe: 目录内但不存在的文件给明确原因", not ok and "不存在" in reason, reason)

    check(
        "probe: _within 判定正确",
        probe_mod._within(ROOT / "models", ROOT)
        and not probe_mod._within(ROOT / "..", ROOT),
    )


# ------------------------------------------------------ downloader 完整性校验
def test_downloader_checks() -> None:
    check(
        "权重: 期望大小判断通过真实值",
        downloader._size_ok(downloader.WEIGHT_SIZE),
    )
    check(
        "权重: 拒绝 2MB 的半截文件",
        not downloader._size_ok(2 * 1024 * 1024),
    )
    check(
        "权重: 拒绝 0 字节",
        not downloader._size_ok(0),
    )
    # 旧常量的错误值（93.36MB）现在应当已经偏离真实值，仍然能通过 2% 容差吗？ / the old 93.36MB constant should now be off: can it still pass the 2% tolerance?
    # 不能——这正是它以前失效的原因，这里断言容差是有意义的区间
    check(
        "权重: 容差区间合理（±2%）",
        downloader.WEIGHT_SIZE * 0.02 > 1_000_000,
        f"{downloader.WEIGHT_SIZE * 0.02:,.0f} 字节",
    )

    with tempfile.TemporaryDirectory() as tmp:
        garbage = Path(tmp) / "garbage.bin.gz"
        garbage.write_bytes(b"not a gzip at all" * 1000)
        check("权重: 非 gzip 内容被识别", not downloader._looks_like_gzip(garbage))

        empty = Path(tmp) / "empty.bin.gz"
        empty.write_bytes(b"")
        check("权重: 空文件被识别", not downloader._looks_like_gzip(empty))

        # 真 gzip 应通过 / a real gzip must pass
        import gzip as _gzip

        real = Path(tmp) / "real.bin.gz"
        with _gzip.open(real, "wb") as fh:
            fh.write(b"payload" * 100)
        check("权重: 合法 gzip 通过", downloader._looks_like_gzip(real))

    check("权重: 摘要配置格式合法", (
        downloader.WEIGHT_SHA256 == ""
        or (len(downloader.WEIGHT_SHA256) == 64
            and all(c in "0123456789abcdef" for c in downloader.WEIGHT_SHA256.lower()))
    ), downloader.WEIGHT_SHA256[:16] + "…")


# ------------------------------------------------------------ Docker 端口绑定 / Docker port binding
def test_docker_port() -> None:
    captured: list[list[str]] = []

    def fake_run(path, args, log):
        captured.append(list(args))
        return 0

    original_run = docker_engine._run
    original_avail = docker_engine.docker_available
    original_running = docker_engine.container_running
    original_cmd = docker_engine.docker_command
    try:
        docker_engine._run = fake_run
        docker_engine.docker_available = lambda: True
        docker_engine.container_running = lambda: False
        docker_engine.docker_command = lambda: "docker"
        docker_engine.install()
    finally:
        docker_engine._run = original_run
        docker_engine.docker_available = original_avail
        docker_engine.container_running = original_running
        docker_engine.docker_command = original_cmd

    run_args = next((a for a in captured if a and a[0] == "run"), None)
    check("docker: 确实执行了 run", run_args is not None, str(captured))

    if run_args:
        # 找到 -p 后面的值 / find the value after -p
        port_spec = ""
        for i, token in enumerate(run_args):
            if token == "-p" and i + 1 < len(run_args):
                port_spec = run_args[i + 1]
                break
        check(
            "docker: 端口绑定到 127.0.0.1（不是 0.0.0.0）",
            port_spec.startswith("127.0.0.1:"),
            port_spec or "（没找到 -p）",
        )
        check(
            "docker: 不再使用裸端口写法",
            port_spec != f"{docker_engine.DEFAULT_PORT}:12345",
            port_spec,
        )


def main() -> int:
    test_save_config_atomic()
    test_probe_rejects_outside()
    test_downloader_checks()
    test_docker_port()

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
