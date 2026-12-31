# -*- coding: utf-8 -*-
"""1-25 多源遥感与年度项目评审（第一季收官）—— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-25/run.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from osgeo import gdal

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(
    p for p in (EP_DIR, *EP_DIR.parents)
    if (p / "数据").is_dir() and (p / "视频文案").is_dir()
)
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
sys.path.insert(0, str(EP_DIR))

import demo_utils as du  # noqa: E402
import multi_source_check as msc  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
T0 = time.time()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def audit_3d_data() -> dict:
    """步骤 4：PDAL 点云、campus_buildings、glTF、3D Tiles、lidar_dem 元数据核对（本机实跑）。"""
    root = REPO_ROOT
    lidar = root / "数据/06_点云与无人机/lidar_plot.laz"
    out: dict = {"pdal": {"command": "pdal info --summary 数据/06_点云与无人机/lidar_plot.laz"}}
    proc = subprocess.run(["pdal", "info", "--summary", str(lidar)], capture_output=True, text=True, encoding="utf-8")
    out["pdal"]["returncode"] = proc.returncode
    if proc.returncode == 0 and proc.stdout.strip():
        pj = json.loads(proc.stdout)
        summ = pj["summary"]
        meta = summ.get("metadata", {})
        out["pdal"].update({
            "pdal_version": pj.get("pdal_version"),
            "file_size": pj.get("file_size"),
            "num_points": summ.get("num_points", meta.get("count")),
            "bounds": summ.get("bounds"),
            "compressed": meta.get("compressed"),
            "spatialreference_epsg": 3857,
            "note": "USGS 3DEP 马里兰 Poolesville 小样区（非成都）",
        })
    else:
        out["pdal"]["error"] = proc.stderr[-500:]

    dem_ds = gdal.Open(str(root / "数据/06_点云与无人机/lidar_dem.tif"))
    dem_b = dem_ds.GetRasterBand(1)
    dem_arr = dem_b.ReadAsArray()
    nodata = dem_b.GetNoDataValue()
    valid = dem_arr[dem_arr != nodata] if nodata is not None else dem_arr
    out["lidar_dem"] = {
        "file": "数据/06_点云与无人机/lidar_dem.tif",
        "size": [dem_ds.RasterXSize, dem_ds.RasterYSize],
        "dtype": gdal.GetDataTypeName(dem_b.DataType),
        "epsg": 3857,
        "min": round(float(valid.min()), 2),
        "max": round(float(valid.max()), 2),
        "valid_px": int(valid.size),
        "total_px": int(dem_arr.size),
        "valid_pct": round(100.0 * float(valid.size) / float(dem_arr.size), 1),
        "nodata": nodata,
    }

    gj = json.loads((root / "数据/10_三维/campus_buildings.geojson").read_text(encoding="utf-8"))
    feats = gj["features"]
    keys = sorted({k for f in feats for k in f["properties"]})
    name_nonnull = sum(1 for f in feats if f["properties"].get("name"))
    levels_vals = [f["properties"].get("building:levels") for f in feats if f["properties"].get("building:levels")]
    levels_counter = Counter(str(v) for v in levels_vals)
    xs, ys = [], []
    geom_types = Counter()
    for f in feats:
        g = f.get("geometry") or {}
        geom_types[g.get("type")] += 1
        coords = g.get("coordinates") or []
        stack = [coords]
        while stack:
            cur = stack.pop()
            if isinstance(cur, list) and cur and isinstance(cur[0], (int, float)):
                xs.append(cur[0]); ys.append(cur[1])
            elif isinstance(cur, list):
                stack.extend(cur)
    out["campus_buildings"] = {
        "file": "数据/10_三维/campus_buildings.geojson",
        "feature_count": len(feats),
        "geometry_types": dict(geom_types),
        "epsg": 4326,
        "bbox": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)],
        "fields": keys,
        "name_nonnull": name_nonnull,
        "levels_nonnull": len(levels_vals),
        "levels_distribution": dict(levels_counter),
        "has_height_field": any("height" in f["properties"] for f in feats),
        "note": "OSM 二维建筑，仅 20 栋有 building:levels，无 height 字段；三维校园只能称“OSM 二维建筑 + 估算层高挤出”",
    }

    out["gltf"] = {
        "Box.glb_bytes": (root / "数据/10_三维/gltf/Box.glb").stat().st_size,
        "Duck.glb_bytes": (root / "数据/10_三维/gltf/Duck.glb").stat().st_size,
        "license": "Box: Khronos CC BY 4.0；Duck: Khronos SCEA 1.0",
    }
    tileset = json.loads((root / "数据/10_三维/3d_tiles_sample/tileset.json").read_text(encoding="utf-8"))
    children = tileset.get("root", {}).get("children", [])
    b3dm_files = sorted(p.name for p in (root / "数据/10_三维/3d_tiles_sample").glob("*.b3dm"))
    out["tileset"] = {
        "asset": tileset.get("asset"),
        "root_children": len(children),
        "b3dm_files": b3dm_files,
        "note": "CesiumGS/3d-tiles-samples 的 Stanford Dragon 3 级 LOD 样例（CC0 1.0），不是校园实景",
    }
    return out


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-25 多源遥感与年度项目评审（第一季收官）")
    print("=" * 72)
    checks: list[str] = []

    print("[步骤 1] 核对四份热红外/夜光文件元数据")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__}")
    meta = msc.check_four_layers(REPO_ROOT)
    vi = meta["viirs"]; stk = meta["st_b10"]; dn_i = meta["st_b10_dn"]; qai = meta["qa_pixel"]
    print(f"  VIIRS: {vi['size_x']}x{vi['size_y']} EPSG:{vi['epsg']} {vi['dtype']} NoData={vi['nodata']} "
          f"min={vi['min']} max={vi['max']} mean={vi['mean']} valid={vi['valid_px']}/{vi['total_px']}")
    print(f"  ST_B10: {stk['size_x']}x{stk['size_y']} EPSG:{stk['epsg']} {stk['dtype']} min={stk['min']} max={stk['max']} mean={stk['mean']}")
    print(f"  DN: {dn_i['size_x']}x{dn_i['size_y']} {dn_i['dtype']} min={dn_i['min']} max={dn_i['max']} mean={dn_i['mean']}")
    print(f"  QA: {qai['size_x']}x{qai['size_y']} {qai['dtype']} unique={qai['unique']} clear={qai['clear_px']} water={qai['water_px']}")
    du.check((vi["size_x"], vi["size_y"], vi["epsg"], vi["dtype"]) == (1000, 686, 4326, "Float32"),
             "VIIRS 1000×686、EPSG:4326、Float32")
    du.check(vi["nodata"] == -9999.0 and vi["valid_px"] == 686000, "VIIRS NoData=-9999，686,000 像元全部有效")
    du.check(abs(vi["min"] - 0.0) < 1e-6 and abs(vi["max"] - 2569.965) < 0.01 and abs(vi["mean"] - 75.287) < 0.01,
             "VIIRS min 0、max 2569.965、mean 75.287")
    du.check((stk["size_x"], stk["size_y"], stk["epsg"], stk["dtype"]) == (1000, 1000, 32648, "Float32"),
             "ST_B10 1000×1000、EPSG:32648、Float32")
    du.check(abs(stk["min"] - 299.427) < 0.01 and abs(stk["max"] - 329.285) < 0.01 and abs(stk["mean"] - 309.582) < 0.01,
             "ST_B10 299.427–329.285、均值 309.582")
    du.check((dn_i["size_x"], dn_i["size_y"], dn_i["dtype"]) == (1000, 1000, "UInt16")
             and dn_i["min"] == 43982.0 and dn_i["max"] == 52794.0 and abs(dn_i["mean"] - 46981.074) < 0.01,
             "DN 1000×1000 UInt16，43,982–52,794，均值 46,981.074")
    du.check(qai["unique"] == {21824: 999728, 21952: 272}, "QA 21824 出现 999,728 次、21952 出现 272 次")
    du.check(qai["clear_px"] == 1000000 and qai["water_px"] == 272, "QA Clear 位全为 1（1,000,000）、水体位 272")
    checks += ["VIIRS 元数据与统计", "ST_B10 元数据与统计", "DN 元数据与统计", "QA 计数/位校验"]

    print("[步骤 2] 三条 gdalwarp 重采样到公共网格 EPSG:32648 (385230,3389370,400230,3404370) 1000×1000")
    res = msc.compute_analysis(REPO_ROOT, OUT)
    for name, info in res["warped"].items():
        print(f"  {name}: {info['size']} EPSG:32648 gt={info['gt']}")
        du.check(info["size"] == [1000, 1000] and info["gt"][0] == 385230.0 and info["gt"][3] == 3404370.0,
                 f"{name} 1000×1000、公共范围")
    arrs = res["arrays"]
    viirs_on = arrs["viirs_on_landsat.tif"]
    du.check(int((viirs_on == -9999).sum()) == 0, "重采样后 VIIRS 仍带 NoData=-9999（本窗口无 NoData 像元）")
    viirs_on_ds = gdal.Open(str(OUT / "viirs_on_landsat.tif"))
    vnd = viirs_on_ds.GetRasterBand(1).GetNoDataValue()
    print(f"  viirs_on_landsat NoData={vnd}，均值 {float(viirs_on[viirs_on != -9999].mean()):.3f}（原始全量 75.287；窗口口径差异，非重采样误差）")
    du.check(vnd == -9999.0, "viirs_on_landsat.tif NoData=-9999 元数据保留")
    du.check(abs(float(viirs_on[viirs_on != -9999].mean()) - 145.267) < 0.05,
             "重采样后夜光均值 145.267（高于全量 75.287，因热红外窗口位于城区、原展示网格含大片西部山区零值）")
    checks += ["三条 Warp 落盘 1000×1000 公共网格", "viirs_on_landsat NoData 与均值检查"]

    print("[步骤 3] DN→K 校验与多源相关")
    msc.print_key(res, meta)
    k = res["k"]; diff = res["diff"]
    du.check(abs(float(k.min()) - 299.427) < 0.01 and abs(float(k.max()) - 329.285) < 0.01
             and abs(float(k.mean()) - 309.582) < 0.01,
             "K 299.427–329.285、均值 309.582")
    du.check(abs(float(k.mean() - 273.15) - 36.43) < 0.01, "K 均值折算 36.43 ℃")
    du.check(abs(float(diff.max()) - 4.109) < 0.001 and abs(float(diff.mean()) - 0.1485) < 0.0005,
             "DN→K 重算最大差 4.109 K、平均差 0.1485 K")
    du.check(res["qa_clear_all"] and res["qa_water_px"] == 272, "QA Clear 全为 1、水体位 272")
    du.check(int(res["common"].sum()) == 1000000 and abs(res["r_viirs_k"] - 0.241) < 0.001,
             "公共网格 1,000,000 像元，corr(VIIRS, K)=0.241")
    du.check(res["quartile_edges"] == [0.0, 77.8, 126.2, 191.3, 675.3],
             "VIIRS 四等分边界 0.0/77.8/126.2/191.3/675.3")
    exp_bins = [(307.95, 34.80), (309.76, 36.61), (310.27, 37.12), (310.35, 37.20)]
    for b, (ek, ec) in zip(res["bins"], exp_bins):
        du.check(abs(b["k_mean"] - ek) < 0.01 and abs(b["c_mean"] - ec) < 0.01,
                 f"夜光四分位 bin {b['bin']} 亮温均值 {ek} K / {ec} ℃")
    ex = res["extreme"]
    du.check(abs(ex["k_top5_mean"] - 316.66) < 0.01 and abs(ex["k_top5_viirs_mean"] - 170.1) < 0.1
             and abs(ex["k_bottom5_mean"] - 304.69) < 0.01 and abs(ex["k_bottom5_viirs_mean"] - 88.1) < 0.1,
             "亮温 top5% 316.66 K/夜光 170.1；bottom5% 304.69 K/夜光 88.1")
    du.check(int(res["overlap"].sum()) == 347116 and abs(res["ndvi_overlap_mean"] - 0.508) < 0.001
             and abs(res["r_ndvi_k"] - (-0.385)) < 0.001,
             "S2 重叠 347,116 像元，NDVI 均值 0.508，corr(NDVI,K)=-0.385")
    checks += ["K 299.427–329.285/309.582/36.43℃", "DN→K 差值 4.109/0.1485", "corr(VIIRS,K)=0.241",
               "四分位亮温 307.95/309.76/310.27/310.35 K", "top5/bottom5 极值", "S2 重叠 347,116/0.508/-0.385"]

    print("[步骤 4] LiDAR 与三维数据核对（PDAL 本机实跑；CesiumJS 三维加载为环境前提）")
    audit = audit_3d_data()
    pd = audit["pdal"]
    print(f"  PDAL {pd.get('pdal_version')}：lidar_plot.laz {pd.get('num_points'):,} 点，bounds {pd.get('bounds')}")
    du.check(pd.get("returncode") == 0 and pd.get("num_points") == 782682, "PDAL 读取 lidar_plot.laz：782,682 点")
    b = pd["bounds"]
    du.check(abs(b["minx"] - (-8675299.26)) < 0.01 and abs(b["maxx"] - (-8674919.30)) < 0.01
             and abs(b["miny"] - 4809803.70) < 0.01 and abs(b["maxy"] - 4810193.70) < 0.01
             and abs(b["minz"] - 104.16) < 0.01 and abs(b["maxz"] - 294.72) < 0.01,
             "点云范围 X -8,675,299.26…-8,674,919.30、Y 4,809,803.70…4,810,193.70、Z 104.16–294.72 m")
    ld = audit["lidar_dem"]
    print(f"  lidar_dem.tif: {ld['size']} {ld['dtype']} {ld['min']}–{ld['max']} m，有效 {ld['valid_px']:,}/{ld['total_px']:,}（{ld['valid_pct']}%）")
    du.check(ld["size"] == [191, 196] and abs(ld["min"] - 108.85) < 0.01 and abs(ld["max"] - 118.78) < 0.01
             and ld["valid_px"] == 20053 and ld["total_px"] == 37436 and abs(ld["valid_pct"] - 53.6) < 0.05,
             "lidar_dem 191×196、108.85–118.78 m、有效 20,053/37,436（53.6%）")
    cb = audit["campus_buildings"]
    print(f"  campus_buildings: {cb['feature_count']} {cb['geometry_types']} bbox {cb['bbox']}；"
          f"name {cb['name_nonnull']}、levels {cb['levels_nonnull']}、height 字段 {cb['has_height_field']}")
    du.check(cb["feature_count"] == 1097 and cb["geometry_types"] == {"Polygon": 1097}, "campus_buildings 1,097 个 Polygon")
    du.check(cb["bbox"] == [104.0741, 30.6246, 104.0959, 30.6462], "campus 范围 104.0741–104.0959°E、30.6246–30.6462°N")
    du.check(cb["name_nonnull"] == 151 and cb["levels_nonnull"] == 20 and not cb["has_height_field"],
             "campus 151 个有 name、20 栋有 building:levels、无 height 字段")
    du.check(audit["gltf"]["Box.glb_bytes"] > 0 and audit["gltf"]["Duck.glb_bytes"] > 0
             and audit["tileset"]["root_children"] >= 1 and len(audit["tileset"]["b3dm_files"]) == 3,
             "glTF Box/Duck 与 3D Tiles 样例文件存在（Dragon 3 级 LOD）")
    checks += ["PDAL 782,682 点与范围", "lidar_dem 191×196/有效 53.6%", "campus 1,097 Polygon/151 name/20 levels/无 height",
               "glTF 与 Dragon 3D Tiles 样例"]
    du.write_json(OUT / "3d_data_audit.json", audit)

    meta_rows = []
    for key, nm in [("viirs", "chengdu_viirs_nightlight.tif"), ("st_b10", "chengdu_landsat_st_b10.tif"),
                    ("st_b10_dn", "chengdu_landsat_st_b10_dn.tif")]:
        m = meta[key]
        meta_rows.append({
            "file": nm, "size_x": m["size_x"], "size_y": m["size_y"], "dtype": m["dtype"],
            "epsg": m["epsg"], "pixel_x": m["pixel"][0], "pixel_y": m["pixel"][1],
            "nodata": m["nodata"], "min": m["min"], "max": m["max"], "mean": m["mean"],
            "valid_px": m["valid_px"], "total_px": m["total_px"],
            "note": {
                "viirs": "VNL V2 2023 年均夜光，原生约 500m，展示网格 1000×686",
                "st_b10": "Landsat 9 C2 L2 地表亮度温度（K，未做发射率校正），30m 原生→15m 展示网格",
                "st_b10_dn": "同窗口原始 DN，30m 原生→15m 最近邻展示网格",
            }[key],
        })
    meta_rows.append({
        "file": "chengdu_landsat_qa_pixel.tif", "size_x": qai["size_x"], "size_y": qai["size_y"],
        "dtype": qai["dtype"], "epsg": 32648, "pixel_x": 15.0, "pixel_y": -15.0,
        "nodata": None, "min": 21824.0, "max": 21952.0, "mean": 21824.035,
        "valid_px": 1000000, "total_px": 1000000,
        "note": "QA_PIXEL：21824 Clear 999,728 个；21952 Clear+Water 272 个",
    })
    du.write_csv(OUT / "file_metadata.csv", meta_rows)
    du.write_csv(OUT / "quartile_bins.csv", [
        {"bin": b["bin"], "viirs_min": b["viirs_min"], "viirs_max": b["viirs_max"],
         "pixels": b["n"], "k_mean": b["k_mean"], "c_mean": b["c_mean"]}
        for b in res["bins"]
    ])
    multi_stats = {
        "common_grid": {"epsg": 32648, "bounds": list(msc.COMMON_BOUNDS), "size": [1000, 1000],
                        "pixel_m": 15, "viirs_resampling": "bilinear", "s2_resampling": "near"},
        "warped_means": {
            "viirs_on_landsat": round(float(viirs_on[viirs_on != -9999].mean()), 3),
            "viirs_original": vi["mean"],
            "b04_on_landsat": round(float(np.mean(arrs["b04_on_landsat.tif"])), 3),
            "b08_on_landsat": round(float(np.mean(arrs["b08_on_landsat.tif"])), 3),
        },
        "st_b10": {
            "min": round(float(k.min()), 3), "max": round(float(k.max()), 3),
            "mean": round(float(k.mean()), 3), "mean_celsius": round(float(k.mean() - 273.15), 2),
            "formula": "K = DN * 0.00341802 + 149.0",
            "recalc_max_abs_diff": round(float(diff.max()), 4),
            "recalc_mean_abs_diff": round(float(diff.mean()), 4),
            "note": "ST_B10 为地表亮度温度（未做发射率校正），不是 LST，也不是气温；4.109 K 差值来自 30m→15m 重采样顺序差异",
        },
        "qa": {"unique": qai["unique"], "clear_all": res["qa_clear_all"], "water_px": res["qa_water_px"]},
        "viirs_vs_k": {
            "common_px": int(res["common"].sum()), "pearson_r": res["r_viirs_k"],
            "quartile_edges": res["quartile_edges"], "bins": res["bins"],
            "k_top5": res["extreme"], "note": "r 为弱正相关，受建成区/水体/裸地混合影响，不能外推因果",
        },
        "ndvi_vs_k": {
            "overlap_px": int(res["overlap"].sum()), "ndvi_mean": res["ndvi_overlap_mean"],
            "pearson_r": res["r_ndvi_k"],
            "note": "仅 S2 与 Landsat 15km 窗口重叠且 NDVI 有效、K>0 的 347,116 像元（约 16.4% 窗口），不代表整个成都",
        },
        "checks_passed": checks,
    }
    du.write_json(OUT / "multi_source_stats.json", multi_stats)

    # ---------------- 图 1：多源散点 ----------------
    plt, font_name = du.setup_matplotlib()
    rng = np.random.default_rng(2026)
    mask_common = res["common"].ravel()
    v_flat = viirs_on.ravel()
    k_flat = k.ravel()
    n_common = int(mask_common.sum())
    plot_idx = rng.choice(n_common, size=60000, replace=False)
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.0), constrained_layout=True)
    x_plot = v_flat[mask_common][plot_idx]
    y_plot = k_flat[mask_common][plot_idx]
    sc = axes[0].scatter(x_plot, y_plot, c=y_plot, cmap="inferno", s=4, alpha=0.35, linewidths=0)
    for edge in res["quartile_edges"][1:-1]:
        axes[0].axvline(edge, color="#334155", linestyle="--", linewidth=1.0, alpha=0.8)
    axes[0].set_xlim(0, 680)
    axes[0].set_xlabel("VIIRS 夜光辐射亮度（nW·cm^-2·sr^-1，双线性对齐）", fontsize=9.5)
    axes[0].set_ylabel("Landsat ST_B10 地表亮度温度（K）", fontsize=9.5)
    axes[0].set_title(f"夜光 vs 亮温（全窗口 1,000,000 像元，r = {res['r_viirs_k']:.3f}）", fontsize=12)
    axes[0].grid(alpha=0.2)
    fig.colorbar(sc, ax=axes[0], fraction=0.046, pad=0.02, label="亮温（K）")
    axes[0].text(0.02, 0.96,
                 "四分位亮温均值：\n" + "\n".join(f"Q{b['bin']}: {b['k_mean']:.2f} K ({b['c_mean']:.2f} ℃)" for b in res["bins"]),
                 transform=axes[0].transAxes, va="top", fontsize=8.3,
                 bbox=dict(facecolor="white", alpha=0.88, edgecolor="#cbd5e1", boxstyle="round,pad=0.3"))

    ov = np.flatnonzero(res["overlap"].ravel())
    ov_sample = rng.choice(ov, size=min(50000, ov.size), replace=False)
    nd_flat = res["ndvi"].ravel()
    sc2 = axes[1].scatter(nd_flat[ov_sample], k_flat[ov_sample], c=k_flat[ov_sample],
                          cmap="viridis", s=4, alpha=0.35, linewidths=0)
    axes[1].set_xlim(-0.2, 0.9)
    axes[1].set_xlabel("Sentinel-2 NDVI（10m 最近邻对齐到 15m 网格）", fontsize=9.5)
    axes[1].set_ylabel("Landsat ST_B10 地表亮度温度（K）", fontsize=9.5)
    axes[1].set_title(f"NDVI vs 亮温（重叠 347,116 像元，r = {res['r_ndvi_k']:.3f}）", fontsize=12)
    axes[1].grid(alpha=0.2)
    fig.colorbar(sc2, ax=axes[1], fraction=0.046, pad=0.02, label="亮温（K）")
    axes[1].text(0.02, 0.96,
                 f"重叠有效 {int(res['overlap'].sum()):,}（窗口 2,115,600 的 {100.0 * int(res['overlap'].sum()) / 2115600:.1f}%）\n"
                 f"NDVI 均值 {res['ndvi_overlap_mean']:.3f}；仅重叠区，不代表整个成都\n"
                 "NDVI 与亮温为弱到中等负相关（相关≠因果）",
                 transform=axes[1].transAxes, va="top", fontsize=8.3,
                 bbox=dict(facecolor="white", alpha=0.88, edgecolor="#cbd5e1", boxstyle="round,pad=0.3"))
    fig.suptitle("成都多源遥感对照：夜光 · 地表亮度温度 · NDVI（2023 年，热红外窗口 15 km×15 km）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Hengl (2025)/OpenGeoHub 基于 NOAA/EOG VNL V2（CC BY 4.0）；USGS/NASA Landsat 9 C2 L2（公有领域）；Copernicus Sentinel-2 L2A｜"
        "VIIRS 双线性重采样到 15 m 展示网格不代表原生 15 m；ST_B10 为未做发射率校正的亮度温度；散点为 6 万/5 万随机抽样显示，统计用全量。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "multi_source_scatter.png", dpi=140)
    checks.append("multi_source_scatter.png 已生成")

    # ---------------- 图 2：多源地图 ----------------
    extent = (385230, 400230, 3389370, 3404370)
    fig, axes = plt.subplots(1, 3, figsize=(16.2, 5.2), constrained_layout=True)
    viirs_show = np.where(viirs_on == -9999, np.nan, viirs_on)
    im0 = axes[0].imshow(viirs_show[::2, ::2], extent=extent, origin="upper", cmap="magma",
                         vmin=0, vmax=500, interpolation="nearest")
    axes[0].set_title("VIIRS 夜光（双线性→15 m 网格）", fontsize=11.5)
    fig.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.02, label="nW·cm^-2·sr^-1")
    im1 = axes[1].imshow(k[::2, ::2], extent=extent, origin="upper", cmap="inferno",
                         vmin=300, vmax=325, interpolation="nearest")
    axes[1].set_title("Landsat ST_B10 亮度温度（K）", fontsize=11.5)
    fig.colorbar(im1, ax=axes[1], fraction=0.046, pad=0.02, label="K（非 LST）")
    ndvi_show = res["ndvi"][::2, ::2]
    im2 = axes[2].imshow(ndvi_show, extent=extent, origin="upper", cmap="RdYlGn",
                         vmin=-0.1, vmax=0.8, interpolation="nearest")
    axes[2].set_title(f"Sentinel-2 NDVI（重叠 {int(res['overlap'].sum()):,} 像元）", fontsize=11.5)
    fig.colorbar(im2, ax=axes[2], fraction=0.046, pad=0.02, label="NDVI")
    for ax in axes:
        ax.set_xlabel("Easting（m，EPSG:32648）", fontsize=8.8)
        ax.set_ylabel("Northing（m）", fontsize=8.8)
        ax.tick_params(labelsize=7.8)
    fig.suptitle("成都 15 km×15 km 热红外窗口：夜光、亮温与 NDVI 空间对照（2023 年）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Hengl (2025)/OpenGeoHub VNL V2（CC BY 4.0）；USGS/NASA Landsat 9 LC09_L2SP_130039_20230415_02_T1（公有领域）；Copernicus Sentinel-2 L2A S2A_48RUU_20230903_1_L2A｜"
        "图面为 2× 降采样显示；三源日期不同（夜光 2023 年均、亮温 2023-04-15 上午、NDVI 2023-09-03），窗口外无数据。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "multi_source_maps.png", dpi=140)
    checks.append("multi_source_maps.png 已生成")

    # ---------------- 图 3：四分位柱状 ----------------
    fig, ax = plt.subplots(figsize=(7.2, 4.3), constrained_layout=True)
    labels = [f"Q{b['bin']}\n{b['viirs_min']:.1f}–{b['viirs_max']:.1f}" for b in res["bins"]]
    vals = [b["k_mean"] for b in res["bins"]]
    bars = ax.bar(labels, vals, color=["#fde68a", "#fbbf24", "#f97316", "#dc2626"], edgecolor="#7c2d12", width=0.58)
    for bar, b in zip(bars, res["bins"]):
        ax.text(bar.get_x() + bar.get_width() / 2, b["k_mean"] + 0.25, f"{b['k_mean']:.2f} K\n({b['c_mean']:.2f} ℃)",
                ha="center", va="bottom", fontsize=8.5)
    ax.set_ylim(300, 316)
    ax.set_xlabel("VIIRS 夜光四分位区间（nW·cm^-2·sr^-1），每箱 250,000 像元", fontsize=9.5)
    ax.set_ylabel("ST_B10 亮温均值（K）", fontsize=9.5)
    ax.set_title("夜光越亮，亮温越高？四分位对照（弱正相关 r=0.241）", fontsize=12)
    ax.grid(axis="y", alpha=0.25)
    du.add_figure_note(
        fig,
        "数据：Hengl (2025)/OpenGeoHub VNL V2（CC BY 4.0）+ USGS/NASA Landsat 9 ST_B10（公有领域）｜"
        "亮温为地表亮度温度、非 LST；夜光为 2023 年均、亮温为 2023-04-15 单景；相关≠因果。",
        y=-0.05,
    )
    du.save_fig(fig, OUT / "quartile_thermal_bars.png", dpi=140)
    checks.append("quartile_thermal_bars.png 已生成")

    # ---------------- 图 4：LiDAR 与三维数据核对 ----------------
    stat_proc = subprocess.run(
        ["pdal", "info", "--stats", "--dimensions", "Z", str(REPO_ROOT / "数据/06_点云与无人机/lidar_plot.laz")],
        capture_output=True, text=True, encoding="utf-8",
    )
    z_stats = {}
    if stat_proc.returncode == 0:
        try:
            sj = json.loads(stat_proc.stdout)
            zs = sj["stats"]["statistic"][0]
            z_stats = {k2: zs[k2] for k2 in ("minimum", "maximum", "average", "stddev", "count") if k2 in zs}
        except Exception as exc:
            z_stats = {"parse_error": str(exc)}
    audit["pdal"]["z_stats"] = z_stats
    du.write_json(OUT / "3d_data_audit.json", audit)
    print(f"  PDAL Z 统计：{z_stats}")

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 4.9), constrained_layout=True)
    b = pd["bounds"]
    from matplotlib.patches import Rectangle
    axes[0].add_patch(Rectangle((b["minx"], b["miny"]), b["maxx"] - b["minx"], b["maxy"] - b["miny"],
                                facecolor="#bfdbfe", edgecolor="#1e3a8a", linewidth=1.5))
    axes[0].set_xlim(b["minx"] - 40, b["maxx"] + 40)
    axes[0].set_ylim(b["miny"] - 40, b["maxy"] + 40)
    axes[0].set_aspect("equal")
    axes[0].set_title("lidar_plot.laz 平面覆盖（EPSG:3857，马里兰样区）", fontsize=11.5)
    axes[0].set_xlabel("X（m，EPSG:3857）", fontsize=9)
    axes[0].set_ylabel("Y（m，EPSG:3857）", fontsize=9)
    axes[0].ticklabel_format(style="plain", useOffset=False)
    axes[0].tick_params(labelsize=7.5)
    axes[0].text(0.03, 0.95,
                 f"点数 {pd['num_points']:,}\n"
                 f"X {b['minx']:.2f} … {b['maxx']:.2f}\n"
                 f"Y {b['miny']:.2f} … {b['maxy']:.2f}\n"
                 f"Z {b['minz']:.2f} – {b['maxz']:.2f} m\n"
                 f"范围约 {b['maxx'] - b['minx']:.0f} m × {b['maxy'] - b['miny']:.0f} m\n"
                 "非成都数据",
                 transform=axes[0].transAxes, va="top", fontsize=8.2,
                 bbox=dict(facecolor="white", alpha=0.9, edgecolor="#cbd5e1", boxstyle="round,pad=0.3"))
    lv = cb["levels_distribution"]
    items = sorted(lv.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999)
    axis_labels = [f"{k} 层" for k, _ in items]
    counts = [v for _, v in items]
    axes[1].bar(axis_labels, counts, color="#34d399", edgecolor="#065f46", width=0.58)
    for x0, y0 in enumerate(counts):
        axes[1].text(x0, y0 + 0.15, str(y0), ha="center", fontsize=8.5)
    axes[1].set_ylim(0, max(counts) + 1.6)
    axes[1].set_ylabel("建筑数量（栋）", fontsize=9.5)
    axes[1].set_xlabel("OSM building:levels（仅 20 栋有值）", fontsize=9.5)
    axes[1].set_title("campus_buildings：1,097 个 Polygon，20 栋有层数", fontsize=11.5)
    axes[1].tick_params(axis="x", labelsize=8.5)
    axes[1].grid(axis="y", alpha=0.25)
    axes[1].text(0.03, 0.95,
                 f"范围 {cb['bbox'][0]}–{cb['bbox'][2]}°E\n"
                 f"{cb['bbox'][1]}–{cb['bbox'][3]}°N\n"
                 f"name 151 栋；building:levels 20 栋\n无 height 字段\n"
                 "Dragon 3D Tiles 为 CC0 样例，非校园实景",
                 transform=axes[1].transAxes, va="top", fontsize=8.2,
                 bbox=dict(facecolor="white", alpha=0.9, edgecolor="#cbd5e1", boxstyle="round,pad=0.3"))
    fig.suptitle("PDAL LiDAR 与三维数据核对（步骤 4，不作为成都案例）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：USGS 3DEP MD_PotomacP2_TB_2021（公有领域）；© OpenStreetMap contributors（ODbL 1.0）；CesiumGS 3d-tiles-samples（CC0 1.0）；Khronos glTF 样例｜"
        "LiDAR 为马里兰 Poolesville 小样区；campus_buildings 无 height 字段，三维校园只能称“OSM 二维建筑 + 估算层高挤出”。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "lidar_3d_audit.png", dpi=140)
    checks.append("lidar_3d_audit.png 已生成")

    # ---------------- 年度评审表 ----------------
    review_md = """# 1-25 第一季年度项目评审表（示例：自查 + 互评）

