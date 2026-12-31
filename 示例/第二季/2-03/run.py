# -*- coding: utf-8 -*-
"""2-03 一键复现：成都主城 10 m 栅格适宜性评价 + 三套权重敏感性。

运行（任意 cwd）：python 示例/第二季/2-03/run.py
方法：坡度分段反转、WorldCover 查表、道路可达距离（EDT 近似）、水体避让距离（EDT 近似），加权叠置 0–100；
基准权重 0.25/0.25/0.30/0.20，另跑地形优先与可达优先两套，比较 Jaccard 与 Spearman。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from osgeo import gdal, ogr, osr
from scipy import ndimage, stats

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (EP_DIR, *EP_DIR.parents) if (p / "数据").is_dir() and (p / "视频文案").is_dir())
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
import demo_utils as du  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
UTM_EPSG = 32648
WC_LABELS = {10: "树木", 30: "草地", 40: "农田", 50: "建成区", 60: "裸地/稀疏植被", 80: "永久水体"}
WC_SCORE = {10: 85, 30: 90, 40: 60, 50: 35, 60: 70, 80: 10}
SLOPE_BREAKS = [2, 5, 8, 15]
SLOPE_SCORES = [100, 85, 65, 35, 10]
ROAD_BREAKS = [100, 300, 600, 1000, 2000]
ROAD_SCORES = [90, 80, 65, 50, 35, 20]          # 可达性效益型：越近路网越方便
WATER_BREAKS = [100, 300, 500, 1000, 2000]
WATER_SCORES = [25, 40, 55, 70, 85, 95]          # 避让成本型：水体本身不可建，近水岸留退距
WEIGHTS = {
    "base": {"label": "基准 0.25/0.25/0.30/0.20", "slope": 0.25, "worldcover": 0.25, "road_dist": 0.30, "water_dist": 0.20},
    "terrain_first": {"label": "地形优先 0.50/0.15/0.20/0.15", "slope": 0.50, "worldcover": 0.15, "road_dist": 0.20, "water_dist": 0.15},
    "access_first": {"label": "可达优先 0.15/0.20/0.50/0.15", "slope": 0.15, "worldcover": 0.20, "road_dist": 0.50, "water_dist": 0.15},
}
SCORE_KEYS = ("slope", "worldcover", "road_dist", "water_dist")


def _epsg(ds) -> int:
    srs = osr.SpatialReference()
    srs.ImportFromWkt(ds.GetProjection())
    return int(srs.GetAuthorityCode(None))


def _write_tif(path: Path, arr: np.ndarray, template_ds, dtype=gdal.GDT_Float32, nodata=None, options=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), template_ds.RasterXSize, template_ds.RasterYSize, 1, dtype, options=options or [])
    ds.SetGeoTransform(template_ds.GetGeoTransform())
    ds.SetProjection(template_ds.GetProjection())
    band = ds.GetRasterBand(1)
    if nodata is not None:
        band.SetNoDataValue(nodata)
    band.WriteArray(arr)
    band.FlushCache()
    ds.FlushCache()
    ds = None


def _piecewise(d: np.ndarray, breaks, scores) -> np.ndarray:
    idx = np.searchsorted(np.asarray(breaks, dtype="float64"), d, side="right")
    return np.asarray(scores, dtype="float32")[idx]


def _rasterize_mask(gdf_utm: gpd.GeoDataFrame, template_ds, all_touched: bool) -> np.ndarray:
    w, h = template_ds.RasterXSize, template_ds.RasterYSize
    ds = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Byte)
    ds.SetGeoTransform(template_ds.GetGeoTransform())
    ds.SetProjection(template_ds.GetProjection())
    ds.GetRasterBand(1).Fill(0)
    src_ds = ogr.GetDriverByName("MEM").CreateDataSource("mem")
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(UTM_EPSG)
    lyr = src_ds.CreateLayer("l", srs, geom_type=ogr.wkbUnknown)
    for geom in gdf_utm.geometry:
        feat = ogr.Feature(lyr.GetLayerDefn())
        feat.SetGeometry(ogr.CreateGeometryFromWkb(geom.wkb))
        lyr.CreateFeature(feat)
    gdal.RasterizeLayer(ds, [1], lyr, burn_values=[1], options=["ALL_TOUCHED=TRUE"] if all_touched else [])
    return ds.ReadAsArray() > 0


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    print("== 步骤 1：输入核对与模板确认 ==")
    dem_ds = gdal.Open(str(REPO_ROOT / "数据/04_DEM与地形/dem_chengdu_30m.tif"))
    slope_ds = gdal.Open(str(REPO_ROOT / "数据/04_DEM与地形/slope_chengdu.tif"))
    wc_ds = gdal.Open(str(REPO_ROOT / "数据/05_土地覆盖/worldcover_2021_chengdu.tif"))
    dj_ds = gdal.Open(str(REPO_ROOT / "数据/04_DEM与地形/slope_dujiangyan.tif"))
    slope_raw = slope_ds.ReadAsArray().astype("float64")
    slope = slope_raw.astype("float32")
    wc = wc_ds.ReadAsArray()
    gts = [ds.GetGeoTransform() for ds in (dem_ds, slope_ds, wc_ds)]
    du.check(all(ds.RasterXSize == 1640 and ds.RasterYSize == 1290 for ds in (dem_ds, slope_ds, wc_ds)), "DEM/slope/WorldCover 均为 1640×1290")
    du.check(all(_epsg(ds) == UTM_EPSG for ds in (dem_ds, slope_ds, wc_ds)), "三份栅格均为 EPSG:32648")
    du.check(all(abs(g[1] - 10.0) < 1e-6 and abs(g[5] + 10.0) < 1e-6 for g in gts), "三份栅格均为 10 m 像元")
    du.check(gts[0] == gts[1] == gts[2], "三者 geoTransform 完全一致")
    gt = slope_ds.GetGeoTransform()
    extent = [gt[0], gt[0] + gt[1] * 1640, gt[3] + gt[5] * 1290, gt[3]]
    slope_min, slope_max, slope_mean, slope_std = float(slope_raw.min()), float(slope_raw.max()), float(slope_raw.mean()), float(slope_raw.std())
    du.check(abs(slope_min - 0.0) < 1e-6 and abs(slope_max - 24.706) < 0.01, f"坡度范围 {slope_min:.3f}–{slope_max:.3f}°")
    du.check(abs(slope_mean - 2.412) < 0.005, f"坡度均值 {slope_mean:.3f}°")
    wc_vals, wc_cnt = np.unique(wc, return_counts=True)
    wc_set = set(int(v) for v in wc_vals)
    du.check(wc_set == {10, 30, 40, 50, 60, 80}, f"WorldCover 唯一值仅 10/30/40/50/60/80（实测 {sorted(wc_set)}）")
    wc_expected_pct = {10: 25.56, 30: 4.44, 40: 11.16, 50: 54.91, 60: 3.50, 80: 0.43}
    wc_rows = []
    for v, c in zip(wc_vals.tolist(), wc_cnt.tolist()):
        pct = c / wc.size * 100
        du.check(abs(pct - wc_expected_pct[v]) < 0.02, f"WorldCover {v} {WC_LABELS[v]} 占比 {pct:.2f}%（预期 {wc_expected_pct[v]}%）")
        wc_rows.append({"code": int(v), "label": WC_LABELS[int(v)], "pixels": int(c), "percent": round(pct, 2), "area_km2": round(c * 100 / 1e6, 2)})
    du.write_csv(OUT / "worldcover_stats.csv", wc_rows)
    du.check(sum(r["pixels"] for r in wc_rows) == 2_115_600, "WorldCover 像元合计 2,115,600")
    print("  WorldCover:", {r["code"]: r["percent"] for r in wc_rows})

    print("== 步骤 2：坡度分布检查 ==")
    valid_slope = slope_raw[slope_raw != -9999]
    pctiles = {f"P{p}": round(float(np.percentile(valid_slope, p)), 3) for p in (50, 90, 95, 99)}
    for k, exp in (("P50", 2.124), ("P90", 4.300), ("P95", 5.265), ("P99", 7.585)):
        du.check(abs(pctiles[k] - exp) < 0.003, f"坡度 {k} = {pctiles[k]}°（预期约 {exp}°）")
    thr_share = {f"gt_{t}deg": round(float((slope_raw > t).mean() * 100), 2) for t in (5, 8, 15)}
    le2 = round(float((slope_raw <= 2).mean() * 100), 2)
    du.check(thr_share["gt_5deg"] == 5.94 and thr_share["gt_8deg"] == 0.78 and thr_share["gt_15deg"] == 0.02 and le2 == 46.19,
             f"坡度占比：≤2° {le2}%，>5° {thr_share['gt_5deg']}%，>8° {thr_share['gt_8deg']}%，>15° {thr_share['gt_15deg']}%")
    dj = dj_ds.ReadAsArray().astype("float64")
    dj = dj[dj != -9999]
    du.check(abs(float(dj.mean()) - 27.81) < 0.02 and abs(float(dj.max()) - 84.87) < 0.02, f"都江堰对照坡度均值 {dj.mean():.2f}°、最大 {dj.max():.2f}°")
    slope_rows = [{"stat": "min_deg", "value": round(slope_min, 3)}, {"stat": "max_deg", "value": round(slope_max, 3)},
                  {"stat": "mean_deg", "value": round(slope_mean, 3)}, {"stat": "std_deg", "value": round(slope_std, 3)},
                  *[{"stat": k, "value": v} for k, v in pctiles.items()],
                  {"stat": "le_2deg_pct", "value": le2}, {"stat": "gt_5deg_pct", "value": thr_share["gt_5deg"]},
                  {"stat": "gt_8deg_pct", "value": thr_share["gt_8deg"]}, {"stat": "gt_15deg_pct", "value": thr_share["gt_15deg"]},
                  {"stat": "dujiangyan_slope_mean_deg", "value": round(float(dj.mean()), 2)},
                  {"stat": "dujiangyan_slope_max_deg", "value": round(float(dj.max()), 2)}]
    du.write_csv(OUT / "slope_distribution.csv", slope_rows)
    du.write_json(OUT / "input_stats.json", {
        "template": {"width": 1640, "height": 1290, "epsg": UTM_EPSG, "pixel_size_m": 10, "geotransform": list(gt),
                     "extent_utm": extent, "area_per_pixel_m2": 100},
        "dem": {"path": "数据/04_DEM与地形/dem_chengdu_30m.tif", "nodata": -9999},
        "slope": {"path": "数据/04_DEM与地形/slope_chengdu.tif", "min_deg": round(slope_min, 3), "max_deg": round(slope_max, 3),
                  "mean_deg": round(slope_mean, 3), "std_deg": round(slope_std, 3), "percentiles": pctiles,
                  "le_2deg_pct": le2, **{f"{k}_pct": v for k, v in thr_share.items()}},
        "worldcover": {"path": "数据/05_土地覆盖/worldcover_2021_chengdu.tif", "classes": wc_rows},
        "dujiangyan_control": {"path": "数据/04_DEM与地形/slope_dujiangyan.tif", "mean_deg": round(float(dj.mean()), 2), "max_deg": round(float(dj.max()), 2),
                               "note": "地形起伏对照，仅作阈值合理性说明，不参与成都 AOI 打分"},
    })

    print("== 步骤 3：距离层栅格化（道路、水体） ==")
    roads = gpd.read_file(REPO_ROOT / "数据/02_城市OSM/chengdu_osm.gpkg", layer="roads").to_crs(UTM_EPSG)
    water = gpd.read_file(REPO_ROOT / "数据/02_城市OSM/chengdu_osm.gpkg", layer="water").to_crs(UTM_EPSG)
    du.check(len(roads) == 7685 and len(water) == 160, f"OSM roads {len(roads)}、water {len(water)} 投影到 EPSG:32648")
    road_mask = _rasterize_mask(roads, slope_ds, all_touched=True)
    water_mask = _rasterize_mask(water, slope_ds, all_touched=False)
    road_share = float(road_mask.mean() * 100)
    water_share = float(water_mask.mean() * 100)
    du.check(0 < road_mask.mean() < 0.5, f"道路掩膜有效（{road_share:.2f}% 像元）")
    du.check(0 < water_mask.mean() < 0.1, f"水体掩膜有效（{water_share:.2f}% 像元）")
    d_road = (ndimage.distance_transform_edt(~road_mask) * 10.0).astype("float32")
    d_water = (ndimage.distance_transform_edt(~water_mask) * 10.0).astype("float32")
    # 校验：道路掩膜内距离为 0（1 像元），AOI 最远点道路距离应为公里级
    du.check(float(d_road[road_mask].max()) == 0.0, "道路掩膜像元到道路距离为 0.0 m")
    du.check(float(d_road.max()) > 5000.0, f"AOI 内最远道路距离 {float(d_road.max()):.0f} m（公里级，合理）")
    dist_stats = {"road_mask_pct": round(road_share, 2), "water_mask_pct": round(water_share, 2),
                  "road_dist_m": {"min": 0.0, "median": round(float(np.median(d_road)), 1), "mean": round(float(d_road.mean()), 1), "max": round(float(d_road.max()), 1)},
                  "water_dist_m": {"min": 0.0, "median": round(float(np.median(d_water)), 1), "mean": round(float(d_water.mean()), 1), "max": round(float(d_water.max()), 1)},
                  "note": "EPSG:32648 下 10 m 模板栅格化后用 scipy.ndimage.distance_transform_edt(~mask)*10 近似；道路 ALL_TOUCHED，水体不 ALL_TOUCHED"}
    print("  distance:", dist_stats["road_dist_m"], dist_stats["water_dist_m"])
    du.write_json(OUT / "distance_layers.json", dist_stats)

    print("== 步骤 4：标准化、打分与加权叠置 ==")
    s_slope = _piecewise(slope, SLOPE_BREAKS, SLOPE_SCORES)
    lut = np.zeros(256, dtype="float32")
    for k, v in WC_SCORE.items():
        lut[k] = v
    s_wc = lut[wc]
    s_road = _piecewise(d_road, ROAD_BREAKS, ROAD_SCORES)
    s_water = _piecewise(d_water, WATER_BREAKS, WATER_SCORES)
    layer_scores = {"slope": s_slope, "worldcover": s_wc, "road_dist": s_road, "water_dist": s_water}
    layer_stats = {}
    for k, arr in layer_scores.items():
        du.check(0 <= float(arr.min()) and float(arr.max()) <= 100, f"打分层 {k} 范围 0–100（{arr.min()}–{arr.max()}）")
        layer_stats[k] = {"min": round(float(arr.min()), 2), "max": round(float(arr.max()), 2), "mean": round(float(arr.mean()), 2),
                          "std": round(float(arr.std()), 3)}
    for k, w in WEIGHTS.items():
        total_w = sum(w[s] for s in SCORE_KEYS)
        du.check(abs(total_w - 1.0) < 1e-9, f"权重 {k} 之和 = {total_w:.2f}")
    scores = {}
    for k, w in WEIGHTS.items():
        s = sum(w[key] * layer_scores[key] for key in SCORE_KEYS)
        du.check(not np.isnan(s).any(), f"权重 {k} 得分无 NaN")
        scores[k] = s.astype("float32")
    base = scores["base"]
    du.check(float(base[wc == 80].mean()) < float(base[wc != 80].mean()) - 5.0,
             f"水体像元适宜性明显低于非水体（{base[wc == 80].mean():.2f} vs {base[wc != 80].mean():.2f}）")
    # 分位数分 5 级（等频）并统计面积
    q5 = np.quantile(base, [0.2, 0.4, 0.6, 0.8])
    cls = (np.digitize(base, q5, right=False) + 1).astype("uint8")
    du.check(set(np.unique(cls).tolist()) == {1, 2, 3, 4, 5}, "基准分级为 1–5 级")
    class_rows = []
    for c in range(1, 6):
        n = int((cls == c).sum())
        class_rows.append({"class": c, "label": f"等级 {c}", "pixels": n, "area_km2": round(n * 100 / 1e6, 2),
                           "share_pct": round(n / cls.size * 100, 2),
                           "score_min": round(float(base[cls == c].min()), 2), "score_max": round(float(base[cls == c].max()), 2)})
    du.write_csv(OUT / "suitability_area_by_class.csv", class_rows)

    tif_opts_f = ["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES", "ZLEVEL=9"]
    tif_opts_b = ["COMPRESS=DEFLATE", "TILED=YES", "ZLEVEL=9"]
    _write_tif(OUT / "suitability_base.tif", base, slope_ds, gdal.GDT_Float32, options=tif_opts_f)
    _write_tif(OUT / "suitability_base_classes.tif", cls, slope_ds, gdal.GDT_Byte, options=tif_opts_b)
    _write_tif(OUT / "suitability_terrain_first.tif", scores["terrain_first"], slope_ds, gdal.GDT_Float32, options=tif_opts_f)
    _write_tif(OUT / "suitability_access_first.tif", scores["access_first"], slope_ds, gdal.GDT_Float32, options=tif_opts_f)
    for fn, dt in (("suitability_base.tif", "Float32"), ("suitability_base_classes.tif", "Byte"),
                   ("suitability_terrain_first.tif", "Float32"), ("suitability_access_first.tif", "Float32")):
        ds = gdal.Open(str(OUT / fn))
        du.check((ds.RasterXSize, ds.RasterYSize, _epsg(ds), gdal.GetDataTypeName(ds.GetRasterBand(1).DataType)) == (1640, 1290, UTM_EPSG, dt),
                 f"{fn} 与模板同网格（1640×1290、EPSG:32648、{dt}）")

    print("== 步骤 5：敏感性分析（三套权重） ==")
    top = {}
    sens_rows = []
    thresholds = {}
    for k, s in scores.items():
        thr = float(np.quantile(s, 0.90))
        thresholds[k] = round(thr, 2)
        top[k] = s >= thr
        sens_rows.append({"weight_set": k, "label": WEIGHTS[k]["label"], "p90_threshold": round(thr, 2),
                          "high_suitability_pixels": int(top[k].sum()), "high_suitability_share_pct": round(float(top[k].mean() * 100), 2)})
    pairs = [("base", "terrain_first"), ("base", "access_first"), ("terrain_first", "access_first")]
    jaccard = {}
    spearman = {}
    for a, b in pairs:
        jac = float((top[a] & top[b]).sum() / (top[a] | top[b]).sum())
        rho = float(stats.spearmanr(scores[a].ravel(), scores[b].ravel()).statistic)
        jaccard[f"{a}__{b}"] = round(jac, 4)
        spearman[f"{a}__{b}"] = round(rho, 4)
        sens_rows.append({"weight_set": f"{a} vs {b}", "label": "Jaccard(top10%) / Spearman(full)",
                          "p90_threshold": None, "high_suitability_pixels": None, "high_suitability_share_pct": None,
                          "jaccard_top10": round(jac, 4), "spearman_score": round(rho, 4)})
    # 高适宜区 WorldCover 构成
    comp_rows = []
    for k in scores:
        comp = {}
        for code in (10, 30, 40, 50, 60, 80):
            comp[code] = round(float((top[k] & (wc == code)).sum() / top[k].sum() * 100), 2)
        comp_rows.append({"weight_set": k, "label": WEIGHTS[k]["label"], **{WC_LABELS[c]: comp[c] for c in (10, 30, 40, 50, 60, 80)}})
    du.write_csv(OUT / "sensitivity_class_composition.csv", comp_rows)
    # 权重表 + 打分规则 + 各层统计
    du.write_json(OUT / "weights_and_scores.json", {
        "criteria": {
            "slope": {"direction": "cost（越陡越低分）", "type": "分段反转", "breaks_deg": SLOPE_BREAKS, "scores": SLOPE_SCORES,
                      "rule": "≤2°→100；2–5°→85；5–8°→65；8–15°→35；>15°→10"},
            "worldcover": {"direction": "查表（类别无大小意义）", "type": "查表", "mapping": {str(k): v for k, v in WC_SCORE.items()},
                           "rule": "10 树木 85；30 草地 90；40 农田 60；50 建成区 35；60 裸地 70；80 水体 10"},
            "road_dist": {"direction": "benefit（越近越方便）", "type": "分段", "breaks_m": ROAD_BREAKS, "scores": ROAD_SCORES,
                          "rule": "≤100 m→90；100–300→80；300–600→65；600–1000→50；1000–2000→35；>2000→20"},
            "water_dist": {"direction": "cost（近水岸留退距）", "type": "分段", "breaks_m": WATER_BREAKS, "scores": WATER_SCORES,
                           "rule": "≤100 m→25；100–300→40；300–500→55；500–1000→70；1000–2000→85；>2000→95"},
        },
        "weights": WEIGHTS, "layer_score_stats": layer_stats,
        "base_score_stats": {"min": round(float(base.min()), 2), "max": round(float(base.max()), 2), "mean": round(float(base.mean()), 2), "std": round(float(base.std()), 2)},
        "water_pixels_mean_score": round(float(base[wc == 80].mean()), 2), "nonwater_pixels_mean_score": round(float(base[wc != 80].mean()), 2),
        "class_thresholds_quantile": [round(float(v), 2) for v in q5],
        "note": "打分为教学示意；水体距离采用避让退距口径（非亲水效益），WorldCover 80 本身给 10 分；权重变化不改变各层打分。",
    })
    metric_fields = ["weight_set", "label", "p90_threshold", "high_suitability_pixels", "high_suitability_share_pct", "jaccard_top10", "spearman_score"]
    du.write_csv(OUT / "sensitivity_metrics.csv", sens_rows, fieldnames=metric_fields)

    print("== 生成图件 ==")
    make_suitability_maps(base, cls, q5, extent, slope_ds)
    make_sensitivity_map(scores, top, thresholds, extent, slope_ds)
    make_sensitivity_chart(jaccard, spearman, comp_rows, thresholds, sens_rows)

    summary = {
        "episode": "2-03", "generated_at": datetime.now().isoformat(timespec="seconds"),
        "template": {"width": 1640, "height": 1290, "epsg": UTM_EPSG, "pixel_size_m": 10, "cell_area_m2": 100},
        "worldcover_pct": {r["label"]: r["percent"] for r in wc_rows},
        "slope": {"min_deg": round(slope_min, 3), "max_deg": round(slope_max, 3), "mean_deg": round(slope_mean, 3), "std_deg": round(slope_std, 3),
                  "percentiles": pctiles, "le_2deg_pct": le2, **{f"{k}_pct": v for k, v in thr_share.items()}},
        "distance_layers": dist_stats,
        "layer_score_stats": layer_stats,
        "weights": WEIGHTS,
        "score_stats": {k: {"min": round(float(s.min()), 2), "max": round(float(s.max()), 2), "mean": round(float(s.mean()), 2), "std": round(float(s.std()), 2)} for k, s in scores.items()},
        "base_classes": {"thresholds_quantile": [round(float(v), 2) for v in q5], "areas_km2": {str(r["class"]): r["area_km2"] for r in class_rows}, "pixels": {str(r["class"]): r["pixels"] for r in class_rows}},
        "sensitivity": {"p90_thresholds": thresholds,
                        "high_suitability_pixels": {k: int(v.sum()) for k, v in top.items()},
                        "jaccard_top10": jaccard, "spearman_full": spearman,
                        "high_suitability_worldcover_pct": {r["weight_set"]: {k: r[k] for k in ("树木", "草地", "农田", "建成区", "裸地/稀疏植被", "永久水体")} for r in comp_rows}},
        "water_check": {"water_pixels_mean_score": round(float(base[wc == 80].mean()), 2), "nonwater_pixels_mean_score": round(float(base[wc != 80].mean()), 2),
                        "water_pixels_in_top10pct": int(((base >= thresholds["base"]) & (wc == 80)).sum())},
        "data_notes": ["成都 AOI 坡度平缓（均值 2.412°），地形层区分度有限；WorldCover 2021 10 m；10 m 栅格距离为 EDT 近似；分值主观仅示意；不用于正式规划"],
        "outputs": ["outputs/summary.json", "outputs/input_stats.json", "outputs/worldcover_stats.csv", "outputs/slope_distribution.csv",
                    "outputs/distance_layers.json", "outputs/weights_and_scores.json", "outputs/suitability_area_by_class.csv",
                    "outputs/sensitivity_metrics.csv", "outputs/sensitivity_class_composition.csv", "outputs/suitability_base.tif",
                    "outputs/suitability_base_classes.tif", "outputs/suitability_terrain_first.tif", "outputs/suitability_access_first.tif",
                    "outputs/suitability_base.png", "outputs/sensitivity_comparison.png", "outputs/sensitivity_jaccard.png"],
        "elapsed_s": round(time.time() - t0, 2), "checks": {"all_passed": True},
    }
    du.write_json(OUT / "summary.json", summary)

    print("== 运行 pytest ==")
    env = os.environ.copy(); env["PYTHONIOENCODING"] = "utf-8"
    pt = subprocess.run([sys.executable, "-m", "pytest", str(EP_DIR / "tests"), "-q"], cwd=str(REPO_ROOT), env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    pout = (pt.stdout or "") + ("\n[stderr]\n" + pt.stderr if pt.stderr.strip() else "")
    du.write_text(OUT / "pytest_output.txt", pout.replace(str(REPO_ROOT), "."))
    print(pout.strip())
    du.check(pt.returncode == 0, "pytest 通过")
    summary["tests"] = {"command": "python -m pytest 示例/第二季/2-03/tests -q", "result": "passed", "output": "outputs/pytest_output.txt"}
    summary["outputs"].append("outputs/pytest_output.txt")
    summary["elapsed_s"] = round(time.time() - t0, 2)
    du.write_json(OUT / "summary.json", summary)
    print(f"SUMMARY -> {(OUT / 'summary.json').as_posix()}  ({time.time() - t0:.1f}s)")
    return 0

def _map_axes(ax, extent, title):
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("EPSG:32648 东坐标（m）", fontsize=8.5)
    ax.set_ylabel("EPSG:32648 北坐标（m）", fontsize=8.5)
    ax.tick_params(labelsize=7.5)


def make_suitability_maps(base, cls, q5, extent, template_ds) -> None:
    plt, font = du.setup_matplotlib()
    from matplotlib.colors import BoundaryNorm, ListedColormap
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.5), gridspec_kw={"wspace": 0.28})
    ax = axes[0]
    im = ax.imshow(base, extent=extent, cmap="RdYlGn", vmin=50, vmax=85)
    _map_axes(ax, extent, "基准适宜性得分（0–100，权重 0.25/0.25/0.30/0.20）")
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("适宜性得分", fontsize=8.5)
    ax.text(0.015, 0.985, f"均值 {base.mean():.2f}，标准差 {base.std():.2f}\nmin {base.min():.1f} / max {base.max():.1f}", transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(facecolor="white", alpha=0.88, edgecolor="none"))
    ax = axes[1]
    colors = ["#b2182b", "#ef8a62", "#f7f7f7", "#67a9cf", "#2166ac"]
    cmap = ListedColormap(colors)
    norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5, 4.5, 5.5], cmap.N)
    im2 = ax.imshow(cls, extent=extent, cmap=cmap, norm=norm, interpolation="nearest")
    _map_axes(ax, extent, "基准适宜性分级（分位数 5 级，各级约 20% 像元）")
    cbar = fig.colorbar(im2, ax=ax, fraction=0.046, pad=0.03, ticks=[1, 2, 3, 4, 5])
    cbar.set_label("等级（1 低 → 5 高）", fontsize=8.5)
    ax.text(0.015, 0.985, "分位阈值：" + " / ".join(f"{q:.2f}" for q in q5) + "\n1 km² ≈ 10,000 像元（10 m）", transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(facecolor="white", alpha=0.88, edgecolor="none"))
    fig.suptitle("2-03 成都主城 10 m 栅格适宜性评价（公园选址教学示意）", fontsize=14, y=1.01)
    du.add_figure_note(fig, "数据：ESA WorldCover 2021 v200（CC BY 4.0）；坡度：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；道路/水体：© OpenStreetMap contributors（ODbL 1.0）｜ EPSG:32648 · 1640×1290 · 仅方法教学，不用于正式规划", y=-0.02, fontsize=7.3)
    du.save_fig(fig, OUT / "suitability_base.png", dpi=140)


def make_sensitivity_map(scores, top, thresholds, extent, template_ds) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(2, 2, figsize=(11.2, 8.6), gridspec_kw={"wspace": 0.20, "hspace": 0.34})
    titles = {"base": "基准 0.25/0.25/0.30/0.20", "terrain_first": "地形优先 0.50/0.15/0.20/0.15", "access_first": "可达优先 0.15/0.20/0.50/0.15"}
    im = None
    for ax, k in zip(axes.ravel()[:3], ("base", "terrain_first", "access_first")):
        im = ax.imshow(scores[k], extent=extent, cmap="RdYlGn", vmin=45, vmax=92)
        ax.set_title(f"{titles[k]}\n均值 {scores[k].mean():.1f}，SD {scores[k].std():.1f}", fontsize=10.5)
        ax.set_xlabel("EPSG:32648 东坐标（m）", fontsize=8.5); ax.set_ylabel("北坐标（m）", fontsize=8.5)
        ax.tick_params(labelsize=7, rotation=20)
        ax.text(0.02, 0.98, f"前 10% 阈值 {thresholds[k]:.2f}\n高适宜 {int(top[k].sum()):,} 像元", transform=ax.transAxes, va="top", fontsize=8,
                bbox=dict(facecolor="white", alpha=0.88, edgecolor="none"))
    ax = axes.ravel()[3]
    names = ["基准", "地形优先", "可达优先"]
    vals = [int(top[k].sum()) for k in ("base", "terrain_first", "access_first")]
    bars = ax.bar(names, vals, color=["#1b9e77", "#d95f02", "#7570b3"], width=0.55)
    ax.set_title("前 10% 高适宜像元数与面积\n（色标：45–92，四舍五入到整数）", fontsize=10.5)
    ax.set_ylabel("像元数（个）", fontsize=8.5)
    ax.tick_params(labelsize=8.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 3500, f"{v:,}\n{v*100/1e6:.1f} km²", ha="center", va="bottom", fontsize=8.5)
    ax.set_ylim(0, max(vals) * 1.30)
    cax = fig.add_axes([0.925, 0.56, 0.014, 0.28])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("适宜性得分（三图共用色标）", fontsize=8)
    fig.suptitle("2-03 三套权重的适宜性得分与高适宜区（前 10%）对比", fontsize=14, y=0.98)
    du.add_figure_note(fig, "数据：ESA WorldCover 2021（CC BY 4.0）、Mapzen/SRTMGL1（CC BY 4.0）、© OpenStreetMap contributors（ODbL 1.0）｜ EPSG:32648 · 10 m · 1640×1290｜ 评分与权重为教学示意，不用于正式规划", y=0.005, fontsize=7.3)
    du.save_fig(fig, OUT / "sensitivity_comparison.png", dpi=135)


def make_sensitivity_chart(jaccard, spearman, comp_rows, thresholds, sens_rows) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"wspace": 0.26, "width_ratios": [1.05, 1.15]})
    # 左：Jaccard 与 Spearman
    ax = axes[0]
    labels = ["基准 vs\n地形优先", "基准 vs\n可达优先", "地形优先 vs\n可达优先"]
    keys = ["base__terrain_first", "base__access_first", "terrain_first__access_first"]
    jac = [jaccard[k] for k in keys]
    rho = [spearman[k] for k in keys]
    x = np.arange(3)
    b1 = ax.bar(x - 0.19, jac, width=0.36, color="#d95f02", label="Jaccard（前 10% 高适宜区）")
    b2 = ax.bar(x + 0.19, rho, width=0.36, color="#1b9e77", label="Spearman（全像素得分）")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.015, f"{b.get_height():.3f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylim(0, 1.15); ax.set_ylabel("相似度 / 相关系数")
    ax.set_title("权重敏感性：Jaccard 与 Spearman", fontsize=11)
    ax.legend(fontsize=8, loc="upper left", framealpha=0.9)
    ax.axhline(1.0, color="#999999", linewidth=0.6, linestyle=":")
    # 右：高适宜区 WorldCover 构成（堆叠条）
    ax = axes[1]
    wkeys = ["base", "terrain_first", "access_first"]
    names = ["基准", "地形优先", "可达优先"]
    classes = ["树木", "草地", "农田", "建成区", "裸地/稀疏植被", "永久水体"]
    colors = ["#1b7837", "#a6dba0", "#e7d4a4", "#d73027", "#bbbbbb", "#4575b4"]
    bottom = np.zeros(3)
    for cls_name, col in zip(classes, colors):
        vals = np.array([next(r[cls_name] for r in comp_rows if r["weight_set"] == k) for k in wkeys])
        ax.bar(names, vals, bottom=bottom, color=col, width=0.55, label=cls_name, edgecolor="white", linewidth=0.6)
        for i, (v, b) in enumerate(zip(vals, bottom)):
            if v >= 6:
                ax.text(i, b + v / 2, f"{v:.1f}%", ha="center", va="center", fontsize=8, color="white" if cls_name in ("建成区", "树木", "永久水体") else "#222222")
        bottom += vals
    ax.set_ylim(0, 108); ax.set_ylabel("占前 10% 高适宜像元的比例（%）")
    ax.set_title("高适宜区（前 10%）的 WorldCover 构成", fontsize=11)
    ax.legend(fontsize=7.6, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3, frameon=False)
    fig.suptitle("2-03 三套权重敏感性：排序相关、前 10% 重合度与地类构成", fontsize=13, y=1.02)
    du.add_figure_note(fig, f"阈值：基准 {thresholds['base']:.2f}、地形优先 {thresholds['terrain_first']:.2f}、可达优先 {thresholds['access_first']:.2f}（各套得分分位数 P90）｜ 数据：ESA WorldCover 2021 / Mapzen SRTM / © OpenStreetMap contributors", y=-0.08, fontsize=7.3)
    du.save_fig(fig, OUT / "sensitivity_jaccard.png", dpi=140)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(main())