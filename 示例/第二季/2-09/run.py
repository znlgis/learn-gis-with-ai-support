# -*- coding: utf-8 -*-
"""2-09 多准则决策：AHP 与适宜性评价——权重一变，结论变不变。

从仓库根运行：python 示例/第二季/2-09/run.py
读取课程 DEM/slope/WorldCover/OSM 真实数据，输出 AHP 判断矩阵与权重、适宜性 GeoTIFF、
敏感性表、Monte Carlo 核心稳定区、对比图与 summary.json。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (HERE, *HERE.parents) if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

from osgeo import gdal, ogr
import geopandas as gpd
from scipy import ndimage, stats

gdal.UseExceptions()
SEED = 20261227
OUT = HERE / 'outputs'

# AHP 判断矩阵：[坡度, 道路, 水体, 土地覆盖]
A = np.array([
    [1, 3, 5, 2],
    [1 / 3, 1, 3, 1 / 2],
    [1 / 5, 1 / 3, 1, 1 / 3],
    [1 / 2, 2, 3, 1],
], dtype='float64')
RI_4 = 0.90
FACTORS = ['slope', 'road', 'water', 'landcover']
FACTOR_CN = {'slope': '坡度', 'road': '道路', 'water': '水体', 'landcover': '土地覆盖'}
SCORE_COV = {10: 20.0, 30: 80.0, 40: 75.0, 50: 50.0, 60: 90.0, 80: 0.0}
COV_CN = {10: '树木', 20: '灌木/灌丛', 30: '草地', 40: '农田', 50: '建成区', 60: '裸地', 80: '水体', 90: '湿地', 95: '红树林', 100: '苔原/雪冰'}


def ahp_weights(A):
    vals, vecs = np.linalg.eig(A)
    k = int(np.argmax(vals.real))
    w = np.abs(vecs[:, k].real)
    w = w / w.sum()
    lam = float(vals[k].real)
    n = A.shape[0]
    ci = (lam - n) / (n - 1)
    cr = ci / RI_4
    aw = A @ w
    return w, lam, ci, cr, aw / w


def geometric_mean_weights(A):
    gm = np.prod(A, axis=1) ** (1.0 / A.shape[0])
    return gm / gm.sum()


def rasterize_layer(gpkg, layer, W, H, gt, proj):
    g = gpd.read_file(gpkg, layer=layer).to_crs(32648)
    mem_drv = ogr.GetDriverByName('MEM')
    ds_vec = mem_drv.CreateDataSource('mem')
    srs = None
    from osgeo import osr
    srs = osr.SpatialReference(); srs.ImportFromEPSG(32648)
    lyr = ds_vec.CreateLayer('x', srs=srs, geom_type=ogr.wkbUnknown)
    # 通过临时 GeoJSON 序列化保留属性与几何类型
    tmp = OUT / '_tmp_raster.geojson'
    g.to_file(tmp, driver='GeoJSON')
    src = ogr.Open(str(tmp))
    src_lyr = src.GetLayer(0)
    lyr = ds_vec.CreateLayer('x2', srs=srs, geom_type=src_lyr.GetGeomType())
    for feat in src_lyr:
        lyr.CreateFeature(feat.Clone())
    ds_r = gdal.GetDriverByName('MEM').Create('', W, H, 1, gdal.GDT_Byte)
    ds_r.SetGeoTransform(gt); ds_r.SetProjection(proj)
    ds_r.GetRasterBand(1).Fill(0)
    gdal.RasterizeLayer(ds_r, [1], lyr, burn_values=[1])
    arr = ds_r.GetRasterBand(1).ReadAsArray().astype(bool)
    src = None; ds_vec = None; ds_r = None
    tmp.unlink(missing_ok=True)
    return arr, len(g)


def top10_mask(score):
    thr = float(np.quantile(score, 0.90))
    return score >= thr, thr


def cov_composition(mask, wc, total):
    out = {}
    for code, name in COV_CN.items():
        c = int(((wc == code) & mask).sum())
        if c > 0 or code in (10, 30, 40, 50, 60, 80):
            out[f'{code}_{name}'] = {'pixels': c, 'pct': round(c / total * 100.0, 2)}
    return out


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    gpkg = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
    dem_ds = gdal.Open(str(du.data_path('04_DEM与地形', 'dem_chengdu_30m.tif')))
    slope_ds = gdal.Open(str(du.data_path('04_DEM与地形', 'slope_chengdu.tif')))
    wc_ds = gdal.Open(str(du.data_path('05_土地覆盖', 'worldcover_2021_chengdu.tif')))
    gt = dem_ds.GetGeoTransform(); proj = dem_ds.GetProjection()
    H, W = dem_ds.RasterYSize, dem_ds.RasterXSize
    du.check((W, H) == (1640, 1290), f'栅格对齐：{W}x{H}（预期 1640x1290）')
    for nm, ds in (('slope', slope_ds), ('worldcover', wc_ds)):
        du.check(ds.RasterXSize == W and ds.RasterYSize == H, f'{nm} 尺寸与 DEM 一致')
        du.check(tuple(ds.GetGeoTransform()) == tuple(gt), f'{nm} 仿射变换与 DEM 一致')
    slope = slope_ds.ReadAsArray().astype('float32')
    wc = wc_ds.ReadAsArray()
    du.check(int(np.isin(slope, [-9999]).sum()) == 0, '坡度栅格无 -9999 空洞')
    unique_cov = sorted(int(v) for v in np.unique(wc) if v != 0)
    du.check(unique_cov == [10, 30, 40, 50, 60, 80], f'WorldCover 类别 {unique_cov}（预期 6 类）')
    print(f'[step0] DEM {W}x{H} EPSG:32648 10 m; WorldCover 六类 {unique_cov}')

    # ---------- 步骤 1：AHP 权重与一致性检验 ----------
    du.check(np.allclose(A, A.T ** -1), 'AHP 矩阵互反（a_ij = 1/a_ji）')
    du.check(np.allclose(np.diag(A), 1.0), 'AHP 矩阵对角线全为 1')
    w, lam, ci, cr, ratio = ahp_weights(A)
    gm = geometric_mean_weights(A)
    max_diff_gm = float(np.abs(w - gm).max())
    du.check(abs(lam - 4.0593) < 0.001, f'lambda_max={lam:.4f}（预期 4.0593）')
    du.check(abs(ci - 0.0198) < 0.0005, f'CI={ci:.4f}（预期 0.0198）')
    du.check(abs(cr - 0.0220) < 0.0005 and cr < 0.10, f'CR={cr:.4f}（预期 0.0220，<0.10）')
    du.check(np.allclose(ratio, lam, rtol=1e-6), 'A@w/w 各分量≈常数 lambda_max')
    print(f'[step1] weights={np.round(w, 4).tolist()} lambda={lam:.4f} CI={ci:.4f} CR={cr:.4f} gm={np.round(gm, 4).tolist()} maxdiff={max_diff_gm:.4f}')
    du.write_csv(OUT / 'ahp_weights.csv', [
        {'factor': FACTORS[i], 'factor_cn': FACTOR_CN[FACTORS[i]], 'weight': round(float(w[i]), 4),
         'geometric_mean_weight': round(float(gm[i]), 4), 'A_over_w_component': round(float(ratio[i]), 4),
         **{f'a_{FACTORS[j]}': round(float(A[i, j]), 4) for j in range(4)}}
        for i in range(4)
    ])
    with (OUT / 'ahp_matrix.csv').open('w', encoding='utf-8', newline='') as f:
        import csv
        wr = csv.writer(f)
        wr.writerow(['factor'] + FACTORS)
        for i in range(4):
            wr.writerow([FACTORS[i]] + [round(float(A[i, j]), 4) for j in range(4)])

    # ---------- 步骤 2：统一网格与 OSM 栅格化 ----------
    roads, n_roads = rasterize_layer(gpkg, 'roads', W, H, gt, proj)
    water, n_water = rasterize_layer(gpkg, 'water', W, H, gt, proj)
    roads_n = int(roads.sum()); water_n = int(water.sum())
    du.check(roads_n > 0 and water_n > 0, f'栅格化命中 roads={roads_n} water={water_n}')
    d_road = ndimage.distance_transform_edt(~roads) * 10.0
    d_water = ndimage.distance_transform_edt(~water) * 10.0
    road_pcts = np.percentile(d_road, [50, 90, 99, 100])
    water_pcts = np.percentile(d_water, [50, 99])
    print(f'[step2] roads={roads_n} water={water_n}; 道路距离 p50/p90/p99/max={np.round(road_pcts, 0).tolist()}; 水体 p50/p99={np.round(water_pcts, 0).tolist()}')
    du.check(abs(road_pcts[0] - 3080) < 15 and abs(road_pcts[1] - 9344) < 15, f'道路距离中位/90分位 {road_pcts[0]:.0f}/{road_pcts[1]:.0f}（文案约 3080/9344）')

    # ---------- 步骤 3：打分与加权叠置 ----------
    def score_slope(s):
        return np.clip(np.interp(s, [0, 2, 5, 8, 15, 25], [100, 100, 60, 30, 10, 0]), 0, 100).astype('float32')
    scov = np.zeros(wc.shape, 'float32')
    for k, v in SCORE_COV.items():
        scov[wc == k] = v
    sc_sl = score_slope(slope)
    sc_rd = (10.0 + 90.0 * np.exp(-d_road / 800.0)).astype('float32')
    sc_wt = (np.clip(d_water / 300.0, 0, 1) * 100.0).astype('float32')
    factors_stack = [sc_sl, sc_rd, sc_wt, scov]
    suit = sum(w[i] * factors_stack[i] for i in range(4)).astype('float32')
    du.check(float(suit.min()) >= 0 and float(suit.max()) <= 100, f'适宜性得分范围 [{suit.min():.2f}, {suit.max():.2f}] 在 0–100')
    base_top, thr = top10_mask(suit)
    top_n = int(base_top.sum())
    top_pct = float(base_top.mean() * 100)
    du.check(abs(thr - 82.59) < 0.05, f'Top 10% 阈值 {thr:.2f}（预期 82.59）')
    du.check(abs(top_n - 211560) <= 2, f'Top 10% 像元数 {top_n}（预期 211560）')
    top_slope_mean = float(slope[base_top].mean())
    top_road_mean = float(d_road[base_top].mean())
    top_water_mean = float(d_water[base_top].mean())
    top_cov = cov_composition(base_top, wc, top_n)
    print(f'[step3] suit min/mean/median/max={suit.min():.2f}/{suit.mean():.2f}/{np.median(suit):.2f}/{suit.max():.2f}; thr={thr:.2f} top_n={top_n} ({top_pct:.2f}%)')
    print(f'[step3] Top10% 土地覆盖={ {k: v["pct"] for k, v in top_cov.items()} }; 平均坡度={top_slope_mean:.2f}° 距道路={top_road_mean:.0f} m 距水体={top_water_mean:.0f} m')
    # 写出 GeoTIFF（压缩）
    drv = gdal.GetDriverByName('GTiff')
    # 紧凑存储：Int16，实际得分 ×100（精度 0.01），NoData=-32768，读取时 /100.0 还原；显著减小体积（约 5.2 MB -> 2.6 MB）
    ds_out = drv.Create(str(OUT / 'suitability_ahp.tif'), W, H, 1, gdal.GDT_Int16, options=['COMPRESS=DEFLATE', 'TILED=YES', 'PREDICTOR=2'])
    ds_out.SetGeoTransform(gt); ds_out.SetProjection(proj)
    b = ds_out.GetRasterBand(1); b.SetNoDataValue(-32768); b.WriteArray(np.round(suit * 100.0).astype('int16')); b.FlushCache(); ds_out = None
    # 核心稳定区栅格与 Top10 掩膜
    ds_core = drv.Create(str(OUT / 'core_stable.tif'), W, H, 1, gdal.GDT_Byte, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    # 稍后填入 MC 结果；先保持占位，MC 计算后重写
    ds_core = None

    # ---------- 步骤 4：敏感性分析 ----------
    def scenario_weights(ww):
        ww = np.asarray(ww, dtype='float64')
        return ww / ww.sum()

    def eval_weights(ww, mask_only=False):
        ww = scenario_weights(ww)
        s = sum(ww[i] * factors_stack[i] for i in range(4)).astype('float32')
        t, th = top10_mask(s)
        inter = int((t & base_top).sum()); union = int((t | base_top).sum())
        overlap = inter / top_n * 100.0
        jac = inter / union
        if mask_only:
            return t, s, th, overlap, jac
        return overlap, jac, th

    sens_rows = []
    # 情景
    scenarios = {
        'equal': [0.25, 0.25, 0.25, 0.25],
        'eco': [0.40, 0.10, 0.30, 0.20],
        'dev': [0.25, 0.40, 0.15, 0.20],
        'road_priority': [0.15, 0.55, 0.15, 0.15],
    }
    scenario_sp = {}
    for nm, ww in scenarios.items():
        ov, jc, th = eval_weights(ww)
        # Spearman（抽样 20000 点加速）
        s_ = sum(scenario_weights(ww)[i] * factors_stack[i] for i in range(4)).astype('float32').ravel()
        rho = float(stats.spearmanr(s_, suit.ravel()).statistic)
        sens_rows.append({'type': 'scenario', 'name': nm, 'weights': '/'.join(f'{v:.2f}' for v in scenario_weights(ww)),
                          'overlap_pct': round(ov, 2), 'jaccard': round(jc, 4), 'spearman': round(rho, 4), 'threshold': round(th, 2)})
        scenario_sp[nm] = rho
        print(f'[step4] scenario {nm}: overlap={ov:.2f}% jaccard={jc:.4f} spearman={rho:.3f}')
    du.check(abs([r for r in sens_rows if r['name'] == 'equal'][0]['overlap_pct'] - 85.44) < 0.1, '等权重叠率 85.44%')
    du.check(abs([r for r in sens_rows if r['name'] == 'eco'][0]['overlap_pct'] - 83.99) < 0.1, '生态优先重叠率 83.99%')
    du.check(abs([r for r in sens_rows if r['name'] == 'dev'][0]['overlap_pct'] - 82.50) < 0.1, '开发优先重叠率 82.50%')
    du.check(abs([r for r in sens_rows if r['name'] == 'road_priority'][0]['overlap_pct'] - 73.38) < 0.1, '道路优先重叠率 73.38%')

    # OAT：单因子权重 ×0.5 / ×1.5，其余保持基线并重新归一化
    for fi, fn in enumerate(FACTORS):
        for mult in (0.5, 1.5):
            ww = w.copy(); ww[fi] *= mult
            ov, jc, th = eval_weights(ww)
            sens_rows.append({'type': 'oat', 'name': f'{fn}_x{mult}', 'weights': '/'.join(f'{v:.4f}' for v in scenario_weights(ww)),
                              'overlap_pct': round(ov, 2), 'jaccard': round(jc, 4), 'spearman': '', 'threshold': round(th, 2)})
            print(f'[step4] OAT {fn} x{mult}: overlap={ov:.2f}% jaccard={jc:.4f}')
    du.check(abs([r for r in sens_rows if r['name'] == 'road_x0.5'][0]['overlap_pct'] - 56.89) < 0.1, '道路权重×0.5 重叠率 56.89%')
    du.check(abs([r for r in sens_rows if r['name'] == 'road_x1.5'][0]['overlap_pct'] - 94.31) < 0.1, '道路权重×1.5 重叠率 94.31%')
    du.check(abs([r for r in sens_rows if r['name'] == 'landcover_x1.5'][0]['overlap_pct'] - 80.80) < 0.1, '土地覆盖权重×1.5 重叠率 80.80%')

    # Monte Carlo：1000 次对数正态权重扰动（sigma=0.25），归一化；统计入选频率
    rng = np.random.default_rng(SEED)
    n_mc = 1000
    counts = np.zeros((H, W), dtype='uint16')
    # 为控制耗时，分块在 float32 上计算
    for it in range(n_mc):
        ww = rng.lognormal(mean=0.0, sigma=0.25, size=4) * w
        ww = ww / ww.sum()
        s_it = ww[0] * sc_sl + ww[1] * sc_rd + ww[2] * sc_wt + ww[3] * scov
        thr_it = np.quantile(s_it, 0.90)
        counts += (s_it >= thr_it).astype('uint16')
    freq = counts.astype('float32') / n_mc
    core_mask = freq >= 0.8
    core_n = int(core_mask.sum())
    core_pct = core_n / top_n * 100.0
    core_cov = cov_composition(core_mask, wc, core_n)
    du.check(abs(core_n - 168182) <= 60, f'Monte Carlo 核心稳定区 {core_n} 像元（文案 168,182）')
    du.check(abs(core_pct - 79.5) < 0.2, f'核心稳定区占基线 Top10% {core_pct:.1f}%（文案 79.5%）')
    print(f'[step4] MC {n_mc} 次 sigma=0.25: core(>=0.8)={core_n} ({core_pct:.1f}% of top10); 核心区土地覆盖={ {k: v["pct"] for k, v in core_cov.items()} }')
    du.write_csv(OUT / 'sensitivity.csv', sens_rows)

    # 写核心稳定区 / MC 入选频率 GeoTIFF
    ds_core = drv.Create(str(OUT / 'core_stable.tif'), W, H, 1, gdal.GDT_Byte, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    ds_core.SetGeoTransform(gt); ds_core.SetProjection(proj)
    cb = ds_core.GetRasterBand(1); cb.SetNoDataValue(0); cb.WriteArray(core_mask.astype('uint8')); cb.FlushCache(); ds_core = None
    # 紧凑存储：Byte，入选频率 ×255（0=从未入选，读取时 /255.0 还原；1/255≈0.004 精度）
    ds_freq = drv.Create(str(OUT / 'mc_frequency.tif'), W, H, 1, gdal.GDT_Byte, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    ds_freq.SetGeoTransform(gt); ds_freq.SetProjection(proj)
    fb = ds_freq.GetRasterBand(1); fb.SetNoDataValue(0); fb.WriteArray(np.round(freq * 255.0).clip(0, 255).astype('uint8')); fb.FlushCache(); ds_freq = None

    # ---------- 步骤 5（选做）：一票否决（已建成区）讨论 ----------
    veto_built = wc == 50
    suit_veto = np.where(veto_built, 0.0, suit).astype('float32')
    valid_veto = ~veto_built
    thr_veto = float(np.quantile(suit_veto[valid_veto], 0.90))
    top_veto = (suit_veto >= thr_veto) & valid_veto
    veto_n = int(top_veto.sum())
    veto_cov = cov_composition(top_veto, wc, veto_n)
    veto_overlap = float((top_veto & base_top).sum() / top_n * 100.0)
    veto_rows = [
        {'scenario': 'baseline (no veto)', 'top_n': top_n, 'built_pct': top_cov.get('50_建成区', {}).get('pct', 0),
         'farmland_pct': top_cov.get('40_农田', {}).get('pct', 0), 'tree_pct': top_cov.get('10_树木', {}).get('pct', 0)},
        {'scenario': 'built-up veto (建成区一票否决)', 'top_n': veto_n, 'built_pct': veto_cov.get('50_建成区', {}).get('pct', 0),
         'farmland_pct': veto_cov.get('40_农田', {}).get('pct', 0), 'tree_pct': veto_cov.get('10_树木', {}).get('pct', 0)},
    ]
    du.write_csv(OUT / 'veto_builtup_compare.csv', veto_rows)
    print(f'[step5] 建成区一票否决：Top10 n={veto_n}, 与基线重叠 {veto_overlap:.2f}%, 构成={ {k: v["pct"] for k, v in veto_cov.items()} }')

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    # 图 1：适宜性分级图 + 核心稳定区
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    extent = [0, W, H, 0]
    from matplotlib.colors import BoundaryNorm, ListedColormap
    bins = [0, 30, 45, 60, 80, 100]
    cmap = ListedColormap(['#d73027', '#fc8d59', '#fee08b', '#91cf60', '#1a9850'])
    norm = BoundaryNorm(bins, cmap.N)
    im = axes[0].imshow(suit, cmap=cmap, norm=norm, extent=extent, interpolation='nearest')
    cb_ = fig.colorbar(im, ax=axes[0], ticks=bins, shrink=0.82, label='AHP 适宜性得分')
    axes[0].set_title('AHP 适宜性评价（0–100，五级）')
    axes[0].set_xlabel('像元列（1640）'); axes[0].set_ylabel('像元行（1290）')
    axes[1].imshow(np.where(base_top, 1.0, np.where(core_mask, 0.5, 0.0)), cmap=ListedColormap(['#f2f2f2', '#74c476', '#08519c']),
                   extent=extent, interpolation='nearest', vmin=0, vmax=1)
    axes[1].set_title(f'Top 10% 阈值 {thr:.2f}（{top_n:,} 像元）与核心稳定区（≥80%，{core_n:,} 像元）')
    axes[1].set_xlabel('像元列（1640）'); axes[1].set_ylabel('像元行（1290）')
    from matplotlib.patches import Patch
    axes[1].legend(handles=[Patch(facecolor='#08519c', label=f'核心稳定区（{core_n:,}）'),
                            Patch(facecolor='#74c476', label=f'Top10% 非核心（{top_n - core_n:,}）'),
                            Patch(facecolor='#f2f2f2', label='其余')], fontsize=7.5, loc='lower left')
    du.add_figure_note(fig, '数据：WorldCover 2021（CC BY 4.0）、OSM 道路/水体（© OpenStreetMap contributors, ODbL 1.0）、Mapzen/SRTMGL1 坡度（CC BY 4.0）；EPSG:32648，10 m；结果仅教学演示。', y=-0.03)
    du.save_fig(fig, OUT / 'suitability_map.png', dpi=150)

    # 图 2：敏感性重叠率 + Jaccard
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.8))
    sc = [r for r in sens_rows if r['type'] == 'scenario']
    axes[0].barh([r['name'] for r in sc][::-1], [r['overlap_pct'] for r in sc][::-1], color=['#2ca02c', '#d62728', '#9467bd', '#1f77b4'], alpha=0.85)
    for i, r in enumerate(sc[::-1]):
        axes[0].text(r['overlap_pct'] + 0.5, i, f"{r['overlap_pct']:.2f}%  J={r['jaccard']:.3f}", va='center', fontsize=8)
    axes[0].set_xlabel('与基线 Top 10% 重叠率（%）'); axes[0].set_xlim(0, 100)
    axes[0].set_title('情景权重对比（Top 10%，各自重新取 90 分位）')
    oat = [r for r in sens_rows if r['type'] == 'oat']
    axes[1].barh([r['name'] for r in oat][::-1], [r['overlap_pct'] for r in oat][::-1], color='#ff7f0e', alpha=0.85)
    for i, r in enumerate(oat[::-1]):
        axes[1].text(r['overlap_pct'] + 0.5, i, f"{r['overlap_pct']:.2f}%", va='center', fontsize=7.5)
    axes[1].set_xlabel('与基线 Top 10% 重叠率（%）'); axes[1].set_xlim(0, 100)
    axes[1].set_title('单因子 OAT：权重 ×0.5 / ×1.5（其余保持基线并归一化）')
    du.add_figure_note(fig, '数据：课程成都 DEM/坡度/WorldCover/OSM 派生打分；Monte Carlo 1000 次（对数正态 σ=0.25，种子 20261227）核心稳定区占基线 Top10% 的 79.5%。', y=-0.06)
    du.save_fig(fig, OUT / 'sensitivity_chart.png', dpi=150)

    # 图 3：一票否决前后土地覆盖构成
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    cats = ['50_建成区', '40_农田', '10_树木', '30_草地', '60_裸地', '80_水体']
    xs_ = np.arange(len(cats)); wbar = 0.36
    ax.bar(xs_ - wbar / 2, [top_cov.get(c, {}).get('pct', 0) for c in cats], wbar, label='基线 Top10%', color='#1f77b4')
    ax.bar(xs_ + wbar / 2, [veto_cov.get(c, {}).get('pct', 0) for c in cats], wbar, label='建成区一票否决后 Top10%', color='#d62728')
    ax.set_xticks(xs_); ax.set_xticklabels([c.split('_')[1] for c in cats])
    ax.set_ylabel('占 Top10% 像元比例（%）'); ax.set_title('一票否决（已建成区）前后 Top 10% 土地覆盖构成')
    ax.legend(fontsize=8)
    for i, c in enumerate(cats):
        v1 = top_cov.get(c, {}).get('pct', 0); v2 = veto_cov.get(c, {}).get('pct', 0)
        ax.text(i - wbar / 2, v1 + 1, f'{v1:.1f}', ha='center', fontsize=7); ax.text(i + wbar / 2, v2 + 1, f'{v2:.1f}', ha='center', fontsize=7)
    du.add_figure_note(fig, '数据：ESA WorldCover 2021（CC BY 4.0）；一票否决仅演示“目标变了结果怎么变”，不代表规划建议。', y=-0.05)
    du.save_fig(fig, OUT / 'veto_builtup.png', dpi=150)

    summary = {
        'episode': '2-09',
        'title': '多准则决策：AHP 与适宜性评价——权重一变，结论变不变',
        'grid': {'width': W, 'height': H, 'cell_m': 10, 'crs': 'EPSG:32648'},
        'raster_storage': {'suitability_ahp.tif': 'Int16, value = score*100, nodata=-32768, restore /100', 'mc_frequency.tif': 'Byte, value = freq*255 (0=never selected), restore /255', 'core_stable.tif': 'Byte 0/1'},
        'ahp': {
            'factors': FACTORS, 'matrix': A.round(4).tolist(), 'weights': [round(float(v), 4) for v in w],
            'lambda_max': round(lam, 4), 'ci': round(ci, 4), 'ri': RI_4, 'cr': round(cr, 4), 'consistent': bool(cr < 0.10),
            'geometric_mean_weights': [round(float(v), 4) for v in gm], 'max_abs_diff_eigen_vs_gm': round(max_diff_gm, 4),
        },
        'rasterization': {'roads_pixels': roads_n, 'water_pixels': water_n, 'roads_features': n_roads, 'water_features': n_water,
                          'road_dist_p50_p90_p99_max_m': [round(float(v), 1) for v in road_pcts],
                          'water_dist_p50_p99_m': [round(float(v), 1) for v in water_pcts]},
        'baseline': {
            'score_min': round(float(suit.min()), 2), 'score_mean': round(float(suit.mean()), 2),
            'score_median': round(float(np.median(suit)), 2), 'score_max': round(float(suit.max()), 2),
            'top10_threshold': round(thr, 2), 'top10_pixels': top_n, 'top10_pct': round(top_pct, 2),
            'top10_landcover': top_cov, 'top10_mean_slope_deg': round(top_slope_mean, 2),
            'top10_mean_dist_road_m': round(top_road_mean, 1), 'top10_mean_dist_water_m': round(top_water_mean, 1),
        },
        'sensitivity': sens_rows,
        'monte_carlo': {'iterations': n_mc, 'sigma_lognormal': 0.25, 'seed': SEED,
                        'core_threshold_freq': 0.8, 'core_pixels': core_n, 'core_pct_of_baseline_top10': round(core_pct, 2),
                        'core_landcover': core_cov},
        'veto_builtup': {'top10_pixels': veto_n, 'overlap_with_baseline_pct': round(veto_overlap, 2), 'landcover': veto_cov, 'rows': veto_rows},
        'checks': {
            'grid_1640x1290': (W, H) == (1640, 1290), 'cr_lt_0.10': bool(cr < 0.10), 'cr_0.0220': bool(abs(cr - 0.0220) < 0.0005),
            'top10_211560': bool(abs(top_n - 211560) <= 2), 'top10_thr_82.59': bool(abs(thr - 82.59) < 0.05),
            'equal_overlap_85.44': bool(abs([r for r in sens_rows if r['name'] == 'equal'][0]['overlap_pct'] - 85.44) < 0.1),
            'road_x0.5_56.89': bool(abs([r for r in sens_rows if r['name'] == 'road_x0.5'][0]['overlap_pct'] - 56.89) < 0.1),
            'core_168182': bool(abs(core_n - 168182) <= 60),
        },
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'ahp': summary['ahp']['weights'], 'cr': summary['ahp']['cr'], 'top10': [summary['baseline']['top10_threshold'], top_n],
                      'core': [core_n, round(core_pct, 1)], 'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-09 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()