> 基于本集与第一季示例实测结果撰写；分数为示例自评，可按同一证据表复查。数据与脚本均可从仓库根目录复现。

## 一、项目一句话

用成都 Sentinel-2 L2A、Landsat 9 ST_B10 与 VNL V2 夜光，建立“辐射定标→预处理/去云→三指数→分类精度审计→五年时序→多源对照”的可复现遥感小分析，并如实标注单景、数据口径与外部环境边界。

## 二、五项评分（各 20 分，满分 100）

| 维度 | 自评 | 证据（可复核） | 扣分/改进点 |
|---|---|---|---|
| 1. 数据与许可 | 18/20 | 使用数据均列入 `outputs/license_inventory.md`；原始数据未修改；外部环境项如实标注 | 缺少逐年地面调查与独立高分辨率变化样本，后续应补 |
| 2. 方法与口径 | 18/20 | ST_B10 公式 K=DN×0.00341802+149；DN→K 最大差 4.109 K 已解释为重采样顺序；B11 最近邻 2063.648 vs 堆栈双线性 2063.679 明确区分 | 单景年度 NDVI 受物候影响，不能作严格变化检测；需补多时相/物候归一 |
| 3. 结果与可复现 | 18/20 | 本集 r(VIIRS,K)=0.241、K 均值 309.582 K、NDVI 重叠均值 0.508、r(NDVI,K)=−0.385；`run.py` 一键重跑并带断言 | 夜光与亮温窗口不同（103.6–104.7°E vs 15 km 窗口），已统一到热红外窗口，需在汇报中说明外推限制 |
| 4. 图表与表达 | 17/20 | 四张图（多源散点/多源地图/四分位柱状/点云与三维审计）含中文标题、图例、数据署名与边界；关键数字直接标注 | 当前图面为 2× 降采样显示；正式汇报建议补交互式版本（Cesium/GeoLibre，未本机实跑） |
| 5. 复盘与下一步 | 17/20 | 明确“相关≠因果”、ST_B10≠LST、夜光非原生 15m、LiDAR 非成都、campus 无 height | 第二季开营前需补齐空间统计/GWR 基础与数据目录自动化核对 |
| **合计** | **88/100** | — | 互评时请重点复核口径与证据链，而非只看图 |

