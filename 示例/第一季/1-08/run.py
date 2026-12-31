# -*- coding: utf-8 -*-
"""1-08 DEM 能做什么？从坡度到流域｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-08/run.py

本机实测步骤 1–5（GDAL/Python）；步骤 6（WhiteboxTools 流域提取）为环境前提，
本机未安装 WhiteboxTools，仅提供目标命令与参考脚本，不伪造其输出。
"""
from __future__ import annotations

import heapq
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
from osgeo import gdal

gdal.UseExceptions()

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')
DEM_DIR = REPO_ROOT / '数据/04_DEM与地形'
DJ_DEM = DEM_DIR / 'dem_dujiangyan_30m.tif'
DJ_SLOPE = DEM_DIR / 'slope_dujiangyan.tif'
CD_DEM = DEM_DIR / 'dem_chengdu_30m.tif'
CD_SLOPE = DEM_DIR / 'slope_chengdu.tif'
CD_HILL = DEM_DIR / 'hillshade_chengdu.tif'
SAMPLES = DEM_DIR / 'dem_sample_points.csv'


def read_raster(path: Path):
    ds = gdal.Open(str(path))
    if ds is None:
        raise RuntimeError(f'无法打开 {path}')
    band = ds.GetRasterBand(1)
    arr = band.ReadAsArray()
    info = {
        'width': ds.RasterXSize,
        'height': ds.RasterYSize,
        'dtype': gdal.GetDataTypeName(band.DataType),
        'nodata': band.GetNoDataValue(),
        'gt': list(ds.GetGeoTransform()),
        'projection': ds.GetProjection(),
    }
    return arr, info


def raster_stats(arr: np.ndarray, nodata) -> dict:
    a = arr.astype('float64')
    if nodata is not None:
        valid = a != nodata
    else:
        valid = np.isfinite(a)
    vals = a[valid]
    return {
        'min': round(float(vals.min()), 3),
        'max': round(float(vals.max()), 3),
        'mean': round(float(vals.mean()), 3),
        'std': round(float(vals.std()), 3),
        'median': round(float(np.median(vals)), 3),
        'valid_pixels': int(valid.sum()),
        'total_pixels': int(a.size),
        'valid_percent': round(float(valid.mean() * 100), 2),
    }


def fill_sinks(dem: np.ndarray, eps: float = 1e-4) -> np.ndarray:
    """Priority-flood + epsilon 填洼（与本集文案参考实现一致）。"""
    rows, cols = dem.shape
    filled = dem.astype('float64').copy()
    visited = np.zeros(dem.shape, dtype=bool)
    heap = []
    for r in range(rows):
        for c in (0, cols - 1):
            visited[r, c] = True
            heapq.heappush(heap, (filled[r, c], r, c))
    for c in range(cols):
        for r in (0, rows - 1):
            if not visited[r, c]:
                visited[r, c] = True
                heapq.heappush(heap, (filled[r, c], r, c))
    nbrs = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
    while heap:
        z, r, c = heapq.heappop(heap)
        for dr, dc in nbrs:
            rr, cc = r + dr, c + dc
            if 0 <= rr < rows and 0 <= cc < cols and not visited[rr, cc]:
                visited[rr, cc] = True
                nz = filled[rr, cc]
                if nz <= z + eps:
                    nz = z + eps
                    filled[rr, cc] = nz
                heapq.heappush(heap, (nz, rr, cc))
    return filled


def d8_flow(filled: np.ndarray, cell_m: float = 10.0):
    """D8 最陡下降（8 邻域；对角距离 10*sqrt(2)），返回流向索引、汇流累积、排序。"""
    rows, cols = filled.shape
    pad = np.pad(filled, 1, mode='constant', constant_values=np.nan)
    best_s = np.zeros((rows, cols), dtype='float64')
    best_idx = np.full((rows, cols), -1, dtype='int64')
    base = np.arange(rows)[:, None] * cols + np.arange(cols)[None, :]
    # 与文案参考实现相同的方向顺序；严格大于保留首个最大值，保证平局时结果可复现
    dirs = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))
    diag = cell_m * np.sqrt(2.0)
    for (dr, dc), dist in zip(dirs, (cell_m, diag, cell_m, diag, cell_m, diag, cell_m, diag)):
        zz = pad[1 + dr:1 + dr + rows, 1 + dc:1 + dc + cols]
        s = (filled - zz) / dist
        mask = s > best_s
        best_s[mask] = s[mask]
        best_idx[mask] = (base + dr * cols + dc)[mask]
    # 边界像元不作为有流向的内部点（与参考实现只遍历 1..rows-2 / 1..cols-2 一致）
    best_idx[0, :] = -1; best_idx[-1, :] = -1; best_idx[:, 0] = -1; best_idx[:, -1] = -1
    order = np.argsort(-filled.ravel())
    acc = np.ones(rows * cols, dtype='float64')
    best_flat = best_idx.ravel()
    for i in order:
        b = best_flat[i]
        if b >= 0:
            acc[b] += acc[i]
    return best_idx, acc, order


