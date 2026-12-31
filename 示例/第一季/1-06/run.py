# -*- coding: utf-8 -*-
"""1-06 示例：PostGIS 等价空间 SQL 的本机独立验证 + 可审查的目标环境配置。

无 Docker/PostGIS 服务端时，本脚本用 geopandas/Shapely 逐条复算 10 条 SQL 的预期结果，
并生成可拿到 PostGIS 环境执行的 SQL、docker-compose 与验证说明。所有数字来自真实课程数据。
"""
from __future__ import annotations

import csv
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd
from osgeo import gdal, osr
from shapely.geometry import box
from shapely.ops import unary_union

random.seed(2026)
np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
SQL_DIR = du.ensure_dir(EP_DIR / 'sql')
OPS_DIR = du.ensure_dir(EP_DIR / 'ops')
DATA = REPO_ROOT / '数据'
OSM = DATA / '02_城市OSM/chengdu_osm.gpkg'
EQ = DATA / '11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'


def log(msg: str) -> None:
    print(f'[1-06] {msg}', flush=True)


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    parks = gpd.read_file(OSM, layer='parks')
    hospitals = gpd.read_file(OSM, layer='hospitals')
    pois = gpd.read_file(OSM, layer='pois')
    universities = gpd.read_file(OSM, layer='universities')
    water = gpd.read_file(OSM, layer='water')
    eq = gpd.read_file(EQ)
    log(f'读取完成: parks={len(parks)} hospitals={len(hospitals)} pois={len(pois)} eq={len(eq)} water={len(water)}')

    # ---------- SQL 1: 总量 ----------
    counts = {'parks': len(parks), 'hospitals': len(hospitals), 'pois': len(pois), 'eq': len(eq)}
    # ---------- SQL 2: 属性过滤 ----------
    emerg_yes = int((hospitals['emergency'] == 'yes').sum())
    parks_gt_10ha = int((parks['area_m2'].astype(float) > 100000).sum())
    parks_name_gongyuan = int(parks['name'].fillna('').str.contains('公园').sum())
    # ---------- SQL 3: 范围查询（S2 外框，从真实影像范围读取并转 EPSG:4326） ----------
    s2_tif = DATA / '03_遥感影像/s2_l2a_20230903_stack.tif'
    ds = gdal.Open(str(s2_tif))
    gt = ds.GetGeoTransform(); s2_w, s2_h = ds.RasterXSize, ds.RasterYSize
    xs = [gt[0], gt[0] + s2_w * gt[1], gt[0] + s2_w * gt[1], gt[0]]
    ys = [gt[3], gt[3], gt[3] + s2_h * gt[5], gt[3] + s2_h * gt[5]]
    src_srs = osr.SpatialReference(wkt=ds.GetProjection()); src_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst_srs = osr.SpatialReference(); dst_srs.ImportFromEPSG(4326); dst_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(src_srs, dst_srs)
    pts = [ct.TransformPoint(x, y) for x, y in zip(xs, ys)]
    lon = [p[0] for p in pts]; lat = [p[1] for p in pts]
    s2_extent = {'west': min(lon), 'south': min(lat), 'east': max(lon), 'north': max(lat)}
    # 与文案/目标 SQL 完全一致：使用 SQL 中 ST_MakeEnvelope 的四舍五入外框（实际影像范围仅作参考）
    s2box = box(103.8787, 30.6100, 104.0511, 30.7250)
    log(f'S2 堆栈实际范围 EPSG:4326 ≈ {s2_extent}；SQL 使用四舍五入外框 103.8787,30.6100,104.0511,30.7250')
    s2_counts = {
        'parks_intersects': int(parks.geometry.intersects(s2box).sum()),
        'hospitals_intersects': int(hospitals.geometry.intersects(s2box).sum()),
        'pois_within': int(pois.geometry.within(s2box).sum()),
    }
    # ---------- SQL 4/5/7/8: 米制邻近（EPSG:32648） ----------
    h2 = hospitals.to_crs(32648)
    p2 = parks.to_crs(32648)
    pois2 = pois.to_crs(32648)
    u2 = universities.to_crs(32648)
    w2 = water.to_crs(32648)
    huaxi = h2.loc[h2['name'] == '华西医院']
    du.check(len(huaxi) == 1, '华西医院唯一匹配')
    huaxi_pt = huaxi.geometry.representative_point().iloc[0]
    huaxi_geom = huaxi.geometry.iloc[0]
    pois_500 = int((pois2.geometry.distance(huaxi_pt) <= 500).sum())
    parks_1km = int((p2.geometry.distance(huaxi_pt) <= 1000).sum())
    hosp_1km = int((h2.geometry.distance(huaxi_pt) <= 1000).sum())

    # SQL 7: 1 km 缓冲并集 vs 简单求和
    buf_each = p2.geometry.buffer(1000)
    buf_union = unary_union(buf_each)
    union_km2 = float(buf_union.area / 1e6)
    sum_km2 = float(buf_each.area.sum() / 1e6)
    hosp_inside = int(h2.geometry.representative_point().within(buf_union).sum())
    pois_inside = int(pois2.geometry.within(buf_union).sum())
    univ_inside = int(u2.geometry.representative_point().within(buf_union).sum())
    water_inside_km2 = float(w2.geometry.intersection(buf_union).area.sum() / 1e6)

    # 医院代表点到最近公园面的距离（用于“医院到最近公园”口径）
    parks_union = unary_union(p2.geometry)
    dist_to_park = h2.geometry.representative_point().distance(parks_union)
    hosp_near = {
        'median_m': round(float(np.median(dist_to_park)), 1),
        'max_m': round(float(dist_to_park.max()), 1),
        'le_500': int((dist_to_park <= 500).sum()),
        'le_1000': int((dist_to_park <= 1000).sum()),
    }

    # SQL 8: 每院 1 km 内公园数（医院面到公园面距离 <= 1000，与文本“面距离”口径一致）
    join_p = gpd.sjoin(
        h2[['name', 'geometry']],
        p2[['name', 'geometry']].rename(columns={'name': 'park_name'}),
        how='left', predicate='dwithin', distance=1000,
    )
    per_hosp = join_p.groupby('name')['park_name'].count().sort_values(ascending=False)
    top_hosp = [{'name': str(k), 'parks_1km': int(v)} for k, v in per_hosp.head(10).items()]
    max_parks = int(per_hosp.max())

    # SQL 5: 最近邻地震（以成都中心点 104.0668, 30.5728，EPSG:32648 平面距离）
    cd_pt = gpd.GeoSeries.from_wkt(['POINT (104.0668 30.5728)'], crs=4326).to_crs(32648).iloc[0]
    eq2 = eq.to_crs(32648)
    eq_dist = eq2.geometry.distance(cd_pt)
    eq_dist_km = np.round(eq_dist.to_numpy() / 1000.0, 3)
    nearest_idx = int(np.argmin(eq_dist_km))
    nearest = eq.iloc[nearest_idx]
    nearest_eq = {
        'place': str(nearest['place']), 'mag': float(nearest['mag']), 'year': int(nearest['year']),
        'depth_km': float(nearest['depth_km']), 'dist_km': float(eq_dist_km[nearest_idx]),
    }

    # SQL 6/9: 魔数聚合与年计数
    eq_mag6 = int((eq['mag'] >= 6).sum())
    eq_mag7 = int((eq['mag'] >= 7).sum())
    eq_depth_lt10 = int((eq['depth_km'] < 10).sum())
    years = {int(k): int(v) for k, v in eq['year'].value_counts().sort_index().items()}

    # ---------- 断言：与文案/独立验证值逐项对齐 ----------
    du.check(counts == {'parks': 352, 'hospitals': 129, 'pois': 6942, 'eq': 66453}, f'总量 {counts}')
    du.check(emerg_yes == 16 and parks_gt_10ha == 26 and parks_name_gongyuan == 80, '属性过滤 16/26/80')
    du.check(s2_counts == {'parks_intersects': 153, 'hospitals_intersects': 48, 'pois_within': 2175}, f'S2 范围 {s2_counts}')
    du.check(pois_500 == 21 and parks_1km == 8 and hosp_1km == 8, '华西 500m POI=21 / 1km 公园=8 / 医院=8')
    du.check(abs(union_km2 - 246.51) < 0.02 and abs(sum_km2 - 1385.07) < 0.02, '缓冲并集 246.51 / 求和 1385.07 km²')
    du.check(hosp_inside == 107 and pois_inside == 6921 and univ_inside == 28, '并集覆盖 107/6921/28')
    du.check(hosp_near['le_500'] == 84 and hosp_near['le_1000'] == 107 and abs(hosp_near['median_m'] - 397.5) < 0.1 and abs(hosp_near['max_m'] - 5096.6) < 0.1, f'医院到最近公园 {hosp_near}')
    du.check(eq_mag6 == 1237 and eq_mag7 == 128 and eq_depth_lt10 == 1937, '地震聚合 1237/128/1937')
    du.check(years == {2015: 7121, 2016: 7423, 2017: 6356, 2018: 7484, 2019: 7188, 2020: 6493, 2021: 8936, 2022: 7765, 2023: 7546, 2024: 141}, '地震年计数')
    du.check(nearest_eq['place'] == '43 km SSE of Deyang, China' and abs(nearest_eq['mag'] - 4.8) < 1e-9 and nearest_eq['year'] == 2020 and abs(nearest_eq['dist_km'] - 49.34) < 0.05, f'最近地震 {nearest_eq}')

    # ---------- 写出结构化结果 ----------
    sql_rows = [
        ('01 总量', 'osm_parks / osm_hospitals / osm_pois / eq', '352 / 129 / 6942 / 66453', 'COUNT(*)'),
        ('02 属性过滤', 'emergency=yes / area_m2>100000 / name LIKE %公园%', f'{emerg_yes} / {parks_gt_10ha} / {parks_name_gongyuan}', 'WHERE'),
        ('03 S2 外框范围', 'parks ∩ / hospitals ∩ / pois ⊂ S2 box', f"{s2_counts['parks_intersects']} / {s2_counts['hospitals_intersects']} / {s2_counts['pois_within']}", 'ST_MakeEnvelope + ST_Intersects/ST_Within'),
        ('04 华西 500m POI', 'distance(poi, 华西医院 representative_point) <= 500 m', f'{pois_500}', 'ST_DWithin + ST_Transform(32648)'),
        ('05 最近邻地震', '成都中心点 32648 平面距离最近 1 条', f"{nearest_eq['dist_km']:.2f} km, M{nearest_eq['mag']}, {nearest_eq['year']}, {nearest_eq['place']}", 'ORDER BY <-> LIMIT 1'),
        ('06 地震聚合', 'mag>=6 / mag>=7 / depth_km<10', f'{eq_mag6} / {eq_mag7} / {eq_depth_lt10}', 'COUNT WHERE'),
        ('07 1km 缓冲并集', 'ST_Union(ST_Buffer(parks,1000)) 面积', f'{union_km2:.2f} km²（简单求和 {sum_km2:.2f}）', 'ST_Buffer + ST_Union + ST_Area'),
        ('08 每院 1km 内公园数', '医院面到公园面距离 <=1000 m，Top10', f'最多 {max_parks} 个 / 医院: ' + '；'.join(f"{x['name']}={x['parks_1km']}" for x in top_hosp[:3]), 'LEFT JOIN + ST_DWithin + GROUP BY'),
        ('09 地震年计数', 'GROUP BY year', ', '.join(f'{y}:{v}' for y, v in years.items()), 'GROUP BY'),
        ('10 索引与计划', 'GiST 索引 + EXPLAIN (ANALYZE, BUFFERS)', '未在本机 PostGIS 实跑；SQL 见 sql/20_index_explain.sql', 'CREATE INDEX USING GIST / EXPLAIN'),
    ]
    du.write_csv(OUT / 'sql_results.csv', [dict(zip(['query', 'logic', 'local_result', 'postgis_construct'], r)) for r in sql_rows],
                 ['query', 'logic', 'local_result', 'postgis_construct'])

    # 年计数表
    du.write_csv(OUT / 'eq_year_counts.csv', [{'year': y, 'count': v} for y, v in years.items()], ['year', 'count'])

    # 每院 1km 内公园数 Top10
    du.write_csv(OUT / 'hospital_top_parks_1km.csv', top_hosp, ['name', 'parks_1km'])

    # ---------- 地图 1：1 km 缓冲并集 + 医院 + 公园 ----------
    fig, ax = plt.subplots(figsize=(9.5, 7.4))
    gpd.GeoSeries([buf_union], crs=32648).plot(ax=ax, color='#fde68a', edgecolor='#b45309', linewidth=1.2, alpha=0.55, label='公园 1 km 缓冲并集')
    p2.plot(ax=ax, color='#16a34a', edgecolor='#14532d', linewidth=0.3, markersize=8, alpha=0.9, label=f'公园（{len(p2)} 个面）')
    h2.plot(ax=ax, color='#dc2626', markersize=8, alpha=0.85, label=f'医院（{len(h2)} 家）')
    ax.set_title('成都公园 1 公里缓冲并集与医院分布（EPSG:32648 米制）', fontsize=13)
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92)
    ax.text(0.99, 0.01, f'并集面积 {union_km2:.2f} km²（简单求和 {sum_km2:.2f} km² 会重复计算重叠）\n并入医院 {hosp_inside}/{len(h2)}（{hosp_inside/len(h2)*100:.1f}%）｜数据 © OpenStreetMap contributors (ODbL 1.0)',
            transform=ax.transAxes, ha='right', va='bottom', fontsize=7.5, color='#334155')
    du.add_figure_note(fig, '本机独立验证：geopandas/Shapely 复算；非 PostGIS 实跑输出。仅作教学演示，不作行政/规划依据。', y=-0.015)
    du.save_fig(fig, OUT / 'buffer_union_map.png')

    # ---------- 地图 2：华西医院 500 m 内 POI ----------
    sel_mask = pois2.geometry.distance(huaxi_pt) <= 500
    sel = pois2[sel_mask].copy()
    food_cats = ['restaurant', 'cafe', 'fast_food', 'bar']
    food = sel[sel['amenity'].isin(food_cats)]
    fig, ax = plt.subplots(figsize=(8.6, 7.2))
    gpd.GeoSeries([huaxi_geom.buffer(500)], crs=32648).plot(ax=ax, color='#fee2e2', edgecolor='#b91c1c', linewidth=1.4, linestyle='--', alpha=0.55, label='华西医院 500 m 缓冲')
    h2[h2['name'] == '华西医院'].plot(ax=ax, color='#991b1b', edgecolor='white', linewidth=0.8, label='华西医院')
    sel[~sel.index.isin(food.index)].plot(ax=ax, color='#64748b', markersize=11, alpha=0.65, label=f'其他 POI（{len(sel)-len(food)}）')
    food.plot(ax=ax, color='#f59e0b', edgecolor='#78350f', linewidth=0.5, markersize=22, label=f'餐饮类 POI（{len(food)}）')
    ax.set_title('华西医院 500 米内 POI（distance ≤ 500 m，EPSG:32648）', fontsize=13)
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92)
    vc = food['amenity'].value_counts().to_dict()
    ax.text(0.99, 0.01, f'500 m 内 POI {len(sel)} 个，其中餐饮类 {len(food)} 个：' + '、'.join(f'{k} {v}' for k, v in vc.items()) + '\n口径：以华西医院面 representative_point 为圆心｜数据 © OpenStreetMap contributors (ODbL 1.0)',
            transform=ax.transAxes, ha='right', va='bottom', fontsize=7.5, color='#334155')
    du.add_figure_note(fig, '本机独立验证：geopandas/Shapely 复算；PostGIS 目标 SQL 见 sql/10_queries.sql（未在本机实跑）。', y=-0.015)
    du.save_fig(fig, OUT / 'huaxi_500m_map.png')

    du.write_text(OUT / 'unverified_external_note.md', '\n'.join([
        '# 外部环境未实跑说明（1-06）',
        '',
        '- 本机无 Docker、无 PostgreSQL/PostGIS 服务端；步骤 1–3、6–7 的容器启动、`ogr2ogr` 导入与 `EXPLAIN` 均**未在本机实跑**。',
        '- 本脚本已用 geopandas/Shapely 独立复算 10 条 SQL 的预期结果，并逐项断言通过；`sql/` 与 `ops/` 保留目标环境可执行文件。',
        '- `EXPLAIN (ANALYZE, BUFFERS)` 的计划节点（Seq Scan / Index Scan / Bitmap Index Scan）与耗时不作承诺，需在现场环境运行后记录；本示例未伪造任何耗时。',
        '- 容器口令通过 `POSTGRES_PASSWORD` 环境变量注入，仅用于本地教学；端口只绑定 127.0.0.1。',
    ]) + '\n')

    summary = {
        'episode': '1-06',
        'title': 'PostGIS 第一次跑通：10 条 SQL 解决空间问题',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'environment': {'python': sys.version.split()[0], 'geopandas': gpd.__version__, 'postgis_service': 'not available (local verification only)'},
        'counts': counts,
        'filters': {'emergency_yes': emerg_yes, 'parks_area_gt_100000': parks_gt_10ha, 'parks_name_contains_gongyuan': parks_name_gongyuan},
        's2_bbox': {'actual_raster_extent_epsg4326': {k: round(v, 4) for k, v in s2_extent.items()}, 'sql_envelope': [103.8787, 30.61, 104.0511, 30.725], 'parks_intersects': s2_counts['parks_intersects'], 'hospitals_intersects': s2_counts['hospitals_intersects'], 'pois_within': s2_counts['pois_within']},
        'huaxi': {'pois_500m': pois_500, 'parks_1km': parks_1km, 'hospitals_1km': hosp_1km},
        'buffer_1km': {'union_km2': round(union_km2, 2), 'sum_km2': round(sum_km2, 2), 'hosp_inside': hosp_inside, 'pois_inside': pois_inside, 'universities_inside': univ_inside, 'water_inside_km2': round(water_inside_km2, 2)},
        'hospital_to_nearest_park_m': hosp_near,
        'hospital_top_parks_1km': top_hosp,
        'earthquake': {'mag_ge_6': eq_mag6, 'mag_ge_7': eq_mag7, 'depth_lt_10': eq_depth_lt10, 'year_counts': years, 'nearest': nearest_eq},
        'postgis_explain_executed': False,
        'postgis_explain_note': '环境前提，未在本机实跑；计划节点与耗时需在 PostGIS 环境记录，不承诺固定值。',
        'checks_passed': 11,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s；输出目录 {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())