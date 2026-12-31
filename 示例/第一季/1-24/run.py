# -*- coding: utf-8 -*-
"""1-24 变化检测与时序遥感 —— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-24/run.py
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
import ndvi_ts  # noqa: E402
from ndvi_ts import WC_NAMES, WC_ZH, YEARS  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
T0 = time.time()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-24 变化检测与时序遥感（成都 2019–2023 年度 NDVI）")
    print("=" * 72)
    checks: list[str] = []

    print("[步骤 1] 确认堆栈元数据")
    st_path = REPO_ROOT / "数据/03_遥感影像/ndvi_2019_2023_stack.tif"
    st = gdal.Open(str(st_path))
    band1 = st.GetRasterBand(1)
    st_nodata = band1.GetNoDataValue()
    st_gt = st.GetGeoTransform()
    srs = st.GetSpatialRef()
    epsg = srs.GetAuthorityCode(None) if srs is not None else None
    md = st.GetMetadata()
    stack_band_names = md.get("BAND_NAMES")
    print(f"  堆栈: {st.RasterXSize}×{st.RasterYSize}，{st.RasterCount} 波段，"
          f"{gdal.GetDataTypeName(band1.DataType)}，EPSG:{epsg}，NoData={st_nodata}")
    print(f"  原点 ({st_gt[0]:.3f}, {st_gt[3]:.3f})，像元 ({st_gt[1]}, {st_gt[5]})；元数据键：{list(md.keys())}")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__}")
    du.check((st.RasterXSize, st.RasterYSize, st.RasterCount) == (1159, 1008, 5), "堆栈 1159×1008×5 波段")
    du.check(gdal.GetDataTypeName(band1.DataType) == "Float32", "堆栈 Float32")
    du.check(st_nodata == -9999.0, "堆栈 NoData=-9999")
    du.check(int(epsg) == 32648, "堆栈 EPSG:32648")
    du.check(abs(st_gt[0] - 396487.106) < 0.01 and abs(st_gt[3] - 3397961.171) < 0.01,
             "原点约 (396487.106, 3397961.171)")
    # 五个单年文件逐个核对尺寸/网格，并抽检 2023 单年栅格与堆栈对应波段一致（文案步骤 1 同时使用两套文件）
    single_files = {y: REPO_ROOT / f"数据/03_遥感影像/ndvi_{y}_103.92.tif" for y in (2019, 2020, 2021, 2022, 2023)}
    single_stats = {}
    for y, sp in single_files.items():
        sds = gdal.Open(str(sp))
        sgt = sds.GetGeoTransform()
        du.check((sds.RasterXSize, sds.RasterYSize) == (1159, 1008)
                 and abs(sgt[0] - st_gt[0]) < 0.01 and abs(sgt[3] - st_gt[3]) < 0.01,
                 f"ndvi_{y}_103.92.tif 与堆栈网格/范围一致（1159×1008）")
        arr_s = sds.GetRasterBand(1).ReadAsArray().astype('float32')
        valid_s = arr_s[arr_s != -9999]
        single_stats[y] = {"valid_px": int(valid_s.size), "mean": round(float(valid_s.mean()), 4)}
    nd23_ds = gdal.Open(str(single_files[2023]))
    arr23 = nd23_ds.GetRasterBand(1).ReadAsArray().astype('float32')
    stack23 = st.GetRasterBand(5).ReadAsArray().astype('float32')
    du.check(np.array_equal(arr23, stack23), "ndvi_2023_103.92.tif 与堆栈 Band5 逐像元一致")
    du.check(md.get("BAND_NAMES") is None, "堆栈元数据未写 BAND_NAMES，按 Band1–5 = 2019–2023 使用")
    checks += ["堆栈 1159×1008×5 Float32/NoData=-9999/EPSG:32648", "五个单年文件与堆栈网格一致，2023 单年与 Band5 逐像元一致", "Band1–5=2019–2023"]

    print("[步骤 2] 逐年统计 + 两两差值 + OLS 趋势")
    loaded = ndvi_ts.load_stack(REPO_ROOT)
    stats = ndvi_ts.compute_stats(loaded)
    median = ndvi_ts.compute_median(REPO_ROOT)
    ndvi_ts.print_key(stats, median)

    # 逐年断言
    expect_yearly = {
        2019: (1168272, 100.00, 0.3874, 0.3640),
        2020: (1155188, 98.88, 0.3303, 0.2999),
        2021: (1132508, 96.94, 0.3678, 0.3401),
        2022: (1168272, 100.00, 0.3419, 0.3159),
        2023: (1082924, 92.69, 0.4058, 0.3886),
    }
    for row in stats["yearly"]:
        ev, ep, em, emed = expect_yearly[row["year"]]
        du.check(row["valid_px"] == ev and abs(row["valid_pct"] - ep) < 0.01
                 and abs(row["mean"] - em) < 0.0002 and abs(row["median"] - emed) < 0.0002,
                 f"{row['year']} 有效像元 {ev:,}（{ep:.2f}%）、均值 {em:.4f}、中位 {emed:.4f}")
    du.check(stats["all_valid_px"] == 1041264 and abs(stats["all_valid_pct"] - 89.13) < 0.01,
             "五年共同有效 1,041,264（89.13%）")
    du.check(stats["yearly"][0]["valid_px"] == 1159 * 1008, "2019 年 100% 有效 = 1159×1008")
    du.check(stats["yearly"][4]["valid_px"] == 1082924, "2023 年有效 1,082,924")
    p = stats["pairs"]
    du.check(p["2019_2023"] == {"n_valid": 1082924, "mean_delta": 0.0147, "median_delta": 0.02,
                                "up_gt_0.1_pct": 25.27, "down_lt_neg0.1_pct": 17.86,
                                "abs_gt_0.1_pct": 43.13, "abs_gt_0.2_pct": 20.47},
             "2019→2023：均值 +0.0147、中位 +0.02、up>0.1 25.27%、down<-0.1 17.86%、|Δ|>0.1 43.13%、|Δ|>0.2 20.47%")
    du.check(abs(p["2019_2022"]["mean_delta"] - (-0.0455)) < 0.0001
             and abs(p["2019_2022"]["abs_gt_0.1_pct"] - 39.49) < 0.01,
             "2019→2022 均值 -0.0455、|Δ|>0.1 39.49%")
    du.check(abs(p["2022_2023"]["mean_delta"] - 0.0609) < 0.0001
             and abs(p["2022_2023"]["up_gt_0.1_pct"] - 35.98) < 0.01,
             "2022→2023 均值 +0.0609、up>0.1 35.98%")
    du.check(abs(p["2020_2021"]["mean_delta"] - 0.0392) < 0.0001, "2020→2021 均值 +0.0392")
    c = stats["common_2019_2023"]
    du.check(c["n_valid"] == 1041264 and abs(c["mean_delta"] - 0.0158) < 0.0001
             and abs(c["median_delta"] - 0.0213) < 0.0001
             and abs(c["up_gt_0.1_pct"] - 25.83) < 0.01 and abs(c["down_lt_neg0.1_pct"] - 17.87) < 0.01,
             "共同有效 2019→2023 均值 +0.0158、中位 +0.0213、up 25.83%、down 17.87%")
    s = stats["slope_stats"]
    du.check(abs(s["mean"] - 0.00446) < 0.00001 and abs(s["p5"] - (-0.07867)) < 0.00001
             and abs(s["p95"] - 0.07954) < 0.00001
             and abs(s["gt_0.01_pct"] - 38.75) < 0.01 and abs(s["lt_neg0.01_pct"] - 25.61) < 0.01,
             "OLS 斜率均值 +0.00446/年、p5 -0.07867、p95 +0.07954、>0.01 占 38.75%、<-0.01 占 25.61%")
    ac = stats["adjacent_corr"]
    du.check(ac == {"2019-2020": 0.721, "2020-2021": 0.7481, "2021-2022": 0.8301, "2022-2023": 0.7971},
             "相邻年相关 0.7210 / 0.7481 / 0.8301 / 0.7971")
    checks += ["五年逐年统计", "共同有效 1,041,264/89.13%", "2019→2023 及三组对照差值", "OLS 趋势",
               "相邻年相关", "2023 有效 1,082,924"]

    print("[步骤 3] 中值对照")
    print(f"  五年像元中值文件：{median['size']}，有效 {median['valid_px']:,}，均值 {median['mean']:.4f}，"
          f"最小 {median['min']:.4f}，最大 {median['max']:.4f}；五年均值的中位数 "
          f"{float(np.median([r['mean'] for r in stats['yearly']])):.4f}（含义不同，不必相等）")
    du.check(abs(median["mean"] - 0.3672) < 0.0002 and abs(median["min"] - (-0.3821)) < 0.0002
             and abs(median["max"] - 0.8661) < 0.0002,
             "中值文件均值 0.3672、最小 -0.3821、最大 0.8661")
    checks.append("五年中值文件统计")

    print("[步骤 4] WorldCover 分层对齐与统计")
    strata = ndvi_ts.compute_strata(loaded, stats)
    exp_pixels = {10: 234191, 30: 53211, 40: 112479, 50: 719352, 60: 43257, 80: 5782}
    exp_2019 = {10: 0.5914, 30: 0.4891, 40: 0.6000, 50: 0.2863, 60: 0.3171, 80: 0.1582}
    exp_2022 = {10: 0.5006, 30: 0.4049, 40: 0.4971, 50: 0.2740, 60: 0.1612, 80: 0.1233}
    exp_2023 = {10: 0.5975, 30: 0.4977, 40: 0.5771, 50: 0.3205, 60: 0.2102, 80: 0.0860}
    exp_slope = {10: 0.0009, 30: 0.00704, 40: -0.0069, 50: 0.00922, 60: -0.0213, 80: -0.00478}
    for row in strata["rows"]:
        c_code = row["wc_code"]
        print(
            f"  {row['class']:<6} {row['class_zh']}: 总 {row['pixels_total']:,}，all5 {row['pixels_all5']:,}；"
            f"2019/2022/2023 = {row['mean_2019']:.4f}/{row['mean_2022']:.4f}/{row['mean_2023']:.4f}；"
            f"22→23 {row['delta_2022_2023']:+.4f}；斜率 {row['slope_all5']:+.5f}"
        )
        du.check(row["pixels_total"] == exp_pixels[c_code],
                 f"{row['class']} 对齐网格总像元 {exp_pixels[c_code]:,}")
        du.check(0 < row["pixels_all5"] <= row["pixels_total"],
                 f"{row['class']} 五年共同有效像元 {row['pixels_all5']:,} ≤ 总像元")
        du.check(abs(row["mean_2019"] - exp_2019[c_code]) < 0.0002
                 and abs(row["mean_2022"] - exp_2022[c_code]) < 0.0002
                 and abs(row["mean_2023"] - exp_2023[c_code]) < 0.0002,
                 f"{row['class']} 2019/2022/2023 分层均值与文案一致")
        du.check(abs(row["slope_all5"] - exp_slope[c_code]) < 0.00002,
                 f"{row['class']} 五年斜率 {exp_slope[c_code]:+.5f}")
    du.check(strata["wc_total"] == 1168272, "WorldCover 对齐网格总像元 1,168,272")
    du.check(all(abs(r["delta_2022_2023"] - 0.0) > 0 for r in strata["rows"])
             and all(r["delta_2022_2023"] > 0 for r in strata["rows"] if r["wc_code"] != 80)
             and next(r for r in strata["rows"] if r["wc_code"] == 80)["delta_2022_2023"] < 0,
             "2022→2023 五类上升、水体下降")
    checks += ["WorldCover 对齐网格 1,168,272 像元", "六类总像元与共同有效像元", "六类分层均值 2019/2022/2023",
               "六类五年斜率", "2022→2023 五升一降"]

    # ---------------- CSV / JSON ----------------
    du.write_csv(OUT / "yearly_stats.csv", stats["yearly"])
    pair_rows = []
    for key, label in [("2019_2023", "2019->2023"), ("2019_2022", "2019->2022"),
                       ("2022_2023", "2022->2023"), ("2020_2021", "2020->2021")]:
        v = stats["pairs"][key]
        pair_rows.append({"pair": label, "scope": "pairwise_valid", **v})
    pair_rows.append({
        "pair": "2019->2023", "scope": "all5_common_valid",
        "n_valid": c["n_valid"], "mean_delta": c["mean_delta"], "median_delta": c["median_delta"],
        "up_gt_0.1_pct": c["up_gt_0.1_pct"], "down_lt_neg0.1_pct": c["down_lt_neg0.1_pct"],
        "abs_gt_0.1_pct": None, "abs_gt_0.2_pct": None,
    })
    du.write_csv(OUT / "pairwise_change.csv", pair_rows)
    du.write_csv(OUT / "adjacent_corr.csv", [
        {"pair": k, "pearson_r": v} for k, v in stats["adjacent_corr"].items()
    ])
    du.write_csv(OUT / "strata_stats.csv", [
        {
            "wc_code": r["wc_code"], "class": r["class"], "class_zh": r["class_zh"],
            "pixels_total": r["pixels_total"], "pixels_all5": r["pixels_all5"],
            "valid_2019": r["valid_counts"][0], "valid_2020": r["valid_counts"][1],
            "valid_2021": r["valid_counts"][2], "valid_2022": r["valid_counts"][3],
            "valid_2023": r["valid_counts"][4],
            "mean_2019": r["mean_2019"], "mean_2020": r["mean_2020"], "mean_2021": r["mean_2021"],
            "mean_2022": r["mean_2022"], "mean_2023": r["mean_2023"],
            "delta_2022_2023": r["delta_2022_2023"], "slope_all5": r["slope_all5"],
        }
        for r in strata["rows"]
    ])

    # ---------------- 图 1：年均值/中位与有效比例 ----------------
    plt, font_name = du.setup_matplotlib()
    years = np.array(YEARS)
    means = [r["mean"] for r in stats["yearly"]]
    medians = [r["median"] for r in stats["yearly"]]
    valids = [r["valid_pct"] for r in stats["yearly"]]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.35, 1.0]})
    ax = axes[0]
    ax.plot(years, means, marker="o", color="#15803d", linewidth=2.2, label="年度均值")
    ax.plot(years, medians, marker="s", color="#f59e0b", linewidth=1.8, linestyle="--", label="年度中位数")
    for x0, y0 in zip(years, means):
        ax.annotate(f"{y0:.4f}", (x0, y0), textcoords="offset points", xytext=(0, 9),
                    ha="center", fontsize=8.5, color="#15803d")
    ax.set_xticks(years)
    ax.set_ylim(0.28, 0.46)
    ax.set_xlabel("年份", fontsize=10)
    ax.set_ylabel("NDVI", fontsize=10)
    ax.set_title("2019–2023 年度 NDVI 均值与中位数（逐年有效像元）", fontsize=12)
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right", fontsize=8.5)
    ax2 = axes[1]
    bars = ax2.bar([str(y) for y in years], valids, color="#93c5fd", edgecolor="#1e3a8a", width=0.58)
    for b, v, r in zip(bars, valids, stats["yearly"]):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.2f}%\n({r['valid_px']:,})",
                 ha="center", va="bottom", fontsize=7.8)
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("有效像元占比（%）", fontsize=10)
    ax2.set_title("逐年有效像元占比与数量（NoData=-9999 剔除后）", fontsize=12)
    ax2.grid(axis="y", alpha=0.25)
    fig.suptitle("成都 2019–2023 年度 NDVI 时序：均值 0.3303–0.4058，2023 年最高", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A 年度 NDVI 派生（每年 7–9 月单景，SCL 去云；S2B 2019–2022 / S2A 2023）｜"
        "单景年度值受物候、残余薄云与混合像元影响，不是严格变化检测，不能直接下“地表变化”结论。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "ndvi_timeseries.png", dpi=150)
    checks.append("ndvi_timeseries.png 已生成")

    # ---------------- 图 2：差值图与 OLS 斜率图 ----------------
    arrs = loaded["arrs"]
    allv = stats["all_valid_mask"]
    gt = st_gt
    extent = (gt[0], gt[0] + gt[1] * st.RasterXSize,
              gt[3] + gt[5] * st.RasterYSize, gt[3])
    delta = np.full(arrs[0].shape, np.nan, dtype="float32")
    delta[allv] = arrs[4][allv] - arrs[0][allv]
    slope_show = stats["slope"].copy()
    slope_show[~allv] = np.nan
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), constrained_layout=True)
    im0 = axes[0].imshow(delta[::2, ::2], extent=extent, origin="upper", cmap="RdBu_r",
                         vmin=-0.3, vmax=0.3, interpolation="nearest")
    axes[0].set_title("2019→2023 NDVI 差值（Δ = 2023 − 2019）", fontsize=12)
    axes[0].text(0.02, 0.02,
                 f"共同有效 {c['n_valid']:,}；均值 {c['mean_delta']:+.4f}；|Δ|>0.1 占 {p['2019_2023']['abs_gt_0.1_pct']:.2f}%",
                 transform=axes[0].transAxes, fontsize=8.5,
                 bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=2.5))
    fig.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.02, label="ΔNDVI")
    im1 = axes[1].imshow(slope_show[::2, ::2], extent=extent, origin="upper", cmap="BrBG_r",
                         vmin=-0.15, vmax=0.15, interpolation="nearest")
    axes[1].set_title("OLS 趋势斜率（NDVI/年，五年全有效像元）", fontsize=12)
    axes[1].text(0.02, 0.02,
                 f"均值 {s['mean']:+.5f}/年；p5 {s['p5']:+.5f}；p95 {s['p95']:+.5f}\n"
                 f"斜率>0.01 占 {s['gt_0.01_pct']:.2f}%；<−0.01 占 {s['lt_neg0.01_pct']:.2f}%",
                 transform=axes[1].transAxes, fontsize=8.5,
                 bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=2.5))
    fig.colorbar(im1, ax=axes[1], fraction=0.046, pad=0.02, label="NDVI/年")
    for ax in axes:
        ax.set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
        ax.set_ylabel("北坐标 Northing（m）", fontsize=9)
        ax.tick_params(labelsize=8)
    fig.suptitle("成都 2019–2023 NDVI 首尾差值与逐像元 OLS 趋势（10 m，AOI 1159×1008）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A 年度 NDVI（2019-08-23 云量 21.0% / 2020-08-27 3.0% / 2021-09-28 6.9% / 2022-07-08 3.5% / 2023-09-03 0.87%）｜"
        "图面为 2× 降采样显示，统计基于全分辨率；斜率为 NDVI/年，不是“每年百分比”，43.13% 的差值不等于 43% 地表变化。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "ndvi_change_trend.png", dpi=145)
    checks.append("ndvi_change_trend.png 已生成")

    # ---------------- 图 3：差值直方图 + 阈值占比 ----------------
    valid_d = arrs[4][allv] - arrs[0][allv]
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.6), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.3, 1.0]})
    axes[0].hist(valid_d, bins=80, range=(-0.5, 0.5), color="#60a5fa", edgecolor="white", linewidth=0.3)
    axes[0].axvline(0.1, color="#b91c1c", linestyle="--", linewidth=1.3, label="|Δ|=0.1 阈值")
    axes[0].axvline(-0.1, color="#b91c1c", linestyle="--", linewidth=1.3)
    axes[0].axvline(float(valid_d.mean()), color="#111827", linewidth=1.6,
                    label=f"均值 {c['mean_delta']:+.4f}")
    axes[0].set_xlabel("NDVI 差值（2023 − 2019）", fontsize=10)
    axes[0].set_ylabel("像元数（五年共同有效）", fontsize=10)
    axes[0].set_title("2019→2023 差值分布（n=1,041,264）", fontsize=12)
    axes[0].legend(fontsize=8.5, loc="upper right")
    axes[0].grid(axis="y", alpha=0.25)
    labels = ["up > 0.1", "down < −0.1", "|Δ| > 0.1", "|Δ| > 0.2"]
    vals = [p["2019_2023"]["up_gt_0.1_pct"], p["2019_2023"]["down_lt_neg0.1_pct"],
            p["2019_2023"]["abs_gt_0.1_pct"], p["2019_2023"]["abs_gt_0.2_pct"]]
    colors = ["#16a34a", "#dc2626", "#f59e0b", "#7c3aed"]
    bars = axes[1].bar(labels, vals, color=colors, width=0.58)
    for b, v in zip(bars, vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.2f}%", ha="center", fontsize=9.5)
    axes[1].set_ylim(0, 52)
    axes[1].set_ylabel("占两期共同有效像元（%）", fontsize=10)
    axes[1].set_title("阈值口径下的像元占比", fontsize=12)
    axes[1].tick_params(axis="x", labelsize=8.5)
    axes[1].grid(axis="y", alpha=0.25)
    fig.suptitle("2019→2023 NDVI 差值直方图与阈值占比（不直接等于“地表变化”）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A 年度 NDVI（2019-08-23 与 2023-09-03 单景，物候与传感器不同）｜"
        "up > 0.1 与 down < −0.1 为方向阈值，|Δ| > 0.1 为绝对变化阈值；单景年度值≠严格变化检测。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "ndvi_delta_hist.png", dpi=145)
    checks.append("ndvi_delta_hist.png 已生成")

    # ---------------- 报告 ----------------
    md = []
    md.append("# 1-24 时序报告：成都 2019–2023 年度 NDVI 分析")
    md.append("")
    md.append("> 由 `示例/第一季/1-24/run.py` 基于真实课程数据自动生成（实测环境 Python 3.12.16 / GDAL 3.13.4 / NumPy 2.5.5）。")
    md.append("")
    md.append("## 1. 数据与元数据")
    md.append("")
    md.append("- `ndvi_2019_2023_stack.tif`：1159×1008，5 波段 Float32，EPSG:32648，10 m，NoData=-9999，原点约 (396487.106, 3397961.171)；元数据未写 BAND_NAMES，按 Band1–5 = 2019–2023 使用。")
    md.append("- 年度场景：2019-08-23（云量 21.0%，S2B）、2020-08-27（3.0%，S2B）、2021-09-28（6.9%，S2B）、2022-07-08（3.5%，S2B）、2023-09-03（0.87%，S2A）；NDVI 已按 SCL 去云（0/1/3/8/9/10 置 -9999），但残余薄云、物候与传感器差异仍在。")
    md.append("- 与 `ndvi_2023_103.92.tif` 尺寸、范围完全一致（1159×1008）。")
    md.append("")
    md.append("## 2. 逐年统计")
    md.append("")
    md.append("| 年份 | 有效像元 | 有效比例 | 均值 | 中位数 | 标准差 | 最小 | 最大 |")
    md.append("|---|---|---|---|---|---|---|---|")
    for r in stats["yearly"]:
        md.append(f"| {r['year']} | {r['valid_px']:,} | {r['valid_pct']:.2f}% | {r['mean']:.4f} | {r['median']:.4f} | {r['std']:.4f} | {r['min']:.4f} | {r['max']:.4f} |")
    md.append("")
    md.append(f"五年共同有效像元 **{stats['all_valid_px']:,}**（{stats['all_valid_pct']:.2f}%）；2023 年有效 {stats['yearly'][4]['valid_px']:,}。")
    md.append("")
    md.append("## 3. 两两差值（两期共同有效口径）")
    md.append("")
    md.append("| 对比 | n 有效 | 均值差 | 中位差 | up>0.1 | down<−0.1 | \\|Δ\\|>0.1 | \\|Δ\\|>0.2 |")
    md.append("|---|---|---|---|---|---|---|---|")
    for label, key in [("2019→2023", "2019_2023"), ("2019→2022", "2019_2022"),
                       ("2022→2023", "2022_2023"), ("2020→2021", "2020_2021")]:
        v = p[key]
        md.append(f"| {label} | {v['n_valid']:,} | {v['mean_delta']:+.4f} | {v['median_delta']:+.4f} | {v['up_gt_0.1_pct']:.2f}% | {v['down_lt_neg0.1_pct']:.2f}% | {v['abs_gt_0.1_pct']:.2f}% | {v['abs_gt_0.2_pct']:.2f}% |")
    md.append(f"| 2019→2023（五年共同有效 {c['n_valid']:,}） | {c['n_valid']:,} | {c['mean_delta']:+.4f} | {c['median_delta']:+.4f} | {c['up_gt_0.1_pct']:.2f}% | {c['down_lt_neg0.1_pct']:.2f}% | — | — |")
    md.append("")
    md.append(f"2019→2023 均值由 0.3874 升至 0.4058（+0.0147，中位 +0.02）；但 2019→2022 为 −0.0455、2022→2023 为 +0.0609，年际波动明显大于首尾差，不能把首尾差直接当趋势。")
    md.append("")
    md.append("## 4. OLS 逐像元趋势（五年全有效 1,041,264 像元）")
    md.append("")
    md.append(f"斜率均值 **{s['mean']:+.5f} NDVI/年**，p5 {s['p5']:+.5f}、p95 {s['p95']:+.5f}；斜率 >0.01 占 {s['gt_0.01_pct']:.2f}%，<−0.01 占 {s['lt_neg0.01_pct']:.2f}%。"
              "**单位是 NDVI/年，不是“每年百分比”**；斜率基于 5 个年度单景点，受物候/残余云影响，只作时序探索。")
    md.append("")
    md.append("相邻年 Pearson 相关：" + "；".join(f"{k}: {v:.4f}" for k, v in ac.items()) + "。")
    md.append("")
    md.append("## 5. 中值对照")
    md.append("")
    md.append(f"`ndvi_2019_2023_median.tif`：均值 **{median['mean']:.4f}**，最小 {median['min']:.4f}，最大 {median['max']:.4f}，有效 {median['valid_px']:,}。"
              f"五年逐年均值的中位数为 {float(np.median([r['mean'] for r in stats['yearly']])):.4f}，两者接近（0.3672 vs 0.3678）但含义不同：前者先按像元取中值再平均，后者先按年平均再取中位，不必完全相等。")
    md.append("")
    md.append("## 6. WorldCover 2021 分层对齐与统计")
    md.append("")
    md.append("把 WorldCover 最近邻对齐到 NDVI 网格（1159×1008，10 m，EPSG:32648）；分层统计逐年剔除 -9999（与文案口径一致）：")
    md.append("")
    md.append("| 类别 | 总像元 | 五年共同有效 | 2019 | 2020 | 2021 | 2022 | 2023 | 22→23 | 五年斜率（全有效） |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in strata["rows"]:
        md.append(f"| {r['class']} {r['class_zh']} | {r['pixels_total']:,} | {r['pixels_all5']:,} | "
                  f"{r['mean_2019']:.4f} | {r['mean_2020']:.4f} | {r['mean_2021']:.4f} | {r['mean_2022']:.4f} | {r['mean_2023']:.4f} | "
                  f"{r['delta_2022_2023']:+.4f} | {r['slope_all5']:+.5f} |")
    md.append("")
    md.append("分层总像元合计 1,168,272。2022→2023 树木、草地、农田、建成区、裸地五类均值同步上升、水体下降；"
              "五年斜率：树木 +0.0009、草地 +0.00704、农田 −0.0069、建成区 +0.00922、裸地 −0.0213、水体 −0.00478。"
              "WorldCover 仅 2021 一期，只作分层参考，不用于验证 2019–2023 年际变化，也不是真值。")
    md.append("")
    md.append("## 7. 为什么 43.13% 的像元差值大，却不能宣布 43% 的地表变了？（约 200 字）")
    md.append("")
    md.append("五年是每年 7–9 月各取一景，日期从 07-08 到 09-28 不等，物候（返青/成熟/收割）、残余薄云与阴影、"
              "土壤湿度、传感器（2019–2022 S2B、2023 S2A）与太阳高度角都会改变 NDVI；10 m 像元在城乡交错带还是混合像元，"
              "小范围翻耕、修剪或建筑工地就能让像元 |Δ|>0.1。这里没有独立高分辨率变化样本与逐年地面调查，"
              "无法区分真实地表变化、物候波动与观测噪声，也没有变化检测的精确率/召回率/F1。"
              "因此 43.13% 只能说明“两期影像差异大”，不能当成都市 43% 地表发生变化，更不能作规划或执法依据。")
    md.append("")
    md.append("## 8. 产物与自检")
    md.append("")
    md.append("- 入口：`python 示例/第一季/1-24/run.py`；分步脚本：`python 示例/第一季/1-24/ndvi_ts.py`。")
    md.append("- 图表：`outputs/ndvi_timeseries.png`、`outputs/ndvi_change_trend.png`、`outputs/ndvi_delta_hist.png`；表格：`outputs/yearly_stats.csv`、`outputs/pairwise_change.csv`、`outputs/adjacent_corr.csv`、`outputs/strata_stats.csv`；数据：`outputs/summary.json`。")
    md.append("- 步骤 5 的 QGIS 时间管理器 / GeoLibre 时序图层属环境前提，未在本机实跑，预演见 `ops/qgis_geolibre_timeseries_preflight.md`。")
    md.append("")
    md.append("## 9. 数据、许可与边界")
    md.append("")
    md.append("- Copernicus Sentinel-2 L2A（免费开放，需署名）与 ESA WorldCover 2021 v200（CC BY 4.0）；许可原文见 `数据/许可/`。")
    md.append("- 五年为每年 7–9 月单景年度值，**不是严格变化检测**；没有独立变化样本，不能报精确率/召回率/F1；WorldCover 仅 2021 一期；未修改原始数据。")
    du.write_text(OUT / "timeseries_report.md", "\n".join(md))

    ops = """# 1-24 步骤 5 外部预演：QGIS 时间管理器 / GeoLibre 时序图层

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 统计与三张图（`outputs/ndvi_timeseries.png`、`outputs/ndvi_change_trend.png`、`outputs/ndvi_delta_hist.png`）为等价验证，不声称在 QGIS 时间管理器或 GeoLibre 中完成界面实测。

