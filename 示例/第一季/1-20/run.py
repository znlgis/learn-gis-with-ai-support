# -*- coding: utf-8 -*-
"""1-20 遥感物理：波段、分辨率与辐射定标 —— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-20/run.py
"""
from __future__ import annotations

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
import refl_stats  # noqa: E402
import st_b10_check  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
DATA = REPO_ROOT / "数据"
T0 = time.time()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def raster_meta(rel_path: str) -> dict:
    ds = gdal.Open(str(REPO_ROOT / rel_path))
    if ds is None:
        raise FileNotFoundError(rel_path)
    band = ds.GetRasterBand(1)
    srs = ds.GetSpatialRef()
    epsg = srs.GetAuthorityCode(None) if srs is not None else None
    gt = ds.GetGeoTransform()
    return {
        "file": rel_path,
        "size_x": ds.RasterXSize,
        "size_y": ds.RasterYSize,
        "bands": ds.RasterCount,
        "dtype": gdal.GetDataTypeName(band.DataType),
        "epsg": int(epsg) if epsg else None,
        "origin_x": round(gt[0], 3),
        "origin_y": round(gt[3], 3),
        "pixel_x": gt[1],
        "pixel_y": gt[5],
        "band_names": ds.GetMetadata().get("BAND_NAMES", ""),
    }


def band_stats(rel_path: str, band_index: int = 1) -> dict:
    ds = gdal.Open(str(REPO_ROOT / rel_path))
    band = ds.GetRasterBand(band_index)
    arr = band.ReadAsArray()
    nodata = band.GetNoDataValue()
    valid = arr if nodata is None else arr[arr != nodata]
    return {
        "min": float(valid.min()),
        "max": float(valid.max()),
        "mean": float(valid.mean()),
        "dtype": gdal.GetDataTypeName(band.DataType),
        "nodata": nodata,
        "size_x": ds.RasterXSize,
        "size_y": ds.RasterYSize,
    }


