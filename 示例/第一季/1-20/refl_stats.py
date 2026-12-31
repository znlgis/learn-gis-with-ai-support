# -*- coding: utf-8 -*-
"""1-20 步骤 4：Sentinel-2 六波段 DN→地表反射率统计。

用法（仓库根目录）：
    python 示例/第一季/1-20/refl_stats.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

BAND_META = [
    ("B02_blue", 2, 490, 10, "蓝光：水体、气溶胶与真彩色"),
    ("B03_green", 3, 560, 10, "绿光：植被绿峰与真彩色"),
    ("B04_red", 4, 665, 10, "红光：叶绿素吸收、NDVI 分母项"),
    ("B08_nir", 8, 842, 10, "近红外：植被结构与生物量"),
    ("B11_swir16", 11, 1610, 20, "短波红外 1：水分、NDBI、地质"),
    ("B12_swir22", 12, 2190, 20, "短波红外 2：裸土/建成区与分类"),
]


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def compute_reflectance_stats(repo_root: str | Path | None = None) -> list[dict]:
    """读取 6 波段堆栈，按 DN>0 有效口径统计 DN 与反射率（DN×0.0001）。"""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    stack = root / "数据" / "03_遥感影像" / "s2_l2a_20230903_stack.tif"
    ds = gdal.Open(str(stack))
    if ds is None:
        raise FileNotFoundError(stack)
    names = ds.GetMetadata()["BAND_NAMES"].split(",")
    rows: list[dict] = []
    for i, name in enumerate(names, start=1):
        dn = ds.GetRasterBand(i).ReadAsArray().astype("float32")
        valid = dn > 0
        refl = dn[valid] / 10000.0
        meta = next((m for m in BAND_META if m[0] == name), (name, i, None, None, ""))
        rows.append(
            {
                "band": name,
                "stack_index": i,
                "wavelength_nm": meta[2],
                "native_res_m": meta[3],
                "stack_res_m": 10,
                "valid_px": int(valid.sum()),
                "valid_ratio": round(float(valid.mean()), 4),
                "mean_dn": round(float(dn[valid].mean()), 3),
                "mean_refl": round(float(refl.mean()), 4),
                "min_refl": round(float(refl.min()), 4),
                "max_refl": round(float(refl.max()), 4),
                "typical_use": meta[4],
            }
        )
    return rows


def main() -> None:
    rows = compute_reflectance_stats()
    for r in rows:
        print(
            f"{r['band']} valid_px={r['valid_px']} valid_ratio={r['valid_ratio']} "
            f"mean_refl={r['mean_refl']:.4f} min={r['min_refl']:.4f} max={r['max_refl']:.4f}"
        )


if __name__ == "__main__":
    main()