## QGIS 时间管理器预演清单

1. 加载 `数据/03_遥感影像/ndvi_2019_2023_stack.tif`（5 波段 Float32，NoData=-9999），或五个单年文件 `数据/03_遥感影像/ndvi_2019_103.92.tif` … `ndvi_2023_103.92.tif`。
2. 若用堆栈：图层属性 → 波段渲染，按 Band1–5 逐期检查；更推荐用“时间管理器”把五个单年栅格作为时间序列栅格图层（Start/End 字段设为 2019-01-01 … 2023-12-31）。
3. 设置统一色带（如 RdYlGn，范围 -0.2–0.8，NoData 透明）与相同拉伸，避免随年份自动拉伸造成视觉伪变化。
4. 按年份播放（间隔 1–1.5 秒），重点对比 2022-07-08 与 2023-09-03 的差异，并同时对照 `outputs/ndvi_timeseries.png` 的年度均值曲线。
5. 注意：单景年度 NDVI 受物候/残余云影响；时间管理器动画不是变化检测结论，讲解时需口头标注限制。

## GeoLibre 时序图层预演清单

1. 在已连接的工作台依次添加五个单年 NDVI 栅格（或 5 波段堆栈按年切换），配置统一点色带与 NoData 透明。
2. 按 2019→2023 依次切换/播放，对照 `outputs/ndvi_change_trend.png` 的差值图与 OLS 趋势图。
3. 若工作台未连接，使用本地三张图与 `outputs/summary.json` 数字替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-24/run.py`：逐年统计、三组差值、共同有效对照、OLS 趋势、中值、WorldCover 分层、三张图与报告。
- `python 示例/第一季/1-24/ndvi_ts.py`：复现文案步骤 2–4 的核心输出（约 5 秒）。
"""
    du.write_text(EP_DIR / "ops" / "qgis_geolibre_timeseries_preflight.md", ops)

    summary = {
        "episode": "1-24",
        "title": "变化检测与时序遥感",
        "method": "读取 2019–2023 年度 NDVI 5 波段堆栈（Float32/NoData=-9999），逐年统计、两两共同有效差值、五年共同有效首尾对比、逐像元 OLS 斜率（NDVI/年）、中值文件对照；WorldCover 最近邻对齐到 NDVI 网格做分层统计。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "matplotlib_font": font_name,
        },
        "stack_metadata": {
            "size": [st.RasterXSize, st.RasterYSize],
            "bands": st.RasterCount,
            "dtype": gdal.GetDataTypeName(band1.DataType),
            "epsg": int(epsg),
            "nodata": st_nodata,
            "origin": [round(st_gt[0], 3), round(st_gt[3], 3)],
            "pixel": [st_gt[1], st_gt[5]],
            "band_names_in_metadata": stack_band_names,
            "bands_convention": "Band1–5 = 2019–2023",
        },
        "yearly": stats["yearly"],
        "all5_valid": {"pixels": stats["all_valid_px"], "pct": stats["all_valid_pct"]},
        "pairwise": stats["pairs"],
        "common_2019_2023": c,
        "ols_slope": stats["slope_stats"],
        "adjacent_corr": ac,
        "median_raster": median,
        "strata": strata,
        "single_year_files": {str(y): single_stats[y] for y in single_stats},
        "checks_passed": checks + ["yearly_stats.csv / pairwise_change.csv / adjacent_corr.csv / strata_stats.csv 已写出",
                                    "timeseries_report.md 已写出", "三张图已生成"],
        "external_unverified": [
            "QGIS 时间管理器（环境前提，未在本机实跑）",
            "GeoLibre 时序图层（环境前提，未在本机实跑）"
        ],
        "notes": [
            "五年为每年 7–9 月单景年度 NDVI，不是严格变化检测；不能报变化检测精确率/召回率/F1。",
            "2022-07-08 与 2023-09-03 日期相差近两个月，且 2019–2022 为 S2B、2023 为 S2A，物候/传感器差异不可忽略。",
            "OLS 斜率单位是 NDVI/年，不是“每年百分比”；|Δ|>0.1 是绝对变化阈值，不等于“增加超过 0.1”。",
            "WorldCover 分层统计逐年剔除 -9999；五年共同有效像元 1,041,264（89.13%）单独列出。",
            "三年/五年中值文件统计：均值 0.3672、min -0.3821、max 0.8661；与五年均值的中位数 0.3678 接近但含义不同。",
        ],
        "generated_by": "示例/第一季/1-24/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/yearly_stats.csv", "outputs/pairwise_change.csv",
        "outputs/adjacent_corr.csv", "outputs/strata_stats.csv", "outputs/ndvi_timeseries.png",
        "outputs/ndvi_change_trend.png", "outputs/ndvi_delta_hist.png", "outputs/timeseries_report.md",
        "ops/qgis_geolibre_timeseries_preflight.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-24 完成，耗时 {time.time() - T0:.1f}s")
    p23 = stats["pairs"]["2019_2023"]
    print(f"  2019→2023 均值 +{p23['mean_delta']:.4f}；|Δ|>0.1 占 {p23['abs_gt_0.1_pct']:.2f}%；"
          f"五年共同有效 {stats['all_valid_px']:,}（{stats['all_valid_pct']:.2f}%）")
    print(f"  OLS 斜率均值 {s['mean']:+.5f}/年；WorldCover 分层总像元 {strata['wc_total']:,}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()