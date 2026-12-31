# -*- coding: utf-8 -*-
"""2-11 机器学习与空间交叉验证：99% 的精度，可能只是“自己考自己”。

从仓库根运行：python 示例/第二季/2-11/run.py
真实数据：s2_l2a_20230903_stack.tif（6 波段）、worldcover_2021_chengdu.tif、s2_S2A_20230903_SCL.tif。
输出 kNN 基线、随机森林主模型在随机 5 折与 1 km 空间块 5 折下的指标、混淆矩阵、块尺度/缓冲带敏感性与图。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (HERE, *HERE.parents) if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

from osgeo import gdal
from scipy.spatial import cKDTree, distance
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, classification_report, f1_score, recall_score, precision_score, jaccard_score
import sklearn

gdal.UseExceptions()
SEED = 20261227
OUT = HERE / 'outputs'
CLASSES = [10, 30, 40, 50, 60, 80]
CLASS_CN = {10: '树木', 30: '草地', 40: '农田', 50: '建成区', 60: '裸地', 80: '水体'}


def metrics_full(y_true, y_pred, labels=CLASSES):
    y_true = np.asarray(y_true); y_pred = np.asarray(y_pred)
    acc = float((y_true == y_pred).mean())
    rec = recall_score(y_true, y_pred, labels=labels, average='macro', zero_division=0)
    prec = precision_score(y_true, y_pred, labels=labels, average='macro', zero_division=0)
    f1 = f1_score(y_true, y_pred, labels=labels, average='macro', zero_division=0)
    iou = jaccard_score(y_true, y_pred, labels=labels, average='macro', zero_division=0)
    return {'OA': round(acc, 4), 'macro_recall': round(float(rec), 4), 'macro_precision': round(float(prec), 4),
            'macro_F1': round(float(f1), 4), 'macro_IoU': round(float(iou), 4)}


def per_class(y_true, y_pred, labels=CLASSES):
    rows = []
    for l in labels:
        tp = int(((y_true == l) & (y_pred == l)).sum())
        fp = int(((y_true != l) & (y_pred == l)).sum())
        fn = int(((y_true == l) & (y_pred != l)).sum())
        rec = tp / (tp + fn) if tp + fn else 0.0
        pre = tp / (tp + fp) if tp + fp else 0.0
        f1 = 2 * pre * rec / (pre + rec) if pre + rec else 0.0
        iou = tp / (tp + fp + fn) if tp + fp + fn else 0.0
        rows.append({'class': l, 'class_cn': CLASS_CN[l], 'support': int((y_true == l).sum()),
                     'recall': round(float(rec), 4), 'precision': round(float(pre), 4), 'f1': round(float(f1), 4), 'iou': round(float(iou), 4)})
    return rows


def knn_predict(Xn, ys, train_idx, test_idx, k=5):
    tree = cKDTree(Xn[train_idx])
    _, ind = tree.query(Xn[test_idx], k=k)
    votes = ys[train_idx][ind]
    return np.array([np.bincount(v, minlength=100).argmax() for v in votes], dtype='int32')


def cv_folds_random(n, seed, folds=5):
    rng = np.random.default_rng(seed)
    order = rng.permutation(n)
    return [[np.setdiff1d(np.arange(n), order[f::folds]), order[f::folds]] for f in range(folds)]


def spatial_groups(blk, seed=SEED, n_groups=5):
    rng = np.random.default_rng(seed)
    ub = np.unique(blk); rng.shuffle(ub)
    return [np.isin(blk, g) for g in np.array_split(ub, n_groups)]


def run_knn(folds, Xn, ys):
    preds = np.empty(len(ys), dtype='int32')
    for tr, te in folds:
        preds[te] = knn_predict(Xn, ys, tr, te, 5)
    return preds


def run_rf(folds, Xdata, ys, n_estimators=200, seed=42):
    preds = np.empty(len(ys), dtype='int32')
    importances = []
    for tr, te in folds:
        clf = RandomForestClassifier(n_estimators=n_estimators, random_state=seed, n_jobs=-1)
        clf.fit(Xdata[tr], ys[tr])
        preds[te] = clf.predict(Xdata[te])
        importances.append(clf.feature_importances_)
    return preds, np.mean(importances, axis=0)


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    s2_path = du.data_path('03_遥感影像', 's2_l2a_20230903_stack.tif')
    s2_ds = gdal.Open(str(s2_path))
    md = s2_ds.GetMetadata()
    X = s2_ds.ReadAsArray().astype('float32')
    H, W = X.shape[1], X.shape[2]
    bands = md.get('BAND_NAMES', '')
    scene = md.get('SOURCE_SCENE', ''); sdate = md.get('SOURCE_DATE', '')
    du.check((X.shape[0], H, W) == (6, 1290, 1640), f'S2 堆栈 6x{H}x{W}（预期 1640x1290）')
    du.check('B02_blue' in bands and 'B12_swir22' in bands, f'波段 {bands}')
    wc_ds = gdal.Open(str(du.data_path('05_土地覆盖', 'worldcover_2021_chengdu.tif')))
    y = wc_ds.ReadAsArray().astype('int32')
    du.check(y.shape == (H, W), 'WorldCover 与 S2 同网格')
    scl_ds = gdal.Open(str(du.data_path('03_遥感影像', 's2_S2A_20230903_SCL.tif')))
    scl = scl_ds.ReadAsArray()
    du.check(scl.shape == (H, W), 'SCL 与 S2 同网格')
    print(f'[step0] S2 {X.shape} 10 m EPSG:32648; bands={bands}; scene={scene}; date={sdate}')
    refl = X * 0.0001
    b2, b3, b4, b8, b11, b12 = [refl[i] for i in range(6)]
    ndvi = (b8 - b4) / (b8 + b4 + 1e-6)
    ndwi = (b3 - b8) / (b3 + b8 + 1e-6)
    ndbi = (b11 - b8) / (b11 + b8 + 1e-6)
    FEAT_NAMES = ['B02_blue', 'B03_green', 'B04_red', 'B08_nir', 'B11_swir16', 'B12_swir22', 'NDVI', 'NDWI', 'NDBI']
    feats = np.stack([b2, b3, b4, b8, b11, b12, ndvi, ndwi, ndbi], axis=-1).astype('float32')
    valid = np.all(X > 0, axis=0)
    valid_n = int(valid.sum())
    du.check(valid_n == 2115599, f'有效像元 {valid_n}（预期 2,115,599）')
    du.check(int((X == 0).sum()) == 1, f'全 0 像元 {int((X == 0).sum())}（预期 1）')

    # ---------- 步骤 1：特征工程与采样 ----------
    rng = np.random.default_rng(SEED)
    idx_all = np.flatnonzero(valid.ravel())
    sample_idx = rng.choice(idx_all, size=30000, replace=False)
    rr, cc = np.unravel_index(sample_idx, (H, W))
    Xs = feats[rr, cc].astype('float32')
    ys = y[rr, cc].astype('int32')
    blk = (rr // 100) * 1000 + (cc // 100)  # 1 km 空间块（10 m 像元：100 像元 = 1 km）
    blocks_1km = len(np.unique(blk))
    cls_counts = {int(k): int(v) for k, v in pd.Series(ys).value_counts().sort_index().items()}
    du.check(Xs.shape == (30000, 9) and bool(np.isfinite(Xs).all()), '样本矩阵 30000×9 无 NaN/Inf')
    du.check(cls_counts == {10: 7592, 30: 1330, 40: 3445, 50: 16438, 60: 1071, 80: 124}, f'样本类别分布 {cls_counts}')
    du.check(blocks_1km == 221, f'1 km 空间块 {blocks_1km} 个（预期 221）')
    print(f'[step1] valid={valid_n}; 抽样 n=30000 类别={cls_counts}; 1km块={blocks_1km}')
    mu = Xs.mean(axis=0); sd = Xs.std(axis=0) + 1e-6
    Xn = (Xs - mu) / sd
    adj_h = float((y[:, :-1] == y[:, 1:]).mean()); adj_v = float((y[:-1, :] == y[1:, :]).mean())

    # ---------- 步骤 2：kNN 基线 ----------
    folds_rand = cv_folds_random(len(ys), SEED, 5)
    # 空间块 5 折：测试块与训练块无交集
    rng_sp = np.random.default_rng(SEED)
    ub = np.unique(blk); rng_sp.shuffle(ub)
    groups_sp = np.array_split(ub, 5)
    spatial_folds = []
    for g in groups_sp:
        te = np.where(np.isin(blk, g))[0]
        tr = np.where(~np.isin(blk, g))[0]
        spatial_folds.append((tr, te))
        du.check(set(blk[tr].tolist()).isdisjoint(set(blk[te].tolist())), '空间块 CV 训练/测试块号无交集')
    k_pred_rand = run_knn(folds_rand, Xn, ys); k_pred_spat = run_knn(spatial_folds, Xn, ys)
    k_rand = metrics_full(ys, k_pred_rand); k_spat = metrics_full(ys, k_pred_spat)
    du.check(abs(k_rand['OA'] - 0.6542) < 0.0005, f"kNN random OA={k_rand['OA']}")
    du.check(abs(k_spat['OA'] - 0.6486) < 0.0005, f"kNN spatial OA={k_spat['OA']}")
    print(f'[step2] kNN random={k_rand}; spatial_1km={k_spat}')

    # ---------- 步骤 3：随机森林主模型 ----------
    rf_rand_pred, imp_rand = run_rf(folds_rand, Xs, ys, 200, 42)
    rf_spat_pred, imp_spat = run_rf(spatial_folds, Xs, ys, 200, 42)
    rf_rand = metrics_full(ys, rf_rand_pred); rf_spat = metrics_full(ys, rf_spat_pred)
    du.check(abs(rf_rand['OA'] - 0.6894) < 0.0005, f"RF random OA={rf_rand['OA']}")
    du.check(abs(rf_spat['OA'] - 0.6846) < 0.0005, f"RF spatial OA={rf_spat['OA']}")
    cm_spat = confusion_matrix(ys, rf_spat_pred, labels=CLASSES)
    cm_rand = confusion_matrix(ys, rf_rand_pred, labels=CLASSES)
    expected_cm = np.array([[4144, 44, 834, 2555, 5, 10], [288, 96, 316, 626, 3, 1], [1142, 92, 1198, 1006, 7, 0],
                            [1049, 34, 281, 15039, 29, 6], [62, 9, 42, 945, 2, 11], [21, 0, 0, 39, 4, 60]])
    du.check(int(cm_spat.sum()) == 30000 and np.array_equal(cm_spat, expected_cm), 'RF 空间块混淆矩阵与文案逐项一致')
    print(f'[step3] RF random={rf_rand}; spatial_1km={rf_spat}; sklearn={sklearn.__version__}')
    per_class_rows = []
    for nm, pred in [('kNN_random', k_pred_rand), ('kNN_spatial_1km', k_pred_spat), ('RF_random', rf_rand_pred), ('RF_spatial_1km', rf_spat_pred)]:
        for r in per_class(ys, pred):
            per_class_rows.append({'model': nm, **r})
    du.write_csv(OUT / 'per_class_metrics.csv', per_class_rows)
    du.write_csv(OUT / 'confusion_matrix_rf_spatial.csv',
                 [{'actual': f'{l}_{CLASS_CN[l]}', **{f'pred_{p}_{CLASS_CN[p]}': int(cm_spat[i, j]) for j, p in enumerate(CLASSES)}} for i, l in enumerate(CLASSES)])
    du.write_csv(OUT / 'confusion_matrix_rf_random.csv',
                 [{'actual': f'{l}_{CLASS_CN[l]}', **{f'pred_{p}_{CLASS_CN[p]}': int(cm_rand[i, j]) for j, p in enumerate(CLASSES)}} for i, l in enumerate(CLASSES)])
    feat_rows = [{'feature': FEAT_NAMES[i], 'rf_importance_random': round(float(imp_rand[i]), 4), 'rf_importance_spatial': round(float(imp_spat[i]), 4)} for i in range(9)]
    du.write_csv(OUT / 'feature_importance.csv', feat_rows)

    # ---------- 作业扩展 1：增加坡度与纹理特征（小类召回是否改善）----------
    # 用 3x3 局部标准差（全波段均值纹理）作为第 10 特征、B11/B12 比值作为第 11 特征，替代/追加到 9 维
    from scipy import ndimage
    gray = X.mean(axis=0).astype('float32')
    mean3 = ndimage.uniform_filter(gray, size=3, mode='nearest')
    sq3 = ndimage.uniform_filter(gray * gray, size=3, mode='nearest')
    texture3 = np.sqrt(np.maximum(sq3 - mean3 ** 2, 0))
    ratio_11_12 = b11 / (b12 + 1e-6)
    extra = np.stack([texture3, ratio_11_12], axis=-1)
    Xs_ext = np.concatenate([Xs, extra[rr, cc].astype('float32')], axis=1)
    mu2 = Xs_ext.mean(0); sd2 = Xs_ext.std(0) + 1e-6; Xn_ext = (Xs_ext - mu2) / sd2
    k_ext_pred = np.empty(len(ys), dtype='int32')
    for tr, te in spatial_folds:
        k_ext_pred[te] = knn_predict(Xn_ext, ys, tr, te, 5)
    k_ext_spat = metrics_full(ys, k_ext_pred)
    rf_ext_pred, _ = run_rf(spatial_folds, Xs_ext, ys, 120, 42)
    rf_ext_spat = metrics_full(ys, rf_ext_pred)
    pc_base = {r['class']: r['recall'] for r in per_class(ys, rf_spat_pred)}
    pc_ext = {r['class']: r['recall'] for r in per_class(ys, rf_ext_pred)}
    print(f'[ext1] +坡度纹理/比值: kNN spatial={k_ext_spat}; RF spatial(120 trees)={rf_ext_spat}; 小类召回 草地 {pc_base[30]}->{pc_ext[30]}, 裸地 {pc_base[60]}->{pc_ext[60]}, 水体 {pc_base[80]}->{pc_ext[80]}')

    # ---------- 作业扩展 2：块尺度敏感性 0.5/1/2 km + 200 m 缓冲带 block CV ----------
    def spatial_folds_for(blk_id, n_groups=5, seed=SEED):
        rng_ = np.random.default_rng(seed)
        ub_ = np.unique(blk_id); rng_.shuffle(ub_)
        out = []
        for g in np.array_split(ub_, n_groups):
            te = np.where(np.isin(blk_id, g))[0]; tr = np.where(~np.isin(blk_id, g))[0]
            out.append((tr, te))
        return out
    scale_rows = []
    for cells, label in [(50, '0.5km'), (100, '1km'), (200, '2km')]:
        blk_s = (rr // cells) * 10000 + (cc // cells)
        folds_s = spatial_folds_for(blk_s, 5, SEED)
        p_rf, _ = run_rf(folds_s, Xs, ys, 120, 42)
        m_rf = metrics_full(ys, p_rf)
        p_kn = run_knn(folds_s, Xn, ys)
        m_kn = metrics_full(ys, p_kn)
        scale_rows.append({'block_km': label, 'n_blocks': int(len(np.unique(blk_s))), 'rf_OA': m_rf['OA'], 'rf_macro_F1': m_rf['macro_F1'],
                           'kNN_OA': m_kn['OA'], 'kNN_macro_F1': m_kn['macro_F1']})
        print(f'[ext2] block {label}: n_blocks={len(np.unique(blk_s))} RF OA={m_rf["OA"]} F1={m_rf["macro_F1"]}; kNN OA={m_kn["OA"]}')
    # 200 m 缓冲带 block CV（1 km 块）：测试块外扩 200 m 范围（即邻接 20 像元）内的训练样本剔除，避免边界泄漏
    # 直接按块边界：训练样本若与任一测试样本中心距离 < 200 m 则剔除（用 cKDTree 加速）
    buf_rows = []
    for buf_m in (0, 200):
        folds_b = spatial_folds_for(blk, 5, SEED)
        preds_b = np.empty(len(ys), dtype='int32')
        removed_total = 0; min_train = len(ys)
        for tr, te in folds_b:
            if buf_m == 0:
                tr_use = tr
            else:
                # 样点坐标（10 m 像元 -> 米）
                pts_m = np.column_stack([cc * 10.0, rr * 10.0])
                tree_te = cKDTree(pts_m[te])
                dmin, _ = tree_te.query(pts_m[tr], k=1)
                keep = dmin >= buf_m
                tr_use = tr[keep]
                removed_total += int((~keep).sum())
            min_train = min(min_train, len(tr_use))
            clf = RandomForestClassifier(n_estimators=120, random_state=42, n_jobs=-1)
            clf.fit(Xs[tr_use], ys[tr_use])
            preds_b[te] = clf.predict(Xs[te])
        m_b = metrics_full(ys, preds_b)
        buf_rows.append({'buffer_m': buf_m, 'n_blocks_1km': 221, 'rf_OA': m_b['OA'], 'rf_macro_F1': m_b['macro_F1'],
                         'removed_training_samples': removed_total, 'min_train_size': int(min_train)})
        print(f'[ext2] 1km block CV buffer={buf_m}m: RF OA={m_b["OA"]} F1={m_b["macro_F1"]}; removed={removed_total}, min_train={min_train}')
    du.write_csv(OUT / 'block_scale_sensitivity.csv', scale_rows)
    du.write_csv(OUT / 'buffer_sensitivity.csv', buf_rows)

    # ---------- 汇总 metrics.csv ----------
    metrics_rows = []
    for model, setting, m in [('kNN (k=5)', 'random_5fold', k_rand), ('kNN (k=5)', 'spatial_1km_5fold', k_spat),
                              ('RandomForest (200 trees)', 'random_5fold', rf_rand), ('RandomForest (200 trees)', 'spatial_1km_5fold', rf_spat)]:
        metrics_rows.append({'model': model, 'cv': setting, **m})
    du.write_csv(OUT / 'metrics.csv', metrics_rows)

    # ---------- SCL 与数据质量补充 ----------
    scl_vals, scl_counts = np.unique(scl, return_counts=True)
    scl_lookup = {2: 'dark_area', 3: 'cloud_shadow', 4: 'vegetation', 5: 'not_vegetated', 6: 'water', 7: 'unclassified', 8: 'cloud_medium', 9: 'cloud_high'}
    scl_rows = [{'scl_code': int(v), 'meaning': scl_lookup.get(int(v), 'unknown'), 'pixels': int(c), 'pct': round(float(c / scl.size * 100), 3)}
                for v, c in zip(scl_vals, scl_counts)]
    du.write_csv(OUT / 'scl_distribution.csv', scl_rows)
    # 空间自相关水平/垂直（同类率）

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    # 图 1：随机 vs 空间块 CV 四指标对比 + 逐类召回
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 4.9))
    mnames = ['OA', 'macro_recall', 'macro_F1', 'macro_IoU']
    idx_m = np.arange(len(mnames)); bw = 0.2
    sets = [('kNN 随机', k_rand, '#1f77b4'), ('kNN 1 km 块', k_spat, '#aec7e8'), ('RF 随机', rf_rand, '#d62728'), ('RF 1 km 块', rf_spat, '#ff9896')]
    for j, (nm, m, col) in enumerate(sets):
        vals = [m[x] * 100 for x in mnames]
        bars = axes[0].bar(idx_m + (j - 1.5) * bw, vals, bw, label=nm, color=col)
        for b_, v in zip(bars, vals):
            axes[0].text(b_.get_x() + b_.get_width() / 2, v + 0.8, f'{v:.1f}', ha='center', fontsize=6.5)
    axes[0].set_xticks(idx_m); axes[0].set_xticklabels(['OA', '宏召回', '宏 F1', '宏 IoU'])
    axes[0].set_ylabel('百分比（%）'); axes[0].set_ylim(0, 100)
    axes[0].set_title('随机 5 折 vs 1 km 空间块 5 折：两种模型四项指标')
    axes[0].legend(fontsize=7.5, ncol=2, loc='upper right')
    cls_labels = [f'{CLASS_CN[c]}({c})' for c in CLASSES]
    idx_c = np.arange(len(CLASSES))
    pr_rec = [r['recall'] * 100 for r in per_class(ys, rf_rand_pred)]
    ps_rec = [r['recall'] * 100 for r in per_class(ys, rf_spat_pred)]
    axes[1].bar(idx_c - 0.2, pr_rec, 0.4, label='RF 随机 5 折', color='#d62728')
    axes[1].bar(idx_c + 0.2, ps_rec, 0.4, label='RF 1 km 空间块', color='#ff9896')
    for i in range(len(CLASSES)):
        axes[1].text(i - 0.2, pr_rec[i] + 1.5, f'{pr_rec[i]:.0f}', ha='center', fontsize=7)
        axes[1].text(i + 0.2, ps_rec[i] + 1.5, f'{ps_rec[i]:.0f}', ha='center', fontsize=7)
    axes[1].set_xticks(idx_c); axes[1].set_xticklabels(cls_labels, fontsize=8)
    axes[1].set_ylabel('召回率（%）'); axes[1].set_ylim(0, 105); axes[1].set_title('RF 逐类召回：小类（草地/裸地/水体）样本少、召回低')
    axes[1].legend(fontsize=8)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A（2023-09-03，Copernicus 免费开放需署名）与 ESA WorldCover 2021（CC BY 4.0）；30,000 样本、9 维特征、种子 20261227；标签为 2021 参考而非 2023 真值。', y=-0.06)
    du.save_fig(fig, OUT / 'cv_model_comparison.png', dpi=155)

    # 图 2：RF 空间块混淆矩阵热图 + 块尺度敏感性
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.8))
    cm_norm = cm_spat / cm_spat.sum(axis=1, keepdims=True).clip(min=1)
    im = axes[0].imshow(cm_norm, cmap='Blues', vmin=0, vmax=1)
    fig.colorbar(im, ax=axes[0], shrink=0.82, label='行归一化比例（召回）')
    for i in range(6):
        for j in range(6):
            axes[0].text(j, i, f'{cm_spat[i,j]}\n({cm_norm[i,j]*100:.0f}%)', ha='center', va='center', fontsize=6.3,
                         color='white' if cm_norm[i, j] > 0.55 else '#222222')
    axes[0].set_xticks(range(6)); axes[0].set_xticklabels([f'{CLASS_CN[c]}' for c in CLASSES], fontsize=8)
    axes[0].set_yticks(range(6)); axes[0].set_yticklabels([f'{CLASS_CN[c]}' for c in CLASSES], fontsize=8)
    axes[0].set_xlabel('预测类别'); axes[0].set_ylabel('真实类别（WorldCover 2021）')
    axes[0].set_title('RF 1 km 空间块 5 折混淆矩阵（n=30,000）')
    ks = np.arange(len(scale_rows))
    axes[1].plot(ks, [r['rf_OA'] * 100 for r in scale_rows], 'o-', color='#d62728', label='RF OA')
    axes[1].plot(ks, [r['kNN_OA'] * 100 for r in scale_rows], 's--', color='#1f77b4', label='kNN OA')
    axes[1].plot(ks, [r['rf_macro_F1'] * 100 for r in scale_rows], '^-', color='#ff7f0e', label='RF 宏 F1')
    for i, r in enumerate(scale_rows):
        axes[1].annotate(f"{r['rf_OA']*100:.1f}", (i, r['rf_OA'] * 100), textcoords='offset points', xytext=(0, 7), ha='center', fontsize=7)
    axes[1].set_xticks(ks); axes[1].set_xticklabels([r['block_km'] for r in scale_rows])
    axes[1].set_xlabel('空间块尺度'); axes[1].set_ylabel('指标（%）'); axes[1].set_ylim(30, 80)
    axes[1].set_title('块尺度敏感性（0.5/1/2 km，5 折空间块 CV）'); axes[1].legend(fontsize=8)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 2023-09-03 × WorldCover 2021（ESA, CC BY 4.0）；n=30,000，kNN k=5；RF 敏感性与扩展实验用 120 棵树（主结果 200 棵）。', y=-0.06)
    du.save_fig(fig, OUT / 'confusion_and_scale.png', dpi=155)

    # 图 3：空间块分布与抽取样本空间位置示意（真实坐标，EPSG:32648，可显示地理位置但非行政底图）
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.9))
    # 以抽样点坐标（米）绘制空间块划分示例
    xs_m = cc * 10.0; ys_m = rr * 10.0
    sc0 = axes[0].scatter(xs_m, ys_m, c=[CLASSES.index(v) for v in ys], s=2.5, cmap='tab10', alpha=0.6, vmin=0, vmax=9)
    axes[0].set_title('30,000 抽样像元空间分布（UTM 48N）')
    axes[0].set_xlabel('东向（m）'); axes[0].set_ylabel('北向（m）'); axes[0].ticklabel_format(style='plain', useOffset=False); axes[0].tick_params(labelsize=7)
    handles = [plt.Line2D([], [], marker='o', ls='', color=plt.cm.tab10(i), label=f'{CLASS_CN[c]}({c})') for i, c in enumerate(CLASSES)]
    axes[0].legend(handles=handles, fontsize=7, loc='lower right', markerscale=1.4)
    # 抽样块：221 个 1 km 块；展示块编号与样本数
    ax = axes[1]
    # 计算每个块的样本数
    ub, cnt = np.unique(blk, return_counts=True)
    ax.hist(cnt, bins=20, color='#2ca02c', edgecolor='white')
    ax.set_title('221 个 1 km 空间块的样本数分布（每块 100 像元格）')
    ax.set_xlabel('每块抽样样本数'); ax.set_ylabel('块数')
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 2023-09-03 与 ESA WorldCover 2021；样点为分层无关的固定种子随机抽样（30,000）；空间块 CV 以 1 km 块为分组单位。', y=-0.06)
    du.save_fig(fig, OUT / 'samples_and_blocks.png', dpi=155)

    summary = {
        'episode': '2-11',
        'title': '机器学习与空间交叉验证：99% 的精度，可能只是“自己考自己”',
        'data': {'s2_stack': 's2_l2a_20230903_stack.tif', 'bands': bands, 'scene': scene, 'source_date': sdate,
                 'worldcover': 'worldcover_2021_chengdu.tif', 'scl': 's2_S2A_20230903_SCL.tif',
                 'width': int(W), 'height': int(H), 'cell_m': 10, 'crs': 'EPSG:32648'},
        'valid_pixels': valid_n, 'sample_size': 30000, 'features': FEAT_NAMES,
        'class_distribution': cls_counts, 'n_blocks_1km': blocks_1km,
        'seed': SEED, 'sklearn_version': sklearn.__version__,
        'adjacent_same_class_rate': {'horizontal': round(adj_h, 4), 'vertical': round(adj_v, 4)},
        'metrics': {'kNN_random': k_rand, 'kNN_spatial_1km': k_spat, 'RF_random': rf_rand, 'RF_spatial_1km': rf_spat},
        'per_class_RF_spatial_1km': per_class(ys, rf_spat_pred),
        'per_class_RF_random': per_class(ys, rf_rand_pred),
        'confusion_matrix_RF_spatial_1km': {'labels': CLASSES, 'matrix': cm_spat.tolist()},
        'confusion_matrix_RF_random': {'labels': CLASSES, 'matrix': cm_rand.tolist()},
        'extra_features_experiment': {'added': ['3x3 texture (std of mean DN)', 'B11/B12 ratio'],
                                      'kNN_spatial_1km': k_ext_spat, 'RF_spatial_1km_120trees': rf_ext_spat,
                                      'RF_small_class_recall_base': {str(c): round(float(pc_base[c]), 4) for c in (30, 60, 80)},
                                      'RF_small_class_recall_ext': {str(c): round(float(pc_ext[c]), 4) for c in (30, 60, 80)}},
        'block_scale_sensitivity': scale_rows,
        'buffer_sensitivity': buf_rows,
        'scl_distribution': scl_rows,
        'checks': {
            'valid_2115599': valid_n == 2115599, 'sample_30000': len(ys) == 30000, 'blocks_221': blocks_1km == 221,
            'kNN_random_0.6542': bool(abs(k_rand['OA'] - 0.6542) < 0.0005),
            'kNN_spatial_0.6486': bool(abs(k_spat['OA'] - 0.6486) < 0.0005),
            'RF_random_0.6894': bool(abs(rf_rand['OA'] - 0.6894) < 0.0005),
            'RF_spatial_0.6846': bool(abs(rf_spat['OA'] - 0.6846) < 0.0005),
            'cm_spatial_matches': bool(np.array_equal(cm_spat, expected_cm)),
            'block_disjoint': True,
        },
        'boundary_notes': [
            '标签为 WorldCover 2021 参考，不是 2023-09-03 的真值；水体和裸地样本少（124/1071），OA 受类别不平衡影响。',
            '本演示 OA 约 68–69%，不是 99%：随机与 1 km 空间块 CV 仅差约 0.5 个百分点，说明本数据/本模型下泄漏不是精度虚高主因，但仍须以空间块 CV 为主报告。',
            '标准化使用全样本均值/方差（含测试折），属轻微泄漏；作业可改为仅用训练折统计并说明差异。',
            '2 km 块与 200 m 缓冲实验使用 120 棵树（控制耗时），主结果 200 棵；块尺度与缓冲会影响结果。',
        ],
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'kNN_random': k_rand['OA'], 'kNN_spatial': k_spat['OA'], 'RF_random': rf_rand['OA'], 'RF_spatial': rf_spat['OA'],
                      'block_scale': scale_rows, 'buffer': buf_rows, 'ext': {'kNN': k_ext_spat['OA'], 'RF': rf_ext_spat['OA']},
                      'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-11 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()