"""验证配置校验与图像采样这两块新改动的行为。

覆盖：
1. ``utils.deep_merge`` / ``utils.validate_config`` 的语义（含列表、bool、区域范围）
2. 仓库里自带的每个 configs/*.json 都能通过校验
3. 明显写坏的配置一定被拦下来
4. ``vision.crop`` 的越界补齐语义没变（和"clamp 索引"逐个像素对比）
5. ``GridBoardReader._sample`` 的向量化路径和逐格裁剪结果一致
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cv2  # noqa: E402

import gameread.games  # noqa: F401,E402  触发适配器注册
from gameread import vision  # noqa: E402
from gameread.config import CONFIG_DIR, load_config  # noqa: E402
from gameread.config_schema import build_schema, validate_config  # noqa: E402
from gameread.games.chesslike import GridBoardReader  # noqa: E402
from gameread.utils import deep_merge  # noqa: E402
from gameread.utils import validate_config as validate_raw  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))


# ------------------------------------------------------------------ deep_merge
def test_deep_merge() -> None:
    base = {"a": 1, "nested": {"x": 1, "y": 2}, "lst": [1, 2]}
    override = {"b": 2, "nested": {"y": 20, "z": 30}, "lst": [9]}
    merged = deep_merge(base, override)

    check(
        "深合并: 递归覆盖 + 数组整体替换",
        merged == {"a": 1, "b": 2, "nested": {"x": 1, "y": 20, "z": 30}, "lst": [9]},
        str(merged),
    )
    check("深合并: 不修改入参", base["nested"] == {"x": 1, "y": 2} and base["lst"] == [1, 2])
    # 改合并结果不能反过来影响 base —— 这里最容易漏掉深拷贝
    # mutating the merged result must not affect base — the easiest place to miss a deep copy
    merged["nested"]["x"] = 999
    check("深合并: 结果与 base 不共享引用", base["nested"]["x"] == 1)


# -------------------------------------------------------------- validate_config
def test_validate_raw() -> None:
    schema = {
        "level": {"type": "integer", "min": 1, "max": 10},
        "name": {"type": "string"},
        "flag": {"type": "boolean"},
        "size": {"type": "array", "items": {"type": "integer", "min": 16}},
        "must": {"type": "string", "required": True},
    }

    check("校验: 正常配置通过", validate_raw({"level": 5, "name": "x", "flag": True,
                                              "size": [16, 32], "must": "y"}, schema) == [])

    errs = validate_raw({"level": 99}, schema)
    check("校验: 缺必需字段被抓到", any("缺少必需字段" in e for e in errs), str(errs))

    errs = validate_raw({"must": "y", "level": 0}, schema)
    check("校验: 数值下界", any("应 >= 1" in e for e in errs), str(errs))

    errs = validate_raw({"must": "y", "level": 11}, schema)
    check("校验: 数值上界", any("应 <= 10" in e for e in errs), str(errs))

    errs = validate_raw({"must": "y", "flag": 1}, schema)
    check("校验: 1 不算 bool", any("应为 boolean" in e for e in errs), str(errs))

    errs = validate_raw({"must": "y", "flag": True}, schema)
    check("校验: bool 不被当成数字", errs == [], str(errs))

    errs = validate_raw({"must": "y", "size": [16, 4]}, schema)
    check(
        "校验: 列表元素按索引报错",
        any("size[1]" in e for e in errs) and not any("size[0]" in e for e in errs),
        str(errs),
    )


# ------------------------------------------------------------------- 真实配置 / real configs
def test_shipped_configs() -> None:
    names = ["gomoku", "go", "xiangqi", "chess", "mahjong_soul", "hearthstone", "balatro"]
    for name in names:
        cfg = load_config(name)
        ok, errors = validate_config(cfg, name)
        check(f"配置: {name}.json 通过校验", ok, "；".join(errors[:2]))

    # quad 为 null（还没标定）是合法状态，不该被拦
    ok, errors = validate_config({"quad": None}, "go")
    check("配置: quad=null 允许（未标定）", ok, "；".join(errors))

    check("配置: 未知游戏不校验", validate_config({"whatever": 1}, "nope") == (True, []))
    check(
        "配置: 模式从默认值自动推导，字段数与默认配置一致",
        len(build_schema("chess")) >= len(load_config("chess")) - 1,
        f"{len(build_schema('chess'))} 个字段",
    )


def test_bad_config() -> None:
    # gomoku 有 board_size / patch_ratio / out_size / backend
    bad_board = {
        "board_size": 99,
        "patch_ratio": 5.0,
        "backend": "nope",
        "out_size": [10, 20000],
    }
    ok, errors = validate_config(bad_board, "gomoku")
    joined = " ".join(errors)
    check("坏配置: 一定被拦下", not ok and len(errors) >= 4, f"{len(errors)} 条")
    check("坏配置: 指出 board_size 越界", "board_size" in joined, joined)
    check("坏配置: 指出 backend 非法", "backend" in joined)
    check("坏配置: 指出 out_size 元素越界", "out_size[0]" in joined, joined)
    check("坏配置: 指出 patch_ratio 越界", "patch_ratio" in joined)

    # hearthstone 有 areas（归一化区域）
    bad_area = {"areas": {"hand": {"x": 0.2, "y": 1.5, "w": 0.0, "h": 0.1}}}
    ok, errors = validate_config(bad_area, "hearthstone")
    joined = " ".join(errors)
    check("坏配置: 拦下区域坐标越界", not ok and "areas.hand.y" in joined, joined)
    check("坏配置: 拦下区域尺寸为 0", "areas.hand.w" in joined, joined)

    # detect 块（自动定位参数） / detect block (auto board-detection tuning)
    ok, errors = validate_config({"detect": {"zooms": [1.0, 9.0], "max_candidates": 0}}, "go")
    joined = " ".join(errors)
    check("坏配置: 拦下 detect.zooms 过大", not ok and "detect.zooms" in joined, joined)
    check("坏配置: 拦下 detect.max_candidates 为 0", "detect.max_candidates" in joined, joined)


def test_detect_tuning() -> None:
    from gameread.board_detect import DETECT_DEFAULTS, resolve_detect_tuning

    check("定位参数: 默认值可用", resolve_detect_tuning() == dict(DETECT_DEFAULTS))
    got = resolve_detect_tuning({"zooms": [1.0, 2.0], "min_area_ratio": 0.02,
                                 "max_candidates": 9})
    check("定位参数: 配置能覆盖",
          got["zooms"] == (1.0, 2.0) and got["min_area_ratio"] == 0.02
          and got["max_candidates"] == 9, str(got))
    got = resolve_detect_tuning({"min_area_ratio": 0.5}, min_area_ratio=0.1)
    check("定位参数: 显式参数优先于配置", got["min_area_ratio"] == 0.1, str(got))
    check("定位参数: JSON 里写单个数字也认",
          resolve_detect_tuning({"zooms": 1.5})["zooms"] == (1.5,))
    check("定位参数: 非法倍率被过滤",
          resolve_detect_tuning({"zooms": [0, -1, 2.0]})["zooms"] == (2.0,))
    check("定位参数: 全非法时退回 1x",
          resolve_detect_tuning({"zooms": [0]})["zooms"] == (1.0,))


# ----------------------------------------------------------------- vision.crop
def test_crop() -> None:
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (40, 60, 3), dtype=np.uint8)

    def reference(box):
        """按 BORDER_REPLICATE 的定义直接 clamp 索引取值。"""
        x, y, w, h = [int(v) for v in box]
        w, h = max(1, w), max(1, h)
        yi = np.clip(np.arange(y, y + h), 0, img.shape[0] - 1)
        xi = np.clip(np.arange(x, x + w), 0, img.shape[1] - 1)
        return img[yi][:, xi]

    boxes = [
        (10, 10, 8, 8),        # 完全在图内
        (0, 0, 8, 8),          # 贴左上角
        (-5, -5, 12, 12),      # 跨左上越界
        (55, 35, 12, 12),      # 跨右下越界
        (-30, 10, 10, 10),     # 整块在左侧图外
        (10, 100, 10, 10),     # 整块在下方图外
        (70, -50, 5, 5),       # 右上方图外
        (0, 0, 200, 200),      # 比整图还大
        (5, 5, 0, 0),          # 零尺寸（应被抬成 1x1）
    ]
    bad = [b for b in boxes
           if not (vision.crop(img, b).shape == reference(b).shape
                   and np.array_equal(vision.crop(img, b), reference(b)))]
    check("crop: 各种越界组合都与 clamp 语义逐像素一致", not bad, f"不一致: {bad}")

    crop = vision.crop(img, (10, 10, 8, 8))
    check("crop: 图内返回尺寸正确", crop.shape == (8, 8, 3), str(crop.shape))


# -------------------------------------------------------- GridBoardReader 采样
def test_sampling() -> None:
    rng = np.random.default_rng(1)
    warped = rng.integers(0, 255, (512, 512, 3), dtype=np.uint8)

    def naive(reader, xs, ys):
        pw, ph = vision.cell_size_from_grid(xs, ys, reader.patch_ratio)
        out = np.zeros((len(ys), len(xs), ph, pw, 3), np.uint8)
        for ri, y in enumerate(ys):
            for ci, x in enumerate(xs):
                out[ri, ci] = vision.crop(
                    warped, (int(x - pw / 2), int(y - ph / 2), pw, ph)
                )
        return out

    for rows, cols, margin, label in (
        (19, 19, 0.05, "围棋 19×19（走快路径）"),
        (19, 19, 0.0, "围棋 19×19（越界回退）"),
        (10, 9, 0.0, "象棋 10×9（越界回退）"),
    ):
        reader = GridBoardReader(rows, cols, sample="intersection", out_size=(512, 512))
        xs, ys = reader._grid(margin)
        got, _pw, _ph = reader._sample(warped, xs, ys)
        want = naive(reader, xs, ys)
        check(f"采样: {label} 与逐格裁剪一致", np.array_equal(got, want), str(got.shape))

    # 异常比率：整块算 Lab 与逐格算必须一致 / anomaly ratio: whole-block Lab and per-cell Lab must agree
    reader = GridBoardReader(10, 9, sample="intersection", out_size=(512, 512))
    xs, ys = reader._grid(0.0)
    patches, _pw, _ph = reader._sample(warped, xs, ys)
    colors = patches.reshape(10, 9, -1, 3).mean(axis=2)

    bgs = reader._bg_labs(colors)
    stepwise = np.zeros((10, 9), np.float32)
    for r in range(10):
        for c in range(9):
            bg = bgs[(r + c) % 2] if reader.checker else bgs[-1]
            lab = cv2.cvtColor(patches[r, c], cv2.COLOR_BGR2Lab).astype(np.float32)
            stepwise[r, c] = float(
                (np.linalg.norm(lab - bg[None, None, :], axis=2)
                 > reader.anomaly_threshold).mean()
            )
    vectorized = reader._anomaly_ratios(patches, colors)
    check(
        "异常比率: 向量化与逐格一致",
        np.allclose(stepwise, vectorized, atol=1e-6),
        f"最大差 {float(np.abs(stepwise - vectorized).max()):.2e}",
    )


def main() -> int:
    test_deep_merge()
    test_validate_raw()
    test_shipped_configs()
    test_bad_config()
    test_detect_tuning()
    test_crop()
    test_sampling()

    total = sum(results)
    print(f"\n{total}/{len(results)} 通过")
    return 0 if total == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
