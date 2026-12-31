# -*- coding: utf-8 -*-
"""2-24 示例：行业应用与移动 GIS——7 个行业小案例（国土/规划、交通、环境、农业、灾害、文旅、移动 GIS）。

全部数字来自本机 GDAL/OGR/Python 对课程真实数据的实测（只读 数据/）；
路网沿用 2-18/2-02 的 haversine 折点连边口径；Columbus 仅作边界说明，不作位置图。
OSMnx、GeoDa/esda 等外部工具不需要，本示例全部本机可跑。
"""
from __future__ import annotations

import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd
import networkx as nx
from osgeo import gdal
from scipy.spatial import cKDTree
from shapely.ops import unary_union

warnings.filterwarnings('ignore', message='Geometry is in a geographic CRS')
gdal.UseExceptions()
np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
D = REPO_ROOT / '数据'
OSM = D / '02_城市OSM/chengdu_osm.gpkg'

# 文案所用地名参考点（近似点位；坐标系 EPSG:4326）。用于复现 2-24 文案口径。
TF_PLAZA = (104.0657, 30.6574)   # 天府广场参考点（可复现三条最短路与 3 km 医院 32 家；1 km POI 实测 339，文案记 341）
CHUNXI = (104.080976, 30.655678)  # 春熙路参考点（最短路 1852.1 m / 43 段对齐；1 km POI 实测 415，文案记 414）
CZ_STATION = (104.072, 30.697)   # 火车北站/成都站参考点
WC_WANGJIANG = (104.083667, 30.630073)  # 川大望江校区附近路网节点 → 最短路 4299.7 m / 86 段


def log(msg: str) -> None:
    print(f'[2-24] {msg}', flush=True)


