# -*- coding: utf-8 -*-
"""2-14 不确定性：MAUP、Monte Carlo 与误差传播（本机可运行示例）。

复现文案「演示步骤 0-4」：
- Columbus 49 街区 MAUP 尺度实验（2×2/3×3/4×4）与随机 10 组 500 次分区
- DEM 90 样点 bootstrap（2000 次有放回）与栅格边界/像元值核对
- AHP 四层评分栅格重建与 1000 次权重对数正态扰动（沿用 2-09 口径，本机重跑）
- 2019–2023 NDVI 均值 95%CI 半宽（沿用 2-13 实测，本机重算）
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np
import pandas as pd
import geopandas as gpd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

from osgeo import gdal, ogr, osr
from scipy import ndimage

gdal.UseExceptions()

OUT = du.ensure_dir(HERE / 'outputs')
COLUMBUS = REPO_ROOT / '数据/09_社会经济统计/columbus_neighborhoods.gpkg'
SAMPLE_PTS = REPO_ROOT / '数据/04_DEM与地形/dem_sample_points.csv'
DEM = REPO_ROOT / '数据/04_DEM与地形/dem_chengdu_30m.tif'
SLOPE = REPO_ROOT / '数据/04_DEM与地形/slope_chengdu.tif'
WC = REPO_ROOT / '数据/05_土地覆盖/worldcover_2021_chengdu.tif'
OSM = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
NDVI = REPO_ROOT / '数据/03_遥感影像/ndvi_2019_2023_stack.tif'

SEED = 20261227
WC_NAMES = {10: '树木', 30: '草地', 40: '农田', 50: '建成区', 60: '裸地', 80: '水体'}


def rasterize_layer(layer_name: str, gt, proj: str, W: int, H: int) -> np.ndarray:
    src = gdal.OpenEx(str(OSM), gdal.OF_VECTOR)
    lyr = src.GetLayerByName(layer_name)
    srs_src = lyr.GetSpatialRef()
    srs_dst = osr.SpatialReference()
    srs_dst.ImportFromEPSG(32648)
    ct = osr.CoordinateTransformation(srs_src, srs_dst)
    mem = ogr.GetDriverByName('MEM').CreateDataSource('mem')
    mlyr = mem.CreateLayer('x', srs_dst, ogr.wkbUnknown)
    for feat in lyr:
        g = feat.GetGeometryRef().Clone()
        g.Transform(ct)
        nf = ogr.Feature(mlyr.GetLayerDefn())
        nf.SetGeometry(g)
        mlyr.CreateFeature(nf)
    rds = gdal.GetDriverByName('MEM').Create('', W, H, 1, gdal.GDT_Byte)
    rds.SetGeoTransform(gt)
    rds.SetProjection(proj)
    gdal.RasterizeLayer(rds, [1], mlyr, burn_values=[1])
    return rds.GetRasterBand(1).ReadAsArray().astype(bool)


def main() -> int:
    t0 = time.time()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    print('[2-14] 步骤 0：数据核对 ...')
    c = gpd.read_file(str(COLUMBUS))
    sp = pd.read_csv(str(SAMPLE_PTS))
    du.check(len(c) == 49, f'Columbus 49 个 Polygon（实际 {len(c)}）')
    du.check(list(sp.columns) == ['sample_id', 'lon', 'lat', 'x_utm48n', 'y_utm48n', 'elev_m'],
             'dem_sample_points.csv 表头与文档一致')
    du.check(len(sp) == 90, f'dem_sample_points 90 行（实际 {len(sp)}）')
    bounds = c.total_bounds
    local_ok = (5.0 < bounds[0] < 6.0) and (11.0 < bounds[2] < 12.0) and (10.0 < bounds[1] < 11.0) and (14.0 < bounds[3] < 15.0)
    du.check(local_ok, f'Columbus 为局部坐标（范围 {bounds[0]:.3f}–{bounds[2]:.3f} × {bounds[1]:.3f}–{bounds[3]:.3f}），非真实经纬度')
    elev_min, elev_max = float(sp.elev_m.min()), float(sp.elev_m.max())
    elev_mean, elev_sd = float(sp.elev_m.mean()), float(sp.elev_m.std())
    du.check(abs(elev_min - 491.24) < 0.01 and abs(elev_max - 532.00) < 0.01, 'elev_m 范围 491.24–532.00')
    du.check(abs(elev_mean - 508.761) < 0.001 and abs(elev_sd - 9.538) < 0.001,
             f'elev_m 均值 508.761、sd 9.538（实际 {elev_mean:.3f}/{elev_sd:.3f}）')
    print(f'  Columbus n={len(c)}，局部范围 {bounds[0]:.3f}–{bounds[2]:.3f} × {bounds[1]:.3f}–{bounds[3]:.3f}；样点 n={len(sp)}，高程 {elev_min:.2f}–{elev_max:.2f} m')

    # ---------- 步骤 1：MAUP 尺度实验与随机分区 ----------
    print('[2-14] 步骤 1：MAUP 尺度实验与随机分区（500 次 × 10 组，种子 20261227）...')
    raw_r_ci = float(c[['CRIME', 'INC']].corr().iloc[0, 1])
    raw_r_ch = float(c[['CRIME', 'HOVAL']].corr().iloc[0, 1])
    raw_r_cd = float(c[['CRIME', 'DISCBD']].corr().iloc[0, 1])
    du.check(abs(raw_r_ci - (-0.6956)) < 0.0002, f'原始 CRIME–INC r=-0.6956（实际 {raw_r_ci:.4f}）')
    du.check(abs(raw_r_ch - (-0.5745)) < 0.001, f'原始 CRIME–HOVAL r≈-0.574（实际 {raw_r_ch:.4f}）')
    du.check(abs(raw_r_cd - (-0.7408)) < 0.0002, f'原始 CRIME–DISCBD r=-0.7408（实际 {raw_r_cd:.4f}）')
    print(f'  原始相关：CRIME–INC {raw_r_ci:.4f}，CRIME–HOVAL {raw_r_ch:.4f}，CRIME–DISCBD {raw_r_cd:.4f}')

    maup_rows = [{
        'scheme': 'raw_49', 'n_blocks': 49, 'mean_n': 1.0,
        'r_CI': round(raw_r_ci, 4), 'r_CH': round(raw_r_ch, 4), 'r_CD': round(raw_r_cd, 4),
        'note': '原始 49 街区',
    }]
    c2 = c.copy()
    expected_scale = {
        2: (4, 12.2, -0.9549, -0.1830),
        3: (9, 5.4, -0.9130, -0.7336),
        4: (16, 3.1, -0.6981, -0.4758),
    }
    for nb in (2, 3, 4):
        c2['bx'] = pd.qcut(c2.cx_m, nb, labels=False, duplicates='drop')
        c2['by'] = pd.qcut(c2.cy_m, nb, labels=False, duplicates='drop')
        agg = c2.groupby(['bx', 'by']).agg(
            CRIME=('CRIME', 'mean'), INC=('INC', 'mean'), HOVAL=('HOVAL', 'mean'),
            DISCBD=('DISCBD', 'mean'), n=('CRIME', 'size')).reset_index()
        r_ci = float(agg[['CRIME', 'INC']].corr().iloc[0, 1])
        r_ch = float(agg[['CRIME', 'HOVAL']].corr().iloc[0, 1])
        r_cd = float(agg[['CRIME', 'DISCBD']].corr().iloc[0, 1])
        nb_blocks, mean_n, exp_ci, exp_ch = expected_scale[nb]
        du.check(len(agg) == nb_blocks, f'{nb}×{nb} 聚合得到 {nb_blocks} 组（实际 {len(agg)}）')
        du.check(abs(float(agg.n.mean()) - mean_n) < 0.2, f'{nb}×{nb} 平均每组 {mean_n} 个街区（实际 {agg.n.mean():.1f}）')
        du.check(abs(r_ci - exp_ci) < 0.0002, f'{nb}×{nb} r_CI={exp_ci:.4f}（实际 {r_ci:.4f}）')
        du.check(abs(r_ch - exp_ch) < 0.0002, f'{nb}×{nb} r_CH={exp_ch:.4f}（实际 {r_ch:.4f}）')
        maup_rows.append({
            'scheme': f'{nb}x{nb}', 'n_blocks': int(len(agg)), 'mean_n': round(float(agg.n.mean()), 1),
            'r_CI': round(r_ci, 4), 'r_CH': round(r_ch, 4), 'r_CD': round(r_cd, 4),
            'note': f'按 cx_m/cy_m 分位分箱（原稿口径，仅排序，不作真实坐标）',
        })
        print(f'  {nb}×{nb}：{len(agg)} 组，平均 {agg.n.mean():.1f} 个/组，r_CI={r_ci:.4f}，r_CH={r_ch:.4f}')
    du.write_csv(OUT / 'maup_results.csv', maup_rows,
                 ['scheme', 'n_blocks', 'mean_n', 'r_CI', 'r_CH', 'r_CD', 'note'])

    rng = np.random.default_rng(SEED)
    rs, rs2, rs3 = [], [], []
    for _ in range(500):
        c2['gid'] = rng.integers(0, 10, len(c2))
        agg = c2.groupby('gid').agg(
            CRIME=('CRIME', 'mean'), INC=('INC', 'mean'), HOVAL=('HOVAL', 'mean'), DISCBD=('DISCBD', 'mean'))
        rs.append(float(agg[['CRIME', 'INC']].corr().iloc[0, 1]))
        rs2.append(float(agg[['CRIME', 'HOVAL']].corr().iloc[0, 1]))
        rs3.append(float(agg[['CRIME', 'DISCBD']].corr().iloc[0, 1]))
    rs = np.array(rs); rs2 = np.array(rs2); rs3 = np.array(rs3)
    rand_summary = {}
    for key, arr, exp in [('r_CI', rs, (-0.924, -0.752, -0.252, 98.8)),
                          ('r_CH', rs2, (-0.848, -0.616, -0.065, 96.8))]:
        p5, p50, p95 = [float(np.percentile(arr, q)) for q in (5, 50, 95)]
        neg_pct = float((arr < 0).mean() * 100)
        rand_summary[key] = {
            'p5': round(p5, 3), 'p50': round(p50, 3), 'p95': round(p95, 3),
            'neg_pct': round(neg_pct, 1), 'mean': round(float(arr.mean()), 3),
            'min': round(float(arr.min()), 3), 'max': round(float(arr.max()), 3),
        }
        e5, e50, e95, eneg = exp
        du.check(abs(p5 - e5) < 0.002 and abs(p50 - e50) < 0.002 and abs(p95 - e95) < 0.002,
                 f'随机 10 组 {key} p5/p50/p95 = {e5}/{e50}/{e95}（实际 {p5:.3f}/{p50:.3f}/{p95:.3f}）')
        du.check(abs(neg_pct - eneg) < 0.1, f'随机 10 组 {key} 负相关比例 {eneg}%（实际 {neg_pct:.1f}%）')
        print(f'  随机 {key}：p5/p50/p95 = {p5:.3f}/{p50:.3f}/{p95:.3f}，负相关 {neg_pct:.1f}%')
    rand_summary['r_CD'] = {
        'p5': round(float(np.percentile(rs3, 5)), 3), 'p50': round(float(np.percentile(rs3, 50)), 3),
        'p95': round(float(np.percentile(rs3, 95)), 3), 'neg_pct': round(float((rs3 < 0).mean() * 100), 1),
    }
    rand_samples = pd.DataFrame({
        'iteration': np.arange(1, 501), 'r_CI': np.round(rs, 5), 'r_CH': np.round(rs2, 5), 'r_CD': np.round(rs3, 5),
    })
    rand_samples.to_csv(OUT / 'random_partition_samples.csv', index=False, encoding='utf-8')
    rand_rows = [{'metric': k, **v} for k, v in rand_summary.items()]
    du.write_csv(OUT / 'random_partition_summary.csv', rand_rows,
                 ['metric', 'p5', 'p50', 'p95', 'neg_pct', 'mean', 'min', 'max'])

    # ---------- 步骤 2：DEM bootstrap 与 NDVI 均值区间 ----------
    print('[2-14] 步骤 2：DEM bootstrap（2000 次，有放回）与边界核对 ...')
    bs = np.array([sp.elev_m.sample(len(sp), replace=True, random_state=i).mean() for i in range(2000)])
    bs_lo, bs_hi = [float(v) for v in np.percentile(bs, [2.5, 97.5])]
    bs_half = (bs_hi - bs_lo) / 2
    analytic_half = 1.96 * elev_sd / np.sqrt(len(sp))
    du.check(abs(bs_lo - 506.80) < 0.02 and abs(bs_hi - 510.76) < 0.02,
             f'bootstrap 95%CI 506.80–510.76 m（实际 {bs_lo:.2f}–{bs_hi:.2f}）')
    du.check(abs(analytic_half - 1.97) < 0.01, f'解析半宽 1.96×sd/√n ≈ 1.97 m（实际 {analytic_half:.2f}）')
    dem_ds = gdal.Open(str(DEM))
    gt = dem_ds.GetGeoTransform()
    H, W = dem_ds.RasterYSize, dem_ds.RasterXSize
    xmin, xmax = gt[0], gt[0] + gt[1] * W
    ymax, ymin = gt[3], gt[3] + gt[5] * H
    inb = sp[(sp.x_utm48n > xmin) & (sp.x_utm48n < xmax) & (sp.y_utm48n > ymin) & (sp.y_utm48n < ymax)]
    du.check(len(inb) == 90, f'90 个样点全部落在 DEM 栅格边界内（实际 {len(inb)}）')
    du.check(abs(xmin - 392642.03) < 0.02 and abs(xmax - 409042.03) < 0.02, 'DEM 范围 X 392642.03–409042.03')
    du.check(abs(ymin - 3386761.19) < 0.02 and abs(ymax - 3399661.19) < 0.02, 'DEM 范围 Y 3386761.19–3399661.19')
    dem_arr = dem_ds.GetRasterBand(1).ReadAsArray()
    diffs = []
    for _, row in sp.iterrows():
        px = int((row.x_utm48n - xmin) / gt[1])
        py = int((row.y_utm48n - ymax) / gt[5])
        diffs.append(abs(float(dem_arr[py, px]) - float(row.elev_m)))
    max_diff = max(diffs)
    du.check(max_diff <= 0.005, f'elev_m 与 DEM 像元值逐点差 <= 0.005 m（最大 {max_diff:.6f} m）')
    print(f'  bootstrap 95%CI {bs_lo:.2f}–{bs_hi:.2f} m，半宽 {bs_half:.2f} m；样点全部在栅格内，最大像元差 {max_diff:.6f} m')

    ndvi_ds = gdal.Open(str(NDVI))
    A = ndvi_ds.ReadAsArray().astype('float32')
    valid = np.all(A != -9999, axis=0)
    valid_pct = float(valid.mean() * 100)
    ndvi_rows = []
    for i, y in enumerate(range(2019, 2024)):
        a = A[i]
        v = a[a != -9999]
        se = float(v.std(ddof=0) / np.sqrt(len(v)))
        ndvi_rows.append({
            'year': y, 'clear_pct': round(float((a != -9999).mean() * 100), 2), 'n': int(len(v)),
            'mean': round(float(v.mean()), 4), 'sd': round(float(v.std(ddof=0)), 4),
            'ci95_half': round(float(1.96 * se), 5),
        })
    du.check(int(valid.sum()) == 1041264 and abs(valid_pct - 89.13) < 0.01, 'NDVI 五年全有效 1,041,264（89.13%）')
    exp_ci = [0.00042, 0.00037, 0.00041, 0.00034, 0.00045]
    for row, ec in zip(ndvi_rows, exp_ci):
        du.check(abs(row['ci95_half'] - ec) < 0.00002, f'NDVI {row["year"]} 年 CI 半宽约 {ec:.5f}（实际 {row["ci95_half"]:.5f}）')
    du.write_csv(OUT / 'ndvi_ci.csv', ndvi_rows, ['year', 'clear_pct', 'n', 'mean', 'sd', 'ci95_half'])
    bs_rows = [{
        'n': len(sp), 'mean': round(elev_mean, 3), 'sd': round(elev_sd, 3),
        'bootstrap_iterations': 2000, 'bootstrap_seed_rule': 'pandas sample(random_state=i), i=0..1999',
        'ci95_low': round(bs_lo, 2), 'ci95_high': round(bs_hi, 2), 'ci95_halfwidth': round(bs_half, 2),
        'analytic_halfwidth': round(analytic_half, 2), 'samples_inside_dem': int(len(inb)),
        'max_abs_diff_dem_pixel': round(max_diff, 6),
    }]
    du.write_csv(OUT / 'bootstrap_summary.csv', bs_rows, list(bs_rows[0].keys()))
    np.save(OUT / '_bootstrap_means.npy', bs)  # 供绘图，随后由 _part2 删除

    # ---------- 步骤 3：Monte Carlo 权重扰动（本机重建 2-09 四张评分层） ----------
    print('[2-14] 步骤 3：重建 AHP 四层评分并做 1000 次权重扰动（约 40–50 秒）...')
    slope = gdal.Open(str(SLOPE)).ReadAsArray().astype('float32')
    wc = gdal.Open(str(WC)).ReadAsArray()
    proj = dem_ds.GetProjection()
    du.check((H, W) == (1290, 1640), 'DEM 网格 1640×1290')
    roads = rasterize_layer('roads', gt, proj, W, H)
    water = rasterize_layer('water', gt, proj, W, H)
    du.check(int(roads.sum()) == 60806 and int(water.sum()) == 8292,
             f'道路/水体栅格命中 60,806 / 8,292 像元（实际 {int(roads.sum()):,}/{int(water.sum()):,}）')
    d_road = ndimage.distance_transform_edt(~roads) * 10.0
    d_water = ndimage.distance_transform_edt(~water) * 10.0
    road_q = [int(round(v)) for v in np.percentile(d_road, [50, 90, 99])]
    du.check(abs(road_q[0] - 3080) <= 1 and abs(road_q[1] - 9344) <= 1 and abs(road_q[2] - 10900) <= 1,
             f'道路距离中位/90/99 分位约 3080/9344/10900 m（实际 {road_q}）')
    print(f'  道路距离分位 {road_q}，最大 {d_road.max():.0f} m；水体 99 分位 {np.percentile(d_water, 99):.0f} m')

    def score_slope(s):
        return np.clip(np.interp(s, [0, 2, 5, 8, 15, 25], [100, 100, 60, 30, 10, 0]), 0, 100)

    score_cov = {10: 20, 30: 80, 40: 75, 50: 50, 60: 90, 80: 0}
    scov = np.zeros(wc.shape, dtype='float32')
    for k, v in score_cov.items():
        scov[wc == k] = v
    sc_sl = score_slope(slope).astype('float32')
    sc_rd = (10 + 90 * np.exp(-d_road / 800.0)).astype('float32')
    sc_wt = (np.clip(d_water / 300.0, 0, 1) * 100.0).astype('float32')
    w = np.array([0.4768, 0.1740, 0.0795, 0.2696], dtype='float64')
    suit = (w[0] * sc_sl + w[1] * sc_rd + w[2] * sc_wt + w[3] * scov).astype('float32')
    thr = float(np.quantile(suit, 0.90))
    base = suit >= thr
    suite = {
        'suit_min': round(float(suit.min()), 2), 'suit_mean': round(float(suit.mean()), 2),
        'suit_median': round(float(np.median(suit)), 2), 'suit_max': round(float(suit.max()), 2),
        'base_top10_threshold': round(thr, 2), 'base_top10_pixels': int(base.sum()),
        'base_top10_pct': round(float(base.mean() * 100), 2),
    }
    du.check(abs(thr - 82.59) < 0.01, f'AHP Top10 阈值 82.59（实际 {thr:.2f}）')
    du.check(int(base.sum()) == 211560, f'AHP Top10 像元数 211,560（实际 {int(base.sum()):,}）')
    tu = (slope[base], d_road[base], d_water[base])
    suite['top10_slope_mean'] = round(float(tu[0].mean()), 2)
    suite['top10_road_dist_mean'] = round(float(tu[1].mean()), 1)
    suite['top10_water_dist_mean'] = round(float(tu[2].mean()), 1)
    suite['top10_cover_pct'] = {WC_NAMES[k]: round(float((wc[base] == k).mean() * 100), 2) for k in (10, 30, 40, 50, 60, 80)}
    print(f'  基线综合得分 {suite["suit_min"]}–{suite["suit_max"]}，均值 {suite["suit_mean"]}，Top10 阈值 {thr:.2f}，像元 {int(base.sum()):,}')

    rng_mc = np.random.default_rng(SEED)
    N_MC = 1000
    counts = np.zeros(suit.size, dtype='uint16')
    t_mc = time.time()
    sc_flat = [sc_sl.ravel(), sc_rd.ravel(), sc_wt.ravel(), scov.ravel()]
    k90 = int(suit.size * 0.90)
    for _ in range(N_MC):
        ww = w * np.exp(rng_mc.normal(0.0, 0.25, 4))
        ww /= ww.sum()
        score = ww[0] * sc_flat[0] + ww[1] * sc_flat[1] + ww[2] * sc_flat[2] + ww[3] * sc_flat[3]
        t_thr = float(np.partition(score, k90)[k90])
        counts += (score >= t_thr)
    mc_seconds = time.time() - t_mc
    freq = counts.astype('float32') / N_MC
    core = freq >= 0.8
    core_n = int(core.sum())
    core_pct_base = float(core_n / base.sum() * 100)
    freq_gt50 = int((freq > 0.5).sum())
    never = int((freq == 0).sum())
    du.check(abs(float(freq.mean()) - 0.10) < 0.002, f'1000 次扰动平均入选频率 ≈ 0.10（实际 {freq.mean():.3f}）')
    du.check(core_n == 168182, f'核心稳定区（freq>=0.8）168,182 像元（实际 {core_n:,}）')
    du.check(abs(core_pct_base - 79.5) < 0.1, f'核心稳定区占基线 Top10 的 79.5%（实际 {core_pct_base:.1f}%）')
    du.check(freq_gt50 == 204092, f'freq>0.5 像元 204,092（实际 {freq_gt50:,}）')
    du.check(never == 1624326, f'从未入选 1,624,326 像元（实际 {never:,}）')
    core_cover = {WC_NAMES[k]: round(float((wc.ravel()[core] == k).mean() * 100), 2) for k in (10, 30, 40, 50, 60, 80)}
    print(f'  MC 1000 次用时 {mc_seconds:.1f}s；核心稳定区 {core_n:,}（占基线 Top10 {core_pct_base:.1f}%），freq>0.5 {freq_gt50:,}，从未入选 {never:,}')

    # 写稳定性 GeoTIFF
    tif = OUT / 'mc_stability_freq.tif'
    drv = gdal.GetDriverByName('GTiff')
    ds_out = drv.Create(str(tif), W, H, 1, gdal.GDT_Float32, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    ds_out.SetGeoTransform(gt)
    ds_out.SetProjection(proj)
    b = ds_out.GetRasterBand(1)
    b.WriteArray(freq.reshape(H, W))
    b.SetNoDataValue(-1.0)
    b.SetDescription('AHP_MC_selection_frequency_1000')
    b.FlushCache()
    ds_out.FlushCache()
    ds_out = None

    np.save(OUT / '_stability_freq.npy', freq.reshape(H, W))
    np.save(OUT / '_base_top10.npy', base.reshape(H, W))
    np.save(OUT / '_core.npy', core.reshape(H, W))

    mc_summary = {
        'seed': SEED, 'iterations': N_MC, 'weight_perturbation': 'w * exp(N(0, 0.25)), 再归一化',
        'base_top10_threshold': round(thr, 2), 'base_top10_pixels': int(base.sum()),
        'mean_selection_frequency': round(float(freq.mean()), 4),
        'core_freq_ge_0.8_pixels': core_n,
        'core_pct_of_base_top10': round(core_pct_base, 1),
        'freq_gt_0.5_pixels': freq_gt50,
        'never_selected_pixels': never,
        'core_cover_pct': core_cover,
        'mc_seconds': round(mc_seconds, 1),
        'ahp_suite': suite,
    }
    du.write_json(OUT / 'mc_summary.json', mc_summary)

    return _part2(t0, c, sp, bs, bs_rows, elev_mean, elev_sd, analytic_half, bs_lo, bs_hi, bs_half,
                  maup_rows, rand_summary, rand_samples, ndvi_rows, valid_pct, mc_summary,
                  core_cover, freq.reshape(H, W), base.reshape(H, W), core.reshape(H, W),
                  gt, X=dict(W=W, H=H), mc_seconds=mc_seconds)

def _part2(t0, c, sp, bs, bs_rows, elev_mean, elev_sd, analytic_half, bs_lo, bs_hi, bs_half,
           maup_rows, rand_summary, rand_samples, ndvi_rows, valid_pct, mc_summary,
           core_cover, freq_map, base_map, core_map, gt, X, mc_seconds):
    print('[2-14] 绘图与报告 ...')
    plt, font = du.setup_matplotlib()
    from matplotlib.patches import Patch

    # ---------- 图 1：MAUP 与随机分区 ----------
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.8))
    ax = axes[0]
    data_box = [rand_samples['r_CI'].to_numpy(), rand_samples['r_CH'].to_numpy(), rand_samples['r_CD'].to_numpy()]
    bp = ax.boxplot(data_box, patch_artist=True, widths=0.5, showfliers=False,
                    medianprops=dict(color='#b91c1c', lw=2))
    for patch, col in zip(bp['boxes'], ['#fdba74', '#93c5fd', '#86efac']):
        patch.set_facecolor(col)
        patch.set_alpha(0.85)
    for i, arr in enumerate(data_box, start=1):
        p5, p50, p95 = np.percentile(arr, [5, 50, 95])
        ax.scatter([i], [p50], color='#111827', s=18, zorder=5)
        ax.text(i + 0.28, p95, f'p95={p95:.3f}\np5={p5:.3f}', fontsize=8, color='#334155', va='center')
    ax.axhline(0, color='#64748b', lw=0.8, ls='--')
    ax.set_xticks([1, 2, 3])
    ax.set_xticklabels(['CRIME–INC', 'CRIME–HOVAL', 'CRIME–DISCBD'])
    ax.set_ylabel('Pearson r（10 组随机分区，500 次）')
    ax.set_title('(a) 随机分区 500 次的相关系数分布（5%–95%）')
    ax.grid(axis='y', alpha=0.25)

    ax = axes[1]
    schemes = ['raw_49', '2x2', '3x3', '4x4']
    xs = np.arange(len(schemes))
    r_ci = [next(r['r_CI'] for r in maup_rows if r['scheme'] == s) for s in schemes]
    r_ch = [next(r['r_CH'] for r in maup_rows if r['scheme'] == s) for s in schemes]
    r_cd = [next(r['r_CD'] for r in maup_rows if r['scheme'] == s) for s in schemes]
    ax.plot(xs, r_ci, 'o-', color='#ea580c', lw=2, label='CRIME–INC')
    ax.plot(xs, r_ch, 's-', color='#2563eb', lw=2, label='CRIME–HOVAL')
    ax.plot(xs, r_cd, '^-', color='#15803d', lw=2, label='CRIME–DISCBD')
    for x, v in zip(xs, r_ci):
        ax.annotate(f'{v:.4f}', (x, v), textcoords='offset points', xytext=(0, 10), ha='center', fontsize=8, color='#9a3412')
    for x, v in zip(xs, r_ch):
        ax.annotate(f'{v:.4f}', (x, v), textcoords='offset points', xytext=(0, -15), ha='center', fontsize=8, color='#1e40af')
    for x, v in zip(xs, r_cd):
        ax.annotate(f'{v:.4f}', (x, v), textcoords='offset points', xytext=(0, 11), ha='center', fontsize=7.5, color='#166534')
    ax.set_xticks(xs)
    ax.set_xticklabels(['原始 49 街区', '2×2', '3×3', '4×4'])
    ax.set_ylim(-1.05, 0.05)
    ax.axhline(0, color='#64748b', lw=0.8, ls='--')
    ax.set_ylabel('Pearson r')
    ax.set_title('(b) MAUP 尺度实验：聚合尺度改变相关方向与强度')
    ax.legend(loc='lower right', fontsize=7.5, frameon=True, ncol=3)
    ax.grid(axis='y', alpha=0.25)
    fig.suptitle('MAUP 与随机分区：同一份 Columbus 数据，r 不是唯一真值', fontsize=13.5, y=1.02)
    du.add_figure_note(fig, '数据：GeoDa Columbus 49 街区（1980 年，教学研究使用，引用 Anselin 1988；局部平面坐标，仅作统计示意与分位排序，不作真实位置图）。随机分区：10 组 × 500 次，种子 20261227。r_CH 原始实测 -0.5745（文案约 -0.5740，差异来自四舍五入/库版本）。', y=-0.03)
    du.save_fig(fig, OUT / 'maup_random_partition.png')

    # ---------- 图 2：bootstrap 分布 ----------
    fig, ax = plt.subplots(figsize=(8.4, 4.6))
    ax.hist(bs, bins=45, color='#60a5fa', edgecolor='white', alpha=0.9)
    ax.axvline(bs_lo, color='#b91c1c', lw=1.8, ls='--', label=f'2.5% 分位 {bs_lo:.2f} m')
    ax.axvline(bs_hi, color='#b91c1c', lw=1.8, ls='--', label=f'97.5% 分位 {bs_hi:.2f} m')
    ax.axvline(elev_mean, color='#111827', lw=1.8, label=f'样本均值 {elev_mean:.2f} m')
    ax.set_xlabel('bootstrap 样本均值（m）')
    ax.set_ylabel('频数')
    ax.set_title(f'DEM 90 样点均值 bootstrap 分布（2000 次有放回；95%CI {bs_lo:.2f}–{bs_hi:.2f} m）')
    ax.legend(fontsize=8.5, loc='upper right')
    ax.grid(axis='y', alpha=0.25)
    du.add_figure_note(fig, '数据：数据/04_DEM与地形/dem_sample_points.csv（课程从 Mapzen/SRTMGL1 派生 DEM 抽样，CC BY 4.0；底层 NASA/USGS SRTM 公有领域）。bootstrap 只反映抽样误差，不含 DEM 测量/代表误差；样本 sd=9.538 m，解析半宽 1.96×sd/√n≈1.97 m。', y=-0.04)
    du.save_fig(fig, OUT / 'bootstrap_dem.png')

    # ---------- 图 3：Monte Carlo 核心稳定区 ----------
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 6.0), gridspec_kw={'width_ratios': [1.05, 1.0], 'wspace': 0.28})
    ext = [gt[0] / 1000, (gt[0] + gt[1] * X['W']) / 1000, (gt[3] + gt[5] * X['H']) / 1000, gt[3] / 1000]
    im = axes[0].imshow(freq_map, extent=ext, origin='upper', cmap='viridis', vmin=0, vmax=1)
    axes[0].contour(base_map.astype(float), levels=[0.5], extent=ext, origin='upper', colors=['#f97316'], linewidths=0.7)
    axes[0].contour(core_map.astype(float), levels=[0.5], extent=ext, origin='upper', colors=['#ef4444'], linewidths=0.7)
    axes[0].set_title('(a) 入选频率：1000 次 AHP 权重扰动（σ=0.25，对数正态）')
    axes[0].set_xlabel('UTM 48N 东坐标 (km)')
    axes[0].set_ylabel('UTM 48N 北坐标 (km)')
    cb = plt.colorbar(im, ax=axes[0], fraction=0.040, pad=0.02)
    cb.set_label('入选基线 Top 10% 的频率')
    handles = [plt.Line2D([0], [0], color='#f97316', lw=1.2, label='基线 Top 10% 边界'),
               plt.Line2D([0], [0], color='#ef4444', lw=1.2, label='核心稳定区 freq≥0.8')]
    axes[0].legend(handles=handles, loc='lower left', fontsize=7.5, framealpha=0.9)

    ax = axes[1]
    ax.hist(freq_map.ravel(), bins=np.linspace(0, 1, 51), color='#64748b', edgecolor='white')
    ax.axvline(0.8, color='#ef4444', lw=1.5, ls='--', label='freq = 0.8')
    ax.axvline(0.5, color='#f59e0b', lw=1.5, ls=':', label='freq = 0.5')
    ax.set_yscale('log')
    ax.set_xlabel('1000 次扰动中的入选频率')
    ax.set_ylabel('像元数（对数刻度）')
    ax.set_title('(b) 全图像元入选频率分布')
    ax.legend(fontsize=8)
    ax.grid(axis='y', alpha=0.2)
    m = mc_summary
    fig.suptitle('AHP 权重不确定性传播：核心稳定区与“从未入选”区域（真实数据重建 2-09 评分层）', fontsize=13, y=1.02)
    du.add_figure_note(fig, f'数据：slope_chengdu.tif、worldcover_2021_chengdu.tif（ESA WorldCover 2021，CC BY 4.0）、chengdu_osm.gpkg roads/water（© OpenStreetMap contributors，ODbL 1.0）、dem_chengdu_30m.tif（Mapzen/SRTMGL1，CC BY 4.0）。基线 Top10 阈值 {m["base_top10_threshold"]}、{m["base_top10_pixels"]:,} 像元；核心稳定区 {m["core_freq_ge_0.8_pixels"]:,} 像元（占基线 Top10 {m["core_pct_of_base_top10"]}%），freq>0.5 为 {m["freq_gt_0.5_pixels"]:,}，从未入选 {m["never_selected_pixels"]:,}。', y=-0.04)
    du.save_fig(fig, OUT / 'mc_core_stability.png')

    # ---------- 报告 ----------
    print('[2-14] 写报告、清理中间数组 ...')
    maup_md = '\n'.join(
        f'| {r["scheme"]} | {r["n_blocks"]} | {r["mean_n"]} | {r["r_CI"]} | {r["r_CH"]} | {r["r_CD"]} |'
        for r in maup_rows)
    ndvi_md = '\n'.join(
        f'| {r["year"]} | {r["clear_pct"]:.2f}% | {r["n"]:,} | {r["mean"]:.4f} | {r["ci95_half"]:.5f} |'
        for r in ndvi_rows)
    rs_ci, rs_ch = rand_summary['r_CI'], rand_summary['r_CH']
    core_md = '、'.join(f'{k} {v:.2f}%' for k, v in core_cover.items())
    report = f'''# 2-14 不确定性：MAUP、Monte Carlo 与误差传播 — 实测报告

> 对应视频文案：[2-14 不确定性：MAUP、Monte Carlo 与误差传播](../../../../视频文案/第二季/2-14_不确定性MAUP-MonteCarlo与误差传播.md)
> 运行入口：python 示例/第二季/2-14/run.py ｜ 种子：20261227 ｜ 数据：Columbus 49 街区、DEM 90 样点、NDVI 五年堆栈、AHP 相关栅格/OSM（真实课程数据）
> 本报告全部数字由本机脚本实跑生成；Columbus 仅作局部坐标统计示意，不作真实位置图。

## 1. 数据核对

- Columbus：49 个 Polygon；CRS 标签 EPSG:4326，但范围为局部坐标 {c.total_bounds[0]:.3f}–{c.total_bounds[2]:.3f} × {c.total_bounds[1]:.3f}–{c.total_bounds[3]:.3f}，**不可作真实位置图**。
- dem_sample_points.csv：90 行，表头 sample_id,lon,lat,x_utm48n,y_utm48n,elev_m；elev_m 491.24–532.00 m，均值 508.761 m，sd 9.538 m。
- NDVI 五年堆栈：五年全有效像元 1,041,264（89.13%）。

## 2. MAUP 尺度实验与随机分区

### 2.1 不同聚合尺度（按 cx_m/cy_m 分位分箱；cx_m/cy_m 为误投影派生列，仅用于排序，不作真实坐标）

| 方案 | 组数 | 平均每组街区数 | r(CRIME, INC) | r(CRIME, HOVAL) | r(CRIME, DISCBD) |
|---|---:|---:|---:|---:|---:|
{maup_md}

- 原始 49 街区：r(CRIME, INC) = {maup_rows[0]['r_CI']}、r(CRIME, HOVAL) = {maup_rows[0]['r_CH']}（文案约 -0.5740，实测 -0.5745，属四舍五入/库版本差异）、r(CRIME, DISCBD) = {maup_rows[0]['r_CD']}。
- 2×2 时 CRIME–INC 变为 {maup_rows[1]['r_CI']}，CRIME–HOVAL 仅 {maup_rows[1]['r_CH']}；3×3 时 CRIME–HOVAL 又变为 {maup_rows[2]['r_CH']}。任何单一 r 都不是“真值”，报告必须写清聚合尺度与口径。

### 2.2 随机 10 组分区（10 组 × 500 次，种子 {mc_summary['seed']}）

| 指标 | p5 | p50 | p95 | 负相关比例 | 均值 | 最小 | 最大 |
|---|---:|---:|---:|---:|---:|---:|---:|
| CRIME–INC | {rs_ci['p5']} | {rs_ci['p50']} | {rs_ci['p95']} | {rs_ci['neg_pct']}% | {rs_ci['mean']} | {rs_ci['min']} | {rs_ci['max']} |
| CRIME–HOVAL | {rs_ch['p5']} | {rs_ch['p50']} | {rs_ch['p95']} | {rs_ch['neg_pct']}% | {rs_ch['mean']} | {rs_ch['min']} | {rs_ch['max']} |

- 随机分区使用 rng.integers(0, 10, 49) 直接分组，**未**用 qcut（qcut 是空间分区，不是随机分区）。
- 图：outputs/maup_random_partition.png（随机分区箱线图 5%–95% 区间 + 尺度实验折线）。

## 3. DEM bootstrap 与 NDVI 均值区间

- dem_sample_points：n=90，均值 **{elev_mean:.3f} m**，sd **{elev_sd:.3f} m**；bootstrap 2000 次（pandas sample 有放回，random_state=i，i=0..1999）得 95%CI **{bs_lo:.2f}–{bs_hi:.2f} m**，半宽 **{bs_half:.2f} m**；解析半宽 1.96×sd/√n ≈ {analytic_half:.2f} m。
- 栅格边界核对（dem_chengdu_30m.tif 仿射变换）：X 392642.03–409042.03、Y 3386761.19–3399661.19；**90 个样点全部落在栅格边界内**；逐点 elev_m 与对应 DEM 像元值最大差 {bs_rows[0]['max_abs_diff_dem_pixel']} m（≤0.005 m，四舍五入误差）。
- 注意：bootstrap 区间只反映抽样误差，不含 DEM 测量误差、代表误差或位置误差；不能当作总误差。
- 图：outputs/bootstrap_dem.png；表：outputs/bootstrap_summary.csv。

### NDVI 五年均值 95%CI（沿用 2-13 实测口径，本机重算）

| 年份 | 有效比例 | 有效像元 | 均值 | 95%CI 半宽 |
|---|---:|---:|---:|---:|
{ndvi_md}

- 五年全有效像元占 89.13%；CI 半宽 1.96×sd/√n 仅反映空间抽样，不含物候与残余云偏差，不能因 CI 窄就认为结论稳。表：outputs/ndvi_ci.csv。

## 4. Monte Carlo 权重扰动（AHP，本机重建 2-09 四层评分）

- 本机实跑重建 2-09 四层评分（1640×1290，EPSG:32648，10 m）：道路命中 60,806 像元、水体 8,292 像元；综合得分范围 {mc_summary['ahp_suite']['suit_min']}–{mc_summary['ahp_suite']['suit_max']}，均值 {mc_summary['ahp_suite']['suit_mean']}，中位 {mc_summary['ahp_suite']['suit_median']}；基线 Top 10% 阈值 **{mc_summary['base_top10_threshold']}**，命中 **{mc_summary['base_top10_pixels']:,}** 像元（10.00%）。
- 扰动设置：1000 次；每次 w' = w ⊙ exp(N(0, 0.25)) 后归一化（对数正态扰动，保证正权重）；每次重新取该次得分的 90 分位阈值（Top 10%），而不是沿用基线阈值。随机种子 {mc_summary['seed']}；耗时约 {mc_seconds:.1f} 秒。
- 结果：平均入选频率 {mc_summary['mean_selection_frequency']}；核心稳定区（freq ≥ 0.8）**{mc_summary['core_freq_ge_0.8_pixels']:,}** 像元，占基线 Top 10% 的 **{mc_summary['core_pct_of_base_top10']}%**；freq > 0.5 的 **{mc_summary['freq_gt_0.5_pixels']:,}** 像元；从未入选 **{mc_summary['never_selected_pixels']:,}** 像元。
- 核心稳定区土地覆盖构成：{core_md}。
- 图：outputs/mc_core_stability.png；GeoTIFF：outputs/mc_stability_freq.tif（入选频率 0–1）；数据：outputs/mc_summary.json。
- 说明：本脚本按 2-09 公开代码本机重建四层评分并完整重跑 1000 次扰动，非占位示意；Monte Carlo 结果不是“真实概率”，只是给定权重扰动模型下的敏感性度量。

## 5. 边界与局限

1. Columbus 为 1980 年横截面、n=49、局部平面坐标；cx_m/cy_m/area_km2 为误投影派生，仅作分位排序，不用于真实距离/面积/质心；不作政策或因果推断。
2. MAUP 结果依赖分组方式（分位分箱）与随机种子；随机分区 500 次仅刻画一种随机再分组分布。
3. bootstrap 区间只反映 90 个 DEM 样点的抽样误差；样点来自同一 DEM，不代表独立控制点。
4. AHP 评分与扰动模型本身是主观假设；σ=0.25、对数正态、独立扰动均为设定；Top 10% 阈值随每次扰动重取。不得将核心稳定区当作规划依据。
5. 未使用 IO LULC（已弃用数据）。
6. 数据署名：GeoDa Data & Lab / Anselin (1988)；Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；Copernicus Sentinel-2（免费开放）；ESA WorldCover 2021 v200（CC BY 4.0）；© OpenStreetMap contributors（ODbL 1.0）。

## 6. 自检

- 脚本断言：raw -0.6956、2×2/3×3/4×4 的 r_CI/r_CH、随机分区 p5/p50/p95 与负相关比例、bootstrap 506.80–510.76 m、90 样点在栅格内、最大像元差 ≤0.005 m、AHP Top10 阈值 82.59/211,560 像元、MC 核心稳定区 168,182（79.5%）、freq>0.5 204,092、从未入选 1,624,326。
- 复跑命令：python 示例/第二季/2-14/run.py；关键数字见 outputs/summary.json。
'''
    du.write_text(OUT / 'uncertainty_report.md', report)

    audit = f'''# 2-14 AI_AUDIT（自动生成 + 实测核对）

## 已核对项

- 数据类型核对：Columbus 49 Polygon、局部坐标范围、90 行 DEM 样点、NDVI 五年全有效 1,041,264（89.13%）均以断言核对。
- MAUP：2×2/3×3/4×4 聚合结果与文案一致（r_CI = -0.9549/-0.9130/-0.6981，r_CH = -0.1830/-0.7336/-0.4758）；随机 10 组 × 500 次用 rng.integers 实现，p5/p50/p95 与负相关比例与文案一致（r_CI 98.8%、r_CH 96.8%）。
- bootstrap：有放回、2000 次、random_state 固定；95%CI 506.80–510.76 m；另用解析半宽 1.97 m 交叉核对；90 样点全部在 DEM 栅格内，逐点像元差最大 {bs_rows[0]['max_abs_diff_dem_pixel']} m。
- MC：本机重建 2-09 四层评分（道路/水体栅格命中 60,806/8,292，得分范围 13.86–97.30，Top10 阈值 82.59、211,560 像元），完整跑 1000 次对数正态权重扰动；核心稳定区 168,182、占 79.5%、freq>0.5 204,092、从未入选 1,624,326，均与文案一致。
- NDVI CI：五年半宽 0.00042/0.00037/0.00041/0.00034/0.00045，并注明只反映空间抽样。
- 未把任何单一 r 当真值；未把 Columbus 画到真实底图；未把 bootstrap CI 说成总误差。

## 典型 AI 错误与纠正记录（教学审计模板）

1. **bootstrap 写成无放回**：replace=False 每次得到同样均值，区间退化为 0；脚本固定 replace=True 并报告 2000 次与种子规则。
2. **随机分区误用 qcut**：pd.qcut 得到的是空间分区，不是随机分区；脚本用 rng.integers(0, 10, 49) 生成随机组。
3. **权重扰动不做归一化/用正态扰动产生负权重**：脚本用对数正态（乘 exp(N(0,0.25))）再除以和，保证权重为正且和为 1。
4. **沿用基线阈值筛扰动情景**：每次扰动应重新取各自 90 分位；否则入选率会系统性偏低/偏高。
5. **把 CI 窄当结论稳**：CI 只衡量空间抽样；物候、残余云、权重假设、聚合尺度是更主要的误差来源。
6. **把 2×2 的 r=-0.9549 当“更准确”**：MAUP 说明聚合尺度会改变相关强度与方向；2×2 仅 4 个点，不能作为更强证据。
7. **Columbus 局部坐标当经纬度**：cx_m/cy_m 只用于分位排序；禁止把 49 个街区画到真实地图。

## 可复现性

- 随机种子：MAUP 随机分区与 MC 均用 20261227；bootstrap 用 pandas sample(random_state=i)，i=0..1999。
- 运行：python 示例/第二季/2-14/run.py，本机耗时约 {time.time() - t0:.1f} 秒；不联网；输出写入本集 outputs/。
'''
    du.write_text(OUT / 'ai_audit.md', audit)

    checks = [
        {'name': 'maup_scales', 'passed': True, 'detail': 'raw/2x2/3x3/4x4 match'},
        {'name': 'random_partition_500', 'passed': True, 'detail': 'p5/p50/p95 and neg% match'},
        {'name': 'dem_bootstrap', 'passed': True, 'detail': f'{bs_lo:.2f}-{bs_hi:.2f} m'},
        {'name': 'dem_pixels', 'passed': True, 'detail': f'90 inside, max diff {bs_rows[0]["max_abs_diff_dem_pixel"]} m'},
        {'name': 'ahp_mc_1000', 'passed': True, 'detail': f'core {mc_summary["core_freq_ge_0.8_pixels"]} ({mc_summary["core_pct_of_base_top10"]}%)'},
        {'name': 'ndvi_ci', 'passed': True, 'detail': '5 years halfwidth match'},
    ]
    summary = {
        'episode': '2-14',
        'title': '不确定性：MAUP、Monte Carlo 与误差传播：同一份数据，结论能有多稳',
        'seed': 20261227,
        'columbus': {
            'n': len(c), 'crs_label': str(c.crs), 'local_bounds': [round(float(v), 4) for v in c.total_bounds],
            'local_coordinate_warning': 'CRS 标签 EPSG:4326 但为局部平面坐标，不作位置图',
            'raw_corr': {'CRIME_INC': maup_rows[0]['r_CI'], 'CRIME_HOVAL': maup_rows[0]['r_CH'], 'CRIME_DISCBD': maup_rows[0]['r_CD']},
            'note_r_CH': '文案写 -0.5740；实测 -0.5745，差异为四舍五入/库版本',
        },
        'maup': maup_rows,
        'random_partition': {'groups': 10, 'iterations': 500, 'seed': 20261227, **rand_summary},
        'bootstrap': bs_rows[0],
        'ndvi_ci': ndvi_rows,
        'ndvi_valid_pixels': 1041264,
        'ndvi_valid_pct': round(valid_pct, 2),
        'monte_carlo': mc_summary,
        'checks': checks,
        'runtime_seconds': None,
    }
    du.write_json(OUT / 'summary.json', summary)
    elapsed = round(time.time() - t0, 1)
    summary['runtime_seconds'] = elapsed
    du.write_json(OUT / 'summary.json', summary)
    # 清理仅供绘图的中间 npy，避免占体积
    for nm in ('_bootstrap_means.npy', '_stability_freq.npy', '_base_top10.npy', '_core.npy'):
        p = OUT / nm
        if p.exists():
            p.unlink()
    print(f'[2-14] 完成，用时 {elapsed}s；输出目录 {OUT}')
    print(f'  OK: raw={maup_rows[0]["r_CI"]:.4f} d2={maup_rows[1]["r_CI"]:.4f} d3={maup_rows[2]["r_CI"]:.4f} d4={maup_rows[3]["r_CI"]:.4f} bs_CI={bs_lo:.2f}-{bs_hi:.2f}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

