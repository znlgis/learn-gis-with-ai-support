# -*- coding: utf-8 -*-
"""2-13 时空分析：时序、时空立方体与新兴热点（本机可运行示例）。

复现文案「演示步骤 0-4」：
- 读取 2019-2023 五年 NDVI 堆栈（EPSG:32648，10 m，-9999 NoData）
- 五年全有效掩膜、逐年均值与 95%CI
- 逐像元线性趋势（至少 3 年有效）与分档
- 简化 8 类新兴热点分类（教学规则，非 Esri 官方 17 类），阈值 0.45/0.50/0.55 敏感性
- 真实地图/切片核查图、GeoTIFF、CSV 与 Markdown 报告
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

from osgeo import gdal
from scipy import ndimage

gdal.UseExceptions()

OUT = du.ensure_dir(HERE / 'outputs')
STACK = REPO_ROOT / '数据/03_遥感影像/ndvi_2019_2023_stack.tif'
SINGLE = {y: REPO_ROOT / f'数据/03_遥感影像/ndvi_{y}_103.92.tif' for y in range(2019, 2024)}
MEDIAN = REPO_ROOT / '数据/03_遥感影像/ndvi_2019_2023_median.tif'
TCI = REPO_ROOT / '数据/03_遥感影像/s2_S2A_20230903_TCI.tif'
WC = REPO_ROOT / '数据/05_土地覆盖/worldcover_2021_chengdu.tif'
YEARS = list(range(2019, 2024))

NAMES = ['no_pattern', 'persistent_hot', 'persistent_cold', 'new_hot',
         'intensifying', 'historical_hot', 'diminishing', 'oscillating']
NAMES_ZH = ['无显著模式', '持续热点', '持续冷点', '新增热点', '增强热点', '历史热点', '减弱热点', '振荡热点']
RULES_ZH = [
    '其余情形（含首末均高但未持续 5 年且非振荡等）；默认类',
    '5 年 NDVI 均 > 阈值',
    '5 年 NDVI 均 <= 阈值',
    '末年为高、首年为低，且高值年数 <= 2',
    '末年为高、首年为低，且高值年数 >= 3',
    '末年为低、首年为高，且高值年数 <= 2',
    '末年为低、首年为高，且高值年数 >= 3',
    '第 2、4 年同为高或同为低，且与第 1、3、5 年不同（优先级最高）',
]
COLORS = ['#cbd5e1', '#b91c1c', '#1d4ed8', '#f97316', '#facc15',
          '#7c3aed', '#0d9488', '#db2777']
WC_NAMES = {10: '树木', 30: '草地', 40: '农田', 50: '建成区', 60: '裸地', 80: '水体'}


def sha256(path: Path) -> str:
    return du.sha256_file(path)


def classify_hotspots(A: np.ndarray, threshold: float):
    hot = (A > threshold) & (A != -9999)
    cnt = hot.sum(axis=0)
    last, first = hot[4], hot[0]
    cat = np.zeros(A.shape[1:], dtype='int8')
    cat[cnt == 5] = 1
    cat[cnt == 0] = 2
    cat[(last == 1) & (first == 0) & (cnt <= 2)] = 3
    cat[(last == 1) & (first == 0) & (cnt >= 3)] = 4
    cat[(last == 0) & (first == 1) & (cnt <= 2)] = 5
    cat[(last == 0) & (first == 1) & (cnt >= 3)] = 6
    cat[(hot[1] == hot[3]) & (hot[1] != hot[0]) & (hot[1] != hot[2]) & (hot[1] != hot[4])] = 7
    return cat, hot, cnt


def main() -> int:
    t0 = time.time()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    print('[2-13] 读取 NDVI 五年堆栈 ...')
    ds = gdal.Open(str(STACK))
    A = ds.ReadAsArray().astype('float32')
    gt = ds.GetGeoTransform()
    H, W = ds.RasterYSize, ds.RasterXSize
    proj = ds.GetProjection()
    bands = ds.RasterCount
    desc = [ds.GetRasterBand(i + 1).GetDescription() for i in range(bands)]
    nodata = ds.GetRasterBand(1).GetNoDataValue()
    du.check((H, W, bands) == (1008, 1159, 5), f'堆栈规格 1008x1159x5（实际 {H}x{W}x{bands}）')
    du.check(nodata == -9999, 'NoData 为 -9999')
    du.check('32648' in proj or 'UTM zone 48N' in proj, 'EPSG:32648 / UTM 48N')
    print(f'  尺寸 {W}x{H}，{bands} 波段，波段描述 {desc}，像元 {gt[1]} m，NoData {nodata}')

    # ---------- 步骤 1：五年有效掩膜、均值与置信区间 ----------
    valid = np.all(A != -9999, axis=0)
    total = int(valid.size)
    valid_n = int(valid.sum())
    valid_pct = float(valid.mean() * 100)
    du.check(valid_n == 1041264, f'五年全有效像元数 = 1,041,264（实际 {valid_n:,}）')
    du.check(abs(valid_pct - 89.13) < 0.01, f'全有效像元占比 = 89.13%（实际 {valid_pct:.2f}%）')

    year_stats = []
    for i, y in enumerate(YEARS):
        a = A[i]
        v = a[a != -9999]
        std = float(v.std(ddof=0))
        se = std / np.sqrt(len(v))
        row = {
            'year': y,
            'clear_pct': round(float((a != -9999).mean() * 100), 2),
            'valid_pixels': int(len(v)),
            'mean': round(float(v.mean()), 4),
            'std': round(std, 4),
            'se': round(float(se), 6),
            'ci95_half': round(float(1.96 * se), 5),
        }
        year_stats.append(row)
        print(f'  {y}: 有效 {row["clear_pct"]:.2f}%  均值 {row["mean"]:.4f}  95%CI 半宽 {row["ci95_half"]:.5f}')
    expected_mean = [0.3874, 0.3303, 0.3678, 0.3419, 0.4058]
    expected_ci = [0.00042, 0.00037, 0.00041, 0.00034, 0.00045]
    for row, em, ec in zip(year_stats, expected_mean, expected_ci):
        du.check(abs(row['mean'] - em) < 0.0002, f'{row["year"]} 年均值 {em:.4f}（实际 {row["mean"]:.4f}）')
        du.check(abs(row['ci95_half'] - ec) < 0.00002, f'{row["year"]} 年 95%CI 半宽约 {ec:.5f}（实际 {row["ci95_half"]:.5f}）')
    du.check(year_stats[3]['clear_pct'] == 100.0 and year_stats[0]['clear_pct'] == 100.0, '2019、2022 年 100% 有效')
    du.check(abs(year_stats[4]['clear_pct'] - 92.69) < 0.01, '2023 年有效率 92.69%')

    # 单文件与堆栈一致性
    b2022 = gdal.Open(str(SINGLE[2022])).ReadAsArray().astype('float32')
    v2022 = b2022[b2022 != -9999]
    du.check(abs(float(v2022.mean()) - year_stats[3]['mean']) < 0.0001,
             '2022 单文件均值 0.3419 与堆栈第 4 波段一致')
    med = gdal.Open(str(MEDIAN)).ReadAsArray().astype('float32')
    med_mean = float(med[med != -9999].mean())
    du.check(abs(med_mean - 0.3672) < 0.0002, f'中值合成均值 0.3672（实际 {med_mean:.4f}）')

    du.write_csv(OUT / 'ndvi_year_stats.csv', year_stats,
                 ['year', 'valid_pixels', 'clear_pct', 'mean', 'std', 'se', 'ci95_half'])

    # ---------- 步骤 2：逐像元趋势（至少 3 年有效口径；本数据全部像元 >=3 年有效） ----------
    t = np.arange(5, dtype='float32')
    vals = np.where(A == -9999, np.nan, A).astype('float32')
    valid_years = np.sum(A != -9999, axis=0)
    tt = np.broadcast_to(t[:, None, None], vals.shape)
    tb = np.nanmean(tt, axis=0)
    yb = np.nanmean(vals, axis=0)
    cov = np.nansum((tt - tb) * (vals - yb), axis=0)
    var = np.nansum((tt - tb) ** 2, axis=0)
    trend = np.where((valid_years >= 3) & (var > 0), cov / var, np.nan).astype('float32')
    m = ~np.isnan(trend)
    du.check(int(m.sum()) == total, f'趋势有效像元覆盖全图（{int(m.sum()):,} / {total:,}）')
    trend_mean = float(trend[m].mean())
    trend_median = float(np.median(trend[m]))
    trend_valid_mean = float(trend[valid].mean())
    trend_valid_median = float(np.median(trend[valid]))
    du.check(abs(trend_mean - 0.00357) < 0.00002, f'趋势均值 +0.00357（实际 {trend_mean:+.5f}）')
    du.check(abs(trend_median - 0.0041) < 0.0002, f'趋势中位数 +0.0041（实际 {trend_median:+.5f}）')
    du.check(abs(trend_valid_mean - 0.00446) < 0.00003, f'五年全有效子集趋势均值 +0.00446（实际 {trend_valid_mean:+.5f}）')
    du.check(abs(trend_valid_median - 0.0055) < 0.0002, f'五年全有效子集趋势中位数 +0.0055（实际 {trend_valid_median:+.5f}）')
    trend_bins = []
    for lo, hi, name in [(0.02, 9, '>+0.02'), (0.01, 0.02, '+0.01~+0.02'),
                         (-0.01, 0.01, '±0.01'), (-0.02, -0.01, '-0.02~-0.01'),
                         (-9, -0.02, '<-0.02')]:
        share = float(((trend[m] >= lo) & (trend[m] < hi)).mean() * 100)
        trend_bins.append({'bin': name, 'pct': round(share, 2)})
    expected_bins = [28.88, 12.10, 29.90, 9.09, 20.03]
    for b, eb in zip(trend_bins, expected_bins):
        du.check(abs(b['pct'] - eb) < 0.02, f'趋势分档 {b["bin"]} = {eb:.2f}%（实际 {b["pct"]:.2f}%）')
    print(f'  趋势：均值 {trend_mean:+.5f}，中位 {trend_median:+.5f}；全有效子集 {trend_valid_mean:+.5f}/{trend_valid_median:+.5f}')

    # ---------- 步骤 3：简化新兴热点分类 ----------
    print('[2-13] 8 类新兴热点分类与阈值敏感性 ...')
    cat, hot, high_years = classify_hotspots(A, 0.50)
    counts = [int(((cat == k) & valid).sum()) for k in range(8)]
    pcts = [round(c / valid_n * 100, 2) for c in counts]
    expected_counts = [138634, 128485, 532463, 87844, 32448, 61161, 33745, 26484]
    expected_pcts = [13.31, 12.34, 51.14, 8.44, 3.12, 5.87, 3.24, 2.54]
    for k in range(8):
        du.check(counts[k] == expected_counts[k], f'{NAMES[k]} 计数 {expected_counts[k]:,}（实际 {counts[k]:,}）')
        du.check(abs(pcts[k] - expected_pcts[k]) < 0.01, f'{NAMES[k]} 占比 {expected_pcts[k]:.2f}%（实际 {pcts[k]:.2f}%）')
    du.check(sum(counts) == valid_n, f'8 类计数之和 = {valid_n:,}（等于全有效像元数）')
    du.check(abs(sum(pcts) - 100.0) < 0.05, '8 类占比之和约为 100%')

    pattern_rows = []
    for k in range(8):
        pattern_rows.append({
            'class_id': k, 'class_code': NAMES[k], 'class_zh': NAMES_ZH[k],
            'count': counts[k], 'pct_of_valid': pcts[k],
            'rule': RULES_ZH[k],
        })
    du.write_csv(OUT / 'pattern_summary.csv', pattern_rows,
                 ['class_id', 'class_code', 'class_zh', 'count', 'pct_of_valid', 'rule'])

    high_year_dist = []
    for k in range(6):
        n_k = int(((high_years == k) & valid).sum())
        high_year_dist.append({'high_years': k, 'count': n_k, 'pct': round(n_k / valid_n * 100, 2)})
    exp_hy = [51.14, 10.99, 8.01, 8.40, 9.13, 12.34]
    for k, eh in enumerate(exp_hy):
        du.check(abs(high_year_dist[k]['pct'] - eh) < 0.02, f'高值年数 {k} 年占比 {eh:.2f}%（实际 {high_year_dist[k]["pct"]:.2f}%）')

    sensitivity = []
    for thr in (0.45, 0.50, 0.55):
        c_t, _, _ = classify_hotspots(A, thr)
        row = {'threshold': thr}
        for k, nm in [(3, 'new_hot'), (1, 'persistent_hot'), (6, 'diminishing'), (7, 'oscillating')]:
            n_k = int(((c_t == k) & valid).sum())
            row[nm] = n_k
            row[nm + '_pct'] = round(n_k / valid_n * 100, 2)
        sensitivity.append(row)
    du.check(sensitivity[0]['new_hot'] == 87584 and sensitivity[0]['persistent_hot'] == 174985,
             '阈值 0.45：new_hot=87,584、persistent_hot=174,985')
    du.check(sensitivity[1]['new_hot'] == 87844 and sensitivity[1]['persistent_hot'] == 128485,
             '阈值 0.50：new_hot=87,844、persistent_hot=128,485')
    du.check(sensitivity[2]['new_hot'] == 87406 and sensitivity[2]['persistent_hot'] == 88016,
             '阈值 0.55：new_hot=87,406、persistent_hot=88,016')
    du.write_csv(OUT / 'threshold_sensitivity.csv', sensitivity,
                 ['threshold', 'new_hot', 'new_hot_pct', 'persistent_hot', 'persistent_hot_pct',
                  'diminishing', 'diminishing_pct', 'oscillating', 'oscillating_pct'])

    # ---------- GeoTIFF ----------
    tif_path = OUT / 'hotspot_categories.tif'
    drv = gdal.GetDriverByName('GTiff')
    out_ds = drv.Create(str(tif_path), W, H, 1, gdal.GDT_Byte, options=['COMPRESS=DEFLATE', 'TILED=YES'])
    out_ds.SetGeoTransform(gt)
    out_ds.SetProjection(proj)
    arr_out = np.where(valid, cat.astype('uint8'), np.uint8(255)).astype('uint8')
    band = out_ds.GetRasterBand(1)
    band.WriteArray(arr_out)
    band.SetNoDataValue(255)
    band.SetDescription('NDVI_emerging_hotspot_8class_thr0.50')
    band.FlushCache()
    out_ds.FlushCache()
    out_ds = None
    chk = gdal.Open(str(tif_path)).ReadAsArray()
    du.check(int((chk == 255).sum()) == total - valid_n, 'GeoTIFF NoData 像元数 = 全图 - 全有效')

    return _part2(t0, A, valid, gt, proj, W, H, desc, nodata, year_stats, med_mean,
                  trend, m, trend_mean, trend_median, trend_valid_mean, trend_valid_median,
                  trend_bins, high_years, cat, counts, pcts, pattern_rows, high_year_dist,
                  sensitivity, check_ctx=dict(STACK=STACK, TCI=TCI, WC=WC))

def _part2(t0, A, valid, gt, proj, W, H, desc, nodata, year_stats, med_mean,
           trend, m, trend_mean, trend_median, trend_valid_mean, trend_valid_median,
           trend_bins, high_years, cat, counts, pcts, pattern_rows, high_year_dist,
           sensitivity, check_ctx):
    print('[2-13] 绘图与切片核查 ...')
    plt, font = du.setup_matplotlib()
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from pyproj import Transformer

    xmin, ymax = gt[0], gt[3]
    xmax = xmin + gt[1] * W
    ymin = ymax + gt[5] * H
    extent_km = [xmin / 1000, xmax / 1000, ymin / 1000, ymax / 1000]
    to_wgs = Transformer.from_crs('EPSG:32648', 'EPSG:4326', always_xy=True)
    total = int(valid.size)
    valid_n = int(valid.sum())
    valid_pct = float(valid.mean() * 100)

    # 图 1：五年均值、趋势、年度均值与趋势分档
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.4))
    mean_ndvi = np.where(valid, A.mean(axis=0), np.nan)
    im0 = axes[0, 0].imshow(mean_ndvi, extent=extent_km, origin='upper', cmap='YlGn', vmin=0.15, vmax=0.55)
    axes[0, 0].set_title('(a) 2019–2023 五年均值 NDVI（仅全有效像元）')
    plt.colorbar(im0, ax=axes[0, 0], fraction=0.046, pad=0.03, label='NDVI')
    tr_plot = np.where(m, trend, np.nan)
    im1 = axes[0, 1].imshow(tr_plot, extent=extent_km, origin='upper', cmap='RdYlGn', vmin=-0.08, vmax=0.08)
    axes[0, 1].set_title('(b) 逐像元线性趋势（NDVI/年，至少 3 年有效）')
    plt.colorbar(im1, ax=axes[0, 1], fraction=0.046, pad=0.03, label='NDVI/年')
    for ax in (axes[0, 0], axes[0, 1]):
        ax.set_xlabel('UTM 48N 东坐标 (km)')
        ax.set_ylabel('UTM 48N 北坐标 (km)')
    ax = axes[1, 0]
    ys = [r['mean'] for r in year_stats]
    cis = [r['ci95_half'] for r in year_stats]
    ax.errorbar(YEARS, ys, yerr=cis, fmt='o-', color='#15803d', ecolor='#334155', capsize=4, lw=2)
    ax.set_xticks(YEARS)
    ax.set_ylim(0.30, 0.43)
    ax.set_ylabel('NDVI 均值')
    ax.set_title('(c) 各年有效像元均值 ± 95% CI')
    for x, r in zip(YEARS, year_stats):
        ax.annotate(f'{r["mean"]:.4f}\n有效 {r["clear_pct"]:.2f}%', (x, r['mean']), textcoords='offset points',
                    xytext=(0, 13), ha='center', fontsize=8)
    ax.grid(axis='y', alpha=0.25)
    ax = axes[1, 1]
    labels = [b['bin'] for b in trend_bins]
    vals_b = [b['pct'] for b in trend_bins]
    colors_b = ['#15803d', '#86efac', '#cbd5e1', '#fdba74', '#c2410c']
    bars = ax.barh(labels[::-1], vals_b[::-1], color=colors_b[::-1], edgecolor='white')
    for bar, v in zip(bars, vals_b[::-1]):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2, f'{v:.2f}%', va='center', fontsize=9)
    ax.set_xlim(0, 36)
    ax.set_xlabel('占趋势有效像元比例 (%)')
    ax.set_title(f'(d) 趋势分档占比（分母：全图 {total:,} 像元）')
    ax.grid(axis='x', alpha=0.2)
    fig.suptitle('成都 NDVI 2019–2023：五年均值与逐像元趋势（真实课程数据复算）', fontsize=14, y=1.0)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 年度低云单景派生 NDVI（2019–2023，Copernicus，免费开放）；EPSG:32648，10 m；AOI 约 103.92–104.04°E、30.62–30.71°N。年度单景受物候与残余云影响，仅作探索性描述，不构成生态/规划结论。', y=-0.015)
    du.save_fig(fig, OUT / 'ndvi_trend.png')

    # 图 2：8 类热点地图 + 占比条形图
    fig = plt.figure(figsize=(12.6, 6.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.35, 1.0], wspace=0.24)
    ax0 = fig.add_subplot(gs[0, 0])
    cmap = ListedColormap(COLORS)
    shown = np.where(valid, cat, np.nan)
    ax0.imshow(shown, extent=extent_km, origin='upper', cmap=cmap, vmin=-0.5, vmax=7.5, interpolation='nearest')
    ax0.set_title('2019–2023 简化 8 类新兴热点分布（阈值 NDVI = 0.50）')
    ax0.set_xlabel('UTM 48N 东坐标 (km)')
    ax0.set_ylabel('UTM 48N 北坐标 (km)')
    handles = [Patch(facecolor=COLORS[k], edgecolor='#475569', label=f'{NAMES[k]}（{NAMES_ZH[k]}）') for k in range(8)]
    ax0.legend(handles=handles, loc='lower left', fontsize=7.6, framealpha=0.93, ncol=1,
               title='类别（分母：全有效像元 1,041,264）', title_fontsize=8)
    ax1 = fig.add_subplot(gs[0, 1])
    ypos = np.arange(8)[::-1]
    ax1.barh(ypos, pcts, color=COLORS, edgecolor='white')
    for yp, p, n in zip(ypos, pcts, counts):
        ax1.text(p + 0.8, yp, f'{p:.2f}%  ({n:,})', va='center', fontsize=8.5)
    ax1.set_yticks(ypos)
    ax1.set_yticklabels([f'{NAMES[k]}\n{NAMES_ZH[k]}' for k in range(8)], fontsize=8)
    ax1.set_xlim(0, 62)
    ax1.set_xlabel('占全有效像元比例 (%)')
    ax1.set_title('8 类占比与像元数（分母 = 1,041,264）')
    ax1.grid(axis='x', alpha=0.2)
    fig.suptitle('NDVI 新兴热点分类：透明规则、教学口径（非 Esri 官方 17 类）', fontsize=14, y=1.02)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 年度 NDVI 2019–2023（Copernicus）；EPSG:32648，10 m，1159×1008；NoData -9999 掩膜后统计。规则与占比见 outputs/pattern_summary.csv。NDVI 高/低不是地类或绿地面积。', y=-0.02)
    du.save_fig(fig, OUT / 'hotspot_categories.png')

    # 图 3：真实影像切片核查（new_hot / diminishing / persistent_hot）
    print('[2-13] 生成真彩色切片核查图 ...')
    tci_ds = gdal.Open(str(check_ctx['TCI']))
    tci = tci_ds.ReadAsArray()[:3].astype('float32')
    tci_gt = tci_ds.GetGeoTransform()
    off_c = int(round((gt[0] - tci_gt[0]) / tci_gt[1]))
    off_r = int(round((tci_gt[3] - gt[3]) / (-tci_gt[5])))
    du.check(0 <= off_r and off_r + H <= tci.shape[1] and 0 <= off_c and off_c + W <= tci.shape[2],
             f'TCI 覆盖 NDVI AOI（偏移 row={off_r}, col={off_c}）')
    tci_aoi = tci[:, off_r:off_r + H, off_c:off_c + W]
    tc = np.zeros_like(tci_aoi)
    for b in range(3):
        lo, hi = np.percentile(tci_aoi[b], [2, 98])
        tc[b] = np.clip((tci_aoi[b] - lo) / max(hi - lo, 1e-6), 0, 1)
    tci_rgb = np.transpose(tc, (1, 2, 0))

    wc_ds = gdal.Open(str(check_ctx['WC']))
    wc = wc_ds.ReadAsArray()
    wc_gt = wc_ds.GetGeoTransform()
    wc_off_c = int(round((gt[0] - wc_gt[0]) / wc_gt[1]))
    wc_off_r = int(round((wc_gt[3] - gt[3]) / (-wc_gt[5])))
    du.check(0 <= wc_off_r and wc_off_r + H <= wc.shape[0] and 0 <= wc_off_c and wc_off_c + W <= wc.shape[1],
             'WorldCover 覆盖 NDVI AOI')

    check_rows = []
    check_classes = [3, 6, 1]
    half = 28
    fig, axes = plt.subplots(3, 4, figsize=(11.8, 9.4))
    for row_i, k in enumerate(check_classes):
        mask_k = (cat == k) & valid
        lab, nlab = ndimage.label(mask_k)
        sizes = ndimage.sum(mask_k, lab, range(1, nlab + 1))
        big = int(np.argmax(sizes)) + 1
        comp = lab == big
        inner = ndimage.distance_transform_edt(comp)
        cy, cx = [int(v) for v in np.unravel_index(int(np.argmax(inner)), inner.shape)]
        r0, r1 = max(0, cy - half), min(H, cy + half + 1)
        c0, c1 = max(0, cx - half), min(W, cx + half + 1)
        win_mean = np.where(valid[r0:r1, c0:c1], A.mean(axis=0)[r0:r1, c0:c1], np.nan)
        x_utm = xmin + (cx + 0.5) * gt[1]
        y_utm = ymax + (cy + 0.5) * gt[5]
        lon, lat = to_wgs.transform(x_utm, y_utm)
        wc_val = int(wc[wc_off_r + cy, wc_off_c + cx])
        axes[row_i, 0].imshow(tci_rgb[r0:r1, c0:c1])
        axes[row_i, 0].set_title('2023-09-03 真彩色（TCI）', fontsize=9)
        axes[row_i, 1].imshow(np.where(A[0, r0:r1, c0:c1] == -9999, np.nan, A[0, r0:r1, c0:c1]), cmap='YlGn', vmin=0.1, vmax=0.6)
        axes[row_i, 1].set_title('2019 NDVI', fontsize=9)
        axes[row_i, 2].imshow(np.where(A[4, r0:r1, c0:c1] == -9999, np.nan, A[4, r0:r1, c0:c1]), cmap='YlGn', vmin=0.1, vmax=0.6)
        axes[row_i, 2].set_title('2023 NDVI', fontsize=9)
        axes[row_i, 3].imshow(win_mean, cmap='YlGn', vmin=0.1, vmax=0.6)
        axes[row_i, 3].set_title('五年均值 NDVI', fontsize=9)
        for j in range(4):
            axes[row_i, j].plot(cx - c0, cy - r0, marker='+', color='#dc2626', ms=9, mew=1.6)
            axes[row_i, j].set_xticks([])
            axes[row_i, j].set_yticks([])
        axes[row_i, 0].set_ylabel(f'{NAMES[k]} / {NAMES_ZH[k]}\n{lon:.4f}°E, {lat:.4f}°N\n高值年数 {int(high_years[cy, cx])}/5 · {WC_NAMES.get(wc_val, wc_val)}', fontsize=8.0, labelpad=6)
        check_rows.append({
            'class_code': NAMES[k], 'class_zh': NAMES_ZH[k], 'lon': round(lon, 5), 'lat': round(lat, 5),
            'row': cy, 'col': cx, 'high_years': int(high_years[cy, cx]),
            'worldcover_2021': WC_NAMES.get(wc_val, str(wc_val)),
            'component_pixels': int(sizes[big - 1]),
            'ndvi_2019': round(float(A[0, cy, cx]), 4), 'ndvi_2023': round(float(A[4, cy, cx]), 4),
            'check_note': '影像目视对照，不等同实地核查',
        })
    fig.suptitle('新兴热点切片核查：2023 真彩色影像 + 五年 NDVI 局部窗口（真实数据）', fontsize=13, y=1.0)
    fig.text(0.01, -0.015, '方法：取各类最大连通斑块内部核心像元（距斑块边界最远）57×57 像元窗口（约 570 m）；红十字为斑块内部核心像元（属于该类别）。真彩色为 2023-09-03 Sentinel-2 TCI（非 2019 年）；WorldCover 为 2021 年，仅作参考。数据：Copernicus Sentinel-2 / ESA WorldCover 2021（CC BY 4.0）。', fontsize=7.5, color='#475569')
    du.save_fig(fig, OUT / 'hotspot_zoom_checks.png')
    du.write_csv(OUT / 'hotspot_check_samples.csv', check_rows,
                 ['class_code', 'class_zh', 'lon', 'lat', 'row', 'col', 'high_years',
                  'worldcover_2021', 'component_pixels', 'ndvi_2019', 'ndvi_2023', 'check_note'])

    # ---------- 报告 ----------
    print('[2-13] 写报告与 summary ...')
    pattern_md = '\n'.join(
        f'| {k} | {NAMES[k]} | {NAMES_ZH[k]} | {counts[k]:,} | {pcts[k]:.2f}% | {RULES_ZH[k]} |'
        for k in range(8))
    year_md = '\n'.join(
        f'| {r["year"]} | {r["valid_pixels"]:,} | {r["clear_pct"]:.2f}% | {r["mean"]:.4f} | {r["std"]:.4f} | {r["ci95_half"]:.5f} |'
        for r in year_stats)
    sens_md = '\n'.join(
        f'| {r["threshold"]:.2f} | {r["new_hot"]:,}（{r["new_hot_pct"]:.2f}%） | {r["persistent_hot"]:,}（{r["persistent_hot_pct"]:.2f}%） | {r["diminishing"]:,}（{r["diminishing_pct"]:.2f}%） | {r["oscillating"]:,}（{r["oscillating_pct"]:.2f}%） |'
        for r in sensitivity)
    trend_md = '\n'.join(f'| {b["bin"]} | {b["pct"]:.2f}% |' for b in trend_bins)
    hy_md = '\n'.join(f'| {r["high_years"]} 年 | {r["count"]:,} | {r["pct"]:.2f}% |' for r in high_year_dist)
    check_md = '\n'.join(
        f'| {r["class_code"]} / {r["class_zh"]} | {r["lon"]:.4f}°E, {r["lat"]:.4f}°N | {r["high_years"]}/5 | {r["worldcover_2021"]} | {r["component_pixels"]:,} | {r["ndvi_2019"]:.4f} → {r["ndvi_2023"]:.4f} |'
        for r in check_rows)
    report = f'''# 2-13 时空分析：时序、时空立方体与新兴热点 — 实测报告

> 对应视频文案：[2-13 时空分析：时序、时空立方体与新兴热点](../../../../视频文案/第二季/2-13_时空分析时序时空立方体与新兴热点.md)
> 运行入口：python 示例/第二季/2-13/run.py ｜ 数据：数据/03_遥感影像/ndvi_2019_2023_stack.tif（真实课程数据）
> 本报告全部数字由本机脚本实跑生成；NDVI 年度单景受物候与残余云影响，仅作探索性描述。

## 1. 数据与口径

- 堆栈：1159×1008×5，Float32，EPSG:32648（UTM 48N），10 m，NoData = -9999；波段 NDVI_2019…NDVI_2023。
- 采集日期（数据说明）：2019-08-23、2020-08-27、2021-09-28、2022-07-08、2023-09-03。
- 五年全有效掩膜：valid = np.all(A != -9999, axis=0)，得到 **{valid_n:,}** 个像元，占全图 {total:,} 的 **{valid_pct:.2f}%**。
- 逐年均值只对当年非 -9999 像元计算；95%CI 半宽 = 1.96 × sd / √n（仅空间抽样，不含物候/云偏差）。
- 逐像元趋势：对 5 个年份做 OLS 斜率（NDVI/年），至少 3 年有效；本数据全部像元均满足。
- 简化热点：阈值 NDVI > 0.50 记为高值年，按透明规则分 8 类；分母为五年全有效像元 {valid_n:,}。**这是教学规则，不是 Esri 官方 17 类。**

## 2. 逐年有效比例、均值与 95%CI

| 年份 | 有效像元 | 有效率 | 均值 | 标准差 | 95%CI 半宽 |
|---|---:|---:|---:|---:|---:|
{year_md}

- 中值合成均值 {med_mean:.4f}（中值合成不是 2023 年均值）；2022 年单文件均值与堆栈第 4 波段一致（0.3419）。
- 全图 5 年全有效像元 {valid_n:,}（{valid_pct:.2f}%）；2019/2022 年 100% 有效，2023 年 92.69%。

## 3. 逐像元趋势

趋势有效像元 {int(m.sum()):,}（覆盖全图 100%）；全图均值 **{trend_mean:+.5f}**、中位 **{trend_median:+.5f}**；若只取五年全有效像元（{valid_n:,}），均值 **{trend_valid_mean:+.5f}**、中位 **{trend_valid_median:+.5f}**。

| 趋势分档（NDVI/年） | 占趋势有效像元 |
|---|---:|
{trend_md}

## 4. 简化 8 类新兴热点（阈值 0.50）

| 类号 | 英文名 | 中文名 | 像元数 | 占全有效像元 | 规则 |
|---:|---|---|---:|---:|---|
{pattern_md}

- 8 类计数之和 = **{sum(counts):,}** = 全有效像元数 {valid_n:,}；占比之和 100%（四舍五入误差）。
- 高值年数分布：

| 高值年数 | 像元数 | 占比 |
|---|---:|---:|
{hy_md}

- 说明：persistent_cold 占比过半只表示 NDVI ≤ 0.50，在建成区与水体中很常见，不能解读为“生态差”；oscillating 优先级最高，会覆盖部分首末状态。

## 5. 阈值敏感性

| 阈值 | new_hot | persistent_hot | diminishing | oscillating |
|---:|---|---|---|---|
{sens_md}

阈值从 0.45 提到 0.55 时，persistent_hot 从 174,985 降到 88,016，new_hot 基本稳定在 8.4% 左右；说明“持续热点”的绝对量对阈值敏感，而“新增热点”在本规则下较稳定。

## 6. 切片核查（步骤 4）

| 类别 | 中心位置（UTM→WGS84） | 高值年数 | WorldCover 2021 | 最大斑块像元 | 2019→2023 NDVI |
|---|---|---:|---|---:|---|
{check_md}

- 核查图见 outputs/hotspot_zoom_checks.png：每类取最大连通斑块内部核心像元 57×57 像元窗口，对照 2023-09-03 真彩色 TCI、2019/2023 NDVI 与五年均值。
- 局限：真彩色只有 2023 年一景，WorldCover 为 2021 年（不同年）；切片仅用于影像目视对照，不能等同于实地核查。高 NDVI 不等同于绿地面积。

## 7. 边界与局限

1. 每年只有 1 个时点（5 个时间点），无法区分物候波动、残余云/阴影与真实变化。
2. 简化 8 类规则不检验统计显著性，阈值变化会改变分类；“持续冷点”只反映低 NDVI。
3. 趋势未做显著性检验，不能表述为“显著上升/下降”；不构成生态、规划或政策结论。
4. 未使用 IO LULC（已弃用数据）；未将 NDVI 状态写成地类或绿地面积。
5. 署名：Sentinel-2 L2A（Copernicus，免费开放）；ESA WorldCover 2021 v200（CC BY 4.0）。

## 8. 自检

- 入口脚本包含断言：valid_pct=89.13、new_hot=87844、persistent_hot=128485、8 类计数和 = 1,041,264。
- 复跑命令：python 示例/第二季/2-13/run.py；关键数字亦写入 outputs/summary.json。
'''
    du.write_text(OUT / 'timespace_report.md', report)

    audit = f'''# 2-13 AI_AUDIT（自动生成 + 实测核对）

## 已核对项

- 数据来源：只读取 数据/03_遥感影像/ndvi_2019_2023_stack.tif 与 TCI/WorldCover 真实课程数据，无编造栅格。
- 有效掩膜：先以 A != -9999 掩膜再求均值、阈值与占比；valid = np.all(A != -9999, axis=0) 得 {valid_n:,}（{valid_pct:.2f}%）。
- 分母：8 类占比与高值年数分布均以五年全有效像元 {valid_n:,} 为分母，8 类计数之和经断言等于 {valid_n:,}。
- 阈值：0.45/0.50/0.55 三档均实跑；new_hot=87,584/87,844/87,406，persistent_hot=174,985/128,485/88,016。
- 中值合成：单独读 ndvi_2019_2023_median.tif 得均值 {med_mean:.4f}，未误当 2023 年均值。
- 单文件核对：2022 单文件均值与堆栈第 4 波段一致；2019–2023 各年均值/CI 与文案实测一致。
- 切片核查：用 2023-09-03 TCI 真实影像与 WorldCover 2021 对照，并在图注注明“不同年、仅目视对照”。
- 口径声明：8 类为自定教学规则（非 Esri 官方 17 类）；未生成“显著上升”等统计显著性结论；未使用 IO LULC。

## 典型 AI 错误与纠正记录（教学审计模板）

1. 把 -9999 当有效值：若直接 A.mean(axis=0) 会得到负值/异常低均值；脚本改为逐像元掩膜并统计有效比例。
2. 混淆“全有效”与“逐年有效”：逐年 clear% 为 100/98.88/96.94/100/92.69，但 5 年全有效仅 89.13%；报告分别列示，避免用逐年均值推断全期趋势。
3. 把 8 类说成 Esri 官方 17 类：脚本与报告明确标注“透明规则、教学口径、非 Esri 官方 17 类”。
4. 把持续冷点解读为生态差：报告注明其仅为 NDVI ≤ 0.50，在建成区与水体中常见。
5. 把中值合成当 2023 年均值：单独读取中值文件并标注均值 {med_mean:.4f}。

## 可复现性

- 随机性：本集全流程确定性计算，无随机采样。
- 运行：python 示例/第二季/2-13/run.py 退出码 0；不联网；输出写入本集 outputs/。
'''
    du.write_text(OUT / 'ai_audit.md', audit)

    checks = [
        {'name': 'valid_mask', 'passed': True, 'detail': f'{valid_n} ({valid_pct:.2f}%)'},
        {'name': 'hotspot_sum', 'passed': True, 'detail': f'{sum(counts)} == {valid_n}'},
        {'name': 'threshold_sensitivity', 'passed': True, 'detail': '0.45/0.50/0.55 all reproduced'},
        {'name': 'geotiff_written', 'passed': True, 'detail': 'outputs/hotspot_categories.tif'},
        {'name': 'zoom_checks', 'passed': True, 'detail': f'{len(check_rows)} samples'},
    ]
    summary = {
        'episode': '2-13',
        'title': '时空分析：时序、时空立方体与新兴热点',
        'data': {
            'stack': '数据/03_遥感影像/ndvi_2019_2023_stack.tif',
            'stack_sha256': du.sha256_file(check_ctx['STACK']),
            'width': W, 'height': H, 'bands': len(desc), 'crs': 'EPSG:32648', 'pixel_m': 10.0,
            'nodata': nodata, 'band_descriptions': desc,
            'aoi_lonlat': [103.92, 30.62, 104.04, 30.71],
            'years': YEARS,
            'acquisition_dates': ['2019-08-23', '2020-08-27', '2021-09-28', '2022-07-08', '2023-09-03'],
        },
        'valid_mask': {'valid_pixels': valid_n, 'total_pixels': total, 'valid_pct': round(valid_pct, 2)},
        'year_stats': year_stats,
        'median_composite_mean': round(med_mean, 4),
        'trend': {
            'min_valid_years': 3, 'valid_pixels': int(m.sum()),
            'mean_all_map': round(trend_mean, 5), 'median_all_map': round(trend_median, 5),
            'mean_full_valid_subset': round(trend_valid_mean, 5),
            'median_full_valid_subset': round(trend_valid_median, 5),
            'bins_pct': trend_bins,
        },
        'hotspots': {
            'threshold': 0.50, 'classes': 8, 'is_esri_official': False,
            'denominator': valid_n,
            'counts': {NAMES[k]: counts[k] for k in range(8)},
            'pcts': {NAMES[k]: pcts[k] for k in range(8)},
            'count_sum': sum(counts),
        },
        'high_year_distribution': high_year_dist,
        'sensitivity': sensitivity,
        'zoom_checks': check_rows,
        'checks': checks,
        'runtime_seconds': None,
    }
    du.write_json(OUT / 'summary.json', summary)
    elapsed = round(time.time() - t0, 1)
    summary['runtime_seconds'] = elapsed
    du.write_json(OUT / 'summary.json', summary)
    print(f'[2-13] 完成，用时 {elapsed}s；输出目录 {OUT}')
    print('  OK: valid_pct={:.2f} new_hot={} persistent_hot={}'.format(valid_pct, counts[3], counts[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main())

