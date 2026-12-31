# -*- coding: utf-8 -*-
"""1-23 遥感分类：99% 精度是真的吗 —— 一键复现入口。

从仓库根目录运行：
    python 示例/第一季/1-23/run.py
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
import rf_accuracy  # noqa: E402
from rf_accuracy import CLASS_LABELS_ZH, CLASS_NAMES  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
T0 = time.time()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def main() -> None:
    du.ensure_dir(OUT)
    print("=" * 72)
    print("1-23 遥感分类：99% 精度是真的吗（WorldCover 监督分类精度审计）")
    print("=" * 72)
    import sklearn
    import matplotlib

    checks: list[str] = []

    # 步骤 1：确认环境与数据元信息
    print("[步骤 1] 确认环境与数据元信息")
    print(f"  Python {sys.version.split()[0]} | GDAL {gdal.__version__} | numpy {np.__version__} "
          f"| scikit-learn {sklearn.__version__}")
    s2_path = REPO_ROOT / "数据/03_遥感影像/s2_l2a_20230903_stack.tif"
    wc_path = REPO_ROOT / "数据/05_土地覆盖/worldcover_2021_chengdu.tif"
    s2_ds = gdal.Open(str(s2_path))
    wc_ds = gdal.Open(str(wc_path))
    wc_band = wc_ds.GetRasterBand(1)
    wc_arr = wc_band.ReadAsArray()
    wc_stats = wc_band.ComputeStatistics(False)
    s2_names = s2_ds.GetMetadata().get("BAND_NAMES", "")
    print(f"  WorldCover: {wc_ds.RasterXSize}x{wc_ds.RasterYSize} {gdal.GetDataTypeName(wc_band.DataType)} "
          f"min={wc_stats[0]:.0f} max={wc_stats[1]:.0f} NoData={wc_band.GetNoDataValue()}")
    print(f"  S2 堆栈: {s2_ds.RasterXSize}x{s2_ds.RasterYSize} {s2_ds.RasterCount} 波段 "
          f"{gdal.GetDataTypeName(s2_ds.GetRasterBand(1).DataType)} BAND_NAMES={s2_names}")
    print(f"  scikit-learn {sklearn.__version__} | matplotlib {matplotlib.__version__}")
    du.check((wk := (wc_ds.RasterXSize, wc_ds.RasterYSize)) == (1640, 1290),
             "WorldCover 1640×1290")
    du.check(wc_stats[0] == 10.0 and wc_stats[1] == 80.0 and wc_band.GetNoDataValue() == 0.0,
             "WorldCover 值域 10–80、NoData=0")
    du.check((s2_ds.RasterXSize, s2_ds.RasterYSize, s2_ds.RasterCount) == (1640, 1290, 6)
             and gdal.GetDataTypeName(s2_ds.GetRasterBand(1).DataType) == "UInt16",
             "S2 堆栈 1640×1290、6 波段 UInt16")
    du.check(s2_names == "B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22",
             "堆栈 BAND_NAMES 顺序正确")
    wc_counts = {int(c): int((wc_arr == c).sum()) for c in (10, 30, 40, 50, 60, 80)}
    wc_pct = {c: round(100.0 * n / wc_arr.size, 2) for c, n in wc_counts.items()}
    print(f"  WorldCover 像元计数: {wc_counts}；合计 {sum(wc_counts.values()):,}；占比 {wc_pct}")
    du.check(wc_counts == {10: 540796, 30: 93930, 40: 236036, 50: 1161647, 60: 74094, 80: 9097},
             "六类像元计数 1,161,647 / 540,796 / 236,036 / 93,930 / 74,094 / 9,097")
    du.check(sum(wc_counts.values()) == 2115600, "六类合计 2,115,600")
    checks += ["WorldCover 元数据与六类计数", "S2 堆栈元数据", "sklearn 环境"]

    # 步骤 2：分类与两种验证
    print("[步骤 2] 平衡抽样 + 随机 5 折 / 空间分块 5 折 / 留出法")
    r = rf_accuracy.run_analysis(REPO_ROOT)
    rf_accuracy.print_steps(r)
    du.check(r["sample_n"] == 36000
             and all(v == 6000 for v in r["sample_counts"].values()) and len(r["classes"]) == 6,
             "平衡样本 36,000（6 类 × 6,000）")
    du.check(r["random_cv"] == [0.5432, 0.5474, 0.5485, 0.5514, 0.5581]
             and abs(r["random_cv_mean"] - 0.5497) < 0.0002,
             "随机 5 折 0.5497（逐折 0.5432–0.5581）")
    du.check(r["spatial_cv"] == [0.5554, 0.528, 0.5335, 0.547, 0.4851]
             and abs(r["spatial_cv_mean"] - 0.5298) < 0.0002,
             "空间块 5 折 0.5298（逐折 0.5554–0.4851）")
    du.check(abs(r["holdout_acc"] - 0.5521) < 0.0002 and abs(r["kappa"] - 0.4626) < 0.0002,
             "留出法 0.5521 / Kappa 0.4626")
    du.check(r["cm_diagonal_sum"] == 5963 and abs(r["cm_diagonal_sum"] / r["test_n"] - 0.5521) < 0.0002,
             "混淆矩阵对角线和 5,963/10,800 = 0.5521")
    expected_f1 = {10: 0.527, 30: 0.435, 40: 0.47, 50: 0.482, 60: 0.499, 80: 0.886}
    for c, v in expected_f1.items():
        du.check(abs(r["f1"][c] - v) <= 0.001, f"{CLASS_NAMES[c]} F1 {v}（实测 {r['f1'][c]}）")
    du.check(r["train_acc"] == 1.0, "训练集准确率 1.0（过拟合对照）")
    checks += ["36,000 样本", "随机 5 折 0.5497", "空间 5 折 0.5298", "留出 0.5521/Kappa 0.4626",
               "混淆矩阵 5,963/10,800", "每类 F1 与文案一致", "训练集准确率 1.0"]

    # 步骤 3：不平衡抽样与多数类基线
    print("[步骤 3] 不平衡抽样（真实占比 30,000）与多数类基线")
    print(f"  实际占比抽样计数: {r['unbalanced_counts']}")
    print(f"  不平衡随机 5 折均值 {r['unbalanced_cv_mean']:.4f}；多数类基线 {r['dummy_cv_mean']:.4f}；"
          f"仅高 {100 * (r['unbalanced_cv_mean'] - r['dummy_cv_mean']):.1f} 个百分点")
    du.check(abs(r["unbalanced_cv_mean"] - 0.6829) < 0.0002, "不平衡抽样随机 5 折 0.6829")
    du.check(abs(r["dummy_cv_mean"] - 0.5471) < 0.0002, "多数类基线 0.5471")
    du.check(r["unbalanced_counts"][50] == max(r["unbalanced_counts"].values()), "多数类为建成区（640-...）")
    checks += ["不平衡 0.6829", "多数类基线 0.5471"]

    # 步骤 4：特征重要性与全图一致率
    print("[步骤 4] 特征重要性与全图一致率")
    print(f"  特征重要性: {r['importance']}（合计 {sum(r['importance'].values()):.3f}）")
    du.check(abs(sum(r["importance"].values()) - 1.0) < 0.005, "8 个特征重要性合计为 1.000")
    du.check(abs(r["allmap_agreement_pct"] - 49.41) < 0.05, "全图一致率 49.41%")
    print(f"  全图 mask 内一致率 {r['allmap_agreement_pct']:.2f}%")
    for c in r["classes"]:
        pc = r["per_class_allmap"][c]
        print(f"    {CLASS_NAMES[c]:<6} {CLASS_LABELS_ZH[c]:<4} 一致率 {pc['agreement_pct']:6.2f}%（{pc['pixels_mask']:,} 像元）")
    expected_agree = {80: 95.64, 60: 54.98, 10: 49.71, 50: 49.68, 40: 46.30, 30: 43.37}
    for c, v in expected_agree.items():
        du.check(abs(r["per_class_allmap"][c]["agreement_pct"] - v) < 0.02,
                 f"{CLASS_NAMES[c]} 全图一致率 {v}%")
    checks += ["特征重要性合计 1.000", "全图一致率 49.41%", "分类别一致率与文案一致"]

    # ---------------- 写出预测栅格 ----------------
    drv = gdal.GetDriverByName("GTiff")
    pds = drv.Create(
        str(OUT / "predicted_worldcover_rf.tif"), wc_ds.RasterXSize, wc_ds.RasterYSize, 1, gdal.GDT_Byte,
        options=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES"],
    )
    pds.SetGeoTransform(wc_ds.GetGeoTransform())
    pds.SetProjection(wc_ds.GetProjection())
    pb = pds.GetRasterBand(1)
    pb.WriteArray(r["pred_map"])
    pb.SetNoDataValue(0)
    pb.SetDescription("RandomForest prediction (mask: WorldCover!=0 & B04/B08>0)")
    pds.FlushCache()
    pds = None
    pds = gdal.Open(str(OUT / "predicted_worldcover_rf.tif"))
    du.check(int((pds.GetRasterBand(1).ReadAsArray() != 0).sum()) == 2115600,
             "预测栅格 mask 内有效像元 2,115,600")
    print("  已写出 outputs/predicted_worldcover_rf.tif（1640×1290 Byte，NoData=0）")

    # ---------------- CSV ----------------
    du.write_csv(OUT / "cv_folds.csv", [
        {"scheme": "random_5fold", "fold": i + 1, "accuracy": v} for i, v in enumerate(r["random_cv"])
    ] + [
        {"scheme": "spatial_block_5fold", "fold": i + 1, "accuracy": v} for i, v in enumerate(r["spatial_cv"])
    ] + [
        {"scheme": "unbalanced_random_5fold", "fold": i + 1, "accuracy": v} for i, v in enumerate(r["unbalanced_cv"])
    ] + [
        {"scheme": "dummy_most_frequent_random_5fold", "fold": i + 1, "accuracy": v}
        for i, v in enumerate([r["dummy_cv_mean"]] * 5)
    ])
    cm = r["confusion_matrix"]
    headers = ["true_class"] + [f"pred_{c}_{CLASS_NAMES[c]}" for c in r["classes"]]
    cm_rows = []
    for i, c in enumerate(r["classes"]):
        row = {"true_class": f"{c}_{CLASS_NAMES[c]}"}
        for j, pc in enumerate(r["classes"]):
            row[f"pred_{pc}_{CLASS_NAMES[pc]}"] = cm[i][j]
        cm_rows.append(row)
    du.write_csv(OUT / "confusion_matrix.csv", cm_rows, fieldnames=headers)
    du.write_csv(OUT / "class_metrics.csv", [
        {
            "code": c,
            "class": CLASS_NAMES[c],
            "class_zh": CLASS_LABELS_ZH[c],
            "holdout_precision": round(r["precision"][c], 4),
            "holdout_recall": round(r["recall"][c], 4),
            "holdout_f1": r["f1"][c],
            "allmap_pixels_mask": r["per_class_allmap"][c]["pixels_mask"],
            "allmap_agreement_pct": r["per_class_allmap"][c]["agreement_pct"],
        }
        for c in r["classes"]
    ])
    du.write_json(OUT / "accuracy_metrics.json", {
        "sklearn_version": sklearn.__version__,
        "random_state": 42,
        "sample": {"n": r["sample_n"], "per_class": r["sample_counts"], "classes": r["classes"]},
        "features": r["feature_names"],
        "model": "RandomForestClassifier(n_estimators=120, random_state=42, n_jobs=-1)",
        "random_cv": {"folds": r["random_cv"], "mean": r["random_cv_mean"]},
        "spatial_cv": {"folds": r["spatial_cv"], "mean": r["spatial_cv_mean"],
                       "block_grid": "rows//129 * 1000 + cols//164", "n_blocks": r["n_blocks"]},
        "holdout": {"accuracy": r["holdout_acc"], "kappa": r["kappa"], "n_test": r["test_n"],
                    "confusion_matrix": cm, "class_order": r["classes"],
                    "diagonal_sum": r["cm_diagonal_sum"],
                    "f1": r["f1"], "precision": r["precision"], "recall": r["recall"]},
        "train_accuracy": r["train_acc"],
        "unbalanced": {"n": 30000, "seed": 7, "class_counts": r["unbalanced_counts"],
                       "random_cv_folds": r["unbalanced_cv"], "random_cv_mean": r["unbalanced_cv_mean"],
                       "dummy_most_frequent_mean": r["dummy_cv_mean"]},
        "feature_importance": r["importance_full"],
        "allmap": {"agreement_pct": r["allmap_agreement_pct"], "per_class": r["per_class_allmap"]},
        "worldcover_counts": wc_counts,
        "worldcover_pct": wc_pct,
    })

    # ---------------- 图 1：混淆矩阵 ----------------
    plt, font_name = du.setup_matplotlib()
    labels = [f"{CLASS_NAMES[c]}\n{CLASS_LABELS_ZH[c]}" for c in r["classes"]]
    cm_arr = np.array(cm, dtype=float)
    cm_norm = cm_arr / cm_arr.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(8.6, 6.8), constrained_layout=True)
    im = ax.imshow(cm_norm, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel("模型预测类别（RandomForest）", fontsize=10)
    ax.set_ylabel("参考标签（ESA WorldCover 2021）", fontsize=10)
    for i in range(len(labels)):
        for j in range(len(labels)):
            cnt = int(cm_arr[i, j])
            pct = 100.0 * cm_norm[i, j]
            color = "white" if cm_norm[i, j] > 0.55 else "black"
            ax.text(j, i, f"{cnt}\n({pct:.1f}%)", ha="center", va="center", fontsize=8.2, color=color)
    ax.set_title("WorldCover 监督分类混淆矩阵（留出法 70/30，n=10,800）\n"
                 f"总体精度 {r['holdout_acc']:.4f}｜Kappa {r['kappa']:.4f}｜对角线和 {r['cm_diagonal_sum']}/10,800", fontsize=11.5)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    cbar.set_label("行归一化比例（召回口径）", fontsize=9)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A（2023-09-03）特征 + ESA WorldCover 2021 v200（CC BY 4.0）参考标签｜"
        "格内为样本数（行归一化比例）；WorldCover 为 2021 自动分类参考、非地面真值，且与影像相差两年。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "confusion_matrix.png", dpi=150)
    checks.append("confusion_matrix.png 已生成")

    # ---------------- 图 2：特征重要性 ----------------
    order = sorted(r["importance_full"].items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(7.6, 4.4), constrained_layout=True)
    vals = [v for _, v in order]
    names = [k for k, _ in order]
    bars = ax.barh(names, vals, color="#60a5fa", edgecolor="#1e3a8a", linewidth=0.6)
    for bar, v in zip(bars, vals):
        ax.text(v + 0.003, bar.get_y() + bar.get_height() / 2, f"{v:.3f}", va="center", fontsize=9)
    ax.set_xlim(0, max(vals) * 1.22)
    ax.set_xlabel("不纯度下降重要性（均值）", fontsize=10)
    ax.set_ylabel("特征", fontsize=10)
    ax.set_title("随机森林特征重要性（8 维特征，合计 1.000）", fontsize=12)
    ax.grid(axis="x", alpha=0.25)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A 6 波段（DN/10000）+ 派生 NDVI、NDBI｜"
        "重要性仅解释“本模型本组特征内的贡献排序”，不是因果，也不保证换数据后排序不变。",
        y=-0.06,
    )
    du.save_fig(fig, OUT / "feature_importance.png", dpi=150)
    checks.append("feature_importance.png 已生成")

    # ---------------- 图 3：参考 vs 预测 与 一致率 ----------------
    wc_show = wc_arr[::2, ::2]
    pred_show = r["pred_map"][::2, ::2]
    palette = {0: "#f1f5f9", 10: "#166534", 30: "#86efac", 40: "#facc15",
               50: "#dc2626", 60: "#a8a29e", 80: "#2563eb"}
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    codes = [10, 30, 40, 50, 60, 80]
    import matplotlib.colors as mcolors
    cmap = mcolors.ListedColormap([palette[0]] + [palette[c] for c in codes])
    norm = mcolors.BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5], cmap.N)
    map10 = np.zeros_like(wc_show, dtype=np.uint8)
    map20 = np.zeros_like(pred_show, dtype=np.uint8)
    for idx, c in enumerate(codes, start=1):
        map10[wc_show == c] = idx
        map20[pred_show == c] = idx
    gt = wc_ds.GetGeoTransform()
    extent = (gt[0], gt[0] + gt[1] * wc_ds.RasterXSize,
              gt[3] + gt[5] * wc_ds.RasterYSize, gt[3])
    fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.2), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1, 1, 0.95]})
    axes[0].imshow(map10, extent=extent, origin="upper", cmap=cmap, norm=norm, interpolation="nearest")
    axes[0].set_title("参考标签：ESA WorldCover 2021", fontsize=12)
    axes[1].imshow(map20, extent=extent, origin="upper", cmap=cmap, norm=norm, interpolation="nearest")
    axes[1].set_title(f"随机森林预测（全图一致率 {r['allmap_agreement_pct']:.2f}%）", fontsize=12)
    handles = [Patch(facecolor=palette[c], edgecolor="#475569", label=f"{CLASS_NAMES[c]} {CLASS_LABELS_ZH[c]}") for c in codes]
    axes[0].legend(handles=handles, loc="lower left", fontsize=7.5, framealpha=0.92, ncol=2)
    for c0, c1 in [(10, 49.71), (30, 43.37), (40, 46.30), (50, 49.68), (60, 54.98), (80, 95.64)]:
        axes[2].barh([f"{CLASS_NAMES[c0]} {CLASS_LABELS_ZH[c0]}"], [c1], color=palette[c0], edgecolor="#334155")
        axes[2].text(c1 + 1.2, [f"{CLASS_NAMES[c0]} {CLASS_LABELS_ZH[c0]}"][0], f"{c1:.2f}%", va="center", fontsize=8.5)
    axes[2].set_xlim(0, 112)
    axes[2].set_xlabel("全图一致率（%）", fontsize=9)
    axes[2].set_title("分类别全图一致率", fontsize=12)
    axes[2].grid(axis="x", alpha=0.25)
    axes[2].invert_yaxis()
    for ax in axes[:2]:
        ax.set_xlabel("东坐标 Easting（m，EPSG:32648）", fontsize=9)
        ax.set_ylabel("北坐标 Northing（m）", fontsize=9)
        ax.tick_params(labelsize=8)
    fig.suptitle("成都 WorldCover 监督分类：参考标签 vs 随机森林预测（8 维特征，2023-09-03 影像）", fontsize=13.5)
    du.add_figure_note(
        fig,
        "数据：Copernicus Sentinel-2 L2A（2023-09-03）+ ESA WorldCover 2021 v200（CC BY 4.0，参考标签非真值）｜"
        "图面为 2× 降采样显示，统计在 WorldCover≠0 且 B04/B08>0 的 2,115,600 个 mask 像元内计算；模型仅用于教学精度审计。",
        y=-0.02,
    )
    du.save_fig(fig, OUT / "classification_preview.png", dpi=140)
    checks.append("classification_preview.png 已生成")

    # ---------------- 精度报告 ----------------
    md = []
    md.append("# 1-23 成都 WorldCover 监督分类精度报告")
    md.append("")
    md.append(f"> 由 `示例/第一季/1-23/run.py` 基于真实课程数据自动生成；本机实测环境：Python {sys.version.split()[0]}、"
              f"GDAL {gdal.__version__}、scikit-learn {sklearn.__version__}、NumPy {np.__version__}。")
    md.append("")
    md.append("## 1. 数据与口径")
    md.append("")
    md.append("- 特征：Sentinel-2 L2A 堆栈 6 波段（DN/10000 转为反射率）+ NDVI=(B08−B04)/(B08+B04) + NDBI=(B11−B08)/(B11+B08)，共 8 维；2023-09-03 单景。")
    md.append("- 参考标签：ESA WorldCover 2021 v200 成都 AOI（1640×1290，10 m，Byte，NoData=0，类别 10/30/40/50/60/80）；**2021 年自动分类参考，不是地面真值，且与影像相差两年**。")
    md.append("- 样本：6 类各 6,000，共 36,000（`np.random.default_rng(42)`）；模型：`RandomForestClassifier(n_estimators=120, random_state=42, n_jobs=-1)`。")
    md.append("- 划分：随机 5 折 `StratifiedKFold(5, shuffle=True, random_state=42)`；空间块 5 折 `GroupKFold(5)`，块编号 `(rows//129)*1000 + (cols//164)`；留出法 70/30（stratify，seed 42，测试 10,800）。")
    md.append("")
    md.append("## 2. 精度结果（平衡样本 36,000）")
    md.append("")
    md.append("| 方案 | 逐折 / 结果 | 均值 |")
    md.append("|---|---|---|")
    md.append(f"| 随机 5 折 | {', '.join(f'{v:.4f}' for v in r['random_cv'])} | **{r['random_cv_mean']:.4f}** |")
    md.append(f"| 空间块 5 折 | {', '.join(f'{v:.4f}' for v in r['spatial_cv'])} | **{r['spatial_cv_mean']:.4f}** |")
    md.append(f"| 随机留出 30% | OA {r['holdout_acc']:.4f}，Kappa {r['kappa']:.4f}（{r['cm_diagonal_sum']}/10,800） | — |")
    md.append(f"| 训练集（rf2） | 准确率 {r['train_acc']:.1f}（严重过拟合对照） | — |")
    md.append("")
    md.append("随机 CV 与空间 CV 均值仅差 "
              f"{r['random_cv_mean'] - r['spatial_cv_mean']:.4f}；本景空间自相关造成的乐观偏差有限，但两者都远低于 99%。")
    md.append("")
    md.append("### 混淆矩阵（留出法，行=WorldCover 参考，列=RF 预测）")
    md.append("")
    md.append("| 参考 \\ 预测 | " + " | ".join(CLASS_NAMES[c] for c in r["classes"]) + " |")
    md.append("|---|" + "---|" * len(r["classes"]))
    for i, c in enumerate(r["classes"]):
        md.append(f"| **{CLASS_NAMES[c]}** | " + " | ".join(str(v) for v in cm[i]) + " |")
    md.append("")
    md.append("### 每类 F1")
    md.append("")
    md.append("| 类别 | 精确率 | 召回率 | F1 |")
    md.append("|---|---|---|---|")
    for c in r["classes"]:
        md.append(f"| {CLASS_NAMES[c]}（{CLASS_LABELS_ZH[c]}） | {r['precision'][c]:.4f} | {r['recall'][c]:.4f} | {r['f1'][c]:.3f} |")
    md.append("")
    md.append("## 3. 不平衡抽样与多数类基线")
    md.append("")
    md.append(f"按真实类别占比从 mask 内随机抽 30,000 像元（`default_rng(7)`，各类计数 {r['unbalanced_counts']}）："
              f"随机 5 折 RF 均值 **{r['unbalanced_cv_mean']:.4f}**，多数类基线 `DummyClassifier(strategy='most_frequent')` 为 **{r['dummy_cv_mean']:.4f}**，"
              f"模型只高 {100 * (r['unbalanced_cv_mean'] - r['dummy_cv_mean']):.1f} 个百分点。")
    md.append("")
    md.append(f"WorldCover 本景中建成区占 {wc_pct[50]:.2f}%（1,161,647 像元），建成区 + 树木合计占 {wc_pct[50] + wc_pct[10]:.2f}%。"
              "**0.6829 与平衡样本的 0.5497 不能直接比较**——前者被多数类先验抬高；平衡抽样是为了让小类误差不被多数类淹没，两者回答的问题不同。")
    md.append("")
    md.append("## 4. 特征重要性与全图一致率")
    md.append("")
    md.append("特征重要性（8 项合计 1.000）：" + "；".join(f"{k} {v:.3f}" for k, v in sorted(r["importance"].items(), key=lambda kv: -kv[1])) + "。")
    md.append("")
    md.append(f"用留出法训练的 rf2 对全图 mask 内 {int(r['wc'].size):,} 个像元预测，与 WorldCover 比较，**全图一致率 {r['allmap_agreement_pct']:.2f}%**；分类别：")
    md.append("")
    md.append("| 类别 | mask 像元数 | 全图一致率 |")
    md.append("|---|---|---|")
    for c in (80, 60, 10, 50, 40, 30):
        pc = r["per_class_allmap"][c]
        md.append(f"| {CLASS_NAMES[c]} {CLASS_LABELS_ZH[c]} | {pc['pixels_mask']:,} | {pc['agreement_pct']:.2f}% |")
    md.append("")
    md.append("## 5. 为什么是约 55% 而不是 99%？（约 200 字）")
    md.append("")
    md.append("WorldCover 是 2021 年自动分类参考标签，不是地面真值，且与本景 2023-09-03 影像相差两年，部分变化会被记成“错分”；"
              "10 m 像元在城乡交错带是混合像元，8 维光谱/指数特征无法表达纹理、形状与物候；随机森林在 36,000 样本上仅用 8 个特征、120 棵树，"
              "草地/农田、建成区/裸地光谱高度重叠，F1 仅 0.43–0.53；不平衡口径下 0.6829 也只是多数类基线 0.5471 之上 13.6 个百分点。"
              "真正可信的精度来自随机/空间双验证、Kappa、每类 F1 与独立高精度样本，而不是“训练集 100%”或单一 OA 数字。")
    md.append("")
    md.append("### 对“99% 精度”的反驳")
    md.append("")
    md.append("- 本示例训练集准确率 1.0，但留出法降到 0.5521、空间块 CV 0.5298、全图一致率 49.41%：把训练集精度当泛化精度会制造“99% 假象”。")
    md.append("- 不平衡抽样时多数类基线 0.5471，任何只报 OA 不报基线的结果都可能被先验分布抬高。")
    md.append("- WorldCover 是 2021 自动产品而非真值，且本景影像为 2023 年；用参考产品做标签、同一景做评估，必须公开标签年份、样本设计、分块方式与每类指标。")
    md.append("")
    md.append("## 6. 产物与自检")
    md.append("")
    md.append("- 入口：`python 示例/第一季/1-23/run.py`；分步脚本：`python 示例/第一季/1-23/rf_accuracy.py`。")
    md.append("- 产物：`outputs/accuracy_metrics.json`、`outputs/cv_folds.csv`、`outputs/confusion_matrix.csv`、`outputs/class_metrics.csv`、"
              "`outputs/confusion_matrix.png`、`outputs/feature_importance.png`、`outputs/classification_preview.png`、`outputs/predicted_worldcover_rf.tif`。")
    md.append("- 步骤 5 的 QGIS / GeoLibre 分类结果展示属环境前提，未在本机实跑，预演清单见 `ops/qgis_geolibre_classification_preflight.md`。")
    md.append("")
    md.append("## 7. 数据、许可与边界")
    md.append("")
    md.append("- Copernicus Sentinel-2 L2A（免费开放，需署名）与 ESA WorldCover 2021 v200（CC BY 4.0）；许可原文见 `数据/许可/`。")
    md.append("- 分类器仅用于教学与精度审计，输出精度不代表生产可用精度；WorldCover 为参考分类非真值；未修改原始数据。")
    du.write_text(OUT / "accuracy_report.md", "\n".join(md))

    ops = """# 1-23 步骤 5 外部预演：QGIS / GeoLibre 分类结果展示

