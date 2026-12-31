# -*- coding: utf-8 -*-
"""1-22 NDVI、NDWI、NDBI：遥感指数为什么算错 —— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-22/run.py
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
import indices as idxmod  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
T0 = time.time()
WC_NAMES = {10: "Tree 树木", 30: "Grass 草地", 40: "Crop 农田", 50: "Built 建成区", 60: "Bare 裸地", 80: "Water 水体"}


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def write_b11_near(out_path: Path, res: dict) -> None:
    st = res["stack_ds"]
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        str(out_path), st.RasterXSize, st.RasterYSize, 1, gdal.GDT_UInt16,
        options=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES"],
    )
    ds.SetGeoTransform(st.GetGeoTransform())
    ds.SetProjection(st.GetProjection())
    band = ds.GetRasterBand(1)
    band.WriteArray(res["b11_near_u16"])
    band.SetNoDataValue(0)
    band.SetDescription("B11 resampled 20m->10m with nearest neighbour")
    ds.FlushCache()
    ds = None


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-22 NDVI、NDWI、NDBI：遥感指数为什么算错")
    print("=" * 72)
    checks: list[str] = []

    print("[步骤 1] 确认环境")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__}")
    du.check(int(gdal.__version__.split(".")[0]) >= 3, "GDAL 3.x 可用")
    checks.append("GDAL 3.x 可用")

    # 步骤 2：核对网格并重采样 B11
    print("[步骤 2] 核对网格并重采样 B11（20m → 10m 最近邻）")
    res = idxmod.compute_indices(REPO_ROOT)
    meta = res["meta"]
    stack_ds = res["stack_ds"]
    scl = res["scl"]
    b8_ds = gdal.Open(str(REPO_ROOT / "数据/03_遥感影像/s2_S2A_20230903_B08.tif"))
    b11_ds = gdal.Open(str(REPO_ROOT / "数据/03_遥感影像/s2_S2A_20230903_B11.tif"))
    print(
        f"  B11 原生: {b11_ds.RasterXSize}x{b11_ds.RasterYSize}，像元 {b11_ds.GetGeoTransform()[1]} m，"
        f"均值 {meta['b11_native_mean']:.3f}"
    )
    print(
        f"  B08: {b8_ds.RasterXSize}x{b8_ds.RasterYSize}，像元 {b8_ds.GetGeoTransform()[1]} m；"
        f"堆栈第 5 波段（双线性）均值 {meta['b11_stack_mean']:.3f}；B11 最近邻 10m 均值 {meta['b11_near_mean']:.3f}"
    )
    du.check((b11_ds.RasterXSize, b11_ds.RasterYSize) == (820, 645) and b11_ds.GetGeoTransform()[1] == 20,
             "B11 原生 820×645、20m")
    du.check((b8_ds.RasterXSize, b8_ds.RasterYSize) == (1640, 1290) and b8_ds.GetGeoTransform()[1] == 10,
             "B08 为 1640×1290、10m")
    du.check(abs(meta["b11_native_mean"] - 2063.648) < 0.001, "B11 原生均值 2063.648")
    du.check(abs(meta["b11_near_mean"] - 2063.648) < 0.001, "B11 最近邻 10m 均值 2063.648（与原生一致）")
    du.check(abs(meta["b11_stack_mean"] - 2063.679) < 0.001, "堆栈第 5 波段双线性均值 2063.679")
    write_b11_near(OUT / "b11_10m.tif", res)
    print("  已写出 outputs/b11_10m.tif（1640×1290 UInt16，最近邻，均值 2063.648）")
    checks += ["B11 820×645/20m", "B08 1640×1290/10m", "B11 原生/最近邻 2063.648", "堆栈第 5 波段 2063.679"]

    # 步骤 3：核对单波段与堆栈波段顺序
    print("[步骤 3] 核对单波段与堆栈波段顺序")
    print(f"  堆栈 BAND_NAMES={meta['stack_names']}")
    du.check(meta["stack_names"] == "B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22",
             "B03=第2、B04=第3、B08=第4、B11=第5、B12=第6")
    checks.append("波段顺序核对")

    # 步骤 4：三指数
    print("[步骤 4] 三指数计算（clear：排除 SCL 0/1/3/8/9/10）")
    s = res["stats"]
    idxmod.print_key_results(res)
    clear = res["clear"]
    valid = res["valid"]
    du.check(abs(s["NDVI"]["clear_mean"] - 0.4337) < 0.0002 and abs(s["NDVI"]["clear_median"] - 0.4224) < 0.0002,
             "NDVI clear 均值 0.4337 / 中位 0.4224")
    du.check(abs(s["NDWI"]["clear_mean"] - (-0.4028)) < 0.0002
             and abs(s["NDWI"]["clear_median"] - (-0.4033)) < 0.0002,
             "NDWI(B03-B08) clear 均值 -0.4028 / 中位 -0.4033")
    du.check(s["NDWI"]["gt0"] == 24564 and abs(s["NDWI"]["gt0_pct"] - 1.25) < 0.01,
             "NDWI>0 共 24,564（1.25%）")
    du.check(abs(s["NDBI"]["clear_mean"] - (-0.0872)) < 0.0002
             and abs(s["NDBI"]["clear_median"] - (-0.0848)) < 0.0002,
             "NDBI(B11-B08) clear 均值 -0.0872 / 中位 -0.0848")
    du.check(s["NDBI"]["gt0"] == 584212 and abs(s["NDBI"]["gt0_pct"] - 29.63) < 0.01,
             "NDBI>0 共 584,212（29.63%）")
    checks += ["NDVI 0.4337", "NDWI -0.4028 gt0 24564", "NDBI -0.0872 gt0 584212"]
    du.write_csv(OUT / "index_stats.csv", [
        {"index": k, "formula": {"NDVI": "(B08-B04)/(B08+B04)",
                                 "NDWI": "(B03-B08)/(B03+B08) [McFeeters 1996]",
                                 "NDBI": "(B11-B08)/(B11+B08) [Zha et al. 2003]"}[k],
         **v}
        for k, v in s.items()
    ])

    # 步骤 5：错误实验
    print("[步骤 5] 错误实验（溢出 / 未掩膜 / 错波段 / 错公式 / 漏云影）")
    b8u = stack_ds.GetRasterBand(4).ReadAsArray()
    b4u = stack_ds.GetRasterBand(3).ReadAsArray()
    with np.errstate(divide="ignore", invalid="ignore"):
        wrong = (b8u - b4u) / (b8u + b4u)
    print(f"  无符号溢出: min={float(wrong.min()):.3f} max={float(wrong.max()):.3f} mean={float(wrong.mean()):.3f}")
    du.check(abs(float(wrong.max()) - 284.383) < 0.01 and abs(float(wrong.mean()) - 1.202) < 0.001,
             "UInt16 直接计算出现 0.0 / 284.383 / 1.202 的溢出错误")
    exp_rows = idxmod.compute_error_experiments(res)
    for row in exp_rows:
        print(f"  [{row['experiment']}] {row['metric']} = {row['observed']}（正确：{row['correct']}）")
    du.write_csv(OUT / "error_experiments.csv", exp_rows)
    checks += ["UInt16 溢出 284.383/1.202", "五种错误实验对照已输出"]
    # 额外导出错波段指数到文件以便复核
    ndbi_b12 = idxmod._norm_index(res["b12_near"], res["b8"])
    st_b12 = idxmod._stats(ndbi_b12, clear)
    ndwi_gao = idxmod._norm_index(res["b8"], res["b11_near"])
    st_gao = idxmod._stats(ndwi_gao, clear)
    du.check(abs(st_b12["clear_mean"] - (-0.2513)) < 0.001 and st_b12["gt0"] == 248391,
             "错用 B12（最近邻 10m）的 NDBI 均值 -0.2513、gt0 248,391")
    du.check(abs(st_gao["clear_mean"] - 0.0872) < 0.001 and st_gao["gt0"] == 1386324,
             "Gao 版 NDWI 均值 0.0872、gt0 1,386,324（70.31%）")

    # 步骤 6：SCL 与 WorldCover 交叉检查
    print("[步骤 6] SCL 与 WorldCover 交叉检查")
    ndvi, ndwi, ndbi = res["ndvi"], res["ndwi"], res["ndbi"]
    water_scl = (scl == 6) & clear
    and_water = (ndwi > 0) & (scl == 6) & clear
    ndwi_pos_nonwater = (ndwi > 0) & (scl != 6) & clear
    scl_water_ndwi_le0 = (ndwi <= 0) & (scl == 6) & clear
    nonwater_by_scl = {int(k): int(((ndwi > 0) & (scl == k) & clear).sum()) for k in (4, 5, 7)}
    scl_cross = {
        "scl_water_clear_px": int(water_scl.sum()),
        "ndwi_pos_and_scl_water_px": int(and_water.sum()),
        "ndwi_pos_nonwater_px": int(ndwi_pos_nonwater.sum()),
        "ndwi_pos_nonwater_by_scl": nonwater_by_scl,
        "scl_water_but_ndwi_le0_px": int(scl_water_ndwi_le0.sum()),
        "ndwi_pos_total_px": int(((ndwi > 0) & clear).sum()),
        "ndbi_pos_total_px": int(((ndbi > 0) & clear).sum()),
        "scl_water_total_all_px": int((scl == 6).sum()),
    }
    print(
        f"  SCL 水体(clear) {scl_cross['scl_water_clear_px']}；NDWI>0 & SCL 水体 {scl_cross['ndwi_pos_and_scl_water_px']}；"
        f"NDWI>0 非 SCL 水体 {scl_cross['ndwi_pos_nonwater_px']}（SCL 4/5/7 = {nonwater_by_scl[4]}/{nonwater_by_scl[5]}/{nonwater_by_scl[7]}）；"
        f"SCL 6 但 NDWI<=0 {scl_cross['scl_water_but_ndwi_le0_px']}"
    )
    du.check(scl_cross["scl_water_clear_px"] == 1844 and scl_cross["ndwi_pos_and_scl_water_px"] == 870,
             "SCL 水 1,844（clear）；NDWI>0 & SCL 水 870")
    du.check(scl_cross["ndwi_pos_nonwater_px"] == 23694
             and nonwater_by_scl == {4: 21, 5: 22751, 7: 922}
             and scl_cross["scl_water_but_ndwi_le0_px"] == 974,
             "NDWI>0 非水体 23,694（21/22,751/922）；SCL 水但 NDWI<=0 974")

    wc_ds = gdal.Open(str(REPO_ROOT / "数据/05_土地覆盖/worldcover_2021_chengdu.tif"))
    wc = wc_ds.GetRasterBand(1).ReadAsArray().astype(np.int16)
    wc_counts_all = {int(c): int((wc == c).sum()) for c in (10, 30, 40, 50, 60, 80)}
    wc_counts_clear = {int(c): int(((wc == c) & clear).sum()) for c in (10, 30, 40, 50, 60, 80)}
    print(f"  WorldCover 全图: {wc_counts_all}；clear 口径: {wc_counts_clear}")
    du.check(wc_counts_all == {10: 540796, 30: 93930, 40: 236036, 50: 1161647, 60: 74094, 80: 9097},
             "WorldCover 全图六类计数与文案一致")
    du.check(wc_counts_clear[80] == 8114, "WorldCover 水体 clear 口径 8,114")
    wc_water_ndwi_pos = int(((wc == 80) & (ndwi > 0) & clear).sum())
    wc_built_ndwi_pos = int(((wc == 50) & (ndwi > 0) & clear).sum())
    print(f"  WC 水体(clear) 中 NDWI>0: {wc_water_ndwi_pos}；NDWI>0 中落在 WC 建成区: {wc_built_ndwi_pos}")
    du.check(wc_water_ndwi_pos == 5102, "WorldCover 水体 clear 中 NDWI>0 = 5,102")
    du.check(wc_built_ndwi_pos == 12800, "NDWI>0 中落在 WorldCover 建成区 = 12,800")

    strata = []
    for c in (10, 30, 40, 50, 60, 80):
        m = (wc == c) & clear
        row = {
            "wc_code": c,
            "wc_class": WC_NAMES[c],
            "pixels_all": wc_counts_all[c],
            "pixels_clear": wc_counts_clear[c],
            "ndvi_mean_clear": round(float(ndvi[m].mean()), 4),
            "ndwi_mean_clear": round(float(ndwi[m].mean()), 4),
            "ndbi_mean_clear": round(float(ndbi[m].mean()), 4),
        }
        strata.append(row)
        print(
            f"  {WC_NAMES[c]}: clear n={row['pixels_clear']:,}；NDVI {row['ndvi_mean_clear']:.4f}；"
            f"NDWI {row['ndwi_mean_clear']:.4f}；NDBI {row['ndbi_mean_clear']:.4f}"
        )
    du.write_csv(OUT / "worldcover_crosscheck.csv", strata)
    du.write_json(OUT / "scl_water_crosscheck.json", {
        "scl": scl_cross,
        "worldcover": {
            "pixels_all": wc_counts_all,
            "pixels_clear": wc_counts_clear,
            "water_clear_ndwi_pos": wc_water_ndwi_pos,
            "ndwi_pos_in_built_clear": wc_built_ndwi_pos,
        },
        "notes": [
            "所有 >0 计数均指 clear 像元内；WorldCover 全图与 clear 子集分别标注，不混用。",
            "WorldCover 只是参考分类，不是真值。",
        ],
    })
    checks += ["SCL 交叉 1844/870/23694/974", "WorldCover 全图计数", "WC 水体 8114/5102", "WC 建成 NDWI>0 12800", "分层均值"]

    # 2023 年度 NDVI 成品对照（AOI 不同，不可直接比大小）
    nd23_ds = gdal.Open(str(REPO_ROOT / "数据/03_遥感影像/ndvi_2023_103.92.tif"))
    nd23 = nd23_ds.GetRasterBand(1).ReadAsArray()
    nd23_valid = nd23[nd23 != -9999]
    print(
        f"  对照 ndvi_2023_103.92.tif：{nd23_ds.RasterXSize}×{nd23_ds.RasterYSize}，"
        f"有效 {int(nd23_valid.size):,}，均值 {float(nd23_valid.mean()):.4f}"
    )
    du.check(abs(float(nd23_valid.mean()) - 0.4058) < 0.0002 and int(nd23_valid.size) == 1082924,
             "ndvi_2023_103.92.tif 有效 1,082,924、均值 0.4058")
    du.check(nd23.shape != ndvi.shape, "年度成品 AOI 网格与本景（1640×1290）不同，不可直接比较")
    checks += ["年度 NDVI 成品口径对照"]

    # 打印错误实验关键值，方便核对
    for row in exp_rows:
        if row["experiment"].startswith("错波段") or row["experiment"].startswith("错公式") or row["experiment"].startswith("漏掩"):
            print(f"  [复核] {row['experiment']}: {row['observed']}")

    # ------------- 图：三指数预览 -------------
    plt, font_name = du.setup_matplotlib()
    gt = stack_ds.GetGeoTransform()
    extent = (gt[0], gt[0] + gt[1] * stack_ds.RasterXSize,
              gt[3] + gt[5] * stack_ds.RasterYSize, gt[3])
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.4), constrained_layout=True)
    panels = [
        ("NDVI = (B08−B04)/(B08+B04)", ndvi, "RdYlGn", -0.35, 0.85, "NDVI", "植被绿度；clear 均值 0.4337"),
        ("NDWI = (B03−B08)/(B03+B08)", ndwi, "BrBG", -0.85, 0.5, "NDWI", "McFeeters 水体指数；clear 均值 −0.4028"),
        ("NDBI = (B11−B08)/(B11+B08)", ndbi, "RdBu_r", -0.6, 0.6, "NDBI", "B11 最近邻 10m；clear 均值 −0.0872"),
    ]
    for ax, (title, arr, cmap, vmin, vmax, cblabel, sub) in zip(axes, panels):
        shown = np.where(clear, arr, np.nan)
        im = ax.imshow(shown[::2, ::2], extent=extent, origin="upper", cmap=cmap,
                       vmin=vmin, vmax=vmax, interpolation="nearest")
        ax.set_title(title, fontsize=11.5)
        ax.text(0.02, 0.02, sub, transform=ax.transAxes, fontsize=8.5, color="black",
                bbox=dict(facecolor="white", alpha=0.82, edgecolor="none", pad=2.5))
        ax.set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
        ax.set_ylabel("北坐标 Northing（m）", fontsize=9)
        ax.tick_params(labelsize=8)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02, label=cblabel)
    axes[1].text(0.02, 0.12,
                 f"clear 内 >0：NDWI {s['NDWI']['gt0']:,}（{s['NDWI']['gt0_pct']:.2f}%）；NDBI {s['NDBI']['gt0']:,}（{s['NDBI']['gt0_pct']:.2f}%）",
                 transform=axes[1].transAxes, fontsize=8, color="black",
                 bbox=dict(facecolor="white", alpha=0.82, edgecolor="none", pad=2.5))
    fig.suptitle("成都 Sentinel-2 L2A 三指数（SCL 去云；2023-09-03，clear 1,971,748 像元）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A；WorldCover 2021 v200（ESA，CC BY 4.0）仅作交叉参考、非真值｜"
        "图面为 2× 降采样显示，统计基于全分辨率 clear 像元；NDBI 使用最近邻对齐的 B11（均值 2063.648），未使用堆栈双线性第 5 波段。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "indices_preview.png", dpi=140)
    checks.append("indices_preview.png 已生成")

    # ------------- 排错表 -------------
    md = []
    md.append("# 1-22 排错表：三指数为什么算错")
    md.append("")
    md.append("> 本表由 `示例/第一季/1-22/run.py` 基于课程真实数据实测生成（2026-12-30，Python 3.12.16 / GDAL 3.13.4）。")
    md.append("")
    md.append("## 正确口径与基准值")
    md.append("")
    md.append("- 网格：Sentinel-2 堆栈 1640×1290、10 m；B11 原生 820×645、20 m，用 **最近邻** 重采样到 10 m（均值 2063.648，与原生相同）。堆栈第 5 波段为双线性对齐（均值 2063.679），本示例不用于 NDBI。")
    md.append("- 有效：B03/B04/B08/B11(near) 均 > 0；clear：valid 且 SCL ∉ {0,1,3,8,9,10}（1,971,748 像元）。")
    md.append("- 公式：NDVI=(B08−B04)/(B08+B04)；NDWI=(B03−B08)/(B03+B08)（McFeeters 1996）；NDBI=(B11−B08)/(B11+B08)（Zha et al. 2003）。")
    md.append("")
    md.append("| 指数 | clear 均值 | clear 中位数 | 最小 | 最大 | >0 像元数 | >0 占比 |")
    md.append("|---|---|---|---|---|---|---|")
    for k in ("NDVI", "NDWI", "NDBI"):
        v = s[k]
        md.append(f"| {k} | {v['clear_mean']:.4f} | {v['clear_median']:.4f} | {v['clear_min']:.4f} | {v['clear_max']:.4f} | {v['gt0']:,} | {v['gt0_pct']:.2f}% |")
    md.append("")
    md.append("## 排错表（≥3 行，实为 5 组）")
    md.append("")
    md.append("| # | 错误操作 | 现象（实测） | 验证命令/方法 | 修正与结果 |")
    md.append("|---|---|---|---|---|")
    md.append(
        "| 1 | UInt16 直接算 `(b8−b4)/(b8+b4)`，未先转 float32 | 全图 min/max/mean = **0.0 / 284.383 / 1.202**，出现远超 ±1 的值 | 检查指数范围是否落在 [−1,1]；查看位深（B08/B04 为 UInt16） | 先 `astype('float32')` 再运算；NDVI clear 均值 0.4337、范围 −0.621–0.963 |"
    )
    md.append(
        "| 2 | 不做 clear 掩膜，直接把全部有效像元当结果 | NDVI 均值 **0.4186**（n=2,115,600），比去云低 0.0151 | 对比 `ndvi[valid].mean()` 与 `ndvi[clear].mean()`；查看云区均值 0.0525 | 应用 SCL 0/1/3/8/9/10 掩膜；NDVI clear 均值 0.4337（n=1,971,748） |"
    )
    md.append(
        "| 3 | NDBI 错用 B12 代替 B11 | NDBI clear 均值 **−0.2513**、>0 仅 12.60%（248,391）；正确为 **−0.0872**、29.63%（584,212） | 查堆栈 BAND_NAMES：B11 是第 5 波段、B12 是第 6 波段；对照单波段文件 | 使用 B11（最近邻 10 m）计算 NDBI，均值回到 −0.0872 |"
    )
    md.append(
        "| 4 | NDWI 错用 Gao 版 `(B08−B11)/(B08+B11)` | clear 均值 **+0.0872**、>0 达 **70.31%**（1,386,324），把大面积非水体判成水 | 对照 McFeeters 公式 (B03−B08)/(B03+B08)；Gao 版实际是 NDMI 植被水分指数 | 改回 McFeeters NDWI：clear 均值 −0.4028、>0 仅 24,564（1.25%） |"
    )
    md.append(
        "| 5 | clear 掩膜漏掉 SCL 3（云影） | clear 像元变为 2,067,580；NDVI 均值升至 **0.4271**、NDWI −0.3955、NDBI −0.0876 | 查 SCL 各类计数：SCL 3 有 95,832 像元（4.53%），NDVI 均值 0.2906 并不低 | 把 3 加回掩膜；NDVI 回到 0.4337、NDWI −0.4028、NDBI −0.0872 |"
    )
    md.append("")
    md.append("## SCL 与 WorldCover 交叉检查（参考，非真值）")
    md.append("")
    md.append(f"- SCL 水体（clear）{scl_cross['scl_water_clear_px']:,}；NDWI>0 且 SCL 水体 {scl_cross['ndwi_pos_and_scl_water_px']:,}；NDWI>0 但非 SCL 水体 {scl_cross['ndwi_pos_nonwater_px']:,}（SCL 5 裸地/建成 {nonwater_by_scl[5]:,}、SCL 7 未分类 {nonwater_by_scl[7]:,}、SCL 4 植被 {nonwater_by_scl[4]:,}）；SCL 6 但 NDWI≤0 {scl_cross['scl_water_but_ndwi_le0_px']:,}。")
    md.append(f"- WorldCover 水体 clear 口径 {wc_counts_clear[80]:,}（全图 {wc_counts_all[80]:,}），其中 NDWI>0 为 {wc_water_ndwi_pos:,}；NDWI>0 落在 WorldCover 建成区的有 {wc_built_ndwi_pos:,}——指数阈值不能单独当水体/建成区认定。")
    md.append("- 分层均值（clear 口径）：见 `outputs/worldcover_crosscheck.csv`；WorldCover 只是 2021 参考分类、2023 影像与之相差两年，不是真值。")
    md.append("")
    md.append("## 与文案的两个数字说明")
    md.append("")
    md.append("- 实测 WorldCover 水体（clear）NDWI 均值 **0.0751**（该行 NDVI 0.0536、NDBI 0.0745）；原稿数据段表格写水体 NDWI 为 +0.0745，本示例以真实计算值为准，差异 0.0006，疑为原稿串列。其余分层均值（树木 0.6288/−0.1883、草地 0.4924/−0.1114、农田 0.5948/−0.1774、建成区 0.3158/−0.0226、裸地 0.2088/−0.0042）与文案一致。")
    md.append("- `ndvi_2023_103.92.tif` 为 1159×1008、有效 1,082,924、均值 0.4058，AOI 为 103.92–104.04°E、30.62–30.71°N，与本景 AOI 不同，不能直接比较大小。")
    md.append("")
    md.append("## 产物与复现")
    md.append("")
    md.append("- 一键：`python 示例/第一季/1-22/run.py`；分步脚本：`python 示例/第一季/1-22/indices.py`。")
    md.append("- 栅格：`outputs/b11_10m.tif`（最近邻重采样验证）；三指数全栅格约各 6.5 MB，为控制输出体积不落盘，公式与统计已在本报告与 CSV/JSON 中完整保留。")
    md.append("- 图表：`outputs/indices_preview.png`；表格/数据：`outputs/index_stats.csv`、`outputs/error_experiments.csv`、`outputs/worldcover_crosscheck.csv`、`outputs/scl_water_crosscheck.json`、`outputs/summary.json`。")
    md.append("- 步骤 7 的 QGIS / GeoLibre 出图属环境前提，未在本机实跑，预演清单见 `ops/qgis_geolibre_indices_preflight.md`。")
    md.append("")
    md.append("## 许可与边界")
    md.append("")
    md.append("- Copernicus Sentinel-2 L2A（免费开放，需署名）与 ESA WorldCover 2021 v200（CC BY 4.0）。")
    md.append("- 指数阈值结果不构成水体、建成区或规划认定依据；未修改原始数据。")
    du.write_text(OUT / "troubleshooting_table.md", "\n".join(md))

    ops = """# 1-22 步骤 7 外部预演：QGIS / GeoLibre 三指数出图

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 计算结果与 `outputs/indices_preview.png` 作为等价验证，不声称在 QGIS 栅格计算器或 GeoLibre 界面完成实测。

