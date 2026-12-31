# -*- coding: utf-8 -*-
"""1-21 步骤 3：Sentinel-2 L2A 预处理与 NDVI（DN=0 与 SCL 云/云影掩膜）。

用法（仓库根目录）：
    python 示例/第一季/1-21/preprocess_ndvi.py

本机实测口径：L2A 已是地表反射率，本脚本只做应用级预处理（DN→反射率、
NDVI、SCL 云/云影掩膜），不做大气校正前后对比。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

SCL_MASK_CODES = [0, 1, 3, 8, 9, 10]
SCL_CLOUD_CODES = [8, 9, 10]
SCL_CLASS_NAMES = {
    0: "NoData", 1: "饱和/缺陷", 2: "暗区", 3: "云影",
    4: "植被", 5: "裸地/建成", 6: "水体", 7: "未分类",
    8: "中概率云", 9: "高概率云", 10: "薄卷云", 11: "雪/冰",
}


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def compute_ndvi_mask(repo_root: str | Path | None = None) -> dict:
    """读取 6 波段堆栈第 3/4 波段与 SCL，返回 NDVI 与掩膜统计（不落盘）。"""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    base = root / "数据" / "03_遥感影像"
    stack_path = base / "s2_l2a_20230903_stack.tif"
    scl_path = base / "s2_S2A_20230903_SCL.tif"
    st = gdal.Open(str(stack_path))
    scl_ds = gdal.Open(str(scl_path))
    if st is None or scl_ds is None:
        raise FileNotFoundError(base)
    b4 = st.GetRasterBand(3).ReadAsArray().astype("float32")  # B04 red
    b8 = st.GetRasterBand(4).ReadAsArray().astype("float32")  # B08 nir
    scl = scl_ds.GetRasterBand(1).ReadAsArray().astype(np.int16)
    valid = (b4 > 0) & (b8 > 0)
    ndvi = np.full(b4.shape, -9999.0, dtype="float32")
    ndvi[valid] = (b8[valid] - b4[valid]) / (b8[valid] + b4[valid])
    clear = valid & ~np.isin(scl, SCL_MASK_CODES)
    cloud = valid & np.isin(scl, SCL_CLOUD_CODES)
    classes = []
    for code in range(2, 10):
        m = valid & (scl == code)
        classes.append(
            {
                "code": code,
                "name": SCL_CLASS_NAMES.get(code, str(code)),
                "pixels": int(m.sum()),
                "pct_of_scene": round(100.0 * float(m.sum()) / float(b4.size), 2),
                "ndvi_mean": round(float(ndvi[m].mean()), 4) if m.any() else None,
            }
        )
    return {
        "root": root,
        "stack_ds": st,
        "scl_ds": scl_ds,
        "b4": b4,
        "b8": b8,
        "scl": scl,
        "valid": valid,
        "clear": clear,
        "cloud": cloud,
        "ndvi_all": ndvi,
        "ndvi": ndvi,
        "stats": {
            "total_px": int(b4.size),
            "valid_px": int(valid.sum()),
            "clear_px": int(clear.sum()),
            "clear_pct": round(100.0 * float(clear.sum()) / float(b4.size), 2),
            "all_valid_mean": round(float(ndvi[valid].mean()), 4),
            "all_valid_median": round(float(np.median(ndvi[valid])), 4),
            "clear_mean": round(float(ndvi[clear].mean()), 4),
            "clear_median": round(float(np.median(ndvi[clear])), 4),
            "cloud_mean": round(float(ndvi[cloud].mean()), 4),
            "cloud_px": int(cloud.sum()),
            "cloud_pct": round(100.0 * float(cloud.sum()) / float(b4.size), 2),
            "cloud_and_shadow_px": int((valid & np.isin(scl, [3, 8, 9, 10])).sum()),
            "cloud_and_shadow_pct": round(100.0 * float((valid & np.isin(scl, [3, 8, 9, 10])).sum()) / float(b4.size), 2),
            "class_counts_sum": int(sum(c["pixels"] for c in classes)),
            "classes": classes,
            "scl_min": int(scl.min()),
            "scl_max": int(scl.max()),
            "mean_diff_all_minus_clear": round(float(ndvi[valid].mean() - ndvi[clear].mean()), 4),
        },
    }


def write_ndvi_clear(res: dict, out_path: str | Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    st = res["stack_ds"]
    arr = res["ndvi"].copy()
    arr[~res["clear"]] = -9999.0
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        str(out_path), st.RasterXSize, st.RasterYSize, 1, gdal.GDT_Float32,
        options=["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"],
    )
    ds.SetGeoTransform(st.GetGeoTransform())
    ds.SetProjection(st.GetProjection())
    band = ds.GetRasterBand(1)
    band.WriteArray(arr)
    band.SetNoDataValue(-9999.0)
    band.SetDescription("NDVI_clear_SCL_masked")
    ds.FlushCache()
    ds = None
    return out_path


def print_step3(res: dict) -> None:
    s = res["stats"]
    print(
        f"total px {s['total_px']} valid {s['valid_px']} clear {s['clear_px']} "
        f"clear% {s['clear_pct']:.1f}"
    )
    print(f"NDVI all-valid mean {s['all_valid_mean']:.4f} median {s['all_valid_median']:.4f}")
    print(f"NDVI clear-only mean {s['clear_mean']:.4f} median {s['clear_median']:.4f}")
    print(f"NDVI cloud-only mean {s['cloud_mean']:.4f} n {s['cloud_px']}")
    for c in s["classes"]:
        if c["code"] in (2, 3, 4, 5, 6, 7, 8, 9):
            val = f"{c['ndvi_mean']:.4f}" if c["ndvi_mean"] is not None else "None"
            print(f"SCL {c['code']} n {c['pixels']} pct {c['pct_of_scene']:.2f} ndvi mean {val}")


def main() -> None:
    res = compute_ndvi_mask()
    print_step3(res)
    out = write_ndvi_clear(res, find_repo_root() / "示例" / "第一季" / "1-21" / "outputs" / "ndvi_clear.tif")
    print(f"wrote {out.relative_to(find_repo_root()).as_posix()}")


if __name__ == "__main__":
    main()