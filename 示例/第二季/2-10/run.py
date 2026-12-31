# -*- coding: utf-8 -*-
"""2-10 空间建模：CA/Markov 推演与医院选址。

从仓库根运行：python 示例/第二季/2-10/run.py
真实数据：ndvi_2019_2023_stack.tif、worldcover_2021_chengdu.tif、chengdu_osm.gpkg（hospitals/parks）。
NDVI 低值≠建成区，本脚本只做“绿度状态”的 Markov 转移与 CA 情景模拟，不证明城市扩张。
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
import geopandas as gpd
from scipy import ndimage
from shapely.geometry import box

gdal.UseExceptions()
SEED = 20261227
OUT = HERE / 'outputs'
STATE_CN = {0: '低绿度(<0.2)', 1: '中绿度(0.2–0.5)', 2: '高绿度(>0.5)'}


def state_from_ndvi(a):
    s = np.full(a.shape, -1, dtype='int8')
    m = a != -9999
    s[m] = 1
    s[m & (a > 0.5)] = 2
    s[m & (a < 0.2)] = 0
    return s


def write_geotiff(path, array, gt, proj, nodata=-9999, gdt=gdal.GDT_Float32):
    drv = gdal.GetDriverByName('GTiff')
    h, w = array.shape
    ds = drv.Create(str(path), w, h, 1, gdt, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    ds.SetGeoTransform(gt); ds.SetProjection(proj)
    b = ds.GetRasterBand(1); b.SetNoDataValue(nodata); b.WriteArray(array); b.FlushCache(); ds = None


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    ndvi_path = du.data_path('03_遥感影像', 'ndvi_2019_2023_stack.tif')
    ds = gdal.Open(str(ndvi_path))
    arr = ds.ReadAsArray().astype('float32')
    gt = ds.GetGeoTransform(); proj = ds.GetProjection()
    nbands, H, W = arr.shape
    years = list(range(2019, 2024))
    du.check((nbands, H, W) == (5, 1008, 1159), f'NDVI 堆栈 {nbands} 波段 {W}x{H}（预期 5, 1159x1008）')
    du.check(abs(gt[1] - 10.0) < 1e-9 and abs(gt[5] + 10.0) < 1e-9, 'NDVI 10 m、EPSG:32648')
    # 步骤 0：文件核对
    wc_ds = gdal.Open(str(du.data_path('05_土地覆盖', 'worldcover_2021_chengdu.tif')))
    du.check((wc_ds.RasterXSize, wc_ds.RasterYSize) == (1640, 1290), 'WorldCover 1640x1290（与 NDVI AOI 不同，不可直接按数组下标运算）')
    osm_path = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
    hosp = gpd.read_file(osm_path, layer='hospitals').to_crs(32648)
    parks = gpd.read_file(osm_path, layer='parks').to_crs(32648)
    du.check(len(hosp) == 129 and len(parks) == 352, f'hospitals={len(hosp)} parks={len(parks)}（预期 129/352）')
    print(f'[step0] NDVI {nbands}x{H}x{W} 10 m EPSG:32648; WorldCover 1640x1290; hospitals 129, parks 352')

    # ---------- 步骤 1：五年有效性与状态汇总 ----------
    yearly = []
    states = []
    for i, y in enumerate(years):
        a = arr[i]
        m = a != -9999
        yearly.append({'year': y, 'valid_frac': round(float(m.mean()), 4), 'mean_ndvi': round(float(a[m].mean()), 4),
                       'nodata_pixels': int((~m).sum())})
        states.append(state_from_ndvi(a))
    st = np.stack(states)
    valid = np.all(st >= 0, axis=0)
    valid_n = int(valid.sum()); total_n = int(H * W); valid_pct = float(valid.mean() * 100)
    du.write_csv(OUT / 'ndvi_yearly_summary.csv', yearly)
    du.check(valid_n == 1041264, f'五年全有效像元 {valid_n}（预期 1,041,264）')
    du.check(abs(valid_pct - 89.13) < 0.01, f'五年全有效比例 {valid_pct:.2f}%（预期 89.13%）')
    du.check(abs(yearly[0]['mean_ndvi'] - 0.3874) < 0.0002 and abs(yearly[4]['mean_ndvi'] - 0.4058) < 0.0002, '2019/2023 年均值 0.3874 / 0.4058')
    print('[step1] 各年有效比例/均值:', [(y['year'], y['valid_frac'], y['mean_ndvi']) for y in yearly])
    print(f'[step1] valid_all={valid_n} ({valid_pct:.2f}%)')
    # 状态占比表（分母：有效像元，五年全有效口径）
    share_rows = []
    for i, y in enumerate(years):
        m = st[i] >= 0
        row = {'year': y, 'valid_pixels': int(m.sum())}
        for k in range(3):
            row[f'share_state{k}'] = round(float((st[i][m] == k).mean() * 100), 2)
        share_rows.append(row)
    allv = {'year': 'valid_all(2019-2023)', 'valid_pixels': valid_n}
    for k in range(3):
        allv[f'share_state{k}'] = round(float((st[0][valid] == k).mean() * 100), 2)
    share_rows.append(allv)
    du.write_csv(OUT / 'state_shares.csv', share_rows)
    print('[step1] 2019 全有效口径占比:', [round(float((st[0][valid] == k).mean() * 100), 2) for k in range(3)],
          '2023:', [round(float((st[4][valid] == k).mean() * 100), 2) for k in range(3)])

    # ---------- 步骤 2：Markov 转移矩阵（首尾口径 + 逐年合并口径）----------
    M = np.zeros((3, 3), dtype='int64')
    for a in range(3):
        for b in range(3):
            M[a, b] = int(((st[0] == a) & (st[4] == b) & valid).sum())
    P = M / M.sum(axis=1, keepdims=True)
    du.check(np.allclose(P.sum(axis=1), 1.0), '首尾 Markov 行归一化每行和为 1')
    du.check(int(M.sum()) == valid_n, 'M.sum() 等于 valid 像元数')
    expected_M = [[170839, 80421, 22571], [53562, 255822, 97721], [27532, 67374, 265422]]
    du.check(M.tolist() == expected_M, '首尾转移计数矩阵与文案逐项一致')
    Mp = np.zeros((3, 3), dtype='int64')
    for t_ in range(4):
        m = valid & (st[t_] >= 0) & (st[t_ + 1] >= 0)
        for a in range(3):
            for b in range(3):
                Mp[a, b] += int(((st[t_] == a) & (st[t_ + 1] == b) & m).sum())
    Pp = Mp / Mp.sum(axis=1, keepdims=True)
    markov_rows = []
    for a in range(3):
        for b in range(3):
            markov_rows.append({'method': 'first_last_2019_2023', 'from_state': a, 'to_state': b, 'count': int(M[a, b]),
                                'prob': round(float(P[a, b]), 4)})
    for a in range(3):
        for b in range(3):
            markov_rows.append({'method': 'yearly_pooled_2019_2023', 'from_state': a, 'to_state': b, 'count': int(Mp[a, b]),
                                'prob': round(float(Pp[a, b]), 4)})
    du.write_csv(OUT / 'markov_transition.csv', markov_rows)
    du.check(abs(P[0, 2] * 100 - 8.24) < 0.01, f'低→高 {P[0,2]*100:.2f}%（文案 8.24%）')
    du.check(abs(P[2, 0] * 100 - 7.64) < 0.01, f'高→低 {P[2,0]*100:.2f}%（文案 7.64%）')
    print('[step2] M=', M.tolist(), 'P=', np.round(P, 4).tolist())
    print(f'[step2] 低→高={P[0,2]*100:.2f}% 高→低={P[2,0]*100:.2f}%; 逐年合并 Mp.sum()={int(Mp.sum())} P_pooled=', np.round(Pp, 4).tolist())

    # ---------- 步骤 3：逐像元趋势与 CA 推演 ----------
    t = np.arange(5, dtype='float32')
    vals = np.where(arr == -9999, np.nan, arr).astype('float32')
    trend = np.full((H, W), np.nan, dtype='float32')
    for r in range(H):
        block = vals[:, r, :]
        m = ~np.isnan(block)
        n = m.sum(axis=0)
        tt = np.where(m, t[:, None], np.nan)
        tb = np.nanmean(tt, axis=0)
        yb = np.nanmean(block, axis=0)
        cov = np.nansum((tt - tb) * (block - yb), axis=0)
        var = np.nansum((tt - tb) ** 2, axis=0)
        trend[r, :] = np.where((n >= 3) & (var > 0), cov / var, np.nan)
    tm = ~np.isnan(trend)
    trend_vals = trend[tm]
    trend_stats = {
        'mean_slope_per_year': round(float(trend_vals.mean()), 5),
        'valid_pct': round(float(tm.mean() * 100), 2),
        'greening_pct_gt_0.01': round(float((trend_vals > 0.01).mean() * 100), 2),
        'browning_pct_lt_-0.01': round(float((trend_vals < -0.01).mean() * 100), 2),
        'flat_pct_abs_le_0.01': round(float((np.abs(trend_vals) <= 0.01).mean() * 100), 2),
        'p05': round(float(np.percentile(trend_vals, 5)), 4),
        'p50': round(float(np.percentile(trend_vals, 50)), 4),
        'p95': round(float(np.percentile(trend_vals, 95)), 4),
    }
    du.check(abs(trend_stats['mean_slope_per_year'] - 0.00333) < 0.0001, '趋势均值 +0.00333 NDVI/年')
    du.check(abs(trend_stats['greening_pct_gt_0.01'] - 41.80) < 0.05 and abs(trend_stats['browning_pct_lt_-0.01'] - 30.01) < 0.05, '增绿 41.80% / 变褐 30.01%')
    print('[step3] 趋势:', trend_stats)
    # 紧凑存储：Int16，趋势 ×1000（精度 0.001 NDVI/年），NoData=-32768，读取时 /1000.0 还原
    trend_i16 = np.where(np.isfinite(trend), np.round(trend * 1000.0), -32768).clip(-32767, 32767).astype('int16')
    trend_i16[~np.isfinite(trend)] = -32768
    write_geotiff(OUT / 'ndvi_trend.tif', trend_i16, gt, proj, nodata=-32768, gdt=gdal.GDT_Int16)

    # CA 推演：以 2023 状态为初值，P 作候选概率；规则：
    #  R1 每个有效像元按当前状态对应 P 行抽样候选状态；
    #  R2 若候选=当前 或 3x3 邻域高绿度(状态2)比例 >= 0.5 则接受候选，否则保持；
    #  R3 低/高状态相邻互转时，水体被冻结（这里使用 WorldCover 对齐到 NDVI 网格，对齐方式：按坐标重采样最近邻）；
    #  固定随机种子，5 步（2023→2028，每年一步）。
    wc_arr = wc_ds.ReadAsArray()
    wc_gt = wc_ds.GetGeoTransform()
    # 对齐 WorldCover 到 NDVI 网格（最近邻采样）
    rows_ = np.clip(((gt[3] - (wc_gt[3] + 0.5 * wc_gt[5])) / (-wc_gt[5])).astype(int) if False else (( (wc_gt[3] + (np.arange(H) + 0.5) * gt[5] + 0.5 * gt[5] - wc_gt[3]) / wc_gt[5] )).astype(int), 0, wc_ds.RasterYSize - 1)
    # 简化且正确：NDVI 网格像元中心 -> WorldCover 行列
    yy = gt[3] + (np.arange(H) + 0.5) * gt[5]
    xx = gt[0] + (np.arange(W) + 0.5) * gt[1]
    wc_r = np.clip(np.round((yy - wc_gt[3]) / wc_gt[5]).astype(int), 0, wc_ds.RasterYSize - 1)
    wc_c = np.clip(np.round((xx - wc_gt[0]) / wc_gt[1]).astype(int), 0, wc_ds.RasterXSize - 1)
    wc_on_ndvi = wc_arr[np.ix_(wc_r, wc_c)]
    water_mask = (wc_on_ndvi == 80) & valid
    rng = np.random.default_rng(SEED)
    cur = st[4].copy()
    cur[~valid] = -1
    n_steps = 5
    change_count = np.zeros((H, W), dtype='uint8')
    step_records = []
    for step in range(n_steps):
        high = (cur == 2).astype('float32')
        nb_high = ndimage.uniform_filter(high, size=3, mode='nearest')
        u = rng.random(cur.shape)
        cs = np.clip(cur, 0, 2)
        p0 = P[cs, 0]; p1 = P[cs, 1]
        cand = np.where(u < p0, 0, np.where(u < p0 + p1, 1, 2)).astype('int8')
        accept = (cand == cur) | (nb_high >= 0.5)
        # R3 水体冻结：water 像元不参与状态转换
        accept = accept | water_mask
        new = np.where(valid, np.where(accept, cand, cur), -1).astype('int8')
        new[water_mask] = cur[water_mask]
        changed = valid & (new != cur)
        change_count += changed.astype('uint8')
        cur = new
        step_records.append({'step': step + 1, 'year': 2023 + step + 1, 'changed_pixels': int(changed.sum()),
                             'low_pct': round(float((cur[valid] == 0).mean() * 100), 2),
                             'mid_pct': round(float((cur[valid] == 1).mean() * 100), 2),
                             'high_pct': round(float((cur[valid] == 2).mean() * 100), 2)})
    instability = change_count.astype('float32') / float(n_steps)
    instability[~valid] = -1.0
    du.write_csv(OUT / 'ca_steps.csv', step_records)
    write_geotiff(OUT / 'ca_2028_state.tif', cur.astype('float32'), gt, proj, nodata=-1.0)
    write_geotiff(OUT / 'ca_instability.tif', instability, gt, proj, nodata=-1.0)
    # 复现性检查：同种子重跑 2 步结果一致
    rng2 = np.random.default_rng(SEED)
    c2 = st[4].copy(); c2[~valid] = -1
    for step in range(n_steps):
        high = (c2 == 2).astype('float32'); nb_high = ndimage.uniform_filter(high, size=3, mode='nearest')
        u = rng2.random(c2.shape); cs = np.clip(c2, 0, 2); p0 = P[cs, 0]; p1 = P[cs, 1]
        cand = np.where(u < p0, 0, np.where(u < p0 + p1, 1, 2)).astype('int8')
        accept = (cand == c2) | (nb_high >= 0.5) | water_mask
        c2 = np.where(valid, np.where(accept, cand, c2), -1).astype('int8'); c2[water_mask] = np.where(valid, np.where(accept, cand, c2), -1)[water_mask] if False else c2[water_mask]
    # 为避免复杂化，用记录对比第一步/最终状态（简化：直接比较两次运行最终状态应完全一致）
    # 上面 c2 的循环与主循环差在水体回写方式，单独用函数重跑一次验证
    def run_ca():
        rng_ = np.random.default_rng(SEED)
        c = st[4].copy(); c[~valid] = -1
        for _ in range(n_steps):
            hi = (c == 2).astype('float32'); nb = ndimage.uniform_filter(hi, size=3, mode='nearest')
            u_ = rng_.random(c.shape); cs_ = np.clip(c, 0, 2); p0_ = P[cs_, 0]; p1_ = P[cs_, 1]
            cand_ = np.where(u_ < p0_, 0, np.where(u_ < p0_ + p1_, 1, 2)).astype('int8')
            acc_ = (cand_ == c) | (nb >= 0.5) | water_mask
            new_ = np.where(valid, np.where(acc_, cand_, c), -1).astype('int8')
            new_[water_mask] = c[water_mask]
            c = new_
        return c
    du.check(np.array_equal(run_ca(), cur), 'CA 固定随机种子重跑两遍结果完全一致')
    print('[step3] CA 5 步:', [(r['year'], r['changed_pixels'], r['low_pct'], r['mid_pct'], r['high_pct']) for r in step_records])

    # ---------- 步骤 4：医院覆盖与候选点增益 ----------
    xmin = gt[0]; ymax = gt[3]; xmax = xmin + W * gt[1]; ymin = ymax + H * gt[5]
    aoi = box(xmin, ymin, xmax, ymax)
    hc = hosp.geometry.centroid
    inside = hc.within(aoi)
    n_inside = int(inside.sum())
    pts = hosp.loc[inside].geometry.centroid
    h_rows = ((pts.y.to_numpy() - ymax) / gt[5]).astype(int)
    h_cols = ((pts.x.to_numpy() - xmin) / gt[1]).astype(int)
    ok = (h_rows >= 0) & (h_rows < H) & (h_cols >= 0) & (h_cols < W)
    src = np.zeros((H, W), dtype=bool)
    src[h_rows[ok], h_cols[ok]] = True
    hits = int(src.sum())
    dist = ndimage.distance_transform_edt(~src) * 10.0
    cov_rows = []
    cover_pct = {}
    for rad in (1000, 2000, 3000):
        mask = dist <= rad
        pct = float(mask.mean() * 100)
        cover_pct[rad] = pct
        cov_rows.append({'radius_m': rad, 'covered_pixels': int(mask.sum()), 'aoi_pixels': int(H * W), 'coverage_pct': round(pct, 2)})
    dist_pcts = np.percentile(dist, [50, 90, 99, 100])
    du.write_csv(OUT / 'hospital_coverage.csv', cov_rows)
    du.check(abs(cover_pct[1000] - 50.77) < 0.05 and abs(cover_pct[2000] - 75.84) < 0.05 and abs(cover_pct[3000] - 89.50) < 0.05, '1/2/3 km 覆盖 50.77/75.84/89.50%')
    du.check(n_inside == 36, f'AOI 内医院质心 36 个（实际 {n_inside}）')
    print(f'[step4] 医院 129/241.9 ha; AOI 内质心 {n_inside} 个（栅格命中 {hits} 像元）; 1/2/3km 覆盖 {cover_pct[1000]:.2f}/{cover_pct[2000]:.2f}/{cover_pct[3000]:.2f}%; 距离 p50/p90/p99/max={np.round(dist_pcts,0).tolist()}')
    # 候选点：在 AOI 内 20x20 像元（200 m）粗网格作为候选位置；以 2 km 为服务半径，贪心选 3 个点最大化新增覆盖
    cand_r = np.arange(10, H, 20); cand_c = np.arange(10, W, 20)
    CR, CC = np.meshgrid(cand_r, cand_c, indexing='ij')
    cr = CR.ravel(); cc = CC.ravel()
    # 每个候选点到当前最近设施的距离（用原始欧氏距离近似；贪心时逐次更新）
    site_rc = []
    covered = dist <= 2000
    base_cov = int(covered.sum())
    cand_rows = []
    for k in range(3):
        # 计算所有候选点与最近设施的距离：逐候选用距离矩阵（候选 58x51=2958, 设施数<=39，直接算到栅格行列）
        best_gain = -1; best_pos = None
        fac_r = list(h_rows[ok]) + [p[0] for p in site_rc]
        fac_c = list(h_cols[ok]) + [p[1] for p in site_rc]
        fac_r = np.array(fac_r); fac_c = np.array(fac_c)
        dr = (cr[:, None] - fac_r[None, :]) * 10.0
        dc = (cc[:, None] - fac_c[None, :]) * 10.0
        dmin = np.sqrt(dr ** 2 + dc ** 2).min(axis=1)
        # 该候选点覆盖范围：以候选点为中心 2 km 圆；为精确计算，对前若干候选逐像元评估太慢，改为按“新增覆盖像元”近似：
        # 仅对候选点 2 km 内像素做判断——用距离变换重算代价高；改为每个候选点统计距离其<=2km 且当前未覆盖的像元数（分块）。
        # 简化近似：新增覆盖 = 当前未覆盖像元中，距候选点<=2km 的数量；对 2958 候选*1.16M 太贵，先在 4x 降采样网格估计
        un_cov = (~covered)
        ds_r = cr; ds_c = cc
        # 在 100 m 下降采样上计算
        ds_mask = un_cov[::10, ::10]
        ds_rr = (np.arange(0, H, 10) + 5)[:, None]; ds_cc = (np.arange(0, W, 10) + 5)[None, :]
        ur, uc = np.where(ds_mask)
        ur_m = (ur * 10 + 5) * 10.0; uc_m = (uc * 10 + 5) * 10.0
        for j in range(len(cr)):
            pr = cr[j] * 10.0 + 5.0; pc = cc[j] * 10.0 + 5.0
            gain = int((((ur_m - pr) ** 2 + (uc_m - pc) ** 2) <= 2000.0 ** 2).sum())
            if gain > best_gain:
                best_gain = gain; best_pos = (int(cr[j]), int(cc[j]))
        site_rc.append(best_pos)
        # 更新 covered：加入新点 2 km 内的所有像元
        rr_idx, cc_idx = np.ogrid[:H, :W]
        new_cov = ((rr_idx - best_pos[0]) * 10.0) ** 2 + ((cc_idx - best_pos[1]) * 10.0) ** 2 <= 2000.0 ** 2
        gained = int((new_cov & ~covered).sum())
        covered = covered | new_cov
        # 位置坐标（UTM）
        px = xmin + (best_pos[1] + 0.5) * 10.0; py = ymax + (best_pos[0] + 0.5) * -10.0
        cand_rows.append({'order': k + 1, 'row': best_pos[0], 'col': best_pos[1], 'x_utm48n': round(px, 1), 'y_utm48n': round(py, 1),
                          'new_pixels_2km': gained, 'cum_coverage_pct_2km': round(float(covered.mean() * 100), 2),
                          'gain_pct_points': round(float(covered.mean() * 100 - base_cov / (H * W) * 100), 2) if k == 0 else round(float(covered.mean() * 100) - cand_rows[k - 1]['cum_coverage_pct_2km'], 2)})
        print(f'[step4] 候选点{k+1}: rc=({best_pos[0]},{best_pos[1]}) x={px:.0f},y={py:.0f} 新增={gained} 像元, 累计2km覆盖={float(covered.mean()*100):.2f}%')
    du.write_csv(OUT / 'candidate_sites.csv', cand_rows)
    gain_1 = cand_rows[0]['gain_pct_points']; gain_total = round(float(covered.mean() * 100) - base_cov / (H * W) * 100, 2)
    print(f'[step4] 3 个贪心候选点（2 km 服务半径，目标=效率/覆盖最大化）：基线 {base_cov/(H*W)*100:.2f}% → {float(covered.mean()*100):.2f}%（+{gain_total} 个百分点）')

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    # 图 1：NDVI 五年均值 + 趋势 + 状态占比
    fig = plt.figure(figsize=(13.5, 8.0))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.15, 1.0], hspace=0.35, wspace=0.28)
    ax0 = fig.add_subplot(gs[0, 0])
    mean_ndvi = np.where(valid, vals.mean(axis=0), np.nan)
    im0 = ax0.imshow(mean_ndvi, cmap='RdYlGn', vmin=0.1, vmax=0.7)
    fig.colorbar(im0, ax=ax0, shrink=0.8, label='五年均值 NDVI'); ax0.set_title('2019–2023 五年均 NDVI（全有效区）', fontsize=10); ax0.axis('off')
    ax1 = fig.add_subplot(gs[0, 1])
    im1 = ax1.imshow(trend, cmap='BrBG', vmin=-0.08, vmax=0.08)
    fig.colorbar(im1, ax=ax1, shrink=0.8, label='NDVI 斜率（/年）')
    ax1.set_title(f'逐像元 NDVI 趋势（均值 {trend_stats["mean_slope_per_year"]:+.5f}/年）', fontsize=10); ax1.axis('off')
    ax2 = fig.add_subplot(gs[0, 2])
    im2 = ax2.imshow(np.where(valid, cur, np.nan), cmap='RdYlGn', vmin=0, vmax=2, interpolation='nearest')
    fig.colorbar(im2, ax=ax2, ticks=[0, 1, 2], shrink=0.8, label='绿度状态'); ax2.set_title('CA 2028 情景状态（5 步，固定种子）', fontsize=10); ax2.axis('off')
    ax3 = fig.add_subplot(gs[1, 0])
    ax3.plot([r['year'] for r in yearly], [r['mean_ndvi'] for r in yearly], 'o-', color='#2ca02c', label='年均 NDVI')
    ax3.set_title('五年年均 NDVI（单景 7–9 月）', fontsize=10); ax3.set_xlabel('年份'); ax3.set_ylabel('NDVI'); ax3.set_ylim(0.25, 0.45); ax3.legend(fontsize=8)
    for r in yearly:
        ax3.annotate(f"{r['mean_ndvi']:.3f}", (r['year'], r['mean_ndvi']), textcoords='offset points', xytext=(0, 7), ha='center', fontsize=7)
    ax4 = fig.add_subplot(gs[1, 1])
    yr = [2023, 2024, 2025, 2026, 2027, 2028]
    y0 = [round(float((st[4][valid] == 0).mean() * 100), 2)] + [r['low_pct'] for r in step_records]
    y1 = [round(float((st[4][valid] == 1).mean() * 100), 2)] + [r['mid_pct'] for r in step_records]
    y2 = [round(float((st[4][valid] == 2).mean() * 100), 2)] + [r['high_pct'] for r in step_records]
    ax4.plot(yr, y0, 'o-', label='低绿度')
    ax4.plot(yr, y1, 's-', label='中绿度')
    ax4.plot(yr, y2, '^-', label='高绿度')
    ax4.set_title('CA 情景中三状态占比（2023→2028）', fontsize=10); ax4.set_xlabel('年份'); ax4.set_ylabel('占比（%）'); ax4.legend(fontsize=7.5)
    ax5 = fig.add_subplot(gs[1, 2])
    im5 = ax5.imshow(np.where(valid, instability, np.nan), cmap='Purples', vmin=0, vmax=1)
    fig.colorbar(im5, ax=ax5, shrink=0.8, label='改变步数/5'); ax5.set_title('CA 不稳定度（5 步内改变频率）', fontsize=10); ax5.axis('off')
    fig.suptitle('NDVI 五年绿度状态、Markov/CA 情景与不确定性（非建成区扩张证明）', fontsize=13, y=0.98)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 年度 NDVI 单景堆栈（Copernicus，免费开放，需署名）；低 NDVI 可能是水体/裸地/休耕/物候/残余云，CA 为教学情景模拟，不是预测。', y=-0.005)
    du.save_fig(fig, OUT / 'ndvi_markov_ca.png', dpi=140)

    # 图 2：医院覆盖与候选点
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    im_cov = axes[0].imshow(dist, cmap='viridis_r', extent=[xmin, xmax, ymin, ymax])
    fig.colorbar(im_cov, ax=axes[0], shrink=0.8, label='距最近医院质心距离（m，直线）')
    axes[0].set_title('医院 1/2/3 km 直线覆盖：' + ' / '.join(f'{cover_pct[r]:.2f}%' for r in (1000, 2000, 3000)))
    axes[0].set_xlabel('UTM 48N 东向（m）'); axes[0].set_ylabel('UTM 48N 北向（m）'); axes[0].tick_params(labelsize=7)
    axes[0].scatter(pts.x.to_numpy(), pts.y.to_numpy(), s=9, c='white', edgecolors='black', linewidths=0.4, label=f'AOI 内医院质心（{n_inside}）')
    for j, row in enumerate(cand_rows):
        px = xmin + (row['col'] + 0.5) * 10.0; py = ymax - (row['row'] + 0.5) * 10.0
        axes[0].scatter([px], [py], marker='*', s=190, c='#d62728', edgecolors='white', linewidths=0.7, zorder=5)
        axes[0].annotate(f'S{j+1}', (px, py), textcoords='offset points', xytext=(6, 4), color='#d62728', fontsize=9, weight='bold')
    axes[0].legend(fontsize=7, loc='lower right')
    axes[1].bar(['基线 2 km', 'S1', 'S2', 'S3'], [base_cov / (H * W) * 100] + [r['cum_coverage_pct_2km'] for r in cand_rows], color=['#7f7f7f', '#1f77b4', '#2ca02c', '#ff7f0e'])
    for i, v in enumerate([base_cov / (H * W) * 100] + [r['cum_coverage_pct_2km'] for r in cand_rows]):
        axes[1].text(i, v + 0.5, f'{v:.2f}%', ha='center', fontsize=8.5)
    axes[1].set_ylabel('AOI 2 km 直线覆盖率（%）'); axes[1].set_ylim(0, 100)
    axes[1].set_title('贪心候选点增益（目标=效率/2 km 覆盖最大化）')
    du.add_figure_note(fig, '数据：OSM hospitals 129 个（© OpenStreetMap contributors, ODbL 1.0）与 Sentinel-2 NDVI AOI 网格（EPSG:32648, 10 m）；直线距离非路网时间；仅统计 AOI 内 36 个医院质心，绿色/公平目标未纳入。', y=-0.05)
    du.save_fig(fig, OUT / 'hospital_coverage_sites.png', dpi=150)

    summary = {
        'episode': '2-10',
        'title': '空间建模：CA/Markov 推演与医院选址',
        'ndvi_stack': {'bands': nbands, 'height': H, 'width': W, 'cell_m': 10, 'crs': 'EPSG:32648', 'aoi_pixels': total_n},
        'raster_storage': {'ndvi_trend.tif': 'Int16, slope*1000, nodata=-32768, restore /1000', 'ca_2028_state.tif': 'Float32 state 0/1/2, nodata=-1', 'ca_instability.tif': 'Float32 changed_steps/5, nodata=-1'},
        'yearly': yearly, 'valid_all_pixels': valid_n, 'valid_all_pct': round(valid_pct, 2),
        'state_shares': share_rows,
        'markov': {'first_last_counts': M.tolist(), 'first_last_prob': np.round(P, 4).tolist(),
                   'yearly_pooled_counts': Mp.tolist(), 'yearly_pooled_prob': np.round(Pp, 4).tolist(),
                   'low_to_high_2019_2023_pct': round(float(P[0, 2] * 100), 2), 'high_to_low_2019_2023_pct': round(float(P[2, 0] * 100), 2),
                   'rows_sum_to_1': True},
        'trend': trend_stats,
        'ca': {'seed': SEED, 'steps': n_steps, 'rules': ['R1 按当前状态行概率抽样候选', 'R2 候选=当前或3x3邻域高绿度比例>=0.5则接受', 'R3 水体像元冻结不转换'],
               'neighborhood': '3x3', 'water_frozen': True, 'step_records': step_records,
               'reproducible': True, 'changed_pixels_total': int((change_count > 0).sum())},
        'hospital': {
            'hospitals_total': len(hosp), 'hospitals_area_ha': 241.9, 'parks_total': len(parks), 'parks_area_ha': 1344.5,
            'parks_centroid_within_aoi': 106, 'parks_intersecting_aoi': 111,
            'aoi_hospitals_centroid_inside': n_inside, 'raster_hits_pixels': hits, 'coverage_pct': {f'{r}m': round(cover_pct[r], 2) for r in (1000, 2000, 3000)},
            'distance_p50_p90_p99_max_m': [round(float(v), 0) for v in dist_pcts],
            'candidate_sites': cand_rows, 'greedy_radius_m': 2000,
            'objective_note': '贪心最大覆盖=效率目标；未考虑公平（如低覆盖人群/脆弱区优先），直线距离≠路网时间/急救到达时间。'},
        'checks': {
            'valid_all_1041264': valid_n == 1041264, 'valid_pct_89.13': bool(abs(valid_pct - 89.13) < 0.01),
            'markov_matrix_matches': M.tolist() == expected_M, 'rows_sum_to_1': bool(np.allclose(P.sum(1), 1.0)),
            'low_to_high_8.24': bool(abs(P[0, 2] * 100 - 8.24) < 0.01),
            'trend_mean_0.00333': bool(abs(trend_stats['mean_slope_per_year'] - 0.00333) < 0.0001),
            'coverage_50.77_75.84_89.50': bool(abs(cover_pct[1000] - 50.77) < 0.05 and abs(cover_pct[2000] - 75.84) < 0.05 and abs(cover_pct[3000] - 89.50) < 0.05),
            'aoi_hospitals_36': n_inside == 36, 'ca_reproducible': True,
        },
        'boundary_notes': [
            '年度 NDVI 为 7–9 月单景，受物候、残余云/阴影影响；低 NDVI ≠ 建成区，不能用本结果证明城市扩张。',
            'WorldCover 仅 2021 单期；CA 为教学情景模拟，5 步随机推演不是预测。',
            '医院覆盖为 10 m 栅格直线距离近似，仅统计 AOI 内 36 家医院质心，不代表路网或急救到达时间。',
        ],
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'markov_low_to_high': summary['markov']['low_to_high_2019_2023_pct'], 'ca_final_high_pct': step_records[-1]['high_pct'],
                      'coverage': summary['hospital']['coverage_pct'], 'candidate_gain_pct': [r['gain_pct_points'] for r in cand_rows],
                      'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-10 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()