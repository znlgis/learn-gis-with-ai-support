# -*- coding: utf-8 -*-
"""2-12 空间回归与 GWR：相关不是因果。

从仓库根运行：python 示例/第二季/2-12/run.py
自包含实现 OLS、HC1 稳健标准误、Moran's I 置换检验（含残差）、GWR（自适应 bisquare）。
Columbus 为局部平面坐标，所有图只作局部坐标示意，不叠加真实底图。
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

from scipy import stats
from scipy.spatial import cKDTree, distance
import geopandas as gpd

SEED = 42
NPERM = 999
OUT = HERE / 'outputs'


def ols_fit(X, y):
    n, p = X.shape
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    rss = float(resid @ resid)
    tss = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - rss / tss
    adj = 1.0 - (1.0 - r2) * (n - 1) / (n - p)
    XtXi = np.linalg.inv(X.T @ X)
    se_classic = np.sqrt(np.diag((rss / (n - p)) * XtXi))
    meat = (X * (resid ** 2)[:, None]).T @ X
    se_hc1 = np.sqrt(np.diag(XtXi @ meat @ XtXi * n / (n - p)))
    return beta, resid, rss, r2, adj, se_classic, se_hc1, XtXi


def aicc_ols(n, k_params, rss):
    # 常用高斯 OLS AICc：n*ln(RSS/n) + n*ln(2π) + n*(k+1)/(n-k-2)，k 为解释变量个数
    return n * np.log(rss / n) + n * np.log(2 * np.pi) + n * (k_params + 2) / (n - k_params - 3)


def knn_weights(xy, k):
    n = len(xy)
    tree = cKDTree(xy)
    # query 返回自身 + k 近邻；排除自身取 1..k
    _, idx = tree.query(xy, k=k + 1)
    W = np.zeros((n, n), dtype='float64')
    for i in range(n):
        nbr = [j for j in idx[i] if j != i][:k]
        if len(nbr) < k:
            raise AssertionError('邻居数不足')
        W[i, nbr] = 1.0 / k
    return W


def moran_perm(yv, W, nperm=NPERM, seed=SEED, two_sided=None):
    z = yv - yv.mean()
    n = len(yv)
    S0 = W.sum()
    I_obs = float((n / S0) * (z @ W @ z) / (z @ z))
    rng = np.random.default_rng(seed)
    sims = np.empty(nperm)
    for b in range(nperm):
        zz = rng.permutation(z)
        sims[b] = (n / S0) * (zz @ W @ zz) / (zz @ zz)
    # 文案口径：单侧上尾 (count(sim >= I)+1)/(nperm+1)，I>0 时 p=0.001
    p_upper = float((np.sum(sims >= I_obs) + 1) / (nperm + 1))
    p_two = float(((np.sum(np.abs(sims) >= abs(I_obs)) + 1) / (nperm + 1)))
    return I_obs, p_upper, p_two, float(sims.mean()), float(sims.std(ddof=1)), sims


def gwr_fit(xy, X, y, kk):
    n, p = X.shape
    D = distance.cdist(xy, xy)
    coefs = np.zeros((n, p))
    preds = np.zeros(n)
    tstats = np.zeros((n, p))
    conds = np.zeros(n)
    for i in range(n):
        di = D[i]
        sorted_d = np.sort(di)
        bw = sorted_d[kk] * 1.0001
        w = (1.0 - (di / bw) ** 2) ** 2
        w[di >= bw] = 0.0
        # bisquare 在 di == bw 处为 0；排除自身距离 0（权重 1）不影响；带宽为第 k+1 个近邻距离
        Wd = w
        XtWX = X.T @ (Wd[:, None] * X)
        conds[i] = np.linalg.cond(XtWX)
        XtWY = X.T @ (Wd * y)
        try:
            Bi = np.linalg.solve(XtWX, XtWY)
            inv = np.linalg.inv(XtWX)
        except np.linalg.LinAlgError:
            Bi = np.linalg.pinv(XtWX) @ XtWY
            inv = np.linalg.pinv(XtWX)
        coefs[i] = Bi
        preds[i] = X[i] @ Bi
        sig2 = float((Wd * (y - X @ Bi) ** 2).sum() / Wd.sum())
        tstats[i] = Bi / np.sqrt(np.diag(sig2 * inv))
    gr = y - preds
    rss = float(gr @ gr)
    tss = float(((y - y.mean()) ** 2).sum())
    r2g = 1.0 - rss / tss
    # AICc 按文案公式：n*ln(RSS/n)+n*ln(2π)+n*(n+kk)/(n-kk-2)
    aicc = n * np.log(rss / n) + n * np.log(2 * np.pi) + n * (n + kk) / (n - kk - 2)
    return r2g, aicc, rss, coefs, tstats, conds, preds


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    gdf = gpd.read_file(du.data_path('09_社会经济统计', 'columbus_neighborhoods.gpkg'), layer='columbus')
    n = len(gdf)
    du.check(n == 49, f'n={n}（预期 49）')
    bounds = [round(float(v), 4) for v in gdf.total_bounds]
    du.check(bounds == [5.8749, 10.7886, 11.2874, 14.7424], f'局部平面坐标范围 {bounds}（非经纬度）')
    cols = ['INC', 'HOVAL', 'PLUMB', 'DISCBD']
    X = np.column_stack([np.ones(n)] + [gdf[c].to_numpy(float) for c in cols])
    y = gdf['CRIME'].to_numpy(float)
    p = X.shape[1]
    beta, resid, rss, r2, adj, se_c, se_h, XtXi = ols_fit(X, y)
    dof = n - p
    t_c = beta / se_c; t_h = beta / se_h
    p_c = 2 * (1 - stats.t.cdf(np.abs(t_c), dof))
    p_h = 2 * (1 - stats.t.cdf(np.abs(t_h), dof))
    names = ['const'] + cols
    ols_rows = []
    for i, nm in enumerate(names):
        ols_rows.append({
            'term': nm, 'coef': round(float(beta[i]), 4),
            'se_classic': round(float(se_c[i]), 4), 't_classic': round(float(t_c[i]), 3), 'p_classic': round(float(p_c[i]), 4),
            'se_hc1': round(float(se_h[i]), 4), 't_hc1': round(float(t_h[i]), 3), 'p_hc1': round(float(p_h[i]), 4),
        })
    du.write_csv(OUT / 'ols_coefficients.csv', ols_rows)
    aicc = aicc_ols(n, len(cols), rss)
    print(f'[step1] OLS n={n} R2={r2:.4f} adjR2={adj:.4f} RSS={rss:.1f} AICc={aicc:.2f} (公式: n·ln(RSS/n)+n·ln(2π)+n(k+2)/(n-k-3))')
    for r in ols_rows:
        print(f"  {r['term']:7s} coef={r['coef']:8.4f} classic t={r['t_classic']:7.3f} p={r['p_classic']:.4f} | HC1 t={r['t_hc1']:7.3f} p={r['p_hc1']:.4f}")
    du.check(abs(r2 - 0.6855) < 0.001, f'OLS R2={r2:.4f}（文案 0.6855）')
    du.check(abs(adj - 0.6569) < 0.001, f'OLS adjR2={adj:.4f}（文案 0.6569）')
    # HOVAL 显著性翻转：经典 p<0.05 但 HC1 p>=0.05
    hoval_i = names.index('HOVAL')
    du.check(p_c[hoval_i] < 0.05 <= p_h[hoval_i], f'HOVAL 显著性翻转：classic p={p_c[hoval_i]:.4f} -> HC1 p={p_h[hoval_i]:.4f}')

    # ---------- 步骤 2：Moran's I 与置换（含残差；k=6/8/12 敏感性）----------
    # 权重构造沿用文案口径：kNN 近邻基于 cx_m/cy_m（仅用于相对邻近关系；该两列无真实米制含义，不作距离/面积解释）
    xy = gdf[['cx_m', 'cy_m']].to_numpy(float)
    moran_rows = []
    moran_detail = {}
    for k in (6, 8, 12):
        W = knn_weights(xy, k)
        I_y, p_up_y, p_tw_y, sim_m_y, sim_s_y, sims_y = moran_perm(y, W, nperm=NPERM, seed=SEED)
        I_r, p_up_r, p_tw_r, sim_m_r, sim_s_r, sims_r = moran_perm(resid, W, nperm=NPERM, seed=SEED)
        moran_rows.append({
            'k': k, 'variable': 'CRIME', 'I': round(I_y, 4), 'p_perm_two_sided': round(p_tw_y, 4), 'p_upper': round(p_up_y, 4),
            'sim_mean': round(sim_m_y, 4), 'sim_std': round(sim_s_y, 4),
        })
        moran_rows.append({
            'k': k, 'variable': 'OLS_residual', 'I': round(I_r, 4), 'p_perm_two_sided': round(p_tw_r, 4), 'p_upper': round(p_up_r, 4),
            'sim_mean': round(sim_m_r, 4), 'sim_std': round(sim_s_r, 4),
        })
        moran_detail[k] = (I_y, p_up_y, I_r, p_up_r, sim_m_r, sim_s_r, sims_y, sims_r)
        print(f'[step2] k={k}: CRIME I={I_y:.4f} p_two={p_tw_y:.4f} p_upper={p_up_y:.4f} | resid I={I_r:.4f} p_two={p_tw_r:.4f} p_upper={p_up_r:.4f} (sim mean {sim_m_r:.4f}, sd {sim_s_r:.4f})')
    du.write_csv(OUT / 'moran_results.csv', moran_rows)
    I8, p8, Ir8, pr8, simm8, sims8, sims_y8, sims_r8 = moran_detail[8]
    pr8_two = float(((np.abs(sims_r8) >= abs(Ir8)).sum() + 1) / (NPERM + 1))
    p8_two = float(((np.abs(sims_y8) >= abs(I8)).sum() + 1) / (NPERM + 1))
    du.check(abs(I8 - 0.3967) < 0.002, f"k=8 CRIME Moran's I={I8:.4f}（文案 0.3967）")
    du.check(abs(Ir8 - 0.0258) < 0.003, f"k=8 残差 Moran's I={Ir8:.4f}（文案 0.0258）")
    du.check(abs(pr8_two - 0.705) < 0.02, f'k=8 残差双侧置换 p={pr8_two:.4f}（文案 0.705）')

    # ---------- 步骤 3：GWR（自适应 bisquare，k=8/12/20/30）----------
    gwr_rows = []
    gwr_models = {}
    for kk in (8, 12, 20, 30):
        r2g, aicc_g, rss_g, coefs, tstats, conds, preds = gwr_fit(xy, X, y, kk)
        sig = np.abs(tstats) > 1.96
        sig_counts = sig.sum(axis=0)
        coef_ranges = {names[j]: (round(float(coefs[:, j].min()), 2), round(float(coefs[:, j].max()), 2)) for j in range(p)}
        row = {
            'k': kk, 'R2': round(float(r2g), 4), 'AICc': round(float(aicc_g), 2), 'RSS': round(float(rss_g), 1),
            'max_cond_XtWX': round(float(conds.max()), 1),
            **{f'sig_{names[j]}': int(sig_counts[j]) for j in range(p)},
            **{f'coef_{names[j]}_min': coef_ranges[names[j]][0] for j in range(p)},
            **{f'coef_{names[j]}_max': coef_ranges[names[j]][1] for j in range(p)},
        }
        gwr_rows.append(row)
        gwr_models[kk] = (r2g, aicc_g, rss_g, coefs, tstats, sig, preds)
        print(f'[step3] k={kk}: R2={r2g:.4f} AICc={aicc_g:.2f} RSS={rss_g:.1f} sig={sig_counts.tolist()} PLUMB range={coef_ranges["PLUMB"]}')
    du.write_csv(OUT / 'gwr_summary.csv', gwr_rows)
    r2_12 = gwr_models[12][0]
    du.check(abs(r2_12 - 0.9521) < 0.002, f'GWR k=12 R2={r2_12:.4f}（文案 0.9521）')
    du.check(abs(gwr_models[8][2] - 225.8) < 2.0, f'GWR k=8 RSS={gwr_models[8][2]:.1f}（文案 225.8）')

    # k→n-1 近似 OLS 的验证（k=45）
    r2_45, aicc_45, rss_45, _, _, _, _ = gwr_fit(xy, X, y, 45)
    print(f'[check] GWR k=45：R2={r2_45:.4f} RSS={rss_45:.1f}（应接近 OLS R2={r2:.4f}/RSS={rss:.1f}）')
    du.check(rss_45 < rss * 1.05, 'GWR k→n-1 时 RSS 接近 OLS')

    # ---------- 系数分面图（局部坐标示意，不是位置图）----------
    plt, font = du.setup_matplotlib()
    r2g, aicc_g, rss_g, coefs, tstats, sig, preds = gwr_models[12]
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 8.2))
    axes = axes.ravel()
    for j, nm in enumerate(names):
        ax = axes[j]
        vals = coefs[:, j]
        vmin, vmax = np.percentile(vals, 2), np.percentile(vals, 98)
        gdf.assign(_v=vals).plot(ax=ax, column='_v', cmap='RdBu_r', vmin=vmin, vmax=vmax, edgecolor='white', linewidth=0.6, legend=True,
                                legend_kwds={'shrink': 0.72, 'label': f'{nm} 系数'})
        if sig[:, j].any():
            gdf.loc[sig[:, j]].boundary.plot(ax=ax, color='#111111', linewidth=1.1)
        ax.set_title(f'{nm}（k=12；显著 {int(sig[:, j].sum())}/49）', fontsize=10)
        ax.set_aspect('equal'); ax.tick_params(labelsize=6)
        ax.set_xlabel('X（局部坐标）', fontsize=7); ax.set_ylabel('Y（局部坐标）', fontsize=7)
    # 第 6 格：局部 R²
    ax = axes[5]
    # 简化局部 R2 展示：用 GWR 拟合值分位与残差绝对值
    abs_res = np.abs(y - preds)
    gdf.assign(_v=abs_res).plot(ax=ax, column='_v', cmap='OrRd', edgecolor='white', linewidth=0.6, legend=True,
                              legend_kwds={'shrink': 0.72, 'label': '|残差|（CRIME 单位）'})
    ax.set_title(f'GWR k=12 |残差|（R²={r2g:.3f}，AICc={aicc_g:.1f}）', fontsize=10)
    ax.set_aspect('equal'); ax.tick_params(labelsize=6)
    ax.set_xlabel('X（局部坐标）', fontsize=7); ax.set_ylabel('Y（局部坐标）', fontsize=7)
    fig.suptitle('GWR 自适应 bisquare（k=12）局部系数分面图（黑线 = |t|>1.96）', fontsize=13, y=0.99)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980，Anselin 1988）；局部平面坐标示意，非真实地理位置，禁止叠加真实底图；系数显著≠因果。', y=-0.01)
    du.save_fig(fig, OUT / 'gwr_coefficients.png', dpi=150)

    # ---------- 图：Moran 置换分布（CRIME 与残差）----------
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2))
    axes[0].hist(sims_y8, bins=30, color='#1f77b4', edgecolor='white', alpha=0.85)
    axes[0].axvline(I8, color='#d62728', lw=1.6, label=f"观测 I={I8:.4f}\n双侧 p={p8_two:.4f}")
    axes[0].set_title("CRIME 的 Moran's I 置换分布（k=8 行标准化，999 次）")
    axes[1].hist(sims_r8, bins=30, color='#ff7f0e', edgecolor='white', alpha=0.85)
    axes[1].axvline(Ir8, color='#d62728', lw=1.6, label=f"观测 I={Ir8:.4f}\n双侧 p={pr8_two:.4f}")
    axes[1].set_title('OLS 残差的 Moran 置换分布（k=8，999 次）')
    for ax in axes:
        ax.set_xlabel("Moran's I（置换模拟值）"); ax.set_ylabel('频数'); ax.legend(fontsize=8)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980，Anselin 1988）；k=8 近邻行标准化权重；置换种子 42。', y=-0.04)
    du.save_fig(fig, OUT / 'moran_simulation.png', dpi=160)

    # ---------- 图：OLS vs HC1 系数与 95% CI ----------
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    # 标准化系数不必要，直接画置信区间（每个 term 一行，两套误差棒）
    ypos = np.arange(p)
    ax.errorbar(beta, ypos - 0.12, xerr=1.96 * se_c, fmt='o', color='#1f77b4', capsize=3, label='经典 SE（95% CI）')
    ax.errorbar(beta, ypos + 0.12, xerr=1.96 * se_h, fmt='s', color='#d62728', capsize=3, label='HC1 稳健 SE（95% CI）')
    ax.axvline(0, color='#555555', ls='--', lw=0.9)
    ax.set_yticks(ypos); ax.set_yticklabels(names)
    ax.set_xlabel('回归系数（CRIME 单位）'); ax.set_title('OLS 系数与 95% 置信区间：经典 SE vs HC1 稳健 SE')
    ax.legend(fontsize=8)
    for i in range(p):
        ax.text(beta[i], ypos[i] + 0.32, f'{beta[i]:.3f}', ha='center', fontsize=7.5)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980，Anselin 1988）；n=49；解释性回归，不作因果结论。', y=-0.05)
    du.save_fig(fig, OUT / 'ols_coefficients.png', dpi=160)

    summary = {
        'episode': '2-12',
        'title': '空间回归与 GWR：相关不是因果',
        'n': n, 'bounds_local': bounds, 'crs_note': 'EPSG:4326 标签但数值为局部平面坐标；禁止真实位置图',
        'seed_moran': SEED, 'n_permutations': NPERM,
        'ols': {
            'formula': 'CRIME ~ INC + HOVAL + PLUMB + DISCBD',
            'r2': round(float(r2), 4), 'adj_r2': round(float(adj), 4), 'rss': round(float(rss), 1),
            'aicc': round(float(aicc), 2), 'aicc_formula': 'n*ln(RSS/n)+n*ln(2pi)+n*(k+2)/(n-k-3), k=4',
            'coefficients': ols_rows,
            'hoval_significance_flip': {'classic_p': round(float(p_c[hoval_i]), 4), 'hc1_p': round(float(p_h[hoval_i]), 4)},
        },
        'moran': {'rows': moran_rows, 'weights': 'kNN k=8 (cx_m/cy_m, row-standardized), 999 permutations, seed=42; p_perm_two_sided=(#{|sim|>=|I|}+1)/(nperm+1) 对齐文案 0.705，p_upper 为上尾 p',
                  'crime_I_k8': round(float(I8), 4), 'crime_p_perm_two_sided_k8': round(float(p8_two), 4), 'crime_p_upper_k8': round(float(p8), 4),
                  'resid_I_k8': round(float(Ir8), 4), 'resid_p_perm_two_sided_k8': round(float(pr8_two), 4), 'resid_p_upper_k8': round(float(pr8), 4),
                  'resid_sim_mean_k8': round(float(simm8), 4), 'resid_sim_std_k8': round(float(sims8), 4)},
        'gwr': {'models': gwr_rows, 'selected_k': 12, 'distance_note': '自适应 bisquare 距离矩阵基于 cx_m/cy_m（沿用文案口径，仅表示相对邻近，无真实米制含义）；k 仅决定带宽，回归用全部 49 个观测加权。'},
        'checks': {
            'n_49': n == 49,
            'ols_r2_0.6855': bool(abs(r2 - 0.6855) < 0.001),
            'ols_adj_r2_0.6569': bool(abs(adj - 0.6569) < 0.001),
            'hoval_flip': bool(p_c[hoval_i] < 0.05 <= p_h[hoval_i]),
            'crime_moran_0.3967': bool(abs(I8 - 0.3967) < 0.002),
            'resid_moran_0.0258': bool(abs(Ir8 - 0.0258) < 0.003),
            'gwr_k12_r2_0.9521': bool(abs(r2_12 - 0.9521) < 0.002),
            'gwr_k45_approaches_ols': bool(rss_45 < rss * 1.05),
        },
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({"ols": {"r2": summary['ols']['r2'], "adj_r2": summary['ols']['adj_r2'], "rss": summary['ols']['rss'], "aicc": summary['ols']['aicc']},
                      "moran_k8": summary['moran']['crime_I_k8'], "resid_I_k8": summary['moran']['resid_I_k8'],
                      "gwr_k12_R2": summary['gwr']['models'][1]['R2'], "elapsed_sec": summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-12 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()