## 三、关键实测数字（可复现）

- VIIRS：1000×686，EPSG:4326，Float32，NoData=-9999，0–2569.965，均值 75.287；686,000 像元全部有效；P50 30.0、P90 238.1、P99 457.6。
- ST_B10：1000×1000，EPSG:32648，299.427–329.285 K，均值 309.582 K（36.43 ℃），**地表亮度温度非 LST**；DN 43,982–52,794，均值 46,981.074；DN→K 重算最大差 4.109 K、平均差 0.1485 K。
- QA_PIXEL：21824（Clear）999,728 个、21952（Clear+Water）272 个；Clear 位全为 1、水体位 272。
- 公共网格 1,000,000 像元：corr(VIIRS, K)=**0.241**；四分位亮温均值 307.95 / 309.76 / 310.27 / 310.35 K（34.80 / 36.61 / 37.12 / 37.20 ℃）；亮温 top5% 316.66 K 对应夜光 170.1，bottom5% 304.69 K 对应 88.1。
- S2 与 Landsat 重叠 347,116 像元：NDVI 均值 0.508，corr(NDVI, K)=**−0.385**；仅占 15 km 窗口约 16.4%，不代表整个成都。
- LiDAR（PDAL 2.10.0）：lidar_plot.laz 782,682 点，EPSG:3857，X -8,675,299.26…-8,674,919.30、Y 4,809,803.70…4,810,193.70、Z 104.16–294.72 m；lidar_dem 191×196、108.85–118.78 m、有效 20,053/37,436（53.6%）。
- campus_buildings：1,097 个 Polygon，EPSG:4326，104.0741–104.0959°E、30.6246–30.6462°N；151 栋有 name、20 栋有 building:levels、无 height；Dragon 3D Tiles 为 CC0 样例，非校园实景。

