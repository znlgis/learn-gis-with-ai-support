# -*- coding: utf-8 -*-
"""1-25 步骤 2–3：多源数据重采样到公共网格、DN→K 校验与相关分析。

用法（仓库根目录）：
    python 示例/第一季/1-25/multi_source_check.py

口径：
- 公共网格：EPSG:32648，范围 (385230, 3389370, 400230, 3404370)，1000×1000，15 m 展示网格；
- VIIRS 从 EPSG:4326 双线性重采样到公共网格（保留 NoData=-9999）；
- S2 B04/B08 从 10 m 最近邻重采样到公共网格（仅用于与亮温重叠区对照）；
- DN→K：K = DN×0.00341802 + 149.0（ST_B10 地表亮度温度，未做发射率校正）；
- 相关：VIIRS vs K 使用公共网格全部 1,000,000 像元；NDVI vs K 仅用 S2 有效重叠像元 347,116。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

COMMON_BOUNDS = (385230, 3389370, 400230, 3404370)
COMMON_SIZE = (1000, 1000)
COMMON_CRS = "EPSG:32648"
COMMON_GT = (385230.0, 15.0, 0.0, 3404370.0, 0.0, -15.0)
ST_SCALE = 0.00341802
ST_OFFSET = 149.0
QUARTILE_BINS = [
    ("Q1 低夜光", 77.8), ("Q2", 126.2), ("Q3", 191.3), ("Q4 高夜光", 675.3),
]


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def raster_info(rel_path: str, root: Path) -> dict:
    ds = gdal.Open(str(root / rel_path))
    if ds is None:
        raise FileNotFoundError(rel_path)
    b = ds.GetRasterBand(1)
    srs = ds.GetSpatialRef()
    epsg = int(srs.GetAuthorityCode(None)) if srs is not None else None
    arr = b.ReadAsArray()
    nodata = b.GetNoDataValue()
    valid = arr if nodata is None else arr[arr != nodata]
    gt = ds.GetGeoTransform()
    return {
        "file": rel_path.split("/")[-1],
        "size_x": ds.RasterXSize,
        "size_y": ds.RasterYSize,
        "bands": ds.RasterCount,
        "dtype": gdal.GetDataTypeName(b.DataType),
        "epsg": epsg,
        "pixel": [gt[1], gt[5]],
        "origin": [round(gt[0], 3), round(gt[3], 3)],
        "nodata": nodata,
        "min": round(float(valid.min()), 3),
        "max": round(float(valid.max()), 3),
        "mean": round(float(valid.mean()), 3),
        "valid_px": int(valid.size),
        "total_px": int(arr.size),
    }


def check_four_layers(root: Path) -> dict:
    base = "数据/08_夜间灯光与热红外"
    viirs = raster_info(base + "/chengdu_viirs_nightlight.tif", root)
    k = raster_info(base + "/chengdu_landsat_st_b10.tif", root)
    dn = raster_info(base + "/chengdu_landsat_st_b10_dn.tif", root)
    qa_ds = gdal.Open(str(root / (base + "/chengdu_landsat_qa_pixel.tif")))
    qa_band = qa_ds.GetRasterBand(1)
    qa = qa_band.ReadAsArray().astype(np.int32)
    qa_vals, qa_counts = np.unique(qa, return_counts=True)
    qa_meta = {
        "file": "chengdu_landsat_qa_pixel.tif",
        "size_x": qa_ds.RasterXSize,
        "size_y": qa_ds.RasterYSize,
        "dtype": gdal.GetDataTypeName(qa_band.DataType),
        "epsg": 32648,
        "unique": {int(v): int(c) for v, c in zip(qa_vals, qa_counts)},
        "clear_px": int((((qa >> 6) & 1) == 1).sum()),
        "water_px": int((((qa >> 7) & 1) == 1).sum()),
    }
    # VIIRS percentiles
    vds = gdal.Open(str(root / (base + "/chengdu_viirs_nightlight.tif")))
    v = vds.GetRasterBand(1).ReadAsArray().astype("float32")
    vv = v[v != -9999]
    viirs["valid_all"] = bool(vv.size == v.size)
    viirs["percentiles"] = {p: round(float(np.percentile(vv, p)), 1) for p in (50, 90, 99)}
    # QA values check
    return {"viirs": viirs, "st_b10": k, "st_b10_dn": dn, "qa_pixel": qa_meta}


def do_warps(root: Path, out_dir: str | Path | None = None) -> dict:
    """三条 gdal.Warp 到公共网格；out_dir 为空则仅用内存。"""
    base = root / "数据"
    out_dir = Path(out_dir) if out_dir is not None else None
    specs = [
        ("viirs_on_landsat.tif", base / "08_夜间灯光与热红外" / "chengdu_viirs_nightlight.tif", "bilinear"),
        ("b04_on_landsat.tif", base / "03_遥感影像" / "s2_S2A_20230903_B04.tif", "near"),
        ("b08_on_landsat.tif", base / "03_遥感影像" / "s2_S2A_20230903_B08.tif", "near"),
    ]
    result = {}
    for name, src, alg in specs:
        if out_dir is not None:
            dst = out_dir / name
            gdal.Warp(
                str(dst), str(src), dstSRS=COMMON_CRS, outputBounds=COMMON_BOUNDS,
                width=COMMON_SIZE[0], height=COMMON_SIZE[1], resampleAlg=alg,
                outputType=gdal.GDT_Float32,
                creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"],
            )
            ds = gdal.Open(str(dst))
        else:
            ds = gdal.Warp(
                "", str(src), format="MEM", dstSRS=COMMON_CRS, outputBounds=COMMON_BOUNDS,
                width=COMMON_SIZE[0], height=COMMON_SIZE[1], resampleAlg=alg,
                outputType=gdal.GDT_Float32,
            )
        result[name] = {
            "size": [ds.RasterXSize, ds.RasterYSize],
            "gt": [round(x, 3) for x in ds.GetGeoTransform()],
            "band": ds.GetRasterBand(1),
            "ds": ds,
        }
    return result


def load_arrays(warped: dict) -> dict:
    return {name: info["band"].ReadAsArray().astype("float32") for name, info in warped.items()}


def compute_analysis(root: Path, out_dir: str | Path | None = None) -> dict:
    warped = do_warps(root, out_dir)
    arrs = load_arrays(warped)
    v = arrs["viirs_on_landsat.tif"]
    b4 = arrs["b04_on_landsat.tif"]
    b8 = arrs["b08_on_landsat.tif"]
    base = root / "数据/08_夜间灯光与热红外"
    k_ds = gdal.Open(str(base / "chengdu_landsat_st_b10.tif"))
    k = k_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    dn_ds = gdal.Open(str(base / "chengdu_landsat_st_b10_dn.tif"))
    dn = dn_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    qa_ds = gdal.Open(str(base / "chengdu_landsat_qa_pixel.tif"))
    qa = qa_ds.GetRasterBand(1).ReadAsArray().astype(np.int32)
    k_calc = dn * ST_SCALE + ST_OFFSET
    diff = np.abs(k_calc - k)

    common = (v != -9999) & (k != -9999)
    r_viirs_k = float(np.corrcoef(v[common], k[common])[0, 1])
    q = np.quantile(v[common], [0, 0.25, 0.5, 0.75, 1.0])
    bins = []
    for i in range(4):
        s = common & (v >= q[i]) & (v <= q[i + 1])
        bins.append({
            "bin": i + 1,
            "viirs_min": round(float(q[i]), 1),
            "viirs_max": round(float(q[i + 1]), 1),
            "n": int(s.sum()),
            "k_mean": round(float(k[s].mean()), 2),
            "c_mean": round(float(k[s].mean() - 273.15), 2),
        })
    hi = k > np.percentile(k, 95)
    lo = k < np.percentile(k, 5)
    extreme = {
        "k_top5_mean": round(float(k[hi].mean()), 2),
        "k_top5_viirs_mean": round(float(v[hi].mean()), 1),
        "k_bottom5_mean": round(float(k[lo].mean()), 2),
        "k_bottom5_viirs_mean": round(float(v[lo].mean()), 1),
    }
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = np.where((b4 > 0) & (b8 > 0), (b8 - b4) / (b8 + b4), np.nan)
    overlap = np.isfinite(ndvi) & (k > 0)
    r_ndvi_k = float(np.corrcoef(ndvi[overlap], k[overlap])[0, 1])
    return {
        "warped": warped,
        "arrays": arrs,
        "k": k,
        "dn": dn,
        "qa": qa,
        "k_calc": k_calc,
        "diff": diff,
        "common": common,
        "bins": bins,
        "quartile_edges": [round(float(x), 1) for x in q],
        "r_viirs_k": round(r_viirs_k, 3),
        "extreme": extreme,
        "ndvi": ndvi,
        "overlap": overlap,
        "r_ndvi_k": round(r_ndvi_k, 3),
        "ndvi_overlap_mean": round(float(ndvi[overlap].mean()), 3),
        "qa_clear_all": bool((((qa >> 6) & 1) == 1).all()),
        "qa_water_px": int((((qa >> 7) & 1) == 1).sum()),
    }


def print_key(res: dict, meta: dict) -> None:
    k = res["k"]
    print(f"K {float(k.min()):.2f} {float(k.max()):.2f} mean {float(k.mean()):.2f} C mean {float(k.mean() - 273.15):.2f}")
    print(f"K formula max diff {float(res['diff'].max()):.3f} mean diff {float(res['diff'].mean()):.4f}")
    print(f"QA clear all {res['qa_clear_all']} water {res['qa_water_px']}")
    print(f"common px {int(res['common'].sum())} corr(viirs,K) {res['r_viirs_k']:.3f}")
    for b in res["bins"]:
        print(f"viirs bin {b['bin'] - 1} {b['viirs_min']} {b['viirs_max']} n {b['n']} K mean {b['k_mean']:.2f} C {b['c_mean']:.2f}")
    print(
        f"K top5% mean {res['extreme']['k_top5_mean']:.2f} viirs {res['extreme']['k_top5_viirs_mean']:.1f} | "
        f"K bottom5% mean {res['extreme']['k_bottom5_mean']:.2f} viirs {res['extreme']['k_bottom5_viirs_mean']:.1f}"
    )
    print(
        f"S2 overlap px {int(res['overlap'].sum())} NDVI mean {res['ndvi_overlap_mean']:.3f} "
        f"corr(NDVI,K) {res['r_ndvi_k']:.3f}"
    )


def main() -> None:
    root = find_repo_root()
    meta = check_four_layers(root)
    for name, m in meta.items():
        print(name, m)
    res = compute_analysis(root)
    print_key(res, meta)


if __name__ == "__main__":
    main()
