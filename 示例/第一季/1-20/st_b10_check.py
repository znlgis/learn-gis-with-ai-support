# -*- coding: utf-8 -*-
"""1-20 步骤 6：Landsat ST_B10 的 DN→亮度温度（K）校验。

公式（USGS Collection 2 Level-2 ST_B10）：K = DN × 0.00341802 + 149.0。
注意：ST_B10 是地表亮度温度（brightness temperature），未做发射率校正，不等于 LST。

用法（仓库根目录）：
    python 示例/第一季/1-20/st_b10_check.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

SCALE = 0.00341802
OFFSET = 149.0


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def compute_st_b10(repo_root: str | Path | None = None) -> dict:
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    base = root / "数据" / "08_夜间灯光与热红外"
    dn_ds = gdal.Open(str(base / "chengdu_landsat_st_b10_dn.tif"))
    k_ds = gdal.Open(str(base / "chengdu_landsat_st_b10.tif"))
    if dn_ds is None or k_ds is None:
        raise FileNotFoundError(base)
    dn = dn_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    k = k_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    k_calc = dn * SCALE + OFFSET
    diff = np.abs(k_calc - k)
    valid_k = k[k != -9999]
    return {
        "formula": "K = DN * 0.00341802 + 149.0",
        "n_pixels": int(k.size),
        "dn_min": float(dn.min()),
        "dn_max": float(dn.max()),
        "dn_mean": round(float(dn.mean()), 3),
        "k_min": round(float(valid_k.min()), 3),
        "k_max": round(float(valid_k.max()), 3),
        "k_mean": round(float(valid_k.mean()), 3),
        "k_mean_celsius": round(float(valid_k.mean() - 273.15), 2),
        "max_abs_diff": round(float(diff.max()), 4),
        "mean_abs_diff": round(float(diff.mean()), 4),
        "max_abs_diff_display": round(float(diff.max()), 3),
        "diff_note": "差值来自 30m 原生 DN 重采样到 15m 展示网格与 K 文件的处理顺序差异，不是公式错误",
    }


def main() -> None:
    r = compute_st_b10()
    print(f"dn range {r['dn_min']:.1f} {r['dn_max']:.1f}")
    print(f"K range {r['k_min']:.2f} {r['k_max']:.2f} mean {r['k_mean']:.2f}")
    print(
        f"max abs diff {r['max_abs_diff_display']:.3f} "
        f"mean abs diff {r['mean_abs_diff']:.4f}"
    )


if __name__ == "__main__":
    main()