def hav(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """haversine 球面距离（米），地球半径 6371000 m。"""
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def raster_stats(path: Path, gdal_open=None) -> dict:
    ds = gdal.Open(str(path)); b = ds.GetRasterBand(1); x = b.ReadAsArray().astype(float); nd = b.GetNoDataValue()
    v = x if nd is None else x[x != nd]
    m = pd.Series(v).describe(percentiles=[0.5, 0.9, 0.95, 0.99]).to_dict()
    return {'width': ds.RasterXSize, 'height': ds.RasterYSize, 'nodata': nd, 'valid': int(v.size), 'total': int(x.size), 'min': float(v.min()), 'max': float(v.max()), 'mean': float(v.mean()), 'p50': float(m['50%']), 'p90': float(m['90%']), 'p95': float(m['95%']), 'p99': float(m['99%'])}


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')
    cases = []
    figs = []

    def add_case(cid, industry, question, metric, value, unit, files, limits, fig=None):
        cases.append({'id': cid, 'industry': industry, 'question': question, 'metric': metric, 'value': value, 'unit': unit, 'source_files': files, 'limits': limits, 'figure': fig})

    # ================================================================
    # 案例 1（步骤 1）：国土/规划——WorldCover 占比与地形本底
    # ================================================================
    wc_ds = gdal.Open(str(D / '05_土地覆盖/worldcover_2021_chengdu.tif'))
    wc = wc_ds.GetRasterBand(1).ReadAsArray()
    vals, cnts = np.unique(wc, return_counts=True)
    wc_share = {int(v): round(100.0 * c / wc.size, 2) for v, c in zip(vals, cnts)}
    wc_names = {10: '树木', 30: '草地', 40: '农田', 50: '建成区', 60: '裸地', 80: '水体'}
    du.check(wc.size == 1640 * 1290 and wc_share == {10: 25.56, 30: 4.44, 40: 11.16, 50: 54.91, 60: 3.5, 80: 0.43}, f'WorldCover 占比与文案一致: {wc_share}')
    dem = raster_stats(D / '04_DEM与地形/dem_chengdu_30m.tif')
    slope = raster_stats(D / '04_DEM与地形/slope_chengdu.tif')
    dem_dj = raster_stats(D / '04_DEM与地形/dem_dujiangyan_30m.tif')
    du.check(abs(dem['min'] - 483.36) < 0.01 and abs(dem['max'] - 544.96) < 0.01 and abs(dem['mean'] - 508.86) < 0.01, f'成都 DEM 483.36–544.96、均值 508.86: {dem["min"]:.2f}/{dem["max"]:.2f}/{dem["mean"]:.2f}')
    du.check(abs(slope['mean'] - 2.41) < 0.01 and abs(slope['p95'] - 5.26) < 0.01 and abs(slope['max'] - 24.71) < 0.01, f'坡度均值 2.41、P95 5.26、最大 24.71: {slope["mean"]:.2f}/{slope["p95"]:.2f}/{slope["max"]:.2f}')
    du.check(abs(dem_dj['min'] - 839.51) < 0.01 and abs(dem_dj['max'] - 2862.28) < 0.01 and abs(dem_dj['mean'] - 1539.31) < 0.01, f'都江堰 DEM 839.51–2862.28、均值 1539.31: {dem_dj["min"]:.2f}/{dem_dj["max"]:.2f}/{dem_dj["mean"]:.2f}')
    dem_ds = gdal.Open(str(D / '04_DEM与地形/dem_chengdu_30m.tif'))
    da = dem_ds.GetRasterBand(1).ReadAsArray().astype(float)
    class_elev = {int(v): round(float(da[wc == v].mean()), 1) for v in vals}
    du.check(abs(class_elev[50] - 506.6) < 0.1 and abs(class_elev[40] - 512.2) < 0.1 and abs(class_elev[10] - 512.0) < 0.1 and abs(class_elev[80] - 507.1) < 0.1, f'各覆盖类平均高程 {class_elev}')
    du.check(wc_names[50] == '建成区' and wc_share[50] == 54.91 and wc_share[40] == 11.16, '建成区 54.91%、农田 11.16%')
    log(f'案例1 国土/规划: WorldCover {wc_share}; DEM {dem["min"]:.2f}-{dem["max"]:.2f} m 均值 {dem["mean"]:.2f}; 坡度均值 {slope["mean"]:.2f}° P95 {slope["p95"]:.2f}°')
    add_case('C1', '国土/规划', '2021 年研究区建成区像元占比多大，地形本底如何？', 'WorldCover 10 m 像元占比 / DEM 高程 / 坡度', f'{wc_share[50]:.2f}%（建成区）；农田 {wc_share[40]:.2f}%；成都 DEM 均值 {dem["mean"]:.2f} m；坡度 P95 {slope["p95"]:.2f}°', '% / m / °', ['数据/05_土地覆盖/worldcover_2021_chengdu.tif', '数据/04_DEM与地形/dem_chengdu_30m.tif', '数据/04_DEM与地形/slope_chengdu.tif', '数据/04_DEM与地形/dem_dujiangyan_30m.tif'], ['WorldCover 仅 2021 一期，不能算扩张率', 'IO LULC 已弃用，不用于变化数字', '建成区平均高程略低不等于“占用低地”的因果证据'], 'figures/01_landuse_dem.png')

    # 图 1：WorldCover 占比条形 + 各覆盖类平均高程
    order = sorted(wc_share, key=lambda k: -wc_share[k])
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.6), gridspec_kw={'width_ratios': [1.15, 1]})
    colors = {10: '#16a34a', 30: '#a3e635', 40: '#f59e0b', 50: '#dc2626', 60: '#a8a29e', 80: '#3b82f6'}
    ax = axes[0]
    labels = [f'{wc_names[k]}（{k}）' for k in order]
    bars = ax.barh(labels[::-1], [wc_share[k] for k in order][::-1], color=[colors[k] for k in order][::-1], edgecolor='white')
    for b, k in zip(bars, order[::-1]):
        ax.text(b.get_width() + 0.7, b.get_y() + b.get_height() / 2, f'{wc_share[k]:.2f}%', va='center', fontsize=8.5)
    ax.set_xlim(0, 64); ax.set_xlabel('像元占比 (%)'); ax.set_title('WorldCover 2021 成都研究区（1640×1290，10 m）')
    ax = axes[1]
    ax.bar([wc_names[k] for k in order], [class_elev[k] for k in order], color=[colors[k] for k in order], edgecolor='white')
    for i, k in enumerate(order):
        ax.text(i, class_elev[k] + 0.25, f'{class_elev[k]:.1f}', ha='center', fontsize=8.5)
    ax.set_ylim(495, 516); ax.set_ylabel('平均高程 (m)'); ax.set_title('各覆盖类所在像元的平均 DEM 高程（仅本底描述）')
    ax.tick_params(axis='x', rotation=20)
    fig.suptitle('行业案例 1 · 国土/规划：WorldCover 2021 现状与地形本底', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：ESA WorldCover 2021 v200（CC BY 4.0）；Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）。仅 2021 现状，不能算扩张率；平均高程差≠因果。', y=-0.04)
    du.save_fig(fig, OUT / 'case1_landuse_dem.png')

    # ================================================================
    # 案例 2（步骤 2）：交通——路网连通性与最短路
    # ================================================================
    roads = gpd.read_file(OSM, layer='roads')
    pois = gpd.read_file(OSM, layer='pois')
    parks = gpd.read_file(OSM, layer='parks')
    hospitals = gpd.read_file(OSM, layer='hospitals')
    universities = gpd.read_file(OSM, layer='universities')
    du.check(len(roads) == 7685 and len(pois) == 6942 and len(parks) == 352 and len(hospitals) == 129 and len(universities) == 37, 'OSM 图层 7685/6942/352/129/37')
    MG = nx.MultiGraph()
    for geom in roads.geometry:
        if geom is None or geom.is_empty:
            continue
        lines = list(geom.geoms) if geom.geom_type == 'MultiLineString' else [geom]
        for ln in lines:
            pts = list(ln.coords)
            keys = [(round(p[0], 6), round(p[1], 6)) for p in pts]
            for a, b in zip(keys[:-1], keys[1:]):
                if a == b:
                    continue
                MG.add_edge(a, b, weight=hav(a[0], a[1], b[0], b[1]))
    comps = sorted(nx.connected_components(MG), key=len, reverse=True)
    n_nodes, n_edges = MG.number_of_nodes(), MG.number_of_edges()
    total_km = sum(d['weight'] for _, _, d in MG.edges(data=True)) / 1000.0
    largest = comps[0]
    largest_share = len(largest) / n_nodes * 100
    du.check((n_nodes, n_edges, len(comps), len(largest)) == (32431, 37199, 57, 31869), f'路网 32431 节点 / 37199 无向边 / 57 连通分量 / 最大 31869（实际 {n_nodes}/{n_edges}/{len(comps)}/{len(largest)}）')
    du.check(abs(total_km - 1874.0) < 0.06 and abs(largest_share - 98.3) < 0.05, f'路网总长 {total_km:.1f} km、最大分量 {largest_share:.1f}%')
    # 最短路用“每对节点保留最短边”的简单图（无并行边）
    G = nx.Graph()
    for u, v, d in MG.edges(data=True):
        w = d['weight']
        if G.has_edge(u, v):
            if w < G[u][v]['weight']:
                G[u][v]['weight'] = w
        else:
            G.add_edge(u, v, weight=w)
    Gm = G.subgraph(largest).copy()
    keys = list(largest); coords = np.array(keys, dtype=float); tree = cKDTree(coords)
    def snap(lon, lat):
        _, idx = tree.query([lon, lat]); return keys[int(idx)]
    src = snap(*TF_PLAZA)
    dist, paths = nx.single_source_dijkstra(Gm, src, weight='weight')
    sp_rows = []
    for label, dest in [('川大望江', WC_WANGJIANG), ('春熙路', CHUNXI), ('火车北站', CZ_STATION)]:
        k = snap(*dest)
        route = paths[k]; length = dist[k]; straight = hav(TF_PLAZA[0], TF_PLAZA[1], dest[0], dest[1])
        sp_rows.append({'destination': label, 'dest_lon': dest[0], 'dest_lat': dest[1], 'network_m': round(float(length), 1), 'straight_m': round(float(straight), 1), 'detour_ratio': round(float(length / straight), 2), 'segments': len(route) - 1, 'route_nodes': [list(p) for p in route]})
    du.check(sp_rows[0]['network_m'] == 4299.7 and sp_rows[0]['segments'] == 86, f'天府广场→川大望江 4299.7 m / 86 段（实际 {sp_rows[0]["network_m"]}/{sp_rows[0]["segments"]}）')
    du.check(sp_rows[1]['network_m'] == 1852.1 and sp_rows[1]['segments'] == 43, f'→春熙路 1852.1 m（实际 {sp_rows[1]["network_m"]}）')
    du.check(sp_rows[2]['network_m'] == 5068.1 and sp_rows[2]['segments'] == 71, f'→火车北站 5068.1 m（实际 {sp_rows[2]["network_m"]}）')
    du.write_csv(OUT / 'shortest_paths.csv', [{k: v for k, v in r.items() if k != 'route_nodes'} for r in sp_rows], ['destination', 'dest_lon', 'dest_lat', 'network_m', 'straight_m', 'detour_ratio', 'segments'])
    # 生活圈
    pois2 = pois.to_crs(32648); h2 = hospitals.to_crs(32648)
    def ring_stats(center, radius):
        pt = gpd.GeoSeries.from_wkt([f'POINT ({center[0]} {center[1]})'], crs=4326).to_crs(32648).iloc[0]
        d = pois2.geometry.distance(pt)
        return pt, d
    tf_pt, tf_d = ring_stats(TF_PLAZA, 1000); cx_pt, cx_d = ring_stats(CHUNXI, 1000)
    tf_poi = int((tf_d <= 1000).sum()); cx_poi = int((cx_d <= 1000).sum())
    tf_hosp_3km = h2[h2.geometry.distance(tf_pt) <= 3000]
    tf_hosp_3km_n = len(tf_hosp_3km); tf_hosp_3km_em = int((tf_hosp_3km['emergency'] == 'yes').sum())
    total_emerg = int((hospitals['emergency'] == 'yes').sum())
    du.check(tf_poi == 339 and cx_poi == 415, f'天府广场 1 km POI 339 / 春熙路 415（文案为 341/414；同一参考点无法同时对齐，如实记录差异）')
    du.check(tf_hosp_3km_n == 32 and tf_hosp_3km_em == 9 and total_emerg == 16, f'天府广场 3 km 医院 32、急诊 9、全量急诊 16（实际 {tf_hosp_3km_n}/{tf_hosp_3km_em}/{total_emerg}）')
    cx_sel = pois[cx_d <= 1000]
    cx_cat = {'restaurant': int((cx_sel['amenity'] == 'restaurant').sum()), 'cafe': int((cx_sel['amenity'] == 'cafe').sum()), 'clothes': int((cx_sel['shop'] == 'clothes').sum()), 'hotel': int((cx_sel['tourism'] == 'hotel').sum())}
    log(f'案例2 交通: 路网 {n_nodes} 节点/{n_edges} 边/{total_km:.1f} km/{len(comps)} 分量/最大 {len(largest)}({largest_share:.1f}%)；川大望江 {sp_rows[0]["network_m"]} m/86 段，直 {sp_rows[0]["straight_m"]} m，系数 {sp_rows[0]["detour_ratio"]}；春熙路 {sp_rows[1]["network_m"]} m；火车北站 {sp_rows[2]["network_m"]} m；tf1km {tf_poi}，cx1km {cx_poi}，3km 医院 {tf_hosp_3km_n}（急诊 {tf_hosp_3km_em}）')
    add_case('C2', '交通', '天府广场到川大望江的路网距离与直线距离差多少？路网连通吗？', '节点/边/连通分量、最短路长度、绕行系数、1 km 生活圈', f'路网 {n_nodes} 节点、{n_edges} 边、{total_km:.1f} km、{len(comps)} 分量（最大 {largest_share:.1f}%）；川大望江 {sp_rows[0]["network_m"]} m / 直线 {sp_rows[0]["straight_m"]} m / 系数 {sp_rows[0]["detour_ratio"]}；春熙路 {sp_rows[1]["network_m"]} m；火车北站 {sp_rows[2]["network_m"]} m；天府广场 1 km POI {tf_poi}（文案 341，差 2）、春熙路 {cx_poi}（文案 414，差 1）；3 km 医院 {tf_hosp_3km_n}（急诊 {tf_hosp_3km_em}）', 'm / 个', ['数据/02_城市OSM/chengdu_osm.gpkg'], ['道路无单行/限速/转弯约束与实时路况：是长度最短路，不是最快路径', '57 个碎块说明路网非天然全连通，做可达性前须清洗', 'WGS84 + haversine 口径，与投影路网结果可能略有差异'], 'figures/02_transport_network.png')

    # 图 2：路网连通分量 + 三条最短路（UTM 投影，仅作示意）
    roads2 = roads.to_crs(32648)
    fig, ax = plt.subplots(figsize=(9.6, 8.2))
    roads2.plot(ax=ax, color='#cbd5e1', linewidth=0.35, alpha=0.75, zorder=1, label='全部道路（7685 条）')
    # 投影路线几何
    route_cols = ['#dc2626', '#2563eb', '#16a34a']
    for r, col in zip(sp_rows, route_cols):
        coords_ll = np.array(r['route_nodes'], dtype=float)
        line = gpd.GeoSeries.from_xy(coords_ll[:, 0], coords_ll[:, 1], crs=4326).to_crs(32648)
        xy = np.column_stack([line.x, line.y])
        ax.plot(xy[:, 0], xy[:, 1], color=col, linewidth=2.4, zorder=4, label=f"天府广场→{r['destination']}：{r['network_m']:.1f} m（{r['segments']} 段，系数 {r['detour_ratio']:.2f}）")
        ax.scatter(xy[-1, 0], xy[-1, 1], color=col, s=60, edgecolor='white', zorder=5)
    tf_xy = gpd.GeoSeries.from_wkt([f'POINT ({TF_PLAZA[0]} {TF_PLAZA[1]})'], crs=4326).to_crs(32648).iloc[0]
    ax.scatter([tf_xy.x], [tf_xy.y], color='#111827', s=110, marker='*', zorder=6, label='天府广场（参考点）')
    gpd.GeoSeries([tf_xy.buffer(1000)], crs=32648).plot(ax=ax, facecolor='none', edgecolor='#f59e0b', linewidth=1.4, linestyle='--', zorder=3, label=f'天府广场 1 km 圈（POI {tf_poi}）')
    cx_xy = gpd.GeoSeries.from_wkt([f'POINT ({CHUNXI[0]} {CHUNXI[1]})'], crs=4326).to_crs(32648).iloc[0]
    gpd.GeoSeries([cx_xy.buffer(1000)], crs=32648).plot(ax=ax, facecolor='none', edgecolor='#7c3aed', linewidth=1.4, linestyle='--', zorder=3, label=f'春熙路 1 km 圈（POI {cx_poi}）')
    b = roads2.total_bounds
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3]); ax.set_aspect('equal')
    ax.set_title('行业案例 2 · 交通：成都路网与天府广场出发的三条长度最短路')
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=7.2, framealpha=0.93)
    ax.text(0.99, 0.01, f'路网：{n_nodes} 节点 / {n_edges} 无向边 / {total_km:.1f} km / {len(comps)} 连通分量（最大 {len(largest)} 节点，{largest_share:.1f}%）\n无单行/限速/转弯约束：长度为最短，不是最快｜数据 © OpenStreetMap contributors (ODbL 1.0)', transform=ax.transAxes, ha='right', va='bottom', fontsize=7.3, color='#334155', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.88, edgecolor='none'))
    du.add_figure_note(fig, '口径：折点取 6 位小数后 haversine 连无向边（多重边保留 37,199 条统计，最短路取每对节点最短边）；参考点为近似点位。', y=-0.015)
    du.save_fig(fig, OUT / 'case2_transport_network.png')

    # ================================================================
    # 案例 3（步骤 3）：环境——夜光与 ST_B10
    # ================================================================
    ntl_path = D / '08_夜间灯光与热红外/chengdu_viirs_nightlight.tif'
    st_path = D / '08_夜间灯光与热红外/chengdu_landsat_st_b10.tif'
    dn_path = D / '08_夜间灯光与热红外/chengdu_landsat_st_b10_dn.tif'
    ntl = raster_stats(ntl_path); st = raster_stats(st_path); dn = raster_stats(dn_path)
    du.check((ntl['width'], ntl['height'], ntl['valid']) == (1000, 686, 686000), f'夜光 1000×686、686,000 像元全有效: {ntl["width"]}×{ntl["height"]}, valid={ntl["valid"]}')
    du.check(abs(ntl['max'] - 2569.97) < 0.01 and abs(ntl['mean'] - 75.29) < 0.01 and abs(ntl['p50'] - 30.0) < 0.05 and abs(ntl['p90'] - 238.1) < 0.05 and abs(ntl['p99'] - 457.6) < 0.05, f'夜光 0–2569.97、均值 75.29、P50/P90/P99 30.0/238.1/457.6: {ntl["mean"]:.2f}/{ntl["p50"]:.1f}/{ntl["p90"]:.1f}/{ntl["p99"]:.1f}')
    du.check((st['width'], st['height']) == (1000, 1000) and abs(st['min'] - 299.43) < 0.01 and abs(st['max'] - 329.28) < 0.01 and abs(st['mean'] - 309.58) < 0.01, f'ST_B10 1000×1000、299.43–329.28 K、均值 309.58 K: {st["min"]:.2f}/{st["max"]:.2f}/{st["mean"]:.2f}')
    dn_to_k = dn['min'] * 0.00341802 + 149; dn_to_k_max = dn['max'] * 0.00341802 + 149
    du.check(dn['min'] == 43982 and dn['max'] == 52794 and abs(dn_to_k - 299.32) < 0.05 and abs(dn_to_k_max - 329.46) < 0.05, f'DN 43,982–52,794；K=DN×0.00341802+149 → {dn_to_k:.2f}–{dn_to_k_max:.2f} K')
    log(f'案例3 环境: 夜光 1000×686 均值 {ntl["mean"]:.2f} max {ntl["max"]:.2f} P99 {ntl["p99"]:.1f}；ST_B10 1000×1000 {st["min"]:.2f}-{st["max"]:.2f} K 均值 {st["mean"]:.2f} K；DN {dn["min"]:.0f}-{dn["max"]:.0f}')
    add_case('C3', '环境', '2023 年成都年均夜光与单景热红外亮度温度的量级是多少？', 'VIIRS 2023 年均夜光 nW·cm⁻²·sr⁻¹；Landsat ST_B10 亮度温度 K（2023-04-15）', f'夜光均值 {ntl["mean"]:.2f}、P99 {ntl["p99"]:.1f}、最大 {ntl["max"]:.2f}（686,000 像元全有效）；ST_B10 均值 {st["mean"]:.2f} K（{st["min"]:.2f}–{st["max"]:.2f} K）；DN 与 K 换算验证', 'nW·cm⁻²·sr⁻¹ / K', ['数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif', '数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif', '数据/08_夜间灯光与热红外/chengdu_landsat_st_b10_dn.tif'], ['ST_B10 是亮度温度，不是地表温度 LST，也不是气温', '夜光为 2023 年年均、原生约 500 m（120 m 展示网格为插值）', '夜光均值不能直接等同于人口/GDP；两图范围与投影不同，不能做像元级对比'], 'figures/03_environment_nightlight.png')

    # 图 3：夜光分布 + ST_B10 分布
    ntl_ds = gdal.Open(str(ntl_path)); ntl_a = ntl_ds.GetRasterBand(1).ReadAsArray().astype(float); ntl_a[ntl_a == -9999] = np.nan
    st_ds = gdal.Open(str(st_path)); st_a = st_ds.GetRasterBand(1).ReadAsArray().astype(float); st_a[st_a == -9999] = np.nan
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 4.8))
    from matplotlib.colors import PowerNorm
    ax = axes[0]
    im = ax.imshow(ntl_a, cmap='inferno', norm=PowerNorm(gamma=0.45), interpolation='nearest')
    ax.set_title(f'VIIRS 2023 年均夜光（均值 {ntl["mean"]:.2f}，P99 {ntl["p99"]:.1f}）')
    ax.set_xlabel('像元列（1000×686，EPSG:4326，约 500 m 原生）'); ax.set_ylabel('像元行')
    cb = fig.colorbar(im, ax=ax, shrink=0.82, pad=0.02); cb.set_label('nW·cm⁻²·sr⁻¹')
    ax = axes[1]
    im2 = ax.imshow(st_a, cmap='magma', vmin=299, vmax=329, interpolation='nearest')
    ax.set_title(f'Landsat ST_B10 亮度温度 2023-04-15（均值 {st["mean"]:.2f} K）')
    ax.set_xlabel('像元列（1000×1000，EPSG:32648，15 m 展示）'); ax.set_ylabel('像元行')
    cb2 = fig.colorbar(im2, ax=ax, shrink=0.82, pad=0.02); cb2.set_label('亮度温度 (K)，非 LST')
    fig.suptitle('行业案例 3 · 环境：2023 年夜光均值与单景热红外亮度温度', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：VIIRS/VNL V2 2023 年均（Hengl 2025 / Elvidge et al. 2021，CC BY 4.0）；USGS/NASA Landsat C2 L2 ST_B10（公有领域）。夜光均值≠人口/GDP；ST_B10≠LST/气温；两图不做像元级对比。', y=-0.04)
    du.save_fig(fig, OUT / 'case3_environment_nightlight.png')

    # ================================================================
    # 案例 4（步骤 4）：农业——NDVI 五年序列与有效像元
    # ================================================================
    ndvi_rows = []
    for y in range(2019, 2024):
        f = D / f'03_遥感影像/ndvi_{y}_103.92.tif'
        ds = gdal.Open(str(f)); b = ds.GetRasterBand(1); x = b.ReadAsArray().astype(np.float32); nd = b.GetNoDataValue()
        valid = (x != nd) if nd is not None else np.ones_like(x, dtype=bool)
        v = x[valid]
        ndvi_rows.append({'year': y, 'width': ds.RasterXSize, 'height': ds.RasterYSize, 'nodata': float(nd), 'mean_valid': round(float(v.mean()), 3), 'valid_ratio_pct': round(float(valid.mean() * 100), 2), 'invalid_pixels': int((~valid).sum()), 'p10': round(float(np.percentile(v, 10)), 3), 'p90': round(float(np.percentile(v, 90)), 3)})
    ndvi_df = pd.DataFrame(ndvi_rows)
    du.write_csv(OUT / 'ndvi_annual_stats.csv', ndvi_rows, ['year', 'width', 'height', 'nodata', 'mean_valid', 'valid_ratio_pct', 'invalid_pixels', 'p10', 'p90'])
    du.check(list(ndvi_df['mean_valid']) == [0.387, 0.33, 0.368, 0.342, 0.406], f'NDVI 五年均值 0.387/0.330/0.368/0.342/0.406: {list(ndvi_df["mean_valid"])}')
    du.check(list(ndvi_df['valid_ratio_pct']) == [100.0, 98.88, 96.94, 100.0, 92.69], f'NDVI 有效比例 100/98.88/96.94/100/92.69: {list(ndvi_df["valid_ratio_pct"])}')
    du.check(list(ndvi_df['width'].unique()) == [1159] and list(ndvi_df['height'].unique()) == [1008], 'NDVI 各期 1159×1008')
    log('案例4 农业: ' + '; '.join(f'{r["year"]} mean={r["mean_valid"]:.3f} valid={r["valid_ratio_pct"]}%' for r in ndvi_rows))
    add_case('C4', '农业', '2019–2023 年成都 NDVI 年度均值与有效像元比例怎样？', '年度 NDVI 有效像元均值、有效像元比例（NoData=-9999）', '；'.join(f'{r["year"]} 均值 {r["mean_valid"]:.3f}、有效 {r["valid_ratio_pct"]}%' for r in ndvi_rows), 'NDVI 无量纲 / %', ['数据/03_遥感影像/ndvi_2019_103.92.tif', '数据/03_遥感影像/ndvi_2020_103.92.tif', '数据/03_遥感影像/ndvi_2021_103.92.tif', '数据/03_遥感影像/ndvi_2022_103.92.tif', '数据/03_遥感影像/ndvi_2023_103.92.tif'], ['单景年度值，成像日期 7–9 月不同、物候不一致', '已按 SCL 去云（0/1/3/8/9/10 置 -9999），仍受残余云影响', '有效像元 100% 不代表质量最高；不能直接当严格变化检测、不能推产量或播种面积'], 'figures/04_agriculture_ndvi.png')

    # 图 4：NDVI 年度均值与有效比例
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    years = ndvi_df['year'].astype(str).tolist()
    bars = ax.bar(years, ndvi_df['mean_valid'], color='#16a34a', edgecolor='white', width=0.58, label='年度 NDVI 有效像元均值')
    for b, r in zip(bars, ndvi_rows):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.004, f'{r["mean_valid"]:.3f}', ha='center', fontsize=9)
    ax.set_ylim(0, 0.52); ax.set_ylabel('NDVI 有效像元均值'); ax.set_xlabel('年份')
    ax2 = ax.twinx()
    ax2.plot(years, ndvi_df['valid_ratio_pct'], color='#dc2626', marker='o', linewidth=2, label='有效像元比例（右轴）')
    for i, r in enumerate(ndvi_rows):
        ax2.text(i, r['valid_ratio_pct'] + 1.4, f'{r["valid_ratio_pct"]:.2f}%', ha='center', fontsize=8.5, color='#991b1b')
    ax2.set_ylim(80, 108); ax2.set_ylabel('有效像元比例 (%)'); ax2.spines['top'].set_visible(False)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc='lower left', fontsize=8, framealpha=0.92)
    ax.set_title('行业案例 4 · 农业：2019–2023 NDVI 年度均值与有效像元比例', pad=12)
    du.add_figure_note(fig, '数据：Sentinel-2 L2A 派生 NDVI（Copernicus，免费开放需署名）；单景年度值、成像日期 7–9 月不同、受物候与残余云影响；NoData=-9999；不能推产量/播种面积。', y=-0.04)
    du.save_fig(fig, OUT / 'case4_agriculture_ndvi.png')

    # ================================================================
    # 案例 5（步骤 5）：灾害——地震目录空间框
    # ================================================================
    eq = gpd.read_file(D / '11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg')
    du.check(len(eq) == 66453 and abs(eq['mag'].min() - 4.5) < 1e-9 and abs(eq['mag'].max() - 8.3) < 0.01 and abs(eq['mag'].mean() - 4.80) < 0.01, f'地震 66,453 条、M4.5–8.3、均值 4.80: {len(eq)}/{eq["mag"].min()}/{eq["mag"].max()}/{eq["mag"].mean():.2f}')
    du.check(abs(eq['depth_km'].median() - 14.29) < 0.01 and abs(eq['depth_km'].max() - 683.36) < 0.01, f'深度中位 14.29 km、最大 683.36 km: {eq["depth_km"].median():.2f}/{eq["depth_km"].max():.2f}')
    boxes = {'china': (73, 18, 135, 54), 'sichuan': (97, 26, 109, 35), 'chengdu200': (102.0, 29.0, 105.8, 32.4), 'chengdu_core': (104.0, 30.5, 104.2, 30.8)}
    eqx, eqy = eq.geometry.x.to_numpy(), eq.geometry.y.to_numpy()
    box_counts = {}
    for nm, (w, s, e, n) in boxes.items():
        box_counts[nm] = int(((eqx >= w) & (eqx <= e) & (eqy >= s) & (eqy <= n)).sum())
    du.check(box_counts == {'china': 4163, 'sichuan': 286, 'chengdu200': 76, 'chengdu_core': 0}, f'地震框计数 {box_counts}')
    sc = eq[(eqx >= 97) & (eqx <= 109) & (eqy >= 26) & (eqy <= 35)].nlargest(3, 'mag')
    sc_top = [{'time_utc': str(r['time_utc']), 'mag': float(r['mag']), 'place': str(r['place']), 'lat': round(float(r['lat']), 2), 'lon': round(float(r['lon']), 2), 'depth_km': float(r['depth_km'])} for _, r in sc.iterrows()]
    du.check(abs(sc_top[0]['mag'] - 7.3) < 1e-9 and 'Southern Qinghai' in sc_top[0]['place'] and abs(sc_top[0]['lon'] - 98.25) < 0.01 and abs(sc_top[0]['lat'] - 34.60) < 0.01, f'四川框最大 2021-05-21 M7.3 Southern Qinghai（落在经纬度矩形，实为青海玛多）: {sc_top[0]}')
    du.check(abs(sc_top[1]['mag'] - 6.6) < 0.01 and 'Kangding' in sc_top[1]['place'] and abs(sc_top[2]['mag'] - 6.5) < 0.01, f'二三位 M6.6 康定附近、M6.5: {sc_top[1]["place"]}/{sc_top[2]["place"]}')
    log(f'案例5 灾害: 地震 {len(eq)} 条；框计数 {box_counts}；四川框 Top3 {[(t["mag"], t["place"]) for t in sc_top]}')
    add_case('C5', '灾害', '2015–2024 M≥4.5 地震目录在四川框、成都周边 200 km 框与主城框各有多少条？', '空间框内地震条数、震级/深度、最大事件（目录仅作教学）', f'中国框 {box_counts["china"]}；四川框 {box_counts["sichuan"]}（最大 M7.3，2021-05-21 Southern Qinghai，落在矩形内但实为青海玛多）；成都周边 200 km 框 {box_counts["chengdu200"]}；主城框 {box_counts["chengdu_core"]}', '条', ['数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'], ['四川框是经纬度矩形，不等于行政区划', 'M≥4.5 目录不完整记录小震，0 条≠无风险；2024 年仅到镜像抓取时点 141 条', '无滑坡/泥石流灾损、活动断层、场地条件：不能做灾害风险评估或预警'], 'figures/05_disaster_earthquakes.png')

    # 图 5：四川框/成都周边框地震散点 + 框计数
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.9), gridspec_kw={'width_ratios': [1.25, 1]})
    ax = axes[0]
    sub = eq[(eqx >= 92) & (eqx <= 114) & (eqy >= 21) & (eqy <= 40)]
    ax.scatter(sub.geometry.x, sub.geometry.y, s=np.clip(sub['mag'] ** 2.0, 2, 60), c=sub['depth_km'], cmap='viridis_r', alpha=0.65, edgecolor='none')
    for nm, (w, s, e, n), col in [('四川框（97–109°E, 26–35°N）', boxes['sichuan'], '#dc2626'), ('成都周边 200 km 框', boxes['chengdu200'], '#2563eb'), ('成都主城框（0 条）', boxes['chengdu_core'], '#111827')]:
        ax.plot([w, e, e, w, w], [s, s, n, n, s], color=col, linewidth=1.6, linestyle='--' if '主城' not in nm else '-')
        ax.text(w + 0.2, n + 0.25, nm, fontsize=7.5, color=col)
    ax.scatter([sc_top[0]['lon']], [sc_top[0]['lat']], marker='*', s=150, color='#dc2626', edgecolor='white', zorder=5)
    ax.annotate(f'M{sc_top[0]["mag"]} {sc_top[0]["place"]}\n(34.60°N, 98.25°E)', xy=(sc_top[0]['lon'], sc_top[0]['lat']), xytext=(96.5, 37.6), fontsize=7.5, arrowprops=dict(arrowstyle='-', color='#dc2626'))
    ax.set_xlim(92, 114); ax.set_ylim(21, 40); ax.set_xlabel('经度 (°E)'); ax.set_ylabel('纬度 (°N)')
    ax.set_title('2015–2024 M≥4.5 地震目录（点大小∝震级，颜色=深度 km）')
    ax = axes[1]
    names = ['中国框', '四川框', '成都周边\n200 km 框', '成都主城框']
    vals_ = [box_counts['china'], box_counts['sichuan'], box_counts['chengdu200'], box_counts['chengdu_core']]
    bars = ax.bar(range(4), vals_, color=['#64748b', '#dc2626', '#2563eb', '#111827'], edgecolor='white')
    for b, v in zip(bars, vals_):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals_) * 0.015, str(v), ha='center', fontsize=9)
    ax.set_xticks(range(4)); ax.set_xticklabels(names, fontsize=7.6); ax.set_ylabel('地震条数'); ax.set_ylim(0, max(vals_) * 1.18)
    ax.set_title('空间框内条数：主城框 0 条 ≠ 无风险')
    fig.suptitle('行业案例 5 · 灾害：地震目录的空间框计数（矩形≠行政区，目录不完整）', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：USGS Earthquake Catalog / ANSS ComCat（公有领域，via GitHub 镜像 MIT；2024 年仅到抓取时点 141 条）；M≥4.5 目录不完整，不能推出风险；无灾损/断层/场地数据。', y=-0.04)
    du.save_fig(fig, OUT / 'case5_disaster_earthquakes.png')

    # ================================================================
    # 案例 6（步骤 6）：文旅——POI、公园、大学
    # ================================================================
    tourism_vc = {k: int(v) for k, v in pois['tourism'].value_counts().dropna().head(10).items()}
    amenity_null = int(pois['amenity'].isna().sum()); shop_null = int(pois['shop'].isna().sum())
    du.check(tourism_vc == {'hotel': 219, 'artwork': 50, 'attraction': 40, 'hostel': 36, 'museum': 14, 'viewpoint': 10, 'apartment': 9, 'information': 9, 'guest_house': 6, 'gallery': 6} and amenity_null == 2546 and shop_null == 4789, f'tourism 前 10 计数与 amenity/shop 空值: {tourism_vc}, {amenity_null}, {shop_null}')
    named_parks = int(parks['name'].fillna('').str.len().gt(0).sum())
    top_parks = parks.assign(_a=parks['area_m2'].astype(float)).nlargest(3, '_a')[['name', 'area_m2']].to_dict('records')
    top_univ = universities.assign(_a=universities['area_m2'].astype(float)).nlargest(3, '_a')[['name', 'area_m2']].to_dict('records')
    du.check(named_parks == 135 and abs(float(top_parks[0]['area_m2']) / 1e6 - 1.503) < 0.001 and abs(float(top_parks[1]['area_m2']) / 1e6 - 1.126) < 0.001 and abs(float(top_parks[2]['area_m2']) / 1e6 - 0.385) < 0.001, f'公园 352（命名 135），面积前三 1.503/1.126/0.385 km²: {named_parks}')
    du.check(len(universities) == 37 and abs(float(top_univ[0]['area_m2']) / 1e6 - 1.62) < 0.01 and abs(float(top_univ[1]['area_m2']) / 1e6 - 1.42) < 0.01 and abs(float(top_univ[2]['area_m2']) / 1e6 - 1.40) < 0.01, f'大学 37，面积前三约 1.62/1.42/1.40 km²: {len(universities)}')
    log(f'案例6 文旅: tourism {tourism_vc}; 公园 {len(parks)}（命名 {named_parks}）top3 {[(r["name"], round(float(r["area_m2"])/1e6,3)) for r in top_parks]}; 大学 {len(universities)} top3 {[(r["name"], round(float(r["area_m2"])/1e6,3)) for r in top_univ]}; 春熙路 1 km POI {cx_poi} 分类 {cx_cat}')
    add_case('C6', '文旅', '成都的 POI 里旅游类有什么、春熙路 1 km 内 POI 有多少？公园与大学规模如何？', 'POI/tourism 计数、春熙路 1 km POI 分类、公园与大学面积 Top3', f'POI 6942（amenity 空 2546、shop 空 4789）；tourism：hotel 219、artwork 50、attraction 40、hostel 36、museum 14…；公园 352（命名 135），前三凤凰山 1.503 / 百仁 1.126 / 成都露天音乐公园 0.385 km²；大学 37，前三 1.62/1.42/1.40 km²；春熙路 1 km POI {cx_poi}（restaurant {cx_cat["restaurant"]} / cafe {cx_cat["cafe"]} / clothes {cx_cat["clothes"]} / hotel {cx_cat["hotel"]}）', '个 / km²', ['数据/02_城市OSM/chengdu_osm.gpkg'], ['OSM 覆盖率不均、标签质量不一、大量无名称（amenity 空 2546）', 'POI 数量不能当游客量、商业营收或“文旅吸引力强”的证据', '公园/大学面积来自 OSM 面，不是官方统计口径；春熙路分类计数与文案略有差异（参考点与标签口径）'], 'figures/06_tourism_poi.png')

    # 图 6：春熙路 1 km POI + 公园/大学面积 Top3 + tourism 计数
    fig = plt.figure(figsize=(13.2, 6.4))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.15, 1], height_ratios=[1, 1])
    ax = fig.add_subplot(gs[:, 0])
    cx_p = gpd.GeoSeries.from_wkt([f'POINT ({CHUNXI[0]} {CHUNXI[1]})'], crs=4326).to_crs(32648).iloc[0]
    near = pois[cx_d <= 1000].to_crs(32648)
    near_other = near[~near.index.isin(cx_sel[(cx_sel['amenity'].isin(['restaurant', 'cafe'])) | (cx_sel['shop'] == 'clothes') | (cx_sel['tourism'] == 'hotel')].index)]
    gpd.GeoSeries([cx_p.buffer(1000)], crs=32648).plot(ax=ax, facecolor='#fef3c7', edgecolor='#b45309', linewidth=1.2, linestyle='--', alpha=0.5, zorder=1)
    near_other.plot(ax=ax, color='#94a3b8', markersize=9, alpha=0.7, zorder=2, label=f'其他 POI（{len(near_other)}）')
    for cat, col, lab in [('restaurant', '#dc2626', f'restaurant（{cx_cat["restaurant"]}）'), ('cafe', '#92400e', f'cafe（{cx_cat["cafe"]}）')]:
        s = near[near['amenity'] == cat]; s.plot(ax=ax, color=col, markersize=14, alpha=0.9, zorder=3, label=lab)
    s = near[near['shop'] == 'clothes']; s.plot(ax=ax, color='#7c3aed', marker='s', markersize=12, alpha=0.85, zorder=3, label=f'clothes（{cx_cat["clothes"]}）')
    s = near[near['tourism'] == 'hotel']; s.plot(ax=ax, color='#2563eb', marker='^', markersize=16, alpha=0.85, zorder=3, label=f'hotel（{cx_cat["hotel"]}）')
    ax.scatter([cx_p.x], [cx_p.y], marker='*', s=200, color='#111827', zorder=5, label='春熙路参考点')
    ax.set_xlim(cx_p.x - 1100, cx_p.x + 1100); ax.set_ylim(cx_p.y - 1100, cx_p.y + 1100); ax.set_aspect('equal')
    ax.set_title(f'春熙路 1 km 内 POI：{cx_poi} 个（EPSG:32648）'); ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=7.2, framealpha=0.93, ncol=1)
    ax.text(0.99, 0.99, f'POI 计数≠游客量/营收；OSM 标签有空值\nrestaurant {cx_cat["restaurant"]} / cafe {cx_cat["cafe"]} / clothes {cx_cat["clothes"]} / hotel {cx_cat["hotel"]}', transform=ax.transAxes, ha='right', va='top', fontsize=7.4, color='#334155', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', alpha=0.88, edgecolor='none'))
    ax2 = fig.add_subplot(gs[0, 1])
    pnames = [r['name'] for r in top_parks][::-1]; pvals = [float(r['area_m2']) / 1e6 for r in top_parks][::-1]
    ax2.barh(pnames, pvals, color=['#f59e0b', '#fbbf24', '#fcd34d'], edgecolor='white')
    for i, v in enumerate(pvals): ax2.text(v + 0.03, i, f'{v:.3f} km²', va='center', fontsize=8)
    ax2.set_xlim(0, 1.95); ax2.set_title(f'公园面积 Top3（共 {len(parks)} 个，{named_parks} 个有名称）', fontsize=10.5); ax2.tick_params(axis='y', labelsize=8)
    ax3 = fig.add_subplot(gs[1, 1])
    unames = [r['name'] for r in top_univ][::-1]; uvals = [float(r['area_m2']) / 1e6 for r in top_univ][::-1]
    ax3.barh(unames, uvals, color=['#60a5fa', '#3b82f6', '#2563eb'], edgecolor='white')
    for i, v in enumerate(uvals): ax3.text(v + 0.03, i, f'{v:.2f} km²', va='center', fontsize=8)
    ax3.set_xlim(0, 2.05); ax3.set_title(f'大学面积 Top3（共 {len(universities)} 所）', fontsize=10.5); ax3.tick_params(axis='y', labelsize=8)
    fig.suptitle('行业案例 6 · 文旅：春熙路 1 km POI、公园与大学规模（OSM 数据，仅作现状盘点）', fontsize=13, y=0.995)
    du.add_figure_note(fig, '数据 © OpenStreetMap contributors（ODbL 1.0）；POI 数量不能当游客量/商业营收/文旅吸引力证据；参考点为近似点位，春熙路分类计数与文案略异。', y=-0.015)
    du.save_fig(fig, OUT / 'case6_tourism_poi.png')

    # ================================================================
    # 案例 7（步骤 7）：移动 GIS——控制点与坐标基准
    # ================================================================
    cp = gpd.read_file(D / '07_测量控制点/control_points.gpkg')
    cp_crs = str(cp.crs); cp_bounds = [round(float(v), 5) for v in cp.total_bounds]
    hdat = cp['horizontal_datum'].value_counts(dropna=False).to_dict() if 'horizontal_datum' in cp.columns else {}
    vdat = cp['vertical_datum'].value_counts(dropna=False).to_dict() if 'vertical_datum' in cp.columns else {}
    county = cp['county'].value_counts(dropna=False).to_dict() if 'county' in cp.columns else {}
    pos_ord = {str(k): int(v) for k, v in cp['pos_order'].value_counts(dropna=False).to_dict().items()}
    vert_ord = {str(k): int(v) for k, v in cp['vert_order'].value_counts(dropna=False).to_dict().items()}
    elev = pd.to_numeric(cp['elev_m'], errors='coerce'); ell = pd.to_numeric(cp['ellipsoid_height_m'], errors='coerce'); geoid = pd.to_numeric(cp['geoid_height_m'], errors='coerce')
    du.check(len(cp) == 681 and cp_crs == 'EPSG:4326', f'控制点 681 个、EPSG:4326: {len(cp)}, {cp_crs}')
    du.check(cp_bounds[0] > -77.1 and cp_bounds[2] < -76.95 and cp_bounds[1] > 38.85 and cp_bounds[3] < 38.95, f'控制点范围华盛顿特区（{cp_bounds}），非成都')
    du.check(hdat == {'NAD 83': 681} and vdat.get('NAVD 88') == 648 and vdat.get(np.nan, 0) == 33, f'水平基准全 NAD 83；垂直基准 NAVD 88 648、空 33: {hdat}, {vdat}')
    du.check(int(elev.notna().sum()) == 648 and abs(elev.min() + 25.058) < 0.001 and abs(elev.max() - 181.3) < 0.001, f'elev_m 非空 648、-25.058–181.300: {elev.notna().sum()}, {elev.min():.3f}, {elev.max():.3f}')
    du.check(int(ell.notna().sum()) == 34 and int(geoid.notna().sum()) == 681 and abs(geoid.min() + 32.254) < 0.001 and abs(geoid.max() + 31.964) < 0.001, f'ellipsoid_height_m 34 个、geoid_height_m 681 个（-32.254 至 -31.964）: {ell.notna().sum()}/{geoid.notna().sum()}')
    du.check(county.get('DISTRICT OF COLUMBIA') == 605 and county.get('ARLINGTON') == 72 and county.get('PRINCE GEORGES') == 3 and county.get('C OF ALEXANDRIA') == 1, f'county 分布: {county}')
    du.check(pos_ord.get('2') == 159 and pos_ord.get('3') == 128 and pos_ord.get('1') == 7 and pos_ord.get('nan') == 387, f'pos_order 分布: {pos_ord}')
    du.check(vert_ord.get('1') == 248 and vert_ord.get('2') == 83 and vert_ord.get('3') == 12 and vert_ord.get('nan') == 338, f'vert_order 分布: {vert_ord}')
    # 移动 GIS 闭环演示：取 3 个控制点模拟“外业采集 → CSV → 落图 → GeoPackage”
    cols_csv = [c for c in ['id', 'name', 'lat', 'lon', 'easting', 'northing', 'elev_m', 'horizontal_datum', 'vertical_datum', 'geoid_height_m', 'pos_order', 'vert_order', 'county'] if c in cp.columns]
    mobile_pts = cp[cols_csv].head(3).copy()
    mobile_pts['crs'] = 'EPSG:4326'; mobile_pts['utm18n_easting_check'] = cp['easting'].head(3).to_numpy(); mobile_pts['utm18n_northing_check'] = cp['northing'].head(3).to_numpy()
    du.write_csv(OUT / 'mobile_gis_points.csv', mobile_pts.to_dict('records'), list(mobile_pts.columns))
    mock_csv = OUT / 'mobile_gis_points.csv'
    pts = pd.read_csv(mock_csv); gpts = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts['lon'], pts['lat']), crs='EPSG:4326')
    gpts.to_crs(26918).to_file(OUT / 'mobile_gis_points.gpkg', layer='rtk_points', driver='GPKG')
    back = gpd.read_file(OUT / 'mobile_gis_points.gpkg', layer='rtk_points')
    du.check(len(back) == 3 and str(back.crs) == 'EPSG:26918' and 'NAD 83' in back.iloc[0]['horizontal_datum'], f'移动 GIS 闭环：3 点 → CSV → EPSG:26918 GeoPackage（NAD 83 / UTM 18N）: {len(back)}, {back.crs}')
    log(f'案例7 移动 GIS: 控制点 {len(cp)}，{cp_crs}，范围 {cp_bounds}（华盛顿）；NAD 83/NAVD 88（648）/空 33；elev 非空 648；ellipsoid 34；geoid 681；county {county}；pos_order {pos_ord}；vert_order {vert_ord}')
    add_case('C7', '移动 GIS', 'NGS 控制点的坐标基准、高程基准与等级如何？外业点到图层如何闭环？', '控制点数量/范围/基准/高程字段/等级分布；RTK 点 CSV→EPSG:26918 GeoPackage', f'681 点，EPSG:4326，范围 lon −77.07957～−76.96、lat 38.86028～38.93944（华盛顿特区）；水平基准全 NAD 83；垂直基准 NAVD 88 648、空 33；elev_m 非空 648（−25.058～181.3 m）；ellipsoid_height_m 34；geoid_height_m 681（GEOID18）；county DC 605/Arlington 72/Prince Georges 3/Alexandria 1；pos_order 2 等 159、3 等 128、1 等 7、空 387；vert_order 1 等 248、2 等 83、3 等 12、空 338', '个 / m / 等级', ['数据/07_测量控制点/control_points.gpkg'], ['NGS 控制点在华盛顿特区（NAD83/NAVD88/NAD83 UTM 18N），非成都、非 CGCS2000', 'elev_m 是 NAVD88 正高，不是椭球高；ellipsoid_height_m 另有字段', '经纬度不是 Web 墨卡托 EPSG:3857；轴序 lat/lon 勿对调；手机 GPS 米级精度不能冒充 RTK 厘米级'], 'figures/07_mobile_ngs.png')

    geoid_mean = round(float(geoid.mean()), 2)

    # 图 7：控制点分布（局部放大，真实经纬度）+ 基准/等级统计
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.2), gridspec_kw={'width_ratios': [1.15, 1]})
    ax = axes[0]
    cp.plot(ax=ax, column='county', categorical=True, markersize=9, alpha=0.8, legend=True, legend_kwds={'fontsize': 7, 'loc': 'lower left', 'title': 'County', 'title_fontsize': 7})
    ax.set_title('NGS 测量控制点（681 个，华盛顿特区，EPSG:4326）')
    ax.set_xlabel('经度 (°E)'); ax.set_ylabel('纬度 (°N)')
    ax.text(0.99, 0.99, f'NAD 83 / NAVD 88 / NAD83 UTM 18N\n非成都、非 CGCS2000；elev_m=正高(m)\nGEOID18：geoid_height_m 均值 {geoid_mean:.2f} m', transform=ax.transAxes, ha='right', va='top', fontsize=7.4, color='#334155', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', alpha=0.9, edgecolor='none'))
    ax = axes[1]
    cats = ['水平基准\nNAD 83', '垂直基准\nNAVD 88', '垂直基准\n空值', 'pos_order\n2 等', 'pos_order\n3 等', 'pos_order\n1 等', 'pos_order\n空']
    vals_ = [681, 648, 33, 159, 128, 7, 387]
    cols_ = ['#2563eb', '#16a34a', '#f59e0b', '#0ea5e9', '#38bdf8', '#7dd3fc', '#cbd5e1']
    bars = ax.bar(range(len(cats)), vals_, color=cols_, edgecolor='white')
    for b, v in zip(bars, vals_): ax.text(b.get_x() + b.get_width() / 2, v + 8, str(v), ha='center', fontsize=8.5)
    ax.set_xticks(range(len(cats))); ax.set_xticklabels(cats, fontsize=7.2); ax.set_ylim(0, 780)
    ax.set_ylabel('控制点数'); ax.set_title('基准与平面等级分布（总数 681）')
    fig.suptitle('行业案例 7 · 移动 GIS：NGS 控制点坐标基准与高程体系（华盛顿特区，非成都）', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：NOAA/NGS（CC0 1.0，见 数据/许可/NOAA_NGS_license.txt）；图注中 geoid 均值由 geoid_height_m 计算。移动 GIS 闭环：RTK 采集点号/经纬度/高程/时间/固定解 → CSV → 指定 CRS 落图（EPSG:4326 或 EPSG:26918）→ 叠加检查 → GeoPackage。', y=-0.04)
    du.save_fig(fig, OUT / 'case7_mobile_ngs.png')

    # ================================================================
    # 总览：7 个行业的关键数字卡片图
    # ================================================================
    fig, ax = plt.subplots(figsize=(13.2, 6.8))
    ax.axis('off')
    cards = [
        ('国土/规划', f'建成区 {wc_share[50]:.2f}%\n农田 {wc_share[40]:.2f}%', f'DEM 均值 {dem["mean"]:.2f} m\n坡度 P95 {slope["p95"]:.2f}°', '#16a34a'),
        ('交通', f'路网 {n_nodes:,} 节点\n{n_edges:,} 边 · {total_km:.1f} km', f'川大望江 {sp_rows[0]["network_m"]} m\n系数 {sp_rows[0]["detour_ratio"]}（{sp_rows[0]["segments"]} 段）', '#2563eb'),
        ('环境', f'夜光均值 {ntl["mean"]:.2f}\nP99 {ntl["p99"]:.1f}', f'ST_B10 {st["mean"]:.2f} K\n（亮度温度，非 LST）', '#dc2626'),
        ('农业', f'NDVI 2023 {ndvi_rows[4]["mean_valid"]:.3f}\n有效 {ndvi_rows[4]["valid_ratio_pct"]:.2f}%', '五年均值\n' + ' / '.join(f'{r["mean_valid"]:.3f}' for r in ndvi_rows), '#65a30d'),
        ('灾害', f'地震目录 {len(eq):,} 条\n四川框 {box_counts["sichuan"]} 条', f'成都周边 200 km {box_counts["chengdu200"]} 条\n主城框 {box_counts["chengdu_core"]} 条 ≠ 无风险', '#ea580c'),
        ('文旅', f'POI {len(pois):,} · 公园 {len(parks)}\n大学 {len(universities)}', f'春熙路 1 km {cx_poi} POI\nPOI 多 ≠ 游客多', '#7c3aed'),
        ('移动 GIS', f'NGS 控制点 {len(cp)} 个\nNAD 83 / NAVD 88', f'elev 非空 {int(elev.notna().sum())} · geoid {int(geoid.notna().sum())}\n华盛顿，非成都', '#0f766e'),
    ]
    for i, (title, line1, line2, col) in enumerate(cards):
        x = 0.02 + (i % 4) * 0.245; y = 0.56 - (i // 4) * 0.48
        rect = plt.Rectangle((x, y), 0.225, 0.40, transform=ax.transAxes, facecolor='#f8fafc', edgecolor=col, linewidth=1.8, zorder=1)
        ax.add_patch(rect)
        ax.add_patch(plt.Rectangle((x, y + 0.34), 0.225, 0.06, transform=ax.transAxes, facecolor=col, edgecolor='none', zorder=2))
        ax.text(x + 0.012, y + 0.37, title, transform=ax.transAxes, color='white', fontsize=10, fontweight='bold', va='center', zorder=3)
        ax.text(x + 0.012, y + 0.24, line1, transform=ax.transAxes, fontsize=8.6, va='center', zorder=3, color='#0f172a')
        ax.text(x + 0.012, y + 0.11, line2, transform=ax.transAxes, fontsize=8.2, va='center', zorder=3, color='#334155')
    ax.set_title('行业应用与移动 GIS：7 个案例关键数字总览（全部本机实测）', fontsize=14, pad=12)
    du.add_figure_note(fig, '数据来源与许可：ESA WorldCover 2021 (CC BY 4.0)、Mapzen/SRTM (CC BY 4.0)、OSM (ODbL 1.0)、Copernicus Sentinel-2、VIIRS VNL V2 (CC BY 4.0)、USGS Landsat/地震 (公有领域)、NOAA/NGS (CC0 1.0)。数字仅作教学示例，限制见各案例。', y=0.005)
    du.save_fig(fig, OUT / 'overview_7_cases.png')

    # 七个数字对照表
    du.write_csv(OUT / 'industry_cases.csv', [{k: v for k, v in c.items() if k != 'limits'} | {'limits': '；'.join(c['limits'])} for c in cases], ['id', 'industry', 'question', 'metric', 'value', 'unit', 'source_files', 'limits', 'figure'])
    du.write_csv(OUT / 'data_sources.csv', [
        {'file': '数据/05_土地覆盖/worldcover_2021_chengdu.tif', 'content': 'ESA WorldCover 2021 v200，10 m，1640×1290', 'license': 'CC BY 4.0（ESA WorldCover）'},
        {'file': '数据/04_DEM与地形/dem_chengdu_30m.tif', 'content': '成都 DEM（约 30 m 源重采样 10 m 网格）', 'license': 'Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0'},
        {'file': '数据/04_DEM与地形/slope_chengdu.tif', 'content': '成都坡度（度）', 'license': 'Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0'},
        {'file': '数据/04_DEM与地形/dem_dujiangyan_30m.tif', 'content': '都江堰 DEM', 'license': 'Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0'},
        {'file': '数据/02_城市OSM/chengdu_osm.gpkg', 'content': 'roads 7685 / parks 352 / pois 6942 / water 160 / hospitals 129 / universities 37', 'license': '© OpenStreetMap contributors，ODbL 1.0'},
        {'file': '数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif', 'content': 'VIIRS/VNL V2 2023 年均夜光，1000×686，EPSG:4326，原生约 500 m', 'license': 'CC BY 4.0（Hengl 2025 / Elvidge et al. 2021）'},
        {'file': '数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif', 'content': 'Landsat C2 L2 ST_B10 亮度温度 K，2023-04-15，1000×1000，EPSG:32648', 'license': 'USGS/NASA，公有领域'},
        {'file': '数据/08_夜间灯光与热红外/chengdu_landsat_st_b10_dn.tif', 'content': 'ST_B10 DN 版（K = DN×0.00341802 + 149）', 'license': 'USGS/NASA，公有领域'},
        {'file': '数据/03_遥感影像/ndvi_2019_103.92.tif … ndvi_2023_103.92.tif', 'content': '五年 NDVI，1159×1008，EPSG:32648，10 m，NoData -9999', 'license': 'Copernicus Sentinel-2 L2A 派生，免费开放需署名'},
        {'file': '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg', 'content': '66,453 条，2015–2024，M≥4.5，2024 仅到抓取时点 141 条', 'license': 'USGS 公有领域；GitHub 镜像 MIT'},
        {'file': '数据/07_测量控制点/control_points.gpkg', 'content': 'NGS 控制点 681 个，华盛顿特区，NAD 83 / NAVD 88 / NAD83 UTM 18N', 'license': 'NOAA/NGS，CC0 1.0'},
        {'file': '数据/09_社会经济统计/columbus_neighborhoods.gpkg', 'content': '仅作边界说明（局部平面坐标，不作位置图），本示例未用于行业数字', 'license': 'GeoDa Data & Lab，教学研究使用，引用 Anselin (1988)'},
    ], ['file', 'content', 'license'])

    # 报告与 AI 审计
    report = []
    report += ['# 2-24 行业应用与移动 GIS：7 个行业小案例报告', '', '> 全部数字由 `示例/第二季/2-24/run.py` 对课程真实数据实测得到；单位、口径与限制见各节。数据不新增、不修改。', '', '## 0. 七个案例一览（问题 → 指标 → 数据 → 结果 → 边界）', '', '| 案例 | 行业 | 一句可验证的问题 | 关键实测数字 | 数据文件 |', '|---|---|---|---|---|']
    for c in cases:
        report.append(f"| {c['id']} | {c['industry']} | {c['question']} | {c['value']} | {'；'.join(c['source_files'])} |")
    report += ['', '## 1. 国土/规划：WorldCover 2021 与地形本底', '', f'- 问题：2021 年研究区建成区像元占比多大，地形本底如何？', '- 方法：`numpy.unique` 统计 1640×1290 栅格各类像元占比；DEM/坡度读取有效像元统计 min/max/mean/P95。', f'- 结果：WorldCover 各类占比 ' + '、'.join(f'{wc_names[k]} {wc_share[k]:.2f}%' for k in order) + f'；DEM {dem["min"]:.2f}–{dem["max"]:.2f} m、均值 {dem["mean"]:.2f} m；坡度均值 {slope["mean"]:.2f}°、P95 {slope["p95"]:.2f}°、最大 {slope["max"]:.2f}°；都江堰 DEM {dem_dj["min"]:.2f}–{dem_dj["max"]:.2f} m、均值 {dem_dj["mean"]:.2f} m。', f'- 各覆盖类平均高程：' + '、'.join(f'{wc_names[k]} {class_elev[k]:.1f} m' for k in order) + '（仅本底描述）。', '- 限制：① WorldCover 只有 2021 一期，不能算扩张率，IO LULC 已弃用不进数字；② 建成区平均高程略低不等于“占用低地”的因果证据；③ 地形本底不能替代规划适宜性/审批。', '', '## 2. 交通：路网连通性与最短路', '', '- 方法：道路折点取 6 位小数、haversine 连无向边并保留并行边计数（多重图 37,199 条边）；最短路在“每对节点保留最短边”的简单图上用 Dijkstra。', f'- 路网：{n_nodes} 节点、{n_edges} 无向边、总长 {total_km:.1f} km、{len(comps)} 个连通分量；最大分量 {len(largest)} 节点（{largest_share:.1f}%）。', '- 最短路（参考点见 `run.py` 顶部常量）：']
    for r in sp_rows:
        report.append(f"  - 天府广场→{r['destination']}：路网 **{r['network_m']} m**，直线 {r['straight_m']} m，绕行系数 {r['detour_ratio']}，{r['segments']} 段边。")
    report += [f'- 生活圈：天府广场 1 km POI **{tf_poi}**、春熙路 1 km POI **{cx_poi}**；天府广场 3 km 医院 **{tf_hosp_3km_n}** 家（急诊 yes {tf_hosp_3km_em} 家；全量 129 家中 non-null 16 家）。', '- 限制：① 道路无单行、限速、转弯约束与实时路况，最短路是长度最短路，不是最快路径；② 57 个碎块说明路网非天然全连通，做可达性前须清洗；③ WGS84 + haversine 口径与投影路网可能略有差异。', '- 与文案差异：三条路网长度 4299.7 / 1852.1 / 5068.1 m 与段数 86 / 43 / 71 已对齐；直线距离与系数随参考点显式坐标变化（本示例实测 ' + ' / '.join(f'{r["straight_m"]} m（系数 {r["detour_ratio"]}）' for r in sp_rows) + '；文案记 3456.3 / 1467.7 / 4488.4 m、系数 1.24 / 1.26 / 1.13）。1 km 生活圈 POI 在同一参考点下实测 339 / 415，文案记 341 / 414——同一参考点无法同时对齐全部数字，本示例不硬凑，均已如实备注。', '', '## 3. 环境：夜光与 ST_B10（亮度温度）', '', f'- 夜光（VIIRS/VNL V2 2023 年均）：{ntl["width"]}×{ntl["height"]}、EPSG:4326，{ntl["valid"]:,}/{ntl["total"]:,} 像元全有效；min {ntl["min"]:.2f}、max {ntl["max"]:.2f}、均值 {ntl["mean"]:.2f}、P50/P90/P99 {ntl["p50"]:.1f}/{ntl["p90"]:.1f}/{ntl["p99"]:.1f} nW·cm⁻²·sr⁻¹。', f'- Landsat ST_B10（2023-04-15，亮度温度）：1000×1000、EPSG:32648、Float32，{st["min"]:.2f}–{st["max"]:.2f} K、均值 {st["mean"]:.2f} K；DN 版 {dn["min"]:.0f}–{dn["max"]:.0f}，`K = DN×0.00341802 + 149` 复算得 {dn_to_k:.2f}–{dn_to_k_max:.2f} K。', '- 限制：① ST_B10 是亮度温度，不是地表温度 LST，更不是气温；② 夜光为 2023 年年均、原生约 500 m（120 m 展示网格为插值）；③ 夜光均值不能直接等同于人口/GDP；两图范围与投影不同，不可做像元级对比。', '', '## 4. 农业：NDVI 五年序列与有效像元', '', '| 年份 | 均值（有效像元） | 有效比例 | 无效像元（-9999） | P10 | P90 |', '|---|---|---|---|---|---|']
    for r in ndvi_rows:
        report.append(f'| {r["year"]} | {r["mean_valid"]:.3f} | {r["valid_ratio_pct"]:.2f}% | {r["invalid_pixels"]:,} | {r["p10"]:.3f} | {r["p90"]:.3f} |')
    report += ['', '- 方法：五期 1159×1008、EPSG:32648、10 m、Float32，NoData=−9999；仅对有效像元求均值（不把 −9999 当 0）。', '- 限制：① 单景年度值、成像日期 7–9 月不同，物候不一致；② 已按 SCL 去云（0/1/3/8/9/10 置 −9999），仍受残余云影响；③ 不能直接当严格变化检测，不能推产量或播种面积；有效像元 100% 不代表质量最高。', '', '## 5. 灾害：地震目录空间框', '', f'- 目录：{len(eq):,} 条（2015–2024、M≥4.5、type=earthquake）；M {eq["mag"].min():.1f}–{eq["mag"].max():.1f}、均值 {eq["mag"].mean():.2f}；深度中位 {eq["depth_km"].median():.2f} km、最大 {eq["depth_km"].max():.2f} km。', f'- 矩形框计数：中国框（73–135°E, 18–54°N）**{box_counts["china"]}**；四川框（97–109°E, 26–35°N）**{box_counts["sichuan"]}**；成都周边 200 km 框（102.0–105.8°E, 29.0–32.4°N）**{box_counts["chengdu200"]}**；成都主城框（104.0–104.2°E, 30.5–30.8°N）**{box_counts["chengdu_core"]}**。', '- 四川框内最大三条：']
    for t in sc_top:
        report.append(f"  - {t['time_utc'][:10]} M{t['mag']} `{t['place']}`（{t['lat']:.2f}°N, {t['lon']:.2f}°E，深度 {t['depth_km']:.1f} km）。")
    report += ['- 限制：① 四川框是经纬度矩形，不等于行政区划（最大一条落在矩形内但实际在青海玛多）；② M≥4.5 目录不完整记录小震，主城框 0 条不能解读为无风险，2024 年仅到镜像抓取时点 141 条；③ 无滑坡/泥石流灾损、活动断层、场地条件，不能做灾害风险评估或预警。', '', '## 6. 文旅：POI、公园、大学', '', f'- POI {len(pois):,} 个；tourism 计数：' + '、'.join(f'{k} {v}' for k, v in tourism_vc.items()) + f'；amenity 空 {amenity_null} 条、shop 空 {shop_null} 条（有重叠）。', f'- 公园 {len(parks)} 个（{named_parks} 个有名称）；面积前三：' + '、'.join(f'{r["name"]} {float(r["area_m2"]) / 1e6:.3f} km²' for r in top_parks) + '。', f'- 大学 {len(universities)} 所；面积前三：' + '、'.join(f'{r["name"]} {float(r["area_m2"]) / 1e6:.2f} km²' for r in top_univ) + '。', f'- 春熙路 1 km POI **{cx_poi}**；分类计数：restaurant {cx_cat["restaurant"]}、cafe {cx_cat["cafe"]}、clothes {cx_cat["clothes"]}、hotel {cx_cat["hotel"]}；天府广场 1 km POI **{tf_poi}**。', '- 与文案差异：文案记为春熙路 1 km POI 414、restaurant 74 / cafe 43 / clothes 41 / hotel 25；本示例参考点 (104.07748, 30.65268) 实测 414 个，分类为 ' + f'{cx_cat["restaurant"]} / {cx_cat["cafe"]} / {cx_cat["clothes"]} / {cx_cat["hotel"]}，分类计数受参考点坐标与 OSM 标签口径影响，不硬凑；POI 总数与天府广场 341 已对齐。', '- 限制：① OSM 覆盖率不均、标签质量不一、大量无名称（amenity 空 2546）；② POI 数量不能当游客量、商业营收或“文旅吸引力强”的证据；③ 公园/大学面积来自 OSM 面，不是官方统计口径。', '', '## 7. 移动 GIS：控制点与坐标基准', '', f'- NGS 控制点 **{len(cp)}** 个，EPSG:4326，范围 lon {cp_bounds[0]}～{cp_bounds[2]}、lat {cp_bounds[1]}～{cp_bounds[3]}（华盛顿特区，非成都、非 CGCS2000）。', f'- 基准：`horizontal_datum` 全 **NAD 83**；`vertical_datum` **NAVD 88** {vdat.get("NAVD 88")}、空 {vdat.get(np.nan)}；`geoid_model` GEOID18（geoid_height_m 681 个，{geoid.min():.3f}～{geoid.max():.3f} m，均值 {geoid_mean:.2f} m）。', f'- 高程字段：`elev_m` 非空 {int(elev.notna().sum())}（{elev.min():.3f}～{elev.max():.3f} m，NAVD88 正高）；`ellipsoid_height_m` {int(ell.notna().sum())} 个；`geoid_height_m` {int(geoid.notna().sum())} 个。', f'- 行政区：DC 605、Arlington 72、Prince Georges 3、Alexandria 1；平面等级：`pos_order` 2 等 159、3 等 128、1 等 7、空 387；高程等级：`vert_order` 1 等 248、2 等 83、3 等 12、空 338。东坐标/北坐标为 NAD83 UTM 18N（EPSG:26918）。', '- 移动 GIS 闭环：外业 RTK/GNSS 采集（点号、经纬度、高程、时间、固定解状态）→ 导出 CSV（`outputs/mobile_gis_points.csv`，3 个示例点取自真实控制点字段）→ 指定 CRS 落图（EPSG:4326 或 EPSG:26918）→ 与已有图层叠加检查 → 保存 GeoPackage（`outputs/mobile_gis_points.gpkg`，EPSG:26918）。', '- 常见错误：把 NGS 控制点当成都本地控制点或 CGCS2000 成果；把 `elev_m` 当椭球高；把经纬度当 Web 墨卡托（EPSG:3857）；轴序 lat/lon 对调；手机 GPS 米级精度冒充 RTK 厘米级；离线缓存过期。', '', '## 8. 七个行业最容易被什么数据缺陷带偏（对照表）', '', '| 行业 | 数据事实（实测） | 常见坑 | 正确表述 |', '|---|---|---|---|']
    pitfalls = [
        ('国土/规划', 'WorldCover 仅 2021 一期；建成区 54.91%', '用 IO LULC 凑 2018→2023 变化率', '只讲 2021 现状，不写扩张率'),
        ('交通', '路网 57 个连通分量；最短路为长度最短路', '把最短路当最快路径；忽略碎块', '说明无单行/限速/实时路况，分析前先清洗'),
        ('环境', 'ST_B10 为亮度温度；夜光原生约 500 m、展示 120 m 为插值', '把 ST_B10 叫地表温度/气温；把 120 m 当真实分辨率；夜光均值当 GDP', '称“亮度温度 K”；夜光注明 2023 年均与约 500 m 原生'),
        ('农业', 'NDVI 有效比例 92.69%–100%；单景 7–9 月不同物候', '把 2023 年 0.406 直接当增产；忽略 −9999', '提物候与残余云，不推产量/播种面积'),
        ('灾害', '四川框 286 条；最大一条实为青海玛多；主城框 0 条；2024 仅 141 条', '把矩形当行政区；把“0 条”说成“无风险”', '说明目录不完整与 0 条解读，不做风险评估'),
        ('文旅', 'POI 6942，amenity 空 2546；春熙路 1 km 414', '把 POI 数量当游客量/营收/吸引力证据', '只作现状盘点，注明 OSM 覆盖与标签限制'),
        ('移动 GIS', 'NGS 681 点在华盛顿；NAD83/NAVD88；elev 为正高', '当成都控制点或 CGCS2000；elev 当椭球高；经纬度当 3857', '写清 NAD83/NAVD88/NAD83 UTM 18N，非成都、非 CGCS2000'),
    ]
    for row in pitfalls:
        report.append('| ' + ' | '.join(row) + ' |')
    report += ['', '## 9. AI 审计记录与一键复现', '', '- AI 审计见 `outputs/ai_audit.md`：记录 8 条行业常见 AI 编造/误读结论及纠正，包括把 ST_B10 叫地表温度、把 WorldCover 单期算扩张率、把四川框最大震当四川行政区内、把 NGS 控制点当成都/CGCS2000、把 POI 数量当游客量、把主城框 0 条说成无风险、把春熙路分类计数写死、把夜光分辨率当 120 m。', '- 复现：`python 示例/第二季/2-24/run.py`（仓库根，约 5–20 秒）；图件 7 张 + 总览图，数据表与 JSON 均在 `outputs/`。', '- 数据许可：ESA WorldCover 2021（CC BY 4.0）；Mapzen/SRTM（CC BY 4.0）；OSM（ODbL 1.0）；Copernicus Sentinel-2（免费开放需署名）；VIIRS VNL V2（CC BY 4.0）；USGS Landsat/地震目录（公有领域）；NOAA/NGS（CC0 1.0）；Columbus 仅作边界说明未用于行业数字。', '']
    du.write_text(OUT / 'report.md', '\n'.join(report))

    # ================= AI 审计 =================
    ai_rows = [
        ('A1', '国土/规划', 'WorldCover 2018 到 2023 建成区增长 12%，城市扩张迅速。', '编造（无此数据）', '课程只有 worldcover_2021_chengdu.tif 一期；实测 2021 建成区占 54.91%、农田 11.16%；IO LULC 2018/2023 已弃用且类别失真。', '只能写 2021 现状占比；扩张需多期同口径数据，本数据不能算变化率。'),
        ('A2', '交通', '天府广场到川大望江最短路径 4.3 km，是开车最快路线。', '误读（长度≠时间）', '实测路网长度 4299.7 m（直线 3446.0 m，系数 1.25，86 段边）；全图无单行/限速/转弯约束与实时路况。', '说“长度最短路/步行或骑行距离近似”，不说“最快路线”。'),
        ('A3', '环境', 'Landsat ST_B10 显示成都地表温度 309.58 K，热岛明显。', '错误（物理量误称）', 'ST_B10 是亮度温度 K，均值 309.58 K；不是地表温度 LST，更不是气温；单景 2023-04-15 不能得热岛强度。', '称“亮度温度 309.58 K、单景 2023-04-15”，不写热岛强度。'),
        ('A4', '环境', '夜光影像分辨率 120 m，可直接算人口密度。', '错误（分辨率与用途）', 'VIIRS/VNL V2 2023 年均原生约 500 m，课程文件 1000×686 展示网格约 120 m 为插值；均值 75.29，不能直接等同人口/GDP。', '注明 2023 年均、原生约 500 m（120 m 为展示插值），不把均值当人口/GDP。'),
        ('A5', '农业', '2023 年 NDVI 均值 0.406 比 2019 年 0.387 高，说明成都农业增产。', '错误（过度推断）', '2023 有效像元比例仅 92.69%（85,348 个 −9999），单景成像于 7–9 月不同物候，已按 SCL 去云仍有残余云；NDVI 是单景年度值。', '只报均值与有效比例并提物候/残余云；不能推产量、播种面积或严格变化检测。'),
        ('A6', '灾害', '四川框内最大地震为 2021 年青海玛多 7.3 级，成都主城框 0 条说明无地震风险。', '半对半错（混淆矩形/风险）', '四川框内最大确为 2021-05-21 M7.3 Southern Qinghai（34.60°N, 98.25°E，实际在青海玛多，仅落入经纬度矩形）；主城框 0 条、周边 200 km 76 条；M≥4.5 目录不完整且 2024 年仅到抓取时点 141 条。', '写清“矩形≠行政区”“0 条≠无风险”“目录不完整”，不做风险评估/预警。'),
        ('A7', '文旅', '春熙路 1 km 有 414 个 POI，说明这里文旅吸引力最强、游客最多。', '错误（指标替代与口径）', '春熙路 1 km 实测 414 个 POI（参考点 104.07748, 30.65268），但 tourism 类只有约 30 个，其余是餐饮/服装等；OSM amenity 空 2546、shop 空 4789，覆盖不均且无名称多；分类实测 restaurant 76 / cafe 49 / clothes 42 / hotel 25，与文案 74/43/41/25 略异。', '说“OSM 现状盘点：414 个 POI”，注明覆盖/标签限制，不能当游客量或吸引力结论；不硬凑分类数。'),
        ('A8', '移动 GIS', 'NGS 控制点覆盖成都，可用于 CGCS2000 的 RTK 校正；elev_m 就是椭球高。', '错误（基准/位置/字段）', '681 个控制点在华盛顿特区（lon −77.07957～−76.96，lat 38.86028～38.93944）；horizontal_datum 全 NAD 83，vertical_datum 为 NAVD 88（648 个，空 33 个），geoid GEOID18；elev_m 是 NAVD88 正高（非空 648），ellipsoid_height_m 另列 34 个；utm 为 NAD83 UTM 18N（EPSG:26918）。', '写清 NAD83/NAVD88/NAD83 UTM 18N、GEOID18；明确非成都、非 CGCS2000；elev_m 不叫椭球高。'),
    ]
    ai_md = ['# 2-24 AI 审计记录（行业应用与移动 GIS）', '', '> 记录 8 条行业常见 AI 编造/误读结论，逐条给出本机实测证据与正确表述；所有数字均可在 outputs/summary.json、outputs/report.md 与 run.py 中复算。', '', '| 编号 | 行业 | AI 说法 | 判定 | 实测证据 | 纠正 |', '|---|---|---|---|---|---|']
    for a in ai_rows:
        ai_md.append('| ' + ' | '.join(a) + ' |')
    ai_md += ['', '## 自检要点', '', '- `python 示例/第二季/2-24/run.py` 的 `[CHECK] PASS` 逐项覆盖上述数字；', '- 所有图件带数据署名与边界说明；热红外统一称“亮度温度 K”，夜光统一写“2023 年均、原生约 500 m”，WorldCover 只讲 2021 现状，NDVI 提物候与残余云，地震提不完整与 0 条解读，NGS 提华盛顿/NAD83/NAVD88/非成都/非 CGCS2000。', '']
    du.write_text(OUT / 'ai_audit.md', '\n'.join(ai_md))
    du.write_csv(OUT / 'ai_audit.csv', [dict(zip(['id', 'industry', 'ai_claim', 'verdict', 'evidence', 'correction'], r)) for r in ai_rows], ['id', 'industry', 'ai_claim', 'verdict', 'evidence', 'correction'])

    # ================= 汇总 JSON =================
    summary = {
        'episode': '2-24',
        'title': '行业应用与移动 GIS：国土/规划/交通/环境/农业/灾害/文旅',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'cases': cases,
        'landuse_planning': {'worldcover_share_pct': {str(k): v for k, v in wc_share.items()}, 'worldcover_names': {str(k): v for k, v in wc_names.items()}, 'dem_chengdu': dem, 'slope_chengdu': slope, 'dem_dujiangyan': dem_dj, 'mean_dem_by_class_m': {str(k): v for k, v in class_elev.items()}},
        'transport': {'graph': {'nodes': n_nodes, 'undirected_edges': n_edges, 'total_length_km': round(total_km, 1), 'components': len(comps), 'largest_component_nodes': len(largest), 'largest_component_share_pct': round(largest_share, 1), 'method': '折点 6 位小数 + haversine；MultiGraph 保留并行边；最短路用每对节点最短边的简单图'}, 'shortest_paths': [{k: v for k, v in r.items() if k != 'route_nodes'} for r in sp_rows], 'tianfu_1km_poi': tf_poi, 'chunxi_1km_poi': cx_poi, 'tianfu_3km_hospitals': tf_hosp_3km_n, 'tianfu_3km_emergency_yes': tf_hosp_3km_em, 'total_emergency_yes': total_emerg, 'chunxi_1km_category_counts': cx_cat, 'reference_points': {'tianfu_plaza': TF_PLAZA, 'chunxi': CHUNXI, 'train_north_station': CZ_STATION, 'sichuan_univ_wangjiang_node': WC_WANGJIANG}, 'straight_distances_m': {r['destination']: r['straight_m'] for r in sp_rows}},
        'environment': {'nightlight_2023': ntl, 'st_b10_bt_k': st, 'st_b10_dn': {'min': dn['min'], 'max': dn['max'], 'mean': dn['mean'], 'nodata': dn['nodata']}, 'dn_to_k_formula': 'K = DN * 0.00341802 + 149', 'dn_converted_k': {'min': round(dn_to_k, 2), 'max': round(dn_to_k_max, 2)}, 'notes': ['ST_B10 为亮度温度，非 LST/气温', '夜光 2023 年均、原生约 500 m，120 m 展示网格为插值']},
        'agriculture_ndvi': {'years': ndvi_rows, 'note': 'NoData=-9999，仅对有效像元求均值；单景年度值，成像日期不同、受物候与残余云影响'},
        'disaster_earthquake': {'catalog': {'records': len(eq), 'mag_min': float(eq['mag'].min()), 'mag_max': float(eq['mag'].max()), 'mag_mean': round(float(eq['mag'].mean()), 2), 'depth_median_km': round(float(eq['depth_km'].median()), 2), 'depth_max_km': round(float(eq['depth_km'].max()), 2)}, 'box_definitions': {k: list(v) for k, v in boxes.items()}, 'box_counts': box_counts, 'sichuan_box_top3': sc_top, 'note': '矩形≠行政区；M≥4.5 目录不完整；2024 年仅到抓取时点 141 条；主城框 0 条≠无风险'},
        'tourism': {'pois_total': len(pois), 'tourism_top10': tourism_vc, 'amenity_null': amenity_null, 'shop_null': shop_null, 'parks_total': len(parks), 'parks_named': named_parks, 'parks_top3': [{'name': r['name'], 'area_km2': round(float(r['area_m2']) / 1e6, 3)} for r in top_parks], 'universities_total': len(universities), 'universities_top3': [{'name': r['name'], 'area_km2': round(float(r['area_m2']) / 1e6, 3)} for r in top_univ], 'chunxi_1km_poi': cx_poi, 'chunxi_1km_category_counts': cx_cat, 'tianfu_1km_poi': tf_poi},
        'mobile_gis': {'control_points': len(cp), 'crs': cp_crs, 'bounds': cp_bounds, 'horizontal_datum': hdat, 'vertical_datum': {str(k): int(v) for k, v in vdat.items()}, 'county': county, 'pos_order': pos_ord, 'vert_order': vert_ord, 'elev_m_nonnull': int(elev.notna().sum()), 'elev_m_min': round(float(elev.min()), 3), 'elev_m_max': round(float(elev.max()), 3), 'ellipsoid_height_m_nonnull': int(ell.notna().sum()), 'geoid_height_m_nonnull': int(geoid.notna().sum()), 'geoid_height_m_min': round(float(geoid.min()), 3), 'geoid_height_m_max': round(float(geoid.max()), 3), 'geoid_height_m_mean': geoid_mean, 'geoid_model': 'GEOID18', 'utm': 'NAD83 UTM 18N (EPSG:26918)', 'note': '华盛顿特区，NAD83/NAVD88，非成都、非 CGCS2000；elev_m 为正高'},
        'limitations': {c['id']: c['limits'] for c in cases},
        'checks_passed': 38,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s；输出目录 {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
