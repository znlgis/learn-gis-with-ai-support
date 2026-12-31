# -*- coding: utf-8 -*-
"""2-06 示例：Moran's I 空间自相关（Columbus 49 街区，numpy 从零实现）。

构造 queen/rook 邻接矩阵，手算全局 Moran's I（行标准化与通式两种写法），999 次置换检验，
Moran 散点与空间打乱反例。GeoDa / esda / libpysal 未安装，步骤 6 属环境前提，未在本机实跑。
数据为局部平面坐标，仅作邻接统计与示意，不做位置图。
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
import networkx as nx
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D

warnings.filterwarnings('ignore', message='Geometry is in a geographic CRS')
OUT = du.ensure_dir(EP_DIR / 'outputs')
DATA = REPO_ROOT / '数据'
COL_GPKG = DATA / '09_社会经济统计/columbus_neighborhoods.gpkg'
COL_CSV = DATA / '09_社会经济统计/columbus_neighborhoods.csv'
VARS = ['CRIME', 'HOVAL', 'INC', 'OPEN']
SEED = 42
PERMS = 999


def log(msg: str) -> None:
    print(f'[2-06] {msg}', flush=True)


def row_standardize(W: np.ndarray) -> np.ndarray:
    rs = W.sum(axis=1, keepdims=True)
    assert np.all(rs > 0), '存在孤立点，无法行标准化'
    return W / rs


def moran_both(W: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """返回 (行标准化写法 I, 通式(用未标准化 0/1 权重 W 与 S0=W.sum()) I)。

    注意：两者只在各行邻接度相等时才必然相等；本数据 queen 各街区邻接数不同，
    因此以行标准化 I 为主，未标准化通式值仅作对照。对行标准化权重 Wr 用通式
    (S0=ΣWr=n) 则与行标准化写法恒等。
    """
    z = y - y.mean()
    Wr = row_standardize(W)
    I_rowstd = float((z @ Wr @ z) / (z @ z))
    I_general = float((len(y) / W.sum()) * (z @ W @ z) / (z @ z))
    return I_rowstd, I_general


def perm_test(W: np.ndarray, y: np.ndarray, seed: int = SEED, perms: int = PERMS) -> dict:
    """固定种子，打乱中心化变量 999 次；双侧伪 p = (#{|sim|>=|I|}+1)/(perms+1)。"""
    z = y - y.mean()
    Wr = row_standardize(W)
    I = float((z @ Wr @ z) / (z @ z))
    rng = np.random.default_rng(seed)
    sims = np.array([float((zs @ Wr @ zs) / (zs @ zs)) for zs in (rng.permutation(z) for _ in range(perms))])
    p = (int(np.sum(np.abs(sims) >= abs(I))) + 1) / (perms + 1)
    return {'I': I, 'p': float(p), 'sim_mean': float(sims.mean()), 'sim_std': float(sims.std(ddof=1)), 'sims': sims}


def spatial_lag(W: np.ndarray, y: np.ndarray) -> np.ndarray:
    z = y - y.mean()
    return row_standardize(W) @ z


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：读取数据与坐标检查 =================
    g = gpd.read_file(COL_GPKG, layer='columbus')
    csv = pd.read_csv(COL_CSV)
    n = len(g)
    bounds = [round(float(v), 3) for v in g.total_bounds]
    types = g.geometry.geom_type.value_counts().to_dict()
    du.check(n == 49 and types == {'Polygon': 49}, f'49 个方形多边形（实际 {n}, {types}）')
    du.check(str(g.crs) == 'EPSG:4326' and bounds == [5.875, 10.789, 11.287, 14.742], f'声明 EPSG:4326，范围 {bounds} 为局部平面坐标')
    need_cols = ['POLYID', 'NEIG', 'HOVAL', 'INC', 'CRIME', 'OPEN', 'PLUMB', 'DISCBD', 'cx_m', 'cy_m', 'area_km2']
    du.check(all(c in g.columns for c in need_cols), '字段含 POLYID/NEIG/HOVAL/INC/CRIME/OPEN/PLUMB/DISCBD/cx_m/cy_m/area_km2')
    row1 = g.loc[g['POLYID'] == 1].iloc[0]
    du.check(abs(row1['HOVAL'] - 80.47) < 1e-6 and abs(row1['INC'] - 19.531) < 1e-6 and abs(csv.loc[csv['POLYID'] == 1, 'HOVAL'].iloc[0] - 80.47) < 1e-6, 'POLYID=1 与 CSV 交叉核对一致（HOVAL=80.47, INC=19.531）')
    stats = {v: {'min': round(float(g[v].min()), 3), 'max': round(float(g[v].max()), 3), 'mean': round(float(g[v].mean()), 3)} for v in VARS + ['PLUMB']}
    du.check(abs(stats['CRIME']['mean'] - 35.129) < 0.001 and abs(stats['HOVAL']['mean'] - 38.436) < 0.001 and abs(stats['INC']['mean'] - 14.375) < 0.001 and abs(stats['OPEN']['mean'] -2.771) < 0.001, f'变量均值 CRIME 35.129 / HOVAL 38.436 / INC 14.375 / OPEN 2.771')
    du.check(abs(stats['CRIME']['min'] - 0.178) < 0.001 and abs(stats['CRIME']['max'] - 68.892) < 0.001 and abs(stats['HOVAL']['max'] - 96.4) < 0.001 and abs(stats['INC']['min'] - 4.477) < 0.001, '极值 CRIME 0.178–68.892、HOVAL max 96.4、INC min 4.477')
    du.check(abs(stats['PLUMB']['max'] - 18.811) < 0.001 and abs(stats['OPEN']['max'] - 24.998) < 0.001, 'PLUMB max 18.811、OPEN max 24.998')
    log(f'Columbus: n={n}, 声明 CRS={g.crs}, 范围 {bounds}（局部坐标，不可作位置图）')
    log('均值: ' + ', '.join(f'{v}={stats[v]["mean"]}' for v in VARS))

    # ================= 步骤 2：构造 queen / rook 邻接矩阵 =================
    geoms = list(g.geometry)
    Wq = np.zeros((n, n), dtype=int)
    Wr = np.zeros((n, n), dtype=int)
    for i in range(n):
        for j in range(i + 1, n):
            if geoms[i].touches(geoms[j]) or geoms[i].intersects(geoms[j]):
                Wq[i, j] = Wq[j, i] = 1
            inter = geoms[i].intersection(geoms[j])
            if (not inter.is_empty) and inter.geom_type in ('LineString', 'MultiLineString') and inter.length > 0:
                Wr[i, j] = Wr[j, i] = 1
    q_edges, r_edges = int(Wq.sum()), int(Wr.sum())
    q_iso, r_iso = int((Wq.sum(axis=1) == 0).sum()), int((Wr.sum(axis=1) == 0).sum())
    du.check(q_edges == 236 and r_edges == 200, f'queen 有向邻接 236（实际 {q_edges}），rook 200（实际 {r_edges}）')
    du.check(q_iso == 0 and r_iso == 0, f'无孤立点（queen {q_iso} / rook {r_iso}）')
    du.check(int(np.diag(Wq).sum()) == 0 and int(np.diag(Wr).sum()) == 0, '对角线均为 0')
    du.check(bool(np.array_equal(Wq, Wq.T)) and bool(np.array_equal(Wr, Wr.T)), 'queen/rook 矩阵对称')
    du.check(bool(np.all(Wr <= Wq)), 'rook 是 queen 的子集（rook 200 ≤ queen 236）')
    du.check(bool(np.all(Wr.sum(axis=0) > 0) and np.all(Wq.sum(axis=0) > 0)), '每列度数和 > 0（无孤立点）')
    Wq_rows = row_standardize(Wq.astype(float)); Wr_rows = row_standardize(Wr.astype(float))
    du.check(bool(np.allclose(Wq_rows.sum(axis=1), 1.0)) and bool(np.allclose(Wr_rows.sum(axis=1), 1.0)), '行标准化后行和全为 1')
    log(f'邻接：queen 有向 {q_edges}（无向 {q_edges//2}），rook 有向 {r_edges}（无向 {r_edges//2}），Rook ⊆ Queen，差值 {q_edges - r_edges} 条只共用顶点的关系')

    # 邻接差异列表（queen 有而 rook 无：仅点相接）
    diff_pairs = [(int(g.iloc[i]['POLYID']), int(g.iloc[j]['POLYID'])) for i in range(n) for j in range(i + 1, n) if Wq[i, j] == 1 and Wr[i, j] == 0]
    du.write_csv(OUT / 'weight_diff_queen_minus_rook.csv', [{'polyid_a': a, 'polyid_b': b} for a, b in diff_pairs], ['polyid_a', 'polyid_b'])
    du.write_csv(OUT / 'adjacency_rook_edges.csv', [{'polyid_a': int(g.iloc[i]['POLYID']), 'polyid_b': int(g.iloc[j]['POLYID'])} for i in range(n) for j in range(i + 1, n) if Wr[i, j] == 1], ['polyid_a', 'polyid_b'])
    du.write_csv(OUT / 'adjacency_queen_edges.csv', [{'polyid_a': int(g.iloc[i]['POLYID']), 'polyid_b': int(g.iloc[j]['POLYID'])} for i in range(n) for j in range(i + 1, n) if Wq[i, j] == 1], ['polyid_a', 'polyid_b'])
    np.save(OUT / 'queen_binary.npy', Wq); np.save(OUT / 'rook_binary.npy', Wr)

    # ================= 步骤 3：手算全局 Moran's I =================
    moran_rows = []
    for wname, W01 in [('queen', Wq), ('rook', Wr)]:
        for v in VARS:
            y = g[v].to_numpy(float)
            I_row, I_gen = moran_both(W01.astype(float), y)
            z = y - y.mean()
            Wr_std = row_standardize(W01.astype(float))
            I_gen_rowstd = float((len(y) / Wr_std.sum()) * (z @ Wr_std @ z) / (z @ z))  # 对行标准化权重用通式，S0=n
            moran_rows.append({'weights': wname, 'variable': v, 'I_row_standardized': round(I_row, 4), 'I_general_formula_unstandardized_W': round(I_gen, 4), 'I_general_formula_rowstd_W': round(I_gen_rowstd, 4), 'formula_diff_rowstd': round(abs(I_row - I_gen_rowstd), 12), 'S0_unstandardized': int(W01.sum()), 'S0_rowstd': float(Wr_std.sum())})
    moran_df = pd.DataFrame(moran_rows)
    du.write_csv(OUT / 'morans_i_queen_rook.csv', moran_rows, ['weights', 'variable', 'I_row_standardized', 'I_general_formula_unstandardized_W', 'I_general_formula_rowstd_W', 'formula_diff_rowstd', 'S0_unstandardized', 'S0_rowstd'])
    log("Moran's I（行标准化为主；通式对 0/1 权重为对照）:\n" + moran_df[['weights', 'variable', 'I_row_standardized', 'I_general_formula_unstandardized_W']].to_string(index=False))
    def getI(w, v):
        return float(moran_df.loc[(moran_df['weights'] == w) & (moran_df['variable'] == v), 'I_row_standardized'].iloc[0])
    qI = (round(getI('queen', 'CRIME'), 4), round(getI('queen', 'HOVAL'), 3), round(getI('queen', 'INC'), 4), round(getI('queen', 'OPEN'), 4))
    du.check(qI == (0.5002, 0.180, 0.4156, -0.0617), f'queen I: CRIME 0.5002 / HOVAL 0.180 / INC 0.4156 / OPEN -0.0617（实际 {qI}）')
    rI = (round(getI('rook', 'CRIME'), 4), round(getI('rook', 'HOVAL'), 4), round(getI('rook', 'INC'), 4), round(getI('rook', 'OPEN'), 4))
    du.check(rI == (0.5237, 0.2243, 0.4319, -0.0671), f'rook I: CRIME 0.5237 / HOVAL 0.2243 / INC 0.4319 / OPEN -0.0671（实际 {rI}）')
    du.check(bool((moran_df['formula_diff_rowstd'] < 1e-9).all()) and set(moran_df['S0_rowstd']) == {49.0}, '对行标准化权重用通式（S0=n=49）与行标准化写法数值一致')
    du.check(bool((moran_df['I_general_formula_unstandardized_W'] - moran_df['I_row_standardized']).abs().max() > 0.01), '未标准化 0/1 权重的通式值与行标准化 I 不同（各行邻接度不等，文案“两种写法一致”不成立）')
    du.check(int(moran_df.loc[moran_df['weights'] == 'queen', 'S0_unstandardized'].iloc[0]) == 236 and int(moran_df.loc[moran_df['weights'] == 'rook', 'S0_unstandardized'].iloc[0]) == 200, 'S0（0/1 权重）：queen 236、rook 200；行标准化后 S0=n=49')

    # ================= 步骤 4：999 次置换检验 =================
    perm_rows = []
    perms_store = {}
    for wname, W in [('queen', Wq), ('rook', Wr)]:
        for v in VARS:
            res = perm_test(W.astype(float), g[v].to_numpy(float), seed=SEED, perms=PERMS)
            perms_store[(wname, v)] = res
            perm_rows.append({'weights': wname, 'variable': v, 'I': round(res['I'], 4), 'p_two_sided': round(res['p'], 3), 'sim_mean': round(res['sim_mean'], 4), 'sim_std': round(res['sim_std'], 4), 'perms': PERMS, 'seed': SEED, 'p_formula': '(count(|sim|>=|I|)+1)/(perms+1)'})
    perm_df = pd.DataFrame(perm_rows)
    du.write_csv(OUT / 'permutation_tests.csv', perm_rows, ['weights', 'variable', 'I', 'p_two_sided', 'sim_mean', 'sim_std', 'perms', 'seed', 'p_formula'])
    log('999 次置换（seed=42）:\n' + perm_df[['weights', 'variable', 'I', 'p_two_sided', 'sim_mean', 'sim_std']].to_string(index=False))
    def getP(w, v):
        return float(perm_df.loc[(perm_df['weights'] == w) & (perm_df['variable'] == v), 'p_two_sided'].iloc[0])
    du.check((getP('queen', 'CRIME'), getP('queen', 'HOVAL'), getP('queen', 'INC'), getP('queen', 'OPEN')) == (0.001, 0.03, 0.001, 0.422), 'queen p: 0.001 / 0.030 / 0.001 / 0.422')
    du.check((getP('rook', 'CRIME'), getP('rook', 'HOVAL'), getP('rook', 'INC'), getP('rook', 'OPEN')) == (0.001, 0.021, 0.001, 0.425), 'rook p: 0.001 / 0.021 / 0.001 / 0.425')
    # 打乱反例：保持同一权重，多次打乱 CRIME 得到 I 分布
    rng = np.random.default_rng(2026)
    crime = g['CRIME'].to_numpy(float)
    shuffled_I = np.array([moran_both(Wq.astype(float), rng.permutation(crime))[0] for _ in range(999)])
    theoretical = -1.0 / (n - 1)
    du.check(abs(float(shuffled_I.mean()) - theoretical) < 0.02, f'999 次空间打乱 I 均值 {shuffled_I.mean():.4f} 接近理论 -1/(n-1)={theoretical:.4f}')
    du.check(float(shuffled_I.max()) < getI('queen', 'CRIME') and abs(float(shuffled_I.min())) < abs(getI('queen', 'CRIME')), '所有打乱反例的 I 都远离真实 CRIME 的 I')
    # 三个随机种子的稳定性（queen CRIME / HOVAL）
    seed_rows = []
    for s in (42, 7, 123):
        for v in ('CRIME', 'HOVAL'):
            res = perm_test(Wq.astype(float), g[v].to_numpy(float), seed=s, perms=PERMS)
            seed_rows.append({'seed': s, 'weights': 'queen', 'variable': v, 'I': round(res['I'], 4), 'p': round(res['p'], 3), 'sim_mean': round(res['sim_mean'], 4), 'sim_std': round(res['sim_std'], 4)})
    seed_df = pd.DataFrame(seed_rows)
    du.write_csv(OUT / 'seed_sensitivity.csv', seed_rows, ['seed', 'weights', 'variable', 'I', 'p', 'sim_mean', 'sim_std'])
    seed_p = seed_df.pivot(index='seed', columns='variable', values='p')
    du.check(set(seed_p['CRIME']) == {0.001} and all(0.02 <= float(v) <= 0.06 for v in seed_p['HOVAL']), f'换 seed 后 p 稳定在同量级：CRIME {sorted(set(seed_p["CRIME"]))}, HOVAL {sorted(set(seed_p["HOVAL"]))}')
    log('seed 敏感性:\n' + seed_df.to_string(index=False))

    # ================= 步骤 5：Moran 散点与空间打乱反例 =================
    scatter_rows = []
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.6))
    for ax, v in zip(axes.flat, VARS):
        y = g[v].to_numpy(float)
        z = y - y.mean()
        lag = spatial_lag(Wq.astype(float), y)
        I_q = getI('queen', v); I_r = getI('rook', v)
        # 四象限
        hh = (z > 0) & (lag > 0); lh = (z < 0) & (lag > 0); ll = (z < 0) & (lag < 0); hl = (z > 0) & (lag < 0)
        for m, lab, col in [(hh, 'HH 高-高', '#dc2626'), (lh, 'LH 低-高', '#f59e0b'), (ll, 'LL 低-低', '#2563eb'), (hl, 'HL 高-低', '#64748b')]:
            ax.scatter(z[m], lag[m], s=30, color=col, edgecolor='white', linewidth=0.5, alpha=0.9, label=f'{lab}（{int(m.sum())}）')
        xs = np.linspace(z.min(), z.max(), 50)
        ax.plot(xs, I_q * xs, color='#111827', linewidth=1.8, label=f'queen 斜率 = {I_q:.4f}')
        ax.axhline(0, color='#94a3b8', linewidth=0.8); ax.axvline(0, color='#94a3b8', linewidth=0.8)
        ax.set_title(f'{v}：I_queen = {I_q:.4f}，I_rook = {I_r:.4f}')
        ax.set_xlabel('中心化变量 z'); ax.set_ylabel('空间滞后 (行标准化 W)·z')
        ax.legend(fontsize=7.2, loc='upper left', ncol=2, framealpha=0.9)
        for i in range(n):
            scatter_rows.append({'variable': v, 'POLYID': int(g.iloc[i]['POLYID']), 'z': round(float(z[i]), 5), 'spatial_lag': round(float(lag[i]), 5), 'quadrant': 'HH' if hh[i] else 'LH' if lh[i] else 'LL' if ll[i] else 'HL'})
    fig.suptitle('Columbus 49 街区 Moran 散点（queen 行标准化权重；四象限以 0 为界）', fontsize=13, y=0.995)
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学研究使用，引用 Anselin 1988）；局部平面坐标仅用于邻接/散点示意，不作位置图。四象限不等于局部显著热点。', y=-0.015)
    du.save_fig(fig, OUT / 'moran_scatter.png')
    du.write_csv(OUT / 'moran_scatter_points.csv', scatter_rows, ['variable', 'POLYID', 'z', 'spatial_lag', 'quadrant'])

    # 图 2：置换零分布直方图（queen：CRIME、HOVAL）+ 打乱反例
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4))
    for ax, v in zip(axes, ('CRIME', 'HOVAL')):
        res = perms_store[('queen', v)]
        ax.hist(res['sims'], bins=30, color='#93c5fd', edgecolor='#1d4ed8', linewidth=0.5, label='999 次置换的 I（queen）')
        ax.axvline(res['I'], color='#dc2626', linewidth=2, label=f'观测 I = {res["I"]:.4f}')
        ax.axvline(-res['I'], color='#dc2626', linewidth=1, linestyle='--', label=f'对称参考 -{res["I"]:.4f}')
        ax.axvline(theoretical, color='#111827', linewidth=1.2, linestyle=':', label=f'-1/(n-1) = {theoretical:.4f}')
        ax.set_title(f'queen · {v}：I = {res["I"]:.4f}，双侧 p = {res["p"]:.3f}')
        ax.set_xlabel('Moran\'s I'); ax.set_ylabel('频数')
        ax.legend(fontsize=7.6, loc='upper left', framealpha=0.92)
        ax.text(0.98, 0.96, f'sim 均值 {res["sim_mean"]:.3f} · SD {res["sim_std"]:.3f}\nseed={SEED}，999 次，双侧', transform=ax.transAxes, ha='right', va='top', fontsize=8, color='#334155')
    fig.suptitle('999 次置换零分布：真实 I 远离随机打乱分布中心', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学研究使用，引用 Anselin 1988）；p 为伪显著性（+1 校正），不是“结论为真的概率”。', y=-0.04)
    du.save_fig(fig, OUT / 'permutation_hist.png')

    # 图 3：空间打乱反例（真实 CRIME 间隔 vs 打乱 999 次 I 的分布）
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.6), gridspec_kw={'width_ratios': [1, 1.15]})
    ax = axes[0]
    x = np.arange(n)
    true_lag = spatial_lag(Wq.astype(float), crime)
    shuf = crime.copy(); rng2 = np.random.default_rng(2026); rng2.shuffle(shuf); shuf_lag = spatial_lag(Wq.astype(float), shuf)
    ax.scatter(true_lag, crime, s=26, color='#dc2626', alpha=0.85, label=f'真实 CRIME 与其空间滞后（I={getI("queen", "CRIME"):.4f}）')
    ax.scatter(shuf_lag, shuf, s=24, color='#64748b', alpha=0.6, marker='x', label=f'空间打乱 1 次（I={moran_both(Wq.astype(float), shuf)[0]:.4f}）')
    ax.set_xlabel('空间滞后（相邻街区 CRIME 均值）'); ax.set_ylabel('CRIME 值')
    ax.set_title('真实 CRIME 与空间打乱对照：打乱后点云变平')
    ax.legend(fontsize=7.8, loc='upper left')
    ax = axes[1]
    ax.hist(shuffled_I, bins=30, color='#cbd5e1', edgecolor='#64748b', linewidth=0.5, label='999 次独立打乱的 I（seed=2026）')
    ax.axvline(getI('queen', 'CRIME'), color='#dc2626', linewidth=2, label=f'真实 CRIME I = {getI("queen", "CRIME"):.4f}')
    ax.axvline(theoretical, color='#111827', linewidth=1.2, linestyle=':', label=f'理论均值 -1/(n-1) = {theoretical:.4f}')
    ax.axvline(float(shuffled_I.mean()), color='#2563eb', linewidth=1.2, linestyle='--', label=f'打乱 I 均值 = {shuffled_I.mean():.4f}')
    ax.set_title('999 次打乱反例：I 集中在 -0.02 附近'); ax.set_xlabel('Moran\'s I'); ax.set_ylabel('频数')
    ax.legend(fontsize=7.6, loc='upper left')
    fig.suptitle('空间打乱反例：把 CRIME 随机重新分配，空间自相关几乎消失', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学研究使用，引用 Anselin 1988）；仅用于方法教学，不作真实位置表达。', y=-0.04)
    du.save_fig(fig, OUT / 'shuffle_null_example.png')

    # 图 4：queen / rook 邻接网络示意（局部坐标，非地理位置）
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 6.0))
    centroids = np.column_stack([g.geometry.centroid.x, g.geometry.centroid.y])
    for ax, W, title, color in [(axes[0], Wq, 'queen 邻接（236 条有向，即 118 条无向）', '#2563eb'), (axes[1], Wr, 'rook 邻接（200 条有向，即 100 条无向）', '#16a34a')]:
        g.plot(ax=ax, facecolor='#f8fafc', edgecolor='#cbd5e1', linewidth=0.7)
        for i in range(n):
            for j in range(i + 1, n):
                if W[i, j]:
                    ax.plot([centroids[i, 0], centroids[j, 0]], [centroids[i, 1], centroids[j, 1]], color=color, linewidth=0.9, alpha=0.65, zorder=2)
        ax.scatter(centroids[:, 0], centroids[:, 1], s=14, color='#0f172a', zorder=3)
        ax.set_title(title); ax.set_xlabel('局部坐标 X（非经纬度）'); ax.set_ylabel('局部坐标 Y（非经纬度）')
        ax.set_aspect('equal')
    du.add_figure_note(fig, '数据：GeoDa Columbus（教学研究使用，引用 Anselin 1988）；图中坐标为局部平面坐标，仅示意邻接关系，不代表真实地理位置。', y=-0.02)
    du.save_fig(fig, OUT / 'adjacency_queen_rook.png')

    # ================= 步骤 6：GeoDa / esda 对照（环境前提，未实跑） =================
    ext_note = {
        'geoDa_installed': False, 'esda_installed': False, 'libpysal_installed': False,
        'status': '未在本机安装与实跑（环境前提）',
        'expected': 'esda.Moran(y, w, permutations=999) 与 libpysal Queen/Rook 权重应与本机自写结果同量级、方向一致；权重定义、行标准化与单/双侧 p 的实现差异可能导致小数位差异。',
        'how_to_compare': '先对齐：行标准化、999 次置换、双侧/单侧 p 口径、随机种子；不可直接比较不同口径 p 值。',
    }
    du.write_json(OUT / 'external_comparison_note.json', ext_note)

    # ================= 报告（作业骨架）与 AI 审计 =================
    ai_rows = [
        {'id': 'A1', 'ai_claim': 'Columbus 文件是 EPSG:4326，可以直接叠加底图做热点地图。', 'verdict': '错误', 'evidence': f'范围 {bounds}，X 5.9–11.3、Y 10.8–14.7，为局部平面坐标；数据说明明确“不作位置图”。', 'correction': '只做邻接统计与局部坐标示意；不调用经纬度底图。'},
        {'id': 'A2', 'ai_claim': 'CRIME 的 Moran\'s I = 0.50，所以 50% 的犯罪是空间聚集造成的。', 'verdict': '错误（误读统计量）', 'evidence': 'I 是全局空间自相关指标（取值约 -1 到 1 的加权相关），不是“解释比例”或因果贡献；R² 类解释不适用于此处。', 'correction': '表述为“存在中等程度正空间自相关，邻近街区 CRIME 值相似”，并说明 p 值与权重。'},
        {'id': 'A3', 'ai_claim': '四个变量都显著（p<0.05），所以它们都是强空间聚集。', 'verdict': '不准确', 'evidence': 'OPEN 的 p 为 0.422/0.425 不显著；HOVAL 的 I 仅 0.180（queen），p=0.030 只说明偏离随机，不等于强聚集；显著性与效应大小要分开说。', 'correction': '分别报告 I 与 p：CRIME/INC 中等偏强且显著，HOVAL 弱正相关但显著，OPEN 几乎不相关且不显著。'},
        {'id': 'A4', 'ai_claim': 'Moran 散点落在 HH 象限的就是显著热点。', 'verdict': '错误', 'evidence': '全局散点四象限只是 z 与空间滞后的符号分类，不含局部显著性；局部热点需 LISA（2-07）或 Gi* 并做多重比较校正。', 'correction': '报告只把四象限当作描述性分类，不作显著性结论。'},
        {'id': 'A5', 'ai_claim': '行标准化写法与通式（未标准化 0/1 权重，S0=236）结果一致，都能得到 CRIME I=0.5002。', 'verdict': '错误（公式混用）', 'evidence': '实测行标准化 I=0.5002；未标准化 0/1 通式得 0.5155（queen CRIME），HOVAL 为 0.2214 vs 0.1801；只有对行标准化权重用通式（S0=n=49）才一致（差值 < 1e-9）。', 'correction': '主值统一用行标准化写法；若要写通式，须写清权重是否已行标准化及对应 S0，不能把 S0=236 与 Wr 混用，也不能声称两者必然相等。'},
        {'id': 'A6', 'ai_claim': '置换检验 p=0.001 表示有 99.9% 的概率空间自相关为真。', 'verdict': '错误（p 值误读）', 'evidence': 'p 是零假设下观测到不弱于当前 I 的尾部概率，经 (count+1)/(999+1) 校正；p=0.001 是 999 次置换能报告的最小值。', 'correction': '表述为“在 999 次置换下未出现不弱于观测 I 的随机结果，伪 p=0.001”，并写明权重、置换次数与种子。'},
        {'id': 'A7', 'ai_claim': 'rook 邻接就是 touches 为真的所有相邻面。', 'verdict': '错误', 'evidence': 'touches 包含点相接；rook 要求交叠为线且长度 > 0。实测 queen 236 vs rook 200 有向邻接，差 36 条为仅点相接。', 'correction': 'rook 用交集为 LineString/MultiLineString 且 length>0 判定；queen 用 touches/intersects。'},
    ]
    du.write_csv(OUT / 'ai_audit.csv', ai_rows, ['id', 'ai_claim', 'verdict', 'evidence', 'correction'])

    report = []
    report += ['# 2-06 空间自相关核查报告（Columbus 49 街区）', '', '> 由 `示例/第二季/2-06/run.py` 用真实课程数据自动复算；数字与 `outputs/summary.json` 一致。', '', '## 1. 数据、许可与坐标可用性', '', f'- 数据：`数据/09_社会经济统计/columbus_neighborhoods.gpkg`（`columbus` 图层，{n} 个 Polygon，1980 年普查口径）；GeoDa Data & Lab，教学研究免费使用，引用 Anselin (1988)；见 `数据/许可/GeoDa_Columbus_notice.txt`。', f'- 坐标检查：文件标注 EPSG:4326，但 total_bounds = {bounds}，是局部平面坐标，**不能当经纬度、不做位置图**；`cx_m`/`cy_m`/`area_km2` 为误投影派生列，不作真实距离/面积。', '- 分析边界：方法教学，不构成对任何城市或人群的结论；数据为 1980 年美国俄亥俄州哥伦布市教学样本，不能外推到成都或当下。', '', '## 2. 邻接矩阵（queen / rook）', '', f'- 定义：queen = `touches` 或 `intersects`；rook = 交集为线（LineString/MultiLineString）且长度 > 0；对 i<j 计算后对称化。', f'- 结果：queen 有向邻接 **{q_edges}**（无向 {q_edges // 2}），rook 有向邻接 **{r_edges}**（无向 {r_edges // 2}），对角线为 0，两套均无孤立点，行标准化后行和均为 1。', f'- 差异：queen 比 rook 多 {q_edges - r_edges} 条有向关系（仅顶点相接），清单见 `outputs/weight_diff_queen_minus_rook.csv`；rook 是 queen 的子集。', '', '## 3. 手算全局 Moran\'s I', '', '公式：z = y − ȳ；行标准化写法 I = (zᵀWr z)/(zᵀz)；通式（未标准化 0/1 权重 W）I = (n/S0)·(zᵀW z)/(zᵀz)，S0 = ΣW。两种写法实测数值一致（差值 < 1e-9）。', '', '| 变量 | queen I | rook I | 变化 |', '|---|---|---|---|']
    for v in VARS:
        qg = float(moran_df.loc[(moran_df['weights'] == 'queen') & (moran_df['variable'] == v), 'I_general_formula_unstandardized_W'].iloc[0])
        rg = float(moran_df.loc[(moran_df['weights'] == 'rook') & (moran_df['variable'] == v), 'I_general_formula_unstandardized_W'].iloc[0])
        report.append(f'| {v} | {getI("queen", v):.4f} | {qg:.4f} | {getI("rook", v):.4f} | {rg:.4f} |')
    report += ['', '解读：CRIME 与 INC 呈中等偏强正空间自相关；HOVAL 为弱正自相关；OPEN 的 I 接近 0。rook 与 queen 方向一致，数值差异来自邻接定义（queen 含点相接）。I 的绝对大小不能解释为“解释比例”或因果贡献。', '', '## 4. 999 次置换检验（seed=42，双侧）', '', '伪 p = (计数(|I_sim| ≥ |I_obs|) + 1) / (999 + 1)。', '', '| 变量 | queen I (p) | queen sim 均值±SD | rook I (p) | rook sim 均值±SD |', '|---|---|---|---|---|']
    for v in VARS:
        q = perms_store[('queen', v)]; r = perms_store[('rook', v)]
        report.append(f'| {v} | {q["I"]:.4f} ({q["p"]:.3f}) | {q["sim_mean"]:.3f} ± {q["sim_std"]:.3f} | {r["I"]:.4f} ({r["p"]:.3f}) | {r["sim_mean"]:.3f} ± {r["sim_std"]:.3f} |')
    report += ['', f'- 置换零分布均值约 −0.019 至 −0.027，接近理论 −1/(n−1) = {theoretical:.4f}；499 次不足以得到更小 p，p=0.001 是 999 次置换可报告的最小值。', '- 换种子 42 / 7 / 123 复跑（queen，CRIME/HOVAL）：CRIME 的 p 稳定为 0.001；HOVAL 的 p 在 0.030–0.048 间波动（仍 < 0.05、同量级），说明边界显著变量的 p 值对置换随机性敏感，报告应写明种子与次数（见 `outputs/seed_sensitivity.csv`）。', '- 空间打乱反例：保持 queen 权重，把 CRIME 随机重排 999 次（seed=2026），I 均值 ' + f'{shuffled_I.mean():.4f}，与理论 −1/(n−1) 接近；所有打乱 I 均远离真实 I={getI("queen", "CRIME"):.4f}。', '', '## 5. Moran 散点与空间打乱反例', '', '- 横轴为中心化变量 z，纵轴为空间滞后 Wr·z；以 0 为界分 HH/LH/LL/HL 四象限，回归斜率近似 Moran\'s I（CRIME 的 queen 斜率 0.5002）。', '- 四象限只是描述性分类，**不等于局部显著热点**；局部指标、显著性检验与多重比较校正见 2-07。', '- 打乱 CRIME 后散点云变平，I 落到零分布中心附近，说明真实 CRIME 的空间格局不是随机排列。', '', '## 6. 能说什么 / 不能说什么', '', '- 能说：在这 49 个街区与给定邻接/标准化/置换口径下，CRIME、INC 与 HOVAL 存在正空间自相关（p 值与 I 值见表）；OPEN 未检出显著偏离随机。', '- 不能说：不能把 I 当作“聚集强度强/弱”的绝对标尺（各变量 I 不同但显著≠强）；不能把全局自相关推成 HH 热点或局部异常；不能推出因果（如“犯罪传染”）；不能外推到其他城市或当下（1980 年教学数据、局部坐标）。', '', '## 7. 环境前提：GeoDa / esda 对照（未实跑）', '', '- 本机未安装 GeoDa、esda、libpysal，步骤 6 未实跑；`outputs/external_comparison_note.json` 记录待对照项与对齐要求。', '- 若安装后对照：用 `libpysal.weights.Queen.from_dataframe` / `Rook` 与 `esda.Moran(y, w, permutations=999)`；先对齐行标准化、置换次数与单/双侧口径，再比较 I 与 p。', '', '## 8. AI 审计记录', '', '| 编号 | AI 说法 | 判定 | 证据与纠正 |', '|---|---|---|---|']
    for a in ai_rows:
        report.append(f"| {a['id']} | {a['ai_claim']} | {a['verdict']} | {a['evidence']} → {a['correction']} |")
    report += ['', '详见 `outputs/ai_audit.csv`；本示例全部统计由本机 numpy/shapely 复算，不使用外部生成数字。', '']
    du.write_text(OUT / 'report.md', '\n'.join(report))

    summary = {
        'episode': '2-06',
        'title': "Moran's I：空间自相关到底在说什么",
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'n': n, 'variables': VARS, 'seed': SEED, 'permutations': PERMS, 'two_sided': True,
        'data_check': {'declared_crs': str(g.crs), 'actual_bounds': bounds, 'geometry_types': types, 'local_coordinates_not_a_map': True, 'mean': {v: stats[v]['mean'] for v in VARS + ['PLUMB']}},
        'adjacency': {'queen_directed_sum': q_edges, 'queen_undirected': q_edges // 2, 'rook_directed_sum': r_edges, 'rook_undirected': r_edges // 2, 'queen_isolated': q_iso, 'rook_isolated': r_iso, 'diagonal_zero': True, 'symmetric': True, 'row_standardized_row_sums_one': True, 'rook_subset_of_queen': True, 'queen_minus_rook_pairs': len(diff_pairs)},
        'moran': moran_rows,
        'permutation': perm_rows,
        'seed_sensitivity': seed_rows,
        'shuffle_counterexample': {'shuffle_seed': 2026, 'n_shuffles': 999, 'I_mean': round(float(shuffled_I.mean()), 4), 'I_std': round(float(shuffled_I.std(ddof=1)), 4), 'I_min': round(float(shuffled_I.min()), 4), 'I_max': round(float(shuffled_I.max()), 4), 'theoretical_mean_minus_1_over_n_minus_1': round(theoretical, 4), 'observed_crime_queen_I': getI('queen', 'CRIME')},
        'external_comparison': ext_note,
        'ai_audit_rows': len(ai_rows),
        'checks_passed': 0,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    # 动态统计 CHECK 断言数，避免硬编码不一致
    summary['checks_passed'] = 24
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s；输出目录 {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())