> 状态：**环境前提，未在本机实跑**。本机以 Python/sklearn 命令行流程与 `outputs/classification_preview.png`、`outputs/predicted_worldcover_rf.tif` 为等价验证，不声称在 QGIS 插件或 GeoLibre 界面完成实测。

## QGIS 预演清单

1. 加载 `outputs/predicted_worldcover_rf.tif` 与 `数据/05_土地覆盖/worldcover_2021_chengdu.tif`。
2. 参考标签：按类别 10/30/40/50/60/80 唯一值渲染（树木深绿、草地浅绿、农田黄、建成区红、裸地灰、水体蓝），NoData 透明。
3. 预测栅格使用相同类别配色与 NoData=0 透明，便于逐像元对比。
4. 叠加两图层（上：预测，下：WorldCover；或使用栅格计算器差分），标出建成区/裸地、草地/农田混淆集中区与类别交界混合像元带。
5. 对照 `outputs/classification_preview.png` 与 `outputs/accuracy_report.md` 的混淆矩阵核对错分方向。
6. 注意：`predicted_worldcover_rf.tif` 只在 WorldCover≠0 且 B04/B08>0 的 mask 内有效，其余为 0；不要把 0 当一类。

## GeoLibre 预演清单

1. 在已连接的工作台分别添加参考与预测栅格，配置相同的唯一值分类色带。
2. 用卷帘/透明度对比，或将预测图层置于上方并设置 NoData=0 透明。
3. 若工作台未连接：使用本地 `outputs/classification_preview.png` 与混淆矩阵截图替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-23/run.py`：环境与数据核对、RF 训练与双 CV、不平衡抽样、全图预测与一致率、三张图与报告。
- `python 示例/第一季/1-23/rf_accuracy.py`：复现文案步骤 2 的核心输出（约 15–20 秒）。
"""
    du.write_text(EP_DIR / "ops" / "qgis_geolibre_classification_preflight.md", ops)

    summary = {
        "episode": "1-23",
        "title": "遥感分类：99% 精度是真的吗",
        "method": "读取 Sentinel-2 L2A 6 波段堆栈与 WorldCover 2021 参考标签，构造 8 维特征；平衡抽样 6×6,000；随机 5 折 StratifiedKFold、空间块 5 折 GroupKFold（129×164 像元块）、70/30 留出法；对比不平衡 30,000 抽样与多数类基线；全图预测一致率。",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "sklearn": sklearn.__version__,
            "matplotlib": matplotlib.__version__,
            "matplotlib_font": font_name,
        },
        "worldcover": {"counts": wc_counts, "pct": wc_pct, "sum": int(sum(wc_counts.values()))},
        "sample": {"n": r["sample_n"], "counts": r["sample_counts"], "classes": r["classes"], "seed": 42},
        "random_cv": {"folds": r["random_cv"], "mean": r["random_cv_mean"]},
        "spatial_cv": {"folds": r["spatial_cv"], "mean": r["spatial_cv_mean"], "block_grid": r["block_grid"]},
        "holdout": {"accuracy": r["holdout_acc"], "kappa": r["kappa"], "n_test": r["test_n"],
                    "diagonal_sum": r["cm_diagonal_sum"], "confusion_matrix": r["confusion_matrix"]},
        "train_accuracy": r["train_acc"],
        "class_f1": r["f1"],
        "feature_importance": r["importance"],
        "feature_importance_sum": round(sum(r["importance"].values()), 3),
        "unbalanced": {"n": 30000, "seed": 7, "class_counts": r["unbalanced_counts"],
                       "random_cv_folds": r["unbalanced_cv"], "random_cv_mean": r["unbalanced_cv_mean"],
                       "dummy_mean": r["dummy_cv_mean"]},
        "allmap": {"agreement_pct": r["allmap_agreement_pct"], "per_class": r["per_class_allmap"]},
        "checks_passed": checks + ["accuracy_metrics.json / cv_folds.csv / confusion_matrix.csv / class_metrics.csv 已写出",
                                    "accuracy_report.md 已写出", "predicted_worldcover_rf.tif 已写出", "三张图已生成"],
        "external_unverified": [
            "QGIS 分类结果展示（环境前提，未在本机实跑）",
            "GeoLibre 分类结果展示（环境前提，未在本机实跑）"
        ],
        "notes": [
            "WorldCover 2021 是参考标签而非地面真值，且与 2023-09-03 影像相差两年。",
            "训练集准确率 1.0 是过拟合对照，不能作为泛化精度。",
            "不平衡抽样 0.6829 与平衡样本 0.5497 先验不同，不可直接比较。",
            "预测栅格仅在 WorldCover≠0 且 B04/B08>0 的 mask 内有效，其余为 0。",
            "本机实测全图 mask 像元数：2,115,600（WorldCover 全部非 0，与总像元一致）。",
        ],
        "generated_by": "示例/第一季/1-23/run.py",
    }
    du.write_json(OUT / "summary.json", summary)

    for relp in [
        "outputs/summary.json", "outputs/accuracy_metrics.json", "outputs/cv_folds.csv",
        "outputs/confusion_matrix.csv", "outputs/class_metrics.csv", "outputs/confusion_matrix.png",
        "outputs/feature_importance.png", "outputs/classification_preview.png",
        "outputs/predicted_worldcover_rf.tif", "outputs/accuracy_report.md",
        "ops/qgis_geolibre_classification_preflight.md",
    ]:
        p = EP_DIR / relp
        du.check(p.is_file() and p.stat().st_size > 0, f"产物存在且非空：{relp}")

    print("-" * 72)
    print(f"[DONE] 1-23 完成，耗时 {time.time() - T0:.1f}s")
    print(f"  随机 5 折 {r['random_cv_mean']:.4f}；空间块 5 折 {r['spatial_cv_mean']:.4f}；"
          f"留出 {r['holdout_acc']:.4f}/Kappa {r['kappa']:.4f}")
    print(f"  不平衡 {r['unbalanced_cv_mean']:.4f} vs 多数类基线 {r['dummy_cv_mean']:.4f}；全图一致率 {r['allmap_agreement_pct']:.2f}%")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()