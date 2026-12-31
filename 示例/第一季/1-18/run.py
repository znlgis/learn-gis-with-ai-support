# -*- coding: utf-8 -*-
"""1-18｜无人机航测：从照片到正射与点云

从仓库根运行：python 示例/第一季/1-18/run.py
复现清单质检、18 张哈希校验、飞行几何波动检查（高度/间距）、ODM 最小命令预演（不执行），
以及不依赖 ODM 的替代验证（成都 DEM 与 USGS 3DEP LiDAR 对照，明确非本航片成果）。
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in EP_DIR.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PIL import Image  # noqa: E402
from osgeo import gdal  # noqa: E402

gdal.UseExceptions()
OUT = du.ensure_dir(EP_DIR / 'outputs')
CONFIG_DIR = du.ensure_dir(EP_DIR / 'config')
OPS_DIR = du.ensure_dir(EP_DIR / 'ops')
DRONE = du.data_path('06_点云与无人机')
IMG_DIR = DRONE / 'images'
INV = DRONE / 'image_inventory.csv'
LAZ = DRONE / 'lidar_plot.laz'
LIDAR_DEM = DRONE / 'lidar_dem.tif'
CD_DEM = du.data_path('04_DEM与地形', 'dem_chengdu_30m.tif')
DOCKER = shutil.which('docker')
PDAL = shutil.which('pdal')
EARTH_R = 6371000.0


def clean(s):
    return str(s).replace('\x00', '').strip()


def gdal_stats(path: Path):
    ds = gdal.Open(str(path))
    b = ds.GetRasterBand(1)
    arr = b.ReadAsArray()
    nd = b.GetNoDataValue()
    valid = arr != nd if nd is not None else np.ones_like(arr, dtype=bool)
    vals = arr[valid].astype('float64')
    gt = ds.GetGeoTransform()
    info = gdal.Info(str(path), format='json')
    if isinstance(info, str):
        info = json.loads(info)
    epsg = None
    try:
        from pyproj import CRS
        epsg = CRS.from_wkt(ds.GetProjection()).to_epsg()
    except Exception:
        pass
    return {
        'size': [int(ds.RasterXSize), int(ds.RasterYSize)],
        'pixel_size': [abs(float(gt[1])), abs(float(gt[5]))],
        'dtype': str(arr.dtype),
        'nodata': None if nd is None else float(nd),
        'min': round(float(vals.min()), 2), 'max': round(float(vals.max()), 2),
        'mean': round(float(vals.mean()), 2),
        'valid_pixels': int(valid.sum()), 'total_pixels': int(arr.size),
        'valid_fraction_pct': round(100.0 * float(valid.mean()), 2),
        'epsg': epsg,
        'bytes': path.stat().st_size,
    }


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-18 无人机航测 ==')
    inv = pd.read_csv(INV)
    jpgs = sorted(p for p in IMG_DIR.iterdir() if p.is_file() and p.suffix.lower() in ('.jpg', '.jpeg'))

    # ---------- 步骤 1：清单质检 ----------
    group = inv.groupby(['gps_ok', 'width', 'height']).size().reset_index(name='count')
    groups = [{'gps_ok': str(r['gps_ok']), 'width': int(r['width']), 'height': int(r['height']), 'count': int(r['count'])}
              for _, r in group.iterrows()]
    qc = {
        'inventory_rows': int(len(inv)),
        'directory_jpg_count': int(len(jpgs)),
        'inventory_matches_dir': sorted(inv['filename'].tolist()) == sorted(p.name for p in jpgs),
        'gps_ok_width_height_groups': groups,
        'gps_ok_all_yes': bool((inv['gps_ok'].astype(str).str.lower() == 'yes').all()),
        'bytes_sum': int(inv['bytes'].sum()),
        'width_unique': sorted(int(v) for v in inv['width'].unique()),
        'height_unique': sorted(int(v) for v in inv['height'].unique()),
    }
    du.check(qc['inventory_rows'] == 18 and qc['directory_jpg_count'] == 18 and qc['inventory_matches_dir'],
             '清单 18 行与目录 18 张 JPG 一致、文件名一一对应')
    du.check(groups == [{'gps_ok': 'yes', 'width': 1600, 'height': 900, 'count': 18}], f'gps/width/height 分组 = {groups}')
    du.check(qc['gps_ok_all_yes'] and qc['bytes_sum'] == 10263338, f"gps_ok 全 yes；bytes 合计 {qc['bytes_sum']}")
    print('步骤1 清单质检:', {k: qc[k] for k in ['inventory_rows', 'directory_jpg_count', 'gps_ok_width_height_groups', 'bytes_sum']})

    # ---------- 步骤 2：哈希校验 ----------
    hash_rows = []
    for _, r in inv.iterrows():
        p = IMG_DIR / r['filename']
        h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        hash_rows.append({'filename': r['filename'], 'sha256': h, 'expected': str(r['sha256']).upper(),
                          'size': p.stat().st_size, 'expected_size': int(r['bytes']),
                          'match': h == str(r['sha256']).upper() and p.stat().st_size == int(r['bytes'])})
    hash_check = {
        'all_match': all(x['match'] for x in hash_rows),
        'mismatch_count': sum(0 if x['match'] else 1 for x in hash_rows),
        'DJI_0018_sha256': hash_rows[0]['sha256'],
        'DJI_0018_expected': hash_rows[0]['expected'],
        'rows': hash_rows,
    }
    du.check(hash_check['all_match'] and hash_check['mismatch_count'] == 0, '18 张 SHA256 与字节数全部与清单一致')
    du.check(hash_check['DJI_0018_sha256'] == '3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C',
             f"DJI_0018 SHA256 = {hash_check['DJI_0018_sha256']}")
    print('步骤2 哈希:', {k: hash_check[k] for k in ['all_match', 'mismatch_count', 'DJI_0018_sha256']})

    # ---------- 步骤 3：飞行几何波动 ----------
    alt_min = float(inv['alt_m'].min()); alt_max = float(inv['alt_m'].max())
    alt_range = round(alt_max - alt_min, 2)
    lat = np.radians(inv['lat'].to_numpy()); lon = np.radians(inv['lon'].to_numpy())
    dlat = np.diff(lat) * EARTH_R
    dlon = np.diff(lon) * EARTH_R * np.cos(lat[:-1])
    dist = np.hypot(dlat, dlon)
    top_gaps = sorted([round(float(v), 2) for v in dist], reverse=True)
    flight = {
        'alt_min_m': alt_min, 'alt_max_m': alt_max, 'alt_range_m': alt_range,
        'spacing_mean_m': round(float(dist.mean()), 2),
        'spacing_min_m': round(float(dist.min()), 2),
        'spacing_max_m': round(float(dist.max()), 2),
        'spacing_range_m': round(float(dist.max() - dist.min()), 2),
        'spacing_total_m': round(float(dist.sum()), 1),
        'two_largest_gaps_m': top_gaps[:4],
        'alt_mean_m': round(float(inv['alt_m'].mean()), 2),
        'method': '球面近似 R=6371 km；alt 为 EXIF 相机高度读数，不是相对航高',
    }
    du.check(flight['alt_min_m'] == 198.31 and flight['alt_max_m'] == 198.71 and flight['alt_range_m'] == 0.4,
             f"高度范围 {flight['alt_min_m']}–{flight['alt_max_m']} m，波动 {flight['alt_range_m']} m")
    du.check(flight['spacing_mean_m'] == 15.03 and flight['spacing_min_m'] == 13.43 and flight['spacing_max_m'] == 25.86
             and flight['spacing_range_m'] == 12.43 and flight['spacing_total_m'] == 255.6,
             f"间距 mean={flight['spacing_mean_m']} min={flight['spacing_min_m']} max={flight['spacing_max_m']} range={flight['spacing_range_m']} total={flight['spacing_total_m']}")
    du.check(flight['two_largest_gaps_m'][0] == 25.86 and flight['two_largest_gaps_m'][1] == 25.42,
             f"两段较大间距 = {flight['two_largest_gaps_m'][:2]}")
    print('步骤3 飞行几何:', flight)

    with Image.open(IMG_DIR / 'DJI_0018.JPG') as im:
        ex = im.getexif()
        exif_alt = float(ex.get_ifd(0x8825).get(6))
    du.check(abs(exif_alt - inv['alt_m'].iloc[0]) < 0.02, f'EXIF 高度 {exif_alt} m 与清单 alt_m {inv["alt_m"].iloc[0]} 一致')
    print('步骤3 EXIF 高度交叉核对:', exif_alt, 'm')

    boundary = {
        'odm_outputs_in_data_dir': len(list(DRONE.rglob('odm_*'))),
        'gcp_files': len([p for p in DRONE.rglob('*') if p.is_file() and any(k in p.name.lower() for k in ('gcp', 'ground_control'))]),
        'camera_intrinsics_fields': [c for c in inv.columns if any(k in c.lower() for k in ('focal', 'fov', 'sensor', 'intrinsic', 'gsd'))],
        'has_odm_outputs': False,
        'warning': '18 张为连续教学子集、无 GCP/RTK、无相机内参；不能承诺重建成功或绝对精度',
    }
    du.check(boundary['odm_outputs_in_data_dir'] == 0 and boundary['gcp_files'] == 0, '数据目录无 ODM 产物、无 GCP 文件')

    # ---------- 步骤 4：ODM 最小命令（环境前提，需预演，未在本机实测） ----------
    docker_version = None
    if DOCKER:
        pr = subprocess.run([DOCKER, '--version'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        docker_version = (pr.stdout or pr.stderr).strip() or None
    odm_command = ('docker run --rm -v "<abs>/数据/06_点云与无人机:/datasets/brighton" opendronemap/odm:latest '
                   '--project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm '
                   '--feature-quality medium --pc-quality medium --max-concurrency 4')
    odm = {
        'executed': False,
        'docker_available': DOCKER is not None,
        'docker_version': docker_version,
        'reason': '环境前提：本机未安装 Docker / OpenDroneMap，未运行重建，不声称已生成正射或 DSM',
        'command': odm_command,
        'project_path': '/datasets',
        'dataset_name': 'brighton',
        'mount': '数据/06_点云与无人机 -> /datasets/brighton（其下直接含 images/）',
        'images_count': int(len(jpgs)),
        'expected_outputs_if_success': ['odm_orthophoto/odm_orthophoto.tif', 'odm_dem/dsm.tif', 'odm_dem/dtm.tif',
                                        'odm_georeferencing/odm_georeferenced_model.laz', 'odm_texturing/odm_textured_model_geo.obj'],
        'expected_photo_bbox_gps': {
            'lat_min': float(inv['lat'].min()), 'lat_max': float(inv['lat'].max()),
            'lon_min': float(inv['lon'].min()), 'lon_max': float(inv['lon'].max()),
        },
        'caveats': ['不保证成功：18 张连续子集覆盖范围小、无 GCP', '可能空三失败或只得到局部模型',
                    '--orthophoto-resolution 5 只是输出像元大小参数，不是 5 cm 精度承诺'],
        'preview_script': 'ops/odm_plan.ps1',
    }
    du.write_json(OUT / 'odm_readiness.json', odm)
    du.check(odm['docker_available'] is False and odm['executed'] is False, 'Docker 不可用，ODM 未执行（如实记录）')
    print('步骤4 ODM 预演:', {k: odm[k] for k in ['executed', 'docker_available', 'dataset_name', 'images_count', 'caveats']})

    # ---------- 步骤 5：不依赖 ODM 的替代验证 ----------
    cd_stats = gdal_stats(CD_DEM)
    lidar_summary = {'available': False}
    if PDAL:
        pr = subprocess.run([PDAL, 'info', '--summary', str(LAZ)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if pr.returncode == 0:
            j = json.loads(pr.stdout)
            s = j['summary']; m = s['metadata']
            lidar_summary = {
                'available': True,
                'count': int(m.get('count')),
                'bounds': {k: round(float(v), 2) for k, v in s['bounds'].items()},
                'crs': 'EPSG:3857',
                'dataformat_id': m.get('dataformat_id'),
                'compressed': m.get('compressed'),
                'pdal_version': j.get('pdal_version'),
                'is_odm_output': False,
                'note': 'USGS 3DEP 马里兰小样区（MD_PotomacP2_TB_2021），非本次 18 张照片的重建成果，非成都',
            }
    lidar_dem_stats = gdal_stats(LIDAR_DEM)
    other_dem_stats = gdal_stats(du.data_path('04_DEM与地形', 'dem_dujiangyan_30m.tif'))
    du.check(cd_stats['size'] == [1640, 1290] and cd_stats['pixel_size'] == [10.0, 10.0] and cd_stats['dtype'] == 'float32',
             f"成都 DEM：{cd_stats['size']} / {cd_stats['pixel_size']} / {cd_stats['dtype']}")
    du.check(abs(cd_stats['min'] - 483.36) < 0.01 and abs(cd_stats['max'] - 544.96) < 0.01 and abs(cd_stats['mean'] - 508.86) < 0.01,
             f"成都 DEM 值域 {cd_stats['min']}–{cd_stats['max']}，均值 {cd_stats['mean']}")
    du.check(lidar_summary.get('count') == 782682 and abs(lidar_summary['bounds']['minz'] - 104.16) < 0.01
             and abs(lidar_summary['bounds']['maxz'] - 294.72) < 0.01,
             f"LiDAR：{lidar_summary.get('count')} 点，Z {lidar_summary.get('bounds', {}).get('minz')}–{lidar_summary.get('bounds', {}).get('maxz')} m")
    du.check(lidar_dem_stats['size'] == [191, 196] and abs(lidar_dem_stats['mean'] - 114.04) < 0.01,
             f"LiDAR DEM：{lidar_dem_stats['size']}，均值 {lidar_dem_stats['mean']} m，有效 {lidar_dem_stats['valid_fraction_pct']}%")
    validation = {
        'docker_available': DOCKER is not None,
        'dem_chengdu_30m': cd_stats,
        'dem_dujiangyan_30m': other_dem_stats,
        'lidar_plot_laz': lidar_summary,
        'lidar_dem': lidar_dem_stats,
        'disclaimer': '以上 DEM/LiDAR 仅用于练习查看范围、像元、值域与 NoData，不是本次 18 张照片的正射或 DSM 成果',
    }
    du.write_json(OUT / 'validation_stats.json', validation)
    print('步骤5 替代验证:', {'dem_chengdu': {k: cd_stats[k] for k in ['size', 'pixel_size', 'dtype', 'min', 'max', 'mean']},
                             'lidar_count': lidar_summary.get('count'), 'lidar_z': [lidar_summary.get('bounds', {}).get('minz'), lidar_summary.get('bounds', {}).get('maxz')],
                             'lidar_dem_mean': lidar_dem_stats['mean']})

    # ---------- 步骤 6：失败判断与降级路径（写入计划） ----------
    plan_md = [
        '# 1-18 Brighton Beach 18 张样例航测任务书与复现计划',
        '',
        '## 1. 测区与数据',
        '',
        f"- 数据：Brighton Beach 公开样例 18 张连续子集（DJI_0018.JPG–DJI_0035.JPG，1600×900，约 10.26 MB）；位置约 {inv['lat'].min():.4f}–{inv['lat'].max():.4f}°N、{inv['lon'].min():.4f}–{inv['lon'].max():.4f}°E（美国明尼苏达 Duluth 附近）",
        '- 许可：原仓库 pierotofy/drone_dataset_brighton_beach 为 BSD-2-Clause（Piero Toffanin 2017）；图片未单列许可，仅课程教学使用，商业再分发前联系原作者',
        '- 目标（教学）：练习航测任务书、清单质检、ODM 最小命令预演与失败判断；不承诺形成可交付正射/DSM/点云',
        '',
        '## 2. 航线参数（实测 vs 假设）',
        '',
        '| 项目 | 数值 | 类型 | 依据 |',
        '|---|---|---|---|',
        '| 照片数 | 18 张（原仓库 77 张的连续子集） | 实测 | image_inventory.csv 与 images/ 计数 |',
        '| 影像尺寸 | 1600×900 | 实测 | 清单与 EXIF |',
        f"| 相机高度读数 | {flight['alt_min_m']}–{flight['alt_max_m']} m（波动 {flight['alt_range_m']} m） | 实测（EXIF 相机高度，不是相对航高） | 清单 alt_m / EXIF |",
        f"| 相邻像主点间距 | 均值 {flight['spacing_mean_m']} m，最小 {flight['spacing_min_m']} m，最大 {flight['spacing_max_m']} m，总路径 {flight['spacing_total_m']} m | 实测（球面近似，米级误差） | 由清单 GPS 计算 |",
        f"| 较大间距段 | {flight['two_largest_gaps_m'][0]} m、{flight['two_largest_gaps_m'][1]} m（其余约 13.4–14.1 m） | 实测 | 见 outputs/flight_geometry.png |",
        '| FOV=80°、H=198.55 m 下的覆盖宽度/重叠 | W=333.2 m；重叠 95.5%/92.2%/96.0% | 假设示例 | 无相机内参/地面高程，仅公式演示 |',
        '| GSD / 相对航高 | 不报数值 | 不可计算 | 缺相机内参、像元尺寸与地面高程 |',
        '',
        '## 3. GCP 布设示意（建议；本数据无 GCP）',
        '',
        '- 本数据包内 GCP 文件数为 0，照片画面无靶标；以下仅为真实项目建议：',
        '- 在航带四角与中心布设 5 个以上清晰地面控制点（十字靶标或油漆标记），用 RTK/全站仪测 CGCS2000 坐标与高程；',
        '- 四周 GCP 包围测区、中心 1 个检核点；像片重叠区与航带两端优先；',
        '- 点位尽量位于硬化地面/道路交叉口，避开树荫、车辆与水面反光；记录点号、坐标、高程、拍摄时间与照片编号；',
        '- 外业同时记录相机型号、焦距/像元尺寸、航高设计值与实际航高、重叠度设计值；',
        '- 本集图件 outputs/flight_geometry.png 右下角给出“建议 GCP 位置”示意（空心三角），仅作布设教学，不是本数据实测。',
        '',
        '## 4. ODM 最小命令（环境前提，需预演，未在本机实测）',
        '',
        '    docker --version',
        '    $src = (Resolve-Path 数据/06_点云与无人机).Path',
        '    docker run --rm -v "${src}:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4',
        '',
        '- 目录前提：--project-path 指向项目根 /datasets，位置参数 brighton 是数据集名；容器内 /datasets/brighton/images/ 即本地 数据/06_点云与无人机/images/。',
        f"- 本机预检：Docker 可用 = {DOCKER is not None}；**未运行 ODM**，数据目录无任何 odm_* 产物。",
        '- 若成功预计生成：odm_orthophoto/odm_orthophoto.tif、odm_dem/dsm.tif、odm_dem/dtm.tif、odm_georeferencing/odm_georeferenced_model.laz、odm_texturing/odm_textured_model_geo.obj。',
        '- 验证（若已运行）：gdalinfo -stats 检查尺寸、CRS、NoData、值域；对比正射范围是否覆盖照片 GPS 包络（46.8423–46.8430°N、−91.9946~−91.9935°W）。',
        '',
        '## 5. 失败判断与降级路径（需预演）',
        '',
        '- 若 ODM 失败：先读日志记录关键信息（照片数量不足、匹配失败、内存不足等）；判断属于“样本太少/覆盖不足、弱纹理、运动模糊或过曝、无 GCP/RTK”哪一类。',
        '- 降级顺序：① 先核对照片覆盖与重叠；② 降低 --pc-quality、--feature-quality 保证跑通；③ 不建议一上来提高参数或把输出分辨率调到 1。',
        '- 替代展示：本机无 ODM 时，用 USGS 3DEP lidar_plot.laz 的 PDAL 读取与 DEM 对照展示“点云到高程栅格”链路，或用 3D Tiles 样例展示三维瓦片；必须说明二者都不是本次无人机重建的结果。',
        '- 环境前提：ODM/WebODM 与 Docker、QGIS 查看正射/DSM、商业空三软件均未在本机运行；录制前须在装有 Docker 的环境预演，或明确说明本集为流程讲解 + 预演方案。',
        '',
        '## 6. 验收自查',
        '',
        '- 全文不出现“已生成正射/DSM”的表述；ODM 命令目录结构正确；不承诺厘米级精度；18 张、1600×900、高度 198.31–198.71 m、间距 13.43–25.86 m（均值 15.03、总路径 255.6 m）、BSD-2-Clause 与图片未单列许可均已写明。',
        '',
    ]
    du.write_text(OUT / 'odm_plan.md', '\n'.join(plan_md))

    qc_md = [
        '# 1-18 Brighton Beach 18 张样例质检报告',
        '',
        '## 步骤 1 清单质检（本机实测）',
        '',
        f"- 清单 {qc['inventory_rows']} 行；images/ 下 JPG {qc['directory_jpg_count']} 张；文件名一一对应 = {qc['inventory_matches_dir']}",
        f"- 分组 gps_ok,width,height：{groups}",
        f"- gps_ok 全为 yes = {qc['gps_ok_all_yes']}；bytes 合计 {qc['bytes_sum']:,}",
        '',
        '## 步骤 2 哈希校验（本机实测）',
        '',
        f"- DJI_0018.JPG SHA256 = {hash_check['DJI_0018_sha256']}（与清单一致）",
        f"- 18 张 SHA256 与 bytes 全部匹配 = {hash_check['all_match']}（不匹配 {hash_check['mismatch_count']}）",
        '',
        '## 步骤 3 飞行几何波动（本机实测）',
        '',
        f"- 高度：{flight['alt_min_m']}–{flight['alt_max_m']} m，波动 {flight['alt_range_m']} m（相机高度读数，不是相对航高）",
        f"- 间距：均值 {flight['spacing_mean_m']} m，最小 {flight['spacing_min_m']} m，最大 {flight['spacing_max_m']} m，极差 {flight['spacing_range_m']} m，总路径 {flight['spacing_total_m']} m",
        f"- 两段较大间距：{flight['two_largest_gaps_m'][0]} m、{flight['two_largest_gaps_m'][1]} m",
        '- 方法：R=6371 km 球面近似，误差在米级；EXIF 高度 198.309 m 与清单 198.31 m 对应',
        '',
        '## 步骤 4 ODM 最小命令（环境前提，未实跑）',
        '',
        f"- Docker 可用 = {DOCKER is not None}；ODM 未执行；命令与目录前提见 outputs/odm_plan.md 与 ops/odm_plan.ps1",
        '',
        '## 步骤 5 不依赖 ODM 的替代验证（本机实测）',
        '',
        f"- dem_chengdu_30m.tif：{cd_stats['size'][0]}×{cd_stats['size'][1]}，{cd_stats['pixel_size'][0]:.0f} m，{cd_stats['dtype']}，EPSG:{cd_stats['epsg']}，{cd_stats['min']}–{cd_stats['max']} m，均值 {cd_stats['mean']} m（Mapzen/SRTMGL1，CC BY 4.0；不是无人机 DSM）",
        f"- lidar_plot.laz：{lidar_summary.get('count'):,} 点，EPSG:3857，Z {lidar_summary.get('bounds', {}).get('minz')}–{lidar_summary.get('bounds', {}).get('maxz')} m，dataformat_id {lidar_summary.get('dataformat_id')}，压缩 {lidar_summary.get('compressed')}（USGS 3DEP 马里兰；不是本航片重建）",
        f"- lidar_dem.tif：{lidar_dem_stats['size'][0]}×{lidar_dem_stats['size'][1]}，2 m，均值 {lidar_dem_stats['mean']} m，有效 {lidar_dem_stats['valid_fraction_pct']}%（非本航片成果）",
        f"- dem_dujiangyan_30m.tif：{other_dem_stats['size'][0]}×{other_dem_stats['size'][1]}，{other_dem_stats['min']}–{other_dem_stats['max']} m，均值 {other_dem_stats['mean']} m（仅对照，非本航片成果）",
        '',
        '## 步骤 6 失败判断与降级路径',
        '',
        '- 见 outputs/odm_plan.md 第 5 节：先读日志 → 判断样本/覆盖/纹理/模糊/无 GCP → 先核对重叠再降 pc-quality/feature-quality → 本机替代验证。',
        '',
    ]
    du.write_text(OUT / 'qc_report.md', '\n'.join(qc_md))
    du.write_json(OUT / 'qc_report.json', {'inventory': qc, 'hash': hash_check, 'flight_geometry': flight,
                                           'boundary': boundary, 'odm': odm, 'validation': validation})

    # ---------- 出图 ----------
    plt, font = du.setup_matplotlib()
    lat0 = np.radians(float(inv['lat'].mean())); lon0 = np.radians(float(inv['lon'].mean()))
    x = (np.radians(inv['lon'].to_numpy()) - lon0) * EARTH_R * np.cos(lat0)
    y = (np.radians(inv['lat'].to_numpy()) - lat0) * EARTH_R
    fig = plt.figure(figsize=(12.8, 7.4))
    gs = fig.add_gridspec(2, 2, hspace=0.42, wspace=0.25)
    ax = fig.add_subplot(gs[0, 0])
    ax.plot(x, y, color='#94a3b8', linewidth=1.2, zorder=1)
    sc = ax.scatter(x, y, c=np.arange(len(x)), cmap='viridis', s=42, edgecolor='white', linewidth=0.6, zorder=3)
    for i, (xi, yi) in enumerate(zip(x, y)):
        ax.annotate(str(i + 18), (xi, yi), xytext=(4, 4), textcoords='offset points', fontsize=7, color='#334155')
    ax.set_aspect('equal')
    ax.set_title('航线与像主点轨迹（18 张，相对米坐标）', fontsize=11)
    ax.set_xlabel('相对东向（m）'); ax.set_ylabel('相对北向（m）')
    ax.grid(alpha=0.25, linestyle=':')
    fig.colorbar(sc, ax=ax, fraction=0.035, pad=0.02).set_label('照片序号', fontsize=8)

    axa = fig.add_subplot(gs[0, 1])
    idx = np.arange(18, 36)
    axa.plot(idx, inv['alt_m'], marker='o', markersize=4.5, color='#2563eb', linewidth=1.3)
    axa.fill_between(idx, inv['alt_m'], 198.2, color='#bfdbfe', alpha=0.35)
    axa.set_ylim(198.2, 198.85)
    axa.set_title(f'相机高度读数（alt_m）：{flight["alt_min_m"]}–{flight["alt_max_m"]} m，波动 {flight["alt_range_m"]} m', fontsize=10.5)
    axa.set_xlabel('照片编号（DJI_00xx）'); axa.set_ylabel('EXIF 高度（m）')
    axa.grid(alpha=0.25, linestyle=':')
    axa.text(0.98, 0.05, '是相机高度读数，非相对航高', transform=axa.transAxes, ha='right', fontsize=8.3, color='#1e40af',
             bbox=dict(boxstyle='round,pad=0.3', facecolor='#eff6ff', edgecolor='#93c5fd'))

    axs = fig.add_subplot(gs[1, 0])
    seg = np.arange(1, 18)
    bars = axs.bar(seg, dist, color=['#dc2626' if d > 20 else '#60a5fa' for d in dist])
    axs.axhline(15.03, color='#111827', linestyle='--', linewidth=1.1, label='均值 15.03 m')
    axs.set_title(f'相邻间距：mean {flight["spacing_mean_m"]} m，range {flight["spacing_range_m"]} m，total {flight["spacing_total_m"]} m', fontsize=10.5)
    axs.set_xlabel('段（DJI_00xx → 下一张）'); axs.set_ylabel('间距（m）')
    axs.set_xticks(seg); axs.set_xticklabels([str(17 + i) for i in seg], fontsize=7)
    axs.set_ylim(0, 30)
    for b, v in zip(bars, dist):
        if v > 20:
            axs.text(b.get_x() + b.get_width() / 2, v + 0.8, f'{v:.2f}', ha='center', fontsize=7.5, color='#b91c1c')
    axs.legend(fontsize=8, loc='upper right')

    axg = fig.add_subplot(gs[1, 1])
    pad = 12
    xmin, xmax = x.min() - pad, x.max() + pad
    ymin, ymax = y.min() - pad, y.max() + pad
    axg.scatter(x, y, color='#94a3b8', s=18, label='18 张像主点')
    axg.plot([xmin, xmax, xmax, xmin, xmin], [ymin, ymin, ymax, ymax, ymin], color='#0f766e', linestyle='--', linewidth=1.2,
             label='建议测区边界')
    gcp_pts = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), ((xmin + xmax) / 2, (ymin + ymax) / 2)]
    labels = ['GCP1', 'GCP2', 'GCP3', 'GCP4', 'GCP5（中心/检核）']
    for (gx, gy), lb in zip(gcp_pts, labels):
        axg.scatter([gx], [gy], marker='^', s=110, facecolor='none', edgecolor='#dc2626', linewidth=1.6, zorder=5)
        axg.annotate(lb, (gx, gy), xytext=(5, 5), textcoords='offset points', fontsize=7.5, color='#991b1b')
    axg.set_aspect('equal')
    axg.set_xlim(xmin - 18, xmax + 18); axg.set_ylim(ymin - 18, ymax + 18)
    axg.set_title('GCP 布设示意（建议，本数据无 GCP）', fontsize=10.5)
    axg.set_xlabel('相对东向（m）'); axg.set_ylabel('相对北向（m）')
    axg.grid(alpha=0.25, linestyle=':')
    axg.legend(loc='lower right', fontsize=7.5, framealpha=0.92)
    du.add_figure_note(fig, '数据：pierotofy/drone_dataset_brighton_beach 18 张教学子集（仓库 BSD-2-Clause，图片未单列许可）· 高度为 EXIF 相机高度读数 · 间距按 6371 km 球面近似 · 本示例制图',
                       y=-0.01)
    du.save_fig(fig, OUT / 'flight_geometry.png', dpi=125)

    # 图 2：不依赖 ODM 的替代验证（明确非本航片成果）
    ds_cd = gdal.Open(str(CD_DEM)); cd_arr = ds_cd.ReadAsArray().astype('float32'); cd_nd = ds_cd.GetRasterBand(1).GetNoDataValue()
    if cd_nd is not None:
        cd_arr[cd_arr == cd_nd] = np.nan
    ds_ld = gdal.Open(str(LIDAR_DEM)); ld_arr = ds_ld.ReadAsArray().astype('float32'); ld_nd = ds_ld.GetRasterBand(1).GetNoDataValue()
    if ld_nd is not None:
        ld_arr[ld_arr == ld_nd] = np.nan
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.0))
    ax = axes[0]
    step = 2
    im = ax.imshow(cd_arr[::step, ::step], cmap='terrain', vmin=480, vmax=550)
    ax.set_title('成都地形 DEM（1640×1290，10 m，EPSG:32648）\n仅作“非无人机 DSM”对照：Mapzen/SRTMGL1', fontsize=10.5)
    ax.set_xlabel('列（降采样显示）'); ax.set_ylabel('行（降采样显示）')
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02); cb.set_label('高程（m）', fontsize=8.5)
    ax.text(0.02, 0.04, '不是本次 18 张照片的 DSM\n不是 ODM 重建成果', transform=ax.transAxes, fontsize=8.5, color='#991b1b',
            bbox=dict(boxstyle='round,pad=0.35', facecolor='#fef2f2', edgecolor='#fca5a5', alpha=0.94))

    ax = axes[1]
    im2 = ax.imshow(ld_arr, cmap='viridis', vmin=108, vmax=119)
    ax.set_title('USGS 3DEP 马里兰 LiDAR DEM（191×196，2 m，EPSG:3857）\n仅作“点云→DEM”链路对照，非本航片、非成都', fontsize=10.5)
    ax.set_xlabel('列（像元）'); ax.set_ylabel('行（像元）')
    cb = fig.colorbar(im2, ax=ax, fraction=0.04, pad=0.02); cb.set_label('高程（m，NoData=-9999）', fontsize=8.5)
    ax.text(0.02, 0.04, f"有效像元 {lidar_dem_stats['valid_pixels']:,}/{lidar_dem_stats['total_pixels']:,}\n（{lidar_dem_stats['valid_fraction_pct']}%）；均值 {lidar_dem_stats['mean']} m",
            transform=ax.transAxes, fontsize=8.5, color='#1e3a8a',
            bbox=dict(boxstyle='round,pad=0.35', facecolor='#eff6ff', edgecolor='#93c5fd', alpha=0.94))
    du.add_figure_note(fig, '数据：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0，成都）· USGS 3DEP（公有领域，MD_PotomacP2_TB_2021）· 两图均非本次 18 张照片的无人机重建成果 · 本示例制图', y=-0.02)
    du.save_fig(fig, OUT / 'dem_lidar_validation.png', dpi=125)

    summary = {
        'episode': '1-18',
        'title': '无人机航测：从照片到正射与点云',
        'inventory_qc': {k: qc[k] for k in ['inventory_rows', 'directory_jpg_count', 'inventory_matches_dir', 'gps_ok_width_height_groups', 'gps_ok_all_yes', 'bytes_sum', 'width_unique', 'height_unique']},
        'hash_check': {k: hash_check[k] for k in ['all_match', 'mismatch_count', 'DJI_0018_sha256']},
        'flight_geometry': flight,
        'exif_alt_crosscheck': {'exif_alt_m': exif_alt, 'inventory_alt_m': float(inv['alt_m'].iloc[0])},
        'boundary': boundary,
        'odm': {k: odm[k] for k in ['executed', 'docker_available', 'reason', 'command', 'project_path', 'dataset_name', 'images_count', 'expected_outputs_if_success', 'caveats']},
        'validation': {
            'dem_chengdu_30m': cd_stats,
            'lidar_plot_laz': lidar_summary,
            'lidar_dem': lidar_dem_stats,
            'disclaimer': '均非本次 18 张照片的无人机成果',
        },
        'figures': ['outputs/flight_geometry.png', 'outputs/dem_lidar_validation.png'],
        'outputs': ['outputs/summary.json', 'outputs/qc_report.md', 'outputs/qc_report.json', 'outputs/odm_plan.md',
                    'outputs/odm_readiness.json', 'outputs/validation_stats.json', 'outputs/flight_geometry.png',
                    'outputs/dem_lidar_validation.png'],
        'checks_passed': True,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(f'完成 1-18：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
