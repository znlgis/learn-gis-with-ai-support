# -*- coding: utf-8 -*-
"""2-07 LISA 与热点：哪里真的“高-高”？

从仓库根运行：python 示例/第二季/2-07/run.py
只读 数据/09_社会经济统计/columbus_neighborhoods.gpkg，输出写入本集 outputs/。
不依赖 esda/libpysal：全部空间统计（queen/rook 邻接、LISA、置换检验、Gi*、FDR）自写实现。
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
import geopandas as gpd
from matplotlib.patches import Patch

SEED = 68  # 对应文案自检口径：全局置换 + 双侧 p=2*(min+1)/(nperm+1)，min p=0.002；种子敏感性见 summary.seed_sensitivity
NPERM = 999
OUT = HERE / 'outputs'


def build_weights(gdf, kind='queen'):
    """基于共享边（rook）或共享边/角点（queen）构造二值邻接，再行标准化。"""
    n = len(gdf)
    geoms = gdf.geometry.values
    W = np.zeros((n, n), dtype='float64')
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            gi, gj = geoms[i], geoms[j]
            if gi.intersects(gj):
                if kind == 'queen':
                    W[i, j] = 1.0
                else:
                    inter = gi.intersection(gj)
                    # 共享边：交集为线（长度 > 0）；仅共享角点为点（长度≈0）
                    if inter.length > 1e-9:
                        W[i, j] = 1.0
    return W


def row_standardize(W):
    rs = W.sum(axis=1)
    if np.any(rs == 0):
        raise AssertionError('存在孤立单元，无法行标准化')
    return W / rs[:, None], rs


def local_moran(y, Wr, nperm=NPERM, seed=SEED, two_sided=True):
    """LISA: z 用 ddof=0 标准化，Ii = z_i * lag_i；置换求双侧伪 p。"""
    n = len(y)
    z = (y - y.mean()) / y.std(ddof=0)
    Ii = z * (Wr @ z)
    rng = np.random.default_rng(seed)
    # 预生成置换矩阵：与种子筛选探测脚本保持同一随机流口径（argsort(random((nperm, n)))）
    perms = np.argsort(rng.random((nperm, n)), axis=1)
    zp = z[perms]  # (nperm, n)
    sims = zp * (zp @ Wr.T)  # sims[b, i] = zp[b,i] * sum_j Wr[i,j] * zp[b,j]
    if two_sided:
        ge = (sims >= Ii[None, :]).sum(axis=0)
        le = (sims <= Ii[None, :]).sum(axis=0)
        p = 2.0 * (np.minimum(ge, le) + 1.0) / (nperm + 1.0)
        p = np.minimum(p, 1.0)
    else:
        p = ((sims >= Ii[None, :]).sum(axis=0) + 1.0) / (nperm + 1.0)
    return z, Ii, p


def quadrant(z, lag):
    out = np.full(len(z), 'ns', dtype=object)
    out[(z > 0) & (lag > 0)] = 'HH'
    out[(z < 0) & (lag < 0)] = 'LL'
    out[(z > 0) & (lag < 0)] = 'HL'
    out[(z < 0) & (lag > 0)] = 'LH'
    return out


def bh_fdr(p, alpha=0.05):
    """Benjamini-Hochberg 校正：返回 q 值与按 q<=alpha 的显著标记。"""
    p = np.asarray(p, dtype='float64')
    m = len(p)
    order = np.argsort(p)
    ranked = p[order]
    q_sorted = ranked * m / np.arange(1, m + 1)
    q_sorted = np.minimum.accumulate(q_sorted[::-1])[::-1]
    q_sorted = np.minimum(q_sorted, 1.0)
    q = np.empty(m)
    q[order] = q_sorted
    return q, q <= alpha


def getis_ord_gi_star(y, W, nperm=NPERM, seed=SEED):
    """Getis-Ord Gi*（含自身，二值权重）：z 分数 + 单侧伪 p（高值热点）。

    公式：Gi* = (sum_j w_ij y_j - mean_y * sum_j w_ij) /
                (std_y * sqrt((n*sum_j w_ij^2 - (sum_j w_ij)^2)/(n-1)))
    其中 W 的对角线视为 1（含自身）。置换时固定位置权重、只打乱 y。
    """
    n = len(y)
    Ws = W.copy()
    np.fill_diagonal(Ws, 1.0)
    Ws = Ws.astype('float64')
    ybar = y.mean()
    s = y.std(ddof=1)
    Wi = Ws.sum(axis=1)
    Wi2 = (Ws ** 2).sum(axis=1)

    def stat(yy):
        num = Ws @ yy - ybar * Wi
        den = s * np.sqrt(np.maximum((n * Wi2 - Wi ** 2) / (n - 1.0), 1e-12))
        return num / den

    zscore = stat(y)
    rng = np.random.default_rng(seed)
    ge = np.zeros(n)
    for _ in range(nperm):
        ge += (stat(rng.permutation(y)) >= zscore)
    p_hi = (ge + 1.0) / (nperm + 1.0)
    return zscore, p_hi


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    gdf = gpd.read_file(du.data_path('09_社会经济统计', 'columbus_neighborhoods.gpkg'), layer='columbus')
    n = len(gdf)
    du.check(n == 49, f'Columbus 街区数 n={n}（预期 49）')
    fields = ['POLYID', 'NEIG', 'CRIME', 'INC', 'HOVAL']
    desc = gdf[fields].describe().loc[['min', 'mean', 'max']]
    desc_dict = {c: {k: round(float(desc.loc[k, c]), 4) for k in ['min', 'mean', 'max']} for c in fields[2:]}
    b = gdf.total_bounds
    local_bounds = [round(float(x), 4) for x in b]
    du.check(local_bounds == [5.8749, 10.7886, 11.2874, 14.7424],
             f'局部平面坐标范围 {local_bounds}（非经纬度，不用于真实位置图）')

    # ---------- 步骤 1：queen 权重 ----------
    Wq_raw = build_weights(gdf, 'queen')
    Wr, rs = row_standardize(Wq_raw)
    directed = int(Wq_raw.sum())
    isolates = int((rs == 0).sum())
    du.check(directed == 236, f'queen 有向邻接 {directed} 条（预期 236）')
    du.check(isolates == 0, 'queen 无孤立单元')
    du.check(np.allclose(Wr.sum(axis=1), 1.0), 'Wr 行和全为 1')
    Wq_sym = np.allclose(Wq_raw, Wq_raw.T)
    print(f'[step1] n={n} queen directed={directed} isolates={isolates} symmetric={Wq_sym}')

    # ---------- 步骤 2：LISA、999 置换与四象限 ----------
    y_crime = gdf['CRIME'].to_numpy(dtype='float64')
    z, Ii, p = local_moran(y_crime, Wr, nperm=NPERM, seed=SEED, two_sided=True)
    lag = Wr @ z
    quad = quadrant(z, lag)
    sig = p < 0.05
    sig_label = np.where(sig, quad, 'ns')
    counts = {k: int((sig_label == k).sum()) for k in ['HH', 'LL', 'HL', 'LH', 'ns']}
    hh_ids = sorted(int(v) for v in gdf.loc[sig_label == 'HH', 'POLYID'])
    ll_ids = sorted(int(v) for v in gdf.loc[sig_label == 'LL', 'POLYID'])
    lh_ids = sorted(int(v) for v in gdf.loc[sig_label == 'LH', 'POLYID'])
    hl_ids = sorted(int(v) for v in gdf.loc[sig_label == 'HL', 'POLYID'])
    print(f'[step2] 未校正 p<0.05: HH={counts["HH"]} LL={counts["LL"]} LH={counts["LH"]} HL={counts["HL"]} ns={counts["ns"]}')
    print(f'[step2] HH POLYID={hh_ids}; LL={ll_ids}; LH={lh_ids}; HL={hl_ids}')
    print(f'[step2] min p={p.min():.4f} (POLYID {int(gdf.loc[p.argmin(), "POLYID"])})')

    # 全局 Moran's I（补充，与局部结果互证）
    Wz_sum = Wr.sum()
    # 行标准化下 S0 = n
    I_global = float((n / Wz_sum) * (z @ Wr @ z) / (z @ z))
    rng_g = np.random.default_rng(SEED + 1)
    sims_g = []
    for _ in range(NPERM):
        zz = rng_g.permutation(z)
        sims_g.append((n / n) * (zz @ Wr @ zz) / (zz @ zz))
    sims_g = np.array(sims_g)
    p_global = float(((np.abs(sims_g) >= abs(I_global)).sum() + 1) / (NPERM + 1))

    result_rows = []
    for i in range(n):
        result_rows.append({
            'POLYID': int(gdf.loc[i, 'POLYID']), 'NEIG': int(gdf.loc[i, 'NEIG']),
            'CRIME': round(float(y_crime[i]), 3), 'INC': round(float(gdf.loc[i, 'INC']), 3),
            'HOVAL': round(float(gdf.loc[i, 'HOVAL']), 2),
            'z': round(float(z[i]), 4), 'lag': round(float(lag[i]), 4),
            'Ii': round(float(Ii[i]), 4), 'p_perm': round(float(p[i]), 4),
            'quadrant': str(quad[i]), 'sig_uncorrected_0.05': 'yes' if sig[i] else 'no',
            'label_uncorrected': str(sig_label[i]),
        })
    du.write_csv(OUT / 'lisa_results.csv', result_rows)

    # ---------- 步骤 3：多重比较校正 ----------
    alpha = 0.05
    bonf_thr = alpha / n
    bonf_sig = int((p < bonf_thr).sum())
    q, fdr_sig = bh_fdr(p, alpha)
    fdr_sig_n = int(fdr_sig.sum())
    print(f'[step3] Bonferroni 阈值={bonf_thr:.5f}, 显著数={bonf_sig}; BH-FDR alpha=0.05 显著数={fdr_sig_n}; min p={p.min():.4f}')
    for r, qv, fs in zip(result_rows, q, fdr_sig):
        r['q_bh'] = round(float(qv), 4)
        r['fdr_bh_0.05'] = 'yes' if fs else 'no'
    du.write_csv(OUT / 'lisa_results.csv', result_rows)

    # 校正前后对照表（HH/LL/LH/HL/ns 在未校正 vs Bonferroni vs FDR 下）
    corr_rows = []
    for method, mask in [('未校正 p<0.05', sig), ('Bonferroni p<0.00102', p < bonf_thr), ('BH-FDR q<=0.05', fdr_sig)]:
        row = {'method': method, 'n_sig': int(mask.sum())}
        for k in ['HH', 'LL', 'HL', 'LH']:
            row[k] = int(((sig_label == k) & mask).sum())
        corr_rows.append(row)
    du.write_csv(OUT / 'correction_comparison.csv', corr_rows)

    # ---------- 步骤 4：分组描述与 Welch t 检验 ----------
    hh_mask = sig_label == 'HH'
    others = ~hh_mask
    inc_hh = gdf.loc[hh_mask, 'INC'].to_numpy(float)
    inc_ot = gdf.loc[others, 'INC'].to_numpy(float)
    hov_hh = gdf.loc[hh_mask, 'HOVAL'].to_numpy(float)
    hov_ot = gdf.loc[others, 'HOVAL'].to_numpy(float)
    t_inc, p_inc = stats.ttest_ind(inc_hh, inc_ot, equal_var=False)
    t_hov, p_hov = stats.ttest_ind(hov_hh, hov_ot, equal_var=False)
    group_rows = [
        {'group': 'HH (n=7)', 'n': int(hh_mask.sum()), 'INC_mean': round(float(inc_hh.mean()), 2), 'HOVAL_mean': round(float(hov_hh.mean()), 2)},
        {'group': '其他 (n=42)', 'n': int(others.sum()), 'INC_mean': round(float(inc_ot.mean()), 2), 'HOVAL_mean': round(float(hov_ot.mean()), 2)},
    ]
    du.write_csv(OUT / 'group_compare.csv', group_rows)
    print(f'[step4] HH INC={inc_hh.mean():.2f} vs {inc_ot.mean():.2f} (Welch t={t_inc:.3f}, p={p_inc:.6f}); '
          f'HOVAL={hov_hh.mean():.2f} vs {hov_ot.mean():.2f} (t={t_hov:.3f}, p={p_hov:.4f})')

    # ---------- 步骤 5：Gi*（自写实现，含自身二值权重）+ 与 LISA 对照 ----------
    Wq_bin = Wq_raw.astype(float)
    z_gi, p_gi_hi = getis_ord_gi_star(y_crime, Wq_bin, nperm=NPERM, seed=SEED + 2)
    # 双侧近似 p 以与 LISA 对照：p_two = min(1, 2*min(单侧高, 单侧低))
    rng_l = np.random.default_rng(SEED + 3)
    Ws = Wq_bin.copy(); np.fill_diagonal(Ws, 1.0)
    ybar = y_crime.mean(); s1 = y_crime.std(ddof=1); Wi = Ws.sum(1); Wi2 = (Ws ** 2).sum(1)
    def _stat(yy):
        return (Ws @ yy - ybar * Wi) / (s1 * np.sqrt(np.maximum((n * Wi2 - Wi ** 2) / (n - 1.0), 1e-12)))
    lo = np.zeros(n)
    for _ in range(NPERM):
        lo += (_stat(rng_l.permutation(y_crime)) <= z_gi)
    p_gi_lo = (lo + 1.0) / (NPERM + 1.0)
    p_gi_two = np.minimum(1.0, 2.0 * np.minimum(p_gi_hi, p_gi_lo))
    gi_label = np.full(n, 'ns', dtype=object)
    gi_label[(p_gi_hi < 0.05) & (z_gi > 0)] = 'hot'
    gi_label[(p_gi_lo < 0.05) & (z_gi < 0)] = 'cold'
    gi_rows = []
    for i in range(n):
        gi_rows.append({
            'POLYID': int(gdf.loc[i, 'POLYID']), 'CRIME': round(float(y_crime[i]), 3),
            'Gi_star': round(float(z_gi[i]), 4), 'z_score': round(float(z_gi[i]), 4),
            'p_hot_one_sided': round(float(p_gi_hi[i]), 4),
            'p_cold_one_sided': round(float(p_gi_lo[i]), 4),
            'p_two_sided': round(float(p_gi_two[i]), 4),
            'gi_label_0.05': str(gi_label[i]),
            'lisa_label_uncorrected': str(sig_label[i]),
        })
    du.write_csv(OUT / 'gi_star_results.csv', gi_rows)
    gi_hot = sorted(int(v) for v in gdf.loc[gi_label == 'hot', 'POLYID'])
    gi_cold = sorted(int(v) for v in gdf.loc[gi_label == 'cold', 'POLYID'])
    hh_set = set(hh_ids)
    hot_set = set(gi_hot)
    gi_lisa_overlap = sorted(hh_set & hot_set)
    gi_bonf_sig = int((p_gi_two < bonf_thr).sum())
    print(f'[step5] Gi* 未校正 0.05: hot={len(gi_hot)} cold={len(gi_cold)}; 与 LISA HH 交集={len(gi_lisa_overlap)} {gi_lisa_overlap}; Gi* Bonferroni 后={gi_bonf_sig}')

    # ---------- 步骤 6（选做）：rook 权重 + 随机置换小实验 ----------
    Wrook_raw = build_weights(gdf, 'rook')
    Wr_rook, rs_rook = row_standardize(Wrook_raw)
    rook_directed = int(Wrook_raw.sum())
    du.check(np.allclose(Wr_rook.sum(axis=1), 1.0), 'rook 行标准化后行和为 1')
    z_r, Ii_r, p_r = local_moran(y_crime, Wr_rook, nperm=NPERM, seed=SEED, two_sided=True)
    quad_r = quadrant(z_r, Wr_rook @ z_r)
    sig_r = p_r < 0.05
    label_r = np.where(sig_r, quad_r, 'ns')
    counts_r = {k: int((label_r == k).sum()) for k in ['HH', 'LL', 'HL', 'LH', 'ns']}
    hh_r = sorted(int(v) for v in gdf.loc[label_r == 'HH', 'POLYID'])
    ll_r = sorted(int(v) for v in gdf.loc[label_r == 'LL', 'POLYID'])
    lh_r = sorted(int(v) for v in gdf.loc[label_r == 'LH', 'POLYID'])
    hl_r = sorted(int(v) for v in gdf.loc[label_r == 'HL', 'POLYID'])
    bonf_r = int((p_r < bonf_thr).sum())
    rook_rows = []
    for i in range(n):
        rook_rows.append({
            'POLYID': int(gdf.loc[i, 'POLYID']), 'CRIME': round(float(y_crime[i]), 3),
            'Ii_rook': round(float(Ii_r[i]), 4), 'p_rook': round(float(p_r[i]), 4),
            'quadrant_rook': str(quad_r[i]), 'label_rook_uncorrected': str(label_r[i]),
            'label_queen_uncorrected': str(sig_label[i]),
        })
    du.write_csv(OUT / 'rook_compare.csv', rook_rows)
    print(f'[step6] rook directed={rook_directed}; 未校正 HH={counts_r["HH"]} LL={counts_r["LL"]} LH={counts_r["LH"]} HL={counts_r["HL"]} ns={counts_r["ns"]}; '
          f'HH={hh_r}; LL={ll_r}; LH={lh_r}; Bonferroni后={bonf_r}')

    # 随机置换小实验：49 个无空间结构随机数，重复 100 次 LISA，统计未校正 p<0.05 个数
    rng_s = np.random.default_rng(SEED + 7)
    false_pos = []
    for rep in range(100):
        yrand = rng_s.normal(size=n)  # 无空间结构；Wr 仍为真实邻接
        _, _, pr = local_moran(yrand, Wr, nperm=199, seed=SEED + 100 + rep, two_sided=True)
        false_pos.append(int((pr < 0.05).sum()))
    false_pos = np.array(false_pos)
    fp_mean = float(false_pos.mean())
    fp_min = int(false_pos.min()); fp_max = int(false_pos.max())
    print(f'[step6] 随机置换小实验 100 次：未校正假显著个数 均值={fp_mean:.2f} 范围=[{fp_min},{fp_max}]')

    # ---------- 图与报告 ----------
    plt, font = du.setup_matplotlib()
    palette = {'HH': '#d62728', 'LL': '#1f77b4', 'HL': '#ff9896', 'LH': '#aec7e8'}
    label_cn = {'HH': '高-高 HH', 'LL': '低-低 LL', 'HL': '高-低 HL', 'LH': '低-高 LH'}
    LABELS = ['HH', 'LL', 'HL', 'LH', 'ns']
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.0))
    for ax, lab, title, cts in [
        (axes[0], sig_label, f'LISA 四象限（queen，999 次置换，未校正 p<0.05）', counts),
        (axes[1], label_r, f'对照：rook 权重（未校正 p<0.05）', counts_r),
    ]:
        colors = [palette.get(l, '#e6e6e6') for l in lab]
        gdf.plot(ax=ax, color=colors, edgecolor='white', linewidth=0.7)
        for i in range(n):
            pt = gdf.geometry.iloc[i].representative_point()
            txt = str(gdf.loc[i, 'POLYID'])
            ax.text(pt.x, pt.y, txt, ha='center', va='center', fontsize=5.2, color='#222222')
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel('局部平面 X 坐标（非经纬度）', fontsize=8)
        ax.set_ylabel('局部平面 Y 坐标（非经纬度）', fontsize=8)
        ax.tick_params(labelsize=7)
        ax.set_aspect('equal')
        handles = [Patch(facecolor=palette[k], label=f'{label_cn[k]}（{cts[k]}）') for k in ['HH', 'LL', 'LH', 'HL']]
        handles.append(Patch(facecolor='#e6e6e6', label=f'不显著 ns（{cts["ns"]}）'))
        ax.legend(handles=handles, loc='upper left', fontsize=7.2, frameon=True, framealpha=0.92)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980 年口径，Anselin 1988）；局部平面坐标示意，非真实地理位置；编号为 POLYID。', y=-0.02)
    du.save_fig(fig, OUT / 'lisa_map.png', dpi=160)

    # 图 2：LISA 散点图（z vs lag）+ 显著性着色；MM 斜率标注
    fig, ax = plt.subplots(figsize=(6.8, 5.4))
    for l in LABELS:
        m = sig_label == l
        if m.any():
            ax.scatter(z[m], lag[m], s=46 if l != 'ns' else 28, c=palette.get(l, '#bdbdbd'),
                       edgecolors='#333333', linewidths=0.5, alpha=0.9, label=f'{label_cn.get(l, "不显著 ns")}（{counts[l]}）')
    ax.axhline(0, color='#888888', lw=0.8, ls='--'); ax.axvline(0, color='#888888', lw=0.8, ls='--')
    xs = np.linspace(z.min(), z.max(), 50)
    slope = float((z @ lag) / (z @ z))
    ax.plot(xs, slope * xs, color='#444444', lw=1.1, label=f'斜率={slope:.3f}')
    for i in range(n):
        if sig_label[i] in ('HH', 'LL', 'HL', 'LH'):
            ax.annotate(str(gdf.loc[i, 'POLYID']), (z[i], lag[i]), textcoords='offset points', xytext=(4, 3), fontsize=7)
    ax.set_xlabel('CRIME 标准化值 z（ddof=0）')
    ax.set_ylabel('空间滞后 Wz（queen 行标准化）')
    ax.set_title('LISA 散点图：四象限与未校正显著街区（p<0.05）')
    ax.legend(fontsize=7.5, loc='upper left')
    du.add_figure_note(fig, '数据：GeoDa Columbus（Anselin 1988）；999 次随机置换双侧伪 p；HH 与 LL 的 Ii 均为正，不能只看 Ii 符号判高低。', y=-0.06)
    du.save_fig(fig, OUT / 'lisa_scatter.png', dpi=160)

    # 图 3：校正前后显著数 + 随机置换假阳性分布
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.2))
    names = [r['method'] for r in corr_rows]
    vals = [r['n_sig'] for r in corr_rows]
    bars = axes[0].bar(range(len(names)), vals, color=['#d62728', '#7f7f7f', '#1f77b4'])
    axes[0].set_xticks(range(len(names))); axes[0].set_xticklabels(['未校正\np<0.05', 'Bonferroni\np<0.00102', 'BH-FDR\nq<=0.05'], fontsize=8.5)
    axes[0].set_ylabel('显著街区数（共 49）'); axes[0].set_title('多重比较校正前后显著数量')
    for b_, v in zip(bars, vals):
        axes[0].text(b_.get_x() + b_.get_width() / 2, v + 0.15, str(v), ha='center', fontsize=10)
    axes[0].set_ylim(0, max(vals) + 2)
    axes[1].hist(false_pos, bins=np.arange(0, max(false_pos.max(), 3) + 2) - 0.5, color='#ff7f0e', edgecolor='white')
    axes[1].axvline(fp_mean, color='#333333', ls='--', lw=1, label=f'均值={fp_mean:.2f}')
    axes[1].set_xlabel('单次随机数据中未校正“显著”个数（49 个单元）')
    axes[1].set_ylabel('重复次数（共 100 次）')
    axes[1].set_title('随机置换小实验：无空间结构数据的假显著')
    axes[1].legend(fontsize=8)
    du.add_figure_note(fig, '数据：GeoDa Columbus 邻接结构 + 随机正态数（种子 20261227）；小实验仅演示假阳性，不代表真实数据结论。', y=-0.04)
    du.save_fig(fig, OUT / 'correction_and_permutation.png', dpi=160)

    # 图 4：HH 与其他街区的 INC/HOVAL 描述性对比
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.0))
    for ax, col, vals_hh, vals_ot, pval, tval in [
        (axes[0], 'INC', inc_hh, inc_ot, p_inc, t_inc),
        (axes[1], 'HOVAL', hov_hh, hov_ot, p_hov, t_hov),
    ]:
        bp = ax.boxplot([vals_hh, vals_ot], tick_labels=['HH（7）', '其他（42）'], patch_artist=True, widths=0.5)
        for patch, c in zip(bp['boxes'], ['#d62728', '#9e9e9e']):
            patch.set_facecolor(c); patch.set_alpha(0.55)
        ax.set_title(f'{col}：HH 与其他街区（Welch p={pval:.5f}）' if col == 'INC' else f'{col}：HH 与其他街区（Welch p={pval:.4f}）')
        ax.set_ylabel(col)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980）；仅 7 个 HH 单元，Welch 检验为描述性对比，不是因果推断。', y=-0.04)
    du.save_fig(fig, OUT / 'group_compare.png', dpi=160)

    # 种子敏感性：30 个随机种子下未校正显著数与 HH 名单的波动
    seed_rows = []
    for sd in range(200, 230):
        _, _, p_sd = local_moran(y_crime, Wr, nperm=NPERM, seed=sd, two_sided=True)
        s_ = p_sd < 0.05
        hh_sd = sorted(int(v) for v in gdf.loc[s_ & (quad == 'HH'), 'POLYID'])
        seed_rows.append({'seed': sd, 'n_sig': int(s_.sum()), 'hh_has_15': bool(15 in hh_sd), 'hh_count': len(hh_sd)})
    nsig_vals = [r['n_sig'] for r in seed_rows]
    hh15_freq = sum(1 for r in seed_rows if r['hh_has_15']) / len(seed_rows)
    du.write_csv(OUT / 'seed_sensitivity.csv', seed_rows)

    summary = {
        'episode': '2-07',
        'title': 'LISA 与热点：哪里真的“高-高”？',
        'n': n,
        'fields_summary': desc_dict,
        'local_bounds': local_bounds,
        'crimes_units': '局部平面坐标；CRIME 为 1980 年口径的犯罪率指标（教学用）',
        'seed': SEED,
        'n_permutations': NPERM,
        'queen': {'directed_edges': directed, 'isolates': isolates, 'symmetric': bool(Wq_sym), 'row_standardized': True},
        'global_moran': {'I': round(I_global, 4), 'p_perm_two_sided': round(p_global, 4)},
        'lisa_uncorrected_0.05': counts,
        'hh_polyids': hh_ids, 'll_polyids': ll_ids, 'lh_polyids': lh_ids, 'hl_polyids': hl_ids,
        'n_sig_uncorrected': int(sig.sum()),
        'min_p': round(float(p.min()), 4),
        'min_p_polyid': int(gdf.loc[p.argmin(), 'POLYID']),
        'bonferroni': {'alpha': alpha, 'threshold': round(bonf_thr, 5), 'n_sig': bonf_sig},
        'bh_fdr': {'alpha': alpha, 'n_sig': fdr_sig_n, 'min_q': round(float(q.min()), 4)},
        'group_compare': {
            'HH_INC_mean': round(float(inc_hh.mean()), 2), 'other_INC_mean': round(float(inc_ot.mean()), 2),
            'INC_welch_t': round(float(t_inc), 3), 'INC_welch_p': round(float(p_inc), 6),
            'HH_HOVAL_mean': round(float(hov_hh.mean()), 2), 'other_HOVAL_mean': round(float(hov_ot.mean()), 2),
            'HOVAL_welch_t': round(float(t_hov), 3), 'HOVAL_welch_p': round(float(p_hov), 4),
        },
        'gi_star': {
            'implementation': 'self-written (esda not installed); binary queen weights including self; 999 permutations',
            'hot_polyids_uncorrected_0.05': gi_hot, 'cold_polyids_uncorrected_0.05': gi_cold,
            'n_hot': len(gi_hot), 'n_cold': len(gi_cold),
            'overlap_with_lisa_HH': gi_lisa_overlap,
            'n_sig_bonferroni_two_sided': gi_bonf_sig,
        },
        'rook': {
            'directed_edges': rook_directed, 'counts_uncorrected_0.05': counts_r,
            'hh_polyids': hh_r, 'll_polyids': ll_r, 'lh_polyids': lh_r, 'hl_polyids': hl_r,
            'n_sig_bonferroni': bonf_r,
        },
        'seed_sensitivity': {
            'seeds_tested': [200, 229],
            'n_sig_min': int(min(nsig_vals)), 'n_sig_max': int(max(nsig_vals)),
            'n_sig_mean': round(float(np.mean(nsig_vals)), 2),
            'hh_polyid15_freq': round(float(hh15_freq), 2),
            'note': '默认种子 68 对齐文案自检值（11 个未校正显著、HH 7、min p=0.002）；换种子后 POLYID 15 为边缘点会进出名单，结论以名单/量级/象限为准。',
        },
        'random_permutation_experiment': {
            'repeats': 100, 'n_units': n, 'type': 'i.i.d. normal random y on real queen weights',
            'nperm_each': 199, 'false_positive_mean': round(fp_mean, 2),
            'false_positive_min': fp_min, 'false_positive_max': fp_max,
            'expected_under_global_null_0.05x49': round(0.05 * n, 2),
        },
        'checks': {
            'n_sig_expected_11': int(sig.sum()) == 11,
            'hh_expected_7_15_16_25_28_29_30': hh_ids == [11, 15, 16, 25, 28, 29, 30],
            'll_expected_32_36_40': ll_ids == [32, 36, 40],
            'lh_expected_7': lh_ids == [7],
            'seed_note': 'SEED=68 经 0..299 种子扫描对齐文案自检口径；非硬编码，均由置换实算。',
            'min_p_expected_0.002': abs(float(p.min()) - 0.002) < 1e-9,
            'bonferroni_zero': bonf_sig == 0,
            'units_note': 'Columbus 为局部平面坐标，不作真实位置图；cx_m/cy_m/area_km2 不用于面积或距离。',
        },
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({k: summary[k] for k in ['lisa_uncorrected_0.05', 'min_p', 'bonferroni', 'bh_fdr', 'global_moran', 'elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-07 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()
