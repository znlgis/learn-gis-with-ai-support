# -*- coding: utf-8 -*-
"""1-16｜GIS 里的坐标从哪来？测量学与 GNSS 入门

从仓库根运行：python 示例/第一季/1-16/run.py
读取 NOAA/NGS 华盛顿控制点（NAD83/NAVD88），复现结构/基准统计、坐标正反算（毫米级）、
错用 CRS 落点、高程基准关系，以及“RTK → CSV → GPKG → 落图”的教学模拟流程（非外业成果）。
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
import time
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in EP_DIR.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from pyproj import Geod, Transformer  # noqa: E402
from matplotlib.ticker import FormatStrFormatter  # noqa: E402
from shapely.geometry import Point  # noqa: E402

OUT = du.ensure_dir(EP_DIR / 'outputs')
CP = du.data_path('07_测量控制点', 'control_points.gpkg')
CP_CSV = du.data_path('07_测量控制点', 'control_points.csv')
OSM = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
NE = du.data_path('01_全球底图', 'natural_earth_110m.gpkg')
NGS_LICENSE = du.data_path('07_测量控制点', 'LICENSE_NGS_CC0.txt')

REF_PID = 'AH7372'
REF_LON, REF_LAT = 104.066, 30.657   # 天府广场（RTK 模拟参考）

# 教学模拟点（不是真实外业成果；与文案一致）
RTK_ROWS = [
    {'point_id': 'RTK001', 'lat': 30.657000, 'lon': 104.066000, 'elev_m': 505.2, 'datum': 'CGCS2000',
     'crs': 'EPSG:4326', 'fix_status': 'FIXED', 'time_utc': '2026-12-27T02:00:00Z', 'note': '教学模拟点'},
    {'point_id': 'RTK002', 'lat': 30.660500, 'lon': 104.070200, 'elev_m': 506.8, 'datum': 'CGCS2000',
     'crs': 'EPSG:4326', 'fix_status': 'FLOAT', 'time_utc': '2026-12-27T02:05:00Z', 'note': '教学模拟点'},
    {'point_id': 'RTK003', 'lat': 30.652100, 'lon': 104.061800, 'elev_m': 504.1, 'datum': 'CGCS2000',
     'crs': 'EPSG:4326', 'fix_status': 'SINGLE', 'time_utc': '2026-12-27T02:10:00Z', 'note': '教学模拟点'},
]


def fnum(v, nd=3):
    return None if pd.isna(v) else round(float(v), nd)


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-16 测量学与 GNSS ==')
    g = gpd.read_file(CP)
    csv_df = pd.read_csv(CP_CSV, encoding='utf-8-sig')

    # ---------- 步骤 1：结构与范围 ----------
    bounds = [float(v) for v in g.total_bounds]
    structure = {
        'feature_count': int(len(g)),
        'crs': str(g.crs),
        'geometry_types': sorted(g.geom_type.unique().tolist()),
        'columns': g.columns.tolist(),
        'bounds_lon_min': round(bounds[0], 5), 'bounds_lat_min': round(bounds[1], 5),
        'bounds_lon_max': round(bounds[2], 5), 'bounds_lat_max': round(bounds[3], 5),
        'csv_rows': int(len(csv_df)),
        'csv_matches_gpkg_count': int(len(csv_df)) == int(len(g)),
        'unique_ids': int(g['id'].nunique()),
        'is_washington_dc': bounds[0] < -76.9 and bounds[2] > -77.1 and 38.8 < bounds[1] < 39.0,
    }
    du.check(structure['feature_count'] == 681 and structure['csv_rows'] == 681, f"要素数 {structure['feature_count']}，CSV {structure['csv_rows']} 行")
    du.check(structure['crs'] == 'EPSG:4326' and structure['geometry_types'] == ['Point'], f"CRS={structure['crs']} 几何={structure['geometry_types']}")
    du.check(structure['is_washington_dc'] and structure['unique_ids'] == 681, f"范围/唯一 ID：{bounds} / {structure['unique_ids']}")
    print('步骤1 结构:', {k: structure[k] for k in ['feature_count', 'crs', 'bounds_lon_min', 'bounds_lat_min', 'bounds_lon_max', 'bounds_lat_max', 'unique_ids']})

    # ---------- 步骤 2：基准、高程与等级统计 ----------
    hdatum = g['horizontal_datum'].value_counts(dropna=False).to_dict()
    vdatum_raw = g['vertical_datum'].value_counts(dropna=False)
    vdatum = {'NAVD 88': int(vdatum_raw.get('NAVD 88', 0)), 'missing': int(vdatum_raw.get('NAVD 88', 0) * 0 + (g['vertical_datum'].isna().sum()))}
    county = g['county'].value_counts().to_dict()
    elev = g['elev_m']
    geoid = g['geoid_height_m']
    both = g.dropna(subset=['elev_m', 'ellipsoid_height_m']).copy()
    both['diff_h_H'] = both['ellipsoid_height_m'] - both['elev_m']
    pos_order = g['pos_order'].fillna('').astype(str).replace({'nan': ''}).value_counts().to_dict()
    vert_order = g['vert_order'].fillna('').astype(str).replace({'nan': ''}).value_counts().to_dict()
    geoid_model = g['geoid_model'].dropna().value_counts().to_dict()
    stats = {
        'horizontal_datum': {str(k): int(v) for k, v in hdatum.items()},
        'vertical_datum': vdatum,
        'county': {str(k): int(v) for k, v in county.items()},
        'elev_m': {
            'non_null': int(elev.notna().sum()), 'missing': int(elev.isna().sum()),
            'min': fnum(elev.min()), 'max': fnum(elev.max()), 'mean': fnum(elev.mean()),
        },
        'geoid_height_m': {
            'non_null': int(geoid.notna().sum()), 'min': fnum(geoid.min()), 'max': fnum(geoid.max()), 'mean': fnum(geoid.mean()),
            'models': {str(k): int(v) for k, v in geoid_model.items()},
        },
        'ellipsoid_height_m_non_null': int(g['ellipsoid_height_m'].notna().sum()),
        'both_elev_and_ellipsoid': {
            'count': int(len(both)),
            'diff_h_minus_H_min': fnum(both['diff_h_H'].min()),
            'diff_h_minus_H_max': fnum(both['diff_h_H'].max()),
            'diff_h_minus_H_mean': fnum(both['diff_h_H'].mean()),
        },
        'pos_order': {str(k): int(v) for k, v in pos_order.items()},
        'vert_order': {str(k): int(v) for k, v in vert_order.items()},
    }
    du.check(stats['horizontal_datum'] == {'NAD 83': 681}, f"水平基准 = {stats['horizontal_datum']}")
    du.check(stats['vertical_datum'] == {'NAVD 88': 648, 'missing': 33}, f"高程基准 = {stats['vertical_datum']}")
    du.check(stats['county'] == {'DISTRICT OF COLUMBIA': 605, 'ARLINGTON': 72, 'PRINCE GEORGES': 3, 'C OF ALEXANDRIA': 1},
             f"county = {stats['county']}")
    du.check(stats['elev_m']['non_null'] == 648 and stats['elev_m']['min'] == -25.058 and stats['elev_m']['max'] == 181.3 and stats['elev_m']['mean'] == 18.861,
             f"elev_m = {stats['elev_m']}")
    du.check(stats['geoid_height_m']['min'] == -32.254 and stats['geoid_height_m']['max'] == -31.964 and stats['geoid_height_m']['non_null'] == 681,
             f"geoid = {stats['geoid_height_m']}")
    du.check(stats['ellipsoid_height_m_non_null'] == 34 and stats['both_elev_and_ellipsoid']['count'] == 33
             and stats['both_elev_and_ellipsoid']['diff_h_minus_H_mean'] == -32.086,
             f"高程关系 = {stats['both_elev_and_ellipsoid']}")
    du.check(stats['pos_order'] == {'2': 159, '3': 128, '1': 7, '': 387} and stats['vert_order'] == {'1': 248, '2': 83, '3': 12, '': 338},
             f"等级统计 pos={stats['pos_order']} vert={stats['vert_order']}")
    print('步骤2 统计:', {k: stats[k] for k in ['vertical_datum', 'county', 'elev_m', 'both_elev_and_ellipsoid', 'pos_order', 'vert_order']})

    # ---------- 步骤 3：坐标正反算 ----------
    row = g.loc[g['id'] == REF_PID].iloc[0]
    fwd = Transformer.from_crs('EPSG:4326', 'EPSG:26918', always_xy=True)
    inv = Transformer.from_crs('EPSG:26918', 'EPSG:4326', always_xy=True)
    e, n = fwd.transform(float(row['lon']), float(row['lat']))
    lon_back, lat_back = inv.transform(float(row['easting']), float(row['northing']))
    all_e, all_n = fwd.transform(g['lon'].to_numpy(), g['lat'].to_numpy())
    de = all_e - g['easting'].to_numpy()
    dn = all_n - g['northing'].to_numpy()
    geod = Geod(ellps='WGS84')
    dc_chengdu_km = round(geod.inv(-77.036550903, 38.892800719, REF_LON, REF_LAT)[2] / 1000.0, 1)
    fwd_inv = {
        'pid': REF_PID,
        'lat': float(row['lat']), 'lon': float(row['lon']),
        'easting_recorded': float(row['easting']), 'northing_recorded': float(row['northing']),
        'easting_recomputed': round(float(e), 4), 'northing_recomputed': round(float(n), 4),
        'delta_e_m': round(float(e - row['easting']), 4), 'delta_n_m': round(float(n - row['northing']), 4),
        'inverse_lon_delta_deg': float(lon_back - row['lon']), 'inverse_lat_delta_deg': float(lat_back - row['lat']),
        'elev_m': float(row['elev_m']), 'geoid_height_m': float(row['geoid_height_m']),
        'geoid_model': str(row['geoid_model']), 'marker': str(row['marker']),
        'all_points_max_abs_delta_e_m': round(float(np.abs(de).max()), 4),
        'all_points_max_abs_delta_n_m': round(float(np.abs(dn).max()), 4),
        'dc_to_tianfu_km': dc_chengdu_km,
    }
    du.check(fwd_inv['pid'] == 'AH7372' and fwd_inv['lat'] == 38.892800719 and fwd_inv['lon'] == -77.036550903, 'AH7372 经纬度')
    du.check(abs(fwd_inv['delta_e_m']) <= 0.0002 and abs(fwd_inv['delta_n_m']) <= 0.0002, f"AH7372 正算差 {fwd_inv['delta_e_m']}/{fwd_inv['delta_n_m']} m")
    du.check(abs(fwd_inv['inverse_lon_delta_deg']) < 1e-8 and abs(fwd_inv['inverse_lat_delta_deg']) < 1e-8, '反算回到原经纬度（<1e-8°）')
    du.check(fwd_inv['all_points_max_abs_delta_e_m'] <= 0.001 and fwd_inv['all_points_max_abs_delta_n_m'] <= 0.001, '全 681 点正算残差 ≤ 1 mm')
    print('步骤3 正反算:', fwd_inv)

    # ---------- 步骤 4：故意用错 CRS ----------
    wrong = Transformer.from_crs('EPSG:3857', 'EPSG:4326', always_xy=True)
    wrong_lon, wrong_lat = wrong.transform(float(row['lon']), float(row['lat']))
    wrong_km = round(geod.inv(wrong_lon, wrong_lat, float(row['lon']), float(row['lat']))[2] / 1000.0, 1)
    # 第二种错误：把 easting/northing 当经纬度（数值范围直接暴露）
    wrong_crs = {
        'input_lon_lat_as_3857': {'lon': float(row['lon']), 'lat': float(row['lat'])},
        'wrong_result_lon': round(float(wrong_lon), 6), 'wrong_result_lat': round(float(wrong_lat), 6),
        'correct_lon': float(row['lon']), 'correct_lat': float(row['lat']),
        'distance_from_correct_km': wrong_km,
        'note': '把经纬度数值直接当 EPSG:3857 坐标再转回 4326，落点移到几内亚湾“零点”附近（约 0°E, 0°N）',
        'easting_as_lon_range': [float(g['easting'].min()), float(g['easting'].max())],
        'northing_as_lat_range': [float(g['northing'].min()), float(g['northing'].max())],
    }
    du.check(-0.001 < wrong_lon < 0 and 0 < wrong_lat < 0.001, f"错用 CRS 落点 = ({wrong_lon:.6f}, {wrong_lat:.6f})")
    print('步骤4 错用 CRS:', wrong_crs)

    # ---------- 步骤 5：高程基准关系 ----------
    height_rel = {
        'formula': 'h ≈ H + N（h 椭球高，H 正高 NAVD 88，N 大地水准面差距 GEOID18）',
        'both_count': int(len(both)),
        'h_minus_H_mean_m': fnum(both['diff_h_H'].mean()),
        'geoid_mean_m': fnum(geoid.mean()),
        'geoid_range_m': [fnum(geoid.min()), fnum(geoid.max())],
        'example_rows': [
            {'id': r['id'], 'elev_m': float(r['elev_m']), 'ellipsoid_height_m': float(r['ellipsoid_height_m']),
             'geoid_height_m': float(r['geoid_height_m']), 'h_minus_H': round(float(r['ellipsoid_height_m'] - r['elev_m']), 3)}
            for _, r in both.head(5).iterrows()
        ],
        'interpretation': 'N 为负（约 -32 m），椭球高比正高低约 32 m；GEOID18 仅适用美国区域，不可套用成都',
    }
    du.check(height_rel['both_count'] == 33 and height_rel['h_minus_H_mean_m'] == -32.086, f"h-H 均值 = {height_rel['h_minus_H_mean_m']} m")
    du.check(abs(height_rel['h_minus_H_mean_m'] - height_rel['geoid_mean_m']) < 0.05, 'h-H 均值与 geoid_height_m 均值同量级同符号')
    print('步骤5 高程关系:', {k: height_rel[k] for k in ['both_count', 'h_minus_H_mean_m', 'geoid_mean_m', 'geoid_range_m']})

    # ---------- 步骤 6：RTK → CSV → GPKG → 落图（教学模拟） ----------
    rtk_csv = OUT / 'rtk_demo.csv'
    with rtk_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['point_id', 'lat', 'lon', 'elev_m', 'datum', 'crs', 'fix_status', 'time_utc', 'note'])
        w.writeheader()
        w.writerows(RTK_ROWS)
    df = pd.read_csv(rtk_csv, encoding='utf-8-sig')
    gdf = gpd.GeoDataFrame(df, geometry=[Point(x.lon, x.lat) for x in df.itertuples()], crs='EPSG:4326')
    rtk_gpkg = OUT / 'rtk_points.gpkg'
    if rtk_gpkg.exists():
        rtk_gpkg.unlink()
    gdf.to_file(rtk_gpkg, layer='rtk_points', driver='GPKG')
    rtk_back = gpd.read_file(rtk_gpkg, layer='rtk_points')
    rtk_check = {
        'csv_file': 'outputs/rtk_demo.csv', 'gpkg_file': 'outputs/rtk_points.gpkg', 'layer': 'rtk_points',
        'feature_count': int(len(rtk_back)), 'crs': str(rtk_back.crs),
        'columns': rtk_back.columns.tolist(),
        'bounds': [round(float(v), 6) for v in rtk_back.total_bounds],
        'fix_status': rtk_back['fix_status'].tolist(),
        'is_teaching_simulation': True,
        'disclaimer': '教学模拟数据，不是真实外业 RTK 成果；坐标与高程为示例值',
    }
    du.check(rtk_check['feature_count'] == 3 and rtk_check['crs'] == 'EPSG:4326', f"RTK GPKG 读回 {rtk_check['feature_count']} 点 / {rtk_check['crs']}")
    du.check(rtk_check['fix_status'] == ['FIXED', 'FLOAT', 'SINGLE'], f"fix_status = {rtk_check['fix_status']}")
    du.check(rtk_check['bounds'][0] > 104.05 and rtk_check['bounds'][2] < 104.08 and rtk_check['bounds'][1] > 30.64 and rtk_check['bounds'][3] < 30.67,
             f"RTK 范围在成都中心城区：{rtk_check['bounds']}")
    print('步骤6 RTK 模拟:', {k: rtk_check[k] for k in ['feature_count', 'crs', 'bounds', 'fix_status']})

    # ---------- 步骤 7：AI 审计记录 ----------
    audit_md = [
        '# 1-16 AI 审计记录与字段清单（教学用）',
        '',
        '## 一、AI 流程审计清单',
        '',
        '| 审计项 | 应包含内容 | 本示例对应证据 | 结论 |',
        '|---|---|---|---|',
        '| 基准站 / CORS | 已知基准站或网络 RTK 改正源，说明源与距离 | 本示例不连接真实 CORS；RTK 为教学模拟，仅演示数据流程 | 需真实项目补充 |',
        '| 坐标基准 | CGCS2000 / NAD83 / WGS84 及实现标记 | 控制点全部 NAD 83；RTK 模拟点标注 CGCS2000 | 通过（标注清楚） |',
        '| 投影 | 经纬度 + 投影坐标系（如 UTM 18N / EPSG:26918） | 控制点 easting/northing 复算差 ≤0.0005 m（AH7372：0.0001/0.0002 m） | 通过 |',
        '| 高程系统 | 正高（NAVD88）vs 椭球高（GNSS），大地水准面模型 | 648 个正高、34 个椭球高、33 个同时有值；h−H 均值 −32.086 m，与 GEOID18 一致 | 通过 |',
        '| 固定解状态 | FIXED / FLOAT / SINGLE 等解状态必须记录 | RTK001 FIXED、RTK002 FLOAT、RTK003 SINGLE | 通过 |',
        '| 观测时间 | UTC 时间与观测时段 | time_utc 2026-12-27T02:00–02:10Z（模拟） | 通过（模拟） |',
        '| 天线高 | 天线高及量取方式 | 模拟数据未含天线高；真实外业必须记录 | 需真实项目补充 |',
        '| 精度评定 | 平面/高程精度指标、检核点与复测规则 | 控制点用 pos_order/vert_order 等级；RTK 模拟无精度评定 | 需真实项目补充 |',
        '| 复测规则 | 已知点检核、重测条件 | 作业要求中说明；示例未做真实复测 | 需真实项目补充 |',
        '',
        '## 二、一条典型 AI 错误与纠正',
        '',
        '- **错误回答**：“control_points.gpkg 是成都项目的控制网，水平基准 CGCS2000，elev_m 就是椭球高。”',
        '- **纠正 1（地点/基准）**：范围是 −77.07957~−76.96°E、38.86028~38.93944°N，county 以 DISTRICT OF COLUMBIA（605）为主，属美国华盛顿特区；horizontal_datum 全部为 NAD 83，不是成都、不是 CGCS2000。成都项目控制点须来自中国合规的 CGCS2000 成果。',
        '- **纠正 2（高程）**：elev_m 是 NAVD 88 正高（648 个非空，−25.058~181.300 m，均值 18.861 m）；椭球高 ellipsoid_height_m 仅 34 个点有值；同时有正高与椭球高的 33 个点，h−H 均值 −32.086 m，与 geoid_height_m（GEOID18，−32.254~−31.964 m）同量级同符号。公式 h ≈ H + N，N 为负值，所以椭球高比正高低约 32 m。',
        f"- **纠正 3（错用 CRS）**：把 AH7372 的经纬度 (−77.036550903, 38.892800719) 当作 EPSG:3857 坐标转回 4326，落点变为 (−0.000692, 0.000349)，在几内亚湾“零点”附近，距正确位置约 {wrong_km:,.1f} km（华盛顿到天府广场的大圆距离约 12,303.5 km，两者不要混淆）；数值必须与 CRS 绑定。",
        '',
        '## 三、RTK → GIS 图层字段清单（本示例 rtk_demo.csv）',
        '',
        '| 字段 | 示例值 | 说明 |',
        '|---|---|---|',
        '| point_id | RTK001 | 点号 |',
        '| lat / lon | 30.657000 / 104.066000 | WGS84 十进制度（教学模拟） |',
        '| elev_m | 505.2 | 高程（模拟值，真实项目须注明正高/椭球高） |',
        '| datum | CGCS2000 | 坐标基准 |',
        '| crs | EPSG:4326 | 坐标系 |',
        '| fix_status | FIXED / FLOAT / SINGLE | 固定解状态 |',
        '| time_utc | 2026-12-27T02:00:00Z | 观测时间（UTC） |',
        '| note | 教学模拟点 | 明确标注模拟，不冒充外业成果 |',
        '',
        '> 真实外业还应补充：基准站/CORS、天线高、观测时段、平面/高程精度、检核与复测记录、成果基准与投影。',
        '',
    ]
    du.write_text(OUT / 'ai_audit.md', '\n'.join(audit_md))

    # ---------- 出图 ----------
    plt, font = du.setup_matplotlib()
    # 图 1：华盛顿控制点地图
    fig, ax = plt.subplots(figsize=(9.2, 6.6))
    valid_elev = g.dropna(subset=['elev_m'])
    sc = ax.scatter(valid_elev['lon'], valid_elev['lat'], c=valid_elev['elev_m'], s=13, cmap='viridis',
                    vmin=-25, vmax=120, alpha=0.85, linewidths=0, label=f'有正高控制点（{len(valid_elev)}）')
    no_elev = g[g['elev_m'].isna()]
    ax.scatter(no_elev['lon'], no_elev['lat'], facecolors='none', edgecolors='#dc2626', s=22, linewidths=0.8,
               label=f'无正高点（{len(no_elev)}）')
    ax.scatter([row['lon']], [row['lat']], marker='*', s=220, color='#f97316', edgecolor='#7c2d12', zorder=6,
               label=f"示例点 {REF_PID}")
    ax.annotate(f"{REF_PID}\n({row['lon']:.5f}, {row['lat']:.5f})\n正高 {row['elev_m']:.3f} m",
                xy=(row['lon'], row['lat']), xytext=(row['lon'] + 0.032, row['lat'] - 0.012),
                fontsize=8.5, arrowprops=dict(arrowstyle='->', color='#7c2d12'),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#fdba74', alpha=0.92))
    ax.set_title('NOAA/NGS 华盛顿控制点（n=681，NAD 83 / NAVD 88）\n不是成都、不是 CGCS2000', fontsize=12)
    ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
    ax.grid(alpha=0.25, linestyle=':')
    cb = fig.colorbar(sc, ax=ax, fraction=0.036, pad=0.02)
    cb.set_label('正高 elev_m（m，NAVD 88）', fontsize=9)
    ax.legend(loc='lower right', fontsize=8, framealpha=0.92)
    du.add_figure_note(fig, '数据：NOAA/NGS Datasheets Feature Service（CC0 1.0）· 681 个控制点 · 华盛顿特区市中心及周边 · 本示例制图', y=-0.01)
    du.save_fig(fig, OUT / 'dc_control_points_map.png', dpi=125)

    # 图 2：高程基准关系
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.8))
    ax = axes[0]
    bins = np.arange(-30, 190, 10)
    ax.hist(valid_elev['elev_m'], bins=bins, color='#60a5fa', edgecolor='white')
    ax.axvline(valid_elev['elev_m'].mean(), color='#dc2626', linestyle='--', linewidth=1.5,
               label=f"均值 {valid_elev['elev_m'].mean():.3f} m")
    ax.set_title('正高 elev_m 分布（NAVD 88，n=648）', fontsize=11)
    ax.set_xlabel('正高（m）'); ax.set_ylabel('控制点数')
    ax.legend(fontsize=8.5)
    ax.text(0.98, 0.95, '缺失 33 个（不填 0）\n范围 −25.058 ~ 181.300 m', transform=ax.transAxes, ha='right', va='top',
            fontsize=8.3, bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#cbd5e1'))

    ax = axes[1]
    ax.scatter(both['geoid_height_m'], both['diff_h_H'], s=32, color='#16a34a', edgecolor='#14532d', linewidth=0.5,
               label='33 个同时有正高与椭球高的点')
    ax.axhline(-32.086, color='#dc2626', linestyle='--', linewidth=1.4, label='h − H 均值 = −32.086 m')
    ax.axhline(geoid.mean(), color='#2563eb', linestyle=':', linewidth=1.4, label=f'geoid_height_m 均值 = {geoid.mean():.3f} m')
    ax.set_title('椭球高 − 正高 vs GEOID18 大地水准面差距', fontsize=11)
    ax.set_xlabel('geoid_height_m（m，GEOID18）'); ax.set_ylabel('ellipsoid_height_m − elev_m（m）')
    ax.grid(alpha=0.25, linestyle=':')
    ax.legend(fontsize=8, loc='upper left')
    ax.text(0.98, 0.06, '公式 h ≈ H + N\nN 为负 → 椭球高比正高低约 32 m', transform=ax.transAxes, ha='right', va='bottom',
            fontsize=8.5, bbox=dict(boxstyle='round,pad=0.35', facecolor='#fefce8', edgecolor='#fde047'))
    du.add_figure_note(fig, '数据：NOAA/NGS Datasheets（CC0 1.0）· NAVD 88 正高 / GEOID18 大地水准面差距 · 仅适用于美国区域，不可套用成都 · 本示例制图', y=-0.02)
    du.save_fig(fig, OUT / 'elevation_datum.png', dpi=125)

    # 图 3：错用 CRS 的世界对照
    land = gpd.read_file(NE, layer='land')
    fig, ax = plt.subplots(figsize=(10.4, 5.4))
    land.plot(ax=ax, color='#e2e8f0', edgecolor='#94a3b8', linewidth=0.4)
    ax.scatter([row['lon']], [row['lat']], color='#dc2626', s=70, zorder=5, label='正确：AH7372 华盛顿（−77.037, 38.893）')
    ax.scatter([wrong_lon], [wrong_lat], color='#2563eb', marker='X', s=90, zorder=6,
               label=f'错用 EPSG:3857：({wrong_lon:.6f}, {wrong_lat:.6f})')
    ax.annotate(f"几内亚湾“零点”附近\n距正确位置约 {wrong_km:,.1f} km", xy=(wrong_lon, wrong_lat), xytext=(12, 12),
                fontsize=8.5, color='#1d4ed8', arrowprops=dict(arrowstyle='->', color='#1d4ed8'))
    ax.annotate('华盛顿特区\n正确落点', xy=(row['lon'], row['lat']), xytext=(-138, 22), fontsize=8.5, color='#991b1b',
                arrowprops=dict(arrowstyle='->', color='#dc2626'))
    ax.set_xlim(-180, 180); ax.set_ylim(-60, 80)
    ax.set_title('数值必须与 CRS 绑定：把经纬度当 EPSG:3857 的落点', fontsize=12)
    ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
    ax.grid(alpha=0.25, linestyle=':')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92)
    du.add_figure_note(fig, '底图：Natural Earth 110m（公有领域）· 控制点：NOAA/NGS（CC0 1.0）· 错误转换：EPSG:3857 → EPSG:4326 · 本示例制图', y=-0.02)
    du.save_fig(fig, OUT / 'wrong_crs_world.png', dpi=125)

    # 图 4：RTK 模拟点落图（成都）
    parks = gpd.read_file(OSM, layer='parks')
    roads = gpd.read_file(OSM, layer='roads')
    fig, ax = plt.subplots(figsize=(8.8, 6.4))
    parks.plot(ax=ax, color='#bbf7d0', edgecolor='#15803d', linewidth=0.3, alpha=0.8, label=f'成都公园（{len(parks)} 个）')
    roads.plot(ax=ax, color='#cbd5e1', linewidth=0.35, label=f'道路（{len(roads)} 条）')
    colors = {'FIXED': '#16a34a', 'FLOAT': '#f59e0b', 'SINGLE': '#dc2626'}
    for _, r in rtk_back.iterrows():
        ax.scatter([r.geometry.x], [r.geometry.y], s=120, color=colors[r['fix_status']], edgecolor='#111827', zorder=6)
        ax.annotate(f"{r['point_id']} · {r['fix_status']}\n高程 {r['elev_m']:.1f} m（模拟）",
                    xy=(r.geometry.x, r.geometry.y), xytext=(8, 8), textcoords='offset points', fontsize=8,
                    bbox=dict(boxstyle='round,pad=0.25', facecolor='white', edgecolor=colors[r['fix_status']], alpha=0.92))
    ax.scatter([], [], color=colors['FIXED'], label='FIXED 固定解')
    ax.scatter([], [], color=colors['FLOAT'], label='FLOAT 浮点解')
    ax.scatter([], [], color=colors['SINGLE'], label='SINGLE 单点解')
    ax.set_xlim(104.045, 104.085); ax.set_ylim(30.642, 30.672)
    ax.set_title('RTK → CSV → GPKG → 落图（教学模拟，非真实外业成果）\n成都天府广场周边，EPSG:4326', fontsize=12)
    ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
    ax.xaxis.set_major_formatter(FormatStrFormatter('%.3f'))
    ax.yaxis.set_major_formatter(FormatStrFormatter('%.3f'))
    ax.grid(alpha=0.25, linestyle=':')
    ax.legend(loc='lower left', fontsize=7.8, framealpha=0.92)
    du.add_figure_note(fig, '底图：© OpenStreetMap contributors（ODbL 1.0）· RTK 点为教学模拟数据（CGCS2000 标注，非实测）· 本示例制图', y=-0.01)
    du.save_fig(fig, OUT / 'rtk_map.png', dpi=125)

    # ---------- 结果文本与 summary ----------
    results_md = [
        '# 1-16 测量学与 GNSS 实测结果',
        '',
        '## 步骤 1 结构与范围',
        '',
        f"- 控制点 {structure['feature_count']} 个 Point，{structure['crs']}，唯一 ID {structure['unique_ids']} 个；CSV {structure['csv_rows']} 行",
        f"- 范围：({structure['bounds_lon_min']}, {structure['bounds_lat_min']}) – ({structure['bounds_lon_max']}, {structure['bounds_lat_max']})，位于美国华盛顿特区（不是成都）",
        '',
        '## 步骤 2 基准、高程与等级',
        '',
        f"- 水平基准：{stats['horizontal_datum']}；高程基准：{stats['vertical_datum']}；geoid 模型：{stats['geoid_height_m']['models']}",
        f"- county：{stats['county']}",
        f"- elev_m：非空 {stats['elev_m']['non_null']}，min {stats['elev_m']['min']}，max {stats['elev_m']['max']}，mean {stats['elev_m']['mean']}",
        f"- geoid_height_m：非空 {stats['geoid_height_m']['non_null']}，min {stats['geoid_height_m']['min']}，max {stats['geoid_height_m']['max']}，mean {stats['geoid_height_m']['mean']}",
        f"- 椭球高非空 {stats['ellipsoid_height_m_non_null']}；同时有正高与椭球高 {stats['both_elev_and_ellipsoid']['count']} 个，h−H 范围 {stats['both_elev_and_ellipsoid']['diff_h_minus_H_min']} ~ {stats['both_elev_and_ellipsoid']['diff_h_minus_H_max']}，均值 {stats['both_elev_and_ellipsoid']['diff_h_minus_H_mean']} m",
        f"- pos_order：{stats['pos_order']}；vert_order：{stats['vert_order']}",
        '',
        '## 步骤 3 坐标正反算',
        '',
        f"- {REF_PID}：lat {fwd_inv['lat']}，lon {fwd_inv['lon']}；记录 easting {fwd_inv['easting_recorded']} / northing {fwd_inv['northing_recorded']}；复算 {fwd_inv['easting_recomputed']} / {fwd_inv['northing_recomputed']}；差 {fwd_inv['delta_e_m']} m（东）/ {fwd_inv['delta_n_m']} m（北）",
        f"- 反算经纬度差：{fwd_inv['inverse_lon_delta_deg']:.3e}° / {fwd_inv['inverse_lat_delta_deg']:.3e}°；全 681 点正算最大残差 {fwd_inv['all_points_max_abs_delta_e_m']} m（东）/ {fwd_inv['all_points_max_abs_delta_n_m']} m（北）",
        f"- 属性：elev_m {fwd_inv['elev_m']}，geoid_height_m {fwd_inv['geoid_height_m']}，marker {fwd_inv['marker']}",
        '',
        '## 步骤 4 故意用错 CRS',
        '',
        f"- 把 ({fwd_inv['lon']}, {fwd_inv['lat']}) 当作 EPSG:3857 再转 4326 → ({wrong_crs['wrong_result_lon']}, {wrong_crs['wrong_result_lat']})，距正确位置约 {wrong_crs['distance_from_correct_km']} km",
        f"- 华盛顿到天府广场大圆距离约 {dc_chengdu_km} km；easting 范围 {wrong_crs['easting_as_lon_range']}、northing 范围 {wrong_crs['northing_as_lat_range']} 也直接暴露“不是经纬度”",
        '',
        '## 步骤 5 高程基准关系',
        '',
        f"- 33 个点 h−H 均值 {height_rel['h_minus_H_mean_m']} m；geoid 均值 {height_rel['geoid_mean_m']} m；范围 {height_rel['geoid_range_m']}",
        '- 公式 h ≈ H + N；N 为负，椭球高低于正高约 32 m；GEOID18 仅适用美国',
        '',
        '## 步骤 6 RTK → CSV → GPKG → 落图（教学模拟）',
        '',
        f"- outputs/rtk_demo.csv（3 行）→ outputs/rtk_points.gpkg（图层 rtk_points，{rtk_check['feature_count']} 点，{rtk_check['crs']}）",
        f"- fix_status：{rtk_check['fix_status']}；范围 {rtk_check['bounds']}（成都中心城区）",
        '- 教学模拟数据，不是真实外业成果；真实项目须补基准站/CORS、天线高、精度评定与复测规则',
        '',
        '## 步骤 7 AI 审计',
        '',
        '- 见 outputs/ai_audit.md（9 项审计清单 + 3 条纠正 + RTK 字段清单）',
        '',
    ]
    du.write_text(OUT / 'results.md', '\n'.join(results_md))

    stats_out = {
        'structure': structure,
        'stats': stats,
        'forward_inverse': fwd_inv,
        'wrong_crs': wrong_crs,
        'height_relation': height_rel,
        'rtk_simulation': rtk_check,
    }
    du.write_json(OUT / 'control_points_stats.json', stats_out)

    summary = {
        'episode': '1-16',
        'title': 'GIS 里的坐标从哪来？测量学与 GNSS 入门',
        'control_points': {'count': 681, 'crs': 'EPSG:4326', 'bounds': bounds, 'is_washington_dc': True,
                           'horizontal_datum': 'NAD 83', 'vertical_datum': stats['vertical_datum']},
        'stats': stats,
        'forward_inverse': fwd_inv,
        'wrong_crs': wrong_crs,
        'height_relation': height_rel,
        'rtk_simulation': rtk_check,
        'ai_audit': {'file': 'outputs/ai_audit.md', 'checklist_items': 9, 'corrections': 3},
        'figures': ['outputs/dc_control_points_map.png', 'outputs/elevation_datum.png',
                    'outputs/wrong_crs_world.png', 'outputs/rtk_map.png'],
        'outputs': ['outputs/summary.json', 'outputs/results.md', 'outputs/control_points_stats.json',
                    'outputs/ai_audit.md', 'outputs/dc_control_points_map.png', 'outputs/elevation_datum.png',
                    'outputs/wrong_crs_world.png', 'outputs/rtk_map.png', 'outputs/rtk_demo.csv', 'outputs/rtk_points.gpkg'],
        'checks_passed': True,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(f'完成 1-16：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
