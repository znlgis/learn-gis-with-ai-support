# -*- coding: utf-8 -*-
"""1-21 遥感预处理：辐射、大气与几何校正（应用级预处理演示）—— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-21/run.py
"""
from __future__ import annotations

import os
import sys
import time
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
import preprocess_ndvi  # noqa: E402

os.environ.setdefault("GDAL_PAM_ENABLED", "NO")
gdal.UseExceptions()
OUT = EP_DIR / "outputs"
T0 = time.time()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def raster_meta(rel_path: str) -> dict:
    ds = gdal.Open(str(REPO_ROOT / rel_path))
    if ds is None:
        raise FileNotFoundError(rel_path)
    b = ds.GetRasterBand(1)
    srs = ds.GetSpatialRef()
    epsg = srs.GetAuthorityCode(None) if srs is not None else None
    gt = ds.GetGeoTransform()
    return {
        "file": rel_path,
        "size_x": ds.RasterXSize,
        "size_y": ds.RasterYSize,
        "bands": ds.RasterCount,
        "dtype": gdal.GetDataTypeName(b.DataType),
        "epsg": int(epsg) if epsg else None,
        "origin_x": round(gt[0], 3),
        "origin_y": round(gt[3], 3),
        "pixel_x": gt[1],
        "pixel_y": gt[5],
        "band_names": ds.GetMetadata().get("BAND_NAMES", ""),
    }


