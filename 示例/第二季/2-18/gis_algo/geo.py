# -*- coding: utf-8 -*-
"""数据读取与球面距离（haversine，地球半径 6,371,008.8 m）。"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable

from osgeo import ogr

ogr.UseExceptions()

R_EARTH_M = 6371008.8


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """a/b 为 (lon, lat) 度；返回球面大圆距离（米）。"""
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dp = p2 - p1
    dl = math.radians(b[0] - a[0])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH_M * math.asin(math.sqrt(h))


def load_earthquake_points(gpkg: str | Path, layer: str = 'earthquakes') -> list[tuple[float, float]]:
    ds = ogr.Open(str(gpkg))
    if ds is None:
        raise FileNotFoundError(f'无法打开 {gpkg}')
    lyr = ds.GetLayerByName(layer)
    if lyr is None:
        raise ValueError(f'图层不存在：{layer}')
    return [(float(f.GetField('lon')), float(f.GetField('lat'))) for f in lyr]


def load_road_graph(gpkg: str | Path, layer: str = 'roads'):
    """把每条 LineString 相邻顶点连成无向边，节点键为 (lon, lat) 浮点坐标。

    返回 (graph, total_m, stats)，其中 graph[a] = [(b, weight_m), ...]。
    不自动吸附拓扑（保留 57 个分量原貌，与课程口径一致）。
    """
    ds = ogr.Open(str(gpkg))
    if ds is None:
        raise FileNotFoundError(f'无法打开 {gpkg}')
    lyr = ds.GetLayerByName(layer)
    if lyr is None:
        raise ValueError(f'图层不存在：{layer}')
    graph: dict[tuple[float, float], list[tuple[tuple[float, float], float]]] = {}
    total = 0.0
    edges = 0
    lines = 0
    for feat in lyr:
        geo = feat.GetGeometryRef()
        if geo is None:
            continue
        lines += 1
        pts = [(float(geo.GetX(j)), float(geo.GetY(j))) for j in range(geo.GetPointCount())]
        for a, b in zip(pts, pts[1:]):
            w = haversine_m(a, b)
            graph.setdefault(a, []).append((b, w))
            graph.setdefault(b, []).append((a, w))
            total += w
            edges += 1
    stats = {'lines': lines, 'nodes': len(graph), 'edges': edges, 'total_m': total}
    return graph, total, stats


def road_graph_nodes(graph) -> list[tuple[float, float]]:
    return list(graph.keys())