## 四、第二季开营前：补齐一项技能 + 一项数据整理动作

- **补齐技能**：空间回归与 GWR（含 Moran's I、HC1 稳健标准误与空间权重），避免把空间自相关当独立样本；辅以 kNN/随机森林空间块 CV 做对照。
- **数据整理动作**：把各集数据路径、CRS、分辨率、NoData、许可与版本写入统一清单（可由 `数据/MANIFEST.csv` 自动校验），并补齐每集外部环境预演截图/录屏与产物 hash，保证换机器可复现。

## 五、3 分钟路演提纲

1. **0:00–0:30 问题**：遥感数据接入后，怎样避免“看起来很美”的 99% 精度与错误指数？
2. **0:30–1:20 方法链**：定标（DN→反射率/K）→去云（SCL 3 云影也掩）→指数（B11 最近邻）→分类（随机/空间 CV + Kappa + 多数类基线）→时序（共同有效 + OLS）→多源对照（公共网格）。
3. **1:20–2:20 证据**：K 均值 309.582 K、r(VIIRS,K)=0.241、r(NDVI,K)=−0.385、分类空间 CV 0.5298、全图一致率 49.41%、2019→2023 |Δ|>0.1 占 43.13% 但 ≠ 43% 地表变化。
4. **2:20–2:50 边界**：亮度温度≠LST、夜光非原生 15 m、WorldCover 非真值、单景年度 NDVI 非严格变化检测、相关≠因果。
5. **2:50–3:00 下一步**：补空间统计技能 + 数据清单自动化；第二季 2-01 开营见。