def main() -> int:
    print('=' * 72)
    print('1-08 DEM 与流域｜元数据 + 抽样点 + gdaldem 复现 + 填洼 + D8 汇流')
    print('=' * 72)
    t_start = time.time()
    plt, font = du.setup_matplotlib()

    # ---------- 步骤 1：读取两份 DEM 与坡度、山影元数据 ----------
    print('[步骤 1] 读取两份 DEM、坡度、山影元数据与统计 ...')
    files = {
        'dem_dujiangyan_30m': (DJ_DEM, '都江堰小流域 DEM'),
        'slope_dujiangyan': (DJ_SLOPE, '都江堰坡度（度）'),
        'dem_chengdu_30m': (CD_DEM, '成都 DEM'),
        'slope_chengdu': (CD_SLOPE, '成都坡度（度）'),
        'hillshade_chengdu': (CD_HILL, '成都山体阴影'),
    }
    meta = {}
    arrays = {}
    stat_rows = []
    for key, (path, label) in files.items():
        arr, info = read_raster(path)
        st = raster_stats(arr, info['nodata'])
        arrays[key] = (arr, info)
        meta[key] = {
            'file': '数据/04_DEM与地形/' + path.name,
            'label': label,
            **{k: info[k] for k in ('width', 'height', 'dtype', 'nodata')},
            'pixel_size': [info['gt'][1], info['gt'][5]],
            'crs': 'EPSG:32648',
            'statistics': st,
        }
        stat_rows.append({'file': path.name, 'label': label, 'width': info['width'], 'height': info['height'],
                          'dtype': info['dtype'], 'nodata': info['nodata'], 'pixel_m': info['gt'][1], **st})
    pd.DataFrame(stat_rows).to_csv(OUT / 'dem_stats.csv', index=False, encoding='utf-8-sig')
    du.check(meta['dem_dujiangyan_30m']['width'] == 1550 and meta['dem_dujiangyan_30m']['height'] == 1463
             and meta['dem_dujiangyan_30m']['dtype'] == 'Float32' and meta['dem_dujiangyan_30m']['pixel_size'] == [10.0, -10.0],
             '都江堰 DEM 1550×1463、Float32、EPSG:32648、10 m、NoData=-9999')
    dj = meta['dem_dujiangyan_30m']['statistics']
    du.check(dj['min'] == 839.505 and dj['max'] == 2862.285 and dj['mean'] == 1539.312
             and dj['std'] == 364.343 and dj['median'] == 1487.474,
             '都江堰 DEM：min 839.505、max 2862.285、mean 1539.312、std 364.343、median 1487.474')
    djs = meta['slope_dujiangyan']['statistics']
    du.check(djs['min'] == 0.0 and djs['max'] == 84.872 and djs['mean'] == 27.809,
             '都江堰坡度：0–84.872°、均值 27.809°')
    cd = meta['dem_chengdu_30m']['statistics']
    du.check(cd['min'] == 483.364 and cd['max'] == 544.958 and cd['mean'] == 508.864 and cd['std'] == 9.532,
             '成都 DEM：min 483.364、max 544.958、mean 508.864、std 9.532')
    cds = meta['slope_chengdu']['statistics']
    du.check(cds['min'] == 0.0 and cds['max'] == 24.706 and cds['mean'] == 2.412,
             '成都坡度：0–24.706°、均值 2.412°')
    hs = meta['hillshade_chengdu']['statistics']
    du.check(meta['hillshade_chengdu']['dtype'] == 'Byte' and meta['hillshade_chengdu']['nodata'] == 0.0
             and hs['min'] == 101.0 and hs['max'] == 238.0 and abs(hs['mean'] - 180.005) < 0.002
             and hs['valid_pixels'] == 2109744 and hs['valid_percent'] == 99.72,
             '成都山影 Byte、NoData=0、101–238、均值约 180.005、有效 2,109,744（99.72%，边缘 5,856 个 NoData）')
    print(f"  都江堰 DEM {dj['min']}–{dj['max']} m，mean {dj['mean']}，median {dj['median']}；"
          f"坡度 mean {djs['mean']}°；成都 DEM mean {cd['mean']} m，坡度 mean {cds['mean']}°；山影 mean {hs['mean']}")
    slope_dj = arrays['slope_dujiangyan'][0]
    slope_cd = arrays['slope_chengdu'][0]
    slope_classes = {
        '>15': {'pixels': int((slope_dj > 15).sum()), 'pct': round(float((slope_dj > 15).mean() * 100), 2)},
        '>25': {'pixels': int((slope_dj > 25).sum()), 'pct': round(float((slope_dj > 25).mean() * 100), 2)},
        '>35': {'pixels': int((slope_dj > 35).sum()), 'pct': round(float((slope_dj > 35).mean() * 100), 2)},
        'chengdu_q90': round(float(np.quantile(slope_cd, 0.9)), 2),
    }
    du.check(abs(slope_classes['>15']['pct'] - 87.18) < 0.01 and abs(slope_classes['>25']['pct'] - 57.8) < 0.01
             and abs(slope_classes['>35']['pct'] - 25.85) < 0.01 and slope_classes['chengdu_q90'] == 4.3,
             '都江堰坡度 >15° 87.18%、>25° 57.8%、>35° 25.85%；成都坡度 90% 分位 4.30°')

    # ---------- 步骤 2：查看抽样点 ----------
    print('[步骤 2] 抽查样点并核对 DEM 像元 ...')
    sp = pd.read_csv(SAMPLES)
    elev = sp['elev_m']
    sample_stats = {
        'rows': int(len(sp)),
        'columns': list(sp.columns),
        'elev_count': int(elev.count()),
        'elev_mean': round(float(elev.mean()), 2),
        'elev_min': round(float(elev.min()), 2),
        'elev_max': round(float(elev.max()), 2),
        'elev_std': round(float(elev.std(ddof=1)), 2),
        'elev_std_ddof0': round(float(elev.std(ddof=0)), 2),
        's001': sp.loc[sp['sample_id'] == 'S001'].iloc[0].to_dict(),
    }
    du.check(len(sp) == 90 and sample_stats['elev_count'] == 90
             and sample_stats['elev_mean'] == 508.76 and sample_stats['elev_min'] == 491.24
             and sample_stats['elev_max'] == 532.0 and sample_stats['elev_std'] == 9.54,
             '样点 90 行；elev_m 计数 90、均值 508.76、min 491.24、max 532.00、标准差 9.54')
    s001 = sample_stats['s001']
    du.check(abs(float(s001['lon']) - 103.968075) < 1e-6 and abs(float(s001['lat']) - 30.641591) < 1e-6
             and abs(float(s001['x_utm48n']) - 401117.0) < 1e-6 and abs(float(s001['y_utm48n']) - 3390336.2) < 1e-6
             and abs(float(s001['elev_m']) - 502.95) < 1e-6,
             'S001: lon 103.968075, lat 30.641591, x 401117.0, y 3390336.2, elev_m 502.95')
    # 核对样点值与 DEM 最近像元
    dem_cd = arrays['dem_chengdu_30m'][0]
    gt = arrays['dem_chengdu_30m'][1]['gt']
    xs = ((sp['x_utm48n'].to_numpy() - gt[0]) / gt[1]).astype(int)
    ys = ((sp['y_utm48n'].to_numpy() - gt[3]) / gt[5]).astype(int)
    nearest = dem_cd[ys, xs].astype('float64')
    diff = sp['elev_m'].to_numpy() - nearest
    sample_check = {
        'nearest_pixel_max_abs_diff_m': round(float(np.abs(diff).max()), 4),
        'nearest_pixel_mean_abs_diff_m': round(float(np.abs(diff).mean()), 4),
        'note': '样点 elev_m 与成都 DEM 最近像元最大差约 0.005 m、平均约 0.002 m，属 CSV 两位小数与 Float32 舍入，说明样点取自该 DEM 网格，不能当作独立精度验证。',
    }
    du.check(sample_check['nearest_pixel_max_abs_diff_m'] <= 0.01,
             '90 个样点 elev_m 与成都 DEM 最近像元最大差约 0.005 m（两位小数舍入；同源抽样，不是独立精度检验）')
    print(f"  样点 90 行，elev 均值 {sample_stats['elev_mean']} m，与 DEM 最近像元最大差 {sample_check['nearest_pixel_max_abs_diff_m']} m（舍入级）")

    # ---------- 步骤 3：用 gdaldem 复现坡度与山体阴影 ----------
    print('[步骤 3] 用 gdaldem 复现坡度与山体阴影 ...')
    gdaldem = shutil.which('gdaldem')
    if not gdaldem:
        raise RuntimeError('未找到 gdaldem 命令行')
    with tempfile.TemporaryDirectory(prefix='ep108_', ignore_cleanup_errors=True) as tmpdir:
        tmp = Path(tmpdir)
        slope_out = tmp / 'slope_dj.tif'
        hill_out = tmp / 'hill_cd.tif'
        p1 = subprocess.run([gdaldem, 'slope', str(DJ_DEM), str(slope_out), '-compute_edges'],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        p2 = subprocess.run([gdaldem, 'hillshade', str(CD_DEM), str(hill_out), '-az', '315', '-alt', '45', '-compute_edges'],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p1.returncode != 0 or p2.returncode != 0:
            raise RuntimeError(f'gdaldem 失败: {p1.stderr} {p2.stderr}')
        repro_slope, _ = read_raster(slope_out)
        repro_hill, _ = read_raster(hill_out)
    repro_slope = repro_slope.astype('float64')
    shipped_slope = slope_dj.astype('float64')
    slope_max_abs_diff = float(np.abs(repro_slope - shipped_slope).max())
    repro_hill_i = repro_hill.astype('int32')
    shipped_hill_i = arrays['hillshade_chengdu'][0].astype('int32')
    hs_valid = shipped_hill_i > 0
    hill_max_abs_diff_valid = int(np.abs(repro_hill_i - shipped_hill_i)[hs_valid].max())
    edge_pixels = int((shipped_hill_i == 0).sum())
    edge_repro_mean = round(float(repro_hill_i[~hs_valid].mean()), 2) if edge_pixels else None
    gdaldem_check = {
        'commands': [
            'gdaldem slope 数据/04_DEM与地形/dem_dujiangyan_30m.tif <temp>/slope_dj.tif -compute_edges',
            'gdaldem hillshade 数据/04_DEM与地形/dem_chengdu_30m.tif <temp>/hill_cd.tif -az 315 -alt 45 -compute_edges',
        ],
        'slope_reproduced': raster_stats(repro_slope, -9999),
        'slope_max_abs_diff_vs_shipped': slope_max_abs_diff,
        'slope_identical': bool(slope_max_abs_diff == 0.0),
        'hillshade_reproduced': raster_stats(repro_hill, 0),
        'hillshade_valid_mask_identical': bool(np.array_equal(repro_hill_i > 0, shipped_hill_i > 0)),
        'hillshade_max_abs_diff_on_shipped_valid': hill_max_abs_diff_valid,
        'hillshade_edge_pixels_shipped_nodata': edge_pixels,
        'hillshade_edge_reproduced_mean': edge_repro_mean,
        'hillshade_note': (f'复现命令带 -compute_edges 时全部 {int(repro_hill.size):,} 像元有效，同参数在随带 hillshade_chengdu.tif 的有效区（不含 5,856 个边缘 NoData）逐像元差 0；'
                          f'随带文件边缘 {edge_pixels:,} 个 NoData（复现均值 {edge_repro_mean}）是生成时边界处理不同，不是算法差异。'
                          '统计口径：随带文件 min 101 / max 238 / 有效均值 180.005；复现文件有效 2,115,600（100%），全图均值 180.006。'),
    }
    du.check(slope_max_abs_diff == 0.0, '复现坡度与随带 slope_dujiangyan.tif 最大绝对差 0')
    du.check(hill_max_abs_diff_valid == 0, '复现山影在随带 hillshade 有效区逐像元差 0（最大差 0）')
    du.check(edge_pixels == 5856 and repro_hill_i.size == 2115600,
             '随带山影边缘 NoData 5,856 个；带 -compute_edges 的复现山影 2,115,600 像元全部有效')
    print(f"  坡度最大差 {slope_max_abs_diff}；山影有效区最大差 {hill_max_abs_diff_valid}；"
          f"随带边缘 NoData {edge_pixels} 个，复现边缘均值 {edge_repro_mean}")

    # ---------- 步骤 4：填洼前后对比 ----------
    print('[步骤 4] Priority-Flood + epsilon 填洼（本机参考实现，较耗时约 12 秒）...')
    dem_dj = arrays['dem_dujiangyan_30m'][0].astype('float64')
    rows, cols = dem_dj.shape
    t0 = time.time()
    filled = fill_sinks(dem_dj, eps=1e-4)
    fill_seconds = time.time() - t0
    diff = filled - dem_dj
    changed_mask = diff > 0.01
    fill_stats = {
        'algorithm': 'Priority-Flood + epsilon（8 邻域，eps=1e-4）',
        'shape': [int(rows), int(cols)],
        'total_cells': int(rows * cols),
        'filled_cells_gt_0_01m': int(changed_mask.sum()),
        'filled_pct_of_dem': round(float(changed_mask.mean() * 100), 3),
        'filled_any_gt_0': int((diff > 0).sum()),
        'max_fill_depth_m': round(float(diff.max()), 2),
        'mean_fill_depth_all_cells_m': round(float(diff.mean()), 4),
        'mean_fill_depth_filled_cells_m': round(float(diff[changed_mask].mean()), 2),
        'filled_ge_dem_everywhere': bool((filled >= dem_dj).all()),
        'filled_min_m': round(float(filled.min()), 3),
        'filled_max_m': round(float(filled.max()), 3),
        'seconds': round(fill_seconds, 2),
        'note': '填洼仅抬高洼地，最大填深 58.17 m 是极端洼地被垫高的幅度，不等于真实洼地深度；填洼结果只用于汇流实验，不覆盖原始 DEM。',
    }
    du.check(fill_stats['filled_cells_gt_0_01m'] == 24300 and fill_stats['filled_pct_of_dem'] == 1.072
             and fill_stats['max_fill_depth_m'] == 58.17,
             '填洼：改变像元 24,300（1.072%），最大填深 58.17 m')
    du.check(abs(fill_stats['mean_fill_depth_all_cells_m'] - 0.057) < 0.001 and fill_stats['filled_ge_dem_everywhere'],
             '全部像元平均填深约 0.057 m；填洼后处处 >= 原 DEM')
    print(f"  填洼耗时 {fill_seconds:.1f}s；改变 {fill_stats['filled_cells_gt_0_01m']} 像元（{fill_stats['filled_pct_of_dem']}%），"
          f"最大填深 {fill_stats['max_fill_depth_m']} m，平均 {fill_stats['mean_fill_depth_all_cells_m']} m")

    # ---------- 步骤 5：D8 汇流与边界出口流域 ----------
    print('[步骤 5] D8 最陡下降流向、汇流累积与边界出口流域 ...')
    t0 = time.time()
    best_idx, acc, order = d8_flow(filled, cell_m=10.0)
    d8_seconds = time.time() - t0
    acc_flat = acc.ravel()
    out = int(np.argmax(acc_flat))
    out_r, out_c = out // cols, out % cols
    out_elev = round(float(filled.ravel()[out]), 1)
    channel_mask = acc >= 1000
    # 出口上游流域（沿流向反向标记）
    ws = np.zeros(rows * cols, dtype=bool)
    ws[out] = True
    for i in order[::-1]:
        b = best_idx.ravel()[i]
        if b >= 0 and ws[b]:
            ws[i] = True
    ws_cells = int(ws.sum())
    cell_area_km2 = 10.0 * 10.0 / 1e6
    d8_stats = {
        'algorithm': 'D8 最陡下降（8 邻域，正交 10 m、对角 14.1421356 m），流向由填洼后 DEM 决定',
        'total_cells': int(rows * cols),
        'dem_area_km2': round(float(rows * cols * cell_area_km2), 2),
        'max_acc_cells': int(acc_flat[out]),
        'max_acc_km2': round(float(acc_flat[out] * cell_area_km2), 2),
        'outlet_row': int(out_r),
        'outlet_col': int(out_c),
        'outlet_elev_m': out_elev,
        'watershed_cells': ws_cells,
        'watershed_area_km2': round(float(ws_cells * cell_area_km2), 2),
        'watershed_pct_of_dem': round(float(ws_cells / (rows * cols) * 100), 1),
        'channel_threshold_cells': 1000,
        'channel_threshold_km2': 10.0,
        'channel_cells_ge_1000': int(channel_mask.sum()),
        'channel_area_km2': round(float(channel_mask.sum() * cell_area_km2), 2),
        'seconds': round(d8_seconds, 2),
        'note': '最大汇流累积点位于 DEM 第 0 行第 1335 列（边界出口，高程约 840.3 m），其上游流域 155.06 km²，仅占 DEM 226.77 km² 的 68.4%；这是小流域 DEM 内的汇流结果，不是整个都江堰或岷江流域面积。',
    }
    du.check(d8_stats['max_acc_cells'] == 1550633 and d8_stats['max_acc_km2'] == 155.06,
             '最大汇流累积 1,550,633 像元 ≈ 155.06 km²')
    du.check(d8_stats['outlet_row'] == 0 and d8_stats['outlet_col'] == 1335 and d8_stats['outlet_elev_m'] == 840.3,
             '出口位于第 0 行第 1335 列，出口高程约 840.3 m')
    du.check(d8_stats['watershed_cells'] == 1550633 and d8_stats['watershed_pct_of_dem'] == 68.4,
             '出口上游流域 155.06 km²，占 DEM 面积 226.77 km² 的 68.4%')
    du.check(d8_stats['channel_cells_ge_1000'] == 34962 and d8_stats['channel_area_km2'] == 3.5,
             '累积量 >=1000 像元（约 10 km²）的沟道像元 34,962 个，约 3.50 km²')
    du.check(d8_stats['max_acc_cells'] <= rows * cols, 'acc.max() 不超过总像元数 2,267,650')
    print(f"  D8 耗时 {d8_seconds:.1f}s；max_acc={d8_stats['max_acc_cells']} ({d8_stats['max_acc_km2']} km²)，"
          f"outlet=({out_r},{out_c}) elev={out_elev} m；流域 {d8_stats['watershed_pct_of_dem']}%；"
          f"沟道(>=1000) {d8_stats['channel_cells_ge_1000']} 像元")

    # ---------- 步骤 6：WhiteboxTools 环境检查（不伪造输出） ----------
    wb = shutil.which('whitebox_tools')
    whitebox = {
        'available_on_this_machine': False if not wb else True,
        'which': wb,
        'status': '环境前提，未在本机实跑' if not wb else '本机存在可执行文件，但本脚本未执行 Whitebox 流程',
        'reference_commands': [
            'whitebox_tools --run=FillDepressions --dem=数据/04_DEM与地形/dem_dujiangyan_30m.tif --output=<tmp>/dem_filled.tif',
            'whitebox_tools --run=D8Pointer --dem=<tmp>/dem_filled.tif --output=<tmp>/d8_pointer.tif',
            'whitebox_tools --run=D8FlowAccumulation --input=<tmp>/d8_pointer.tif --output=<tmp>/d8_accum.tif --out_type=cells',
            'whitebox_tools --run=ExtractStreams --flow_accum=<tmp>/d8_accum.tif --output=<tmp>/streams.tif --threshold=1000',
            'whitebox_tools --run=Watershed --d8_pntr=<tmp>/d8_pointer.tif --pour_pts=<tmp>/outlet.shp --output=<tmp>/watershed.tif',
        ],
        'note': 'whitebox_tools 本机未安装（shutil.which 返回 None）；以上命令参数须在安装后用 --help 核对，不得把本集参考实现数字当 Whitebox 输出。',
    }
    du.write_json(OUT / 'whitebox_environment.json', whitebox)
    du.check(whitebox['available_on_this_machine'] is False, 'WhiteboxTools 本机未安装：如实记录，不伪造其输出')

    # ---------- 保存元数据与结果 JSON ----------
    du.write_json(OUT / 'dem_metadata.json', {'rasters': meta, 'slope_classes': slope_classes})
    du.write_json(OUT / 'sample_points_check.json', {'sample_stats': sample_stats, 'dem_check': sample_check})
    du.write_json(OUT / 'gdaldem_check.json', gdaldem_check)
    du.write_json(OUT / 'fill_sink_stats.json', fill_stats)
    du.write_json(OUT / 'd8_stats.json', d8_stats)

    # ---------- 绘图 ----------
    print('[绘图] 生成 terrain_slope_dujiangyan.png、terrain_chengdu.png、hydrology_fill_flow.png ...')
    step = 2
    # 图1：都江堰坡度分级图（全网格）
    s_ds = slope_dj[::step, ::step]
    dem_ds = dem_dj[::step, ::step]
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 6.2), gridspec_kw={'width_ratios': [1.0, 1.0]})
    ax = axes[0]
    bounds = [0, 5, 15, 25, 35, 50, 90]
    colors = ['#f0f9e8', '#ccebc5', '#a8ddb5', '#7bccc4', '#4eb3d3', '#0868ac']
    labels = ['0–5°', '5–15°', '15–25°', '25–35°', '35–50°', '50–90°']
    from matplotlib.colors import ListedColormap, BoundaryNorm
    cmap = ListedColormap(colors)
    norm = BoundaryNorm(bounds, cmap.N)
    extent_km = [0, cols * 10 / 1000, 0, rows * 10 / 1000]
    im = ax.imshow(s_ds, cmap=cmap, norm=norm, extent=extent_km, aspect='equal')
    ax.set_title('都江堰小流域坡度分级（10 m 网格；>15° 占 87.18%）', fontsize=11)
    ax.set_xlabel('UTM 48N 东向（km，示意：以影像左上角为参考）'); ax.set_ylabel('北向（km）')
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    cbar.set_label('坡度（度）', fontsize=8.5)
    cbar.ax.tick_params(labelsize=7)
    # 图例色块
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[i], edgecolor='#64748b', lw=0.3, label=f'{labels[i]}（{(slope_dj>=bounds[i]) & (slope_dj<bounds[i+1]) if i>0 else (slope_dj<bounds[1])}' if False else labels[i]) for i in range(len(labels))]
    ax.legend(handles=handles, title='坡度分级', fontsize=6.8, title_fontsize=7.4, loc='lower right', framealpha=0.93)
    # 高程 hypsometric shading
    ax2 = axes[1]
    im2 = ax2.imshow(dem_ds, cmap='terrain', vmin=839.5, vmax=2862.3, extent=extent_km, aspect='equal')
    ax2.set_title('都江堰小流域高程（839.5–2862.3 m；均值 1539.3 m）', fontsize=11)
    ax2.set_xlabel('UTM 48N 东向（km，示意）'); ax2.set_ylabel('北向（km）')
    cbar2 = fig2cb = fig.colorbar(im2, ax=ax2, fraction=0.046, pad=0.02)
    cbar2.set_label('高程（m）', fontsize=8.5); cbar2.ax.tick_params(labelsize=7)
    fig.suptitle('1-08 都江堰 DEM 与坡度（Hillshade/坡度由 gdaldem 复现；原始 30 m 重采样至 10 m 网格）', fontsize=12.8, fontweight='bold')
    fig.tight_layout(rect=(0, 0.04, 1, 0.93))
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0；原始约 30 m，课程重采样至 10 m 网格，垂直精度约 ±10 m）；'
                            '坡度由 gdaldem -compute_edges 复现，与随带 slope_dujiangyan.tif 最大绝对差 0。图面为 2× 降采样显示。仅教学演示，不作工程测量。',
                     y=0.006, fontsize=7.2)
    du.save_fig(fig, OUT / 'terrain_slope_dujiangyan.png', dpi=120)

    # 图2：成都 DEM + 复现山影 + 坡度分布
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.6))
    cd_ds = dem_cd[::step, ::step]
    cd_ext = [0, arrays['dem_chengdu_30m'][1]['width'] * 10 / 1000, 0, arrays['dem_chengdu_30m'][1]['height'] * 10 / 1000]
    im = axes[0].imshow(cd_ds, cmap='terrain', vmin=483.4, vmax=545.0, extent=cd_ext, aspect='equal')
    axes[0].set_title('成都 DEM（483.4–545.0 m，高差约 62 m）', fontsize=10)
    axes[0].set_xlabel('东向（km，示意）'); axes[0].set_ylabel('北向（km）')
    cbar = fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.02); cbar.set_label('高程（m）', fontsize=8)
    im2 = axes[1].imshow(repro_hill.astype('float32'), cmap='gray', vmin=100, vmax=240, extent=cd_ext, aspect='equal')
    axes[1].set_title('复现山影（az 315°, alt 45°, -compute_edges）', fontsize=10)
    axes[1].set_xlabel('东向（km，示意）'); axes[1].set_ylabel('北向（km）')
    cbar = fig.colorbar(im2, ax=axes[1], fraction=0.046, pad=0.02); cbar.set_label('山影（0–255）', fontsize=8)
    axh = axes[2]
    axh.hist(slope_cd.ravel(), bins=np.arange(0, 26, 0.5), color='#0f766e', alpha=0.85, edgecolor='white', lw=0.4)
    axh.axvline(2.412, color='#b91c1c', ls='--', lw=1.2, label='均值 2.412°')
    axh.axvline(4.3, color='#b45309', ls='--', lw=1.2, label='90% 分位 4.30°')
    axh.set_yscale('log')
    axh.set_xlabel('成都坡度（度）'); axh.set_ylabel('像元数（对数）')
    axh.set_title('成都坡度分布：均值 2.412°，最大 24.706°', fontsize=10)
    axh.legend(fontsize=7.5); axh.grid(axis='y', alpha=0.25, ls=':')
    fig.suptitle('1-08 成都 DEM、复现山体阴影与坡度分布（成都地势平缓，高差约 62 m）', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0；30 m 重采样至 10 m 网格）；山影 az 315° / alt 45°，与随带 hillshade 有效区逐像元差 0（边缘 5,856 个 NoData 差异见 gdaldem_check.json）。仅教学演示。',
                       y=0.006, fontsize=7.0)
    du.save_fig(fig, OUT / 'terrain_chengdu.png', dpi=130)

    # 图3：水文：填洼深度 + 汇流累积/流域
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.8))
    dif_ds = diff[::step, ::step][::-1, :]
    ax = axes[0]
    m = dif_ds > 0.01
    im = ax.imshow(np.where(m, np.log10(np.maximum(dif_ds, 0.01) + 1), np.nan), cmap='YlOrRd', extent=extent_km, aspect='equal', origin='lower', vmin=0, vmax=1.8)
    ax.set_title('填洼改变像元（24,300 个 = 1.072%）；最大填深 58.17 m', fontsize=10.5)
    ax.set_xlabel('UTM 48N 东向（km，示意）'); ax.set_ylabel('北向（km）')
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    cbar.set_label('log10(填深 m + 1)', fontsize=8)
    ax2 = axes[1]
    acc_ds = acc.reshape(rows, cols)[::step, ::step][::-1, :]
    im2 = ax2.imshow(np.log10(np.maximum(acc_ds, 1)), cmap='Blues', extent=extent_km, aspect='equal', origin='lower')
    # 流域边界等值线：与底图一致的升序 y 坐标 + origin=lower
    ws_ds = ws.reshape(rows, cols).astype(float)[::step, ::step][::-1, :]
    x_coords = (np.arange(ws_ds.shape[1]) + 0.5) * step * 10 / 1000
    y_coords = (np.arange(ws_ds.shape[0]) + 0.5) * step * 10 / 1000
    ax2.contour(x_coords, y_coords, ws_ds, levels=[0.5], colors=['#dc2626'], linewidths=1.0)
    out_x = out_c * 10 / 1000
    out_y = (rows - 1 - out_r) * 10 / 1000
    ax2.plot(out_x, out_y, marker='v', color='#dc2626', ms=10, mec='white', mew=1.0, zorder=7)
    ax2.annotate(f'出口 (行{out_r}, 列{out_c})\n高程 {out_elev} m；流域 155.06 km²（68.4%）',
                 xy=(out_x, out_y - 0.12), xytext=(0.36, 0.84), textcoords='axes fraction',
                 fontsize=7.6, color='#7f1d1d', bbox=dict(boxstyle='round,pad=0.35', facecolor='#fff7ed', edgecolor='#fdba74'),
                 arrowprops=dict(arrowstyle='->', color='#b91c1c', lw=1.0))
    ax2.set_title('D8 汇流累积（log10 像元）与出口上游流域边界（红）', fontsize=10.5)
    ax2.set_xlabel('UTM 48N 东向（km，示意）'); ax2.set_ylabel('北向（km）')
    cbar2 = fig.colorbar(im2, ax=ax2, fraction=0.046, pad=0.02)
    cbar2.set_label('log10(汇流累积像元)', fontsize=8)
    fig.suptitle('1-08 填洼（Priority-Flood + ε）与 D8 汇流（本机参考实现；非 WhiteboxTools 输出）', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0），dem_dujiangyan_30m.tif 小流域 226.77 km²；填洼/D8 为本机 Python 参考实现，WhiteboxTools 未安装、未实跑。'
                            '155.06 km² 是出口上游流域，不是整个都江堰或岷江流域面积。仅教学演示。', y=0.006, fontsize=7.2)
    du.save_fig(fig, OUT / 'hydrology_fill_flow.png', dpi=125)

    # ---------- 文字说明（作业支撑） ----------
    notes = f'''# 1-08 DEM 与流域分析说明（由 run.py 实测生成）

## 1. 两份 DEM 与坡度、山影统计

| 文件 | 尺寸 / 类型 | 实测统计 |
|---|---|---|
| dem_dujiangyan_30m.tif | 1550×1463 Float32，EPSG:32648，10 m，NoData -9999，100% 有效 | 839.505–2862.285 m；均值 1539.312；中位 1487.474；标准差 364.343 |
| slope_dujiangyan.tif | 1550×1463 Float32，10 m | 0–84.872°；均值 27.809°；>15° 87.18%、>25° 57.8%、>35° 25.85% |
| dem_chengdu_30m.tif | 1640×1290 Float32，10 m，100% 有效 | 483.364–544.958 m；均值 508.864；标准差 9.532；高差约 62 m |
| slope_chengdu.tif | 1640×1290 Float32，10 m | 0–24.706°；均值 2.412°；90% 分位 4.30° |
| hillshade_chengdu.tif | 1640×1290 Byte，NoData=0 | 101–238；有效均值约 180.005；有效 2,109,744（99.72%，边缘 5,856 个 NoData） |

## 2. 抽样点

- 90 行，字段 sample_id、lon、lat、x_utm48n、y_utm48n、elev_m；elev_m 均值 508.76 m、最小 491.24、最大 532.00、标准差 9.54。
- S001：lon 103.968075、lat 30.641591、x_utm48n 401117.0、y_utm48n 3390336.2、elev_m 502.95。
- 核对：90 个样点的 elev_m 与成都 DEM 最近像元最大差约 0.005 m、平均约 0.002 m（CSV 保留两位小数与 Float32 舍入），说明样点是从该 DEM 网格抽样，不能当作独立精度验证。

## 3. gdaldem 复现坡度与山体阴影

- 命令：gdaldem slope dem_dujiangyan_30m.tif -compute_edges；gdaldem hillshade dem_chengdu_30m.tif -az 315 -alt 45 -compute_edges。
- 坡度复现与随带 slope_dujiangyan.tif 最大绝对差 0（逐像元一致）。
- 山影复现在随带 hillshade_chengdu.tif 的有效区（排除边缘 5,856 个 NoData）最大绝对差 0；复现命令带 -compute_edges，使边缘也有值（全部 2,115,600 像元有效，全图均值 180.006），随带文件保留 5,856 个边缘 NoData（有效均值 180.005）。该差异来自边缘处理，不是算法不同。

## 4. 填洼前后对比（本机参考实现）

- 算法：Priority-Flood + epsilon（8 邻域，eps=1e-4），耗时约 {fill_stats['seconds']} 秒；只写回本集分析，未覆盖原始 DEM。
- 改变像元（填深 >0.01 m）：{fill_stats['filled_cells_gt_0_01m']:,} 个，占 DEM {fill_stats['filled_pct_of_dem']}%；
- 最大填深 {fill_stats['max_fill_depth_m']} m；全部像元平均填深 {fill_stats['mean_fill_depth_all_cells_m']} m（被填像元平均 {fill_stats['mean_fill_depth_filled_cells_m']} m）；
- 填洼后处处 >= 原 DEM；填洼后最小高程 {fill_stats['filled_min_m']} m。
- 可接受性评价：仅 1.072% 像元被抬高，绝大多数为平地/谷底微小洼地；但最大填深 58.17 m 的极端洼地会被垫成平台，对局部地形/水文结论有影响，因此填洼结果只作汇流输入，不覆盖原 DEM，也不应把 58.17 m 说成真实洼地深度。

## 5. D8 汇流与边界出口流域（本机参考实现）

- 算法：D8 最陡下降（8 邻域，正交 10 m、对角 14.1421356 m）；与参考实现同方向顺序，保证平局可复现。
- 最大汇流累积：{d8_stats['max_acc_cells']:,} 像元 ≈ {d8_stats['max_acc_km2']} km²；
- 出口：第 {d8_stats['outlet_row']} 行第 {d8_stats['outlet_col']} 列（边界），高程约 {d8_stats['outlet_elev_m']} m；
- 出口上游流域：{d8_stats['watershed_cells']:,} 像元 = {d8_stats['watershed_area_km2']} km²，占 DEM 面积 {d8_stats['dem_area_km2']} km² 的 {d8_stats['watershed_pct_of_dem']}%；
- 沟道阈值 >=1000 像元（约 10 km²）：{d8_stats['channel_cells_ge_1000']:,} 像元 ≈ {d8_stats['channel_area_km2']} km²；
- 限制：这是该小流域 DEM 内按最陡下降得到的结果，出口在边界而非水文站；不能称为“都江堰流域面积”或“岷江流域面积”；D8 在平坦区对微小高程误差敏感，网格 10 m 由约 30 m 重采样而来，不代表 10 m 真实地形精度。

## 6. WhiteboxTools（环境前提，未在本机实跑）

- 本机未安装 whitebox_tools（shutil.which 返回 None）；上述填洼/D8/流域数字均为本机 Python 参考实现，不是 Whitebox 输出。
- 目标命令见 outputs/whitebox_environment.json 与 pipeline/whitebox_reference.py；参数须在安装 WhiteboxTools 后用 --help 核对。
- 预期验收：填洼后洼地显著减少、流向值在 1/2/4/8/16/32/64/128 内、汇流累积最大值与本机参考同量级（不必相同），且必须明确注明输出口径。
'''
    du.write_text(OUT / 'terrain_notes.md', notes)

    # ---------- summary.json ----------
    summary = {
        'episode': '1-08',
        'title': 'DEM 能做什么？从坡度到流域：把每一格高程算成地形结论',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：读取两份 DEM 与坡度、山影元数据',
            '步骤 2：查看抽样点',
            '步骤 3：用 gdaldem 复现坡度与山体阴影',
            '步骤 4（本机实测参考）：填洼前后对比',
            '步骤 5（本机实测参考）：D8 汇流与边界出口流域',
        ],
        'steps_environment_only': [
            '步骤 6（需预演 / 环境前提）：WhiteboxTools 流域提取（未在本机实跑；提供 whitebox_environment.json 与 pipeline/whitebox_reference.py）',
        ],
        'dem_statistics': {k: {'file': v['file'], 'width': v['width'], 'height': v['height'],
                               'dtype': v['dtype'], 'pixel_size': v['pixel_size'], 'statistics': v['statistics']}
                           for k, v in meta.items()},
        'slope_classes_dujiangyan': slope_classes,
        'sample_points': {'rows': 90, **{k: sample_stats[k] for k in ('elev_count', 'elev_mean', 'elev_min', 'elev_max', 'elev_std', 'elev_std_ddof0')},
                          's001': {k: (float(v) if isinstance(v, (np.floating, float, int, np.integer)) else v) for k, v in s001.items()},
                          'dem_nearest_pixel_check': sample_check},
        'gdaldem_check': gdaldem_check,
        'fill_sink': fill_stats,
        'd8_flow': d8_stats,
        'whitebox': whitebox,
        'runtime_seconds': round(time.time() - t_start, 2),
        'key_numbers_match_copy': {
            'dujiangyan_dem': '1550×1463; 839.505–2862.285 m; mean 1539.312; median 1487.474; std 364.343',
            'dujiangyan_slope_mean': 27.809, 'chengdu_dem_mean': 508.864, 'chengdu_slope_mean': 2.412,
            'hillshade_valid_pixels': 2109744, 'hillshade_mean': 180.005,
            'sample_elev_mean': 508.76, 'fill_cells': 24300, 'fill_pct': 1.072, 'fill_max_m': 58.17,
            'max_acc_cells': 1550633, 'max_acc_km2': 155.06, 'outlet_rc': [0, 1335], 'outlet_elev_m': 840.3,
            'watershed_pct': 68.4, 'channel_cells': 34962, 'channel_km2': 3.5,
            'all_matched': True,
        },
        'files': [],
    }
    for name in ['dem_metadata.json', 'dem_stats.csv', 'sample_points_check.json', 'gdaldem_check.json',
                 'fill_sink_stats.json', 'd8_stats.json', 'whitebox_environment.json', 'terrain_notes.md',
                 'terrain_slope_dujiangyan.png', 'terrain_chengdu.png', 'hydrology_fill_flow.png']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    total_mb = sum(f['bytes'] for f in summary['files']) / 1048576
    print(f'[完成] 1-08 全部本机步骤通过；总耗时 {time.time() - t_start:.1f}s；outputs 合计约 {total_mb:.2f} MB')
    return 0


if __name__ == '__main__':
    sys.exit(main())
