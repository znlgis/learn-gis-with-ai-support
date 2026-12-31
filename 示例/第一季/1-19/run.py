# -*- coding: utf-8 -*-
"""1-19｜LiDAR 点云：从点云到 DEM

从仓库根运行：python 示例/第一季/1-19/run.py
复现：两版点云头信息、精简 CSV 导出与分类直方图、两版 DEM 统计与有效像元、
EPSG:3857 → EPSG:32618 重投影验证；并在本机用 PDAL 2.10 实跑 SMRF 全流程生成对照 DEM。
所有大 CSV 写入系统临时目录并在运行结束前删除，outputs/ 仅保留小体量统计与图表。
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in EP_DIR.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from osgeo import gdal  # noqa: E402
from pyproj import CRS, Transformer  # noqa: E402

gdal.UseExceptions()
OUT = du.ensure_dir(EP_DIR / 'outputs')
CONFIG_DIR = du.ensure_dir(EP_DIR / 'config')
OPS_DIR = du.ensure_dir(EP_DIR / 'ops')
DRONE = du.data_path('06_点云与无人机')
LAZ = DRONE / 'lidar_plot.laz'
LAZ_RAW = DRONE / 'lidar_plot_raw.laz'
DEM_MAIN = DRONE / 'lidar_dem.tif'
DEM_SMRF = DRONE / 'lidar_dem_smrf.tif'
DEM_CD = du.data_path('04_DEM与地形', 'dem_chengdu_30m.tif')
DEM_DJY = du.data_path('04_DEM与地形', 'dem_dujiangyan_30m.tif')
PDAL = shutil.which('pdal')
GDALWARP = shutil.which('gdalwarp')
SMRF_PARAMS = {'scalar': 1.25, 'slope': 0.15, 'threshold': 0.45, 'window': 18.0, 'cell': 1.0}
CLASS_NAMES = {1: '未分类', 2: '地面', 7: '低点/噪点', 8: '模型键点', 9: '水体', 10: '铁路', 13: '路面', 18: '建筑/高值'}


def gdal_raster(path: Path):
    ds = gdal.Open(str(path))
    b = ds.GetRasterBand(1)
    arr = b.ReadAsArray().astype('float64')
    nd = b.GetNoDataValue()
    valid = arr != nd if nd is not None else np.ones_like(arr, dtype=bool)
    vals = arr[valid]
    gt = ds.GetGeoTransform()
    info = gdal.Info(str(path), format='json')
    if isinstance(info, str):
        info = json.loads(info)
    md = info['metadata'].get('IMAGE_STRUCTURE', {})
    epsg = None
    try:
        epsg = CRS.from_wkt(ds.GetProjection()).to_epsg()
    except Exception:
        pass
    return {
        'size': [int(ds.RasterXSize), int(ds.RasterYSize)],
        'pixel_size': [abs(float(gt[1])), abs(float(gt[5]))],
        'origin': [round(float(gt[0]), 3), round(float(gt[3]), 3)],
        'dtype': str(arr.dtype),
        'nodata': None if nd is None else float(nd),
        'min': round(float(vals.min()), 3), 'max': round(float(vals.max()), 3),
        'mean': round(float(vals.mean()), 3), 'std': round(float(vals.std(ddof=1)), 3),
        'valid_pixels': int(valid.sum()), 'total_pixels': int(arr.size),
        'valid_fraction_pct': round(100.0 * float(valid.mean()), 2),
        'epsg': epsg,
        'compression': md.get('COMPRESSION'),
        'bytes': path.stat().st_size,
    }


def pdal_info(path: Path):
    proc = subprocess.run([PDAL, 'info', '--summary', str(path)], capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[:400])
    j = json.loads(proc.stdout)
    s = j['summary']; m = s['metadata']
    return {
        'file': du.rel_to_root(path),
        'bytes': path.stat().st_size,
        'pdal_version': j.get('pdal_version'),
        'reader': j.get('reader'),
        'count': int(m.get('count')),
        'bounds': {k: round(float(v), 2) for k, v in s['bounds'].items()},
        'dataformat_id': m.get('dataformat_id'),
        'compressed': bool(m.get('compressed')),
        'major_version': m.get('major_version'), 'minor_version': m.get('minor_version'),
        'crs': 'EPSG:3857' if 'Pseudo-Mercator' in (m.get('comp_spatialreference') or '') else (m.get('comp_spatialreference') or '')[:100],
        'dimensions': [d.strip() for d in (s.get('dimensions') or '').split(',')],
    }


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-19 LiDAR 点云 ==')
    du.check(PDAL is not None, 'PDAL CLI 可用')
    tmpdir = Path(tempfile.mkdtemp(prefix='gis_119_'))
    du.check(str(tmpdir).isascii(), f'临时目录为 ASCII 路径（PDAL 写入需要）：{tmpdir.name}')
    try:
        # ---------- 步骤 1：两版点云头信息 ----------
        h_main = pdal_info(LAZ)
        h_raw = pdal_info(LAZ_RAW)
        h_main['role'] = '原始分类保留（LAS 1.4，点格式 7，含 RGB）'
        h_raw['role'] = 'Classification 全置 0 的练习副本'
        du.check(h_main['count'] == 782682 and h_raw['count'] == 782682, f"两版点数 = {h_main['count']} / {h_raw['count']}")
        du.check(h_main['bounds'] == h_raw['bounds'], f"两版 bounds 完全一致：{h_main['bounds']}")
        du.check(h_main['dataformat_id'] == 7 and h_main['crs'] == 'EPSG:3857' and h_main['compressed'] is True,
                 f"主点云 dataformat_id={h_main['dataformat_id']}，CRS={h_main['crs']}，压缩={h_main['compressed']}")
        hdr = {
            'pdal_version': h_main['pdal_version'],
            'lidar_plot': h_main,
            'lidar_plot_raw': h_raw,
            'same_count_and_bounds': h_main['count'] == h_raw['count'] and h_main['bounds'] == h_raw['bounds'],
            'note': 'USGS 3DEP MD_PotomacP2_TB_2021，美国马里兰 Poolesville 附近（约 39.61°N、-77.93°W），不是成都',
        }
        du.write_json(OUT / 'lidar_header_summary.json', hdr)
        print('步骤1 头信息:', {'count': h_main['count'], 'bounds': h_main['bounds'], 'dataformat_id': h_main['dataformat_id'],
                               'crs': h_main['crs'], 'raw_fmt': h_raw['dataformat_id']})

        # ---------- 步骤 2：精简 CSV 导出与分类直方图 ----------
        cs_main = tmpdir / 'plot_small.csv'
        cs_raw = tmpdir / 'raw_small.csv'
        p1 = subprocess.run([PDAL, 'translate', str(LAZ), str(cs_main),
                             '--writers.text.order=X,Y,Z,Classification,ReturnNumber',
                             '--writers.text.keep_unspecified=false', '--writers.text.format=csv'],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        p2 = subprocess.run([PDAL, 'translate', str(LAZ_RAW), str(cs_raw),
                             '--writers.text.order=X,Y,Z,Classification',
                             '--writers.text.keep_unspecified=false', '--writers.text.format=csv'],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        du.check(p1.returncode == 0 and p2.returncode == 0, 'pdal translate 精简 CSV 导出成功（仅保留所需维度）')
        d = pd.read_csv(cs_main)
        r = pd.read_csv(cs_raw)
        csv_sizes = {'plot_small_csv_mb': round(cs_main.stat().st_size / 1048576, 2),
                     'raw_small_csv_mb': round(cs_raw.stat().st_size / 1048576, 2),
                     'note': '精简维度 CSV（非 PDAL 默认全维度 122 MB/104 MB）；写入系统临时目录，运行结束删除，不作为交付物'}
        du.check(d.shape[0] == 782682, f"主点云 CSV 行数 = {d.shape[0]:,}")
        vc = d['Classification'].astype(int).value_counts().sort_index()
        classes = {int(k): int(v) for k, v in vc.items()}
        expected_classes = {1: 427369, 2: 147800, 7: 46130, 8: 1248, 9: 156925, 10: 647, 13: 2250, 18: 313}
        du.check(classes == expected_classes and sum(classes.values()) == 782682,
                 f"分类直方图一致：{classes}")
        z_stats = {'min': round(float(d['Z'].min()), 2), 'max': round(float(d['Z'].max()), 2),
                   'mean': round(float(d['Z'].mean()), 2), 'rows': int(len(d))}
        du.check(z_stats['min'] == 104.16 and z_stats['max'] == 294.72 and z_stats['mean'] == 115.94,
                 f"Z 统计 = {z_stats}")
        class_stats = d.groupby('Classification').agg(n=('Z', 'size'), zmin=('Z', 'min'), zmax=('Z', 'max'),
                                                      zmean=('Z', 'mean')).reset_index()
        class_rows = []
        for _, cr in class_stats.iterrows():
            c = int(cr['Classification'])
            class_rows.append({'classification': c, 'class_name': CLASS_NAMES.get(c, '其他'),
                               'count': int(cr['n']), 'share_pct': round(100.0 * int(cr['n']) / 782682, 2),
                               'zmin': round(float(cr['zmin']), 2), 'zmax': round(float(cr['zmax']), 2),
                               'zmean': round(float(cr['zmean']), 2)})
        du.write_csv(OUT / 'classification_stats.csv', class_rows)
        raw_vc = r['Classification'].astype(int).value_counts().to_dict()
        raw_check = {'rows': int(len(r)), 'classes': {int(k): int(v) for k, v in raw_vc.items()},
                     'all_zero': set(raw_vc.keys()) == {0} and int(raw_vc.get(0, 0)) == 782682}
        du.check(raw_check['rows'] == 782682 and raw_check['all_zero'], f"raw CSV：{raw_check['rows']} 行，Classification 全为 0")
        print('步骤2 分类:', classes, '| Z:', z_stats)
        print('步骤2 各类统计:', {x['classification']: (x['count'], x['zmean']) for x in class_rows})

        # ---------- 步骤 3：两版 DEM 统计 ----------
        s_main = gdal_raster(DEM_MAIN)
        s_smrf = gdal_raster(DEM_SMRF)
        du.check(s_main['size'] == [191, 196] and s_main['dtype'] == 'float64' and s_main['nodata'] == -9999.0,
                 f"lidar_dem：{s_main['size']} / {s_main['dtype']} / NoData {s_main['nodata']}")
        du.check(abs(s_main['mean'] - 114.036) < 0.001 and abs(s_main['std'] - 2.489) < 0.001
                 and s_main['valid_pixels'] == 20053 and s_main['total_pixels'] == 37436 and s_main['valid_fraction_pct'] == 53.57,
                 f"lidar_dem 统计：mean={s_main['mean']} std={s_main['std']} valid={s_main['valid_pixels']}/{s_main['total_pixels']} ({s_main['valid_fraction_pct']}%)")
        du.check(s_smrf['size'] == [190, 196] and abs(s_smrf['mean'] - 112.722) < 0.001
                 and s_smrf['valid_pixels'] == 25280 and s_smrf['total_pixels'] == 37240 and s_smrf['valid_fraction_pct'] == 67.88,
                 f"lidar_dem_smrf 统计：mean={s_smrf['mean']} valid={s_smrf['valid_pixels']}/{s_smrf['total_pixels']} ({s_smrf['valid_fraction_pct']}%)")
        dems = {
            'lidar_dem': {**s_main, 'role': '原始 class 2 地面点（147,800 点）生成的 DEM（主 DEM）'},
            'lidar_dem_smrf': {**s_smrf, 'role': 'SMRF 重分类地面点（README 记录 290,073 点）生成的对照 DEM'},
            'grid_size_diff': [s_smrf['size'][0] - s_main['size'][0], s_smrf['size'][1] - s_main['size'][1]],
            'caveat': '两版均值不可直接断言“谁更准”；两版网格差 1 列；SMRF 可能把水体/低矮地物误判为地面，主 DEM 用 lidar_dem.tif',
        }
        du.write_json(OUT / 'dem_stats.json', dems)
        print('步骤3 DEM 主:', {k: s_main[k] for k in ['size', 'min', 'max', 'mean', 'std', 'valid_pixels', 'total_pixels', 'valid_fraction_pct']})
        print('步骤3 DEM SMRF:', {k: s_smrf[k] for k in ['size', 'min', 'max', 'mean', 'std', 'valid_pixels', 'total_pixels', 'valid_fraction_pct']})

        # ---------- 步骤 4：重投影验证 3857 陷阱 ----------
        warped_path = OUT / 'lidar_dem_32618.tif'
        if warped_path.exists():
            warped_path.unlink()
        wp = subprocess.run([GDALWARP, '-t_srs', 'EPSG:32618', '-tr', '2', '2',
                             '-co', 'COMPRESS=DEFLATE', '-co', 'TILED=YES', str(DEM_MAIN), str(warped_path)],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        du.check(wp.returncode == 0 and warped_path.exists(), f'gdalwarp 到 EPSG:32618 成功（{wp.stderr[:120]}）')
        s_warp = gdal_raster(warped_path)
        du.check(s_warp['size'] == [152, 156] and s_warp['epsg'] == 32618 and s_warp['pixel_size'] == [2.0, 2.0],
                 f"重投影 DEM：{s_warp['size']}，2 m，EPSG:{s_warp['epsg']}")
        du.check(s_warp['valid_pixels'] == 11895 and s_warp['total_pixels'] == 23712 and s_warp['valid_fraction_pct'] == 50.16
                 and abs(s_warp['mean'] - 114.03) < 0.01,
                 f"重投影统计：valid={s_warp['valid_pixels']}/{s_warp['total_pixels']} ({s_warp['valid_fraction_pct']}%)，mean={s_warp['mean']}")
        # 3857 比例因子：在样区中心纬度处计算
        cx = (s_main['origin'][0] + 191 * 2 / 2); cy = (s_main['origin'][1] - 196 * 2 / 2)
        to_ll = Transformer.from_crs('EPSG:3857', 'EPSG:4326', always_xy=True)
        to_utm = Transformer.from_crs('EPSG:4326', 'EPSG:32618', always_xy=True)
        lon_c, lat_c = to_ll.transform(cx, cy)
        k = 1.0 / math.cos(math.radians(lat_c))
        e1, n1 = to_utm.transform(lon_c, lat_c)
        lon2, lat2 = to_ll.transform(cx + 100, cy)
        e2, n2 = to_utm.transform(lon2, lat2)
        true_100 = math.hypot(e2 - e1, n2 - n1)
        # 两点间真实距离：3857 100 m vs UTM 实测
        reproj = {
            'source': {'file': 'outputs/lidar_dem_32618.tif', 'from': 'EPSG:3857', 'to': 'EPSG:32618', 'tr': [2, 2]},
            'warped': s_warp,
            'center_lat_deg': round(lat_c, 4), 'center_lon_deg': round(lon_c, 5),
            'scale_factor_3857_over_ground': round(k, 4),
            'ground_m_per_3857_pixel_m': round(2.0 / k, 2),
            'ground_m_per_utm_pixel_m': 2.0,
            'distance_check': {
                'delta_x_3857_m': 100.0,
                'utm_ground_m': round(true_100, 2),
                'ratio_3857_over_utm': round(100.0 / true_100, 4),
                'note': '在 EPSG:3857 上量 100 m，对应地面约 77 m；2 m 像元对应地面约 1.54 m（文案约 1.55 m）',
            },
            'conclusion': 'EPSG:3857 非等距投影：不能直接算长度、面积、坡度、体积；应重投影到当地 UTM（本区 EPSG:32618）后再计算',
            'valid_pixels_note': '文案记 11,894，本机 GDAL 3.13.4 gdalwarp 实测 11,895（差 1 像元，边界重采样差异），比例均约 50.16%',
        }
        du.write_json(OUT / 'reprojection_check.json', reproj)
        print('步骤4 重投影:', {k2: reproj[k2] for k2 in ['center_lat_deg', 'scale_factor_3857_over_ground', 'ground_m_per_3857_pixel_m']},
              '| warped:', {k2: s_warp[k2] for k2 in ['size', 'mean', 'valid_pixels', 'total_pixels', 'valid_fraction_pct']},
              '| 100m→', reproj['distance_check']['utm_ground_m'], 'm')

        # ---------- 步骤 5：SMRF 全流程（本机 PDAL 实跑） ----------
        smrf_run = {'attempted': True, 'executed': False, 'params': SMRF_PARAMS}
        smrf_dem_out = OUT / 'smrf_dem_rebuilt.tif'
        try:
            pipeline = [
                {'type': 'readers.las', 'filename': LAZ_RAW.as_posix()},
                {'type': 'filters.expression', 'expression': 'ReturnNumber >= 1 && NumberOfReturns >= 1'},
                {'type': 'filters.smrf', **SMRF_PARAMS},
                {'type': 'filters.expression', 'expression': 'Classification == 2'},
                {'type': 'writers.gdal', 'filename': (tmpdir / 'smrf_dem.tif').as_posix(), 'resolution': 2.0, 'radius': 4.0,
                 'output_type': 'idw', 'window_size': 8, 'nodata': -9999, 'gdalopts': 'COMPRESS=DEFLATE,TILED=YES'},
                {'type': 'writers.text', 'filename': (tmpdir / 'smrf_ground.csv').as_posix(),
                 'order': 'X,Y,Z,Classification', 'keep_unspecified': False, 'format': 'csv'},
            ]
            pl_path = tmpdir / 'pipeline.json'
            pl_path.write_text(json.dumps(pipeline, ensure_ascii=False, indent=1), encoding='utf-8')
            t_smrf = time.time()
            sp = subprocess.run([PDAL, 'pipeline', str(pl_path)], capture_output=True, text=True, encoding='utf-8', errors='replace')
            smrf_elapsed = round(time.time() - t_smrf, 2)
            if sp.returncode == 0 and (tmpdir / 'smrf_ground.csv').exists() and (tmpdir / 'smrf_dem.tif').exists():
                g = pd.read_csv(tmpdir / 'smrf_ground.csv')
                built_tif = tmpdir / 'smrf_dem.tif'
                s_built = gdal_raster(built_tif)
                # 与提供的 lidar_dem_smrf.tif 对比（网格原点相差约 0.73 m）
                ds_b = gdal.Open(str(built_tif)); ds_r = gdal.Open(str(DEM_SMRF))
                a_b = ds_b.ReadAsArray()
                a_ref = ds_r.ReadAsArray()
                nd_b = ds_b.GetRasterBand(1).GetNoDataValue()
                nd_r = ds_r.GetRasterBand(1).GetNoDataValue()
                if a_b.shape == a_ref.shape:
                    v = (a_b != nd_b) & (a_ref != nd_r)
                    diff = a_b[v] - a_ref[v]
                    cmp_stats = {'common_valid': int(v.sum()), 'mean_diff_m': round(float(diff.mean()), 4),
                                 'rmse_m': round(float(np.sqrt((diff ** 2).mean())), 4),
                                 'max_abs_diff_m': round(float(np.abs(diff).max()), 4)}
                else:
                    cmp_stats = {'common_valid': 0}
                shutil.copyfile(built_tif, smrf_dem_out)
                smrf_run = {
                    'attempted': True, 'executed': True,
                    'params': SMRF_PARAMS,
                    'pdal_version': h_main['pdal_version'],
                    'elapsed_sec': smrf_elapsed,
                    'input': '数据/06_点云与无人机/lidar_plot_raw.laz（Classification 全 0）',
                    'steps': ['filters.expression ReturnNumber>=1 && NumberOfReturns>=1', 'filters.smrf', 'filters.expression Classification==2', 'writers.gdal idw 2m radius 4'],
                    'ground_points': int(len(g)),
                    'ground_z_range': [round(float(g['Z'].min()), 2), round(float(g['Z'].max()), 2)],
                    'ground_z_mean': round(float(g['Z'].mean()), 2),
                    'readme_recorded_ground_points': 290073,
                    'ground_points_diff_vs_readme': int(len(g)) - 290073,
                    'smrf_dem_rebuilt': s_built,
                    'compare_to_provided_lidar_dem_smrf': cmp_stats,
                    'note': '本机 PDAL 2.10 实跑成功（原稿标为环境前提/需预演，本示例补做本机等价实测）；地面点数与 README 的 290,073 有差异（参数/实现/版本差异），两版 DEM 网格原点相差约 0.73 m；主 DEM 仍以 lidar_dem.tif 为准',
                }
                du.check(len(g) > 250000 and smrf_run['compare_to_provided_lidar_dem_smrf']['common_valid'] > 20000,
                         f"SMRF 实跑成功：地面点 {len(g):,}；重建 DEM 均值 {s_built['mean']} m；与对照 DEM 共同有效 {cmp_stats['common_valid']:,}，均值差 {cmp_stats['mean_diff_m']} m，RMSE {cmp_stats['rmse_m']} m")
                print('步骤5 SMRF 实跑:', {k: smrf_run[k] for k in ['executed', 'elapsed_sec', 'ground_points', 'ground_z_mean', 'ground_points_diff_vs_readme', 'compare_to_provided_lidar_dem_smrf']},
                      '| built:', {k: s_built[k] for k in ['size', 'min', 'max', 'mean', 'valid_pixels', 'valid_fraction_pct']})
            else:
                smrf_run.update({'executed': False, 'error': (sp.stderr or '未知错误')[:300]})
                print('步骤5 SMRF 未成功（不阻塞主流程）:', smrf_run['error'])
        except Exception as exc:
            smrf_run.update({'executed': False, 'error': f'{type(exc).__name__}: {str(exc)[:300]}'})
            print('步骤5 SMRF 异常（不阻塞主流程）:', smrf_run['error'])
        du.write_json(OUT / 'smrf_run.json', smrf_run)

        # ---------- 步骤 6：其他 DEM 元数据（仅对照） ----------
        cd = gdal_raster(DEM_CD); djy = gdal_raster(DEM_DJY)
        du.check(cd['size'] == [1640, 1290] and abs(cd['min'] - 483.36) < 0.01 and abs(cd['max'] - 544.96) < 0.01 and abs(cd['mean'] - 508.86) < 0.01,
                 f"成都 DEM：{cd['size']}，{cd['min']}–{cd['max']} m，均值 {cd['mean']} m")
        du.check(djy['size'] == [1550, 1463] and abs(djy['min'] - 839.51) < 0.01 and abs(djy['max'] - 2862.28) < 0.01,
                 f"都江堰 DEM：{djy['size']}，{djy['min']}–{djy['max']} m，均值 {djy['mean']} m")
        other_dems = {'dem_chengdu_30m': cd, 'dem_dujiangyan_30m': djy,
                      'note': 'Mapzen/SRTMGL1（CC BY 4.0），成都/都江堰，与马里兰 LiDAR 样区地点、类型、来源均不同，仅作对照'}
        du.write_json(OUT / 'other_dems.json', other_dems)
        print('步骤6 其他 DEM:', {'chengdu': {k: cd[k] for k in ['size', 'min', 'max', 'mean']}, 'dujiangyan': {k: djy[k] for k in ['size', 'min', 'max', 'mean']}})

        # ---------- 出图 ----------
        plt, font = du.setup_matplotlib()
        # 图 1：分类直方图
        fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.8), gridspec_kw={'width_ratios': [1.25, 1.0]})
        ax = axes[0]
        cls = [x['classification'] for x in class_rows]
        cnt = [x['count'] for x in class_rows]
        labels = [f"{x['classification']} {x['class_name']}" for x in class_rows]
        colors = ['#94a3b8', '#16a34a', '#dc2626', '#7c3aed', '#2563eb', '#0d9488', '#d97706', '#db2777']
        bars = ax.bar(range(len(cls)), cnt, color=colors[:len(cls)])
        ax.set_yscale('log')
        ax.set_xticks(range(len(cls))); ax.set_xticklabels(labels, rotation=25, ha='right', fontsize=8)
        ax.set_ylabel('点数（对数刻度）'); ax.set_title('lidar_plot.laz 分类直方图（n=782,682）', fontsize=11)
        for b, v in zip(bars, cnt):
            ax.text(b.get_x() + b.get_width() / 2, v * 1.15, f'{v:,}', ha='center', fontsize=7.2)
        ax.set_ylim(100, 2e6)
        ax.grid(axis='y', alpha=0.25, linestyle=':')

        ax2 = axes[1]
        # 按分类的 Z 范围 vs 均值
        ypos = np.arange(len(class_rows))
        for i, row in enumerate(class_rows):
            ax2.plot([row['zmin'], row['zmax']], [i, i], color='#94a3b8', linewidth=2.2)
            ax2.scatter([row['zmean']], [i], color='#2563eb', s=34, zorder=4)
        ax2.set_yticks(ypos); ax2.set_yticklabels([f"{x['classification']} {x['class_name']}" for x in class_rows], fontsize=8)
        ax2.invert_yaxis()
        ax2.set_xlabel('高程 Z（m）'); ax2.set_title('各分类 Z 范围（灰线）与均值（蓝点）', fontsize=11)
        ax2.grid(axis='x', alpha=0.25, linestyle=':')
        ax2.text(0.98, 0.03, 'class 18 的 294.72 m 为高值离群线索，\n不直接解释为真实建筑高度', transform=ax2.transAxes, ha='right', va='bottom',
                 fontsize=8, bbox=dict(boxstyle='round,pad=0.3', facecolor='#fef2f2', edgecolor='#fca5a5'))
        du.add_figure_note(fig, '数据：USGS 3DEP LiDAR（公有领域，MD_PotomacP2_TB_2021，美国马里兰；非成都）· 精简维度 CSV 统计（全维度 CSV 不保留）· 本示例制图', y=-0.02)
        du.save_fig(fig, OUT / 'classification_histogram.png', dpi=130)

        # 图 2：两版 DEM 与有效掩膜 + 直方图
        def load(path):
            ds = gdal.Open(str(path)); b = ds.GetRasterBand(1)
            a = b.ReadAsArray().astype('float64'); nd = b.GetNoDataValue()
            return a, (a != nd if nd is not None else np.ones(a.shape, bool))
        a_main, v_main = load(DEM_MAIN); a_smrf, v_smrf = load(DEM_SMRF)
        fig, axes = plt.subplots(2, 2, figsize=(12.6, 8.8), layout='constrained')
        ax = axes[0, 0]
        im = ax.imshow(np.where(v_main, a_main, np.nan), cmap='terrain', vmin=105, vmax=119)
        ax.set_title(f"lidar_dem.tif（原始 class 2）191×196，2 m\n均值 {s_main['mean']} m，有效 {s_main['valid_fraction_pct']}%", fontsize=10.5)
        ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02); cbar.set_label('高程（m）', fontsize=8)
        ax = axes[0, 1]
        im2 = ax.imshow(np.where(v_smrf, a_smrf, np.nan), cmap='terrain', vmin=105, vmax=119)
        ax.set_title(f"lidar_dem_smrf.tif（SMRF 对照）190×196，2 m\n均值 {s_smrf['mean']} m，有效 {s_smrf['valid_fraction_pct']}%", fontsize=10.5)
        ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')
        cbar = fig.colorbar(im2, ax=ax, fraction=0.046, pad=0.02); cbar.set_label('高程（m）', fontsize=8)

        ax = axes[1, 0]
        # 有效像元掩膜（按各自栅格显示）
        m = np.full(a_main.shape, np.nan); m[v_main] = 2.0
        ax.imshow(m, cmap='Blues', vmin=0, vmax=2.6, interpolation='nearest')
        # 叠加第二个网格（偏移 1 列）用红色边界示意
        shifted = np.full(a_main.shape, np.nan)
        shifted[:, 1:] = np.where(v_smrf, 1.0, np.nan)
        ax.imshow(shifted, cmap='Reds', vmin=0, vmax=1.6, alpha=0.45, interpolation='nearest')
        ax.set_title('有效像元掩膜：蓝=lidar_dem（20,053/37,436）\n红=lidar_dem_smrf（25,280/37,240，网格偏移 1 列）', fontsize=10)
        ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')

        ax = axes[1, 1]
        bins = np.arange(105, 120, 0.5)
        ax.hist(a_main[v_main], bins=bins, color='#2563eb', alpha=0.65, label='lidar_dem（class 2）')
        ax.hist(a_smrf[v_smrf], bins=bins, color='#dc2626', alpha=0.55, label='lidar_dem_smrf（SMRF）')
        ax.axvline(s_main['mean'], color='#1d4ed8', linestyle='--', linewidth=1.3, label=f"均值 {s_main['mean']} m")
        ax.axvline(s_smrf['mean'], color='#b91c1c', linestyle=':', linewidth=1.4, label=f"均值 {s_smrf['mean']} m")
        ax.set_title('两版 DEM 高程分布（NoData=-9999 已剔除）', fontsize=10.5)
        ax.set_xlabel('高程（m）'); ax.set_ylabel('像元数')
        ax.legend(fontsize=7.8, loc='upper left')
        du.add_figure_note(fig, '数据：USGS 3DEP LiDAR（公有领域，MD_PotomacP2_TB_2021；马里兰，非成都）· PDAL idw 2 m 派生 · 两版口径不同，主 DEM 用 lidar_dem.tif · 本示例制图', y=-0.02)
        du.save_fig(fig, OUT / 'dem_comparison.png', dpi=120)

        # 图 3：3857 vs 32618 重投影对照
        a_w, v_w = load(warped_path)
        fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.0), layout='constrained')
        ax = axes[0]
        im = ax.imshow(np.where(v_main, a_main, np.nan), cmap='terrain', vmin=105, vmax=119)
        ax.set_title('EPSG:3857（Pseudo-Mercator）\n191×196，标称 2 m；实际地面像元约 1.54 m', fontsize=10.5)
        ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02).set_label('高程（m）', fontsize=8)
        ax = axes[1]
        im2 = ax.imshow(np.where(v_w, a_w, np.nan), cmap='terrain', vmin=105, vmax=119)
        ax.set_title('EPSG:32618（UTM 18N），gdalwarp -tr 2 2\n152×156，真正 2 m 像元；均值 114.03 m，有效 50.16%', fontsize=10.5)
        ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')
        fig.colorbar(im2, ax=ax, fraction=0.046, pad=0.02).set_label('高程（m）', fontsize=8)
        du.add_figure_note(fig, '数据：USGS 3DEP LiDAR（公有领域，MD_PotomacP2_TB_2021；马里兰，非成都）· 3857 上 100 m 仅相当于地面约 77 m，不可直接算长度/面积/坡度 · 本示例制图', y=-0.03)
        du.save_fig(fig, OUT / 'reprojection_check.png', dpi=120)

        # ---------- 结果文本与 summary ----------
        results_md = [
            '# 1-19 LiDAR 点云实测结果',
            '',
            '## 步骤 1 两版点云头信息',
            '',
            f"- pdal {h_main['pdal_version']}；lidar_plot.laz：{h_main['count']:,} 点，EPSG:3857，dataformat_id {h_main['dataformat_id']}（含 RGB），压缩 {h_main['compressed']}，范围 {h_main['bounds']}",
            f"- lidar_plot_raw.laz：{h_raw['count']:,} 点，dataformat_id {h_raw['dataformat_id']}，同 bounds；Classification 全为 0",
            '- 地点：USGS 3DEP MD_PotomacP2_TB_2021，美国马里兰（约 39.61°N、−77.93°W），不是成都',
            '',
            '## 步骤 2 分类直方图与 Z 统计',
            '',
            f"- 精简 CSV：{d.shape[0]:,} 行；文件大小 {csv_sizes['plot_small_csv_mb']} MB / raw {csv_sizes['raw_small_csv_mb']} MB（临时目录，已删除）",
            '- 分类计数：' + '；'.join(f"class {x['classification']} {x['class_name']} = {x['count']:,}（Z {x['zmin']}–{x['zmax']}，均值 {x['zmean']}）" for x in class_rows),
            f"- Z 全局：min {z_stats['min']}，max {z_stats['max']}，均值 {z_stats['mean']} m；raw CSV {raw_check['rows']:,} 行，分类全 0 = {raw_check['all_zero']}",
            '- 详见 outputs/classification_stats.csv 与 outputs/classification_histogram.png',
            '',
            '## 步骤 3 两版 DEM 统计',
            '',
            f"- lidar_dem.tif：{s_main['size'][0]}×{s_main['size'][1]}，{s_main['dtype']}，2 m，EPSG:{s_main['epsg']}，NoData {s_main['nodata']}；{s_main['min']}–{s_main['max']} m，均值 {s_main['mean']}，Std {s_main['std']}；有效 {s_main['valid_pixels']:,}/{s_main['total_pixels']:,}（{s_main['valid_fraction_pct']}%）",
            f"- lidar_dem_smrf.tif：{s_smrf['size'][0]}×{s_smrf['size'][1]}，{s_smrf['dtype']}，2 m，EPSG:{s_smrf['epsg']}；{s_smrf['min']}–{s_smrf['max']} m，均值 {s_smrf['mean']}，Std {s_smrf['std']}；有效 {s_smrf['valid_pixels']:,}/{s_smrf['total_pixels']:,}（{s_smrf['valid_fraction_pct']}%）",
            '- 两版网格差 1 列；均值不可直接比较“谁更准”；SMRF 可能把水体/低矮地物误判为地面，主 DEM 仍用 lidar_dem.tif',
            '',
            '## 步骤 4 重投影验证 3857 陷阱',
            '',
            f"- gdalwarp -t_srs EPSG:32618 -tr 2 2 → outputs/lidar_dem_32618.tif：{s_warp['size'][0]}×{s_warp['size'][1]}，2 m，EPSG:{s_warp['epsg']}；有效 {s_warp['valid_pixels']:,}/{s_warp['total_pixels']:,}（{s_warp['valid_fraction_pct']}%），均值 {s_warp['mean']} m",
            f"- 文案记 11,894 有效像元；本机实测 11,895（差 1 像元，边界重采样差异），占比同为 50.16%",
            f"- 样区中心约 {reproj['center_lat_deg']}°N：3857 比例因子约 {reproj['scale_factor_3857_over_ground']}，2 m 像元对应地面约 {reproj['ground_m_per_3857_pixel_m']} m；在 3857 上量 100 m 对应地面约 {reproj['distance_check']['utm_ground_m']} m",
            '',
            '## 步骤 5 SMRF 分类与 DEM 生成（本机 PDAL 实跑）',
            '',
            f"- 参数：{SMRF_PARAMS}；输入 lidar_plot_raw.laz（分类全 0）→ filters.expression → filters.smrf → Classification==2 → writers.gdal（idw，2 m，radius 4）",
            f"- 实跑结果：executed={smrf_run['executed']}，耗时 {smrf_run.get('elapsed_sec')} s；重分类地面点 {smrf_run.get('ground_points')}（README 记录 290,073，差 {smrf_run.get('ground_points_diff_vs_readme')}）；Z {smrf_run.get('ground_z_range')}，均值 {smrf_run.get('ground_z_mean')} m",
            f"- 重建 DEM：{smrf_run.get('smrf_dem_rebuilt', {}).get('size')}，均值 {smrf_run.get('smrf_dem_rebuilt', {}).get('mean')} m，有效 {smrf_run.get('smrf_dem_rebuilt', {}).get('valid_fraction_pct')}%；与提供对照 DEM 共同有效 {smrf_run.get('compare_to_provided_lidar_dem_smrf', {}).get('common_valid')} 像元，均值差 {smrf_run.get('compare_to_provided_lidar_dem_smrf', {}).get('mean_diff_m')} m，RMSE {smrf_run.get('compare_to_provided_lidar_dem_smrf', {}).get('rmse_m')} m，最大绝对差 {smrf_run.get('compare_to_provided_lidar_dem_smrf', {}).get('max_abs_diff_m')} m",
            '- 说明：原稿将 SMRF 全流程标为“环境前提/需预演、未在本机完整实测”；本示例在 PDAL 2.10 上补做本机实测并如实报告与 README 口径的差异（地面点数、网格原点差约 0.73 m），不把重建 DEM 当唯一正确，主 DEM 仍以 lidar_dem.tif 为准',
            '',
            '## 步骤 6 环境前提与替代方案',
            '',
            '- 未在本机实测：QGIS / CloudCompare 点云可视化（本机未安装/未实跑；用真实点云统计与渲染替代）',
            '- 本机已实测：pdal info/translate、pandas 分类与 Z 统计、gdalinfo/DEM 统计、gdalwarp 32618 重投影、SMRF 全流程（PDAL 2.10）',
            f"- 对照 DEM：成都 {cd['size'][0]}×{cd['size'][1]}，{cd['min']}–{cd['max']} m，均值 {cd['mean']} m；都江堰 {djy['size'][0]}×{djy['size'][1]}，{djy['min']}–{djy['max']} m，均值 {djy['mean']} m（均非马里兰 LiDAR、非成都 LiDAR）",
            '',
        ]
        du.write_text(OUT / 'results.md', '\n'.join(results_md))

        summary = {
            'episode': '1-19',
            'title': 'LiDAR 点云：从点云到 DEM',
            'pdal_version': h_main['pdal_version'],
            'header': {'lidar_plot': {k: h_main[k] for k in ['count', 'bounds', 'dataformat_id', 'compressed', 'crs', 'major_version', 'minor_version']},
                       'lidar_plot_raw': {k: h_raw[k] for k in ['count', 'bounds', 'dataformat_id', 'compressed', 'crs']},
                       'same_count_and_bounds': True},
            'classification': {'rows': int(len(d)), 'classes': classes, 'class_stats': class_rows,
                               'z': z_stats, 'raw': raw_check, 'csv_sizes': csv_sizes},
            'dems': {'lidar_dem': s_main, 'lidar_dem_smrf': s_smrf, 'grid_size_diff': dems['grid_size_diff']},
            'reprojection': {'warped': s_warp, 'center_lat_deg': reproj['center_lat_deg'],
                             'scale_factor_3857_over_ground': reproj['scale_factor_3857_over_ground'],
                             'ground_m_per_3857_pixel_m': reproj['ground_m_per_3857_pixel_m'],
                             'distance_check': reproj['distance_check'],
                             'valid_pixels_note': reproj['valid_pixels_note']},
            'smrf': {k: v for k, v in smrf_run.items() if k not in ('smrf_dem_rebuilt',)},
            'smrf_dem_rebuilt': smrf_run.get('smrf_dem_rebuilt'),
            'other_dems': {'dem_chengdu_30m': {k: cd[k] for k in ['size', 'min', 'max', 'mean', 'epsg']},
                           'dem_dujiangyan_30m': {k: djy[k] for k in ['size', 'min', 'max', 'mean', 'epsg']}},
            'data_boundary': '美国马里兰 USGS 3DEP 小样区，不是成都；EPSG:3857 非等距；class 2 原始 vs SMRF 重分类为两个口径；两版 DEM 网格差 1 列',
            'figures': ['outputs/classification_histogram.png', 'outputs/dem_comparison.png', 'outputs/reprojection_check.png'],
            'outputs': ['outputs/summary.json', 'outputs/results.md', 'outputs/lidar_header_summary.json',
                        'outputs/classification_stats.csv', 'outputs/dem_stats.json', 'outputs/reprojection_check.json',
                        'outputs/reprojection_check.png', 'outputs/smrf_run.json', 'outputs/other_dems.json',
                        'outputs/classification_histogram.png', 'outputs/dem_comparison.png',
                        'outputs/lidar_dem_32618.tif'] + (['outputs/smrf_dem_rebuilt.tif'] if smrf_run.get('executed') else []),
            'checks_passed': True,
            'elapsed_sec': round(time.time() - t0, 2),
        }
        du.write_json(OUT / 'summary.json', summary)
        print(f'完成 1-19：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
        # 清理本集 _tmp（若存在）
        local_tmp = EP_DIR / '_tmp'
        if local_tmp.exists():
            shutil.rmtree(local_tmp, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
