# -*- coding: utf-8 -*-
"""2-08 地统计：变异函数与克里金——90 个平缓样点能告诉我们什么。

从仓库根运行：python 示例/第二季/2-08/run.py
全部指标基于 数据/04_DEM与地形/dem_sample_points.csv 与 dem_chengdu_30m.tif 真实数据计算。
输出写入本集 outputs/；预测表面为降采样（100 m）教学演示，不作工程测量。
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

from scipy.spatial.distance import pdist, squareform
from osgeo import gdal, osr
import geopandas as gpd
from shapely.geometry import Point

gdal.UseExceptions()
SEED = 20261227
OUT = HERE / 'outputs'


def empirical_variogram(xy_km, z, nbins=12, max_frac=0.6):
    h = pdist(xy_km)
    sv = 0.5 * (z[:, None] - z[None, :]) ** 2
    iu = np.triu_indices(len(z), k=1)
    gv = sv[iu]
    edges = np.linspace(0.0, h.max() * max_frac, nbins)
    centers, gammas, counts, lows, highs = [], [], [], [], []
    for k in range(len(edges) - 1):
        m = (h >= edges[k]) & (h < edges[k + 1])
        if m.any():
            centers.append(float((edges[k] + edges[k + 1]) / 2.0))
            gammas.append(float(gv[m].mean()))
            counts.append(int(m.sum()))
            lows.append(float(edges[k])); highs.append(float(edges[k + 1]))
    return {'h': h, 'gv': gv, 'centers': centers, 'gammas': gammas, 'counts': counts, 'lows': lows, 'highs': highs}


def fit_exponential(centers, gammas, nug_range=(0, 200), ps_range=(50, 1200), rg_range=(2, 30)):
    best = (float('inf'), None)
    for nug in range(nug_range[0], nug_range[1] + 1):
        for ps in range(ps_range[0], ps_range[1] + 1, 50):
            for rg in range(rg_range[0], rg_range[1] + 1):
                pred = nug + ps * (1.0 - np.exp(-np.array(centers) / rg))
                sse = float(((pred - np.array(gammas)) ** 2).sum())
                if sse < best[0]:
                    best = (sse, (nug, ps, rg))
    nug, ps, rg = best[1]
    return {'nugget': nug, 'partial_sill': ps, 'range_km': rg, 'sill': nug + ps, 'sse': round(best[0], 2),
            'hit_range_bound': rg == rg_range[1], 'hit_psill_bound': ps == ps_range[1]}


def kriging_weights(xy_train_km, z_train, xy_target_km, nugget, psill, rg):
    """普通克里金：返回每个目标点的权重、预测值、克里金方差。
    协方差 C(h) = psill * exp(-h/rg) + nugget * I(h=0)。"""
    D_tt = squareform(pdist(xy_train_km))
    C_tt = psill * np.exp(-D_tt / rg)
    if nugget > 0:
        C_tt = C_tt + nugget * np.eye(len(z_train))
    n = len(z_train)
    m = len(xy_target_km)
    D_st = np.sqrt(((xy_target_km[:, None, :] - xy_train_km[None, :, :]) ** 2).sum(axis=2))
    C_st = psill * np.exp(-D_st / rg)
    A = np.ones((n + 1, n + 1), dtype='float64')
    A[:n, :n] = C_tt
    A[n, n] = 0.0
    A_inv = np.linalg.inv(A)
    rhs = np.ones((n + 1, m), dtype='float64')
    rhs[:n, :] = C_st.T
    sol = A_inv @ rhs  # (n+1, m)
    lam = sol[:n, :]
    mu = sol[n, :]
    pred = lam.T @ z_train
    c0 = psill + nugget
    var = c0 - (lam * C_st.T).sum(axis=0) - mu
    return lam.T, pred, np.maximum(var, 0.0)


def idw_predict(xy_train_km, z_train, xy_target_km, k, p):
    D = np.sqrt(((xy_target_km[:, None, :] - xy_train_km[None, :, :]) ** 2).sum(axis=2))
    idx = np.argsort(D, axis=1)[:, :k]
    dd = np.take_along_axis(D, idx, axis=1)
    w = 1.0 / np.maximum(dd, 1e-9) ** p
    zz = z_train[idx]
    return (w * zz).sum(axis=1) / w.sum(axis=1)


def trend_design(xy_km, order=2):
    x, y = xy_km[:, 0], xy_km[:, 1]
    cols = [np.ones(len(x))]
    if order >= 1:
        cols += [x, y]
    if order >= 2:
        cols += [x ** 2, x * y, y ** 2]
    return np.column_stack(cols)


def write_geotiff(path, array, gt, proj, nodata=-9999.0, dtype=gdal.GDT_Float32):
    drv = gdal.GetDriverByName('GTiff')
    h, w = array.shape
    ds = drv.Create(str(path), w, h, 1, dtype, options=['COMPRESS=DEFLATE', 'TILED=YES', 'PREDICTOR=3'])
    ds.SetGeoTransform(gt)
    ds.SetProjection(proj)
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    out = np.where(np.isfinite(array), array, nodata).astype('float32')
    band.WriteArray(out)
    band.FlushCache()
    ds = None


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    d = pd.read_csv(du.data_path('04_DEM与地形', 'dem_sample_points.csv'))
    xy_m = d[['x_utm48n', 'y_utm48n']].to_numpy(float)
    xy_km = xy_m / 1000.0
    z = d['elev_m'].to_numpy(float)
    n = len(z)
    du.check(n == 90, f'样点数 {n}（预期 90）')
    du.check(abs(z.min() - 491.24) < 0.01 and abs(z.max() - 532.00) < 0.01, f'高程范围 {z.min():.2f}–{z.max():.2f} m（预期 491.24–532.00）')
    du.check(abs(z.mean() - 508.761) < 0.002, f'elev 均值 {z.mean():.3f}（预期 508.761）')
    # ---------- 步骤 1：读取 DEM 并确认同源 ----------
    dem_ds = gdal.Open(str(du.data_path('04_DEM与地形', 'dem_chengdu_30m.tif')))
    dem = dem_ds.ReadAsArray().astype('float64')
    gt = dem_ds.GetGeoTransform(); proj = dem_ds.GetProjection()
    H, W = dem.shape
    du.check((W, H) == (1640, 1290), f'DEM 尺寸 {W}x{H}（预期 1640x1290）')
    du.check(abs(gt[1] - 10.0) < 1e-9, f'DEM 像元 {gt[1]} m（预期 10 m；约 30 m 源数据重采样）')
    # 样点在 DEM 上的像元取值与 elev_m 对比
    cols = ((xy_m[:, 0] - gt[0]) / gt[1]).astype(int)
    rows = ((xy_m[:, 1] - gt[3]) / gt[5]).astype(int)
    dem_at_pts = dem[rows, cols]
    resid_dem = dem_at_pts - z
    max_abs_resid = float(np.abs(resid_dem).max())
    rms_resid = float(np.sqrt(np.mean(resid_dem ** 2)))
    du.check(max_abs_resid < 0.01, f'样点与 DEM 同源：最大残差 {max_abs_resid:.4f} m（预期≈0）')
    dem_valid = dem[dem != -9999]
    dem_stats = {
        'width': int(W), 'height': int(H), 'cell_m': 10.0, 'crs': 'EPSG:32648', 'dtype': 'Float32', 'nodata': -9999,
        'min': round(float(dem_valid.min()), 3), 'max': round(float(dem_valid.max()), 3),
        'mean': round(float(dem_valid.mean()), 3), 'std': round(float(dem_valid.std()), 3),
    }
    print(f"[step1] 90 点 elevation {z.min():.2f}–{z.max():.2f} m, mean={z.mean():.3f}; DEM {dem_stats['width']}x{dem_stats['height']} 10 m; 同源最大残差={max_abs_resid:.4f} m")

    # ---------- 步骤 2：经验半变异函数 ----------
    ev = empirical_variogram(xy_km, z, nbins=12, max_frac=0.6)
    du.check(len(ev['centers']) == 11, f"非空分箱 {len(ev['centers'])} 个（预期 11）")
    du.check(len(ev['h']) == 4005, f'样点对 {len(ev["h"])}（预期 4005）')
    ev_rows = []
    for i, (c, g, cnt) in enumerate(zip(ev['centers'], ev['gammas'], ev['counts'])):
        ev_rows.append({'bin': i + 1, 'h_low_km': round(ev['lows'][i], 3), 'h_high_km': round(ev['highs'][i], 3),
                        'h_center_km': round(c, 3), 'semivariance': round(g, 2), 'pairs': cnt})
    du.write_csv(OUT / 'empirical_variogram.csv', ev_rows)
    print('[step2] 箱中心 km:', np.round(ev['centers'], 2).tolist())
    print('[step2] 半方差:', np.round(ev['gammas'], 2).tolist(), '点数:', ev['counts'])
    du.check(abs(ev['gammas'][0] - 3.37) < 0.02 and abs(ev['gammas'][-1] - 153.90) < 0.05, '半方差首末箱 3.37 / 153.90 与文案一致')

    # ---------- 步骤 3：拟合指数模型 ----------
    fit = fit_exponential(ev['centers'], ev['gammas'])
    du.check((fit['nugget'], fit['partial_sill'], fit['range_km']) == (0, 400, 30), f"指数拟合 {fit}（预期 nugget=0, psill=400, range=30）")
    print(f"[step3] 指数模型：nugget={fit['nugget']} partial_sill={fit['partial_sill']} range={fit['range_km']} km（触上界={fit['hit_range_bound']}） sill={fit['sill']} SSE={fit['sse']}")

    # ---------- 步骤 4：普通克里金 LOOCV ----------
    def krig_loocv(nugget, psill, rg):
        errs = []
        for i in range(n):
            idx = [j for j in range(n) if j != i]
            _, pred, _ = kriging_weights(xy_km[idx], z[idx], xy_km[i:i + 1], nugget, psill, rg)
            errs.append(float(pred[0] - z[i]))
        errs = np.array(errs)
        return float(np.sqrt(np.mean(errs ** 2))), float(np.mean(np.abs(errs))), errs
    krig_rmse, krig_mae, krig_errs = krig_loocv(fit['nugget'], fit['partial_sill'], fit['range_km'])
    mean_rmse = float(np.sqrt(np.mean((z - z.mean()) ** 2)))
    du.check(abs(krig_rmse - 2.26) < 0.01, f'Kriging LOOCV RMSE={krig_rmse:.3f}（预期 2.26）')
    du.check(abs(mean_rmse - 9.48) < 0.01, f'均值基线 RMSE={mean_rmse:.3f}（预期 9.48）')
    print(f'[step4] Kriging LOOCV RMSE={krig_rmse:.3f} MAE={krig_mae:.3f}; 均值基线 RMSE={mean_rmse:.3f}')

    # ---------- 步骤 5：IDW 与趋势面对比 ----------
    idw_rows = []
    idw_models = {}
    for k in (4, 8):
        for p_ in (1, 2, 3):
            preds = np.empty(n)
            for i in range(n):
                idx = np.array([j for j in range(n) if j != i])
                preds[i] = idw_predict(xy_km[idx], z[idx], xy_km[i:i + 1], k, p_)[0]
            rmse = float(np.sqrt(np.mean((preds - z) ** 2)))
            idw_models[(k, p_)] = rmse
            idw_rows.append({'method': 'IDW', 'params': f'k={k}, p={p_}', 'rmse_loocv': round(rmse, 3)})
    du.check(abs(idw_models[(4, 1)] - 2.23) < 0.01, f'IDW k=4,p=1 RMSE={idw_models[(4,1)]:.3f}（预期 2.23）')
    # 趋势面：二阶多项式
    X2 = trend_design(xy_km, 2)
    b_ols = np.linalg.lstsq(X2, z, rcond=None)[0]
    trend_pred = X2 @ b_ols
    trend_r2 = 1.0 - ((z - trend_pred) ** 2).sum() / ((z - z.mean()) ** 2).sum()
    du.check(abs(trend_r2 - 0.949) < 0.002, f'二阶趋势面样本内 R2={trend_r2:.4f}（预期 0.949）')
    # 随机 5 折
    rng = np.random.default_rng(SEED)
    order = rng.permutation(n)
    errs_rand = []
    for f in range(5):
        te = order[f::5]
        tr = np.setdiff1d(np.arange(n), te)
        b = np.linalg.lstsq(X2[tr], z[tr], rcond=None)[0]
        errs_rand.extend((X2[te] @ b - z[te]).tolist())
    trend_rand_rmse = float(np.sqrt(np.mean(np.square(errs_rand))))
    # 空间块 CV：按样点坐标 4x5 分位划 20 块
    gx = np.digitize(xy_km[:, 0], np.quantile(xy_km[:, 0], [0.2, 0.4, 0.6, 0.8]))
    gy = np.digitize(xy_km[:, 1], np.quantile(xy_km[:, 1], [0.25, 0.5, 0.75]))
    blk = gx * 4 + gy
    errs_blk = []
    for b_ in np.unique(blk):
        te = np.where(blk == b_)[0]
        tr = np.where(blk != b_)[0]
        b = np.linalg.lstsq(X2[tr], z[tr], rcond=None)[0]
        errs_blk.extend((X2[te] @ b - z[te]).tolist())
    trend_blk_rmse = float(np.sqrt(np.mean(np.square(errs_blk))))
    print(f'[step5] IDW: {idw_models}; 趋势面 R2={trend_r2:.4f} 随机5折RMSE={trend_rand_rmse:.3f} 空间20块RMSE={trend_blk_rmse:.3f}')
    du.write_csv(OUT / 'loocv_comparison.csv', [
        {'method': 'Kriging (ordinary, exponential)', 'params': f"nugget={fit['nugget']}, psill={fit['partial_sill']}, range={fit['range_km']}km", 'rmse': round(krig_rmse, 3), 'mae': round(krig_mae, 3), 'cv': 'LOOCV'},
        *[{'method': r['method'], 'params': r['params'], 'rmse': r['rmse_loocv'], 'mae': '', 'cv': 'LOOCV'} for r in idw_rows],
        {'method': 'Mean baseline', 'params': 'global mean', 'rmse': round(mean_rmse, 3), 'mae': '', 'cv': 'LOOCV'},
        {'method': 'Trend surface (2nd-order poly)', 'params': 'x,y,x2,xy,y2', 'rmse': round(trend_rand_rmse, 3), 'mae': '', 'cv': 'random 5-fold (seed 20261227)'},
        {'method': 'Trend surface (2nd-order poly)', 'params': 'x,y,x2,xy,y2', 'rmse': round(trend_blk_rmse, 3), 'mae': '', 'cv': 'spatial 20 blocks'},
    ])

    # ---------- 步骤 6：预测表面与不确定性（100 m 降采样网格） ----------
    # 网格取 DEM 全范围 100 m（与 DEM 同 extent、同 CRS）：164x129
    cell = 100.0
    gw, gh = W // 10, H // 10
    gx0 = gt[0] + 5.0 * gt[1]  # 对齐像元中心
    gy0 = gt[3] + 5.0 * gt[5]
    grid_gt = (gx0, cell, 0.0, gy0, 0.0, -cell)
    xs = gx0 + (np.arange(gw) + 0.5) * cell
    ys = gy0 - (np.arange(gh) + 0.5) * cell
    XX, YY = np.meshgrid(xs, ys)
    grid_pts_m = np.column_stack([XX.ravel(), YY.ravel()])
    grid_km = grid_pts_m / 1000.0
    # 只对样点包围盒外扩 2 km 内预测（避免远距离外推被误读）
    xmin, ymin = xy_km.min(axis=0) - 2.0
    xmax, ymax = xy_km.max(axis=0) + 2.0
    in_domain = (grid_km[:, 0] >= xmin) & (grid_km[:, 0] <= xmax) & (grid_km[:, 1] >= ymin) & (grid_km[:, 1] <= ymax)
    pred_surf = np.full(grid_km.shape[0], np.nan)
    var_surf = np.full(grid_km.shape[0], np.nan)
    # 分块求解，控制内存
    idx_dom = np.where(in_domain)[0]
    CH = 4000
    for s in range(0, len(idx_dom), CH):
        ii = idx_dom[s:s + CH]
        _, pv, vv = kriging_weights(xy_km, z, grid_km[ii], fit['nugget'], fit['partial_sill'], fit['range_km'])
        pred_surf[ii] = pv
        var_surf[ii] = vv
    pred_grid = pred_surf.reshape(gh, gw)
    var_grid = var_surf.reshape(gh, gw)
    write_geotiff(OUT / 'kriging_pred.tif', pred_grid, grid_gt, proj)
    write_geotiff(OUT / 'kriging_var.tif', var_grid, grid_gt, proj)
    valid_p = np.isfinite(pred_grid)
    # 与 DEM 在 100 m 像元上的粗对比（仅重叠域）
    dem_100 = dem[5::10, 5::10][:gh, :gw]
    m_for_dem = valid_p & (dem_100 != -9999)
    diff_vs_dem = pred_grid[m_for_dem] - dem_100[m_for_dem]
    rmse_vs_dem = float(np.sqrt(np.mean(diff_vs_dem ** 2)))
    var_valid = var_grid[valid_p]
    print(f'[step6] 网格 {gw}x{gh} @100 m，有效预测像元 {int(valid_p.sum())}；预测范围 {np.nanmin(pred_grid):.2f}–{np.nanmax(pred_grid):.2f} m；'
          f'方差范围 {var_valid.min():.2f}–{var_valid.max():.2f} m²；与 DEM(100m) RMSE={rmse_vs_dem:.2f} m')

    # ---------- 步骤 7（选做）：去趋势与参数敏感性 ----------
    resid = z - trend_pred
    ev_res = empirical_variogram(xy_km, resid, nbins=12, max_frac=0.6)
    fit_res = fit_exponential(ev_res['centers'], ev_res['gammas'])
    def krig_resid_loocv(nugget, psill, rg):
        errs = []
        for i in range(n):
            idx = [j for j in range(n) if j != i]
            tr = np.setdiff1d(np.arange(n), [i])
            b = np.linalg.lstsq(X2[tr], z[tr], rcond=None)[0]
            _, pr, _ = kriging_weights(xy_km[idx], z[idx] - X2[idx] @ b, xy_km[i:i + 1], nugget, psill, rg)
            trend_i = float(X2[i] @ b)
            errs.append(float(pr[0] + trend_i - z[i]))
        errs = np.array(errs)
        return float(np.sqrt(np.mean(errs ** 2)))
    krig_resid_rmse = krig_resid_loocv(fit_res['nugget'], fit_res['partial_sill'], fit_res['range_km'])
    # 范围收窄到 15 km 重新拟合
    fit_15 = fit_exponential(ev['centers'], ev['gammas'], rg_range=(2, 15))
    krig_15_rmse = krig_loocv(fit_15['nugget'], fit_15['partial_sill'], fit_15['range_km'])[0]
    print(f"[step7] 去趋势：残差半方差首末 {ev_res['gammas'][0]:.2f}/{ev_res['gammas'][-1]:.2f}，拟合={fit_res}，残差克里金+趋势面 LOOCV RMSE={krig_resid_rmse:.3f} m")
    print(f"[step7] 范围收窄 ≤15 km：拟合={fit_15}，LOOCV RMSE={krig_15_rmse:.3f} m")

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    # 图 1：样点与 DEM 分布
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8))
    ext = [gt[0] / 1000, (gt[0] + W * gt[1]) / 1000, (gt[3] + H * gt[5]) / 1000, gt[3] / 1000]
    im = axes[0].imshow(dem / 1000.0, extent=ext, cmap='terrain', origin='upper')
    cb = fig.colorbar(im, ax=axes[0], shrink=0.8, label='高程（km）')
    axes[0].scatter(xy_km[:, 0], xy_km[:, 1], s=14, c='#d62728', edgecolors='white', linewidths=0.4, label='90 个 DEM 样点')
    axes[0].set_title('成都 AOI DEM（10 m）与 90 个样点（EPSG:32648）')
    axes[0].set_xlabel('UTM 48N 东向（km）'); axes[0].set_ylabel('UTM 48N 北向（km）'); axes[0].legend(fontsize=8, loc='lower right')
    axes[0].ticklabel_format(style='plain', useOffset=False); axes[0].tick_params(labelsize=7)
    # 高程直方图
    axes[1].hist(z, bins=18, color='#1f77b4', edgecolor='white')
    axes[1].axvline(z.mean(), color='#d62728', ls='--', label=f'均值 {z.mean():.2f} m')
    axes[1].axvline(dem_valid.mean(), color='#2ca02c', ls=':', label=f'DEM 均值 {dem_valid.mean():.2f} m')
    axes[1].set_title('样点高程分布（491.24–532.00 m）')
    axes[1].set_xlabel('高程（m）'); axes[1].set_ylabel('样点数'); axes[1].legend(fontsize=8)
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0；底层 NASA/USGS SRTM）；样点由课程 DEM 采样派生，同源非独立测量。', y=-0.03)
    du.save_fig(fig, OUT / 'samples_and_dem.png', dpi=160)

    # 图 2：经验半变异函数 + 指数拟合 + 去趋势对照
    fig, ax = plt.subplots(figsize=(7.6, 5.0))
    ax.scatter(ev['centers'], ev['gammas'], s=46, color='#1f77b4', zorder=3, label='经验半方差（11 箱）')
    hh = np.linspace(0, max(ev['centers']) * 1.05, 200)
    ax.plot(hh, fit['nugget'] + fit['partial_sill'] * (1 - np.exp(-hh / fit['range_km'])), color='#d62728', lw=1.8,
            label=f"指数拟合：nugget=0, psill=400, range=30 km\n（range 触搜索上界；sill=400）")
    ax.scatter(ev_res['centers'], ev_res['gammas'], s=26, marker='^', color='#2ca02c', alpha=0.8, label='去趋势后残差半方差')
    ax.axhline(400, color='#888888', ls='--', lw=0.9, label='基台 sill=400')
    ax.set_xlabel('距离 h（km）'); ax.set_ylabel('半方差 γ(h)（m²）')
    ax.set_title('经验半变异函数与指数模型拟合（90 点、4,005 对）')
    ax.legend(fontsize=8, loc='upper left')
    du.add_figure_note(fig, '数据：数据/04_DEM与地形/dem_sample_points.csv（Mapzen / SRTMGL1, CC BY 4.0）；距离单位 km；range=30 km 为搜索上界，非真实相关尺度。', y=-0.05)
    du.save_fig(fig, OUT / 'variogram_fit.png', dpi=160)

    # 图 3：预测面与克里金方差
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.6))
    ext_g = [gx0 / 1000, (gx0 + gw * cell) / 1000, (gy0 - gh * cell) / 1000, gy0 / 1000]
    im0 = axes[0].imshow(pred_grid, extent=ext_g, cmap='terrain', origin='upper')
    fig.colorbar(im0, ax=axes[0], shrink=0.82, label='克里金预测高程（m）')
    axes[0].scatter(xy_km[:, 0], xy_km[:, 1], s=8, c='white', edgecolors='#d62728', linewidths=0.5, label='样点')
    axes[0].set_title('普通克里金预测面（100 m 降采样，样点外扩 2 km 内）')
    axes[0].set_xlabel('UTM 48N 东向（km）'); axes[0].set_ylabel('UTM 48N 北向（km）'); axes[0].legend(fontsize=7)
    axes[0].ticklabel_format(style='plain', useOffset=False); axes[0].tick_params(labelsize=7)
    im1 = axes[1].imshow(var_grid, extent=ext_g, cmap='magma', origin='upper')
    fig.colorbar(im1, ax=axes[1], shrink=0.82, label='克里金方差（m²）')
    axes[1].scatter(xy_km[:, 0], xy_km[:, 1], s=8, c='cyan', edgecolors='black', linewidths=0.3, label='样点')
    axes[1].set_title('克里金插值方差（远离样点处方差大）')
    axes[1].set_xlabel('UTM 48N 东向（km）'); axes[1].set_ylabel('UTM 48N 北向（km）'); axes[1].legend(fontsize=7)
    axes[1].ticklabel_format(style='plain', useOffset=False); axes[1].tick_params(labelsize=7)
    du.add_figure_note(fig, '数据：90 个课程 DEM 样点（Mapzen / SRTMGL1, CC BY 4.0）；预测面只作教学演示，不外推都江堰山区、不作工程测量；方差仅为插值方差项，非总不确定性。', y=-0.04)
    du.save_fig(fig, OUT / 'kriging_surface.png', dpi=160)

    # 图 4：方法 RMSE 对比
    fig, ax = plt.subplots(figsize=(9.2, 4.3))
    labels_ = ['IDW k4p1', 'IDW k4p2', 'IDW k4p3', 'IDW k8p1', 'IDW k8p2', 'IDW k8p3', 'Kriging', 'Trend rand-5', 'Trend 20blk', 'Mean']
    vals_ = [idw_models[(4, 1)], idw_models[(4, 2)], idw_models[(4, 3)], idw_models[(8, 1)], idw_models[(8, 2)], idw_models[(8, 3)],
             krig_rmse, trend_rand_rmse, trend_blk_rmse, mean_rmse]
    colors_ = ['#1f77b4'] * 6 + ['#d62728'] + ['#2ca02c'] * 2 + ['#7f7f7f']
    bars = ax.bar(range(len(labels_)), vals_, color=colors_)
    ax.set_xticks(range(len(labels_))); ax.set_xticklabels(labels_, rotation=22, ha='right', fontsize=8)
    ax.set_ylabel('RMSE（m）'); ax.set_title('90 个样点高程插值对比（同一组样点；LOOCV/交叉验证口径）')
    for i, v in enumerate(vals_):
        ax.text(i, v + 0.08, f'{v:.2f}', ha='center', fontsize=7.5)
    ax.set_ylim(0, max(vals_) * 1.16)
    du.add_figure_note(fig, '数据：数据/04_DEM与地形/dem_sample_points.csv（Mapzen / SRTMGL1, CC BY 4.0）；IDW 与 Kriging、均值为 LOOCV；趋势面为随机 5 折与 20 空间块 CV；LOOCV 只衡量 90 点重建平滑场的相对差异。', y=-0.09)
    du.save_fig(fig, OUT / 'interpolation_comparison.png', dpi=160)

    summary = {
        'episode': '2-08',
        'title': '地统计：变异函数与克里金——90 个平缓样点能告诉我们什么',
        'n_points': n, 'elev_min_m': round(float(z.min()), 2), 'elev_max_m': round(float(z.max()), 2), 'elev_mean_m': round(float(z.mean()), 3),
        'dem': dem_stats,
        'same_source_check': {'max_abs_resid_m': round(max_abs_resid, 4), 'rms_resid_m': round(rms_resid, 4), 'n_points': n},
        'pairs': int(len(ev['h'])),
        'empirical_variogram': ev_rows,
        'exponential_fit': fit,
        'loocv': {
            'kriging_rmse_m': round(krig_rmse, 3), 'kriging_mae_m': round(krig_mae, 3),
            'mean_baseline_rmse_m': round(mean_rmse, 3),
            'idw_rmse_m': {f'k{k}_p{p_}': round(v, 3) for (k, p_), v in idw_models.items()},
            'trend_surface': {'in_sample_r2': round(float(trend_r2), 4), 'random_5fold_rmse_m': round(trend_rand_rmse, 3),
                              'spatial_20blocks_rmse_m': round(trend_blk_rmse, 3), 'random_seed': SEED, 'split': 'random 5-fold vs 20 quantile blocks'},
        },
        'surface': {
            'grid': f'{gw}x{gh} @ 100 m (DEM extent, EPSG:32648)', 'valid_cells': int(valid_p.sum()),
            'pred_min_m': round(float(np.nanmin(pred_grid)), 2), 'pred_max_m': round(float(np.nanmax(pred_grid)), 2),
            'var_min_m2': round(float(var_valid.min()), 2), 'var_max_m2': round(float(var_valid.max()), 2),
            'rmse_vs_dem_100m_m': round(rmse_vs_dem, 2),
            'note': '预测范围限制在样点包围盒外扩 2 km；Δ 100 m 降采样教学演示，方差仅插值方差项；不外推都江堰山区。',
        },
        'trend_removed_and_sensitivity': {
            'residual_variogram_first_last': [round(ev_res['gammas'][0], 2), round(ev_res['gammas'][-1], 2)],
            'residual_fit': fit_res, 'residual_kriging_plus_trend_loocv_rmse_m': round(krig_resid_rmse, 3),
            'range_capped_15km_fit': fit_15, 'range_capped_15km_loocv_rmse_m': round(krig_15_rmse, 3),
        },
        'checks': {
            'n90': n == 90, 'elev_range_491.24_532.00': bool(abs(z.min() - 491.24) < 0.01 and abs(z.max() - 532.00) < 0.01),
            'mean_508.761': bool(abs(z.mean() - 508.761) < 0.002), 'pairs_4005': len(ev['h']) == 4005,
            'bins_11': len(ev['centers']) == 11, 'fit_expected': (fit['nugget'], fit['partial_sill'], fit['range_km']) == (0, 400, 30),
            'kriging_2.26': bool(abs(krig_rmse - 2.26) < 0.01), 'idw_k4p1_2.23': bool(abs(idw_models[(4, 1)] - 2.23) < 0.01),
            'mean_9.48': bool(abs(mean_rmse - 9.48) < 0.01), 'trend_r2_0.949': bool(abs(trend_r2 - 0.949) < 0.002),
        },
        'notes': [
            '样点由课程 DEM 采样派生（同源），LOOCV 只反映 90 点重建平滑场的相对方法差异。',
            'range=30 km 触及搜索上界；partial sill=400 为基台；不能把 range 当真实空间相关尺度。',
            '本脚本箱中心为 0.50/1.51/.../10.58 km（由 h.max()*0.6 12 等分取中点），与文案 0.58/1.61/... 的小数位差异来自分箱边界实现，半方差值与箱内点对一致。',
            '趋势面随机 5 折为单次随机划分（种子 20261227），与文案 2.44 的 ±0.2 m 差异属划分口径差异；空间块按 4x5 分位块（20 块）。',
        ],
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'fit': fit, 'kriging_rmse': round(krig_rmse, 3), 'mean_rmse': round(mean_rmse, 3),
                      'idw_k4p1': round(idw_models[(4, 1)], 3), 'trend_r2': round(float(trend_r2), 4),
                      'trend_rand': round(trend_rand_rmse, 3), 'trend_blk': round(trend_blk_rmse, 3),
                      'residual_krig_rmse': round(krig_resid_rmse, 3), 'range15_rmse': round(krig_15_rmse, 3),
                      'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-08 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()