## QGIS 预演清单

1. 将三指数输出为 1640×1290 Float32 GeoTIFF（NoData=-9999）；本示例为控制体积未落盘全栅格，可按 README 中的公式用 GDAL/NumPy 现场生成。
2. 添加栅格图层，符号化使用单波段伪彩色：NDVI 建议 RdYlGn（-0.2–0.8），NDWI 建议 BrBG 或蓝-红发散（-0.85–0.5），NDBI 建议 RdBu（-0.6–0.6）。
3. 渲染属性中把 NoData 设为透明；**不要用默认拉伸把 -9999 显示成黑/白块**。
4. 叠加 SCL 水体（类别 6）轮廓或栅格，检查 NDWI>0 与 SCL 水体不一致区域（NDWI>0 共 24,564，仅 870 落在 SCL 水体）。
5. 与 `outputs/indices_preview.png` 对照色调、空间格局与统计标注。

## GeoLibre 预演清单

1. 在已连接的工作台添加三指数栅格（或导出为 COG）与 SCL 水体图层。
2. 为 NDVI/NDWI/NDBI 分别配置灰度或发散色带，明确 NoData 透明；叠加 SCL 水体轮廓目视核查。
3. 若工作台未连接，使用本地预览图与统计表替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-22/run.py`：重采样 B11、计算三指数、clear 统计、五种排错实验、SCL/WorldCover 交叉检查、出图。
- `python 示例/第一季/1-22/indices.py`：复现文案步骤 4 的核心输出与 UInt16 溢出实验。
- 自检：`python 示例/verify_examples.py --ep 1-22`。
"""
    du.write_text(EP_DIR / "ops" / "qgis_geolibre_indices_preflight.md", ops)

    summary = {
        "episode": "1-22",
        "title": "NDVI、NDWI、NDBI：遥感指数为什么算错",
        "method": "B11 原生 20m 最近邻重采样到 10m；读取堆栈 B03/B04/B08 与 SCL；按 McFeeters(1996) 与 Zha et al.(2003) 计算 NDVI/NDWI/NDBI；clear=排除 SCL 0/1/3/8/9/10；做溢出/未掩膜/错波段/错公式/漏云影五组错误实验及 SCL/WorldCover 交叉检查。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "matplotlib_font": font_name,
        },
        "grid_and_bands": {
            "b11_native": {"size": meta["b11_native_size"], "res_m": 20, "mean": meta["b11_native_mean"]},
            "b11_near_10m_mean": meta["b11_near_mean"],
            "b11_stack_bilinear_mean": meta["b11_stack_mean"],
            "stack_names": meta["stack_names"],
            "valid_px": int(valid.sum()),
            "clear_px": int(clear.sum()),
        },
        "index_stats": s,
        "scl_water_crosscheck": scl_cross,
        "worldcover": {
            "pixels_all": wc_counts_all,
            "pixels_clear": wc_counts_clear,
            "water_clear_ndwi_pos": wc_water_ndwi_pos,
            "ndwi_pos_in_built_clear": wc_built_ndwi_pos,
            "strata": strata,
            "note": "WorldCover 为参考分类而非真值；水体 NDWI clear 均值实测 0.0751，原稿表格为 0.0745（差 0.0006，疑为串列）。",
        },
        "error_experiments": exp_rows,
        "ndvi_2023_artifact_check": {
            "size": [nd23_ds.RasterXSize, nd23_ds.RasterYSize],
            "valid_px": int(nd23_valid.size),
            "mean": round(float(nd23_valid.mean()), 4),
            "note": "AOI 与本景不同，不能与本景 0.4337 直接比较大小",
        },
        "checks_passed": checks + ["index_stats.csv / error_experiments.csv / worldcover_crosscheck.csv / scl_water_crosscheck.json 已写出",
                                    "troubleshooting_table.md 已写出", "indices_preview.png 已生成", "b11_10m.tif 已写出"],
        "external_unverified": [
            "QGIS 栅格计算器出图（环境前提，未在本机实跑）",
            "GeoLibre 界面出图（环境前提，未在本机实跑）"
        ],
        "notes": [
            "NDBI 使用最近邻对齐 B11（均值 2063.648），未使用堆栈双线性第 5 波段（均值 2063.679）。",
            "所有 >0 计数均指 clear 像元内；WorldCover 全图与 clear 子集分别标注。",
            "三指数全网格 Float32 栅格各约 6.5 MB，为控制输出体积未落盘；统计、排错与预览图均已生成。",
            "实测 WorldCover 水体 NDWI clear 均值 0.0751，原稿 0.0745，差 0.0006，如实说明。",
        ],
        "generated_by": "示例/第一季/1-22/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/b11_10m.tif", "outputs/index_stats.csv",
        "outputs/error_experiments.csv", "outputs/worldcover_crosscheck.csv",
        "outputs/scl_water_crosscheck.json", "outputs/indices_preview.png",
        "outputs/troubleshooting_table.md", "ops/qgis_geolibre_indices_preflight.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-22 完成，耗时 {time.time() - T0:.1f}s")
    print(f"  NDVI {s['NDVI']['clear_mean']:.4f} / NDWI {s['NDWI']['clear_mean']:.4f} / NDBI {s['NDBI']['clear_mean']:.4f}（clear 均值）")
    print(f"  b11 near mean {meta['b11_near_mean']:.3f}；UInt16 溢出 max {float(wrong.max()):.3f}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()