# -*- coding: utf-8 -*-
"""路网连通分量（并查集）与 Dijkstra 最短路（二叉堆）。"""
from __future__ import annotations

import heapq
from collections import Counter
from typing import Iterable

from .geo import haversine_m, road_graph_nodes

Point = tuple[float, float]


def union_find_components(graph) -> dict:
    """按原始节点键（浮点坐标元组）合并，不做吸附；返回分量统计。"""
    nodes = list(graph.keys())
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for u in graph:
        for v, _ in graph[u]:
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
    counts = Counter(find(n) for n in nodes)
    ranked = counts.most_common()
    largest = ranked[0][1] if ranked else 0
    return {
        'nodes': len(nodes),
        'components': len(ranked),
        'largest_component_nodes': largest,
        'largest_component_pct': round(100.0 * largest / len(nodes), 1) if nodes else 0.0,
        'top_components': [{'nodes': int(c), 'share_pct': round(100.0 * c / len(nodes), 2)} for _, c in ranked[:5]],
        'singleton_nodes': int(sum(1 for _, c in ranked if c == 1)),
    }


def nearest_node(graph, lon: float, lat: float) -> Point:
    """按经纬度平方距离近似吸附最近路网节点；返回节点坐标。"""
    return min(graph.keys(), key=lambda p: (p[0] - lon) ** 2 + (p[1] - lat) ** 2)


def dijkstra(graph, src: Point, dst: Point) -> tuple[float, list[Point]]:
    """二叉堆 Dijkstra；权重为 haversine 边权（米）。返回 (距离米, 节点路径)。"""
    if src not in graph or dst not in graph:
        raise KeyError('起点或终点不在图中')
    dist = {src: 0.0}
    prev: dict[Point, Point] = {}
    pq: list[tuple[float, Point]] = [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == dst:
            break
        if d > dist.get(u, float('inf')):
            continue
        for v, w in graph[u]:
            nd = d + w
            if nd < dist.get(v, float('inf')):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    if dst not in dist:
        raise ValueError('终点不可达（可能位于不同连通分量）')
    path = [dst]
    while path[-1] != src:
        path.append(prev[path[-1]])
    path.reverse()
    return dist[dst], path


def path_edge_weight_sum(graph, path: list[Point]) -> float:
    """独立复算路径边权和，用于校验 Dijkstra 返回距离。"""
    total = 0.0
    for a, b in zip(path, path[1:]):
        ws = [w for v, w in graph[a] if v == b]
        if not ws:
            raise ValueError(f'路径相邻节点不相邻：{a} -> {b}')
        total += min(ws)
    return total


def path_straight_m(path: list[Point]) -> float:
    """手选首末坐标的直线（球面）距离。"""
    return haversine_m(path[0], path[-1])
