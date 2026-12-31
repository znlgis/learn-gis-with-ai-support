# -*- coding: utf-8 -*-
"""1-17｜一张照片怎么变成地图？摄影测量基础

从仓库根运行：python 示例/第一季/1-17/run.py
读取 Brighton Beach 18 张教学子集与 LiDAR 对照数据，复现清单/哈希/EXIF、相邻间距与
“带假设”的重叠估算，输出接触表、几何图与摄影测量示意图；ODM 重建仅提供预演脚本，不在本机执行。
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
from PIL.ExifTags import TAGS  # noqa: E402

OUT = du.ensure_dir(EP_DIR / 'outputs')
CONFIG_DIR = du.ensure_dir(EP_DIR / 'config')
OPS_DIR = du.ensure_dir(EP_DIR / 'ops')
DRONE = du.data_path('06_点云与无人机')
IMG_DIR = DRONE / 'images'
INV = DRONE / 'image_inventory.csv'
LAZ = DRONE / 'lidar_plot.laz'
LAZ_RAW = DRONE / 'lidar_plot_raw.laz'
LICENSE = DRONE / 'LICENSE_brighton_beach_BSD-2-Clause.txt'

EARTH_R = 6371000.0
FOV_ASSUMED = 80.0       # 假设航向视场角（非实测）
H_ASSUMED = 198.55       # 假设相对航高/相机离地高（取 alt 均值，仅示例；数据无地面高程）
EXPECTED_SHA_DJI0018 = '3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C'


def dms_to_dd(dms, ref):
    d = float(dms[0]); m = float(dms[1]); s = float(dms[2])
    val = d + m / 60.0 + s / 3600.0
    if str(ref).strip().upper().startswith('S') or str(ref).strip().upper().startswith('W'):
        val = -val
    return val


def clean(s):
    return str(s).replace('\x00', '').strip()


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-17 摄影测量基础 ==')
    inv = pd.read_csv(INV)
    jpgs = sorted(p for p in IMG_DIR.iterdir() if p.is_file() and p.suffix.lower() in ('.jpg', '.jpeg'))
    jpg_names = [p.name for p in jpgs]

    # ---------- 步骤 1：清单与 18 张照片 ----------
    group = inv.groupby(['gps_ok', 'width', 'height']).size().reset_index(name='count')
    inv_check = {
        'rows': int(len(inv)),
        'first_four_rows': inv.head(4).to_dict(orient='records'),
        'columns': inv.columns.tolist(),
        'group_gps_ok_width_height': [
            {'gps_ok': bool(r['gps_ok']) if str(r['gps_ok']).lower() in ('true', 'false') else str(r['gps_ok']),
             'width': int(r['width']), 'height': int(r['height']), 'count': int(r['count'])}
            for _, r in group.iterrows()
        ],
        'jpg_files_in_dir': len(jpgs),
        'bytes_sum': int(inv['bytes'].sum()),
        'width_unique': sorted(int(v) for v in inv['width'].unique()),
        'height_unique': sorted(int(v) for v in inv['height'].unique()),
        'gps_ok_all_yes': bool((inv['gps_ok'].astype(str).str.lower() == 'yes').all()),
        'filename_sequence': [inv['filename'].iloc[0], inv['filename'].iloc[-1]],
        'inventory_matches_dir': sorted(inv['filename'].tolist()) == sorted(jpg_names),
        'note': '18 张为原仓库 77 张全量中的连续教学子集，不是完整航带',
    }
    du.check(inv_check['rows'] == 18 and inv_check['jpg_files_in_dir'] == 18 and inv_check['inventory_matches_dir'],
             f"清单 18 行 = 图片 18 张，文件名一一对应")
    du.check(inv_check['group_gps_ok_width_height'] == [{'gps_ok': 'yes', 'width': 1600, 'height': 900, 'count': 18}],
             f"分组 = {inv_check['group_gps_ok_width_height']}")
    du.check(inv_check['bytes_sum'] == 10263338, f"bytes 合计 = {inv_check['bytes_sum']}")
    print('步骤1 清单:', {k: inv_check[k] for k in ['rows', 'jpg_files_in_dir', 'bytes_sum', 'width_unique', 'height_unique', 'gps_ok_all_yes']})

    # ---------- 步骤 2：哈希校验与 EXIF ----------
    hashes = {}
    hash_mismatch = []
    for _, r in inv.iterrows():
        p = IMG_DIR / r['filename']
        h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        hashes[r['filename']] = h
        if h != str(r['sha256']).upper() or p.stat().st_size != int(r['bytes']):
            hash_mismatch.append(r['filename'])
    dji0018_hash = hashes['DJI_0018.JPG']
    du.check(dji0018_hash == EXPECTED_SHA_DJI0018, f"DJI_0018.JPG SHA256 = {dji0018_hash}")
    du.check(not hash_mismatch, f"18 张哈希与 bytes 全部与清单一致（不匹配 {len(hash_mismatch)}）")

    im = Image.open(IMG_DIR / 'DJI_0018.JPG')
    ex = im.getexif()
    exif_simple = {TAGS.get(k, k): clean(v) for k, v in ex.items() if TAGS.get(k, k) in ('Make', 'Model', 'DateTime')}
    gps = ex.get_ifd(0x8825)
    exif_dji0018 = {
        'filename': 'DJI_0018.JPG',
        'size': [int(im.size[0]), int(im.size[1])],
        'make': exif_simple.get('Make'), 'model': exif_simple.get('Model'), 'datetime': exif_simple.get('DateTime'),
        'gps_lat_dms': [float(x) for x in gps.get(2)],
        'gps_lon_dms': [float(x) for x in gps.get(4)],
        'gps_lat_ref': str(gps.get(1)), 'gps_lon_ref': str(gps.get(3)),
        'gps_alt': float(gps.get(6)),
        'lat_dd': round(dms_to_dd(gps.get(2), gps.get(1)), 6),
        'lon_dd': round(dms_to_dd(gps.get(4), gps.get(3)), 6),
    }
    inv_row = inv.loc[inv['filename'] == 'DJI_0018.JPG'].iloc[0]
    exif_dji0018['inventory_lat'] = float(inv_row['lat'])
    exif_dji0018['inventory_lon'] = float(inv_row['lon'])
    exif_dji0018['inventory_alt_m'] = float(inv_row['alt_m'])
    du.check(exif_dji0018['size'] == [1600, 900] and exif_dji0018['make'] == 'DJI' and exif_dji0018['model'] == 'FC300S',
             f"EXIF 尺寸/相机 = {exif_dji0018['size']} / {exif_dji0018['make']} {exif_dji0018['model']}")
    du.check(exif_dji0018['datetime'] == '2016:06:23 16:31:59', f"DateTime = {exif_dji0018['datetime']}")
    du.check(abs(exif_dji0018['lat_dd'] - exif_dji0018['inventory_lat']) < 1e-5
             and abs(exif_dji0018['lon_dd'] - exif_dji0018['inventory_lon']) < 1e-5
             and abs(exif_dji0018['gps_alt'] - exif_dji0018['inventory_alt_m']) < 0.02,
             f"EXIF GPS 换算 {exif_dji0018['lat_dd']}/{exif_dji0018['lon_dd']} 与清单一致")

    # 全 18 张 EXIF 读取（GPS、尺寸），与清单核对
    exif_all = []
    for _, r in inv.iterrows():
        p = IMG_DIR / r['filename']
        with Image.open(p) as imx:
            e = imx.getexif(); gx = e.get_ifd(0x8825)
            lat = dms_to_dd(gx.get(2), gx.get(1)); lon = dms_to_dd(gx.get(4), gx.get(3)); alt = float(gx.get(6))
            exif_all.append({'filename': r['filename'], 'size_ok': list(imx.size) == [int(r['width']), int(r['height'])],
                             'lat': round(lat, 6), 'lon': round(lon, 6), 'alt': round(alt, 3),
                             'gps_matches_inventory': abs(lat - r['lat']) < 1e-5 and abs(lon - r['lon']) < 1e-5 and abs(alt - r['alt_m']) < 0.02})
    du.check(all(x['size_ok'] and x['gps_matches_inventory'] for x in exif_all), '18 张尺寸与 EXIF GPS 全部与清单吻合')
    print('步骤2 哈希/EXIF:', {k: exif_dji0018[k] for k in ['size', 'make', 'model', 'datetime', 'gps_lat_dms', 'gps_lon_dms', 'gps_alt', 'lat_dd', 'lon_dd']}, '| hash:', dji0018_hash)

    # ---------- 步骤 3：相邻间距与重叠估算（带假设） ----------
    lat = np.radians(inv['lat'].to_numpy()); lon = np.radians(inv['lon'].to_numpy())
    dlat = np.diff(lat) * EARTH_R
    dlon = np.diff(lon) * EARTH_R * np.cos(lat[:-1])
    dist = np.hypot(dlat, dlon)
    spacing = {
        'segments': int(len(dist)),
        'mean_m': round(float(dist.mean()), 2),
        'min_m': round(float(dist.min()), 2),
        'max_m': round(float(dist.max()), 2),
        'total_m': round(float(dist.sum()), 1),
        'two_largest_gaps_m': [round(float(v), 2) for v in sorted(dist, reverse=True)[:4]],
        'method': '球面近似：dlat=R*Δφ，dlon=R*Δλ*cos(φ)，R=6371000 m（米级误差）',
    }
    du.check(spacing['mean_m'] == 15.03 and spacing['min_m'] == 13.43 and spacing['max_m'] == 25.86 and spacing['total_m'] == 255.6,
             f"间距 mean={spacing['mean_m']} min={spacing['min_m']} max={spacing['max_m']} total={spacing['total_m']}")
    du.check(abs(spacing['two_largest_gaps_m'][0] - 25.86) < 0.01 and abs(spacing['two_largest_gaps_m'][1] - 25.42) < 0.01,
             f"两段较大间距 = {spacing['two_largest_gaps_m'][:2]}")

    ground_width = 2 * H_ASSUMED * math.tan(math.radians(FOV_ASSUMED / 2))
    overlap = 100.0 * (1.0 - dist / ground_width)
    overlap_stats = {
        'assumptions': {'fov_deg': FOV_ASSUMED, 'height_m': H_ASSUMED, 'note': 'FOV 与 H 均为教学假设，不是实测相机参数；数据无地面高程/内参'},
        'ground_width_m': round(ground_width, 1),
        'mean_pct': round(float(overlap.mean()), 1),
        'min_pct': round(float(overlap.min()), 1),
        'max_pct': round(float(overlap.max()), 1),
        'formula': 'ground_width = 2 * H * tan(FOV/2); overlap% = (1 - spacing / ground_width) * 100',
    }
    du.check(overlap_stats['ground_width_m'] == 333.2 and overlap_stats['mean_pct'] == 95.5
             and overlap_stats['min_pct'] == 92.2 and overlap_stats['max_pct'] == 96.0,
             f"假设 FOV=80°/H=198.55m：W={overlap_stats['ground_width_m']} m，overlap mean/min/max = {overlap_stats['mean_pct']}/{overlap_stats['min_pct']}/{overlap_stats['max_pct']}%")
    spacing_rows = []
    for i in range(len(dist)):
        spacing_rows.append({
            'segment': f'{i+1:02d}', 'from_photo': inv['filename'].iloc[i], 'to_photo': inv['filename'].iloc[i + 1],
            'distance_m': round(float(dist[i]), 2),
            'assumed_ground_width_m': round(ground_width, 1),
            'assumed_overlap_pct': round(float(overlap[i]), 1),
        })
    du.write_csv(OUT / 'spacing.csv', spacing_rows)
    print('步骤3 间距:', spacing)
    print('步骤3 重叠估算（假设）:', overlap_stats)

    # ---------- 步骤 4：照片 / 边界 / LiDAR 对照 ----------
    minimal_rec = {
        'inventory_rows': int(len(inv)),
        'jpg_files': int(len(jpgs)),
        'lat_range': [float(inv['lat'].min()), float(inv['lat'].max())],
        'lon_range': [float(inv['lon'].min()), float(inv['lon'].max())],
        'alt_range': [float(inv['alt_m'].min()), float(inv['alt_m'].max())],
        'alt_mean_m': round(float(inv['alt_m'].mean()), 3),
        'all_gps_ok': bool(inv_check['gps_ok_all_yes']),
        'has_gcp_files': len(list(DRONE.rglob('*GCP*'))) + len(list(DRONE.rglob('*gcp*'))),
        'odm_outputs_present': len(list(DRONE.rglob('odm_*'))),
        'camera_intrinsics_fields': [c for c in inv.columns if any(k in c.lower() for k in ('focal', 'fov', 'sensor', 'gsd', 'intrinsic'))],
        'license_file': LICENSE.name,
        'license_bytes': LICENSE.stat().st_size,
    }
    du.check(minimal_rec['has_gcp_files'] == 0 and minimal_rec['odm_outputs_present'] == 0 and minimal_rec['camera_intrinsics_fields'] == [],
             '数据边界：无 GCP、无相机内参、无 ODM 重建产物')

    # LiDAR 对照（不同地点）
    pdal_summary = {'available': False}
    pdal_exe = shutil.which('pdal')
    if pdal_exe:
        proc = subprocess.run([pdal_exe, 'info', '--summary', str(LAZ)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if proc.returncode == 0:
            j = json.loads(proc.stdout)
            s = j['summary']; m = s['metadata']
            pdal_summary = {
                'available': True,
                'file': '数据/06_点云与无人机/lidar_plot.laz',
                'pdal_version': j.get('pdal_version'),
                'count': int(m.get('count')),
                'bounds': {k: round(float(v), 2) for k, v in s['bounds'].items()},
                'crs': 'EPSG:3857' if 'Pseudo-Mercator' in (m.get('comp_spatialreference') or m.get('spatialreference') or '') else (m.get('comp_spatialreference') or '')[:80],
                'dataformat_id': m.get('dataformat_id'),
                'compressed': m.get('compressed'),
                'is_from_these_photos': False,
                'is_chengdu': False,
                'note': 'USGS 3DEP 马里兰 Poolesville 附近小样区（非本航片重建、非成都）',
            }
            du.check(pdal_summary['count'] == 782682 and pdal_summary['dataformat_id'] == 7
                     and abs(pdal_summary['bounds']['minz'] - 104.16) < 0.01 and abs(pdal_summary['bounds']['maxz'] - 294.72) < 0.01,
                     f"LiDAR 对照 count={pdal_summary['count']} fmt={pdal_summary['dataformat_id']} Z={pdal_summary['bounds']['minz']}–{pdal_summary['bounds']['maxz']}")
        else:
            pdal_summary = {'available': False, 'error': proc.stderr[:200]}
    du.write_json(OUT / 'lidar_summary.json', pdal_summary)
    print('步骤4 LiDAR 对照:', {k: pdal_summary.get(k) for k in ['available', 'count', 'crs', 'dataformat_id', 'bounds', 'is_from_these_photos']})

    # ---------- 步骤 5：ODM 预演配置（不执行） ----------
    odm_plan = {
        'executed': False,
        'reason': '环境前提：本机未安装 Docker / OpenDroneMap，未运行重建，也不声称已生成正射/DSM',
        'input_dir': '数据/06_点云与无人机/images/（18 张 JPG，需直接位于数据集目录 images/ 下）',
        'docker_check': 'docker --version',
        'command': 'docker run --rm -v "<abs>/数据/06_点云与无人机:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4',
        'expected_outputs_if_success': ['odm_orthophoto/odm_orthophoto.tif', 'odm_dem/dsm.tif', 'odm_dem/dtm.tif', 'odm_georeferencing/odm_georeferenced_model.laz', 'odm_texturing/odm_textured_model_geo.obj'],
        'caveats': ['仅 18 张连续子集、无 GCP/RTK、无相机内参表', '不保证空三成功；可能失败或只得到局部模型', '若失败先查覆盖/重叠，再降低 pc-quality/feature-quality，不建议直接调高参数'],
        'preview_script': 'ops/odm_brighton.ps1',
        'license_note': 'Brighton Beach 仓库 BSD-2-Clause；图片未单列许可，仅课程教学使用',
    }
    du.write_json(OUT / 'odm_plan.json', odm_plan)

    # ---------- 出图 ----------
    plt, font = du.setup_matplotlib()
    # 图 A：照片中心几何 + 间距 + 假设重叠
    lat0 = np.radians(float(inv['lat'].mean())); lon0 = np.radians(float(inv['lon'].mean()))
    x = (np.radians(inv['lon'].to_numpy()) - lon0) * EARTH_R * np.cos(lat0)
    y = (np.radians(inv['lat'].to_numpy()) - lat0) * EARTH_R
    fig = plt.figure(figsize=(12.8, 7.0))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.08, 1.0], height_ratios=[1.0, 1.0], hspace=0.38, wspace=0.24)
    ax = fig.add_subplot(gs[:, 0])
    ax.plot(x, y, color='#94a3b8', linewidth=1.1, zorder=1)
    sc = ax.scatter(x, y, c=np.arange(len(x)), cmap='viridis', s=46, zorder=3, edgecolor='white', linewidth=0.6)
    for i, (xi, yi) in enumerate(zip(x, y)):
        ax.annotate(str(i + 18), (xi, yi), xytext=(4, 4), textcoords='offset points', fontsize=7.3, color='#334155')
    idx_big = [int(np.argmax(dist)), int(np.argsort(dist)[-2])]
    for i in idx_big:
        ax.annotate(f'{dist[i]:.2f} m', ((x[i] + x[i + 1]) / 2, (y[i] + y[i + 1]) / 2), xytext=(8, -14),
                    textcoords='offset points', fontsize=8, color='#b91c1c',
                    arrowprops=dict(arrowstyle='->', color='#b91c1c', lw=0.8),
                    bbox=dict(boxstyle='round,pad=0.2', facecolor='#fef2f2', edgecolor='#fca5a5', alpha=0.92))
    ax.set_aspect('equal')
    ax.set_xlabel('相对东向距离（m，球面近似）'); ax.set_ylabel('相对北向距离（m）')
    ax.set_title('Brighton Beach 18 张航片像主点轨迹（编号 DJI_0018–DJI_0035；标注两段较大间距）', fontsize=11.5)
    ax.grid(alpha=0.25, linestyle=':')
    cb = fig.colorbar(sc, ax=ax, fraction=0.02, pad=0.01)
    cb.set_label('照片序号', fontsize=8)

    ax1 = fig.add_subplot(gs[0, 1])
    seg = np.arange(1, len(dist) + 1)
    colors = ['#dc2626' if d > 20 else '#60a5fa' for d in dist]
    bars = ax1.bar(seg, dist, color=colors)
    ax1.axhline(15.03, color='#111827', linestyle='--', linewidth=1.2, label='均值 15.03 m')
    ax1.set_title('相邻像主点间距（17 段，合计 255.6 m）', fontsize=10.5)
    ax1.set_xlabel('段（DJI_00xx → 下一张）'); ax1.set_ylabel('间距（m）')
    ax1.set_xticks(seg); ax1.set_xticklabels([f'{17+i}' for i in seg], fontsize=7.5)
    ax1.set_ylim(0, 30)
    for b, v in zip(bars, dist):
        if v > 20:
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.8, f'{v:.2f}', ha='center', fontsize=7.5, color='#b91c1c')
    ax1.legend(fontsize=8, loc='upper right')

    ax2 = fig.add_subplot(gs[1, 1])
    ax2.plot(seg, overlap, marker='o', markersize=3.5, color='#16a34a', linewidth=1.2)
    ax2.axhline(95.5, color='#111827', linestyle='--', linewidth=1.2, label='均值 95.5%')
    ax2.axhline(92.2, color='#dc2626', linestyle=':', linewidth=1.2, label='最小 92.2%')
    ax2.set_title('重叠估算（假设 FOV=80°、H=198.55 m → W=333.2 m）', fontsize=10.5)
    ax2.set_xlabel('段'); ax2.set_ylabel('估算重叠率（%）')
    ax2.set_xticks(seg); ax2.set_xticklabels([f'{17+i}' for i in seg], fontsize=7.5)
    ax2.set_ylim(88, 99)
    ax2.legend(fontsize=8, loc='lower right')
    ax2.text(0.02, 0.04, '假设值，非实测；无地面高程/内参', transform=ax2.transAxes, fontsize=8, color='#b45309',
             bbox=dict(boxstyle='round,pad=0.3', facecolor='#fffbeb', edgecolor='#fde68a'))
    du.add_figure_note(fig, '数据：pierotofy/drone_dataset_brighton_beach 18 张教学子集（仓库 BSD-2-Clause，图片未单列许可）· 间距按 6371 km 球面近似 · 整数编号为 DJI_00xx 后两位 · 本示例制图', y=-0.01)
    du.save_fig(fig, OUT / 'photo_geometry.png', dpi=125)

    # 图 B：从照片到正射/DSM 图解
    fig, ax = plt.subplots(figsize=(10.4, 5.4))
    ax.set_xlim(-0.8, 11.2); ax.set_ylim(-0.9, 6.5); ax.axis('off')
    ground_y = 0.6
    ax.fill_between([-0.5, 10.8], -0.5, ground_y, color='#d6d3d1', alpha=0.75)
    ax.plot([-0.5, 10.8], [ground_y, ground_y], color='#57534e', linewidth=1.5)
    H = 3.9
    cam_stations = [(2.2, '相机 1（左）'), (7.6, '相机 2（右）')]
    for cx, lab in cam_stations:
        ax.plot([cx, cx], [ground_y, ground_y + H], color='#94a3b8', linestyle=':', linewidth=1.0)
        ax.plot(cx, ground_y + H, marker='o', markersize=9, color='#2563eb', zorder=5)
        # 像平面
        ax.plot([cx - 0.16, cx + 0.16], [ground_y + H - 0.15, ground_y + H + 0.15], color='#dc2626', linewidth=3.0)
    ax.text(2.2 - 0.28, ground_y + H + 0.12, '像平面', ha='right', fontsize=8, color='#b91c1c')
    ax.text(7.6 + 0.28, ground_y + H + 0.12, '像平面', ha='left', fontsize=8, color='#b91c1c')
    ax.text(2.2, ground_y + H - 0.42, '相机 1 / 光心 O1', ha='center', fontsize=8.5, color='#1d4ed8')
    ax.text(7.6, ground_y + H - 0.42, '相机 2 / 光心 O2', ha='center', fontsize=8.5, color='#1d4ed8')
    gx = 4.9
    ax.plot(gx, ground_y, marker='*', markersize=16, color='#f59e0b', markeredgecolor='#78350f', zorder=6)
    ax.text(gx, ground_y - 0.32, '地面点 P', ha='center', fontsize=9, color='#78350f')
    for cx, _ in cam_stations:
        ax.plot([cx, gx], [ground_y + H, ground_y], color='#16a34a', linewidth=1.0, alpha=0.8)
        ax.plot([cx, gx], [ground_y + H, ground_y], color='#16a34a', linewidth=1.0, alpha=0.8)
    # 基线
    ax.annotate('', xy=(7.6, ground_y + H + 0.62), xytext=(2.2, ground_y + H + 0.62),
                arrowprops=dict(arrowstyle='<->', color='#111827', lw=1.4))
    ax.text((2.2 + 7.6) / 2, ground_y + H + 0.76, '基线 B（两摄站间距，航向）', ha='center', fontsize=9, color='#111827')
    # 航高
    ax.annotate('', xy=(0.55, ground_y + H), xytext=(0.55, ground_y),
                arrowprops=dict(arrowstyle='<->', color='#7c3aed', lw=1.4))
    ax.text(0.15, ground_y + H / 2, '航高 H（相对地面）', rotation=90, va='center', ha='center', fontsize=9, color='#6d28d9')
    ax.text(8.6, ground_y + H / 2, '立体像对 → 连接点匹配 → 空三 →\n稠密匹配 → 点云 → DSM/DTM → 正射', fontsize=9,
            bbox=dict(boxstyle='round,pad=0.45', facecolor='#eff6ff', edgecolor='#93c5fd'))
    ax.text(0.1, 6.28, '从照片到正射/DSM：摄影测量几何示意（非按比例）', fontsize=13, fontweight='bold')
    ax.text(0.1, 5.92, 'GSD ≈ 像元尺寸 × H / 焦距；本数据无相机内参/地面高程，FOV 与 H 只能作假设示例。', fontsize=9, color='#475569')
    du.add_figure_note(fig, '自制教学示意图，非真实数据图 · 对应 1-17 作业“摄影测量图解”（需标出像平面、光心、地面点、基线、航高）', y=-0.01)
    du.save_fig(fig, OUT / 'photogrammetry_diagram.png', dpi=130)

    # 图 C：18 张接触表
    cols, rows_n = 6, 3
    tw, th = 240, 135
    sheet = Image.new('RGB', (cols * tw, rows_n * (th + 22) + 48), (255, 255, 255))
    from PIL import ImageDraw
    drw = ImageDraw.Draw(sheet)
    drw.text((10, 10), 'Brighton Beach 18-image subset contact sheet (1600x900, no GCP/RTK, educational use only)', fill=(17, 24, 39))
    for i, name in enumerate(inv['filename'].tolist()):
        c, r = i % cols, i // cols
        with Image.open(IMG_DIR / name) as pim:
            thumb = pim.convert('RGB').resize((tw, th), Image.LANCZOS)
        sheet.paste(thumb, (c * tw, 42 + r * (th + 22)))
        drw.text((c * tw + 4, 42 + r * (th + 22) + th + 3), f'{name}  [{i + 1}/18]', fill=(51, 65, 85))
    drw.text((10, sheet.height - 16), 'Source: pierotofy/drone_dataset_brighton_beach (18-image subset) · repo BSD-2-Clause · images not separately licensed · educational use only',
             fill=(71, 85, 105))
    sheet.save(OUT / 'photo_contact_sheet.png', optimize=True)

    # ---------- 结果文本与 summary ----------
    results_md = [
        '# 1-17 摄影测量基础实测结果',
        '',
        '## 步骤 1 清单与照片',
        '',
        f"- 清单 {inv_check['rows']} 行，images/ 下 JPG {inv_check['jpg_files_in_dir']} 张，文件名一一对应；分组：{inv_check['group_gps_ok_width_height']}；bytes 合计 {inv_check['bytes_sum']:,}（约 {inv_check['bytes_sum']/1048576:.1f} MB）",
        f"- 序列：{inv_check['filename_sequence'][0]} – {inv_check['filename_sequence'][1]}（连续教学子集，非 77 张全量）",
        '',
        '## 步骤 2 哈希与 EXIF',
        '',
        f"- DJI_0018.JPG SHA256 = {dji0018_hash}（与清单一致）；18 张哈希/大小全部匹配（不匹配 {len(hash_mismatch)}）",
        f"- 尺寸 {exif_dji0018['size']}；Make {exif_dji0018['make']}；Model {exif_dji0018['model']}；DateTime {exif_dji0018['datetime']}",
        f"- GPS：纬度 DMS {exif_dji0018['gps_lat_dms']} {exif_dji0018['gps_lat_ref']} → {exif_dji0018['lat_dd']}°；经度 DMS {exif_dji0018['gps_lon_dms']} {exif_dji0018['gps_lon_ref']} → {exif_dji0018['lon_dd']}°；Alt {exif_dji0018['gps_alt']} m（清单 alt_m {exif_dji0018['inventory_alt_m']}）",
        '- 18 张 EXIF 尺寸与 GPS 全部与清单吻合；EXIF 高度是相机高度读数，不是相对航高',
        '',
        '## 步骤 3 间距与重叠估算',
        '',
        f"- 17 段间距：均值 {spacing['mean_m']} m，最小 {spacing['min_m']} m，最大 {spacing['max_m']} m，总路径 {spacing['total_m']} m；较大两段 {spacing['two_largest_gaps_m'][:2]} m",
        f"- 假设 FOV={FOV_ASSUMED}°、H={H_ASSUMED} m：地面覆盖宽度 W={overlap_stats['ground_width_m']} m；估算重叠率 均值 {overlap_stats['mean_pct']}%、最小 {overlap_stats['min_pct']}%、最大 {overlap_stats['max_pct']}%",
        '- 上述 FOV/H/重叠率为带假设的教学示例，不是实测相机参数，也不能据此承诺完整航带重叠或正射精度；逐段值见 outputs/spacing.csv',
        '',
        '## 步骤 4 照片与 LiDAR 对照',
        '',
        f"- 接触表 outputs/photo_contact_sheet.png（18 张）；数据边界：GCP 文件 {minimal_rec['has_gcp_files']} 个、ODM 产物 {minimal_rec['odm_outputs_present']} 个、相机内参字段 {minimal_rec['camera_intrinsics_fields']}",
        f"- LiDAR 对照（{pdal_summary.get('file')}）：count {pdal_summary.get('count')}；Z {pdal_summary.get('bounds', {}).get('minz')}–{pdal_summary.get('bounds', {}).get('maxz')} m；CRS {pdal_summary.get('crs')}；dataformat_id {pdal_summary.get('dataformat_id')}；compressed {pdal_summary.get('compressed')}",
        '- 该 LiDAR 为 USGS 3DEP 马里兰小样区（约 −77.93°E、39.61°N），不是本 18 张航片的重建结果，也不是成都',
        '',
        '## 步骤 5 ODM 重建与空三软件（环境前提，未在本机实跑）',
        '',
        '- 本机无 Docker / ODM，未运行重建，未生成正射或 DSM；预演脚本 ops/odm_brighton.ps1，配置说明 outputs/odm_plan.json',
        '- 18 张连续子集、无 GCP/RTK、无内参，不保证空三成功；若失败先核对覆盖与重叠，再降低参数，不应调高参数硬跑',
        '',
    ]
    du.write_text(OUT / 'results.md', '\n'.join(results_md))

    qc_out = {
        'inventory': inv_check,
        'hash': {'DJI_0018_sha256': dji0018_hash, 'all_18_match_inventory': len(hash_mismatch) == 0, 'mismatches': hash_mismatch},
        'exif': {'DJI_0018': exif_dji0018, 'all_18': exif_all},
        'spacing': spacing,
        'overlap_assumption': overlap_stats,
        'data_boundaries': minimal_rec,
        'lidar_reference': pdal_summary,
        'odm': {'executed': False, 'preview_script': 'ops/odm_brighton.ps1', 'plan': 'outputs/odm_plan.json'},
    }
    du.write_json(OUT / 'inventory_qc.json', qc_out)

    summary = {
        'episode': '1-17',
        'title': '一张照片怎么变成地图？摄影测量基础',
        'inventory': {k: inv_check[k] for k in ['rows', 'jpg_files_in_dir', 'bytes_sum', 'width_unique', 'height_unique', 'gps_ok_all_yes', 'filename_sequence']},
        'hash': qc_out['hash'],
        'exif_DJI_0018': exif_dji0018,
        'spacing': spacing,
        'overlap_assumption': overlap_stats,
        'data_boundaries': minimal_rec,
        'lidar_reference': pdal_summary,
        'odm': {'executed': False, 'reason': odm_plan['reason'], 'preview_script': 'ops/odm_brighton.ps1'},
        'figures': ['outputs/photo_geometry.png', 'outputs/photogrammetry_diagram.png', 'outputs/photo_contact_sheet.png'],
        'outputs': ['outputs/summary.json', 'outputs/results.md', 'outputs/inventory_qc.json', 'outputs/spacing.csv',
                    'outputs/lidar_summary.json', 'outputs/odm_plan.json', 'outputs/photo_geometry.png',
                    'outputs/photogrammetry_diagram.png', 'outputs/photo_contact_sheet.png'],
        'checks_passed': True,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(f'完成 1-17：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
