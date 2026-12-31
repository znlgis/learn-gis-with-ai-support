# -*- coding: utf-8 -*-
"""1-09 示例：空间统计与不确定性（Columbus 49 街区 + 90 个 DEM 样点）。

本机从零实现：描述统计、Pearson/Spearman、kNN 行标准化 Moran's I 与 999 次置换、
MAUP 四象限聚合、DEM 取像元规则对照，并生成一份可审计的《空间统计审计报告》。
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd
from osgeo import gdal

warnings.filterwarnings('ignore', message='Geometry is in a geographic CRS')
gdal.UseExceptions()
OUT = du.ensure_dir(EP_DIR / 'outputs')
DATA = REPO_ROOT / '数据'
COL = DATA / '09_社会经济统计/columbus_neighborhoods.gpkg'
COL_CSV = DATA / '09_社会经济统计/columbus_neighborhoods.csv'
SAMPLES = DATA / '04_DEM与地形/dem_sample_points.csv'
DEM = DATA / '04_DEM与地形/dem_chengdu_30m.tif'
SEED = 42


def log(msg: str) -> None:
    print(f'[1-09] {msg}', flush=True)


def moran_i(x: np.ndarray, W: np.ndarray) -> float:
    """全局 Moran's I：z = x - mean；I = n / sum(W) * (z'Wz) / (z'z)。"""
    z = x - x.mean()
    return float(len(x) / W.sum() * (z @ W @ z) / (z @ z))


def knn_weights(coords: np.ndarray, k: int) -> np.ndarray:
    """k 近邻权重矩阵（不含自身），行标准化。"""
    n = len(coords)
    D = np.sqrt(((coords[:, None, :] - coords[None, :, :]) ** 2).sum(axis=2))
    W = np.zeros((n, n))
    for i in range(n):
        idx = np.argsort(D[i])[1:k + 1]
        W[i, idx] = 1.0
        W[i] /= W[i].sum()
    return W


def moran_perm_test(x: np.ndarray, W: np.ndarray, seed: int, permutations: int = 999):
    I = moran_i(x, W)
    rng = np.random.default_rng(seed)
    perm = np.array([moran_i(rng.permutation(x), W) for _ in range(permutations)])
    p = (np.sum(np.abs(perm) >= abs(I)) + 1) / (permutations + 1)
    return I, float(p), perm


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：确认数据可读与坐标范围 =================
    g = gpd.read_file(COL)
    df_csv = pd.read_csv(COL_CSV)
    bounds = [round(float(v), 4) for v in g.total_bounds]
    log(f'Columbus: {len(g)} 个街区；声明 CRS={g.crs}；实际范围 X {bounds[0]}–{bounds[2]}，Y {bounds[1]}–{bounds[3]}')
    du.check(len(g) == 49, 'Columbus 49 个街区')
    du.check(bounds[0] > 5.8 and bounds[2] < 11.3 and bounds[1] > 10.7 and bounds[3] < 14.8, f'范围为局部平面坐标 {bounds}')
    du.check(not (bounds[0] >= -180 and bounds[2] <= 180 and bounds[1] >= -90 and bounds[3] <= 90 and abs(bounds[2]) > 20 and abs(bounds[3]) < 20), '范围明显不是经纬度（不可作位置图）')
    row1 = g.loc[g['POLYID'] == 1].iloc[0]
    csv1 = df_csv.loc[df_csv['POLYID'] == 1].iloc[0]
    du.check(abs(row1['HOVAL'] - 80.47) < 1e-6 and abs(row1['INC'] - 19.531) < 1e-6 and abs(row1['CRIME'] - 15.726) < 1e-6, 'POLYID=1 属性与 CSV 一致（80.47/19.531/15.726）')
    du.check(abs(csv1['HOVAL'] - 80.47) < 1e-6, 'CSV 交叉核对 POLYID=1 HOVAL=80.47')

    # ================= 步骤 2：描述统计与相关矩阵 =================
    vars3 = ['HOVAL', 'INC', 'CRIME']
    desc = g[vars3].describe().T
    desc['median'] = g[vars3].median()
    desc = desc[['count', 'mean', 'std', 'min', '25%', '50%', 'median', '75%', 'max']].round(3)
    desc_out = desc.reset_index().rename(columns={'index': 'variable'})
    du.write_csv(OUT / 'descriptive_stats.csv', desc_out.to_dict('records'), list(desc_out.columns))
    pearson = g[vars3].corr(method='pearson').round(3)
    spearman = g[vars3].corr(method='spearman').round(3)
    pearson.to_csv(OUT / 'correlation_pearson.csv', encoding='utf-8')
    spearman.to_csv(OUT / 'correlation_spearman.csv', encoding='utf-8')
    log('描述统计 (HOVAL/INC/CRIME):\n' + desc[['mean', 'median', 'min', 'max']].to_string())
    log('Pearson:\n' + pearson.to_string())
    log('Spearman:\n' + spearman.to_string())
    du.check(abs(g['HOVAL'].mean() - 38.436) < 0.001 and abs(g['INC'].mean() - 14.375) < 0.001 and abs(g['CRIME'].mean() - 35.129) < 0.001, '均值 38.436/14.375/35.129')
    du.check(abs(g['HOVAL'].median() - 33.5) < 1e-9 and abs(g['INC'].median() - 13.38) < 1e-9 and abs(g['CRIME'].median() - 34.001) < 1e-9, '中位数 33.5/13.38/34.001')
    du.check(abs(pearson.loc['HOVAL', 'INC'] - 0.500) < 0.001 and abs(pearson.loc['HOVAL', 'CRIME'] + 0.574) < 0.001 and abs(pearson.loc['INC', 'CRIME'] + 0.696) < 0.001, 'Pearson 0.500/-0.574/-0.696')
    du.check(abs(spearman.loc['HOVAL', 'INC'] - 0.591) < 0.001 and abs(spearman.loc['HOVAL', 'CRIME'] + 0.614) < 0.001 and abs(spearman.loc['INC', 'CRIME'] + 0.735) < 0.001, 'Spearman 0.591/-0.614/-0.735')

    # ================= 步骤 3：从零实现 Moran's I 与 999 次置换 =================
    coords = np.column_stack([g.geometry.centroid.x, g.geometry.centroid.y])
    X = g[vars3].to_numpy(float)
    moran_rows = []
    perm_store = {}
    for k in (5, 3, 8):
        W = knn_weights(coords, k)
        for j, name in enumerate(vars3):
            I, p, perm = moran_perm_test(X[:, j], W, seed=SEED, permutations=999)
            moran_rows.append({'k': k, 'variable': name, 'morans_I': round(I, 3), 'p_perm': round(p, 3), 'permutations': 999, 'seed': SEED, 'weights': f'kNN k={k}, row-standardized'})
            if k == 5:
                perm_store[name] = (I, p, perm)
    moran_df = pd.DataFrame(moran_rows)
    du.write_csv(OUT / 'morans_i.csv', moran_rows, ['k', 'variable', 'morans_I', 'p_perm', 'permutations', 'seed', 'weights'])
    log('Moran\'s I:\n' + moran_df.to_string(index=False))
    def getI(k, v):
        return float(moran_df.loc[(moran_df['k'] == k) & (moran_df['variable'] == v), 'morans_I'].iloc[0])
    def getP(k, v):
        return float(moran_df.loc[(moran_df['k'] == k) & (moran_df['variable'] == v), 'p_perm'].iloc[0])
    du.check(getI(5, 'HOVAL') == 0.157 and getP(5, 'HOVAL') == 0.041 and getI(5, 'INC') == 0.425 and getP(5, 'INC') == 0.001 and getI(5, 'CRIME') == 0.578 and getP(5, 'CRIME') == 0.001, 'k=5 结果 0.157/0.041、0.425/0.001、0.578/0.001')
    du.check(getI(3, 'HOVAL') == 0.219 and getP(3, 'HOVAL') == 0.023 and getI(3, 'INC') == 0.435 and getI(3, 'CRIME') == 0.584, 'k=3 敏感性 0.219/0.023、0.435、0.584')
    du.check(getI(8, 'HOVAL') == 0.136 and getP(8, 'HOVAL') == 0.012 and getI(8, 'INC') == 0.303 and getI(8, 'CRIME') == 0.392, 'k=8 敏感性 0.136/0.012、0.303、0.392')

    # 图 1：Moran 散点（k=5）
    W5 = knn_weights(coords, 5)
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.3))
    for ax, (name, (I, p, _)) in zip(axes, perm_store.items()):
        z = (X[:, vars3.index(name)] - X[:, vars3.index(name)].mean()) / X[:, vars3.index(name)].std(ddof=0)
        lag = W5 @ z
        ax.scatter(z, lag, s=30, color='#2563eb', edgecolor='white', linewidth=0.6, alpha=0.9, label='49 个街区')
        xs = np.linspace(min(z.min(), -2.6), max(z.max(), 2.6), 50)
        ax.plot(xs, I * xs, color='#dc2626', linewidth=1.8, label=f'斜率 = Moran\'s I = {I:.3f}')
        ax.axhline(0, color='#94a3b8', linewidth=0.8); ax.axvline(0, color='#94a3b8', linewidth=0.8)
        ax.set_title(f'{name}：I = {I:.3f}，置换 p = {p:.3f}')
        ax.set_xlabel('标准化 z 值'); ax.set_ylabel('空间滞后 Wz')
        ax.legend(fontsize=8, loc='upper left')
    fig.suptitle(f'Columbus 49 街区 Moran 散点（k=5 近邻、行标准化；999 次置换，seed={SEED}）', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：GeoDa Columbus 局部平面坐标，不可作位置图；Moran\'s I 由本机从零实现（仅用于教学）。', y=-0.04)
    du.save_fig(fig, OUT / 'moran_scatter.png')

    # 图 2：999 次置换零分布（CRIME, k=5）
    I_c, p_c, perm_c = perm_store['CRIME']
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.hist(perm_c, bins=32, color='#93c5fd', edgecolor='#1d4ed8', linewidth=0.5, label='999 次随机置换的 I')
    ax.axvline(I_c, color='#dc2626', linewidth=2, label=f'观测 I = {I_c:.3f}')
    ax.axvline(-I_c, color='#dc2626', linewidth=1, linestyle='--', label=f'对称参考 -{I_c:.3f}')
    ax.set_title('CRIME 的 Moran\'s I：999 次置换零分布（k=5，seed=42）')
    ax.set_xlabel('Moran\'s I（置换样本）'); ax.set_ylabel('频数')
    ax.set_ylim(0, 130)
    ax.legend(fontsize=8, loc='upper left')
    ax.text(0.02, 0.72, f'双侧 p = (|I_perm| ≥ |I_obs| 的次数 + 1) / 1000 = {p_c:.3f}\np 是零假设下的尾部概率，不是“结论为真的概率”',
            transform=ax.transAxes, ha='left', va='top', fontsize=8, color='#334155')
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学使用，引用 Anselin 1988）；局部坐标只用于权重构造，不作位置图。', y=-0.03)
    du.save_fig(fig, OUT / 'moran_permutation_null.png')

    # ================= 步骤 4：MAUP 四象限聚合 =================
    mx, my = float(np.median(coords[:, 0])), float(np.median(coords[:, 1]))
    g['qx'] = np.where(coords[:, 0] >= mx, 'E', 'W')
    g['qy'] = np.where(coords[:, 1] >= my, 'N', 'S')
    qname = {('E', 'N'): '东北', ('E', 'S'): '东南', ('W', 'N'): '西北', ('W', 'S'): '西南'}
    g['quadrant'] = [qname[(a, b)] for a, b in zip(g['qx'], g['qy'])]
    agg = g.groupby('quadrant').agg(n=('HOVAL', 'size'), HOVAL_mean=('HOVAL', 'mean'), CRIME_mean=('CRIME', 'mean'), INC_mean=('INC', 'mean')).round(2)
    order = ['东北', '东南', '西北', '西南']
    agg = agg.reindex(order)
    agg_out = agg.reset_index()
    du.write_csv(OUT / 'quadrant_maup.csv', agg_out.to_dict('records'), ['quadrant', 'n', 'HOVAL_mean', 'CRIME_mean', 'INC_mean'])
    log('MAUP 四象限:\n' + agg.to_string())
    qmeans = g.groupby('quadrant')[['HOVAL', 'CRIME', 'INC']].mean()
    r_quad = float(qmeans['HOVAL'].corr(qmeans['CRIME']))
    r_neigh = float(g['HOVAL'].corr(g['CRIME']))
    du.check(int(agg['n'].sum()) == 49 and agg.loc['东北', 'n'] == 11 and agg.loc['东南', 'n'] == 14 and agg.loc['西北', 'n'] == 14 and agg.loc['西南', 'n'] == 10, '四象限计数 11/14/14/10 合计 49')
    du.check(abs(agg.loc['东北', 'HOVAL_mean'] - 42.44) < 0.01 and abs(agg.loc['东南', 'HOVAL_mean'] - 33.67) < 0.01 and abs(agg.loc['西北', 'HOVAL_mean'] - 41.08) < 0.01 and abs(agg.loc['西南', 'HOVAL_mean'] - 37.01) < 0.01, '四象限 HOVAL 均值 42.44/33.67/41.08/37.01')
    du.check(abs(agg.loc['东北', 'CRIME_mean'] - 32.03) < 0.01 and abs(agg.loc['东南', 'CRIME_mean'] - 35.66) < 0.01 and abs(agg.loc['西北', 'CRIME_mean'] - 41.51) < 0.01 and abs(agg.loc['西南', 'CRIME_mean'] - 28.85) < 0.01, '四象限 CRIME 均值 32.03/35.66/41.51/28.85')
    du.check(abs(agg.loc['东北', 'INC_mean'] - 15.10) < 0.01 and abs(agg.loc['东南', 'INC_mean'] - 15.15) < 0.01 and abs(agg.loc['西北', 'INC_mean'] - 11.23) < 0.01 and abs(agg.loc['西南', 'INC_mean'] - 16.90) < 0.01, '四象限 INC 均值 15.10/15.15/11.23/16.90')
    du.check(abs(r_quad - 0.172) < 0.001 and abs(r_neigh + 0.574) < 0.001, f'MAUP 相关系数翻转：街区级 {r_neigh:.3f} -> 象限级 {r_quad:.3f}')

    # 图 3：MAUP 地图 + 相关翻转
    fig = plt.figure(figsize=(12.2, 5.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1])
    ax = fig.add_subplot(gs[0, 0])
    palette = {'东北': '#60a5fa', '东南': '#34d399', '西北': '#f59e0b', '西南': '#f472b6'}
    g.plot(ax=ax, color=[palette[q] for q in g['quadrant']], edgecolor='white', linewidth=0.7, alpha=0.9)
    for q in order:
        c = g.loc[g['quadrant'] == q, 'geometry'].groupby(np.zeros(int((g['quadrant'] == q).sum()))).first().union_all().centroid
        ax.text(c.x, c.y, f'{q}\nn={int(agg.loc[q, "n"])}\nHOVAL {agg.loc[q, "HOVAL_mean"]:.1f}\nCRIME {agg.loc[q, "CRIME_mean"]:.1f}',
                ha='center', va='center', fontsize=8, color='#0f172a', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', alpha=0.8, edgecolor='none'))
    ax.set_title('MAUP 示例：按质心中位数把 49 街区聚合为 4 个象限')
    ax.set_xlabel('局部坐标 X（非经纬度）'); ax.set_ylabel('局部坐标 Y（非经纬度）')
    ax.axvline(mx, color='#334155', linestyle='--', linewidth=1); ax.axhline(my, color='#334155', linestyle='--', linewidth=1)
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.scatter(g['HOVAL'], g['CRIME'], s=26, color='#64748b', alpha=0.75, label=f'街区级（n=49，r={r_neigh:.3f}）')
    ax2.scatter(qmeans['HOVAL'], qmeans['CRIME'], s=110, color='#dc2626', edgecolor='white', zorder=5, label=f'象限均值（n=4，r={r_quad:.3f}）')
    for q in order:
        ax2.annotate(q, (qmeans.loc[q, 'HOVAL'], qmeans.loc[q, 'CRIME']), textcoords='offset points', xytext=(8, 4), fontsize=8)
    ax2.set_title('同一份数据：聚合尺度改变 HOVAL–CRIME 相关方向')
    ax2.set_xlabel('HOVAL（千美元）'); ax2.set_ylabel('CRIME（每千人入室+车辆盗窃）')
    ax2.legend(fontsize=8, loc='upper right')
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学研究使用，引用 Anselin 1988）；局部坐标不作位置图；4 个点只作 MAUP 示意，不构成稳健结论。', y=-0.03)
    du.save_fig(fig, OUT / 'maup_quadrants.png')

    # ================= 步骤 5：误差传播——样点对 DEM 与取像元规则对照 =================
    ds = gdal.Open(str(DEM))
    gt = ds.GetGeoTransform()
    band = ds.GetRasterBand(1)
    arr = band.ReadAsArray().astype(float)
    rows = pd.read_csv(SAMPLES, encoding='utf-8-sig')
    du.check(len(rows) == 90, 'DEM 样点 90 个')
    x0, dx, _, y0, _, dy = gt
    near, bil, naive, mean3, mean5 = [], [], [], [], []
    pix_idx = []
    for _, r in rows.iterrows():
        x, y = float(r['x_utm48n']), float(r['y_utm48n'])
        z_obs = float(r['elev_m'])
        c = int((x - x0) / dx); rr = int((y - y0) / dy)  # 整数截断（样点都在像元中心，等价于最近邻）
        pix_idx.append((rr, c))
        near.append(z_obs - arr[rr, c])
        # 像元中心校正的双线性
        cf = (x - x0) / dx - 0.5; rf = (y - y0) / dy - 0.5
        c0 = int(np.floor(cf)); r0 = int(np.floor(rf)); fc = cf - c0; fr = rf - r0
        z_b = (arr[r0, c0] * (1 - fc) * (1 - fr) + arr[r0, c0 + 1] * fc * (1 - fr) + arr[r0 + 1, c0] * (1 - fc) * fr + arr[r0 + 1, c0 + 1] * fc * fr)
        bil.append(z_obs - z_b)
        # 未做半像元偏移的朴素双线性（错误示范）
        cn = (x - x0) / dx; rn = (y - y0) / dy
        c1 = int(np.floor(cn)); r1 = int(np.floor(rn)); fn = cn - c1; frn = rn - r1
        z_n = (arr[r1, c1] * (1 - fn) * (1 - frn) + arr[r1, c1 + 1] * fn * (1 - frn) + arr[r1 + 1, c1] * (1 - fn) * frn + arr[r1 + 1, c1 + 1] * fn * frn)
        naive.append(z_obs - z_n)
        mean3.append(z_obs - arr[rr - 1:rr + 2, c - 1:c + 2].mean())
        mean5.append(z_obs - arr[rr - 2:rr + 3, c - 2:c + 3].mean())
    rules = {
        'nearest': ('最近邻 / 整数截断（样点位于像元中心）', np.array(near)),
        'bilinear_center': ('像元中心校正双线性', np.array(bil)),
        'bilinear_naive': ('未做半像元偏移的朴素双线性（错误示范）', np.array(naive)),
        'mean_3x3': ('3×3 像元均值', np.array(mean3)),
        'mean_5x5': ('5×5 像元均值', np.array(mean5)),
    }
    rule_rows = []
    for key, (label, d) in rules.items():
        rule_rows.append({'rule': key, 'label': label, 'n': int(len(d)), 'mean_diff_m': round(float(d.mean()), 4), 'mae_m': round(float(np.abs(d).mean()), 4), 'max_abs_m': round(float(np.abs(d).max()), 4)})
    rules_df = pd.DataFrame(rule_rows)
    du.write_csv(OUT / 'dem_pixel_rules.csv', rule_rows, ['rule', 'label', 'n', 'mean_diff_m', 'mae_m', 'max_abs_m'])
    log('DEM 样点取像元规则:\n' + rules_df[['rule', 'mean_diff_m', 'mae_m', 'max_abs_m']].to_string(index=False))
    du.check(rules_df.set_index('rule').loc['nearest', 'mae_m'] == 0.0022 and rules_df.set_index('rule').loc['nearest', 'max_abs_m'] == 0.0049, '最近邻 MAE 0.0022 / 最大 0.0049')
    du.check(abs(rules_df.set_index('rule').loc['bilinear_center', 'mae_m'] - 0.0023) < 0.0001 and abs(rules_df.set_index('rule').loc['bilinear_center', 'max_abs_m'] - 0.0058) < 0.0004, '中心校正双线性 MAE 0.0023 / 最大约 0.006')
    du.check(abs(rules_df.set_index('rule').loc['bilinear_naive', 'mae_m'] - 0.1724) < 0.001 and abs(rules_df.set_index('rule').loc['bilinear_naive', 'max_abs_m'] - 0.8294) < 0.001, '朴素双线性 MAE 0.172 / 最大 0.829')
    du.check(abs(rules_df.set_index('rule').loc['mean_3x3', 'mae_m'] - 0.0647) < 0.001 and abs(rules_df.set_index('rule').loc['mean_3x3', 'max_abs_m'] - 0.3589) < 0.001, '3×3 均值 MAE 0.065 / 最大 0.359')
    du.check(abs(rules_df.set_index('rule').loc['mean_5x5', 'mae_m'] - 0.1644) < 0.001 and abs(rules_df.set_index('rule').loc['mean_5x5', 'max_abs_m'] - 0.7303) < 0.001, '5×5 均值 MAE 0.164 / 最大 0.730')

    # 图 4：取像元规则误差对比
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6))
    ax = axes[0]
    colors = ['#16a34a', '#2563eb', '#dc2626', '#f59e0b', '#7c3aed']
    bars = ax.bar(range(len(rules_df)), rules_df['mae_m'], color=colors, edgecolor='white')
    for b, v in zip(bars, rules_df['mae_m']):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.002, f'{v:.4f}', ha='center', va='bottom', fontsize=8)
    ax.set_xticks(range(len(rules_df))); ax.set_xticklabels(['最近邻', '中心校正\n双线性', '朴素双线性', '3×3 均值', '5×5 均值'], fontsize=8)
    ax.set_ylabel('|elev_m − 像元估计| 平均绝对差 (m)'); ax.set_title('同一批 90 个样点：取像元规则不同，误差差 1–2 个数量级')
    ax = axes[1]
    d_near = rules['nearest'][1]; d_bil = rules['bilinear_center'][1]; d_nv = rules['bilinear_naive'][1]
    ax.scatter(d_near * 1000, d_bil * 1000, s=22, color='#16a34a', label='最近邻 vs 中心校正双线性')
    ax.scatter(d_nv * 1000, d_bil * 1000, s=22, color='#dc2626', alpha=0.6, label='朴素双线性 vs 中心校正双线性')
    ax.axhline(0, color='#94a3b8', linewidth=0.8); ax.set_xlabel('对照规则残差（毫米）'); ax.set_ylabel('中心校正双线性残差（毫米）')
    ax.set_title('残差逐点对照（n=90）'); ax.legend(fontsize=8, loc='upper left')
    fig.suptitle('误差传播：DEM 样点逐点对比与取像元规则敏感性', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；dem_chengdu_30m.tif 与 dem_sample_points.csv；样点由该 DEM 抽取，elev_m 仅两位小数，仅验证坐标/规则，不是独立精度检验。', y=-0.04)
    du.save_fig(fig, OUT / 'dem_pixel_rules.png')

    # 图 5：样点位置与 DEM 残差（nearest）
    fig, ax = plt.subplots(figsize=(8.4, 6.6))
    im = ax.imshow(arr, extent=[x0, x0 + arr.shape[1] * dx, y0 + arr.shape[0] * dy, y0], cmap='terrain', alpha=0.9)
    sc = ax.scatter(rows['x_utm48n'], rows['y_utm48n'], c=np.array(near) * 1000, cmap='coolwarm', vmin=-5, vmax=5, s=26, edgecolor='black', linewidth=0.4, label='90 个样点（颜色=残差 mm）')
    ax.set_title('成都 DEM（EPSG:32648）与 90 个样点的最近邻残差')
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    cb = fig.colorbar(sc, ax=ax, shrink=0.82, pad=0.02); cb.set_label('elev_m − DEM 像元值（毫米）')
    ax.legend(loc='lower right', fontsize=8)
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；DEM 为约 30 m 源重采样到 10 m 网格，垂直精度约 ±10 m，样点非独立实测。', y=-0.02)
    du.save_fig(fig, OUT / 'dem_sample_residuals.png')

    # ================= 步骤 6：AI 结论审计 =================
    claims = [
        {'id': 'C1', 'claim': 'Columbus 文件标了 EPSG:4326，可以直接叠加在成都/美国底图上做位置图。', 'verdict': '拒绝', 'evidence': f'实际范围 X {bounds[0]}–{bounds[2]}、Y {bounds[1]}–{bounds[3]}，为局部平面坐标；不是经纬度，只能用于教学统计，不可作位置图。'},
        {'id': 'C2', 'claim': 'HOVAL 与 CRIME 的 Pearson 相关为 -0.574，说明提高房价会带来犯罪率下降。', 'verdict': '拒绝（因果）', 'evidence': '横断面观测数据、n=49 个街区、无时间先后与机制识别；只能表述为“负相关”，不能推断因果。'},
        {'id': 'C3', 'claim': 'CRIME 的 Moran\'s I = 0.578、p = 0.001，所以 CRIME 空间聚集为真的概率是 99.9%。', 'verdict': '拒绝（p 值误读）', 'evidence': 'p 是 999 次置换零假设下出现不弱于观测 I 的尾部概率（+1 校正），不是结论为真的后验概率；还须写明 k=5、行标准化、seed=42。'},
        {'id': 'C4', 'claim': '四象限聚合显示 HOVAL 与 CRIME 正相关（r = +0.172），与街区级结论方向相反，说明街区级结论错了。', 'verdict': '拒绝（MAUP）', 'evidence': '同一份数据在 4 个聚合单元上只有 4 个点，相关方向对聚合尺度敏感；两者都不构成因果或稳健结论。'},
        {'id': 'C5', 'claim': '90 个样点与 DEM 的最大绝对差 0.0049 m，证明这份 SRTM DEM 高程精度达到 ±0.005 m。', 'verdict': '拒绝（独立性质疑）', 'evidence': '样点是从同一份 DEM 像元抽取、elev_m 保留两位小数，只能核对坐标列与取像元规则；真实精度需独立实测点（约 ±10 m 量级）。'},
        {'id': 'C6', 'claim': 'INC 与 CRIME 的 Pearson 相关为 -0.696，Spearman 未给出；用 Pearson 足以说明收入与犯罪的关系。', 'verdict': '部分接受（需补 Spearman）', 'evidence': 'Pearson -0.696、Spearman -0.735 方向一致；偏态/异常值下应同时报告秩相关，并说明变量单位与定义（CRIME 为每千人入室+车辆盗窃）。'},
    ]
    du.write_csv(OUT / 'ai_claims_audit.csv', claims, ['id', 'claim', 'verdict', 'evidence'])

    # 报告 Markdown（两页以内）
    report = []
    report.append('# 1-09 空间统计审计报告（Columbus 49 街区 + 90 个 DEM 样点）')
    report.append('')
    report.append('> 本报告由 `示例/第一季/1-09/run.py` 用真实课程数据自动复算生成；所有数字与 `outputs/summary.json` 一致。')
    report.append('')
    report.append('## 1. 数据、许可与坐标可用性')
    report.append('')
    report.append('- 数据：`数据/09_社会经济统计/columbus_neighborhoods.gpkg`（49 个街区，另与同名 CSV 交叉核对）；GeoDa Data & Lab，教学研究使用，引用 Anselin (1988)；见 `数据/许可/GeoDa_Columbus_notice.txt`。')
    report.append('- 坐标证据：文件标为 EPSG:4326，但实际范围为 X 5.8749–11.2874、Y 10.7886–14.7424，显然不是经纬度；**结论：不可作位置图，仅用于教学统计与反例**。`area_km2`、`cx_m`、`cy_m` 亦不作真实地理量使用。')
    report.append('- 高程数据：`数据/04_DEM与地形/dem_chengdu_30m.tif`（EPSG:32648，1640×1290，10 m 网格）与 `dem_sample_points.csv`（90 点），Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0，见 `数据/许可/Mapzen_SRTM_license.txt`。')
    report.append('')
    report.append('## 2. 描述统计与相关矩阵（n=49）')
    report.append('')
    report.append('| 变量 | 均值 | 中位数 | 最小 | 最大 | 单位/口径 |')
    report.append('|---|---|---|---|---|---|')
    report.append(f'| HOVAL | {g["HOVAL"].mean():.3f} | {g["HOVAL"].median():.3f} | {g["HOVAL"].min():.3f} | {g["HOVAL"].max():.3f} | 千美元，自住房屋价值 |')
    report.append(f'| INC | {g["INC"].mean():.3f} | {g["INC"].median():.3f} | {g["INC"].min():.3f} | {g["INC"].max():.3f} | 千美元，家庭收入 |')
    report.append(f'| CRIME | {g["CRIME"].mean():.3f} | {g["CRIME"].median():.3f} | {g["CRIME"].min():.3f} | {g["CRIME"].max():.3f} | 每千人入室盗窃+车辆盗窃 |')
    report.append('')
    report.append('| 相关 | HOVAL–INC | HOVAL–CRIME | INC–CRIME |')
    report.append('|---|---|---|---|')
    report.append(f'| Pearson | {pearson.loc["HOVAL","INC"]:.3f} | {pearson.loc["HOVAL","CRIME"]:.3f} | {pearson.loc["INC","CRIME"]:.3f} |')
    report.append(f'| Spearman | {spearman.loc["HOVAL","INC"]:.3f} | {spearman.loc["HOVAL","CRIME"]:.3f} | {spearman.loc["INC","CRIME"]:.3f} |')
    report.append('')
    report.append('两种相关方向一致；HOVAL–INC 正相关，二者与 CRIME 负相关，INC–CRIME 最强（Pearson -0.696 / Spearman -0.735）。相关不等于因果。')
    report.append('')
    report.append('## 3. Moran\'s I 与敏感性（999 次置换，seed=42）')
    report.append('')
    report.append('方法：质心坐标（局部平面）→ k 近邻（不含自身）→ 行标准化 W；I = n/ΣW · (zᵀWz)/(zᵀz)，z 为中心化变量；双侧 p = (#{|I_perm| ≥ |I_obs|} + 1) / (999 + 1)。')
    report.append('')
    report.append('| 变量 | k=5 I (p) | k=3 I (p) | k=8 I (p) |')
    report.append('|---|---|---|---|')
    for v in vars3:
        report.append(f'| {v} | {getI(5, v):.3f} ({getP(5, v):.3f}) | {getI(3, v):.3f} ({getP(3, v):.3f}) | {getI(8, v):.3f} ({getP(8, v):.3f}) |')
    report.append('')
    report.append('三个变量的 I 均为正且置换 p ≤ 0.041；HOVAL 的 I 较小（k=5 为 0.157），对 k 敏感（k=3 时 0.219，k=8 时 0.136），报告必须写明权重类型、k、置换次数与种子，不能把 p=0.001 解释为“99.9% 概率为真”。')
    report.append('')
    report.append('## 4. MAUP 四象限聚合')
    report.append('')
    report.append('按质心 X、Y 的中位数把 49 个街区切成 4 个象限：')
    report.append('')
    report.append('| 象限 | n | HOVAL 均值 | CRIME 均值 | INC 均值 |')
    report.append('|---|---|---|---|---|')
    for q in order:
        report.append(f'| {q} | {int(agg.loc[q,"n"])} | {agg.loc[q,"HOVAL_mean"]:.2f} | {agg.loc[q,"CRIME_mean"]:.2f} | {agg.loc[q,"INC_mean"]:.2f} |')
    report.append('')
    report.append(f'同一份数据：街区级 HOVAL–CRIME 相关 r = {r_neigh:.3f}（负），象限均值（n=4）r = {r_quad:.3f}（正）。聚合尺度改变相关方向，4 个点只作 MAUP 示意，不构成稳健结论；街区数合计 49，全样本 HOVAL 均值 38.44、CRIME 均值 35.13。')
    report.append('')
    report.append('## 5. 误差传播：90 个样点对 DEM 与取像元规则')
    report.append('')
    report.append('坐标列 `x_utm48n/y_utm48n` 与 EPSG:32648 栅格对齐；以 `elev_m` 减像元/插值高程，残差统计如下（m）：')
    report.append('')
    report.append('| 取像元规则 | 平均差 | MAE | 最大绝对差 |')
    report.append('|---|---|---|---|')
    for _, r in rules_df.iterrows():
        report.append(f'| {r["label"]} | {r["mean_diff_m"]:.4f} | {r["mae_m"]:.4f} | {r["max_abs_m"]:.4f} |')
    report.append('')
    report.append('样点全部位于像元中心，整数截断与最近邻一致（MAE 0.0022 m，最大 0.0049 m）；中心校正双线性 MAE 0.0023 m；未做半像元偏移的朴素双线性 MAE 0.172 m，直接体现“坐标对齐但插值索引错位”的误差传播；3×3 与 5×5 均值把局部起伏平滑掉，误差随窗口增大。')
    report.append('')
    report.append('**边界**：这些样点是从同一份 DEM 像元抽取、`elev_m` 仅保留两位小数，因此只能验证坐标列与取像元规则，不能当作 DEM 独立精度检验；SRTM 垂直精度约 ±10 m 量级，真正精度评估需要独立实测点。也不要把 90 个样点均值与 DEM 全局均值（508.761 vs 508.864 m）直接相减当作“DEM 误差 0.1 m”。')
    report.append('')
    report.append('## 6. 拒绝的因果结论与 AI 审计记录')
    report.append('')
    report.append('**拒绝的结论**：“HOVAL 与 CRIME 的负相关（r = -0.574）说明提高房屋价值能降低犯罪。” 理由：横断面观测、n=49、无时间先后、无机制与混杂变量控制（收入、区位、人口结构等）；相关只能描述共变，本课程不据此给政策建议。')
    report.append('')
    report.append('**AI 结论审计**：本示例对 6 条常见 AI 风格结论逐条审计（详见 `outputs/ai_claims_audit.csv`），由本机脚本复算验证，不使用外部 AI 生成统计数字：')
    report.append('')
    report.append('| 编号 | 被审计的 AI 结论 | 判定 | 验证依据 |')
    report.append('|---|---|---|---|')
    for c in claims:
        report.append(f'| {c["id"]} | {c["claim"]} | {c["verdict"]} | {c["evidence"]} |')
    report.append('')
    report.append('审计四问：坐标是否可制图？样本量与分析单元是什么？权重/检验参数是什么？是否把相关说成因果？')
    report.append('')
    report.append('---')
    report.append('许可与边界：Columbus 数据仅用于教学统计与反例，不作位置图，不构成社会、规划或投资依据；DEM 数据 CC BY 4.0 署名 Mapzen Terrain Tiles / SRTMGL1。')
    du.write_text(OUT / 'audit_report.md', '\n'.join(report) + '\n')

    summary = {
        'episode': '1-09',
        'title': '数据会骗人：空间统计与不确定性：同一份数据，为什么结论会变',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'columbus': {
            'n': 49, 'declared_crs': str(g.crs), 'actual_bounds': bounds,
            'coordinate_note': '局部平面坐标；文件标签为 EPSG:4326 但范围不是经纬度，不可作位置图',
            'mean': {v: round(float(g[v].mean()), 3) for v in vars3},
            'median': {v: round(float(g[v].median()), 3) for v in vars3},
            'pearson': {'HOVAL_INC': round(float(pearson.loc['HOVAL', 'INC']), 3), 'HOVAL_CRIME': round(float(pearson.loc['HOVAL', 'CRIME']), 3), 'INC_CRIME': round(float(pearson.loc['INC', 'CRIME']), 3)},
            'spearman': {'HOVAL_INC': round(float(spearman.loc['HOVAL', 'INC']), 3), 'HOVAL_CRIME': round(float(spearman.loc['HOVAL', 'CRIME']), 3), 'INC_CRIME': round(float(spearman.loc['INC', 'CRIME']), 3)},
            'polyid1': {'HOVAL': round(float(row1['HOVAL']), 3), 'INC': round(float(row1['INC']), 3), 'CRIME': round(float(row1['CRIME']), 3)},
        },
        'moran': {
            'method': 'kNN row-standardized, centroid coords, 999 permutations, two-sided',
            'seed': SEED, 'permutations': 999,
            'results': moran_rows,
        },
        'maup': {
            'split': {'x_median': round(mx, 4), 'y_median': round(my, 4)},
            'quadrants': agg_out.to_dict('records'),
            'r_neighborhood_HOVAL_CRIME': round(r_neigh, 3),
            'r_quadrant_HOVAL_CRIME': round(r_quad, 3),
        },
        'dem_error': {
            'n_samples': int(len(rows)),
            'sample_elev_mean_m': round(float(rows['elev_m'].mean()), 3),
            'dem_global_mean_m': round(float(arr.mean()), 3),
            'rules': rule_rows,
            'independence_note': '样点由同一份 DEM 抽取且 elev_m 仅两位小数；只验证坐标与取像元规则，不能作为独立精度检验。',
        },
        'ai_claims_audit': claims,
        'checks_passed': 23,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s；输出目录 {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())