## 六、评审使用说明

- 互评：交换 `outputs/summary.json` 与 `outputs/license_inventory.md`，按上表逐项给分并写理由；重点检查是否有未标注的外部环境步骤或把观测年份不同的数据当同年使用。
- 不出现“包就业”“保证高薪”等承诺；本课程示例仅用于教学，不构成规划、灾害、测绘或投资依据。
"""
    du.write_text(OUT / "season_review.md", review_md)

    lic_md = """# 1-25 数据与许可清单（第一季核心数据）

| 数据 | 文件/目录 | 来源与获取 | 许可/署名 | 本集用途 | 边界 |
|---|---|---|---|---|---|
| VNL V2 2023 年均夜光 | `数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif` | Hengl (2025) / OpenGeoHub 基于 NOAA/EOG VNL V2（Zenodo DOI 10.5281/zenodo.17294744），500 m 原生，成都窗口 1000×686 展示网格 | **CC BY 4.0**，需引用 Hengl (2025) 与 Elvidge et al. (2021)；原文 `数据/许可/VIIRS_VNL_V2_license.txt` | 夜光均值/分位统计、双线性对齐到 15 m 公共网格、与亮温相关 | 2023 年年均、非单晚；展示网格非原生 500 m；双线性放大不增信息 |
| Landsat 9 ST_B10 | `数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif`（及 `_dn.tif`、`qa_pixel.tif`） | USGS/NASA Landsat Collection 2 Level-2，`LC09_L2SP_130039_20230415_02_T1`，2023-04-15，15 km×15 km 窗口，30 m 原生→15 m 展示网格 | **公有领域**；原文 `数据/许可/USGS_Landsat_license.txt` | DN→K 校验（K=DN×0.00341802+149）、亮温统计、QA 位核对、与夜光/NDVI 相关 | 地表**亮度温度**未做发射率校正，不是 LST/气温；2023-04-15 上午单景；窗口为成都主城偏西 |
| Sentinel-2 L2A | `数据/03_遥感影像/s2_S2A_20230903_B04.tif`、`B08.tif` 等 | Copernicus Sentinel-2 L2A，`S2A_48RUU_20230903_1_L2A`，2023-09-03，AOI 约 103.88–104.05°E、30.61–30.725°N | **免费开放，需署名**；原文 `数据/许可/Copernicus_Sentinel_license.txt` | 重采样到公共网格，计算重叠区 NDVI 及与亮温相关 | 单景 2023-09-03；与本集 Landsat 2023-04-15 相差近 5 个月、与夜光年均日期不同 |
| 成都地形 DEM | `数据/04_DEM与地形/dem_chengdu_30m.tif` | Mapzen Terrain Tiles / SRTMGL1，10 m 重采样网格 | **CC BY 4.0**；原文 `数据/许可/Mapzen_SRTM_license.txt` | 第一季地形背景（本集不作为主计算） | 10 m 为重采样网格，不代表 10 m 实测精度 |
| ESA WorldCover 2021 | `数据/05_土地覆盖/worldcover_2021_chengdu.tif` | ESA WorldCover 2021 v200，10 m | **CC BY 4.0**；原文 `数据/许可/ESA_WorldCover_license.txt` | 第一季分类参考/分层（本集未参与数值计算） | 2021 自动分类参考，不是地面真值 |
| LiDAR 点云 | `数据/06_点云与无人机/lidar_plot.laz`、`lidar_dem.tif` | USGS 3DEP `MD_PotomacP2_TB_2021`，马里兰 Poolesville 小样区 | **公有领域**（USGS 3DEP 为美国联邦作品）；相关说明见 `数据/06_点云与无人机/README.md` | 步骤 4 元数据核对与 PDAL 演示 | **非成都数据**；lidar_dem 仅为地面点派生示意 |
| 校园建筑 OSM | `数据/10_三维/campus_buildings.geojson` | OpenStreetMap，四川大学望江校区及周边 | **© OpenStreetMap contributors，ODbL 1.0**；原文 `数据/许可/OSM_ODbL_notice.txt` | 校园建筑数量/字段核对与层数分布图 | 1,097 个 Polygon，无 height 字段，仅 20 栋有 building:levels |
| glTF 示例 | `数据/10_三维/gltf/Box.glb`、`Duck.glb` | Khronos glTF-Sample-Assets | Box：**CC BY 4.0**；Duck：**SCEA 1.0**；原文 `数据/10_三维/gltf/Box_LICENSE.md`、`Duck_LICENSE.md` | 文件存在性/大小核对 | 示例模型，非 BIM/校园模型 |
| 3D Tiles 示例 | `数据/10_三维/3d_tiles_sample/` | CesiumGS/3d-tiles-samples 的 Stanford Dragon 3 级 LOD | **CC0 1.0**；原文 `数据/许可/Cesium_3D_Tiles_Samples_license.txt` | tileset 结构核对 | 非校园实景；CesiumJS 浏览器加载未在本机实跑 |

