# -*- coding: utf-8 -*-
"""1-23 步骤 1–4：WorldCover 监督分类精度审计（随机森林、随机 CV 与空间块 CV）。

用法（仓库根目录）：
    python 示例/第一季/1-23/rf_accuracy.py

本脚本严格按文案口径：
- 特征 8 维：B02/B03/B04/B08/B11/B12（DN/10000）+ NDVI + NDBI；
- 平衡抽样：6 类 × 6,000 = 36,000（rng seed 42）；
- 随机 5 折 StratifiedKFold(shuffle, seed 42)；
- 空间块 5 折 GroupKFold，块大小 129 行 × 164 列（10 m 像元约 1.29 km × 1.64 km，文案口径 129/164）；
- 留出法 70/30 stratified seed 42，输出 OA/Kappa/混淆矩阵/F1；
- 不平衡抽样 30,000（rng seed 7）、多数类基线 DummyClassifier；
- 全图一致率只在 WorldCover≠0 且 B04/B08>0 的 mask 内统计。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from osgeo import gdal
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_score, train_test_split

gdal.UseExceptions()

FEATURE_NAMES = ["B02", "B03", "B04", "B08", "B11", "B12", "NDVI", "NDBI"]
CLASS_NAMES = {10: "Tree", 30: "Grass", 40: "Crop", 50: "Built", 60: "Bare", 80: "Water"}
CLASS_LABELS_ZH = {10: "树木", 30: "草地", 40: "农田", 50: "建成区", 60: "裸地", 80: "水体"}


def find_repo_root(start: str | Path | None = None) -> Path:
    p = Path(start or __file__).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise RuntimeError("未找到同时包含 数据/ 与 视频文案/ 的仓库根目录")


def load_features(repo_root: str | Path | None = None) -> dict:
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    base = root / "数据" / "03_遥感影像"
    s2 = gdal.Open(str(base / "s2_l2a_20230903_stack.tif"))
    wc_ds = gdal.Open(str(root / "数据" / "05_土地覆盖" / "worldcover_2021_chengdu.tif"))
    if s2 is None or wc_ds is None:
        raise FileNotFoundError(base)
    wc = wc_ds.GetRasterBand(1).ReadAsArray()
    feats = [s2.GetRasterBand(i).ReadAsArray().astype("float32") / 10000.0 for i in range(1, 7)]
    b4, b8, b11 = feats[2], feats[3], feats[4]
    ndvi = np.where((b4 > 0) & (b8 > 0), (b8 - b4) / (b8 + b4), -9999).astype("float32")
    ndbi = np.where((b8 > 0) & (b11 > 0), (b11 - b8) / (b11 + b8), -9999).astype("float32")
    x_all = np.stack(feats + [ndvi, ndbi], axis=-1)
    mask = (wc != 0) & (b4 > 0) & (b8 > 0)
    flat_idx = np.flatnonzero(mask.ravel())
    y_flat = wc.ravel()
    classes = sorted(np.unique(y_flat[mask.ravel()]).tolist())
    wc_counts = {int(c): int((wc == c).sum()) for c in classes}
    return {
        "root": root,
        "s2_ds": s2,
        "wc_ds": wc_ds,
        "wc": wc,
        "x_all": x_all,
        "mask": mask,
        "flat_idx": flat_idx,
        "y_flat": y_flat,
        "classes": classes,
        "wc_counts": wc_counts,
    }


def run_analysis(repo_root: str | Path | None = None) -> dict:
    data = load_features(repo_root)
    root = data["root"]
    x_all = data["x_all"]
    y_flat = data["y_flat"]
    flat_idx = data["flat_idx"]
    classes = data["classes"]
    mask = data["mask"]
    wc = data["wc"]
    h, w = wc.shape

    # ---- 步骤 2：平衡抽样 6 × 6,000 ----
    rng = np.random.default_rng(42)
    sel = np.concatenate([
        rng.choice(flat_idx[y_flat[flat_idx] == c], min(6000, int((y_flat[flat_idx] == c).sum())), replace=False)
        for c in classes
    ])
    rng.shuffle(sel)
    x = x_all.reshape(-1, len(FEATURE_NAMES))[sel]
    y = y_flat[sel]
    rows, cols = np.unravel_index(sel, wc.shape)
    sample_counts = {int(k): int(v) for k, v in zip(*np.unique(y, return_counts=True))}

    rf_params = dict(n_estimators=120, random_state=42, n_jobs=-1)
    random_cv = cross_val_score(
        RandomForestClassifier(**rf_params), x, y,
        cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="accuracy",
    )
    blocks = (rows // 129) * 1000 + (cols // 164)
    spatial_cv = cross_val_score(
        RandomForestClassifier(**rf_params), x, y,
        cv=GroupKFold(5), groups=blocks, scoring="accuracy",
    )
    x_tr, x_te, y_tr, y_te = train_test_split(x, y, test_size=0.3, random_state=42, stratify=y)
    rf2 = RandomForestClassifier(**rf_params).fit(x_tr, y_tr)
    pred_te = rf2.predict(x_te)
    holdout_acc = float(accuracy_score(y_te, pred_te))
    kappa = float(cohen_kappa_score(y_te, pred_te))
    cm = confusion_matrix(y_te, pred_te, labels=classes)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        f1 = f1_score(y_te, pred_te, average=None, labels=classes)
    precision, recall, _, _ = precision_recall_fscore_support(y_te, pred_te, labels=classes, zero_division=0)
    importances = rf2.feature_importances_
    train_acc = float(accuracy_score(y_tr, rf2.predict(x_tr)))
    n_blocks = int(len(np.unique(blocks)))

    # ---- 步骤 3：不平衡抽样 30,000 & 多数类基线 ----
    rng7 = np.random.default_rng(7)
    sel2 = rng7.choice(flat_idx, 30000, replace=False)
    x2 = x_all.reshape(-1, len(FEATURE_NAMES))[sel2]
    y2 = y_flat[sel2]
    skf = StratifiedKFold(5, shuffle=True, random_state=42)
    unbalanced_cv = cross_val_score(RandomForestClassifier(**rf_params), x2, y2, cv=skf, scoring="accuracy")
    dummy_cv = cross_val_score(DummyClassifier(strategy="most_frequent"), x2, y2, cv=skf, scoring="accuracy")
    unbalanced_counts = {int(k): int(v) for k, v in zip(*np.unique(y2, return_counts=True))}

    # ---- 步骤 4：全图预测与一致率 ----
    pred_valid = rf2.predict(x_all.reshape(-1, len(FEATURE_NAMES))[flat_idx])
    truth_valid = y_flat[flat_idx]
    allmap_agree = float((pred_valid == truth_valid).mean())
    per_class_allmap = {
        int(c): {
            "name": CLASS_NAMES[c],
            "pixels_mask": int((truth_valid == c).sum()),
            "agreement_pct": round(100.0 * float((pred_valid[truth_valid == c] == c).mean()), 2),
        }
        for c in classes
    }
    pred_map = np.zeros(wc.shape, dtype=np.uint8)
    pred_flat = np.zeros(wc.size, dtype=np.uint8)
    pred_flat[flat_idx] = pred_valid.astype(np.uint8)
    pred_map = pred_flat.reshape(wc.shape)

    return {
        "root": root,
        "s2_ds": data["s2_ds"],
        "wc": wc,
        "wc_counts": data["wc_counts"],
        "classes": classes,
        "sample_counts": sample_counts,
        "sample_n": int(len(y)),
        "feature_names": FEATURE_NAMES,
        "random_cv": [round(float(v), 4) for v in random_cv],
        "random_cv_mean": round(float(random_cv.mean()), 4),
        "spatial_cv": [round(float(v), 4) for v in spatial_cv],
        "spatial_cv_mean": round(float(spatial_cv.mean()), 4),
        "n_blocks": n_blocks,
        "block_grid": "rows//129, cols//164",
        "holdout_acc": round(holdout_acc, 4),
        "kappa": round(kappa, 4),
        "train_acc": round(train_acc, 4),
        "confusion_matrix": cm.tolist(),
        "f1": {int(c): round(float(v), 3) for c, v in zip(classes, f1)},
        "precision": {int(c): round(float(v), 4) for c, v in zip(classes, precision)},
        "recall": {int(c): round(float(v), 4) for c, v in zip(classes, recall)},
        "importance": {n: round(float(v), 3) for n, v in zip(FEATURE_NAMES, importances)},
        "importance_full": {n: float(v) for n, v in zip(FEATURE_NAMES, importances)},
        "unbalanced_counts": unbalanced_counts,
        "unbalanced_cv": [round(float(v), 4) for v in unbalanced_cv],
        "unbalanced_cv_mean": round(float(unbalanced_cv.mean()), 4),
        "dummy_cv_mean": round(float(dummy_cv.mean()), 4),
        "allmap_agreement_pct": round(100.0 * allmap_agree, 2),
        "per_class_allmap": per_class_allmap,
        "pred_map": pred_map,
        "n_holdout": int(len(y_te)),
        "cm_diagonal_sum": int(np.trace(cm)),
        "test_n": int(len(y_te)),
    }


def print_steps(r: dict) -> None:
    print(f"sample {r['sample_n']} {r['sample_counts']}")
    print("random5", r["random_cv"], "mean", f"{r['random_cv_mean']:.4f}")
    print("spatial5", r["spatial_cv"], "mean", f"{r['spatial_cv_mean']:.4f}")
    print("holdout acc", f"{r['holdout_acc']:.4f}", "kappa", f"{r['kappa']:.4f}")
    for row in r["confusion_matrix"]:
        print(" ", row)
    print("F1", r["f1"])
    print("importance", r["importance"])
    print("unbalanced random5 mean", f"{r['unbalanced_cv_mean']:.4f}", "dummy", f"{r['dummy_cv_mean']:.4f}")
    print("allmap agreement", f"{r['allmap_agreement_pct']:.2f}%")


def main() -> None:
    r = run_analysis()
    print_steps(r)


if __name__ == "__main__":
    main()