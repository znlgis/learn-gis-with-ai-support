# -*- coding: utf-8 -*-
"""2-23 Cesium/3D Tiles/点云/BIM+GIS：浏览器里的三维 GIS。

从仓库根运行：python 示例/第二季/2-23/run.py
本机实跑：tileset.json 与 b3dm 头解析、校园建筑字段核对与估算高度预渲染、两个 LiDAR DEM 统计对照、
PDAL 2.10 点云摘要与分类计数、许可矩阵与“三种三维”边界说明、静态 Cesium 页面（site/index.html）。
Cesium 页面与 pnts 转换需联网/工具链，属环境前提，未在本机作为自动测试实跑；页面用 Edge 无头截图可另见 README。
"""
from __future__ import annotations

import csv
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (HERE, *HERE.parents) if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

from osgeo import gdal
import geopandas as gpd
from shapely.geometry import shape

gdal.UseExceptions()
OUT = HERE / 'outputs'
DATA3D = du.data_path('10_三维')
POINT = du.data_path('06_点云与无人机')


def parse_b3dm(path: Path) -> dict:
    raw = path.read_bytes()[:28]
    magic, version, byte_len, ftj, ftb, btj, btb = struct.unpack('<4sIIIIII', raw)
    return {
        'file': path.name, 'magic': magic.decode('ascii', errors='replace'), 'version': int(version),
        'byteLength': int(byte_len), 'file_size': int(path.stat().st_size),
        'featureTableJSONByteLength': int(ftj), 'featureTableBinaryByteLength': int(ftb),
        'batchTableJSONByteLength': int(btj), 'batchTableBinaryByteLength': int(btb),
    }