def make_rgb_byte(stack_ds, bands: list[int]) -> np.ndarray:
    """2%–98% 线性拉伸到 0–255（只用于显示，不改写定量数据）。"""
    chans = []
    for b in bands:
        a = stack_ds.GetRasterBand(b).ReadAsArray().astype("float32")
        lo, hi = np.percentile(a, [2, 98])
        chans.append(np.clip((a - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8))
    return np.stack(chans, axis=0)


def write_rgb_tif(path: Path, stack_ds, rgb: np.ndarray) -> None:
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        str(path), stack_ds.RasterXSize, stack_ds.RasterYSize, 3, gdal.GDT_Byte,
        options=["COMPRESS=JPEG", "JPEG_QUALITY=90", "PHOTOMETRIC=YCBCR", "TILED=YES"],
    )
    ds.SetGeoTransform(stack_ds.GetGeoTransform())
    ds.SetProjection(stack_ds.GetProjection())
    for i in range(3):
        ds.GetRasterBand(i + 1).WriteArray(rgb[i])
    ds.FlushCache()
    ds = None


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-20 遥感物理：波段、分辨率与辐射定标")
    print("=" * 72)

    # 步骤 1：确认环境
    print("[步骤 1] 确认环境")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__}")
    print(f"  当前工作目录：{Path.cwd()}")
    print(f"  仓库根目录：{rel(REPO_ROOT)}")
    checks = []
    du.check(int(gdal.__version__.split(".")[0]) >= 3, "GDAL 3.x 可用")
    checks.append("GDAL 3.x 可用")

    stack_rel = "数据/03_遥感影像/s2_l2a_20230903_stack.tif"
    b08_rel = "数据/03_遥感影像/s2_S2A_20230903_B08.tif"
    b11_rel = "数据/03_遥感影像/s2_S2A_20230903_B11.tif"
    tci_rel = "数据/03_遥感影像/s2_S2A_20230903_TCI.tif"

    # 步骤 2：看波段与原生分辨率
    print("[步骤 2] 看波段与原生分辨率")
    meta_rows = [
        raster_meta(b08_rel), raster_meta(b11_rel), raster_meta(stack_rel), raster_meta(tci_rel),
    ]
    for m in meta_rows[:3]:
        print(
            f"  {m['file'].split('/')[-1]}: {m['size_x']}x{m['size_y']} band={m['bands']} "
            f"dtype={m['dtype']} EPSG:{m['epsg']} origin=({m['origin_x']}, {m['origin_y']}) "
            f"pixel=({m['pixel_x']}, {m['pixel_y']})"
        )
    du.check(
        (meta_rows[0]["size_x"], meta_rows[0]["size_y"]) == (1640, 1290)
        and meta_rows[0]["pixel_x"] == 10,
        "B08 为 1640×1290、10m",
    )
    du.check(
        (meta_rows[1]["size_x"], meta_rows[1]["size_y"]) == (820, 645)
        and meta_rows[1]["pixel_x"] == 20,
        "B11 为 820×645、20m",
    )
    du.check(
        meta_rows[0]["origin_x"] == meta_rows[1]["origin_x"]
        and meta_rows[0]["origin_y"] == meta_rows[1]["origin_y"],
        "B08 与 B11 同裁剪窗口、同原点",
    )
    stack_names = meta_rows[2]["band_names"]
    du.check(
        stack_names == "B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22",
        "堆栈 BAND_NAMES 顺序正确",
    )
    print(f"  堆栈 BAND_NAMES={stack_names}")
    checks += ["B08 1640×1290/10m", "B11 820×645/20m", "同原点", "堆栈波段顺序正确"]

    # 步骤 3：看 DN 范围（不是反射率）
    print("[步骤 3] 看 DN 范围（不是反射率）")
    b08 = band_stats(b08_rel)
    b11 = band_stats(b11_rel)
    tci_stats = [band_stats(tci_rel, i) for i in (1, 2, 3)]
    print(
        f"  B08(min={b08['min']:.3f}, max={b08['max']:.3f}, mean={b08['mean']:.3f}) "
        f"B11(mean={b11['mean']:.3f})"
    )
    print(
        "  TCI 三通道 min="
        + "/".join(f"{s['min']:.0f}" for s in tci_stats)
        + " max=" + "/".join(f"{s['max']:.0f}" for s in tci_stats)
        + f" dtype={tci_stats[0]['dtype']}"
    )
    du.check(abs(b08["max"] - 16776.0) < 1e-6 and abs(b08["min"] - 47.0) < 1e-6, "B08 DN 范围 47–16776")
    du.check(abs(b08["mean"] - 2551.895) < 0.01, "B08 DN 均值 2551.895")
    du.check(abs(b11["mean"] - 2063.648) < 0.01, "B11 原生 20m DN 均值 2063.648")
    du.check(
        [s["min"] for s in tci_stats] == [3.0, 9.0, 1.0]
        and all(s["max"] == 255.0 for s in tci_stats)
        and all(s["dtype"] == "Byte" for s in tci_stats),
        "TCI 为 Byte、最大值 255，三通道最小值 3/9/1",
    )
    checks += ["B08 DN 范围/均值", "B11 原生均值", "TCI 为 Byte 展示产品"]

    # 步骤 4：DN→反射率
    print("[步骤 4] DN→反射率（DN×0.0001，有效像元 DN>0）")
    refl_rows = refl_stats.compute_reflectance_stats(REPO_ROOT)
    expected_means = {
        "B02_blue": 0.0924, "B03_green": 0.1113, "B04_red": 0.1040,
        "B08_nir": 0.2552, "B11_swir16": 0.2064, "B12_swir22": 0.1485,
    }
    for r in refl_rows:
        print(
            f"  {r['band']}: valid_px={r['valid_px']} valid_ratio={r['valid_ratio']:.4f} "
            f"mean_refl={r['mean_refl']:.4f} min={r['min_refl']:.4f} max={r['max_refl']:.4f}"
        )
        du.check(
            abs(r["mean_refl"] - expected_means[r["band"]]) <= 0.0005,
            f"{r['band']} 反射率均值 {r['mean_refl']:.4f} 与文案一致",
        )
    du.check(refl_rows[0]["valid_px"] == 2115599, "B02 有效像元 2,115,599（仅 1 个 DN=0）")
    du.check(all(r["valid_px"] == 2115600 for r in refl_rows[1:]), "其余五波段有效像元 2,115,600")
    du.check(abs(refl_rows[3]["mean_dn"] / 10000.0 - 0.2552) < 0.0001, "B08 2551.9×0.0001=0.2552 自洽")
    checks += ["六波段反射率均值与文案一致", "B02 仅 1 个 DN=0", "DN×0.0001 自洽"]

    du.write_csv(OUT / "band_table.csv", refl_rows)
    du.write_csv(OUT / "raster_metadata.csv", meta_rows)
    tci_rows = [
        {"channel": ["red", "green", "blue"][i], **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}}
        for i, s in enumerate(tci_stats)
    ]
    du.write_csv(OUT / "tci_stats.csv", tci_rows)

    # 步骤 5：看 TCI 与堆栈的区别
    print("[步骤 5] 看 TCI 与堆栈的区别")
    print(
        f"  TCI: 3×Byte，展示量化 0–255；堆栈: 6×UInt16，B08 最大 {b08['max']:.0f}、"
        f"B11 堆栈均值 {refl_rows[4]['mean_dn']:.3f}（双线性对齐）vs 原生 {b11['mean']:.3f}"
    )
    du.check(refl_rows[4]["mean_dn"] != b11["mean"], "堆栈第 5 波段（双线性对齐）均值与 B11 原生 20m 均值不同")
    checks.append("TCI 与堆栈量纲/位深区别已核对")

    # 步骤 6：Landsat ST_B10 DN→K
    print("[步骤 6] Landsat ST_B10 的 DN→K")
    st = st_b10_check.compute_st_b10(REPO_ROOT)
    st_lines = [
        f"dn range {st['dn_min']:.1f} {st['dn_max']:.1f}",
        f"K range {st['k_min']:.2f} {st['k_max']:.2f} mean {st['k_mean']:.2f}",
        f"max abs diff {st['max_abs_diff_display']:.3f} mean abs diff {st['mean_abs_diff']:.4f}",
        f"K mean in Celsius: {st['k_mean_celsius']:.2f} C (brightness temperature, not LST)",
    ]
    print("  " + "\n  ".join(st_lines))
    du.check((st["dn_min"], st["dn_max"]) == (43982.0, 52794.0), "ST_B10 DN 范围 43,982–52,794")
    du.check(abs(st["k_min"] - 299.427) < 0.001 and abs(st["k_max"] - 329.285) < 0.001, "ST_B10 K 范围 299.427–329.285")
    du.check(abs(st["k_mean"] - 309.582) < 0.001, "ST_B10 K 均值 309.582")
    du.check(abs(st["max_abs_diff"] - 4.1087) < 0.002 and abs(st["mean_abs_diff"] - 0.1485) < 0.0005,
             "DN→K 重算最大差 4.109 / 平均差 0.1485")
    checks += ["ST_B10 DN→K 范围/均值", "DN→K 重算差值 4.109/0.1485"]
    du.write_text(OUT / "st_b10_check_output.txt", "\n".join(st_lines) + "\n")
    st_summary = {**st, "checks": [
        "公式 K = DN×0.00341802 + 149.0",
        "ST_B10 为地表亮度温度，未做发射率校正，不等于 LST",
        "差值 4.109 K 来自 30m→15m 重采样顺序差异",
    ]}

    # 步骤 7：波段组合（真彩色 / 标准假彩色）
    print("[步骤 7] 波段组合：真彩色 B04/B03/B02、标准假彩色 B08/B04/B03")
    stack_ds = gdal.Open(str(REPO_ROOT / stack_rel))
    rgb_true = make_rgb_byte(stack_ds, [3, 2, 1])
    rgb_false = make_rgb_byte(stack_ds, [4, 3, 2])
    write_rgb_tif(OUT / "true_color.tif", stack_ds, rgb_true)
    write_rgb_tif(OUT / "false_color.tif", stack_ds, rgb_false)
    for name in ("true_color.tif", "false_color.tif"):
        ds = gdal.Open(str(OUT / name))
        du.check(
            ds.RasterXSize == 1640 and ds.RasterYSize == 1290 and ds.RasterCount == 3
            and gdal.GetDataTypeName(ds.GetRasterBand(1).DataType) == "Byte",
            f"{name} 为 1640×1290×3 Byte GeoTIFF",
        )
    checks.append("真/假彩色 GeoTIFF（1640×1290×3 Byte）已生成")

    # 图：真彩色 / 假彩色 / 官方 TCI 对照
    plt, font_name = du.setup_matplotlib()
    tci_ds = gdal.Open(str(REPO_ROOT / tci_rel))
    tci_rgb = np.stack([tci_ds.GetRasterBand(i).ReadAsArray() for i in (1, 2, 3)], axis=0)
    gt = stack_ds.GetGeoTransform()
    extent = (gt[0], gt[0] + gt[1] * stack_ds.RasterXSize,
              gt[3] + gt[5] * stack_ds.RasterYSize, gt[3])
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.2), constrained_layout=True)
    panels = [
        (rgb_true, "真彩色（B04 / B03 / B02）", "红光-绿光-蓝光合成；2%–98% 线性拉伸"),
        (rgb_false, "标准假彩色（B08 / B04 / B03）", "近红外-红光-绿光合成；2%–98% 线性拉伸"),
        (tci_rgb, "官方 TCI（8-bit 展示产品）", "3 波段 Byte，仅作显示，不作定量"),
    ]
    for ax, (img, title, sub) in zip(axes, panels):
        ax.imshow(np.transpose(img, (1, 2, 0)), extent=extent, origin="upper", interpolation="bilinear")
        ax.set_title(title, fontsize=12)
        ax.set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
        ax.set_ylabel("北坐标 Northing（m）", fontsize=9)
        ax.text(0.02, 0.02, sub, transform=ax.transAxes, fontsize=8.5, color="white",
                bbox=dict(facecolor="black", alpha=0.55, edgecolor="none", pad=2.5))
        ax.tick_params(labelsize=8)
    fig.suptitle("成都 Sentinel-2 L2A 波段组合对比（2023-09-03）", fontsize=14)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A（S2A_48RUU_20230903_1_L2A，AOI 约 103.88–104.05°E，30.61–30.725°N）｜"
        "图面为 2%–98% 拉伸或官方 TCI 显示值，仅用于波段组合同址对比，不作定量反演，不构成测绘依据。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "band_combo_preview.png", dpi=150)
    print(f"  字体：{font_name}；已输出 outputs/band_combo_preview.png")
    checks.append("band_combo_preview.png 已生成")

    # 报告：波段物理量对照表 + ST_B10 定标校验
    md = []
    md.append("# 1-20 小报告：Sentinel-2 六波段物理量对照表 + Landsat ST_B10 定标校验")
    md.append("")
    md.append("> 本报告由 `示例/第一季/1-20/run.py` 基于课程真实数据自动生成。")
    md.append("")
    md.append("## 一、Sentinel-2 L2A 六波段物理量对照表")
    md.append("")
    md.append("影像：`S2A_48RUU_20230903_1_L2A`（2023-09-03，场景云量 0.87%），EPSG:32648，AOI 约 103.88–104.05°E、30.61–30.725°N。")
    md.append("反射率口径：`reflectance = DN × 0.0001`，仅统计 `DN > 0` 的有效像元（整景 2,115,600 像元；B02 有 1 个 DN=0）。")
    md.append("")
    md.append("| 波段 | 堆栈序号 | 中心波长 (nm) | 原生分辨率 | 堆栈中分辨率 | 有效像元 | 反射率均值 | 反射率最小 | 反射率最大 | 典型用途 |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in refl_rows:
        md.append(
            f"| {r['band']} | {r['stack_index']} | {r['wavelength_nm']} | {r['native_res_m']} m | {r['stack_res_m']} m | "
            f"{r['valid_px']:,} | {r['mean_refl']:.4f} | {r['min_refl']:.4f} | {r['max_refl']:.4f} | {r['typical_use']} |"
        )
    md.append("")
    md.append("说明：B11/B12 原生为 20 m（820×645），在 6 波段堆栈中为对齐 10 m 网格做了双线性重采样；"
              "B11 原生均值 2063.648，堆栈第 5 波段均值 2063.679。B08 单波段原生统计："
              f"Minimum={b08['min']:.3f}、Maximum={b08['max']:.3f}、Mean={b08['mean']:.3f}；"
              f"×0.0001 得 {b08['mean'] * 0.0001:.4f}，与表内 0.2552 一致。")
    md.append("")
    md.append("### TCI 与定量堆栈的区别")
    md.append("")
    md.append("| 产品 | 波段/类型 | 值域 | 用途 |")
    md.append("|---|---|---|---|")
    md.append("| `s2_l2a_20230903_stack.tif` | 6 波段 UInt16 | DN 0–65535（B08 实测 47–16776） | 保留原始 DN，可换算反射率 |")
    md.append("| `s2_S2A_20230903_TCI.tif` | 3 波段 Byte | 0–255（三通道最小值 3/9/1，最大值 255） | 真彩色展示产品，不可当作定量反射率 |")
    md.append("")
    md.append("## 二、Landsat 9 ST_B10 定标校验（DN → 亮度温度 K）")
    md.append("")
    md.append("数据：`LC09_L2SP_130039_20230415_02_T1`（2023-04-15），15 km×15 km 窗口，1000×1000 展示网格。")
    md.append("USGS Collection 2 Level-2 定标公式：")
    md.append("")
    md.append("~~~text")
    md.append("K = DN × 0.00341802 + 149.0")
    md.append("~~~")
    md.append("")
    md.append("| 指标 | 实测值 |")
    md.append("|---|---|")
    md.append(f"| DN 范围 | {st['dn_min']:.0f} – {st['dn_max']:.0f}（均值 {st['dn_mean']:.3f}） |")
    md.append(f"| 亮度温度 K 范围 | {st['k_min']:.3f} – {st['k_max']:.3f} K |")
    md.append(f"| 亮度温度 K 均值 | {st['k_mean']:.3f} K（{st['k_mean_celsius']:.2f} ℃） |")
    md.append(f"| 重算最大绝对差 | {st['max_abs_diff']:.4f} K（显示为 {st['max_abs_diff_display']:.3f}） |")
    md.append(f"| 重算平均绝对差 | {st['mean_abs_diff']:.4f} K |")
    md.append("")
    md.append("**为什么重算差 4.1 K 不是公式错？** 原始 DN 为 30 m 网格，先按公式换算为 K 再双线性重采样到 15 m 展示网格；"
              "而 `chengdu_landsat_st_b10_dn.tif` 是 DN 先最近邻重采样到 15 m 再用同一公式换算——两条处理顺序在边界/混合像元处产生差异，"
              "最大 4.109 K、平均 0.1485 K，量级合理。")
    md.append("")
    md.append("### 亮度温度 ≠ LST（150 字内）")
    md.append("")
    md.append("ST_B10 是经大气校正后的地表**亮度温度**（brightness temperature），单位 K，未做地表发射率校正，"
              "也未考虑地形与大气再校正，因此既不是通常意义的 LST（地表温度），更不是气温。"
              "若要得到 LST，需再按发射率 ε（同场景 ST_EMIS 或 NDVI 阈值法）做普朗克反演校正；本数据未做该步，309.58 K 不可直接当 LST 或气温发布。")
    md.append("")
    md.append("## 三、产物与复现")
    md.append("")
    md.append("- 一键复现：`python 示例/第一季/1-20/run.py`；分步脚本：`refl_stats.py`、`st_b10_check.py`。")
    md.append("- 图表：`outputs/band_combo_preview.png`；真彩色/假彩色 GeoTIFF：`outputs/true_color.tif`、`outputs/false_color.tif`（JPEG 压缩、全网格 1640×1290×3 Byte，仅作显示）。")
    md.append("- 步骤 8 的 QGIS / GeoLibre 波段合成界面操作属环境前提，未在本机实跑，预演步骤见 `ops/qgis_geolibre_band_combos.md`。")
    md.append("")
    md.append("## 四、数据与许可")
    md.append("")
    md.append("- Copernicus Sentinel-2 L2A（免费开放，需署名）—— `数据/03_遥感影像/`；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。")
    md.append("- USGS/NASA Landsat 9 Collection 2（公有领域）—— `数据/08_夜间灯光与热红外/`；许可原文 `数据/许可/USGS_Landsat_license.txt`。")
    md.append("- 本示例仅用于教学演示，不构成气象、测绘或投资依据；未修改任何原始数据。")
    du.write_text(OUT / "band_table.md", "\n".join(md))

    # 步骤 8 外部预演说明
    ops_md = """# 1-20 步骤 8 外部预演：QGIS / GeoLibre 波段合成

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 生成的真/假彩色 GeoTIFF 与 `outputs/band_combo_preview.png` 作为等价验证；界面操作需在装有 QGIS 或已连接 GeoLibre 工作台的机器上预演并准备备用截图。

## QGIS 预演清单

1. 打开 QGIS，图层 → 添加图层 → 添加栅格图层，选择 `数据/03_遥感影像/s2_l2a_20230903_stack.tif`。
2. 图层属性 → 符号化 → 渲染类型选“多波段彩色”。
3. 真彩色：红=B04_red（Band 3）、绿=B03_green（Band 2）、蓝=B02_blue（Band 1）；对比度增强选“最小/最大值”或“累计计数裁剪 2%–98%”。
4. 标准假彩色：红=B08_nir（Band 4）、绿=B04_red（Band 3）、蓝=B03_green（Band 2）。
5. 目视检查：假彩色中植被应呈红色、水体偏暗蓝黑、建成区灰青；与 `outputs/band_combo_preview.png` 及 `outputs/false_color.tif` 的位置、色调对照。
6. 注意：QGIS 界面里的 Band 编号与 `gdal_translate -b` 的堆栈内部序号相同；不要与单波段文件名（B02/B03/B04/B08）混淆。

## GeoLibre 预演清单

1. 在已连接的 GeoLibre 工作台打开/添加 `s2_l2a_20230903_stack.tif`（或等待根代理确认工作台连接后再演练）。
2. 图层样式使用多波段 RGB：真彩色（3,2,1）、假彩色（4,3,2），拉伸方式选 2%–98% 线性拉伸。
3. 截图保存到本集 `outputs/`（仅当实际执行界面操作后）；未执行前以命令行产物为准，不声称为本机实测。

## 降级/备用方案

- 界面不可用：直接使用 `outputs/band_combo_preview.png`、`outputs/true_color.tif`、`outputs/false_color.tif` 进行讲解与对照。
- 复现命令：
  - `gdal_translate -b 3 -b 2 -b 1 -ot Byte -scale 数据/03_遥感影像/s2_l2a_20230903_stack.tif true_color.tif`
  - `gdal_translate -b 4 -b 3 -b 2 -ot Byte -scale 数据/03_遥感影像/s2_l2a_20230903_stack.tif false_color.tif`
"""
    du.write_text(EP_DIR / "ops" / "qgis_geolibre_band_combos.md", ops_md)

    # summary.json
    summary = {
        "episode": "1-20",
        "title": "遥感物理：波段、分辨率与辐射定标",
        "method": "GDAL/NumPy 读取 Sentinel-2 L2A 单波段与 6 波段堆栈，DN×0.0001 换算反射率；Landsat ST_B10 用 K=DN×0.00341802+149.0 校验；2%–98% 拉伸生成真/假彩色显示产品。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "matplotlib_font": font_name,
        },
        "key_results": {
            "stack_size": [meta_rows[2]["size_x"], meta_rows[2]["size_y"]],
            "b08_native_size": [meta_rows[0]["size_x"], meta_rows[0]["size_y"]],
            "b11_native_size": [meta_rows[1]["size_x"], meta_rows[1]["size_y"]],
            "b03_native_origin": [meta_rows[0]["origin_x"], meta_rows[0]["origin_y"]],
            "b08_dn_min": b08["min"],
            "b08_dn_max": b08["max"],
            "b08_dn_mean": round(b08["mean"], 3),
            "b11_native_dn_mean": round(b11["mean"], 3),
            "b11_stack_dn_mean": refl_rows[4]["mean_dn"],
            "reflectance": {r["band"]: {"valid_px": r["valid_px"], "mean": r["mean_refl"],
                                        "min": r["min_refl"], "max": r["max_refl"]} for r in refl_rows},
            "tci": {"dtype": "Byte", "min_per_channel": [s["min"] for s in tci_stats],
                    "max_per_channel": [s["max"] for s in tci_stats]},
            "st_b10": st_summary,
        },
        "checks_passed": checks + [
            "band_table.csv / band_table.md / summary.json 已写出",
            "band_combo_preview.png 含标题、面板标注、坐标与数据署名",
        ],
        "external_unverified": [
            "QGIS GUI 波段合成（环境前提，未在本机实跑）",
            "GeoLibre 工作台波段合成（环境前提，未在本机实跑）",
        ],
        "notes": [
            "B11 原生 20m 均值 2063.648，堆栈 10m 双线性对齐后均值 2063.679。",
            "ST_B10 为地表亮度温度（未做发射率校正），不是 LST，也不是气温。",
            "true_color.tif / false_color.tif 采用 JPEG 压缩（质量 90）+ YCBCR，仅用于显示；定量计算请使用原始堆栈。",
        ],
        "generated_by": "示例/第一季/1-20/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/band_table.csv", "outputs/band_table.md",
        "outputs/raster_metadata.csv", "outputs/tci_stats.csv", "outputs/st_b10_check_output.txt",
        "outputs/true_color.tif", "outputs/false_color.tif", "outputs/band_combo_preview.png",
        "ops/qgis_geolibre_band_combos.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-20 完成，耗时 {time.time() - T0:.1f}s；输出目录 outputs/ 与 ops/")
    print(f"  关键数字：B08 DN 均值 {b08['mean']:.3f}；反射率均值 "
          + "/".join(f"{r['mean_refl']:.4f}" for r in refl_rows))
    print(f"  ST_B10: K {st['k_min']:.3f}–{st['k_max']:.3f}，均值 {st['k_mean']:.3f} K；"
          f"重算最大差 {st['max_abs_diff']:.4f} K、平均差 {st['mean_abs_diff']:.4f} K")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()
