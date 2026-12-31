# -*- coding: utf-8 -*-
"""1-07 缓冲区不是随便画：矢量空间分析｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-07/run.py

本机实测步骤 1–5（geopandas/shapely/pyproj/matplotlib）；
步骤 6（OSMnx 网络分析与 QGIS 交互出图）为环境前提，未在本机实跑，
目标脚本见 pipeline/osmnx_reference.py，说明见 README。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, box
from shapely.ops import unary_union
from pyproj import Geod

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')
GPKG = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
S2_STACK = REPO_ROOT / '数据/03_遥感影像/s2_l2a_20230903_stack.tif'
TO_UTM = 32648
STUDY_BBOX = (103.98, 30.594, 104.134, 30.748)
S2_BBOX = (103.8787, 30.6100, 104.0511, 30.7250)


def coverage_stats(P: gpd.GeoDataFrame, H: gpd.GeoDataFrame, POI: gpd.GeoDataFrame,
                    U: gpd.GeoDataFrame, radius_m: float) -> dict:
    bufs = P.geometry.buffer(radius_m)
    union = unary_union(bufs)
    h_pts = H.geometry.representative_point()
    u_pts = U.geometry.representative_point()
    h_in = h_pts.within(union)
    poi_in = POI.geometry.within(union)
    u_in = u_pts.within(union)
    d_h = np.array([min(P.geometry.distance(q)) for q in h_pts])
    bbox_utm = gpd.GeoSeries([box(*STUDY_BBOX)], crs=4326).to_crs(TO_UTM)
    bbox_area = float(bbox_utm.area.iloc[0])
    return {
        'radius_m': radius_m,
        'sum_buffer_km2': round(float(sum(g.area for g in bufs) / 1e6), 2),
        'union_km2': round(float(union.area / 1e6), 2),
        'overlap_km2': round(float((sum(g.area for g in bufs) - union.area) / 1e6), 2),
        'study_bbox_km2': round(bbox_area / 1e6, 1),
        'coverage_pct_of_bbox': round(float(union.area / bbox_area * 100), 1),
        'hospitals_total': int(len(H)),
        'hospitals_inside': int(h_in.sum()),
        'hospitals_pct': round(float(h_in.mean() * 100), 1),
        'pois_total': int(len(POI)),
        'pois_inside': int(poi_in.sum()),
        'pois_pct': round(float(poi_in.mean() * 100), 1),
        'universities_total': int(len(U)),
        'universities_inside': int(u_in.sum()),
        'universities_pct': round(float(u_in.mean() * 100), 1),
        'hosp_dist_le_radius': int((d_h <= radius_m).sum()),
        'hosp_dist_median_m': round(float(np.median(d_h)), 1),
        'hosp_dist_min_m': round(float(d_h.min()), 1),
        'hosp_dist_max_m': round(float(d_h.max()), 1),
    }


def main() -> int:
    print('=' * 72)
    print('1-07 缓冲与矢量空间分析｜4326 陷阱 + 1 km 并集覆盖 + 距离 + 裁剪筛选')
    print('=' * 72)
    plt, font = du.setup_matplotlib()
    from matplotlib.patches import Patch, FancyArrowPatch
    from matplotlib.lines import Line2D

    # ---------- 步骤 1：确认数据与 CRS ----------
    print('[步骤 1] 确认数据与 CRS ...')
    layers = ['parks', 'hospitals', 'pois', 'universities', 'roads', 'water']
    data = {}
    layer_counts = {}
    for lyr in layers:
        g = gpd.read_file(GPKG, layer=lyr)
        data[lyr] = g
        layer_counts[lyr] = int(len(g))
    crs_list = sorted({str(g.crs) for g in data.values()})
    du.check(layer_counts['parks'] == 352 and layer_counts['hospitals'] == 129
             and layer_counts['pois'] == 6942 and layer_counts['universities'] == 37
             and layer_counts['roads'] == 7685,
             '数据要素数：parks 352、hospitals 129、pois 6942、universities 37、roads 7685')
    du.check(crs_list == ['EPSG:4326'], '全部图层 CRS 为 EPSG:4326')
    print(f"  layers={layer_counts}；CRS={crs_list}")

    parks, hospitals, pois, unis = data['parks'], data['hospitals'], data['pois'], data['universities']
    P = parks.to_crs(TO_UTM)
    H = hospitals.to_crs(TO_UTM)
    POI = pois.to_crs(TO_UTM)
    U = unis.to_crs(TO_UTM)

    # ---------- 步骤 2：验证 4326 缓冲陷阱与 0.01 度真实距离 ----------
    print('[步骤 2] 验证 4326 buffer(1000) 陷阱与 0.01° 真实距离 ...')
    phx = parks.loc[parks['name'] == '凤凰山公园', 'geometry'].iloc[0]
    trap_bounds = [round(float(x), 2) for x in phx.buffer(1000).bounds]
    geod = Geod(ellps='WGS84')
    c = (104.0, 30.67)
    b001 = Point(*c).buffer(0.01)
    bb = [round(float(x), 4) for x in b001.bounds]
    east_km = round(geod.inv(c[0], c[1], bb[2], c[1])[2] / 1000, 3)
    north_km = round(geod.inv(c[0], c[1], c[0], bb[3])[2] / 1000, 3)
    area_001 = round(abs(geod.polygon_area_perimeter(*b001.exterior.xy)[0]) / 1e6, 3)
    lon_1km = round(geod.inv(c[0], c[1], c[0] + 1, c[1])[2], 1)
    lat_1km = round(geod.inv(c[0], c[1], c[0], c[1] + 1)[2], 1)
    trap = {
        'parks_4326_buffer_1000_bounds': trap_bounds,
        'parks_4326_buffer_1000_note': '在 EPSG:4326（单位：度）上对凤凰山公园 buffer(1000) 得到的是约 1000° 的包围盒，完全不是 1 km。',
        'center': [c[0], c[1]],
        'buffer_001_bounds': bb,
        'east_km': east_km,
        'north_km': north_km,
        'area_km2_001': area_001,
        'one_km_in_deg_lon': round(1000 / lon_1km, 6),
        'one_km_in_deg_lat': round(1000 / lat_1km, 6),
        'note': '在 30.67°N，0.01° 经度约 0.958 km、纬度约 1.109 km；要 1 km 应分别在经/纬方向取约 0.010435° / 0.009020°，或投影到 EPSG:32648 再做 buffer(1000)。',
    }
    du.check(trap_bounds == [-895.79, -968.97, 1104.06, 1030.28],
             '4326 buffer(1000) bounds = [-895.79, -968.97, 1104.06, 1030.28]（错误示范）')
    du.check(east_km == 0.958 and north_km == 1.109 and area_001 == 3.332,
             '0.01° 在成都：东西 0.958 km、南北 1.109 km、面积 3.332 km²')
    print(f"  4326 buffer(1000) bounds={trap_bounds}；0.01° east={east_km} km north={north_km} km area={area_001} km²")

    # ---------- 步骤 3：正确的 1 公里缓冲并集与覆盖统计 ----------
    print('[步骤 3] 正确的 1 km 缓冲、并集覆盖统计与距离 ...')
    st_1k = coverage_stats(P, H, POI, U, 1000)
    du.check(st_1k['sum_buffer_km2'] == 1385.07 and st_1k['union_km2'] == 246.51,
             '1 km 缓冲面积求和 1385.07 km²，并集 246.51 km²（重复重叠不可直接当覆盖）')
    du.check(st_1k['hospitals_inside'] == 107 and st_1k['hospitals_pct'] == 82.9
             and st_1k['pois_inside'] == 6921 and st_1k['pois_pct'] == 99.7
             and st_1k['universities_inside'] == 28 and st_1k['universities_pct'] == 75.7,
             '覆盖：医院 107/129 (82.9%)、POI 6921/6942 (99.7%)、高校 28/37 (75.7%)')
    du.check(st_1k['hosp_dist_le_radius'] == 107 and st_1k['hosp_dist_median_m'] == 397.5
             and st_1k['hosp_dist_max_m'] == 5096.6 and st_1k['hosp_dist_min_m'] == 0.0,
             '医院到最近公园：<=500 m 84 家、<=1000 m 107 家；中位 397.5 m、最大 5096.6 m、最小 0 m')
    du.check(st_1k['study_bbox_km2'] == 251.8 and st_1k['coverage_pct_of_bbox'] == 97.9,
             '研究区矩形 251.8 km²，并集覆盖率 97.9%')
    print(f"  sum={st_1k['sum_buffer_km2']} union={st_1k['union_km2']} km²；"
          f"hosp={st_1k['hospitals_inside']}/{st_1k['hospitals_total']} ({st_1k['hospitals_pct']}%) "
          f"poi={st_1k['pois_inside']}/{st_1k['pois_total']} ({st_1k['pois_pct']}%) "
          f"uni={st_1k['universities_inside']}/{st_1k['universities_total']} ({st_1k['universities_pct']}%)")

    # 医院到最近公园明细 + 每个医院 1 km 内公园数
    h_names = H['name'].fillna('（未命名）').astype(str).to_numpy()
    h_pts = list(H.geometry.representative_point())
    rows = []
    for i, q in enumerate(h_pts):
        dists = P.geometry.distance(q)
        j = int(dists.idxmin())
        rows.append({
            'hospital_name': h_names[i],
            'nearest_park_name': str(P.loc[j, 'name']) if pd.notna(P.loc[j, 'name']) else '（未命名）',
            'distance_to_nearest_park_m': round(float(dists.iloc[j]), 1),
            'parks_within_500m': int((dists <= 500).sum()),
            'parks_within_1000m': int((dists <= 1000).sum()),
            'within_1km_union': bool(P.geometry.buffer(1000).union_all().contains(q)) if i == 0 else None,
        })
    hdist = pd.DataFrame(rows)
    # 补全 within_1km_union（用统一并集一次判断）
    union_1k = unary_union(P.geometry.buffer(1000))
    hdist['within_1km_union'] = [bool(q.within(union_1k)) for q in h_pts]
    hdist.to_csv(OUT / 'hospital_distance_to_park.csv', index=False, encoding='utf-8-sig')
    max_nearby = int(hdist['parks_within_1000m'].max())
    top_nearby = hdist.loc[hdist['parks_within_1000m'] == max_nearby, 'hospital_name'].tolist()
    huaxi_nearby = int(hdist.loc[hdist['hospital_name'] == '华西医院', 'parks_within_1000m'].iloc[0]) if (hdist['hospital_name'] == '华西医院').any() else None
    du.check(max_nearby == 14, f'1 km 内公园数最多 14 个（实测 {max_nearby}，医院：{top_nearby}）')
    print(f"  1 km 内公园数最多 {max_nearby} 个：{top_nearby}；华西医院 {huaxi_nearby} 个")

    # 500 m vs 1000 m 对比
    st_500 = coverage_stats(P, H, POI, U, 500)
    comparison = pd.DataFrame([st_500, st_1k])
    comparison.to_csv(OUT / 'comparison_500_vs_1000.csv', index=False, encoding='utf-8-sig')
    du.check(st_500['hospitals_inside'] == 84 and st_500['hosp_dist_le_radius'] == 84,
             '500 m 阈值：医院覆盖 84/129（与距离 <=500 m 的 84 家一致）')

    # ---------- 步骤 4：单公园缓冲与体积感检查 ----------
    print('[步骤 4] 单公园缓冲与体积感检查 ...')
    single = P.loc[P['name'] == '凤凰山公园'].iloc[0]
    park_km2 = round(float(single.geometry.area) / 1e6, 3)
    buffer_km2 = round(float(single.geometry.buffer(1000).area) / 1e6, 3)
    du.check(park_km2 == 1.503 and buffer_km2 == 9.845,
             '凤凰山公园面积 1.503 km²，1000 m 缓冲 9.845 km²')
    single_info = {
        'park': '凤凰山公园',
        'park_area_km2': park_km2,
        'buffer_1000m_area_km2': buffer_km2,
        'note': '1 km 缓冲后面积 9.845 km²，约为公园本体的 6.5 倍；用“公园面积 + 周长×1km + π×1km²”粗略估算会因形状/孔洞/狭长产生偏差，以几何 buffer 为准。',
    }

    # ---------- 步骤 5：裁剪/范围筛选（S2 范围） ----------
    print('[步骤 5] 按 S2 范围裁剪/筛选 ...')
    s2 = box(*S2_BBOX)
    parks_intersects = int(parks.geometry.intersects(s2).sum())
    hosp_intersects = int(hospitals.geometry.intersects(s2).sum())
    pois_within = int(pois.geometry.within(s2).sum())
    clip_stats = {
        's2_bbox_wgs84': list(S2_BBOX),
        'parks_intersects': parks_intersects,
        'hospitals_intersects': hosp_intersects,
        'pois_within': pois_within,
        'rule': '面（parks/hospitals）用 intersects（含压线）；点（pois）用 within（落入框内）；两者不能混用后直接比较数量。',
        'note': 'S2 影像外包范围约 103.8787–104.0511°E、30.6100–30.7250°N；不能把 UTM 外框直接当 4326 坐标。',
    }
    du.check(parks_intersects == 153 and hosp_intersects == 48 and pois_within == 2175,
             'S2 范围内：公园 intersects 153、医院 intersects 48、POI within 2175')
    print(f"  S2 范围：parks_intersects={parks_intersects}、hosp_intersects={hosp_intersects}、pois_within={pois_within}")

    # ---------- 绘图：可达性地图 ----------
    print('[绘图] 生成 reach_map.png、buffer_trap.png、distance_histogram.png ...')
    minx, miny, maxx, maxy = box(*STUDY_BBOX).bounds
    bbox_utm = gpd.GeoSeries([box(*STUDY_BBOX)], crs=4326).to_crs(TO_UTM).iloc[0]
    bx0, by0, bx1, by1 = bbox_utm.bounds
    fig, ax = plt.subplots(figsize=(8.6, 8.8))
    # 研究区矩形
    ax.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, facecolor='#f8fafc', edgecolor='#64748b', lw=0.9, ls='--', zorder=0))
    # 道路底图（先用 WGS84 画也可，这里统一 UTM）
    roads_utm = data['roads'].to_crs(TO_UTM)
    roads_utm.plot(ax=ax, color='#e2e8f0', linewidth=0.35, zorder=1)
    # 并集缓冲
    gpd.GeoSeries([union_1k], crs=TO_UTM).plot(ax=ax, facecolor='#bfdbfe', edgecolor='#3b82f6', linewidth=1.1, alpha=0.75, zorder=2)
    # 公园
    P.plot(ax=ax, color='#16a34a', edgecolor='#166534', linewidth=0.25, zorder=3)
    # POI 点
    POI.plot(ax=ax, color='#94a3b8', markersize=0.7, alpha=0.55, zorder=4)
    # 医院
    H.plot(ax=ax, color='#dc2626', edgecolor='white', linewidth=0.35, markersize=11, zorder=5)
    ax.set_xlim(bx0 - 1200, bx1 + 1200); ax.set_ylim(by0 - 1200, by1 + 1200)
    ax.set_aspect('equal')
    ax.set_xlabel('UTM 48N 东向（m）', fontsize=8.5); ax.set_ylabel('UTM 48N 北向（m）', fontsize=8.5)
    ax.tick_params(labelsize=7.5)
    ax.set_title('成都公园 1 km 直线缓冲并集与医院/POI 覆盖（EPSG:32648）', fontsize=12.5, fontweight='bold', pad=10)
    # 指北针
    ax.annotate('N', xy=(0.965, 0.965), xytext=(0.965, 0.885), xycoords='axes fraction',
                arrowprops=dict(arrowstyle='-|>', color='#111827', lw=1.6, mutation_scale=13),
                ha='center', va='center', fontsize=10, fontweight='bold')
    # 比例尺 5 km
    x0 = bx0 + (bx1 - bx0) * 0.055; y0 = by0 + (by1 - by0) * 0.085
    ax.add_patch(plt.Rectangle((x0, y0), 2500, 300, facecolor='#111827', zorder=8))
    ax.add_patch(plt.Rectangle((x0 + 2500, y0), 2500, 300, facecolor='white', edgecolor='#111827', lw=0.6, zorder=8))
    ax.text(x0, y0 + 450, '0', fontsize=7, ha='center'); ax.text(x0 + 2500, y0 + 450, '2.5', fontsize=7, ha='center'); ax.text(x0 + 5000, y0 + 450, '5 km', fontsize=7, ha='center')
    handles = [
        Patch(facecolor='#bfdbfe', edgecolor='#3b82f6', label=f'1 km 缓冲并集 {st_1k["union_km2"]} km²（覆盖率 {st_1k["coverage_pct_of_bbox"]}%）'),
        Patch(facecolor='#16a34a', edgecolor='#166534', label='公园面（parks，352）'),
        Line2D([0], [0], marker='o', color='w', markerfacecolor='#dc2626', markeredgecolor='white', markersize=7, label=f'医院（129，覆盖 {st_1k["hospitals_inside"]}/129）'),
        Line2D([0], [0], marker='o', color='w', markerfacecolor='#94a3b8', markersize=5, label=f'POI（6942，覆盖 {st_1k["pois_inside"]}/6942）'),
        Patch(facecolor='#e2e8f0', edgecolor='#cbd5e1', label='OSM 道路（7685）'),
        Line2D([0], [0], color='#64748b', ls='--', lw=0.9, label='研究区矩形（OSM 公园包络，251.8 km²）'),
    ]
    ax.legend(handles=handles, loc='lower right', fontsize=6.9, framealpha=0.95, edgecolor='#cbd5e1')
    fig.text(0.012, 0.012, '数据：© OpenStreetMap contributors（ODbL 1.0，2026-12-27 快照）；缓冲为 EPSG:32648 下 1000 m 直线缓冲，非路网/步行可达性；POI 高覆盖受研究区与 OSM 收录口径影响。仅教学演示。',
             fontsize=7.0, color='#475569', va='bottom')
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    fig.savefig(OUT / 'reach_map.png', dpi=130, facecolor='white')
    plt.close(fig)

    # 绘图：4326 陷阱 + 0.01° 形状
    fig2, axes = plt.subplots(1, 2, figsize=(12.2, 5.2))
    ax = axes[0]
    geoms = [phx] if phx.geom_type == 'Polygon' else list(phx.geoms)
    for g0 in geoms:
        ax.plot(*g0.exterior.xy, color='#16a34a', lw=1.0)
    # 4326 buffer(1000) 的包围盒太大，画不出；用窄窗展示其概念：以凤凰山公园范围为例标出 buffer(1000) 数值范围
    ax.set_xlim(phx.bounds[0] - 0.01, phx.bounds[2] + 0.01)
    ax.set_ylim(phx.bounds[1] - 0.01, phx.bounds[3] + 0.01)
    ax.set_title('错误示范：EPSG:4326 上 buffer(1000)', fontsize=11.5)
    ax.set_xlabel('经度（°）'); ax.set_ylabel('纬度（°）')
    ax.text(0.03, 0.95,
            '对凤凰山公园（仅约 0.02°×0.02°）\n在单位=度的图层上 buffer(1000)：\n包围盒 = [-895.79, -968.97, 1104.06, 1030.28]\n→ 约 1000 度，不是 1000 米！\n正确做法：先 to_crs(32648) 再 buffer(1000)',
            transform=ax.transAxes, va='top', fontsize=8.4, color='#991b1b',
            bbox=dict(boxstyle='round,pad=0.5', facecolor='#fef2f2', edgecolor='#fca5a5'))
    ax.grid(alpha=0.25, ls=':')

    ax2 = axes[1]
    t32648 = __import__('pyproj').Transformer.from_crs('EPSG:4326', 'EPSG:32648', always_xy=True)
    cx, cy = t32648.transform(*c)
    sq = Point(*c).buffer(0.01)
    sq_utm = gpd.GeoSeries([sq], crs=4326).to_crs(TO_UTM).iloc[0]
    sx = np.array(sq_utm.exterior.xy[0]) - cx; sy = np.array(sq_utm.exterior.xy[1]) - cy
    circ = Point(0, 0).buffer(1000, quad_segs=64)
    ax2.fill(sx / 1000, sy / 1000, color='#fde68a', alpha=0.75, edgecolor='#b45309', lw=1.5, label='buffer(0.01°)（在 4326 构造后投影显示）')
    ax2.plot(np.array(circ.exterior.xy[0]) / 1000, np.array(circ.exterior.xy[1]) / 1000, color='#1d4ed8', lw=1.8, ls='--', label='真 1 km 圆（EPSG:32648 下 buffer(1000)）')
    ax2.annotate('', xy=(east_km, 0), xytext=(0, 0), arrowprops=dict(arrowstyle='<->', color='#b45309', lw=1.2))
    ax2.annotate('', xy=(0, north_km), xytext=(0, 0), arrowprops=dict(arrowstyle='<->', color='#b45309', lw=1.2))
    ax2.text(east_km / 2, -0.11, f'东西 {east_km} km', ha='center', va='top', fontsize=8.6, color='#92400e')
    ax2.text(0.06, north_km / 2, f'南北 {north_km} km', ha='left', va='center', fontsize=8.6, color='#92400e')
    ax2.set_xlim(-1.35, 1.35); ax2.set_ylim(-1.35, 1.35); ax2.set_aspect('equal')
    ax2.set_xlabel('东向偏移（km）'); ax2.set_ylabel('北向偏移（km）')
    ax2.set_title('0.01° 在成都：东西 0.958 km、南北 1.109 km（非正圆）', fontsize=11.5)
    ax2.grid(alpha=0.25, ls=':'); ax2.legend(fontsize=8, loc='lower right')
    fig2.suptitle('1-07 步骤 2：为什么不能直接在 EPSG:4326 上 buffer(1000)', fontsize=13.5, fontweight='bold')
    fig2.tight_layout(rect=(0, 0.04, 1, 0.93))
    du.add_figure_note(fig2, '数据：成都 OSM parks（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）；测地线长度用 WGS84 椭球计算。仅教学演示。', y=0.006, fontsize=7.6)
    du.save_fig(fig2, OUT / 'buffer_trap.png', dpi=140)

    # 绘图：医院到最近公园距离分布
    fig3, ax3 = plt.subplots(figsize=(9.4, 4.6))
    dist = hdist['distance_to_nearest_park_m'].to_numpy()
    bins = np.arange(0, 5500, 250)
    ax3.hist(np.clip(dist, 0, 5000), bins=bins, color='#f59e0b', edgecolor='white', lw=0.6)
    ax3.axvline(500, color='#2563eb', ls='--', lw=1.4, label='500 m：84 家')
    ax3.axvline(1000, color='#dc2626', ls='--', lw=1.4, label='1000 m：107 家')
    ax3.axvline(397.5, color='#111827', ls=':', lw=1.4, label='中位数 397.5 m')
    ax3.set_xlabel('医院代表点到最近公园面的距离（m，EPSG:32648）'); ax3.set_ylabel('医院数量（家）')
    ax3.set_title('129 家医院到最近公园距离：84 家 ≤500 m，107 家 ≤1000 m，最大 5096.6 m', fontsize=11.2)
    ax3.legend(fontsize=8.3, loc='upper right'); ax3.grid(axis='y', alpha=0.25, ls=':')
    ax3.text(0.985, 0.72, f'中位 {st_1k["hosp_dist_median_m"]} m\n≤500 m：{st_500["hosp_dist_le_radius"]} 家\n≤1000 m：{st_1k["hosp_dist_le_radius"]} 家',
             transform=ax3.transAxes, ha='right', va='top', fontsize=8.2, color='#374151',
             bbox=dict(boxstyle='round,pad=0.35', facecolor='#f8fafc', edgecolor='#cbd5e1'))
    fig3.tight_layout(rect=(0, 0.05, 1, 1))
    du.add_figure_note(fig3, '数据：成都 OSM parks/hospitals（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）；医院取代表点，距离为到公园面的最短直线距离（非路网）。仅教学演示。', y=0.006, fontsize=7.2)
    du.save_fig(fig3, OUT / 'distance_histogram.png', dpi=140)

    # 绘图：单公园缓冲 + 500/1000 m 对比
    fig4, axes4 = plt.subplots(1, 2, figsize=(12.2, 5.4))
    axs = axes4[0]
    single_utm = single.geometry
    buf_single = single_utm.buffer(1000)
    gpd.GeoSeries([buf_single], crs=TO_UTM).plot(ax=axs, facecolor='#bfdbfe', edgecolor='#3b82f6', lw=1.2, alpha=0.8)
    gpd.GeoSeries([single_utm], crs=TO_UTM).plot(ax=axs, color='#16a34a', edgecolor='#166534', lw=0.8)
    sbx0, sby0, sbx1, sby1 = buf_single.bounds
    axs.set_xlim(sbx0 - 400, sbx1 + 400); axs.set_ylim(sby0 - 400, sby1 + 400)
    axs.set_aspect('equal')
    axs.set_title(f'单公园体积感：凤凰山公园 {park_km2} km² → 1 km 缓冲 {buffer_km2} km²', fontsize=10.8)
    axs.set_xlabel('UTM 48N 东向（m）'); axs.set_ylabel('UTM 48N 北向（m）')
    axs.legend(handles=[Patch(facecolor='#bfdbfe', edgecolor='#3b82f6', label='1 km 缓冲 9.845 km²'),
                        Patch(facecolor='#16a34a', edgecolor='#166534', label='公园本体 1.503 km²')],
               fontsize=7.8, loc='lower right')
    axs.grid(alpha=0.2, ls=':')
    # 阈值对比柱状图
    axb = axes4[1]
    metrics = ['并集 km²', '医院覆盖数', 'POI 覆盖数/10', '高校覆盖数']
    v500 = [st_500['union_km2'], st_500['hospitals_inside'], st_500['pois_inside'] / 10, st_500['universities_inside']]
    v1000 = [st_1k['union_km2'], st_1k['hospitals_inside'], st_1k['pois_inside'] / 10, st_1k['universities_inside']]
    xx = np.arange(len(metrics)); w = 0.36
    b1 = axb.bar(xx - w / 2, v500, w, color='#93c5fd', edgecolor='#334155', lw=0.5, label='500 m 阈值')
    b2 = axb.bar(xx + w / 2, v1000, w, color='#1d4ed8', edgecolor='#334155', lw=0.5, label='1000 m 阈值')
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axb.text(bar.get_x() + bar.get_width() / 2, h + 4, f'{h:.1f}' if h < 30 else f'{h:.0f}', ha='center', va='bottom', fontsize=7.4)
    axb.set_xticks(xx); axb.set_xticklabels(metrics, fontsize=8.2)
    axb.set_title('阈值对比：500 m vs 1000 m', fontsize=10.8)
    axb.set_ylabel('指标值（POI 数已 ÷10）'); axb.legend(fontsize=8, loc='upper left'); axb.grid(axis='y', alpha=0.25, ls=':')
    fig4.suptitle('1-07 步骤 4：单公园缓冲体积感与 500/1000 m 阈值对比', fontsize=13, fontweight='bold')
    fig4.tight_layout(rect=(0, 0.04, 1, 0.93))
    du.add_figure_note(fig4, '数据：成都 OSM parks/hospitals/pois/universities（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）；EPSG:32648 直线缓冲。仅教学演示。', y=0.006, fontsize=7.4)
    du.save_fig(fig4, OUT / 'single_park_and_thresholds.png', dpi=140)

    # ---------- 1-07 指标表 + 说明 ----------
    metrics_rows = []
    for k, v in [('并集面积（km²）', st_1k['union_km2']), ('缓冲面积求和（km²，含重叠）', st_1k['sum_buffer_km2']),
                 ('研究区矩形面积（km²）', st_1k['study_bbox_km2']), ('并集占研究区比例（%）', st_1k['coverage_pct_of_bbox']),
                 ('医院覆盖', f"{st_1k['hospitals_inside']}/{st_1k['hospitals_total']}（{st_1k['hospitals_pct']}%）"),
                 ('POI 覆盖', f"{st_1k['pois_inside']}/{st_1k['pois_total']}（{st_1k['pois_pct']}%）"),
                 ('高校覆盖', f"{st_1k['universities_inside']}/{st_1k['universities_total']}（{st_1k['universities_pct']}%）"),
                 ('医院到最近公园距离中位数（m）', st_1k['hosp_dist_median_m']),
                 ('医院到最近公园距离最大（m）', st_1k['hosp_dist_max_m']),
                 ('医院 ≤500 m', st_1k['hosp_dist_le_radius'] if False else st_500['hosp_dist_le_radius']),
                 ('医院 ≤1000 m', st_1k['hosp_dist_le_radius'])]:
        metrics_rows.append({'metric': k, 'value': v})
    pd.DataFrame(metrics_rows).to_csv(OUT / 'accessibility_table.csv', index=False, encoding='utf-8-sig')

    reach_metrics = {
        'coverage_1000m': st_1k,
        'coverage_500m': st_500,
        'trap_4326': trap,
        'single_park': single_info,
        'clip_s2': clip_stats,
        'max_parks_within_1000m': {'max': max_nearby, 'hospitals': top_nearby, 'huaxi_nearby': huaxi_nearby},
        'study_bbox_wgs84': list(STUDY_BBOX),
        'notes': [
            '研究区矩形为 OSM 公园包络（103.98–104.134°E、30.594–30.748°N），不是行政边界，也不是 S2 范围。',
            '缓冲为 EPSG:32648 下 1000 m 直线缓冲，非路网/步行可达性；OSMnx 未安装，路网分析留待第二季 2-02。',
            '面对象（医院/高校）取代表点，POI 为点；并集面积 246.51 km² 不得与缓冲面积求和 1385.07 km² 混用。',
            'POI 99.7% 覆盖受研究区小与 OSM 收录口径影响，不能外推全市。',
        ],
    }
    du.write_json(OUT / 'reach_metrics.json', reach_metrics)

    notes = f'''# 1-07 公园 1 公里可达性分析说明（由 run.py 实测生成）

## 1. 口径

- 研究区：本集“研究区矩形”取 OSM 公园包络 103.98–104.134°E、30.594–30.748°N，EPSG:32648 下 251.8 km²；不是行政边界，也不是 S2 范围（S2 范围见下）。
- 投影：全部缓冲/并集/距离在 EPSG:32648（WGS 84 / UTM 48N）下计算。
- 对象：公园 352 个面；医院 129 个面取 `representative_point()`；POI 6942 个点；高校 37 个面取代表点。
- 并集 vs 求和：352 个公园各做 1000 m 缓冲后面积求和 1385.07 km²（含大量重叠，不能当覆盖面积）；`unary_union` 并集 246.51 km²（覆盖率 97.9%）。
- 直线近似：本集为直线缓冲可达性近似，不是步行/路网服务区，不考虑河流、铁路、单行、过街等障碍。

## 2. 指标表（1000 m 阈值，除非另注）

| 指标 | 实测 |
|---|---|
| 缓冲面积求和（km²） | {st_1k['sum_buffer_km2']} |
| 并集面积（km²） | {st_1k['union_km2']} |
| 重叠重复面积（km²） | {st_1k['overlap_km2']} |
| 研究区矩形面积（km²） / 并集覆盖率 | {st_1k['study_bbox_km2']} / {st_1k['coverage_pct_of_bbox']}% |
| 医院覆盖 | {st_1k['hospitals_inside']}/{st_1k['hospitals_total']}（{st_1k['hospitals_pct']}%） |
| POI 覆盖 | {st_1k['pois_inside']}/{st_1k['pois_total']}（{st_1k['pois_pct']}%） |
| 高校覆盖 | {st_1k['universities_inside']}/{st_1k['universities_total']}（{st_1k['universities_pct']}%） |
| 医院到最近公园距离：≤500 m / ≤1000 m | {st_500['hosp_dist_le_radius']} / {st_1k['hosp_dist_le_radius']} 家 |
| 距离中位数 / 最小 / 最大（m） | {st_1k['hosp_dist_median_m']} / {st_1k['hosp_dist_min_m']} / {st_1k['hosp_dist_max_m']} |
| 1 km 内公园数最多 | {max_nearby} 个（{'、'.join(top_nearby)}）；华西医院 {huaxi_nearby} 个 |
| 500 m 阈值：并集 / 医院 / POI / 高校 | {st_500['union_km2']} km² / {st_500['hospitals_inside']} / {st_500['pois_inside']} / {st_500['universities_inside']} |

## 3. 对比实验

1. **4326 上 buffer(1000)**：凤凰山公园在 EPSG:4326 上 buffer(1000) 的包围盒为 {trap_bounds}，相当于约 1000 度，完全错误；必须先投影到 32648。
2. **0.01° 在成都**：东西 {east_km} km、南北 {north_km} km，测地面积 {area_001} km²；1 km 经度差约 {trap['one_km_in_deg_lon']}°、纬度差约 {trap['one_km_in_deg_lat']}°。固定 0.01° 当 1 km 在东西向会少算约 42 m。
3. **500 m vs 1000 m**：并集 {st_500['union_km2']} → {st_1k['union_km2']} km²；医院覆盖 {st_500['hospitals_inside']} → {st_1k['hospitals_inside']} 家；POI {st_500['pois_inside']} → {st_1k['pois_inside']}；高校 {st_500['universities_inside']} → {st_1k['universities_inside']}。
4. **S2 范围裁剪**：parks intersects {parks_intersects}、hospitals intersects {hosp_intersects}、pois within {pois_within}；面用 intersects（含压线）、点用 within，不能混用比较。

## 4. 单公园缓冲体积感

- 凤凰山公园本体 1.503 km²；1 km 缓冲后 9.845 km²（约 6.5 倍）。粗略公式“面积 + 周长×1 km + π×1 km²”会因形状、孔洞、狭长而偏差，应以几何 buffer 为准。

## 5. 边界与限制

- 直线缓冲不是路网可达性；OSMnx 未安装，真实路网服务区见第二季 2-02。
- 医院/高校取代表点，POI 为点数据；未考虑出入口、门禁、地形高差与河流阻隔。
- POI 99.7% 覆盖受研究区范围小与 OSM 收录口径影响，不能外推到全市。
- 本分析仅用于教学，不构成规划、无障碍或公共服务评估依据。
'''
    du.write_text(OUT / 'reach_notes.md', notes)

    # ---------- summary.json ----------
    summary = {
        'episode': '1-07',
        'title': '缓冲区不是随便画：矢量空间分析',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：确认数据与 CRS',
            '步骤 2：验证 4326 缓冲陷阱与 0.01 度真实距离',
            '步骤 3：正确的 1 公里缓冲并集与覆盖统计',
            '步骤 4：单公园缓冲与体积感检查',
            '步骤 5：裁剪/范围筛选（S2 范围）',
        ],
        'steps_environment_only': [
            '步骤 6（环境前提）：网络分析与交互出图（OSMnx 未安装 / QGIS 未实跑；提供 pipeline/osmnx_reference.py 与 config/ 说明）',
        ],
        'layer_counts': layer_counts,
        'crs': 'EPSG:4326',
        'coverage_1000m': st_1k,
        'coverage_500m': st_500,
        'comparison_500_vs_1000': [st_500, st_1k],
        'trap_4326': trap,
        'single_park': single_info,
        'clip_s2': clip_stats,
        'max_parks_within_1000m': {'max': max_nearby, 'hospitals': top_nearby, 'huaxi_nearby': huaxi_nearby},
        'study_bbox_wgs84': list(STUDY_BBOX),
        'files': [],
    }
    for name in ['reach_metrics.json', 'accessibility_table.csv', 'comparison_500_vs_1000.csv',
                 'hospital_distance_to_park.csv', 'reach_map.png', 'buffer_trap.png',
                 'distance_histogram.png', 'single_park_and_thresholds.png', 'reach_notes.md']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    total_mb = sum(f['bytes'] for f in summary['files']) / 1048576
    print(f'[完成] 1-07 全部步骤通过；outputs 合计约 {total_mb:.2f} MB')
    return 0


if __name__ == '__main__':
    sys.exit(main())