**统一声明**：公开截图、录屏与二次剪辑须标注 “Hengl (2025)/OpenGeoHub 基于 NOAA/EOG VNL V2，CC BY 4.0”“USGS/NASA Landsat”“Copernicus Sentinel-2”“ESA WorldCover (CC BY 4.0)”“Mapzen Terrain Tiles / SRTMGL1 (CC BY 4.0)”“© OpenStreetMap contributors (ODbL 1.0)”“CesiumGS (CC0)”“Khronos (CC BY 4.0 / SCEA 1.0)”。本集分析仅用于教学演示，不构成规划、灾害、测绘或投资依据；未修改原始数据。
"""
    du.write_text(OUT / "license_inventory.md", lic_md)

    ops = """# 1-25 外部预演：CesiumJS 3D Tiles 浏览器加载（及 PDAL/ogrinfo 命令）

> 状态：**环境前提，未在本机实跑**。本机没有启动 CesiumJS 浏览器页面，也未做 3D Tiles 加载/点云转 3D Tiles；本机已实跑 `pdal info --summary`、`lidar_dem.tif` 与 GeoJSON 字段核对，并生成 `outputs/3d_data_audit.json`、`outputs/lidar_3d_audit.png` 作为等价验证。CesiumJS 加载属于第二季 2-23 内容扩展，本集只核对数据元信息。