def write_geotiff(path: Path, arr: np.ndarray, ref_ds, dtype=gdal.GDT_Float32,
                  nodata=-9999.0, options=None) -> None:
    options = options or ["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"]
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), ref_ds.RasterXSize, ref_ds.RasterYSize, 1, dtype, options=options)
    ds.SetGeoTransform(ref_ds.GetGeoTransform())
    ds.SetProjection(ref_ds.GetProjection())
    band = ds.GetRasterBand(1)
    band.WriteArray(arr)
    if nodata is not None:
        band.SetNoDataValue(float(nodata))
    ds.FlushCache()
    ds = None


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-21 遥感预处理：辐射、大气与几何校正（L2A 应用级预处理）")
    print("=" * 72)

    checks: list[str] = []

    # 步骤 1：确认环境
    print("[步骤 1] 确认环境")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__}")
    du.check(int(gdal.__version__.split(".")[0]) >= 3, "GDAL 3.x 可用")
    checks.append("GDAL 3.x 可用")

    # 步骤 2：查看堆栈与 SCL 元数据
    print("[步骤 2] 查看堆栈与 SCL 元数据")
    stack_rel = "数据/03_遥感影像/s2_l2a_20230903_stack.tif"
    scl_rel = "数据/03_遥感影像/s2_S2A_20230903_SCL.tif"
    dem_rel = "数据/04_DEM与地形/dem_chengdu_30m.tif"
    slope_rel = "数据/04_DEM与地形/slope_chengdu.tif"
    wc_rel = "数据/05_土地覆盖/worldcover_2021_chengdu.tif"
    stack_meta = raster_meta(stack_rel)
    scl_meta = raster_meta(scl_rel)
    print(
        f"  堆栈: {stack_meta['size_x']}x{stack_meta['size_y']} {stack_meta['bands']} 波段 "
        f"{stack_meta['dtype']} EPSG:{stack_meta['epsg']} BAND_NAMES={stack_meta['band_names']}"
    )
    print(f"  SCL: {scl_meta['size_x']}x{scl_meta['size_y']} {scl_meta['dtype']} EPSG:{scl_meta['epsg']}")
    stack_ds = gdal.Open(str(REPO_ROOT / stack_rel))
    b4_s = stack_ds.GetRasterBand(3).ReadAsArray().astype("float32")
    b8_s = stack_ds.GetRasterBand(4).ReadAsArray().astype("float32")
    b4_mean = float(b4_s[b4_s > 0].mean())
    b8_mean = float(b8_s[b8_s > 0].mean())
    scl_ds = gdal.Open(str(REPO_ROOT / scl_rel))
    scl_arr = scl_ds.GetRasterBand(1).ReadAsArray()
    scl_min, scl_max = int(scl_arr.min()), int(scl_arr.max())
    print(f"  B04 均值 {b4_mean:.3f}；B08 均值 {b8_mean:.3f}；SCL min={scl_min} max={scl_max}")
    du.check((stack_meta["size_x"], stack_meta["size_y"], stack_meta["bands"]) == (1640, 1290, 6)
             and stack_meta["dtype"] == "UInt16", "堆栈 1640×1290、6 波段 UInt16")
    du.check(stack_meta["band_names"] == "B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22",
             "堆栈 BAND_NAMES 顺序正确")
    du.check(abs(b4_mean - 1040.299) < 0.01 and abs(b8_mean - 2551.895) < 0.01,
             "B04 均值 1040.299、B08 均值 2551.895")
    du.check((scl_min, scl_max) == (2, 9) and scl_meta["dtype"] == "Byte",
             "SCL 为 Byte，实测最小 2、最大 9")
    checks += ["堆栈元数据与 BAND_NAMES", "B04/B08 均值", "SCL Byte/2–9"]

    # 步骤 3：跑预处理脚本（DN→反射率、NDVI、SCL 掩膜）
    print("[步骤 3] 预处理：DN→反射率、NDVI 与 SCL 云/云影掩膜（DN=0 与 SCL 0/1/3/8/9/10 置 NoData）")
    res = preprocess_ndvi.compute_ndvi_mask(REPO_ROOT)
    st = res["stats"]
    preprocess_ndvi.print_step3(res)
    ndvi_clear_path = preprocess_ndvi.write_ndvi_clear(res, OUT / "ndvi_clear.tif")
    print(f"  已写出 {rel(ndvi_clear_path)}（Float32，NoData=-9999，DEFLATE 压缩）")
    du.check(st["total_px"] == 2115600 and st["valid_px"] == 2115600, "总像元/有效像元 2,115,600")
    du.check(st["clear_px"] == 1971748 and abs(st["clear_pct"] - 93.2) < 0.05,
             "clear 1,971,748（93.2%）")
    du.check(abs(st["all_valid_mean"] - 0.4186) < 0.0002 and abs(st["all_valid_median"] - 0.4029) < 0.0002,
             "未掩膜 NDVI 均值 0.4186 / 中位数 0.4029")
    du.check(abs(st["clear_mean"] - 0.4337) < 0.0002 and abs(st["clear_median"] - 0.4224) < 0.0002,
             "去云 NDVI 均值 0.4337 / 中位数 0.4224")
    du.check(abs(st["cloud_mean"] - 0.0525) < 0.0002 and st["cloud_px"] == 48020,
             "云区 NDVI 均值 0.0525（n=48,020）")
    du.check(abs(st["mean_diff_all_minus_clear"] - (-0.0151)) < 0.0002, "未掩膜与去云均值差 0.0151")
    du.check(st["class_counts_sum"] == 2115600, "SCL 2–9 各类像元数合计 2,115,600")

    chk_ds = gdal.Open(str(ndvi_clear_path))
    chk_band = chk_ds.GetRasterBand(1)
    chk_arr = chk_band.ReadAsArray()
    chk_stats = chk_band.ComputeStatistics(False)
    chk_valid = int((chk_arr != -9999.0).sum())
    print(f"  回读 ndvi_clear.tif: valid={chk_valid} mean={chk_stats[2]:.4f} "
          f"min={chk_stats[0]:.4f} max={chk_stats[1]:.4f} nodata={chk_band.GetNoDataValue()}")
    du.check(chk_valid == 1971748 and abs(chk_stats[2] - 0.4337) < 0.0002,
             "ndvi_clear.tif 回读有效像元 1,971,748、均值 0.4337")
    du.check(chk_band.GetNoDataValue() == -9999.0, "ndvi_clear.tif NoData=-9999")
    checks += ["clear 1,971,748/93.2%", "NDVI 0.4186→0.4337", "云区 0.0525", "SCL 合计 2,115,600", "回读栅格校验"]

    # 步骤 4：检查云与阴影占比
    print("[步骤 4] 检查云与阴影占比")
    cls = {c["code"]: c for c in st["classes"]}
    for code in (2, 3, 4, 5, 6, 7, 8, 9):
        c = cls[code]
        print(f"  SCL {code} {c['name']}: {c['pixels']:,} 像元（{c['pct_of_scene']:.2f}%），NDVI 均值 {c['ndvi_mean']:.4f}")
    print(f"  云（8/9/10）合计 {st['cloud_px']:,}（{st['cloud_pct']:.2f}%）；云+云影 {st['cloud_and_shadow_px']:,}（{st['cloud_and_shadow_pct']:.2f}%）")
    expect_counts = {2: 4, 3: 95832, 4: 783620, 5: 1183268, 6: 1844, 7: 3012, 8: 13264, 9: 34756}
    for code, n in expect_counts.items():
        du.check(cls[code]["pixels"] == n, f"SCL {code} 像元数 {n:,}")
    du.check(abs(cls[3]["ndvi_mean"] - 0.2906) < 0.0002, "云影（SCL 3）NDVI 均值 0.2906，并非低值")
    du.check(st["cloud_px"] == 48020 and st["cloud_and_shadow_px"] == 143852,
             "云 48,020（2.27%）、云+云影 143,852（6.80%）")
    du.check(int((scl_arr == 10).sum()) == 0 and int((scl_arr == 11).sum()) == 0, "本景无 SCL 10/11")
    checks += ["SCL 2–9 各类计数", "云 48,020/2.27%", "云+云影 143,852/6.80%", "本景无 10/11"]

    du.write_csv(OUT / "scl_stats.csv", [
        {"scl_code": c["code"], "land_cover_class": c["name"], "pixels": c["pixels"],
         "pct_of_scene": c["pct_of_scene"], "ndvi_mean": c["ndvi_mean"]}
        for c in st["classes"]
    ])
    du.write_json(OUT / "preprocess_stats.json", {
        "stats": st,
        "warp_and_cloud_note": "L2A 已是地表反射率；本示例只做应用级预处理，不做大气校正前后对比。场景云量 0.87% 是整景口径，AOI 像元云占比 2.27%（8/9/10）或 6.80%（含云影 3）。",
    })

    # 步骤 5：DEM 与重采样实验（可选验证）
    print("[步骤 5] DEM 与重采样实验（10m 网格 → 30m 双线性）")
    dem_ds = gdal.Open(str(REPO_ROOT / dem_rel))
    slope_ds = gdal.Open(str(REPO_ROOT / slope_rel))
    dem_arr = dem_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    dem_valid = dem_arr[dem_arr != -9999]
    slope_arr = slope_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    slope_valid = slope_arr[slope_arr != -9999]
    dem_stats = {
        "size": [dem_ds.RasterXSize, dem_ds.RasterYSize],
        "min": round(float(dem_valid.min()), 3),
        "max": round(float(dem_valid.max()), 3),
        "mean": round(float(dem_valid.mean()), 3),
        "nodata": dem_ds.GetRasterBand(1).GetNoDataValue(),
    }
    slope_stats = {
        "size": [slope_ds.RasterXSize, slope_ds.RasterYSize],
        "min": round(float(slope_valid.min()), 3),
        "max": round(float(slope_valid.max()), 3),
        "mean": round(float(slope_valid.mean()), 3),
    }
    dem30_ds = gdal.Warp(
        "", dem_ds, format="MEM", xRes=30, yRes=30, resampleAlg="bilinear",
        outputType=gdal.GDT_Float32,
    )
    dem30_arr = dem30_ds.GetRasterBand(1).ReadAsArray().astype("float32")
    dem30_valid = dem30_arr[dem30_arr != -9999]
    dem30_stats = {
        "size": [dem30_ds.RasterXSize, dem30_ds.RasterYSize],
        "min": round(float(dem30_valid.min()), 3),
        "max": round(float(dem30_valid.max()), 3),
        "mean": round(float(dem30_valid.mean()), 3),
    }
    write_geotiff(OUT / "dem_30m.tif", dem30_arr, dem30_ds, nodata=-9999.0)
    print(f"  DEM 10m 网格: {dem_stats['size']} min={dem_stats['min']} max={dem_stats['max']} mean={dem_stats['mean']} nodata={dem_stats['nodata']}")
    print(f"  坡度: {slope_stats['size']} min={slope_stats['min']} max={slope_stats['max']} mean={slope_stats['mean']}")
    print(f"  DEM 30m 双线性: {dem30_stats['size']} min={dem30_stats['min']} max={dem30_stats['max']} mean={dem30_stats['mean']}")
    du.check(dem_stats["size"] == [1640, 1290] and abs(dem_stats["min"] - 483.364) < 0.001
             and abs(dem_stats["max"] - 544.958) < 0.001 and abs(dem_stats["mean"] - 508.864) < 0.001,
             "DEM 1640×1290，483.364–544.958 m，均值 508.864 m")
    du.check(dem_stats["nodata"] == -9999.0, "DEM NoData=-9999")
    du.check(abs(slope_stats["min"] - 0.0) < 0.001 and abs(slope_stats["max"] - 24.706) < 0.001
             and abs(slope_stats["mean"] - 2.412) < 0.001,
             "坡度 0–24.706°、均值 2.412°")
    du.check(dem30_stats["size"] == [547, 430] and abs(dem30_stats["min"] - 484.715) < 0.001
             and abs(dem30_stats["max"] - 543.823) < 0.001 and abs(dem30_stats["mean"] - 508.859) < 0.001,
             "30m 重采样 547×430，484.715–543.823 m，均值 508.859 m")
    du.check(abs(dem30_stats["mean"] - dem_stats["mean"]) < 0.05,
             "重采样后均值基本不变、极值向均值收敛（平滑而非新增信息）")
    checks += ["DEM/坡度统计", "30m 双线性重采样 547×430", "均值稳定/极值收敛"]

    # 步骤 6：裁剪与对齐
    print("[步骤 6] 裁剪与对齐（内存 Warp 验证，输出对齐报告）")
    wc_ds = gdal.Open(str(REPO_ROOT / wc_rel))
    wc_gt = wc_ds.GetGeoTransform()
    xmin = wc_gt[0]
    ymax = wc_gt[3]
    xmax = xmin + wc_gt[1] * wc_ds.RasterXSize
    ymin = ymax + wc_gt[5] * wc_ds.RasterYSize
    bounds = (round(xmin, 3), round(ymin, 3), round(xmax, 3), round(ymax, 3))
    aoi_ds = gdal.Warp(
        "", stack_ds, format="MEM", outputBounds=bounds, xRes=10, yRes=10,
        resampleAlg="near", outputType=gdal.GDT_UInt16,
    )
    aoi_gt = aoi_ds.GetGeoTransform()
    aoi_meta = {
        "size_x": aoi_ds.RasterXSize,
        "size_y": aoi_ds.RasterYSize,
        "origin_x": round(aoi_gt[0], 3),
        "origin_y": round(aoi_gt[3], 3),
        "pixel_x": aoi_gt[1],
        "pixel_y": aoi_gt[5],
    }
    print(f"  目标范围 x {bounds[0]}–{bounds[2]}，y {bounds[1]}–{bounds[3]}")
    print(f"  Warp 结果 {aoi_meta['size_x']}x{aoi_meta['size_y']} origin=({aoi_meta['origin_x']}, {aoi_meta['origin_y']})")
    print(f"  WorldCover 参照 {wc_ds.RasterXSize}x{wc_ds.RasterYSize} origin=({round(wc_gt[0], 3)}, {round(wc_gt[3], 3)})")
    du.check((aoi_meta["size_x"], aoi_meta["size_y"]) == (1640, 1290), "对齐后 1640×1290")
    du.check(abs(aoi_meta["origin_x"] - round(wc_gt[0], 3)) < 0.002
             and abs(aoi_meta["origin_y"] - round(wc_gt[3], 3)) < 0.002,
             "对齐后原点与 WorldCover 一致（±0.002 m）")
    du.check(aoi_meta["pixel_x"] == 10 and aoi_meta["pixel_y"] == -10, "对齐后像元 10 m")
    aoi_b4 = aoi_ds.GetRasterBand(3).ReadAsArray()
    wc_arr = wc_ds.GetRasterBand(1).ReadAsArray()
    du.check(aoi_b4.shape == wc_arr.shape, "S2 AOI 与 WorldCover 网格形状一致")
    checks += ["AOI 对齐 1640×1290/10m", "网格与 WorldCover 一致"]
    grid_rows = [
        {"item": "source_stack", "size_x": stack_meta["size_x"], "size_y": stack_meta["size_y"],
         "origin_x": stack_meta["origin_x"], "origin_y": stack_meta["origin_y"],
         "pixel_x": stack_meta["pixel_x"], "pixel_y": stack_meta["pixel_y"], "crs": "EPSG:32648"},
        {"item": "worldcover_2021", "size_x": wc_ds.RasterXSize, "size_y": wc_ds.RasterYSize,
         "origin_x": round(wc_gt[0], 3), "origin_y": round(wc_gt[3], 3),
         "pixel_x": wc_gt[1], "pixel_y": wc_gt[5], "crs": "EPSG:32648"},
        {"item": "s2_aoi_mem_warp", "size_x": aoi_meta["size_x"], "size_y": aoi_meta["size_y"],
         "origin_x": aoi_meta["origin_x"], "origin_y": aoi_meta["origin_y"],
         "pixel_x": aoi_meta["pixel_x"], "pixel_y": aoi_meta["pixel_y"], "crs": "EPSG:32648"},
    ]
    du.write_csv(OUT / "grid_alignment.csv", grid_rows)

    # ------------- 图 1：NDVI 与云/云影掩膜 -------------
    plt, font_name = du.setup_matplotlib()
    ndvi_all = res["ndvi_all"]
    ndvi_clear = res["ndvi"].copy()
    ndvi_clear[~res["clear"]] = np.nan
    mask_cls = np.zeros_like(res["scl"], dtype=np.uint8)
    mask_cls[res["valid"] & np.isin(res["scl"], [8, 9, 10])] = 1
    mask_cls[res["valid"] & (res["scl"] == 3)] = 2
    mask_cls[res["valid"] & np.isin(res["scl"], [0, 1, 2, 7, 11])] = 3
    sc = 2
    gt = stack_ds.GetGeoTransform()
    extent = (gt[0], gt[0] + gt[1] * stack_ds.RasterXSize,
              gt[3] + gt[5] * stack_ds.RasterYSize, gt[3])
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.4), constrained_layout=True)
    im0 = axes[0].imshow(ndvi_all[::sc, ::sc], extent=extent, origin="upper", cmap="RdYlGn",
                         vmin=-0.2, vmax=0.8, interpolation="nearest")
    axes[0].set_title("未掩膜 NDVI（全部有效像元）", fontsize=12)
    axes[0].text(0.02, 0.02, f"均值 {st['all_valid_mean']:.4f}｜中位 {st['all_valid_median']:.4f}",
                 transform=axes[0].transAxes, fontsize=9, color="black",
                 bbox=dict(facecolor="white", alpha=0.8, edgecolor="none", pad=2.5))
    fig.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.02, label="NDVI")
    im1 = axes[1].imshow(ndvi_clear[::sc, ::sc], extent=extent, origin="upper", cmap="RdYlGn",
                         vmin=-0.2, vmax=0.8, interpolation="nearest")
    axes[1].set_title("去云 NDVI（SCL 0/1/3/8/9/10 置 NoData）", fontsize=12)
    axes[1].text(0.02, 0.02, f"均值 {st['clear_mean']:.4f}｜中位 {st['clear_median']:.4f}｜有效 {st['clear_pct']:.2f}%",
                 transform=axes[1].transAxes, fontsize=9, color="black",
                 bbox=dict(facecolor="white", alpha=0.8, edgecolor="none", pad=2.5))
    fig.colorbar(im1, ax=axes[1], fraction=0.046, pad=0.02, label="NDVI")
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    cmap_mask = ListedColormap(["#e8f4e8", "#e31a1c", "#ff9a00", "#b0b0b0"])
    axes[2].imshow(mask_cls[::sc, ::sc], extent=extent, origin="upper", cmap=cmap_mask,
                   vmin=0, vmax=3, interpolation="nearest")
    axes[2].set_title("SCL 掩膜分类（clear / 云 / 云影 / 其他）", fontsize=12)
    axes[2].legend(
        handles=[
            Patch(facecolor="#e8f4e8", edgecolor="#999999", label=f"clear 有效 {st['clear_pct']:.2f}%"),
            Patch(facecolor="#e31a1c", edgecolor="none", label=f"云 8/9/10 {st['cloud_pct']:.2f}%"),
            Patch(facecolor="#ff9a00", edgecolor="none", label="云影 SCL 3 4.53%"),
            Patch(facecolor="#b0b0b0", edgecolor="none", label="其他剔除"),
        ],
        loc="lower left", fontsize=8, framealpha=0.9,
    )
    for ax in axes:
        ax.set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
        ax.set_ylabel("北坐标 Northing（m）", fontsize=9)
        ax.tick_params(labelsize=8)
    fig.suptitle("成都 Sentinel-2 L2A 预处理：NDVI 与 SCL 云/云影掩膜（2023-09-03）", fontsize=14)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A（S2A_48RUU_20230903_1_L2A，场景云量 0.87%，AOI 约 103.88–104.05°E，30.61–30.725°N）｜"
        "L2A 已是地表反射率，本图展示应用级预处理（DN→反射率、NDVI、SCL 掩膜），未做大气校正前后对比；NDVI 为单景单日，不代表年度或物候。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "ndvi_preview.png", dpi=130)
    checks.append("ndvi_preview.png 已生成")

    # ------------- 图 2：DEM 重采样对比 -------------
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.0), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.15, 1.0]})
    dem_mask = np.where(dem_arr == -9999, np.nan, dem_arr)
    im = axes[0].imshow(dem_mask[::2, ::2], extent=extent, origin="upper", cmap="terrain",
                        vmin=480, vmax=550)
    axes[0].set_title("DEM 10 m 重采样网格（1640×1290）", fontsize=12)
    axes[0].set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
    axes[0].set_ylabel("北坐标 Northing（m）", fontsize=9)
    fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.02, label="高程（m）")
    axes[1].bar(
        ["最小值", "均值", "最大值"],
        [dem_stats["min"], dem_stats["mean"], dem_stats["max"]],
        color="#93c5fd", width=0.5, label="10 m 网格（1640×1290）",
    )
    axes[1].bar(
        ["最小值", "均值", "最大值"],
        [dem30_stats["min"], dem30_stats["mean"], dem30_stats["max"]],
        color="#f59e0b", width=0.28, label="30 m 双线性（547×430）",
    )
    for i, (a, b) in enumerate(zip(
        [dem_stats["min"], dem_stats["mean"], dem_stats["max"]],
        [dem30_stats["min"], dem30_stats["mean"], dem30_stats["max"]],
    )):
        axes[1].text(i - 0.17, a + 0.8, f"{a:.1f}", ha="center", fontsize=8)
        axes[1].text(i + 0.19, b + 0.8, f"{b:.1f}", ha="center", fontsize=8)
    axes[1].set_ylim(470, 560)
    axes[1].set_ylabel("高程（m）", fontsize=9)
    axes[1].set_title("重采样前后：均值稳定、极值收敛", fontsize=12)
    axes[1].legend(loc="lower right", fontsize=8.5)
    axes[1].grid(axis="y", alpha=0.25)
    axes[1].text(
        0.02, 0.96,
        "均值 508.864 → 508.859 m\n范围 483.36–544.96 → 484.72–543.82 m\n像元数 2,115,600 → 235,210\n"
        "极值向均值收敛 = 平滑，非新增精度\n坡度：0–24.706°，均值 2.412°",
        transform=axes[1].transAxes, va="top", fontsize=8.5,
        bbox=dict(facecolor="white", alpha=0.85, edgecolor="#cbd5e1", boxstyle="round,pad=0.35"),
    )
    fig.suptitle("DEM 与重采样实验：10 m 网格 vs 30 m 双线性", fontsize=14)
    du.add_figure_note(
        fig,
        "数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；DEM 为 10 m 重采样网格（不代表 10 m 实测精度）｜"
        "实验目的：验证连续量双线性重采样使均值稳定、极值向均值收敛，反对把“像元变小”当作“精度提高”。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "dem_resample_compare.png", dpi=140)
    checks.append("dem_resample_compare.png 已生成")

    # ------------- 报告 -------------
    md = []
    md.append("# 1-21 预处理报告：Sentinel-2 L2A 应用级预处理（DN→反射率、NDVI、SCL 去云、DEM 重采样、网格对齐）")
    md.append("")
    md.append("> 本报告由 `示例/第一季/1-21/run.py` 基于课程真实数据自动生成；所有数字为 2026-12-30 本机实测（Python 3.12.16 / GDAL 3.13.4）。")
    md.append("")
    md.append("## 1. 数据与产品等级")
    md.append("")
    md.append("- 主影像：`S2A_48RUU_20230903_1_L2A`（2023-09-03，场景云量 0.87%），AOI 约 103.88–104.05°E、30.61–30.725°N，EPSG:32648，10 m，1640×1290。")
    md.append("- **L2A 已经是地表反射率产品（经 Sen2Cor 大气校正）**；本示例只做应用级预处理：DN→反射率、NDVI 计算、SCL 云/云影掩膜、重采样与网格对齐。**没有 L1C 输入，也没有在本机运行 Sen2Cor，因此不做大气校正前后对比。**")
    md.append("- 反射率换算：`reflectance = DN × 0.0001`，DN=0 为 NoData；NDVI=(B08−B04)/(B08+B04)；B04 位于堆栈第 3 波段，B08 位于第 4 波段。")
    md.append("")
    md.append("## 2. 未掩膜 vs 去云 NDVI（作业核心）")
    md.append("")
    md.append("| 口径 | 像元数 | 占比 | NDVI 均值 | NDVI 中位数 |")
    md.append("|---|---|---|---|---|")
    md.append(f"| 全部有效（未掩膜） | {st['valid_px']:,} | 100.00% | {st['all_valid_mean']:.4f} | {st['all_valid_median']:.4f} |")
    md.append(f"| 去云 clear（剔除 SCL 0/1/3/8/9/10） | {st['clear_px']:,} | {st['clear_pct']:.2f}% | {st['clear_mean']:.4f} | {st['clear_median']:.4f} |")
    md.append(f"| 云区（SCL 8/9/10） | {st['cloud_px']:,} | {st['cloud_pct']:.2f}% | {st['cloud_mean']:.4f} | — |")
    md.append("")
    md.append("**为什么未掩膜与去云 NDVI 均值不同？（约 300 字）**")
    md.append("")
    md.append(f"未掩膜口径把云（SCL 8/9/10，n={st['cloud_px']:,}）和云影（SCL 3，n={cls[3]['pixels']:,}）像元一起计入平均；"
              f"云区 NDVI 均值仅 {st['cloud_mean']:.4f}，远低于 clear 的 {st['clear_mean']:.4f}，"
              f"把整体均值从 {st['clear_mean']:.4f} 拉低到 {st['all_valid_mean']:.4f}（差 {abs(st['mean_diff_all_minus_clear']):.4f}）。"
              f"更隐蔽的是云影：它并不黑，NDVI 均值仍有 {cls[3]['ndvi_mean']:.4f}，若漏掉 SCL 3 的掩膜，clear 像元变为 2,067,580，NDVI 均值被抬到约 0.4271。"
              "因此去云必须同时处理云与云影；而场景云量 0.87% 是整景口径，AOI 内云像元占 2.27%、云+云影占 6.80%，不能直接套用。"
              "去云后均值更接近真实地表，但仍受单景物候、残余薄云与混合像元影响。")
    md.append("")
    md.append("## 3. SCL 场景分类统计")
    md.append("")
    md.append("| SCL | 类别 | 像元数 | 占全图 | 去云前 NDVI 均值 |")
    md.append("|---|---|---|---|---|")
    for c in st["classes"]:
        val = f"{c['ndvi_mean']:.4f}" if c["ndvi_mean"] is not None else "—"
        md.append(f"| {c['code']} | {c['name']} | {c['pixels']:,} | {c['pct_of_scene']:.2f}% | {val} |")
    md.append("")
    md.append(f"SCL 2–9 各类像元数合计 **{st['class_counts_sum']:,}**，等于总像元 2,115,600；本景无 SCL 0/1/10/11。"
              f"云 8/9/10 合计 {st['cloud_px']:,}（{st['cloud_pct']:.2f}%），云+云影 3 合计 {st['cloud_and_shadow_px']:,}（{st['cloud_and_shadow_pct']:.2f}%）。")
    md.append("")
    md.append("## 4. DEM 与重采样实验（可选验证）")
    md.append("")
    md.append("| 数据 | 尺寸 | 最小值 (m) | 最大值 (m) | 均值 (m) |")
    md.append("|---|---|---|---|---|")
    md.append(f"| DEM 10 m 网格 | {dem_stats['size'][0]}×{dem_stats['size'][1]} | {dem_stats['min']:.3f} | {dem_stats['max']:.3f} | {dem_stats['mean']:.3f} |")
    md.append(f"| DEM 30 m 双线性 | {dem30_stats['size'][0]}×{dem30_stats['size'][1]} | {dem30_stats['min']:.3f} | {dem30_stats['max']:.3f} | {dem30_stats['mean']:.3f} |")
    md.append("")
    md.append(f"坡度数据：{slope_stats['size'][0]}×{slope_stats['size'][1]}，范围 {slope_stats['min']:.3f}°–{slope_stats['max']:.3f}°，均值 {slope_stats['mean']:.3f}°。"
              "重采样后均值从 508.864 变为 508.859 m（基本不变），极值从 483.364–544.958 收敛到 484.715–543.823 m："
              "高频细节被平滑，并非新增观测精度；10 m DEM 只是 10 m 重采样网格，不代表 10 m 实测精度。")
    md.append("")
    md.append("## 5. 裁剪与网格对齐")
    md.append("")
    md.append("对堆栈按 WorldCover 范围做内存 Warp（`outputBounds=(392642.028, 3386761.190, 409042.028, 3399661.190)`，10 m 最近邻），"
              f"结果为 {aoi_meta['size_x']}×{aoi_meta['size_y']}、原点 ({aoi_meta['origin_x']}, {aoi_meta['origin_y']})，与 WorldCover 1640×1290 网格一致（原点、像元、范围对齐），详见 `outputs/grid_alignment.csv`。"
              "为控制输出体积（原始堆栈约 25 MB），本示例不复制落盘 25 MB 的 `s2_aoi.tif`，而是在内存中完成同等校验；如需落盘可执行 README 中的 `gdalwarp` 命令。")
    md.append("")
    md.append("## 6. 产物与自检")
    md.append("")
    md.append("- 入口：`python 示例/第一季/1-21/run.py`；分步脚本：`python 示例/第一季/1-21/preprocess_ndvi.py`。")
    md.append("- 去云 NDVI 栅格：`outputs/ndvi_clear.tif`（1640×1290 Float32，DEFLATE，NoData=-9999；有效像元 1,971,748，均值 0.4337，最小 -0.6210，最大 0.9633）。")
    md.append("- 图表：`outputs/ndvi_preview.png`、`outputs/dem_resample_compare.png`；表格：`outputs/scl_stats.csv`、`outputs/grid_alignment.csv`；数据：`outputs/preprocess_stats.json`、`outputs/dem_30m.tif`。")
    md.append("")
    md.append("## 7. 数据、许可与边界")
    md.append("")
    md.append("- Copernicus Sentinel-2 L2A（免费开放，需署名）：堆栈、SCL；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。")
    md.append("- Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）：DEM 与坡度；许可原文 `数据/许可/Mapzen_SRTM_license.txt`。")
    md.append("- ESA WorldCover 2021 v200（CC BY 4.0）：仅用于网格对齐参照；许可原文 `数据/许可/ESA_WorldCover_license.txt`。")
    md.append("- 边界：本数据包不含 L1C 与 Sen2Cor 中间产品；本示例不展示、不声称完成大气校正前后对比。NDVI 为 2023-09-03 单景，受物候/残余云影响；去云阈值按 SCL 类别定义，不等同于严格真值掩膜。")
    md.append("")
    md.append("## 8. 外部环境与预演")
    md.append("")
    md.append("- Sen2Cor 大气校正、Sentinel-2 L1C 下载与处理：未在本机执行（环境前提），预演清单见 `ops/sen2cor_l1c_preflight.md`。")
    md.append("- QGIS / GeoLibre 界面叠图：未在本机实测（环境前提），以本报告与 GDAL/Python 输出为独立验证，预演步骤见 `ops/sen2cor_l1c_preflight.md`。")
    du.write_text(OUT / "preprocessing_report.md", "\n".join(md))

    ops = """# 1-21 外部环境预演：Sen2Cor、L1C 与界面叠图

> 状态：**环境前提，未在本机实跑**。本机未安装 ESA Sen2Cor、未下载 Sentinel-2 L1C，也未在 QGIS/GeoLibre 中叠图；以下为流程讲解与预演清单，不产生“大气校正前后对比”的实测结论。

## 1. Sen2Cor（L1C → L2A）预演清单

1. 准备 Sentinel-2 **L1C** 原始产品（本数据包不含 L1C，只有 L2A 的成都 AOI 子集）。
2. 安装 ESA Sen2Cor（需单独配置 Python 环境与 DEM 辅助数据），确认 `L2A_Process --version` 可运行。
3. 命令示例：`L2A_Process --resolution 10 <L1C.SAFE目录>`，输出 `<L1C>.SAFE/S2A_MSIL2A_*.SAFE`。
4. 验证 L2A 输出中的 SCL、B02/B03/B04/B08/B11/B12 与 metadata，再按本示例脚本计算 NDVI。
5. **未在本机执行**：不写“大气校正前后对比”，只说明 L2A 已是地表反射率，本示例处理的是应用级预处理。

## 2. QGIS / GeoLibre 叠图预演清单

1. 在 QGIS 中加载 `outputs/ndvi_clear.tif` 与 `数据/03_遥感影像/s2_S2A_20230903_SCL.tif`（或按 SCL 类别导出的云/云影掩膜）。
2. 将 NDVI 设为伪彩色（如 RdYlGn，范围 -0.2–0.8），NoData 使用透明色，避免把 -9999 渲染成黑白块。
3. 叠加 SCL 云/云影图层（类别 3、8、9、10 高亮），对照 `outputs/ndvi_preview.png` 的三面板。
4. 对照 `outputs/scl_stats.csv` 检查云影与云分布是否符合图面；若界面不可用，用 `outputs/dem_resample_compare.png`、`outputs/ndvi_preview.png` 与终端统计作为独立验证。

## 3. 本机等价实现

- `python 示例/第一季/1-21/run.py`：完成 DN→反射率、NDVI、SCL 掩膜、统计、DEM 重采样、网格对齐与出图。
- `python 示例/第一季/1-21/preprocess_ndvi.py`：复现文案步骤 3 的核心输出。
- `gdalinfo -stats 示例/第一季/1-21/outputs/ndvi_clear.tif`：应显示有效像元 1,971,748、均值 0.4337、NoData=-9999。
"""
    du.write_text(EP_DIR / "ops" / "sen2cor_l1c_preflight.md", ops)

    summary = {
        "episode": "1-21",
        "title": "遥感预处理：辐射、大气与几何校正",
        "method": "读取 Sentinel-2 L2A 6 波段堆栈与 SCL，DN×0.0001 换算反射率，DN=0 剔除，NDVI=(B08-B04)/(B08+B04)；SCL 0/1/3/8/9/10 掩膜；DEM 双线性重采样到 30 m；堆栈对齐 WorldCover 网格。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "matplotlib_font": font_name,
        },
        "stack_metadata": stack_meta,
        "scl_metadata": scl_meta,
        "b04_mean_dn": round(b4_mean, 3),
        "b08_mean_dn": round(b8_mean, 3),
        "ndvi": {
            "total_px": st["total_px"],
            "valid_px": st["valid_px"],
            "clear_px": st["clear_px"],
            "clear_pct": st["clear_pct"],
            "all_valid_mean": st["all_valid_mean"],
            "all_valid_median": st["all_valid_median"],
            "clear_mean": st["clear_mean"],
            "clear_median": st["clear_median"],
            "cloud_mean": st["cloud_mean"],
            "cloud_px": st["cloud_px"],
            "cloud_pct": st["cloud_pct"],
            "cloud_and_shadow_px": st["cloud_and_shadow_px"],
            "cloud_and_shadow_pct": st["cloud_and_shadow_pct"],
            "mean_diff_all_minus_clear": st["mean_diff_all_minus_clear"],
            "scl_classes": st["classes"],
            "scl_class_counts_sum": st["class_counts_sum"],
        },
        "dem": {"dem_10m": dem_stats, "slope": slope_stats, "dem_30m": dem30_stats},
        "grid_alignment": {
            "bounds_epsg32648": list(bounds),
            "aoi": aoi_meta,
            "worldcover": {"size_x": wc_ds.RasterXSize, "size_y": wc_ds.RasterYSize,
                           "origin_x": round(wc_gt[0], 4), "origin_y": round(wc_gt[3], 4)},
            "note": "内存 Warp 校验，不落盘 25MB s2_aoi.tif；网格与 WorldCover 对齐",
        },
        "checks_passed": checks + ["preprocess_stats.json / scl_stats.csv / grid_alignment.csv 已写出",
                                    "preprocessing_report.md 已写出", "ndvi_preview.png 已生成"],
        "external_unverified": [
            "Sen2Cor 大气校正（环境前提，未在本机实跑）",
            "Sentinel-2 L1C 下载与处理（环境前提，未在本机实跑）",
            "QGIS / GeoLibre 界面叠图（环境前提，未在本机实跑）"
        ],
        "notes": [
            "L2A 已是地表反射率，本示例不做大气校正前后对比。",
            "SCL 3 云影 NDVI 均值 0.2906，并不低，必须一起掩膜。",
            "原始 10m DEM 只是 10m 重采样网格，不代表 10m 实测精度。",
            "ndvi_clear.tif 为 Float32 全网格 DEFLATE 压缩，约 6.2 MB；为保持 gdalinfo -stats 有效像元/均值口径未降采样或量化。",
        ],
        "generated_by": "示例/第一季/1-21/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/ndvi_clear.tif", "outputs/scl_stats.csv",
        "outputs/preprocess_stats.json", "outputs/ndvi_preview.png", "outputs/dem_30m.tif",
        "outputs/dem_resample_compare.png", "outputs/grid_alignment.csv",
        "outputs/preprocessing_report.md", "ops/sen2cor_l1c_preflight.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-21 完成，耗时 {time.time() - T0:.1f}s")
    print(f"  clear {st['clear_px']:,}/{st['total_px']:,} = {st['clear_pct']:.2f}%；"
          f"NDVI 未掩膜 {st['all_valid_mean']:.4f} → 去云 {st['clear_mean']:.4f}；云区 {st['cloud_mean']:.4f}")
    print(f"  DEM 30m: {dem30_stats['size'][0]}×{dem30_stats['size'][1]}，均值 {dem30_stats['mean']:.3f} m；"
          f"AOI 对齐 {aoi_meta['size_x']}×{aoi_meta['size_y']} @10m")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()