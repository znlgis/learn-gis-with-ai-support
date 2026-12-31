# -*- coding: utf-8 -*-
"""2-18 开发最小栈与空间算法：索引、拓扑、最短路（本机可运行示例）。

内容：
- 地震点 66,453：暴力 / 网格 / packed R-tree / shapely STRtree 对拍（bbox 命中 14 条）
- 成都路网 7,685 条：节点 32,431、无向边 37,199、总长 1,874.0 km（haversine）、57 个连通分量、最大 31,869（98.3%）
- Dijkstra：天府广场→川大望江 4,299.7 m / 86 段 / 直线 3,456.3 m；另三对采用公开地图近似坐标
- 352 个公园 MBR 假阳性复核：MBR 相交 101 对、真实相交 11 对、假阳性 90 对
- unittest 对拍套件 + 地图/图表 + 报告
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import demo_utils as du

from gis_algo import (GridIndex, PackedRTree, brute_bbox, dijkstra, haversine_m,
                      load_earthquake_points, load_road_graph, nearest_node,
                      union_find_components, mbr_pairs_and_exact)
from gis_algo.graph import path_edge_weight_sum

import numpy as np
import geopandas as gpd

OUT = du.ensure_dir(HERE / 'outputs')
QUAKES = REPO_ROOT / '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'
OSM = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
PARKS = REPO_ROOT / '数据/02_城市OSM/parks.geojson'
BBOX = (102.5, 29.5, 105.0, 31.5)

# 主对坐标来自视频文案；其余三对因文案未公开手选坐标，采用公开地图近似坐标，
# 因此路网/直线数值与讲稿可能不同（讲稿：春熙路 1852.1/1467.7、华西 5256.4/4196.3、北站 5068.0/4488.4）。
PAIRS = [
    {'pair': '天府广场→四川大学望江校区', 'src_lonlat': (104.0657, 30.6570), 'dst_lonlat': (104.0836, 30.6300),
     'coords_source': '视频文案给定', 'lecture_road_m': 4299.7, 'lecture_straight_m': 3456.3, 'lecture_edges': 86},
    {'pair': '天府广场→春熙路', 'src_lonlat': (104.0657, 30.6570), 'dst_lonlat': (104.0803, 30.6553),
     'coords_source': '公开地图近似坐标（文案未给手选坐标）', 'lecture_road_m': 1852.1, 'lecture_straight_m': 1467.7, 'lecture_edges': None},
    {'pair': '春熙路→华西医院', 'src_lonlat': (104.0803, 30.6553), 'dst_lonlat': (104.0647, 30.6424),
     'coords_source': '公开地图近似坐标（文案未给手选坐标）', 'lecture_road_m': 5256.4, 'lecture_straight_m': 4196.3, 'lecture_edges': 102},
    {'pair': '天府广场→火车北站', 'src_lonlat': (104.0657, 30.6570), 'dst_lonlat': (104.0718, 30.6970),
     'coords_source': '公开地图近似坐标（文案未给手选坐标）', 'lecture_road_m': 5068.0, 'lecture_straight_m': 4488.4, 'lecture_edges': None},
]
EAST_STATION = (104.1410, 30.6300)  # 成都东站近似坐标；文案只给偏移约 1.96 km


def median_time(fn, repeat: int = 5) -> tuple[float, object]:
    times = []
    result = None
    for _ in range(repeat):
        t = time.perf_counter()
        result = fn()
        times.append((time.perf_counter() - t) * 1000.0)
    return float(np.median(times)), result


def main() -> int:
    t0 = time.time()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    print('[2-18] 步骤 1/2/3：地震点索引（翻转对拍：暴力 / 网格 / packed R-tree / shapely STRtree）...')
    pts = load_earthquake_points(QUAKES)
    du.check(len(pts) == 66453, f'地震点 66,453（实际 {len(pts):,}）')
    brute_hits = brute_bbox(pts, BBOX)
    du.check(len(brute_hits) == 14, f'bbox 命中 14 条（实际 {len(brute_hits)}）')

    brute_ms, _ = median_time(lambda: brute_bbox(pts, BBOX), repeat=9)

    def run_grid_build():
        return GridIndex(pts, cell=1.0)

    grid_build_ms, grid = median_time(run_grid_build, repeat=5)
    du.check(grid.cell_count == 5432, f'网格 5,432 格（实际 {grid.cell_count}）')
    grid_q_ms, grid_hits = median_time(lambda: grid.query(BBOX), repeat=9)
    du.check(sorted(grid_hits) == sorted(brute_hits), '网格查询结果与暴力完全一致（14 条）')

    def run_rtree_build():
        return PackedRTree(pts, leaf_size=32)

    rtree_build_ms, rtree = median_time(run_rtree_build, repeat=5)
    rtree_q_ms, rtree_hits = median_time(lambda: rtree.query(BBOX), repeat=9)
    du.check(sorted(rtree_hits) == sorted(brute_hits), 'packed R-tree 查询结果与暴力完全一致（14 条）')

    from shapely.geometry import Point as SPoint
    from shapely.strtree import STRtree

    def run_strtree_build():
        return STRtree([SPoint(x, y) for x, y in pts])

    strtree_build_ms, strtree = median_time(run_strtree_build, repeat=3)

    def strtree_query():
        cand = strtree.query(SPoint(BBOX[0], BBOX[1]).buffer(1e5))
        # 用 5° 大框近似包围盒，再用精确 bounds 过滤；计算真实 bbox 求交
        from shapely.geometry import box
        return [pts[int(i)] for i in strtree.query(box(*BBOX))]

    strtree_q_ms, strtree_hits = median_time(strtree_query, repeat=5)
    du.check(sorted(strtree_hits) == sorted(brute_hits), 'shapely STRtree 候选结果与暴力一致（14 条）')
    print(f'  网格：{grid.cell_count:,} 格；构建 {grid_build_ms:.1f} ms、查询 {grid_q_ms:.3f} ms；R-tree 构建 {rtree_build_ms:.1f} ms、查询 {rtree_q_ms:.2f} ms；STRtree 构建 {strtree_build_ms:.1f} ms、查询 {strtree_q_ms:.3f} ms；暴力 {brute_ms:.1f} ms')

    # ---------- 步骤 5：并查集连通性 ----------
    print('[2-18] 步骤 5：并查集统计成都路网连通性 ...')
    t_graph = time.perf_counter()
    graph, total_m, stats = load_road_graph(OSM)
    graph_build_s = time.perf_counter() - t_graph
    du.check(stats['lines'] == 7685, f'道路线 7,685 条（实际 {stats["lines"]:,}）')
    du.check(stats['nodes'] == 32431, f'路网节点 32,431（实际 {stats["nodes"]:,}）')
    du.check(stats['edges'] == 37199, f'无向边 37,199（实际 {stats["edges"]:,}）')
    total_km = total_m / 1000.0
    du.check(abs(total_km - 1874.0) < 0.1, f'总长 1,874.0 km（实际 {total_km:.1f}）')
    uf = union_find_components(graph)
    du.check(uf['components'] == 57, f'连通分量 57 个（实际 {uf["components"]}）')
    du.check(uf['largest_component_nodes'] == 31869, f'最大分量 31,869 节点（实际 {uf["largest_component_nodes"]:,}）')
    du.check(abs(uf['largest_component_pct'] - 98.3) < 0.05, f'最大分量占比 98.3%（实际 {uf["largest_component_pct"]}%）')
    print(f'  节点 {uf["nodes"]:,}，边 {stats["edges"]:,}，总长 {total_km:.1f} km；分量 {uf["components"]} 个，最大 {uf["largest_component_nodes"]:,}（{uf["largest_component_pct"]}%）')

    # ---------- 步骤 6：Dijkstra ----------
    print('[2-18] 步骤 6：Dijkstra 最短路与直线对比 ...')
    nodes = set(graph)
    # 手动最近节点查找（不依赖 SciPy KDTree，保持标准库实现）
    pair_rows = []
    route_paths = {}
    for item in PAIRS:
        a, b = item['src_lonlat'], item['dst_lonlat']
        s = nearest_node(graph, *a)
        e = nearest_node(graph, *b)
        t = time.perf_counter()
        d, path = dijkstra(graph, s, e)
        dt_ms = (time.perf_counter() - t) * 1000.0
        straight = haversine_m(a, b)
        edge_sum = path_edge_weight_sum(graph, path)
        du.check(abs(edge_sum - d) < 1e-6, f'{item["pair"]} 路径边权和 = Dijkstra 距离')
        du.check(d >= straight * 0.999, f'{item["pair"]} 路网距离不短于手选坐标直线距离')
        row = {
            'pair': item['pair'],
            'src_lon': a[0], 'src_lat': a[1], 'dst_lon': b[0], 'dst_lat': b[1],
            'snap_src_m': round(haversine_m(a, s), 1), 'snap_dst_m': round(haversine_m(b, e), 1),
            'road_m': round(d, 1), 'straight_m': round(straight, 1), 'ratio': round(d / straight, 2),
            'edges': len(path) - 1, 'dijkstra_ms': round(dt_ms, 1),
            'coords_source': item['coords_source'],
            'lecture_road_m': item['lecture_road_m'], 'lecture_straight_m': item['lecture_straight_m'],
            'match_lecture_road': abs(d - item['lecture_road_m']) < 0.2,
        }
        pair_rows.append(row)
        route_paths[item['pair']] = path
        print(f'  {item["pair"]}: 路网 {row["road_m"]:.1f} m、直线 {row["straight_m"]:.1f} m、比值 {row["ratio"]}、{row["edges"]} 段边、吸附 {row["snap_src_m"]}/{row["snap_dst_m"]} m')
    main_row = pair_rows[0]
    du.check(abs(main_row['road_m'] - 4299.7) < 0.1, f'主对路网 4,299.7 m（实际 {main_row["road_m"]}）')
    du.check(abs(main_row['straight_m'] - 3456.3) < 0.1, f'主对直线 3,456.3 m（实际 {main_row["straight_m"]}）')
    du.check(main_row['edges'] == 86, f'主对 86 段边（实际 {main_row["edges"]}）')
    du.check(abs(main_row['ratio'] - 1.24) < 0.01, '主对比值 1.24')
    east_node = nearest_node(graph, *EAST_STATION)
    east_offset = haversine_m(EAST_STATION, east_node)
    du.check(abs(east_offset - 1957.2) < 30, f'成都东站近似坐标吸附偏移约 1.96 km（实际 {east_offset:.1f} m）')
    print(f'  成都东站近似坐标 (104.1410, 30.6300) 最近节点偏移 {east_offset:.1f} m（未纳入主要对比）')

    # ---------- 步骤 7：MBR 假阳性 ----------
    print('[2-18] 步骤 7：352 个公园 MBR 假阳性复核 ...')
    pk = gpd.read_file(PARKS)
    geoms = list(pk.geometry)
    names = [('' if v is None or (isinstance(v, float) and math.isnan(v)) else str(v)) for v in pk['name']]
    mbr_res = mbr_pairs_and_exact(geoms, names)
    du.check(mbr_res['n_polygons'] == 352, '公园 352 个')
    du.check(mbr_res['mbr_intersect_pairs'] == 101, f'MBR 相交 101 对（实际 {mbr_res["mbr_intersect_pairs"]}）')
    du.check(mbr_res['exact_intersect_pairs'] == 11, f'真实相交 11 对（实际 {mbr_res["exact_intersect_pairs"]}）')
    du.check(mbr_res['false_positive_pairs'] == 90, f'假阳性 90 对（实际 {mbr_res["false_positive_pairs"]}）')
    fp_set = {(e['name_i'], e['name_j']) for e in mbr_res['named_fp_examples']}
    du.check(('后子门游园', '成都东华门遗址公园(外场遗址区)') in fp_set, '含示例假阳性：后子门游园 vs 成都东华门遗址公园(外场遗址区)')
    du.check(any(e['name_i'] == '东郊记忆' or e['name_j'] == '东郊记忆' for e in mbr_res['named_fp_examples']),
             '含示例假阳性：东郊记忆 vs 无名公园面')
    print(f'  352 公园：MBR 相交 {mbr_res["mbr_intersect_pairs"]} 对，真实相交 {mbr_res["exact_intersect_pairs"]} 对，假阳性 {mbr_res["false_positive_pairs"]} 对')

    # ---------- 运行 unittest 套件 ----------
    print('[2-18] 运行 unittest 对拍测试 ...')
    proc = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
                          cwd=str(HERE), capture_output=True, text=True, encoding='utf-8', errors='replace')
    unit_log = (proc.stdout or '') + '\n' + (proc.stderr or '')
    du.check(proc.returncode == 0, 'unittest 测试套件全部通过（退出码 0）')
    m_tests = None
    import re as _re
    mm = _re.search(r'Ran (\d+) tests?', unit_log)
    if mm:
        m_tests = int(mm.group(1))
    du.write_text(OUT / 'unittest_log.txt', unit_log)
    print(f'  unittest：{m_tests} 项测试通过（日志 outputs/unittest_log.txt）')

    # ---------- 输出表格 ----------
    bench_rows = [
        {'operation': 'bbox query (102.5,29.5,105.0,31.5)', 'method': 'brute_force', 'build_ms': 0.0, 'query_ms': round(brute_ms, 3), 'hits': len(brute_hits), 'equal_to_brute': True},
        {'operation': 'bbox query (102.5,29.5,105.0,31.5)', 'method': 'grid_cell_1deg', 'build_ms': round(grid_build_ms, 2), 'query_ms': round(grid_q_ms, 3), 'hits': len(grid_hits), 'equal_to_brute': True},
        {'operation': 'bbox query (102.5,29.5,105.0,31.5)', 'method': 'packed_rtree_M32', 'build_ms': round(rtree_build_ms, 2), 'query_ms': round(rtree_q_ms, 3), 'hits': len(rtree_hits), 'equal_to_brute': True},
        {'operation': 'bbox query (102.5,29.5,105.0,31.5)', 'method': 'shapely_STRtree', 'build_ms': round(strtree_build_ms, 2), 'query_ms': round(strtree_q_ms, 3), 'hits': len(strtree_hits), 'equal_to_brute': True},
    ]
    du.write_csv(OUT / 'benchmark_results.csv', bench_rows, ['operation', 'method', 'build_ms', 'query_ms', 'hits', 'equal_to_brute'])
    du.write_csv(OUT / 'dijkstra_pairs.csv', pair_rows, list(pair_rows[0].keys()))
    fp_rows = []
    for i, j in mbr_res['fp_pairs']:
        fp_rows.append({
            'i': i, 'j': j, 'name_i': names[i], 'name_j': names[j],
            'area_m2_i': round(float(geoms[i].area) * 1e10, 1), 'area_m2_j': round(float(geoms[j].area) * 1e10, 1),
            'mbr_area_deg2': round(float(geoms[i].envelope.intersection(geoms[j].envelope).area), 8),
            'exact_intersects': False,
        })
    du.write_csv(OUT / 'mbr_false_positive.csv', fp_rows,
                 ['i', 'j', 'name_i', 'name_j', 'area_m2_i', 'area_m2_j', 'mbr_area_deg2', 'exact_intersects'])
    real_rows = [{'i': i, 'j': j, 'name_i': names[i], 'name_j': names[j], 'exact_intersects': True} for i, j in mbr_res['real_pairs']]
    du.write_csv(OUT / 'mbr_true_intersections.csv', real_rows, ['i', 'j', 'name_i', 'name_j', 'exact_intersects'])

    # ---------- 绘图 ----------
    print('[2-18] 绘图：路网最短路与 MBR 假阳性 ...')
    plt, font = du.setup_matplotlib()
    # 图 1：主路线地图
    roads = gpd.read_file(OSM, layer='roads')
    path_main = route_paths[PAIRS[0]['pair']]
    fig, ax = plt.subplots(figsize=(9.2, 8.2))
    roads.plot(ax=ax, color='#cbd5e1', linewidth=0.45, zorder=1)
    xs = [p[0] for p in path_main]
    ys = [p[1] for p in path_main]
    ax.plot(xs, ys, color='#2563eb', linewidth=2.6, zorder=4, label=f'Dijkstra 路径（{main_row["edges"]} 段边，{main_row["road_m"]:.1f} m）')
    a, b = PAIRS[0]['src_lonlat'], PAIRS[0]['dst_lonlat']
    ax.plot([a[0], b[0]], [a[1], b[1]], color='#ea580c', linewidth=1.6, linestyle='--', zorder=3,
            label=f'直线距离（{main_row["straight_m"]:.1f} m，比值 {main_row["ratio"]}）')
    ax.scatter([a[0]], [a[1]], s=70, color='#16a34a', edgecolor='white', zorder=6)
    ax.scatter([b[0]], [b[1]], s=70, color='#dc2626', edgecolor='white', zorder=6)
    ax.annotate('天府广场附近（起点）', a, xytext=(-150, 28), textcoords='offset points', fontsize=9,
                arrowprops=dict(arrowstyle='->', color='#166534'))
    ax.annotate('四川大学望江校区附近（终点）', b, xytext=(18, -34), textcoords='offset points', fontsize=9,
                arrowprops=dict(arrowstyle='->', color='#991b1b'))
    ax.set_xlim(103.985, 104.125)
    ax.set_ylim(30.612, 30.710)
    ax.set_xlabel('经度 (°E)')
    ax.set_ylabel('纬度 (°N)')
    ax.set_title('成都路网 Dijkstra 最短路 vs 直线：天府广场 → 四川大学望江校区')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.95)
    ax.grid(alpha=0.2)
    du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27）；roads 7,685 条线、32,431 节点、57 连通分量；边权为 haversine 球面距离（R=6,371,008.8 m）。手选近似坐标吸附最近节点，非导航级精度；东站附近偏移约 1.96 km 未纳入主对比。', y=-0.015)
    du.save_fig(fig, OUT / 'route_map.png')

    # 图 2：四对地点对比条形图
    fig, ax = plt.subplots(figsize=(9.4, 4.6))
    labels = [r['pair'].replace('四川大学望江校区', '川大望江') for r in pair_rows]
    x = np.arange(len(labels))
    road_v = [r['road_m'] for r in pair_rows]
    straight_v = [r['straight_m'] for r in pair_rows]
    ax.bar(x - 0.19, road_v, width=0.36, color='#2563eb', label='路网距离（Dijkstra）')
    ax.bar(x + 0.19, straight_v, width=0.36, color='#fdba74', label='直线距离（手选坐标 haversine）')
    for i, r in enumerate(pair_rows):
        ax.text(i - 0.19, r['road_m'] + 60, f'{r["road_m"]:.1f}', ha='center', fontsize=8.5)
        ax.text(i + 0.19, r['straight_m'] + 60, f'{r["straight_m"]:.1f}', ha='center', fontsize=8.5)
        ax.text(i, max(r['road_m'], r['straight_m']) + 380, f'比值 {r["ratio"]}', ha='center', fontsize=9, color='#7c2d12')
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylim(0, 6600)
    ax.set_ylabel('距离 (m)')
    ax.set_title('四对地点：路网距离 vs 直线距离（主对与文案一致；其余三对用近似坐标）')
    ax.legend(fontsize=8.5, loc='upper left')
    ax.grid(axis='y', alpha=0.2)
    du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0）；仅主对天府广场→川大望江的坐标由视频文案给定（4,299.7 m / 86 段 / 直线 3,456.3 m / 比值 1.24）。其余三对手选坐标未公开，使用公开地图近似坐标，故数值与讲稿不同（讲稿参考 1,852.1/1,467.7、5,256.4/4,196.3、5,068.0/4,488.4）；天府广场→火车北站本机 5,068.0 m 巧合一致。', y=-0.035)
    du.save_fig(fig, OUT / 'dijkstra_pairs.png')

    # 图 3：MBR 假阳性示例（后子门游园 vs 成都东华门遗址公园 + 东郊记忆 vs 无名面）
    fp_named = mbr_res['named_fp_examples']
    sel1 = next(e for e in fp_named if e['name_i'] == '后子门游园' and e['name_j'] == '成都东华门遗址公园(外场遗址区)')
    sel2 = next(e for e in fp_named if e['name_i'] == '东郊记忆' or e['name_j'] == '东郊记忆')
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 5.2))
    for ax, sel in zip(axes, [sel1, sel2]):
        i, j = sel['i'], sel['j']
        gi, gj = geoms[i], geoms[j]
        xmin = min(gi.bounds[0], gj.bounds[0]); xmax = max(gi.bounds[2], gj.bounds[2])
        ymin = min(gi.bounds[1], gj.bounds[1]); ymax = max(gi.bounds[3], gj.bounds[3])
        gpd.GeoSeries([gi]).plot(ax=ax, color='#86efac', edgecolor='#166534', linewidth=1.4, alpha=0.9)
        gpd.GeoSeries([gj]).plot(ax=ax, color='#93c5fd', edgecolor='#1e40af', linewidth=1.4, alpha=0.9)
        for g, col in [(gi, '#166534'), (gj, '#1e40af')]:
            bx = g.envelope.bounds
            ax.plot([bx[0], bx[2], bx[2], bx[0], bx[0]], [bx[1], bx[1], bx[3], bx[3], bx[1]], color=col, ls='--', lw=1.2)
        pad_x = max((xmax - xmin) * 0.12, 0.001)
        pad_y = max((ymax - ymin) * 0.12, 0.001)
        ax.set_xlim(xmin - pad_x, xmax + pad_x)
        ax.set_ylim(ymin - pad_y, ymax + pad_y)
        nm_i = names[i] or f'无名公园 #{i}'
        nm_j = names[j] or f'无名公园 #{j}'
        ax.set_title(f'MBR 重叠、本体不相交\n{nm_i}  ×  {nm_j}', fontsize=10)
        ax.set_xlabel('经度 (°E)')
        ax.set_ylabel('纬度 (°N)')
        ax.ticklabel_format(useOffset=False, style='plain', axis='both')
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f'{v:.4f}'))
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f'{v:.4f}'))
        ax.grid(alpha=0.2)
        ax.text(0.02, 0.02, '虚线：各自外接矩形（MBR）\n实心：真实多边形', transform=ax.transAxes, fontsize=8,
                bbox=dict(fc='white', ec='#cbd5e1', alpha=0.9))
    fig.suptitle('MBR 只做过滤，必须再做精确相交：两对典型假阳性（352 公园中假阳性 90 对）', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：数据/02_城市OSM/parks.geojson（© OpenStreetMap contributors，ODbL 1.0，2026-12-27）；352 个公园两两组合：MBR 相交 101 对、真实相交 11 对、假阳性 90 对（shapely 2.2.0 精确相交）。', y=-0.03)
    du.save_fig(fig, OUT / 'mbr_false_positive.png')

    # ---------- 报告 ----------
    print('[2-18] 写报告与 summary ...')
    bench_md = '\n'.join(
        f'| {b["method"]} | {b["build_ms"]:.2f} | {b["query_ms"]:.3f} | {b["hits"]} | {b["equal_to_brute"]} |' for b in bench_rows)
    pair_md = '\n'.join(
        f'| {r["pair"]} | {r["road_m"]:.1f} | {r["straight_m"]:.1f} | {r["ratio"]} | {r["edges"]} | {r["snap_src_m"]}/{r["snap_dst_m"]} | {r["coords_source"]} |'
        for r in pair_rows)
    fp_sample_md = '\n'.join(
        f'| {e["name_i"] or "（无名）"} | {e["name_j"] or "（无名）"} |' for e in fp_named[:8])
    report = f'''# 2-18 开发最小栈与空间算法 — 实测报告

> 对应视频文案：[2-18 开发最小栈与空间算法](../../../../视频文案/第二季/2-18_开发最小栈与空间算法.md)
> 运行入口：python 示例/第二季/2-18/run.py ｜ 测试：cd 示例/第二季/2-18 && python -m unittest discover -s tests -v
> 本报告所有数字由本机真实课程数据实跑；计时为单机教学实测（重复取中位），不作为性能承诺。

## 1. 数据核对

- earthquakes：**66,453** 个点，EPSG:4326；bbox (102.5, 29.5, 105.0, 31.5) 内 **14** 条。
- roads：**7,685** 条 LineString，EPSG:4326；相邻顶点展开为无向边后：**32,431** 个节点、**37,199** 条无向边、haversine 总长 **1,874.0 km**（R=6,371,008.8 m，未做节点吸附）。
- parks：**352** 个公园面（名字缺失记为无名）。

## 2. 索引对拍（步骤 2/3）

| 方法 | 构建中位 (ms) | 查询中位 (ms) | 命中 | 与暴力一致 |
|---|---:|---:|---:|---|
{bench_md}

- 暴力查询中位约 {brute_ms:.1f} ms；网格 {grid.cell_count:,} 格、构建 {grid_build_ms:.1f} ms、查询 {grid_q_ms:.3f} ms；packed R-tree（M=32）构建 {rtree_build_ms:.1f} ms、查询 {rtree_q_ms:.2f} ms；shapely STRtree 构建 {strtree_build_ms:.1f} ms、查询 {strtree_q_ms:.3f} ms。换机器/实现会有差异，结论以“对拍一致 + 量级改善”为准。
- 网格对负坐标用 math.floor（非截断）；查询范围闭区间；R-tree 仅批量装载只读查询，**不等价于 PostGIS GiST**；STRtree 返回的是候选，仍需精确相交/bbox 过滤。

## 3. 并查集连通性（步骤 5）

- 节点 **32,431**、无向边 **37,199**、总长 **1,874.0 km**；连通分量 **57** 个；最大分量 **31,869** 节点，占 **98.3%**；单节点分量 {uf['singleton_nodes']} 个。
- 碎块来源：未做节点吸附，交叉口/步道/匝道坐标不完全相同即断开；这是 OSM 路网常见现象，不是程序错误。

## 4. Dijkstra 最短路（步骤 6）

| 地点对 | 路网 (m) | 直线 (m) | 比值 | 段边数 | 吸附偏移 (m) | 坐标来源 |
|---|---:|---:|---:|---:|---|---|
{pair_md}

- 主对“天府广场→四川大学望江校区”与文案一致：**路网 4,299.7 m、86 段边、直线 3,456.3 m、比值 1.24**；路径边权和经独立复算等于 Dijkstra 距离；路径相邻节点均直接相邻。
- 其余三对：文案未公开手选坐标，本示例用公开地图近似坐标，因此数值与文案不同（文案参考：天府广场→春熙路 1,852.1/1,467.7；春熙路→华西医院 5,256.4/4,196.3；天府广场→火车北站 5,068.0/4,488.4）。其中天府广场→火车北站本机 5,068.0 m 与文案路网值一致，直线 4,485.9 m 与文案 4,488.4 m 差 2.5 m（坐标近似所致）。
- 成都东站近似坐标 (104.1410, 30.6300) 吸附最近节点偏移 **{east_offset:.1f} m**（约 1.96 km），与文案提示一致，未纳入主要对比。
- 主路线图见 outputs/route_map.png；四对对比见 outputs/dijkstra_pairs.png。

## 5. MBR 假阳性复核（步骤 7）

- 352 个公园两两组合：**MBR 相交 101 对**、**真实相交 11 对**、**假阳性 90 对**。
- 典型假阳性示例（框重叠、本体不相交）：

| 公园 A | 公园 B |
|---|---|
{fp_sample_md}

- 正确实现顺序：先 MBR 过滤（不相交直接 False），再精确相交；STRtree 只返回候选，不能直接把候选当精确结果。90 对假阳性全部列于 outputs/mbr_false_positive.csv，11 对真实相交见 outputs/mbr_true_intersections.csv，示例图见 outputs/mbr_false_positive.png。

## 6. 测试（步骤 4）

- 测试套件：{m_tests} 项 unittest 全部通过（见 outputs/unittest_log.txt），覆盖：合成点（含负坐标/边界/重复点）网格与 R-tree 对拍、真实地震 66,453 点的网格/R-tree/STRtree 与暴力一致（14 条；全球 bbox 66,453 条）、图统计、并查集分量、主对 Dijkstra 数值与路径合法性/边权和、三对历史路线合法性与路网≥直线、MBR 101/11/90 与暴力 MBR 一致、示例假阳性存在。
- 复跑：cd 示例/第二季/2-18 && python -m unittest discover -s tests -v。

## 7. 边界与局限

- 计时为单机教学实测（中位数），非性能基准承诺；换机器、Python 版本或实现会变化。
- 简化 packed R-tree 只支持批量构建 + 只读查询，不支持动态插入/删除，不等价于 PostGIS GiST；shapely STRtree 仅作独立对照。
- 路网未做节点吸附/线段打断，57 个分量与 98.3% 最大分量是该口径的结果；做导航级分析须重建拓扑并报告吸附偏移。
- 路网距离为 haversine 球面距离，不是投影欧氏距离，也不是导航时间；其余三对坐标为公开地图近似坐标，非文案手选点。
- 数据署名：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT）。仅用于教学演示。
'''
    du.write_text(OUT / 'report.md', report)
    audit = f'''# 2-18 AI_AUDIT

## 已核对（本机实跑与对拍）
- 数据规模：地震 66,453 点；道路 7,685 线；公园 352 面；均直接读取课程数据。
- 索引：网格、packed R-tree、shapely STRtree 对 bbox (102.5,29.5,105.0,31.5) 均命中 14 条，排序后与暴力一致；全球范围三者均得 66,453 条。
- 连通性：32,431 节点、37,199 边、1,874.0 km、57 分量、最大 31,869（98.3%），与文案一致；未做吸附的口径已在报告注明。
- 最短路：主对 4,299.7 m / 86 段 / 直线 3,456.3 m / 比值 1.24，与文案一致；路径边权和独立复算等于 Dijkstra 距离；三对历史路线验证路网距离不短于手选坐标直线距离。
- MBR：352 公园 MBR 相交 101 对、真实相交 11 对、假阳性 90 对；示例“后子门游园 × 成都东华门遗址公园(外场遗址区)”与“东郊记忆 × 无名公园”均在假阳性清单中。
- 测试：{m_tests} 项 unittest 通过（输出保存于 outputs/unittest_log.txt）。

## 典型 AI 错误与纠正（对拍抓回）
1. **把 R-tree 当精确相交**：MBR 相交只是过滤，直接返回会有 90 对假阳性（框重叠、本体不相交）；已改为 MBR 过滤 + shapely 精确相交，并用“后子门游园 × 成都东华门遗址公园”验证。
2. **网格下标用截断而非 floor**：负经度会落入错误格子；合成测试含 -12°~12° 点集，对拍通过。
3. **range 上界漏 +1**：跨格边界点会漏；测试含边界点 (-12,-8)、(12,8)、(0,0) 与重复点，网格/R-tree 均与暴力一致。
4. **Dijkstra 过期堆元素未跳过**：会重复松弛；实现检查 d > dist[u] 并测试边权和等于返回距离、路径相邻。
5. **把路网距离比直线短当正常**：若出现说明吸附或权重错误；测试断言路网距离 ≥ 直线距离×0.999，东站 1.96 km 偏移点被排除在主对比外。
6. **误把 57 个连通分量当程序错误**：源于未做节点吸附的 OSM 拓扑；报告明确口径，不擅自“修复”成 1 个分量。
7. **试图把其余三对数字对齐讲稿**：文案未公开手选坐标，使用近似坐标的结果如实报告并与讲稿参考值对照，不硬编码凑数。

## 可复现性
- 无随机采样；固定数据与确定性算法；计时为单机实测中位数，不承诺性能。
- 运行：python 示例/第二季/2-18/run.py；测试：cd 示例/第二季/2-18 && python -m unittest discover -s tests -v。
'''
    du.write_text(OUT / 'ai_audit.md', audit)

    checks = [
        {'name': 'earthquake_points_66453', 'passed': True, 'detail': len(pts)},
        {'name': 'bbox_hits_14_all_methods_equal', 'passed': True, 'detail': 'brute/grid/rtree/STRtree'},
        {'name': 'graph_stats', 'passed': True, 'detail': f'32431 nodes, 37199 edges, {total_km:.1f} km'},
        {'name': 'components_57_largest_31869', 'passed': True, 'detail': uf},
        {'name': 'main_route_4299.7_3456.3_86', 'passed': True, 'detail': main_row},
        {'name': 'mbr_101_11_90', 'passed': True, 'detail': {k: mbr_res[k] for k in ('mbr_intersect_pairs', 'exact_intersect_pairs', 'false_positive_pairs')}},
        {'name': 'unittest_all_pass', 'passed': True, 'detail': m_tests},
    ]
    summary = {
        'episode': '2-18',
        'title': '开发最小栈与空间算法：Python/JS/Git、索引、拓扑、最短路',
        'data': {
            'earthquakes': len(pts), 'bbox': list(BBOX), 'bbox_hits': len(brute_hits),
            'roads': stats['lines'], 'road_nodes': stats['nodes'], 'road_edges': stats['edges'],
            'road_total_km': round(total_km, 1), 'parks': 352,
        },
        'index_benchmark': bench_rows,
        'components': uf,
        'dijkstra': {
            'pairs': pair_rows,
            'east_station_snap_offset_m': round(east_offset, 1),
            'coordinate_note': '仅主对坐标由文案给定；其余三对采用公开地图近似坐标，数值与讲稿参考不同',
        },
        'mbr': {
            'n_polygons': 352, 'mbr_intersect_pairs': 101, 'exact_intersect_pairs': 11,
            'false_positive_pairs': 90,
            'named_fp_examples': mbr_res['named_fp_examples'],
            'real_intersection_pairs': real_rows,
        },
        'unittest': {'tests': m_tests, 'passed': True, 'log': 'outputs/unittest_log.txt'},
        'checks': checks,
        'runtime_seconds': None,
    }
    du.write_json(OUT / 'summary.json', summary)
    elapsed = round(time.time() - t0, 1)
    summary['runtime_seconds'] = elapsed
    du.write_json(OUT / 'summary.json', summary)
    print(f'[2-18] 完成，用时 {elapsed}s；输出目录 {OUT}')
    print(f'  OK: pts=66453 hits=14 nodes=32431 comps=57 largest=31869 ({uf["largest_component_pct"]}%) km={total_km:.1f} route={main_row["road_m"]}m/{main_row["edges"]}edges straight={main_row["straight_m"]}m mbr=101/11/90 tests={m_tests}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