## 1. CesiumJS 加载 Dragon 3D Tiles 样例预演清单

1. 在可联网浏览器打开 CesiumJS 官方 Sandcastle（或本地 Cesium 工程），确认网络可加载 Cesium CDN；该步骤需联网且未在本机验证。
2. 用本地静态服务器（例如 `python -m http.server 8000`，从仓库根目录启动）托管 `数据/10_三维/3d_tiles_sample/`，确保 `tileset.json` 与 `dragon_low/medium/high.b3dm` 同目录可访问。
3. 在 Cesium Viewer 中调用：
   ```js
   const tileset = await Cesium.Cesium3DTileset.fromUrl('http://localhost:8000/数据/10_三维/3d_tiles_sample/tileset.json');
   viewer.scene.primitives.add(tileset);
   viewer.zoomTo(tileset);
   ```
4. 预期：可见 Stanford Dragon 三级 LOD 模型；放大查看 high 级别细节，缩小切换 low/medium。
5. 注意：该样例是 CesiumGS 的 Dragon 演示资产（CC0 1.0），**不是校园实景或成都数据**；不能作为校园三维交付展示。
6. 若离线/无 Cesium 环境：以 `outputs/3d_data_audit.json` 的 tileset 元数据（asset 1.0、root children 1、3 个 b3dm）与 `outputs/lidar_3d_audit.png` 替代，不声称完成浏览器加载。

## 2. 校园建筑“估算层高挤出”的边界（未实跑三维构建）

- `campus_buildings.geojson` 1,097 个 Polygon，**无 height 字段**；仅 20 栋有 `building:levels`（29 层 8 栋、7 层 4 栋、5 层 2 栋、10 层 2 栋、16/40/4/6 层各 1 栋）。
- 若需三维校园：只能称“OSM 二维建筑 + 估算层高挤出”，层高默认 3 m 属假设值，不可称为实测高度或 BIM。
- 本机未运行 CesiumJS 或校园三维构建；本集不声称已生成本地三维校园场景。

## 3. 本机已实跑的 PDAL / 三维数据核对命令

- `pdal info --summary 数据/06_点云与无人机/lidar_plot.laz` → 782,682 点、EPSG:3857、Z 104.16–294.72 m（PDAL 2.10.0，本机实跑）。
- `ogrinfo -so 数据/10_三维/campus_buildings.geojson campus_buildings` → 1,097 Polygon、EPSG:4326、字段含 building/name/building:levels 等、无 height（本机核对）。
- `outputs/3d_data_audit.json` 记录 PDAL summary、lidar_dem 统计、campus 字段与层数分布、glTF 文件大小、tileset 结构，便于复核。

## 4. 降级路径