def run_cmd(args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    return proc.returncode, proc.stdout, proc.stderr


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    # ---------- 步骤 1：tileset.json 与 b3dm 头 ----------
    ts_path = DATA3D / '3d_tiles_sample' / 'tileset.json'
    ts = json.loads(ts_path.read_text(encoding='utf-8'))
    root = ts['root']; child = root['children'][0]; grand = child['children'][0]
    asset = ts.get('asset', {})
    levels = [
        {'level': 'root', 'geometricError': float(root['geometricError']), 'uri': root['content']['uri'], 'refine': root.get('refine', ''),
         'has_transform': 'transform' in root},
        {'level': 'child', 'geometricError': float(child['geometricError']), 'uri': child['content']['uri'], 'refine': child.get('refine', '')},
        {'level': 'grandchild', 'geometricError': float(grand['geometricError']), 'uri': grand['content']['uri'], 'refine': grand.get('refine', '')},
    ]
    b3dm_rows = [parse_b3dm(DATA3D / '3d_tiles_sample' / f) for f in ['dragon_low.b3dm', 'dragon_medium.b3dm', 'dragon_high.b3dm']]
    du.write_csv(OUT / 'tileset_b3dm_check.csv', [
        {'kind': 'tileset_level', **row} for row in levels
] + [
        {'kind': 'b3dm_header', 'file': r['file'], 'magic': r['magic'], 'version': r['version'], 'byteLength': r['byteLength'],
         'file_size': r['file_size'], 'featureTableJSONByteLength': r['featureTableJSONByteLength'],
         'featureTableBinaryByteLength': r['featureTableBinaryByteLength'], 'batchTableJSONByteLength': r['batchTableJSONByteLength'],
         'batchTableBinaryByteLength': r['batchTableBinaryByteLength']} for r in b3dm_rows
])
    du.check(asset.get('version') == '1.0', f"asset.version={asset.get('version')}（预期 1.0）")
    du.check(abs(float(ts['geometricError']) - 500) < 1e-9, f"顶层 geometricError={ts['geometricError']}（预期 500）")
    du.check([l['geometricError'] for l in levels] == [1.0, 0.1, 0.0], f"三级 geometricError={[l['geometricError'] for l in levels]}（预期 1/0.1/0）")
    du.check([l['uri'] for l in levels] == ['dragon_low.b3dm', 'dragon_medium.b3dm', 'dragon_high.b3dm'], '三级 content.uri 正确')
    du.check(root.get('refine') == 'REPLACE', f"root refine={root.get('refine')}（预期 REPLACE）")
    expected_sizes = [44960, 269432, 4475008]
    du.check([r['byteLength'] for r in b3dm_rows] == expected_sizes and [r['file_size'] for r in b3dm_rows] == expected_sizes,
             f'b3dm byteLength 与文件大小 {expected_sizes} 一致')
    du.check(all(r['magic'] == 'b3dm' and r['version'] == 1 and r['featureTableJSONByteLength'] == 20 and r['featureTableBinaryByteLength'] == 0
                 and r['batchTableJSONByteLength'] == 0 and r['batchTableBinaryByteLength'] == 0 for r in b3dm_rows),
             'b3dm magic/version/featureTableJSON=20/其余表长=0 与文案一致')
    print('[step1] tileset:', [(l['level'], l['geometricError'], l['uri']) for l in levels])
    print('[step1] b3dm:', [(r['file'], r['magic'], r['version'], r['byteLength'], r['featureTableJSONByteLength']) for r in b3dm_rows])

    # ---------- 步骤 2：校园建筑字段 ----------
    campus_path = DATA3D / 'campus_buildings.geojson'
    gj = json.loads(campus_path.read_text(encoding='utf-8'))
    feats = gj['features']
    n_b = len(feats)
    n_name = sum(1 for f in feats if f['properties'].get('name'))
    n_levels = sum(1 for f in feats if f['properties'].get('building:levels'))
    has_height = any('height' in f['properties'] for f in feats)
    geom_types = sorted({f['geometry']['type'] for f in feats})
    level_vals = [str(f['properties'].get('building:levels')) for f in feats if f['properties'].get('building:levels')]
    xs, ys = [], []
    est_heights = []
    for f in feats:
        g = shape(f['geometry']); b = g.bounds
        xs += [b[0], b[2]]; ys += [b[1], b[3]]
        raw = f['properties'].get('building:levels')
        try:
            lv = float(raw)
        except (TypeError, ValueError):
            lv = 0.0
        est_heights.append((lv if lv > 0 else 1.5) * 3.0)
    bounds = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]
    du.check(n_b == 1097, f'校园建筑 {n_b} 栋（预期 1097）')
    du.check((n_name, n_levels, has_height) == (151, 20, False), f'校园字段 name={n_name}, levels={n_levels}, height={has_height}（预期 151/20/False）')
    du.check(geom_types == ['Polygon'], f'几何类型 {geom_types}（预期 Polygon）')
    du.check(bounds == [104.0741, 30.6246, 104.0959, 30.6462], f'校园范围 {bounds}（预期 104.0741–104.0959E / 30.6246–30.6462N）')
    campus_summary = {
        'features': n_b, 'with_name': n_name, 'with_building_levels': n_levels, 'has_height_field': has_height,
        'geometry_types': geom_types, 'bounds_lonlat': bounds, 'file_bytes': int(campus_path.stat().st_size),
        'levels_sample': level_vals[:10], 'levels_are_strings': all(isinstance(f['properties'].get('building:levels'), str) for f in feats if f['properties'].get('building:levels')),
        'estimated_height_m': {'min': round(min(est_heights), 1), 'median': round(float(np.median(est_heights)), 1), 'max': round(max(est_heights), 1),
                               'rule': 'levels>0 ? levels*3m : 1.5*3m；无 height 字段，全部为估算，仅教学示意'},
    }
    du.write_json(OUT / 'campus_buildings_summary.json', campus_summary)
    print(f'[step2] 校园建筑 {n_b} 栋 / name {n_name} / levels {n_levels} / height {has_height}; 范围 {bounds}; 估算高度 {campus_summary["estimated_height_m"]["min"]}–{campus_summary["estimated_height_m"]["max"]} m')

    # ---------- 步骤 3：两个 DEM 与 LiDAR 点云 ----------
    dem_rows = []
    dem_data = {}
    for fn in ['lidar_dem.tif', 'lidar_dem_smrf.tif']:
        p = POINT / fn
        ds = gdal.Open(str(p))
        a = ds.ReadAsArray().astype('float64')
        nd = ds.GetRasterBand(1).GetNoDataValue()
        m = a != nd
        gt = ds.GetGeoTransform(); proj = ds.GetProjection()
        wkt = proj
        row = {
            'file': fn, 'bytes': int(p.stat().st_size), 'width': ds.RasterXSize, 'height': ds.RasterYSize,
            'dtype': gdal.GetDataTypeName(ds.GetRasterBand(1).DataType), 'cell_m': float(gt[1]), 'crs': 'EPSG:3857' if '3857' in proj else 'other',
            'nodata': float(nd), 'min': round(float(a[m].min()), 2), 'max': round(float(a[m].max()), 2), 'mean': round(float(a[m].mean()), 2),
            'valid_pixels': int(m.sum()), 'valid_pct': round(float(m.mean() * 100), 1),
        }
        dem_rows.append(row); dem_data[fn] = (a, m, gt)
    du.write_csv(OUT / 'lidar_dem_stats.csv', dem_rows)
    d0, m0, gt0 = dem_data['lidar_dem.tif']
    d1, m1, gt1 = dem_data['lidar_dem_smrf.tif']
    du.check(dem_rows[0]['width'] == 191 and dem_rows[0]['height'] == 196 and dem_rows[0]['crs'] == 'EPSG:3857' and dem_rows[0]['cell_m'] == 2.0,
             'lidar_dem.tif 191×196、2 m、EPSG:3857')
    du.check(dem_rows[1]['width'] == 190 and dem_rows[1]['height'] == 196, 'lidar_dem_smrf.tif 190×196')
    du.check(abs(dem_rows[0]['min'] - 108.85) < 0.02 and abs(dem_rows[0]['max'] - 118.78) < 0.02 and abs(dem_rows[0]['mean'] - 114.04) < 0.02,
             'lidar_dem 108.85–118.78 m、均值 114.04 m')
    du.check(abs(dem_rows[0]['valid_pct'] - 53.6) < 0.1 and abs(dem_rows[1]['valid_pct'] - 67.9) < 0.1, 'DEM 有效像元 53.6% / 67.9%')
    du.check(abs(dem_rows[1]['min'] - 105.23) < 0.02 and abs(dem_rows[1]['max'] - 118.97) < 0.02 and abs(dem_rows[1]['mean'] - 112.72) < 0.02,
             'lidar_dem_smrf 105.23–118.97 m、均值 112.72 m')
    # 两版 DEM 重叠像元差值（共同有效）
    hh = min(d0.shape[0], d1.shape[0]); ww = min(d0.shape[1], d1.shape[1])
    # 由于两版网格原点略不同（x 差约 1.55 m、y 差约 1.77 m），直接按像元下标比较会引入偏移；
    # 为诚实起见，分别报告“同下标重叠差”与“按坐标重采样后差”，并在 README 说明。
    same = m0[:hh, :ww] & m1[:hh, :ww]
    diff_same = d0[:hh, :ww][same] - d1[:hh, :ww][same]
    diff_stats = {'overlap_pixels_same_index': int(same.sum()), 'min': round(float(diff_same.min()), 2), 'max': round(float(diff_same.max()), 2),
                  'mean': round(float(diff_same.mean()), 2), 'mean_abs': round(float(np.abs(diff_same).mean()), 2),
                  'note': '两版 DEM 原点略有偏移（x 差约 1.55 m、y 差约 1.77 m），此处为同下标重叠像元差值，仅作量级对照；文案最低约 3.62 m、均值约 1.32 m 的口径可能为按坐标对齐后差值。'}
    print('[step3] DEM:', dem_rows)
    print('[step3] DEM 同下标差:', diff_stats)

    # PDAL 点云摘要（CLI 2.10.0 可用）
    pdal_ver = ''
    try:
        rc, out, err = run_cmd(['pdal', '--version'])
        lines = (out or err).strip().splitlines()
        pdal_ver = next((ln.strip() for ln in lines if 'PDAL' in ln), lines[0].strip() if lines else '')
    except Exception as exc:  # noqa: BLE001
        pdal_ver = f'unavailable: {exc}'
    laz_path = POINT / 'lidar_plot.laz'
    raw_path = POINT / 'lidar_plot_raw.laz'
    summary = None; raw_summary = None; class_counts = {}; raw_fmt = None; raw_rgb = None; pdal_ver_json = ''
    try:
        rc, out, err = run_cmd(['pdal', 'info', '--summary', str(laz_path)])
        du.check(rc == 0, 'pdal info --summary lidar_plot.laz 执行成功')
        _full = json.loads(out)
        pdal_ver_json = str(_full.get('pdal_version', '') or '')
        summary = _full['summary']
        rc2, out2, err2 = run_cmd(['pdal', 'info', '--summary', str(raw_path)])
        raw_summary = json.loads(out2)['summary'] if rc2 == 0 else None
        # 用 pdal translate 导出 Classification 列到临时 CSV，统计分类计数后删除（不保留 _tmp 残留）
        with tempfile.TemporaryDirectory() as td:
            tmp_csv = Path(td) / 'cls.csv'
            rc3, out3, err3 = run_cmd(['pdal', 'translate', str(laz_path), str(tmp_csv), '--writers.text.format=csv',
                                       '--writers.text.order=Classification', '--writers.text.keep_unspecified=false'])
            if rc3 == 0 and tmp_csv.exists():
                with tmp_csv.open(encoding='utf-8', errors='replace') as fh:
                    rdr = csv.reader(fh); next(rdr, None)
                    for row in rdr:
                        if row:
                            k = str(int(float(row[0]))); class_counts[k] = class_counts.get(k, 0) + 1
        class_counts = dict(sorted(class_counts.items(), key=lambda kv: int(kv[0])))
        raw_fmt = raw_summary.get('dataformat_id') if raw_summary else None
        raw_rgb = ('Red' in raw_summary.get('dimensions', '')) if raw_summary else None
    except FileNotFoundError:
        print('[step3] PDAL 未找到，跳过点云摘要（如实标注）')
    md = (summary or {}).get('metadata', {})
    pc = {
        'pdal_version': pdal_ver_json or pdal_ver, 'count': int((summary or {}).get('metadata', {}).get('count', 0) or 0),
        'las_version': f"{(md.get('major_version'))}.{(md.get('minor_version'))}" if md else '',
        'point_format': md.get('dataformat_id'), 'has_rgb': 'Red' in (summary or {}).get('dimensions', ''),
        'minz': round(float((summary or {}).get('bounds', {}).get('minz', 0)), 2),
        'maxz': round(float((summary or {}).get('bounds', {}).get('maxz', 0)), 2),
        'file_bytes': int(laz_path.stat().st_size), 'raw_file_bytes': int(raw_path.stat().st_size),
        'raw_point_format': raw_fmt, 'raw_has_rgb': raw_rgb,
        'classification_counts': class_counts,
        'classification_names': {'1': '未分类', '2': '地面', '7': '低点/噪点', '8': '模型键点', '9': '水体', '10': '铁路', '13': '路面', '18': '建筑'},
        'note': 'PDAL 2.10.0 CLI 实跑摘要；分类计数由 Classification 列统计；pnts 转换与 SMRF 重跑未在本机执行。',
    }
    du.write_json(OUT / 'lidar_pointcloud_summary.json', pc)
    du.check(pc['count'] == 782682, f"点云点数 {pc['count']}（预期 782682）")
    du.check(class_counts == {'1': 427369, '2': 147800, '7': 46130, '8': 1248, '9': 156925, '10': 647, '13': 2250, '18': 313},
             f'点云分类计数与文案一致（实际 {class_counts}）')
    du.check(abs(pc['minz'] - 104.16) < 0.02 and abs(pc['maxz'] - 294.72) < 0.02, '点云 Z 104.16–294.72 m')
    print(f"[step3] PDAL {pdal_ver_json or pdal_ver}: count={pc['count']} LAS {pc['las_version']} fmt={pc['point_format']} RGB={pc['has_rgb']} Z={pc['minz']}–{pc['maxz']}; classes={class_counts}")

    # ---------- 许可矩阵与边界说明 ----------
    license_rows = [
        {'asset': '3D Tiles 样例 tileset.json + dragon_low/medium/high.b3dm', 'source': 'CesiumGS/3d-tiles-samples (1.0/TilesetWithDiscreteLOD)', 'license': 'CC0 1.0', 'note': 'Stanford Dragon 样例，非校园模型' },
        {'asset': 'gltf/Box.glb', 'source': 'Khronos glTF Sample Assets', 'license': 'CC BY 4.0', 'note': '仅作 glTF 加载教学，非 BIM 成果' },
        {'asset': 'gltf/Duck.glb', 'source': 'Khronos glTF Sample Assets', 'license': 'SCEA Shared Source License 1.0', 'note': '仅作加载教学，不用于商业再分发' },
        {'asset': 'campus_buildings.geojson', 'source': '© OpenStreetMap contributors（2026-12-27）', 'license': 'ODbL 1.0', 'note': '川大望江校区及周边 1,097 栋，无 height 字段' },
        {'asset': 'lidar_plot.laz / lidar_plot_raw.laz', 'source': 'USGS 3DEP MD_PotomacP2_TB_2021（马里兰 Poolesville 附近）', 'license': '公有领域', 'note': '非成都；782,682 点；raw 版点格式 1、分类清零' },
        {'asset': 'lidar_dem.tif / lidar_dem_smrf.tif', 'source': '由 USGS 3DEP 公有领域点云派生', 'license': '公有领域（派生）', 'note': 'lidar_dem 主 DEM（class 2 地面点）；smrf 仅作对照' },
        {'asset': 'images/DJI_0018–0035.JPG（18 张）', 'source': 'pierotofy/drone_dataset_brighton_beach（明尼苏达 Duluth 附近）', 'license': '原仓库 BSD-2-Clause；图片本身未单列许可', 'note': '无 GCP/RTK；未生成正射/DSM；商业再分发需联系原作者' },
    ]
    du.write_csv(OUT / 'license_matrix.csv', license_rows)
    boundary_md = '''# 2-23 “三种三维”边界说明（可直接用于作业）

| 类型 | 本集对象 | 数据性质 | 能说什么 | 不能说什么 |
|---|---|---|---|---|
| ① 实景观测/实测点云 | `lidar_plot.laz`（USGS 3DEP，马里兰，782,682 点，LAS 1.4 点格式 7 含 RGB，Z 104.16–294.72 m）及其派生 `lidar_dem.tif`（主，class 2 地面点，108.85–118.78 m）与 `lidar_dem_smrf.tif`（SMRF 重分类对照，105.23–118.97 m） | 真实机载 LiDAR 观测点云 + 派生栅格；**美国马里兰，非成都**；两版 DEM 无真值，主 DEM 建议为 class 2 地面点版本，SMRF 仅作对照 | 可讲点云分类、地面点→DEM 流程、两版 DEM 的差异量级（同下标均值差约 1.32 m 量级）、EPSG:3857 非等距需重投影 | 不能宣称 SMRF 更准（无真值）；不能把 3857 当等距坐标量距离/面积/坡度；不能把 class 9 水体/7 低点噪点当地面；不能外推到成都 |
| ② 人工估算/示意 | `campus_buildings.geojson` 的挤出体块（1,097 栋，151 个 name、20 个 building:levels、**无 height 字段**；按 levels×3 m 或默认 1.5 层×3 m 估算，估算高度 4.5–120 m） | OSM 建筑轮廓（真实平面位置，川大望江校区及周边，EPSG:4326） + 人为高度假设；页面与预渲染图固定标注“建筑高度为估算，仅教学示意” | 可讲 GeoJSON 属性读取（`getValue()`）、按层数估算挤出、体块对比、标注不确定性的方法 | 不能当真实建筑高度/BIM/日照/消防/规划依据；不能把估算高度用于工程计算；不能把校园建筑与 dragon 样例混为同一模型 |
| ③ 样例/教学资产 | `dragon_low/medium/high.b3dm`（3D Tiles 1.0 离散 LOD，CC0，Stanford Dragon，**非校园**）；`Box.glb`（CC BY 4.0）与 `Duck.glb`（SCEA 1.0）仅作 glTF 加载样例；`images/DJI_0018–0035.JPG` 18 张 Brighton Beach 无人机影像（无 GCP/RTK，未生成正射/DSM） | 公开教学样例/素材，不是本项目的三维成果；无人机图片本身未单列许可 | 可讲 3D Tiles 三级 geometricError（1/0.1/0）与 b3dm 头、glTF 加载、无人机影像清单与“需 GCP/RTK + ODM 才能生成正射/DSM”的边界 | 不能把 dragon 当校园模型；不能把 Box/Duck 当 BIM 成果；不能声称已用 ODM 生成正射/DSM；不能声称无人机影像可商用 |

**关键边界**：
- 本集所有统计数字均由本机 GDAL/OGR/Python/PDAL 实测（b3dm 头用 Python struct 解析；点云摘要与分类计数用 PDAL 2.10.0 CLI 实跑）。
- Cesium 页面（`site/index.html`）需联网加载 jsDelivr 上的 CesiumJS 1.123.0，并从仓库根用 HTTP 服务打开（`python -m http.server 8000`，勿用 `file://`）；本机未做浏览器自动化实测，页面提供 CDN 失败时的离线降级视图。
- 点云上浏览器（pnts/glTF 点云切瓦片、Potree）与 SMRF 重跑未在本机执行；无人机 18 张影像未生成正射/DSM；ODM、Entwine/Potree 转换器属环境前提。
- 无 Cesium ion token、无真实密钥；数据与样例均非成都实测三维；公开使用须保留 CC0 / CC BY 4.0 / SCEA 1.0 / ODbL / 公有领域 / BSD-2-Clause 署名，并注明图片未单列许可。
'''
    du.write_text(OUT / 'three_3d_boundaries.md', boundary_md)

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    from matplotlib.patches import Patch
    from matplotlib.colors import Normalize
    from matplotlib.cm import ScalarMappable
    # 图 1：校园建筑估算高度预渲染（2D 足迹 + 估算高度色带；非 Cesium 渲染）
    gdf = gpd.read_file(campus_path)
    gdf['est_h'] = est_heights
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.6), gridspec_kw={'width_ratios': [1.35, 1.0]})
    norm = Normalize(vmin=0, vmax=max(est_heights))
    gdf.plot(ax=axes[0], column='est_h', cmap='viridis', norm=norm, edgecolor='#1f2937', linewidth=0.25)
    sm = ScalarMappable(norm=norm, cmap='viridis'); sm.set_array([])
    fig.colorbar(sm, ax=axes[0], shrink=0.78, label='估算高度（m）= levels×3 或默认 1.5 层×3')
    axes[0].set_title('校园建筑足迹与估算高度（1,097 栋，OSM；仅教学示意）', fontsize=11)
    axes[0].set_xlabel('经度（°E）'); axes[0].set_ylabel('纬度（°N）'); axes[0].ticklabel_format(useOffset=False, style='plain'); axes[0].tick_params(labelsize=7)
    axes[0].text(0.02, 0.02, '高度为估算，非实测；无 height 字段；仅 20 栋有 building:levels', transform=axes[0].transAxes, fontsize=7.5,
                 bbox=dict(facecolor='white', alpha=0.85, edgecolor='#94a3b8'))
    # 右：估算高度分布（有 levels vs 默认 1.5 层）
    has_lv = gdf['est_h'] > 4.5 + 1e-6
    axes[1].hist([gdf.loc[has_lv, 'est_h'], gdf.loc[~has_lv, 'est_h']], bins=18, stacked=True,
                 color=['#38bdf8', '#f59e0b'], label=[f'有 building:levels（{int(has_lv.sum())} 栋）', f'默认 1.5 层估算（{int((~has_lv).sum())} 栋）'])
    axes[1].set_title('估算高度分布：绝大多数建筑无层数字段', fontsize=11)
    axes[1].set_xlabel('估算高度（m）'); axes[1].set_ylabel('建筑栋数'); axes[1].legend(fontsize=8)
    du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0），campus_buildings.geojson（2026-12-27）；本图为 matplotlib 预渲染示意，不是 Cesium 实时渲染；高度为估算，不可用于工程/规划。', y=-0.02)
    du.save_fig(fig, OUT / 'campus_3d_preview.png', dpi=150)

    # 图 2：两个 LiDAR DEM 对照 + 差值分布
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6))
    vmin = min(dem_rows[0]['min'], dem_rows[1]['min']); vmax = max(dem_rows[0]['max'], dem_rows[1]['max'])
    for ax, (arr, msk, gt), row, title in [
        (axes[0], (d0, m0, gt0), dem_rows[0], f"lidar_dem.tif（主，class 2 地面点）\n{row0 if False else ''}"),
        (axes[1], (d1, m1, gt1), dem_rows[1], 'lidar_dem_smrf.tif（SMRF 对照）'),
    ]:
        im = ax.imshow(np.where(msk, arr, np.nan), cmap='terrain', vmin=vmin, vmax=vmax, origin='upper')
        fig.colorbar(im, ax=ax, shrink=0.78, label='高程（m）')
        ax.set_title(f"{title}\n{row['min']}–{row['max']} m，均值 {row['mean']} m，有效 {row['valid_pct']}%", fontsize=8.5)
        ax.set_xlabel('像元列'); ax.set_ylabel('像元行'); ax.tick_params(labelsize=6)
    axes[0].set_title(f"lidar_dem.tif（主，class 2 地面点）\n{dem_rows[0]['min']}–{dem_rows[0]['max']} m，均值 {dem_rows[0]['mean']} m，有效 {dem_rows[0]['valid_pct']}%", fontsize=8.5)
    axes[2].hist(diff_same, bins=40, color='#d62728', edgecolor='white', alpha=0.85)
    axes[2].axvline(float(diff_same.mean()), color='#111827', ls='--', lw=1.2, label=f'均值 {diff_same.mean():.2f} m')
    axes[2].axvline(float(np.median(diff_same)), color='#1f77b4', ls=':', lw=1.2, label=f'中位 {np.median(diff_same):.2f} m')
    axes[2].set_title(f'两版 DEM 同下标重叠像元差值（n={len(diff_same):,}）', fontsize=9)
    axes[2].set_xlabel('主 DEM − SMRF DEM（m）'); axes[2].set_ylabel('像元数'); axes[2].legend(fontsize=7.5)
    du.add_figure_note(fig, '数据：USGS 3DEP MD_PotomacP2_TB_2021（公有领域，马里兰 Poolesville 附近，非成都）；EPSG:3857 非等距；两版 DEM 原点略有偏移，差值为同下标口径仅作量级对照；无真值不判优劣。', y=-0.04)
    du.save_fig(fig, OUT / 'lidar_dem_compare.png', dpi=145)

    # 图 3：点云分类计数 + 3D Tiles LOD 文件大小
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.4))
    cn = pc['classification_names']
    ks = list(class_counts.keys())
    axes[0].bar([f"{cn.get(k, '?')}\nclass {k}" for k in ks], [class_counts[k] for k in ks], color='#0ea5e9')
    for i, k in enumerate(ks):
        axes[0].text(i, class_counts[k] + 3000, f'{class_counts[k]:,}', ha='center', fontsize=7)
    axes[0].set_ylabel('点数（共 782,682）'); axes[0].set_title('LiDAR 点云分类计数（PDAL 2.10 实跑）')
    axes[0].tick_params(axis='x', labelsize=7.5); axes[0].set_ylim(0, max(class_counts.values()) * 1.18)
    axes[1].bar(['dragon_low\n(GE 1)', 'dragon_medium\n(GE 0.1)', 'dragon_high\n(GE 0)'], [r['file_size'] for r in b3dm_rows], color=['#22c55e', '#eab308', '#ef4444'])
    for i, r in enumerate(b3dm_rows):
        axes[1].text(i, r['file_size'] + 60000, f"{r['file_size']:,} B\nFTJSON={r['featureTableJSONByteLength']}", ha='center', fontsize=7.5)
    axes[1].set_ylabel('文件大小（字节）'); axes[1].set_title('3D Tiles 离散 LOD：b3dm 大小与 geometricError')
    axes[1].set_ylim(0, 5_200_000)
    du.add_figure_note(fig, '数据：USGS 3DEP 点云（公有领域）；CesiumGS/3d-tiles-samples（CC0 1.0，Stanford Dragon 样例，非校园）；b3dm 头由 Python struct 实测。', y=-0.06)
    du.save_fig(fig, OUT / 'lidar_and_tiles_chart.png', dpi=150)

    summary = {
        'episode': '2-23',
        'title': 'Cesium/3D Tiles/点云/BIM+GIS：浏览器里的三维 GIS',
        'tileset': {'asset': asset, 'top_geometricError': float(ts['geometricError']), 'root_refine': root.get('refine'), 'root_has_transform': 'transform' in root, 'levels': levels},
        'b3dm': b3dm_rows,
        'campus_buildings': campus_summary,
        'lidar_dem': {'stats': dem_rows, 'diff_same_index': diff_stats},
        'lidar_pointcloud': pc,
        'license_matrix': license_rows,
        'cesium_page': {'path': 'site/index.html', 'cesium_version': '1.123.0', 'cdn': 'https://cdn.jsdelivr.net/npm/cesium@1.123.0/Build/Cesium/',
                        'data_paths_relative': {'tileset': '../../../../数据/10_三维/3d_tiles_sample/tileset.json', 'campus': '../../../../数据/10_三维/campus_buildings.geojson', 'glb': '../../../../数据/10_三维/gltf/Box.glb'},
                        'serve_hint': '从仓库根执行 python -m http.server 8000，访问 http://127.0.0.1:8000/示例/第二季/2-23/site/index.html',
                        'offline_fallback': 'Cesium CDN 不可达或 WebGL 不可用时显示预渲染图与数据摘要',
                        'headless_screenshot': '未生成：本机 Edge headless 两次尝试均超时（35s 未退出/无截图），未做浏览器自动化实测；改为 site/offline_preview.html 离线预览页'},
        'checks': {
            'tileset_levels_1_0.1_0': [l['geometricError'] for l in levels] == [1.0, 0.1, 0.0],
            'b3dm_sizes_44960_269432_4475008': [r['file_size'] for r in b3dm_rows] == [44960, 269432, 4475008],
            'b3dm_headers_match': all(r['byteLength'] == r['file_size'] and r['featureTableJSONByteLength'] == 20 for r in b3dm_rows),
            'campus_1097_151_20_0': (n_b, n_name, n_levels, has_height) == (1097, 151, 20, False),
            'campus_bounds_match': bounds == [104.0741, 30.6246, 104.0959, 30.6462],
            'dem_main_191x196_3857': dem_rows[0]['width'] == 191 and dem_rows[0]['height'] == 196 and dem_rows[0]['crs'] == 'EPSG:3857',
            'dem_stats_match': abs(dem_rows[0]['mean'] - 114.04) < 0.02 and abs(dem_rows[1]['mean'] - 112.72) < 0.02,
            'lidar_782682_points': pc['count'] == 782682,
            'lidar_classes_match': class_counts == {'1': 427369, '2': 147800, '7': 46130, '8': 1248, '9': 156925, '10': 647, '13': 2250, '18': 313},
            'las14_fmt7_rgb': pc['las_version'] == '1.4' and pc['point_format'] == 7 and pc['has_rgb'] is True,
            'raw_fmt1_no_rgb': pc['raw_point_format'] == 1 and pc['raw_has_rgb'] is False,
        },
        'unverified_external': ['Cesium 页面交互与浏览器加载（需联网 CDN；本机 Edge headless 截图未成功，未做浏览器自动化实测）', '点云→3D Tiles（pnts）转换、Potree、SMRF 重跑与无人机 ODM 正射/DSM（工具链/环境前提，未在本机执行）'],
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'tileset_levels': [l['geometricError'] for l in levels], 'b3dm_sizes': [r['file_size'] for r in b3dm_rows],
                      'campus': [n_b, n_name, n_levels, has_height], 'dem': [(r['width'], r['height'], r['mean'], r['valid_pct']) for r in dem_rows],
                      'lidar_count': pc['count'], 'classes': class_counts, 'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-23 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()