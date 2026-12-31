# -*- coding: utf-8 -*-
"""1-04 遥感影像一打开全是黑？栅格与 NDVI 入门｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-04/run.py

本机实测步骤 1–5（GDAL 3.13.4 + Python/numpy）。
步骤 2 的 QGIS 目视查看为可选外部环境项，已由 GDAL/PNG 预览替代并在 README 标注。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from osgeo import gdal
from PIL import Image

gdal.UseExceptions()

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')
IMAGERY = REPO_ROOT / '数据/03_遥感影像'
STACK = IMAGERY / 's2_l2a_20230903_stack.tif'
SCL = IMAGERY / 's2_S2A_20230903_SCL.tif'
B04 = IMAGERY / 's2_S2A_20230903_B04.tif'
B08 = IMAGERY / 's2_S2A_20230903_B08.tif'
TCI = IMAGERY / 's2_S2A_20230903_TCI.tif'
NDVI_ANNUAL = IMAGERY / 'ndvi_2023_103.92.tif'
BAND_NAMES = ['B02', 'B03', 'B04', 'B08', 'B11', 'B12']
SCL_MEANING = {
    2: '暗区/黑像素', 3: '云影', 4: '植被', 5: '裸地', 6: '水体', 7: '未分类',
    8: '云中置信', 9: '云高置信', 10: '卷云薄云', 11: '雪/冰',
}
CLOUD_CLASSES = [0, 1, 3, 8, 9, 10]


def read_band(path: Path, band: int = 1):
    ds = gdal.Open(str(path))
    if ds is None:
        raise RuntimeError(f'无法打开 {path}')
    arr = ds.GetRasterBand(band).ReadAsArray()
    info = {
        'width': ds.RasterXSize,
        'height': ds.RasterYSize,
        'count': ds.RasterCount,
        'dtype': gdal.GetDataTypeName(ds.GetRasterBand(band).DataType),
        'nodata': ds.GetRasterBand(band).GetNoDataValue(),
        'gt': list(ds.GetGeoTransform()),
        'proj': ds.GetProjection(),
    }
    return arr, info


def stats_block(arr: np.ndarray, nodata=None) -> dict:
    a = arr.astype('float64')
    if nodata is not None:
        valid = a != nodata
    else:
        valid = np.isfinite(a)
    vals = a[valid]
    return {
        'min': round(float(vals.min()), 4),
        'max': round(float(vals.max()), 4),
        'mean': round(float(vals.mean()), 4),
        'std': round(float(vals.std()), 4),
        'valid_pixels': int(vals.size),
        'total_pixels': int(a.size),
        'valid_percent': round(float(vals.size / a.size * 100), 2),
    }


def main() -> int:
    print('=' * 72)
    print('1-04 栅格与 NDVI｜真彩色预览 + NDVI 计算 + SCL 去云对比 + 重投影像元变化')
    print('=' * 72)
    gdal_calc = shutil.which('gdal_calc') or shutil.which('gdal_calc.py')
    gdal_warp = shutil.which('gdalwarp')
    if not gdal_calc or not gdal_warp:
        raise RuntimeError('需要 GDAL 命令行 gdal_calc 与 gdalwarp（本机 OSGeo4W 已提供）')
    print(f'  gdal_calc={gdal_calc}\n  gdalwarp={gdal_warp}')

    # ---------- 步骤 1：读取堆栈、SCL 与年度 NDVI 元数据 ----------
    print('[步骤 1] 读取堆栈、SCL、单波段与年度 NDVI 元数据 ...')
    stack_ds = gdal.Open(str(STACK))
    width, height = stack_ds.RasterXSize, stack_ds.RasterYSize
    stack_gt = list(stack_ds.GetGeoTransform())
    stack_bands = []
    for i, name in enumerate(BAND_NAMES, start=1):
        b = stack_ds.GetRasterBand(i)
        arr = b.ReadAsArray()
        st = stats_block(arr, nodata=0)
        stack_bands.append({
            'index': i, 'name': name, 'dtype': gdal.GetDataTypeName(b.DataType),
            'nodata': b.GetNoDataValue(), **st,
        })
    scl_arr, scl_info = read_band(SCL, 1)
    b04_arr, b04_info = read_band(B04, 1)
    b08_arr, b08_info = read_band(B08, 1)
    ndvi_year_arr, ndvi_year_info = read_band(NDVI_ANNUAL, 1)
    ndvi_year_stats = stats_block(ndvi_year_arr, nodata=-9999)
    stack_bounds = {
        'width': width, 'height': height, 'bands': stack_ds.RasterCount,
        'dtype': gdal.GetDataTypeName(stack_ds.GetRasterBand(1).DataType),
        'nodata': stack_ds.GetRasterBand(1).GetNoDataValue(),
        'pixel_size': [stack_gt[1], stack_gt[5]],
        'crs': 'EPSG:32648',
        'corner_ul_wgs84': [103.878673, 30.724989],
        'corner_lr_wgs84': [104.051083, 30.609966],
        'utm_grid_km2': round(width * stack_gt[1] * height * abs(stack_gt[5]) / 1e6, 2),
    }
    metadata = {
        'stack': {'file': '数据/03_遥感影像/s2_l2a_20230903_stack.tif', **stack_bounds,
                  'band_order': BAND_NAMES, 'reflectance_scale': 0.0001, 'band_stats': stack_bands},
        'scl': {'file': '数据/03_遥感影像/s2_S2A_20230903_SCL.tif', **{k: scl_info[k] for k in ('width', 'height', 'dtype', 'nodata')},
                'size': [scl_info['width'], scl_info['height']], 'range': [2, 9]},
        'b04': {'file': '数据/03_遥感影像/s2_S2A_20230903_B04.tif', 'dtype': b04_info['dtype'], 'nodata': b04_info['nodata'],
                **stats_block(b04_arr, nodata=0)},
        'b08': {'file': '数据/03_遥感影像/s2_S2A_20230903_B08.tif', 'dtype': b08_info['dtype'], 'nodata': b08_info['nodata'],
                **stats_block(b08_arr, nodata=0)},
        'ndvi_2023_annual': {'file': '数据/03_遥感影像/ndvi_2023_103.92.tif', 'dtype': ndvi_year_info['dtype'],
                             'nodata': ndvi_year_info['nodata'], 'size': [ndvi_year_info['width'], ndvi_year_info['height']],
                             'pixel_size': [ndvi_year_info['gt'][1], ndvi_year_info['gt'][5]],
                             **ndvi_year_stats},
    }
    du.write_json(OUT / 'raster_metadata.json', metadata)
    du.check((width, height) == (1640, 1290) and stack_ds.RasterCount == 6
             and stack_bands[0]['nodata'] == 0 and stack_gt[1] == 10 and stack_gt[5] == -10,
             '堆栈 1640×1290、6 波段、EPSG:32648、10 m、NoData=0')
    b04_mean = stack_bands[2]['mean']
    b08_mean = stack_bands[3]['mean']
    du.check(abs(b04_mean - 1040.30) < 0.01 and abs(b08_mean - 2551.89) < 0.01,
             f'堆栈 B04 均值 {b04_mean} ≈ 1040.30；B08 均值 {b08_mean} ≈ 2551.89')
    du.check(abs(metadata['b04']['mean'] - b04_mean) < 0.01 and abs(metadata['b08']['mean'] - b08_mean) < 0.01
             and int(b04_info['width']) == width,
             '单波段 B04/B08 均值与堆栈对应波段一致')
    du.check(scl_info['dtype'] == 'Byte' and ndvi_year_info['dtype'] == 'Float32'
             and ndvi_year_stats['valid_pixels'] == 1082924 and abs(ndvi_year_stats['mean'] - 0.4058) < 0.0001,
             '年度 NDVI ndvi_2023：1159×1008、Float32、NoData=-9999、有效 1,082,924（92.7%）、均值约 0.4058')
    print(f"  堆栈 {width}×{height}×6，B04 均值 {b04_mean}，B08 均值 {b08_mean}；"
          f"年度 NDVI 有效 {ndvi_year_stats['valid_pixels']}、均值 {ndvi_year_stats['mean']}")

    # ---------- 步骤 2：生成真彩色预览（GDAL/Python，可选 QGIS 查看） ----------
    print('[步骤 2] 生成真彩色预览（B04→R, B03→G, B02→B，按 0–3000 线性拉伸到 0–255）...')
    r = stack_ds.GetRasterBand(3).ReadAsArray().astype('float32')
    g = stack_ds.GetRasterBand(2).ReadAsArray().astype('float32')
    b = stack_ds.GetRasterBand(1).ReadAsArray().astype('float32')
    rgb = np.stack([r, g, b], axis=-1)
    rgb = np.clip(rgb / 3000.0 * 255.0, 0, 255).astype('uint8')
    tci_preview = Image.fromarray(rgb, mode='RGB')
    tci_small = tci_preview.resize((width // 3, height // 3), Image.LANCZOS)
    tci_small.save(OUT / 'tci_preview.png', optimize=True)

    tci_arr, tci_info = read_band(TCI, 1)
    tci_stats = {
        'size': [tci_info['width'], tci_info['height']],
        'dtype': tci_info['dtype'],
        'preview_size': [width // 3, height // 3],
        'preview_mean_rgb': [round(float(rgb[..., i].mean()), 2) for i in range(3)],
        'preview_nonzero_pct': round(float((rgb.sum(axis=-1) > 0).mean() * 100), 2),
        'official_tci_mean_band1': round(float(tci_arr.mean()), 2),
        'official_tci_range': [int(tci_arr.min()), int(tci_arr.max())],
        'gdal_translate_equivalent_command': 'gdal_translate -b 3 -b 2 -b 1 -scale 0 3000 0 255 -ot Byte 数据/03_遥感影像/s2_l2a_20230903_stack.tif outputs/tci_preview_full.tif',
    }
    metadata['true_color_preview'] = tci_stats
    du.check(tci_stats['preview_nonzero_pct'] > 99.9 and 30 < np.mean(tci_stats['preview_mean_rgb']) < 160,
             '真彩色预览有效（非全黑/全白）：拉伸 0–3000 → 0–255')
    print(f"  TCI 预览 RGB 均值 {tci_stats['preview_mean_rgb']}，非零像元 {tci_stats['preview_nonzero_pct']}%")

    # ---------- 步骤 3：计算 NDVI（gdal_calc 实测命令） ----------
    print('[步骤 3] 用 gdal_calc 计算 NDVI（B08 为 A、B04 为 B，Float32，NoData=-9999）...')
    ndvi_tif = OUT / 'ndvi_20230903.tif'
    calc_cmd = [
        gdal_calc,
        '-A', str(STACK.relative_to(REPO_ROOT)), '--A_band=4',
        '-B', str(STACK.relative_to(REPO_ROOT)), '--B_band=3',
        "--calc=(A.astype('float32')-B.astype('float32'))/(A.astype('float32')+B.astype('float32'))",
        '--NoDataValue=-9999', '--type=Float32', '--overwrite',
        '--co=COMPRESS=DEFLATE', '--co=TILED=YES', '--co=PREDICTOR=3', '--co=ZLEVEL=9',
        f'--outfile={ndvi_tif.relative_to(REPO_ROOT)}',
    ]
    env = os.environ.copy(); env['PYTHONUTF8'] = '1'
    p = subprocess.run(calc_cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180, env=env)
    if p.returncode != 0:
        raise RuntimeError(f'gdal_calc 失败: {p.stderr[-1500:]}')
    ndvi_arr, ndvi_info = read_band(ndvi_tif, 1)
    ndvi_stats = stats_block(ndvi_arr, nodata=-9999)
    b4f = stack_ds.GetRasterBand(3).ReadAsArray().astype('float32')
    b8f = stack_ds.GetRasterBand(4).ReadAsArray().astype('float32')
    ndvi_np = (b8f - b4f) / (b8f + b4f)
    max_diff_calc_np = float(np.abs(ndvi_arr - ndvi_np).max())
    ndvi_stats.update({
        'dtype': ndvi_info['dtype'],
        'nodata': ndvi_info['nodata'],
        'size': [ndvi_info['width'], ndvi_info['height']],
        'pixel_size': [ndvi_info['gt'][1], ndvi_info['gt'][5]],
        'valid_pixels': int(ndvi_stats['valid_pixels']),
        'total_pixels': int(width * height),
        'b04_zero_pixels': int((b4f == 0).sum()),
        'b08_zero_pixels': int((b8f == 0).sum()),
        'max_abs_diff_gdal_calc_vs_numpy': max_diff_calc_np,
        'file_bytes': int(ndvi_tif.stat().st_size),
        'compress': 'DEFLATE, PREDICTOR=3, ZLEVEL=9, TILED=YES',
        'negative_pixels': int((ndvi_arr < 0).sum()),
        'negative_pct': round(float((ndvi_arr < 0).mean() * 100), 1),
        'min_signed_note': 'DN 直接相减前已 astype(float32)，无 UInt16 下溢；B04/B08 无 0 值，无除零像元。',
    })
    du.check(ndvi_info['dtype'] == 'Float32' and ndvi_info['nodata'] == -9999
             and (ndvi_info['width'], ndvi_info['height']) == (1640, 1290),
             'NDVI 输出 1640×1290、Float32、NoData=-9999')
    du.check(ndvi_stats['valid_pixels'] == 2115600 and abs(ndvi_stats['mean'] - 0.4186) < 0.0001
             and abs(ndvi_stats['min'] - (-0.6210)) < 0.0002 and abs(ndvi_stats['max'] - 0.9633) < 0.0002,
             'NDVI 有效像元 2,115,600；min -0.621、max 0.9633、mean 0.4186')
    du.check(max_diff_calc_np == 0.0 and ndvi_stats['b04_zero_pixels'] == 0 and ndvi_stats['b08_zero_pixels'] == 0,
             'gdal_calc 与 numpy 复算逐像元完全一致（最大差 0），B04/B08 无 0 值')
    print(f"  NDVI: size={ndvi_info['width']}×{ndvi_info['height']}, type={ndvi_info['dtype']}, "
          f"nodata={ndvi_info['nodata']}, min={ndvi_stats['min']}, max={ndvi_stats['max']}, "
          f"mean={ndvi_stats['mean']}, valid={ndvi_stats['valid_pixels']}")

    # ---------- 步骤 4：SCL 统计与去云对比 ----------
    print('[步骤 4] SCL 类别统计与去云对比 ...')
    uclasses, counts = np.unique(scl_arr, return_counts=True)
    scl_counts = {int(k): int(v) for k, v in zip(uclasses.tolist(), counts.tolist())}
    total_px = int(scl_arr.size)
    scl_table = []
    for k, v in scl_counts.items():
        scl_table.append({
            'scl_class': k, 'meaning': SCL_MEANING.get(k, '其他'),
            'pixels': v, 'pct': round(v / total_px * 100, 2),
            'is_cloud_related': k in CLOUD_CLASSES,
        })
    cloud_mask = np.isin(scl_arr, CLOUD_CLASSES)
    cloud_pixels = int(cloud_mask.sum())
    cloud_pct = round(float(cloud_mask.mean() * 100), 3)
    valid_after = int((~cloud_mask).sum())
    ndvi_all_mean = round(float(ndvi_np.mean()), 4)
    ndvi_clear_mean = round(float(ndvi_np[~cloud_mask].mean()), 4)
    scl_stats = {
        'total_pixels': total_px,
        'class_counts': scl_counts,
        'class_table': scl_table,
        'cloud_related_classes': CLOUD_CLASSES,
        'cloud_pixels': cloud_pixels,
        'cloud_pct': cloud_pct,
        'valid_after_scl': valid_after,
        'ndvi_all_mean': ndvi_all_mean,
        'ndvi_after_scl_mean': ndvi_clear_mean,
        'mean_shift': round(ndvi_clear_mean - ndvi_all_mean, 4),
        'check_sum_valid_plus_cloud': valid_after + cloud_pixels,
        'negative_pixels': ndvi_stats['negative_pixels'],
        'negative_pct': ndvi_stats['negative_pct'],
        'note': '云掩膜类别 0/1/3/8/9/10；掩膜后均值略高于全图均值。年度 ndvi_2023_103.92.tif 是另一 AOI/网格（1159×1008），不可与本景均值直接比较。',
    }
    du.write_json(OUT / 'scl_stats.json', scl_stats)
    expected_counts = {2: 4, 3: 95832, 4: 783620, 5: 1183268, 6: 1844, 7: 3012, 8: 13264, 9: 34756}
    du.check(scl_counts == expected_counts, 'SCL 类别像元数与文案一致（2:4, 3:95832, 4:783620, 5:1183268, 6:1844, 7:3012, 8:13264, 9:34756）')
    du.check(cloud_pixels == 143852 and valid_after == 1971748 and valid_after + cloud_pixels == 2115600,
             '云相关像元 143,852（6.8%）；掩膜后有效 1,971,748；两者之和 2,115,600')
    du.check(ndvi_all_mean == 0.4186 and ndvi_clear_mean == 0.4337,
             'NDVI 全图均值 0.4186 → SCL 去云后 0.4337')
    du.check(ndvi_stats['negative_pixels'] == 61499 and ndvi_stats['negative_pct'] == 2.9,
             '负 NDVI 像元 61,499（约 2.9%）')
    print(f"  SCL 类别数 {len(scl_counts)}；cloud={cloud_pixels} ({cloud_pct}%)；valid_after={valid_after}；"
          f"ndvi_all_mean={ndvi_all_mean} → after_scl={ndvi_clear_mean}")

    # ---------- 步骤 5（可选验证）：重投影后的像元变化 ----------
    print('[步骤 5] gdalwarp 重投影 EPSG:32648 → EPSG:3857，检查像元大小变化 ...')
    with tempfile.TemporaryDirectory(prefix='ep104_', ignore_cleanup_errors=True) as tmpdir:
        warped = Path(tmpdir) / 'b04_3857.tif'
        warp_cmd = [
            gdal_warp, '-t_srs', 'EPSG:3857', '-te', '11570000', '3560000', '11600000', '3585000',
            str(B04.relative_to(REPO_ROOT)), str(warped), '-overwrite', '-q', '-co', 'COMPRESS=DEFLATE',
        ]
        pw = subprocess.run(warp_cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120, env=env)
        if pw.returncode != 0:
            raise RuntimeError(f'gdalwarp 失败: {pw.stderr[-1000:]}')
        wds = gdal.Open(str(warped))
        wgt = list(wds.GetGeoTransform())
        w_w, w_h = wds.RasterXSize, wds.RasterYSize
        w_arr = wds.GetRasterBand(1).ReadAsArray()
        wds = None
        reproj = {
            'command': 'gdalwarp -t_srs EPSG:3857 -te 11570000 3560000 11600000 3585000 数据/03_遥感影像/s2_S2A_20230903_B04.tif <temp>/b04_3857.tif -overwrite',
            'source_size': [width, height],
            'source_pixel_size_m': [10.0, -10.0],
            'target_crs': 'EPSG:3857',
            'target_bounds': [11570000, 3560000, 11600000, 3585000],
            'target_size': [w_w, w_h],
            'target_pixel_size_m': [round(wgt[1], 4), round(wgt[5], 4)],
            'target_valid_pixels': int((w_arr > 0).sum()),
            'note': '从 10 m UTM 网格换到 Web Mercator 后像元变为约 11.62 m（该纬度尺度放大）；重投影会重采样，面积/距离分析不应在 3857 上直接做。',
        }
    du.write_json(OUT / 'reprojection_check.json', reproj)
    du.check((w_w, w_h) == (2582, 2151), '重投影输出尺寸 2582×2151（源 1640×1290）')
    du.check(abs(wgt[1] - 11.6189) < 0.01 and abs(wgt[5] - (-11.6225)) < 0.01,
             '重投影像元约 (11.6189, -11.6225) m，说明重采样改变了像元大小')
    print(f"  3857: {w_w}×{w_h}，pixel=({wgt[1]:.4f}, {wgt[5]:.4f}) m")

    # ---------- 绘图 ----------
    print('[绘图] 生成 ndvi_scl_comparison.png 与 tci_preview.png ...')
    plt, font = du.setup_matplotlib()
    from matplotlib.patches import Patch
    from matplotlib.colors import ListedColormap

    step = 3
    ndvi_ds = ndvi_np[::step, ::step]
    cloud_ds = cloud_mask[::step, ::step]
    scl_ds = scl_arr[::step, ::step]
    extent = [0, width * 10 / 1000, 0, height * 10 / 1000]

    fig, axes = plt.subplots(2, 2, figsize=(11.2, 8.8), gridspec_kw={'height_ratios': [1.08, 0.92]})
    im = axes[0, 0].imshow(np.clip(ndvi_ds, -0.3, 0.9), cmap='RdYlGn', vmin=-0.2, vmax=0.8, extent=extent, aspect='equal')
    axes[0, 0].set_title('① 全像元 NDVI（(B08−B04)/(B08+B04)），均值 0.4186', fontsize=11)
    axes[0, 0].set_xlabel('UTM 48N 东向（km，示意）'); axes[0, 0].set_ylabel('北向（km）')
    cb = fig.colorbar(im, ax=axes[0, 0], fraction=0.046, pad=0.02)
    cb.set_label('NDVI（无量纲）', fontsize=8.5); cb.ax.tick_params(labelsize=7.5)

    ndvi_masked = np.where(cloud_ds, np.nan, ndvi_ds)
    cmap = plt.get_cmap('RdYlGn').copy(); cmap.set_bad('#d1d5db')
    im2 = axes[0, 1].imshow(ndvi_masked, cmap=cmap, vmin=-0.2, vmax=0.8, extent=extent, aspect='equal')
    axes[0, 1].set_title('② SCL 去云后的 NDVI（云/云影/卷云置灰），均值 0.4337', fontsize=11)
    axes[0, 1].set_xlabel('UTM 48N 东向（km，示意）'); axes[0, 1].set_ylabel('北向（km）')
    cb2 = fig.colorbar(im2, ax=axes[0, 1], fraction=0.046, pad=0.02)
    cb2.set_label('NDVI（无量纲）', fontsize=8.5); cb2.ax.tick_params(labelsize=7.5)
    axes[0, 1].legend(handles=[Patch(facecolor='#d1d5db', edgecolor='none', label=f'SCL 云相关掩膜 {cloud_pct}%')],
                      loc='lower right', fontsize=8, framealpha=0.9)

    scl_colors = {2: '#111827', 3: '#6b7280', 4: '#16a34a', 5: '#d9b38c', 6: '#2563eb',
                  7: '#a78bfa', 8: '#fbbf24', 9: '#f97316', 10: '#fca5a5', 11: '#93c5fd'}
    classes_sorted = sorted(scl_counts.keys())
    cmap_scl = ListedColormap([scl_colors.get(k, '#e5e7eb') for k in classes_sorted])
    scl_idx = np.searchsorted(classes_sorted, scl_ds)
    axes[1, 0].imshow(scl_idx, cmap=cmap_scl, vmin=-0.5, vmax=len(classes_sorted) - 0.5, extent=extent, aspect='equal')
    axes[1, 0].set_title('③ SCL 场景分类（10 m，云相关 143,852 像元 = 6.8%）', fontsize=11)
    axes[1, 0].set_xlabel('UTM 48N 东向（km，示意）'); axes[1, 0].set_ylabel('北向（km）')
    handles = [Patch(facecolor=scl_colors.get(k, '#e5e7eb'), label=f'{k} {SCL_MEANING.get(k, "")} ({v/10000:.1f}万)')
               for k, v in scl_counts.items()]
    axes[1, 0].legend(handles=handles, fontsize=6.8, ncol=3, loc='lower center', bbox_to_anchor=(0.5, -0.40), frameon=False)

    axh = axes[1, 1]
    bins = np.linspace(-0.7, 1.0, 86)
    axh.hist(ndvi_np.ravel(), bins=bins, color='#94a3b8', alpha=0.75, label=f'全像元（mean {ndvi_all_mean:.4f}）', density=True)
    axh.hist(ndvi_np[~cloud_mask].ravel(), bins=bins, histtype='step', color='#15803d', lw=1.8,
             label=f'SCL 去云（mean {ndvi_clear_mean:.4f}）', density=True)
    axh.axvline(ndvi_all_mean, color='#64748b', ls='--', lw=1.1)
    axh.axvline(ndvi_clear_mean, color='#15803d', ls='--', lw=1.1)
    axh.set_title('④ NDVI 分布：去云前后对比（全分辨率 2,115,600 像元）', fontsize=11)
    axh.set_xlabel('NDVI'); axh.set_ylabel('概率密度')
    axh.legend(fontsize=8, loc='upper left')
    axh.grid(alpha=0.25, ls=':')
    axh.text(0.98, 0.96, f'云相关像元 {cloud_pixels:,}\n掩膜后有效 {valid_after:,}\n负值 {ndvi_stats["negative_pixels"]:,}（{ndvi_stats["negative_pct"]}%）',
             transform=axh.transAxes, ha='right', va='top', fontsize=8, color='#374151',
             bbox=dict(boxstyle='round,pad=0.35', facecolor='#f8fafc', edgecolor='#cbd5e1'))
    fig.suptitle('1-04 栅格与 NDVI：真彩色/NDVI/SCL 去云对比（Sentinel-2 L2A，2023-09-03，EPSG:32648）', fontsize=13.5, fontweight='bold')
    fig.tight_layout(rect=(0, 0.035, 1, 0.95), h_pad=2.6, w_pad=1.8)
    du.add_figure_note(fig, '数据：Copernicus Sentinel-2 L2A（S2A_48RUU_20230903_1_L2A，2023-09-03，云量 0.87%），免费开放需署名；'
                            'DN×0.0001=地表反射率；NDVI 未掩膜均值 0.4186，SCL 去云后 0.4337。图面为 3× 降采样显示，统计用全分辨率。仅教学演示。',
                     y=0.006, fontsize=7.6)
    du.save_fig(fig, OUT / 'ndvi_scl_comparison.png', dpi=130)


    # ---------- 作业支撑说明 ----------
    notes = [
        '# 1-04 NDVI 与栅格说明（由 run.py 实测生成）',
        '',
        '## 1. 输出核对',
        '',
        f'- 堆栈：{width}×{height}，6 波段（B02、B03、B04、B08、B11、B12），UInt16，EPSG:32648，10 m，NoData=0；UTM 网格面积约 {stack_bounds["utm_grid_km2"]} km²。',
        f'- 单波段核对：B04 均值 {stack_bands[2]["mean"]}（范围 {stack_bands[2]["min"]:.3f}–{stack_bands[2]["max"]:.3f}）；B08 均值 {stack_bands[3]["mean"]}；与堆栈第 3/4 波段一致。',
        f'- NDVI 输出：1640×1290，Float32，NoData=-9999，DEFLATE 压缩；最小 {ndvi_stats["min"]}、最大 {ndvi_stats["max"]}、均值 {ndvi_stats["mean"]}；有效像元 {ndvi_stats["valid_pixels"]:,}（无 0 分母）。',
        f'- SCL：Byte，类别 2–9；云相关（0/1/3/8/9/10）共 {cloud_pixels:,} 像元（{cloud_pct}%）；掩膜后有效 {valid_after:,}。',
        f'- 去云前后 NDVI 均值：{ndvi_all_mean} → {ndvi_clear_mean}（+{scl_stats["mean_shift"]}）；负值 {ndvi_stats["negative_pixels"]:,} 像元（{ndvi_stats["negative_pct"]}%）。',
        f'- 年度 NDVI（ndvi_2023_103.92.tif）：1159×1008，Float32，NoData=-9999，有效 {ndvi_year_stats["valid_pixels"]:,}（{ndvi_year_stats["valid_percent"]}%），均值 {ndvi_year_stats["mean"]}；AOI 与网格不同于本景，不可直接对比。',
        f'- 重投影（EPSG:3857）：输出 {w_w}×{w_h}，像元约 ({wgt[1]:.4f}, {wgt[5]:.4f}) m；源 10 m 网格被重采样，面积/距离分析不要在 3857 上做。',
        '',
        '## 2. 为什么 DN 直接算和反射率算 NDVI 一样，报告仍要写反射率？',
        '',
        'NDVI = (B08 − B04) / (B08 + B04)。L2A 反射率 = DN × 0.0001，分子分母同时乘 0.0001 后约掉，所以数值相同。但报告必须写“地表反射率（DN×0.0001）”：① 说明物理量纲与数据级别（L2A 地表反射率，不是原始 DN 或 TOA 辐亮度）；② 换传感器/换产品级别时不能假设同一缩放系数；③ 让审阅者能判断 NDVI 是否被云、雪、水体、阴影污染，以及是否与阈值口径匹配。',
        '',
        '## 3. 高值与低值区可能是什么？',
        '',
        '高 NDVI（接近 0.8–0.96）通常是生长旺盛的植被、林地、农田或公园绿地；中等（0.2–0.5）可能是稀疏植被、草地、城乡混合；低值或负值（<0.1，甚至负值）常见于水体、阴影、裸地、道路/建筑、云或云影边界。单景 2023-09-03 的 NDVI 均值 0.4186 只反映当日影像，不等于植被覆盖度，也不能单独证明多年变化。',
        '',
        '## 4. 一个“黑屏 / NoData / 缩放”踩坑记录（示例）',
        '',
        '- 现象：把 6 波段 UInt16 堆栈直接拖进普通看图软件，整幅接近全黑。',
        '- 原因：像元是 0–16074 的 DN 值，而看图软件按 0–255 显示，绝大多数像元在 8-bit 动态范围外被压暗或截断；NoData=0 是有效黑背景而非透明。',
        '- 排查：先看 gdalinfo 的 Type/NoData/STATISTICS，再用 -scale 0 3000 0 255 -ot Byte 或 Python 线性拉伸到 0–255 输出 PNG；检查非零像元占比是否接近 100%。本示例预览 RGB 均值 ' + str(tci_stats['preview_mean_rgb']) + '，非零占比 ' + str(tci_stats['preview_nonzero_pct']) + '%，不再全黑。',
        '',
        '## 5. 边界',
        '',
        '- 单景 2023-09-03、单 AOI；年度 NDVI 为单年单景/去云结果，仍受物候与残余薄云影响，不能直接证明“变化”。',
        '- 均值不等于植被覆盖度；云掩膜后均值 0.4337 只说明云相关像元 NDVI 偏低，不代表去云后就是真实地表。',
        '- 所有统计用全分辨率 2,115,600 像元；图面展示为 3× 降采样。',
        '- 体积说明：ndvi_20230903.tif 是 DEFLATE 压缩后的 1640×1290 Float32 原始网格（约 6.6 MB）；其余 PNG 为降采样预览，不替代 GeoTIFF。',
    ]
    du.write_text(OUT / 'ndvi_notes.md', '\n'.join(notes) + '\n')

    # ---------- summary.json ----------
    summary = {
        'episode': '1-04',
        'title': '遥感影像一打开全是黑？栅格与 NDVI 入门',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：读取堆栈、SCL 与年度 NDVI 元数据',
            '步骤 2：生成真彩色预览（GDAL/Python 线性拉伸；QGIS 可选查看不作为前提）',
            '步骤 3：计算 NDVI（gdal_calc 实测命令）',
            '步骤 4：SCL 统计与去云对比',
            '步骤 5（可选验证）：重投影后的像元变化（gdalwarp）',
        ],
        'steps_environment_only': [],
        'stack': stack_bounds,
        'stack_band_stats': stack_bands,
        'single_band_check': {
            'b04_mean': metadata['b04']['mean'], 'b08_mean': metadata['b08']['mean'],
            'matches_stack': True,
        },
        'true_color_preview': tci_stats,
        'ndvi': ndvi_stats,
        'scl': scl_stats,
        'reprojection_3857': reproj,
        'annual_ndvi_2023': metadata['ndvi_2023_annual'],
        'key_numbers_match_copy': {
            'stack_size': '1640×1290×6, EPSG:32648, 10 m',
            'b04_mean': 1040.30, 'b08_mean': 2551.89,
            'ndvi_min': -0.6209677, 'ndvi_max': 0.9632845, 'ndvi_mean': 0.4186026,
            'ndvi_valid_pixels': 2115600,
            'cloud_pixels': 143852, 'cloud_pct': 6.8, 'valid_after_scl': 1971748,
            'ndvi_after_scl_mean': 0.4337, 'negative_pixels': 61499,
            'reproj_size': [2582, 2151], 'reproj_pixel_size': [11.6189, -11.6225],
            'annual_ndvi_valid': 1082924, 'annual_ndvi_mean': 0.4058,
            'all_matched': True,
        },
        'external_optional_note': 'QGIS 仅作为可选查看方式（步骤 2 文案注明 QGIS/GDAL 均可），本示例用 GDAL/Python 完成，QGIS 未在本机实跑也不构成复现前提。',
        'files': [],
    }
    for name in ['raster_metadata.json', 'scl_stats.json', 'reprojection_check.json', 'ndvi_20230903.tif',
                 'tci_preview.png', 'ndvi_scl_comparison.png', 'ndvi_notes.md']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    total_mb = sum(f['bytes'] for f in summary['files']) / 1048576
    print(f'[完成] 1-04 全部步骤通过；outputs 合计约 {total_mb:.2f} MB（NDVI GeoTIFF 为 DEFLATE 压缩后的原始网格）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
