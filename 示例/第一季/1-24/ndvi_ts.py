# -*- coding: utf-8 -*-
"""1-24 步骤 2–4：2019–2023 年度 NDVI 时序统计、两两差值、OLS 趋势、中值与 WorldCover 分层。

用法（仓库根目录）：
    python 示例/第一季/1-24/ndvi_ts.py

口径说明（与文案一致）：
- 堆栈 5 波段 Band1–5 = 2019–2023，Float32，NoData=-9999，尺寸 1159×1008，EPSG:32648，10 m；
- 逐年统计只剔除该年 -9999；
- 两两差值使用两期共同有效像元（a!=-9999 & b!=-9999）；
- OLS 斜率只在五年全有效像元（all-5-valid = 1,041,264）上计算，斜率单位 NDVI/年；
- |d|>0.1 表示绝对变化超过 0.1，不是“增加超过 0.1”；
- WorldCover 2021 用最近邻对齐到 NDVI 网格，分层统计时逐年剔除 -9999（不是只取五年共同有效），
  因此与文案分层均值一致；全五年共同有效口径另作对照。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

YEARS = [2019, 2020, 2021, 2022, 2023]
WC_NAMES = {10: "Tree", 30: "Grass", 40: "Crop", 50: "Built", 60: "Bare", 80: "Water"}
WC_ZH = {10: "树木", 30: "草地", 40: "农田", 50: "建成区", 60: "裸地", 80: "水体"}


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def load_stack(repo_root: str | Path | None = None) -> dict:
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    base = root / "数据" / "03_遥感影像"
    st = gdal.Open(str(base / "ndvi_2019_2023_stack.tif"))
    if st is None:
        raise FileNotFoundError(base / "ndvi_2019_2023_stack.tif")
    arrs = [st.GetRasterBand(i).ReadAsArray().astype("float32") for i in range(1, 6)]
    return {"root": root, "stack_ds": st, "arrs": arrs, "years": YEARS}


def compute_stats(loaded: dict) -> dict:
    arrs = loaded["arrs"]
    years = loaded["years"]
    yearly = []
    for y, a in zip(years, arrs):
        v = a[a != -9999]
        yearly.append({
            "year": y,
            "valid_px": int(v.size),
            "total_px": int(a.size),
            "valid_pct": round(100.0 * v.size / a.size, 2),
            "mean": round(float(v.mean()), 4),
            "median": round(float(np.median(v)), 4),
            "std": round(float(v.std()), 4),
            "min": round(float(v.min()), 4),
            "max": round(float(v.max()), 4),
        })
    all_valid = np.all([a != -9999 for a in arrs], axis=0)
    all_valid_px = int(all_valid.sum())
    all_valid_pct = round(100.0 * all_valid_px / all_valid.size, 2)

    def pairwise(a: np.ndarray, b: np.ndarray) -> dict:
        m = (a != -9999) & (b != -9999)
        d = b[m] - a[m]
        return {
            "n_valid": int(m.sum()),
            "mean_delta": round(float(d.mean()), 4),
            "median_delta": round(float(np.median(d)), 4),
            "up_gt_0.1_pct": round(100.0 * float((d > 0.1).mean()), 2),
            "down_lt_neg0.1_pct": round(100.0 * float((d < -0.1).mean()), 2),
            "abs_gt_0.1_pct": round(100.0 * float((np.abs(d) > 0.1).mean()), 2),
            "abs_gt_0.2_pct": round(100.0 * float((np.abs(d) > 0.2).mean()), 2),
        }

    pairs = {
        "2019_2023": pairwise(arrs[0], arrs[4]),
        "2019_2022": pairwise(arrs[0], arrs[3]),
        "2022_2023": pairwise(arrs[3], arrs[4]),
        "2020_2021": pairwise(arrs[1], arrs[2]),
    }
    d23 = arrs[4][all_valid] - arrs[0][all_valid]
    common = {
        "n_valid": int(all_valid_px),
        "pct": all_valid_pct,
        "mean_delta": round(float(d23.mean()), 4),
        "median_delta": round(float(np.median(d23)), 4),
        "up_gt_0.1_pct": round(100.0 * float((d23 > 0.1).mean()), 2),
        "down_lt_neg0.1_pct": round(100.0 * float((d23 < -0.1).mean()), 2),
    }

    x = np.array(years, dtype="float32")
    xm = x.mean()
    den = float(((x - xm) ** 2).sum())
    stack = np.stack(arrs, axis=0)
    slope = ((x - xm)[:, None, None] * (stack - stack.mean(axis=0, keepdims=True))).sum(axis=0) / den
    slope = slope.astype("float32")
    slope[~all_valid] = np.nan
    slope_stats = {
        "mean": round(float(np.nanmean(slope)), 5),
        "p5": round(float(np.nanpercentile(slope, 5)), 5),
        "p95": round(float(np.nanpercentile(slope, 95)), 5),
        "gt_0.01_pct": round(100.0 * float(np.nanmean(slope > 0.01)), 2),
        "lt_neg0.01_pct": round(100.0 * float(np.nanmean(slope < -0.01)), 2),
        "unit": "NDVI/年",
        "valid_px": all_valid_px,
    }
    adjacent_corr = {}
    for k in range(4):
        a, b = arrs[k], arrs[k + 1]
        m = (a != -9999) & (b != -9999)
        adjacent_corr[f"{years[k]}-{years[k + 1]}"] = round(float(np.corrcoef(a[m], b[m])[0, 1]), 4)

    return {
        "yearly": yearly,
        "all_valid_px": all_valid_px,
        "all_valid_pct": all_valid_pct,
        "pairs": pairs,
        "common_2019_2023": common,
        "slope": slope,
        "slope_stats": slope_stats,
        "adjacent_corr": adjacent_corr,
        "all_valid_mask": all_valid,
    }


def compute_median(repo_root: str | Path | None = None) -> dict:
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    ds = gdal.Open(str(root / "数据" / "03_遥感影像" / "ndvi_2019_2023_median.tif"))
    arr = ds.GetRasterBand(1).ReadAsArray()
    v = arr[arr != -9999]
    return {
        "size": [ds.RasterXSize, ds.RasterYSize],
        "valid_px": int(v.size),
        "mean": round(float(v.mean()), 4),
        "min": round(float(v.min()), 4),
        "max": round(float(v.max()), 4),
    }


def compute_strata(loaded: dict, stats: dict) -> dict:
    """WorldCover 最近邻对齐到 NDVI 网格，按类逐年统计（逐年剔除 -9999）。"""
    root = loaded["root"]
    st = loaded["stack_ds"]
    arrs = loaded["arrs"]
    wc_ds = gdal.Open(str(root / "数据" / "05_土地覆盖" / "worldcover_2021_chengdu.tif"))
    gt = st.GetGeoTransform()
    xmin = gt[0]
    ymax = gt[3]
    xmax = xmin + gt[1] * st.RasterXSize
    ymin = ymax + gt[5] * st.RasterYSize
    warp = gdal.Warp(
        "", wc_ds, format="MEM", outputBounds=(xmin, ymin, xmax, ymax),
        xRes=10, yRes=10, resampleAlg="near", outputType=gdal.GDT_Byte,
    )
    wc = warp.GetRasterBand(1).ReadAsArray()
    all_valid = stats["all_valid_mask"]
    slope = stats["slope"]
    rows = []
    for c in (10, 30, 40, 50, 60, 80):
        m = wc == c
        m_all = m & all_valid
        means = []
        valid_counts = []
        for a in arrs:
            mm = m & (a != -9999)
            means.append(round(float(a[mm].mean()), 4))
            valid_counts.append(int(mm.sum()))
        rows.append({
            "wc_code": c,
            "class": WC_NAMES[c],
            "class_zh": WC_ZH[c],
            "pixels_total": int(m.sum()),
            "pixels_all5": int(m_all.sum()),
            "valid_counts": valid_counts,
            "means": means,
            "mean_2019": means[0],
            "mean_2020": means[1],
            "mean_2021": means[2],
            "mean_2022": means[3],
            "mean_2023": means[4],
            "delta_2022_2023": round(means[4] - means[3], 4),
            "slope_all5": round(float(np.nanmean(slope[m_all])), 5) if m_all.any() else None,
        })
    return {
        "grid": {"size": [st.RasterXSize, st.RasterYSize], "gt": [round(v, 4) for v in gt]},
        "wc_total": int(np.isin(wc, [10, 30, 40, 50, 60, 80]).sum()),
        "rows": rows,
    }


def print_key(stats: dict, median: dict) -> None:
    for y in stats["yearly"]:
        print(
            f"{y['year']} valid_px {y['valid_px']} valid% {y['valid_pct']:.2f} "
            f"mean {y['mean']:.4f} median {y['median']:.4f} std {y['std']:.4f} "
            f"min {y['min']:.4f} max {y['max']:.4f}"
        )
    print(f"all-5-valid px {stats['all_valid_px']} pct {stats['all_valid_pct']:.2f}")
    p = stats["pairs"]
    for key, label in [("2019_2023", "2019->2023"), ("2019_2022", "2019->2022"),
                       ("2022_2023", "2022->2023"), ("2020_2021", "2020->2021")]:
        v = p[key]
        print(
            f"{label} mean_delta {v['mean_delta']:.4f} median_delta {v['median_delta']:.4f} "
            f"up>0.1% {v['up_gt_0.1_pct']:.2f} down<-0.1% {v['down_lt_neg0.1_pct']:.2f} "
            f"|d|>0.1% {v['abs_gt_0.1_pct']:.2f} |d|>0.2% {v['abs_gt_0.2_pct']:.2f}"
        )
    c = stats["common_2019_2023"]
    print(
        f"common-valid 2019->2023 mean {c['mean_delta']:.4f} median {c['median_delta']:.4f} "
        f"up>0.1% {c['up_gt_0.1_pct']:.2f} down<-0.1% {c['down_lt_neg0.1_pct']:.2f}"
    )
    s = stats["slope_stats"]
    print(
        f"OLS slope mean {s['mean']:.5f} p5 {s['p5']:.5f} p95 {s['p95']:.5f} "
        f"slope>0.01% {s['gt_0.01_pct']:.2f} slope<-0.01% {s['lt_neg0.01_pct']:.2f}"
    )
    print("adjacent corr " + " / ".join(f"{v:.4f}" for v in stats["adjacent_corr"].values()))
    print(f"median raster mean {median['mean']:.4f} min {median['min']:.4f} max {median['max']:.4f}")


def main() -> None:
    loaded = load_stack()
    stats = compute_stats(loaded)
    median = compute_median()
    print_key(stats, median)
    strata = compute_strata(loaded, stats)
    for row in strata["rows"]:
        print(
            f"{row['class']:<6} pixels {row['pixels_total']} all5 {row['pixels_all5']} "
            f"means {row['means']} slope {row['slope_all5']}"
        )


if __name__ == "__main__":
    main()