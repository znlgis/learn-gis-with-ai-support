# -*- coding: utf-8 -*-
"""1-22 步骤 2–5：NDVI / NDWI / NDBI 三指数与排错实验。

用法（仓库根目录）：
    python 示例/第一季/1-22/indices.py

口径：
- B11 原生 20m（820×645），用 gdalwarp -tr 10 10 -r near 对齐到 10m 网格
  （均值 2063.648，与原生一致；堆栈第 5 波段为双线性对齐，均值 2063.679，不用于 NDBI）。
- 有效：B03/B04/B08/B11(near) 全部 > 0；clear：valid 且 SCL 不属于 {0,1,3,8,9,10}。
- NDVI=(B08-B04)/(B08+B04)；NDWI=(B03-B08)/(B03+B08)（McFeeters 1996）；
  NDBI=(B11-B08)/(B11+B08)（Zha et al. 2003）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

SCL_MASK_CODES = [0, 1, 3, 8, 9, 10]


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def _norm_index(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    out = np.full(a.shape, -9999.0, dtype="float32")
    m = (a > 0) & (b > 0)
    out[m] = (a[m] - b[m]) / (a[m] + b[m])
    return out


def _stats(nd: np.ndarray, clear: np.ndarray) -> dict:
    v = nd[clear]
    return {
        "clear_mean": round(float(v.mean()), 4),
        "clear_median": round(float(np.median(v)), 4),
        "clear_min": round(float(v.min()), 4),
        "clear_max": round(float(v.max()), 4),
        "gt0": int((v > 0).sum()),
        "gt0_pct": round(100.0 * float((v > 0).mean()), 2),
        "clear_n": int(clear.sum()),
    }


def compute_indices(repo_root: str | Path | None = None) -> dict:
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    base = root / "数据" / "03_遥感影像"
    stack_ds = gdal.Open(str(base / "s2_l2a_20230903_stack.tif"))
    b11_ds = gdal.Open(str(base / "s2_S2A_20230903_B11.tif"))
    b12_ds = gdal.Open(str(base / "s2_S2A_20230903_B12.tif"))
    scl_ds = gdal.Open(str(base / "s2_S2A_20230903_SCL.tif"))
    if any(d is None for d in (stack_ds, b11_ds, b12_ds, scl_ds)):
        raise FileNotFoundError(base)

    b3 = stack_ds.GetRasterBand(2).ReadAsArray().astype("float32")
    b4 = stack_ds.GetRasterBand(3).ReadAsArray().astype("float32")
    b8 = stack_ds.GetRasterBand(4).ReadAsArray().astype("float32")
    b11_stack = stack_ds.GetRasterBand(5).ReadAsArray().astype("float32")
    b12 = stack_ds.GetRasterBand(6).ReadAsArray().astype("float32")
    scl = scl_ds.GetRasterBand(1).ReadAsArray().astype(np.int16)
    b11_native = b11_ds.GetRasterBand(1).ReadAsArray()
    b11_10m_ds = gdal.Warp(
        "", b11_ds, format="MEM", xRes=10, yRes=10, resampleAlg="near",
        outputType=gdal.GDT_UInt16,
    )
    b11_10m_u16 = b11_10m_ds.GetRasterBand(1).ReadAsArray()
    b11_near = b11_10m_u16.astype("float32")
    b12_10m_ds = gdal.Warp(
        "", b12_ds, format="MEM", xRes=10, yRes=10, resampleAlg="near",
        outputType=gdal.GDT_UInt16,
    )
    b12_10m_u16 = b12_10m_ds.GetRasterBand(1).ReadAsArray()
    b12_near = b12_10m_u16.astype("float32")

    valid = (b3 > 0) & (b4 > 0) & (b8 > 0) & (b11_near > 0)
    clear = valid & ~np.isin(scl, SCL_MASK_CODES)
    ndvi = _norm_index(b8, b4)
    ndwi = _norm_index(b3, b8)
    ndbi = _norm_index(b11_near, b8)

    meta = {
        "b11_native_size": [b11_ds.RasterXSize, b11_ds.RasterYSize],
        "b11_native_mean": round(float(b11_native[b11_native > 0].mean()), 3),
        "b11_near_mean": round(float(b11_near[b11_near > 0].mean()), 3),
        "b11_stack_mean": round(float(b11_stack[b11_stack > 0].mean()), 3),
        "b11_near_matches_native": bool((b11_10m_u16 > 0).mean() == (b11_native > 0).mean()),
        "stack_names": stack_ds.GetMetadata().get("BAND_NAMES", ""),
    }
    return {
        "root": root,
        "stack_ds": stack_ds,
        "scl": scl,
        "b3": b3, "b4": b4, "b8": b8, "b12": b12,
        "b11_near": b11_near,
        "b11_near_u16": b11_10m_u16,
        "b11_stack": b11_stack,
        "b12_near": b12_near,
        "valid": valid,
        "clear": clear,
        "ndvi": ndvi,
        "ndwi": ndwi,
        "ndbi": ndbi,
        "meta": meta,
        "stats": {
            "NDVI": _stats(ndvi, clear),
            "NDWI": _stats(ndwi, clear),
            "NDBI": _stats(ndbi, clear),
        },
    }


def compute_error_experiments(res: dict) -> list[dict]:
    """步骤 5：至少四种错误实验（溢出、未掩膜、错波段、漏云影）。"""
    stack_ds = res["stack_ds"]
    b3, b4, b8, scl = res["b3"], res["b4"], res["b8"], res["scl"]
    clear = res["clear"]
    valid = res["valid"]
    rows: list[dict] = []

    # 1) UInt16 无符号整数溢出
    b8u = stack_ds.GetRasterBand(4).ReadAsArray()
    b4u = stack_ds.GetRasterBand(3).ReadAsArray()
    with np.errstate(divide="ignore", invalid="ignore"):
        wrong = (b8u - b4u) / (b8u + b4u)
    rows.append({
        "experiment": "整数溢出：UInt16 直接相减相除",
        "metric": "NDVI 全图 min/max/mean",
        "observed": f"{float(wrong.min()):.3f} / {float(wrong.max()):.3f} / {float(wrong.mean()):.3f}",
        "correct": "先 astype('float32')：NDVI 范围 -0.621–0.963，clear 均值 0.4337",
        "verification": "对比 min/max 应落在 [-1,1]；出现 284.383 即无符号下溢",
    })

    # 2) 未掩膜
    ndvi_all_mean = float(res["ndvi"][valid].mean())
    rows.append({
        "experiment": "未掩膜：不套 clear 掩膜",
        "metric": "NDVI 均值",
        "observed": f"{ndvi_all_mean:.4f}（n={int(valid.sum()):,}）",
        "correct": f"{res['stats']['NDVI']['clear_mean']:.4f}（n={int(clear.sum()):,}）",
        "verification": f"差值 {ndvi_all_mean - res['stats']['NDVI']['clear_mean']:.4f}；云区 NDVI 均值 0.0525 拉低整体",
    })

    # 3) 错波段：NDBI 用 B12 代替 B11；NDWI 用 Gao 版
    ndbi_b12 = _norm_index(res["b12_near"], b8)
    st_b12 = _stats(ndbi_b12, clear)
    rows.append({
        "experiment": "错波段：NDBI 用 B12 代替 B11",
        "metric": "NDBI clear mean / gt0%",
        "observed": f"{st_b12['clear_mean']:.4f} / {st_b12['gt0_pct']:.2f}%",
        "correct": f"{res['stats']['NDBI']['clear_mean']:.4f} / {res['stats']['NDBI']['gt0_pct']:.2f}%",
        "verification": "B12 是 swir22，与 B11 swir16 物理含义不同；核对堆栈第 5 波段=B11、第 6 波段=B12",
    })
    ndwi_gao = _norm_index(b8, res["b11_near"])
    st_gao = _stats(ndwi_gao, clear)
    rows.append({
        "experiment": "错公式：NDWI 用 Gao(1996) (B08-B11)/(B08+B11)",
        "metric": "NDWI clear mean / gt0%",
        "observed": f"{st_gao['clear_mean']:.4f} / {st_gao['gt0_pct']:.2f}%",
        "correct": f"{res['stats']['NDWI']['clear_mean']:.4f} / {res['stats']['NDWI']['gt0_pct']:.2f}%",
        "verification": "McFeeters NDWI=(B03-B08)/(B03+B08)；Gao 版实为 NDMI（植被水分），>0 占 70.31% 明显不合理",
    })

    # 4) 漏云影：SCL 3 不掩膜
    no3 = valid & ~np.isin(scl, [0, 1, 8, 9, 10])
    rows.append({
        "experiment": "漏掩云影：clear 掩膜去掉 SCL 3",
        "metric": "clear 像元数 / NDVI / NDWI / NDBI 均值",
        "observed": (
            f"n={int(no3.sum()):,} / {float(res['ndvi'][no3].mean()):.4f} / "
            f"{float(res['ndwi'][no3].mean()):.4f} / {float(res['ndbi'][no3].mean()):.4f}"
        ),
        "correct": (
            f"n={int(clear.sum()):,} / {res['stats']['NDVI']['clear_mean']:.4f} / "
            f"{res['stats']['NDWI']['clear_mean']:.4f} / {res['stats']['NDBI']['clear_mean']:.4f}"
        ),
        "verification": "云影 NDVI 均值 0.2906 并不低，漏掩抬高 NDVI 均值约 0.0066",
    })
    return rows


def print_key_results(res: dict) -> None:
    s = res["stats"]
    print(
        f"NDVI clear mean {s['NDVI']['clear_mean']:.4f} median {s['NDVI']['clear_median']:.4f} "
        f"min {s['NDVI']['clear_min']:.4f} max {s['NDVI']['clear_max']:.4f} "
        f"gt0 {s['NDVI']['gt0']} gt0% {s['NDVI']['gt0_pct']:.2f}"
    )
    print(
        f"NDWI(B03-B08) clear mean {s['NDWI']['clear_mean']:.4f} median {s['NDWI']['clear_median']:.4f} "
        f"min {s['NDWI']['clear_min']:.4f} max {s['NDWI']['clear_max']:.4f} "
        f"gt0 {s['NDWI']['gt0']} gt0% {s['NDWI']['gt0_pct']:.2f}"
    )
    print(
        f"NDBI(B11-B08) clear mean {s['NDBI']['clear_mean']:.4f} median {s['NDBI']['clear_median']:.4f} "
        f"min {s['NDBI']['clear_min']:.4f} max {s['NDBI']['clear_max']:.4f} "
        f"gt0 {s['NDBI']['gt0']} gt0% {s['NDBI']['gt0_pct']:.2f}"
    )


def main() -> None:
    res = compute_indices()
    print_key_results(res)
    b8u = res["stack_ds"].GetRasterBand(4).ReadAsArray()
    b4u = res["stack_ds"].GetRasterBand(3).ReadAsArray()
    with np.errstate(divide="ignore", invalid="ignore"):
        wrong = (b8u - b4u) / (b8u + b4u)
    print(
        f"uint16 wrong min/max/mean {float(wrong.min()):.3f} {float(wrong.max()):.3f} {float(wrong.mean()):.3f}"
    )
    for row in compute_error_experiments(res):
        print(f"[错误实验] {row['experiment']}: {row['observed']}  (正确: {row['correct']})")


if __name__ == "__main__":
    main()