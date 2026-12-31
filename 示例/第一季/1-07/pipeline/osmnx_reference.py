# -*- coding: utf-8 -*-
"""步骤 6（环境前提）｜OSMnx 路网可达性参考脚本 —— 未在本机实跑。

本机未安装 osmnx（已实测：import osmnx 失败），且本脚本需要提前安装 osmnx 与
路网数据清洗；因此它仅作为目标环境的可审查参考，不在 run.py 中调用，也不把
任何未执行的数字写进 outputs/summary.json。

在装有 osmnx>=2.0 的环境预演（需联网或提前缓存路网）：
    pip install osmnx
    python 示例/第一季/1-07/pipeline/osmnx_reference.py

设计口径（与 1-07 直线缓冲对照，不改变本机实测结论）：
- 使用课程 roads_major.geojson（2081 条主干道，EPSG:4326）或 chengdu_osm.gpkg 的 roads（7685 条）；
- 先投影到 EPSG:32648 再建图（保持米制长度），处理连通分量、单行与限速缺失；
- 以医院代表点为起点，按 1000 m 路网距离求服务区，与直线缓冲并集面积、覆盖数对比；
- 如实注明：OSMnx 服务区依赖路网完整性/连通性与速度假设，结果只作对照，不替换本机实测的直线缓冲指标。
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)


def main() -> int:
    try:
        import geopandas as gpd
        import osmnx as ox
        from shapely.geometry import Point
    except ImportError as exc:
        print('[环境前提] 缺少依赖：', exc)
        print('本机未安装 osmnx，未实跑；本脚本仅作目标环境参考。')
        return 2

    out_dir = REPO_ROOT / '示例/第一季/1-07/outputs'
    roads_path = REPO_ROOT / '数据/02_城市OSM/roads_major.geojson'
    roads = gpd.read_file(roads_path).to_crs(32648)
    # 只保留有名称/等级的主要道路；更完整的做法是接入 OSM 全路网（含支路、步道）。
    G = ox.graph_from_gdfs(
        gpd.GeoDataFrame(geometry=roads.geometry, crs=roads.crs),
        gpd.GeoDataFrame(geometry=[], crs=roads.crs),
    )
    G = ox.add_edge_lengths(G)
    print(f'[参考] 图节点 {G.number_of_nodes()}，边 {G.number_of_edges()}')
    print('[参考] 服务区分析示例：以 hospitals 代表点为 origin，network_type=walk，trip_time=15 min 或 1000 m 截断。')
    print('[参考] 未在本机实跑，不产出数值结论；路网服务区详细实现见第二季 2-02。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