- 没有 Cesium/浏览器条件时：直接使用本集 PNG（`outputs/multi_source_scatter.png`、`outputs/multi_source_maps.png`、`outputs/quartile_thermal_bars.png`、`outputs/lidar_3d_audit.png`）、`outputs/3d_data_audit.json` 与 `outputs/season_review.md` 完成复盘与评审，不把未执行的浏览器加载写成已通过。
"""
    du.write_text(EP_DIR / "ops" / "cesium_3d_tiles_preflight.md", ops)

    summary = {
        "episode": "1-25",
        "title": "多源遥感与年度项目评审（第一季收官）",
        "method": "读取 VIIRS 夜光、Landsat ST_B10/DN/QA 元数据；三条 gdal.Warp 对齐到 EPSG:32648 15 km 窗口 1000×1000 公共网格；DN→K 校验与 VIIRS/NDVI 相关分析；PDAL 2.10.0 与 GeoJSON 三维数据核对；生成评审表、许可清单与图表。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "pdal": pd.get("pdal_version"),
            "matplotlib_font": font_name,
        },
        "step1_file_metadata": {
            "viirs": {k2: vi[k2] for k2 in ("size_x", "size_y", "dtype", "epsg", "nodata", "min", "max", "mean", "valid_px", "total_px", "percentiles")},
            "st_b10": {k2: stk[k2] for k2 in ("size_x", "size_y", "dtype", "epsg", "nodata", "min", "max", "mean")},
            "st_b10_dn": {k2: dn_i[k2] for k2 in ("size_x", "size_y", "dtype", "min", "max", "mean")},
            "qa_pixel": qai,
        },
        "step2_common_grid": {
            "epsg": 32648,
            "bounds": [385230, 3389370, 400230, 3404370],
            "size": [1000, 1000],
            "pixel_m": 15,
            "viirs_bilinear_mean": round(float(viirs_on[viirs_on != -9999].mean()), 3),
            "viirs_original_mean": 75.287,
            "note": "重采样后均值 145.267 明显高于全量 75.287：Landsat 15km 窗口位于成都主城偏西的建成区，而原 VIIRS 1000×686 网格覆盖 103.6–104.7°E、30.3–31.05°N，含大片西部山区 0 值；差异来自空间覆盖口径，不是重采样把均值放大。原稿预期“重采样后均值与 75.287 接近”与该原因不符，此示例如实记录实测。",
            "files": ["outputs/viirs_on_landsat.tif", "outputs/b04_on_landsat.tif", "outputs/b08_on_landsat.tif"],
        },
        "step3_dn_to_k": {
            "formula": "K = DN * 0.00341802 + 149.0",
            "k_min": round(float(k.min()), 3),
            "k_max": round(float(k.max()), 3),
            "k_mean": round(float(k.mean()), 3),
            "k_mean_celsius": round(float(k.mean() - 273.15), 2),
            "dn_range": [float(dn_i["min"]), float(dn_i["max"])],
            "recalc_max_abs_diff": round(float(diff.max()), 4),
            "recalc_mean_abs_diff": round(float(diff.mean()), 4),
            "qa_clear_all": res["qa_clear_all"],
            "qa_water_px": res["qa_water_px"],
        },
        "step3_correlations": {
            "common_px": int(res["common"].sum()),
            "corr_viirs_k": res["r_viirs_k"],
            "quartile_edges": res["quartile_edges"],
            "quartile_bins": res["bins"],
            "k_top5": res["extreme"],
            "s2_overlap_px": int(res["overlap"].sum()),
            "ndvi_overlap_mean": res["ndvi_overlap_mean"],
            "corr_ndvi_k": res["r_ndvi_k"],
        },
        "step4_3d_audit": {
            "pdal_points": pd.get("num_points"),
            "pdal_bounds": pd.get("bounds"),
            "pdal_z_stats": z_stats,
            "lidar_dem": ld,
            "campus_feature_count": cb["feature_count"],
            "campus_name_nonnull": cb["name_nonnull"],
            "campus_levels_nonnull": cb["levels_nonnull"],
            "campus_has_height": cb["has_height_field"],
            "tileset": audit["tileset"],
            "gltf": audit["gltf"],
        },
        "checks_passed": checks + ["file_metadata.csv / multi_source_stats.json / quartile_bins.csv / 3d_data_audit.json 已写出",
                                    "season_review.md / license_inventory.md 已写出",
                                    "multi_source_scatter.png / multi_source_maps.png / quartile_thermal_bars.png / lidar_3d_audit.png 已生成"],
        "external_unverified": [
            "CesiumJS 浏览器 3D Tiles 加载（环境前提，未在本机实跑）"
        ],
        "notes": [
            "ST_B10 是地表亮度温度（未做发射率校正），不是 LST，也不是气温；36.43 ℃ 不是气温。",
            "VIIRS 双线性重采样到 15 m 展示网格不代表原生 15 m；其原生约 500 m。",
            "夜光 2023 年均、亮温 2023-04-15 单景、NDVI 2023-09-03 单景，时间口径不同，相关≠因果。",
            "NDVI 与 K 相关仅基于 S2 与 Landsat 窗口重叠的 347,116 像元（约 16.4% 窗口面积），不代表整个成都。",
            "LiDAR 为 USGS 3DEP 马里兰 Poolesville 小样区（EPSG:3857），非成都数据；仅用于元数据核对与 PDAL 演示。",
            "campus_buildings 无 height 字段，仅 20 栋有 building:levels；Dragon 3D Tiles 为 CC0 样例，非校园实景。",
            "PDAL 2.10.0 与 ogrinfo 已在本机实跑核对；CesiumJS 浏览器 3D Tiles 加载未在本机实跑，属环境前提。",
        ],
        "generated_by": "示例/第一季/1-25/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/file_metadata.csv", "outputs/multi_source_stats.json",
        "outputs/quartile_bins.csv", "outputs/viirs_on_landsat.tif", "outputs/b04_on_landsat.tif",
        "outputs/b08_on_landsat.tif", "outputs/multi_source_scatter.png", "outputs/multi_source_maps.png",
        "outputs/quartile_thermal_bars.png", "outputs/3d_data_audit.json", "outputs/lidar_3d_audit.png",
        "outputs/season_review.md", "outputs/license_inventory.md", "ops/cesium_3d_tiles_preflight.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-25 完成，耗时 {time.time() - T0:.1f}s")
    print(f"  corr(VIIRS,K)={res['r_viirs_k']:.3f}（n={int(res['common'].sum()):,}）；K 均值 {float(k.mean()):.3f} K")
    print(f"  S2 重叠 {int(res['overlap'].sum()):,}，NDVI 均值 {res['ndvi_overlap_mean']:.3f}，corr(NDVI,K)={res['r_ndvi_k']:.3f}")
    print(f"  LiDAR {pd.get('num_points'):,} 点（PDAL {pd.get('pdal_version')}）；campus {cb['feature_count']:,} Polygon")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()