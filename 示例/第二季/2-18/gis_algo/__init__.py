# -*- coding: utf-8 -*-
"""2-18 空间算法最小库：网格索引、packed R-tree、haversine、并查集、Dijkstra、MBR 精判。

全部核心结构用 Python 标准库实现；shapely 只用于 STRtree 与精确相交的独立对照。
"""
from .geo import haversine_m, load_earthquake_points, load_road_graph
from .grid_index import GridIndex, brute_bbox
from .packed_rtree import PackedRTree, build_rtree, query_rtree
from .graph import union_find_components, dijkstra, nearest_node
from .mbr import mbr_pairs_and_exact, brute_mbr_and_exact

__all__ = [
    'haversine_m', 'load_earthquake_points', 'load_road_graph',
    'GridIndex', 'brute_bbox', 'PackedRTree', 'build_rtree', 'query_rtree',
    'union_find_components', 'dijkstra', 'nearest_node', 'mbr_pairs_and_exact', 'brute_mbr_and_exact',
]
