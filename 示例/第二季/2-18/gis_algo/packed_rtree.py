# -*- coding: utf-8 -*-
"""简化 packed R-tree（批量装载、只读查询）。

说明：按 MBR 中心排序分批打包（STR 风格），叶子容量 M=32；仅支持对点集批量构建后的
只读 bbox 查询，不支持逐条插入/删除，也不等价于 PostGIS GiST 的性能与功能。
"""
from __future__ import annotations

from typing import Iterable, Sequence

Point = tuple[float, float]
BBox = tuple[float, float, float, float]


class Node:
    __slots__ = ('mbr', 'kids', 'leaf')

    def __init__(self, leaf: bool):
        self.mbr = [float('inf'), float('inf'), float('-inf'), float('-inf')]
        self.kids: list = []
        self.leaf = leaf


def mbr_of(items: Sequence) -> list[float]:
    m = [float('inf'), float('inf'), float('-inf'), float('-inf')]
    for it in items:
        b = it.mbr if isinstance(it, Node) else [it[0], it[1], it[0], it[1]]
        m[0] = min(m[0], b[0])
        m[1] = min(m[1], b[1])
        m[2] = max(m[2], b[2])
        m[3] = max(m[3], b[3])
    return m


def leaf_centroid_key(node: Node) -> tuple[float, float]:
    return ((node.mbr[0] + node.mbr[2]) / 2.0, (node.mbr[1] + node.mbr[3]) / 2.0)


def _pack(nodes: list[Node], cap: int) -> list[Node]:
    """按 MBR 中心 x（再 y）排序后顺序分批；对叶子/内部节点统一处理。"""
    nodes = sorted(nodes, key=leaf_centroid_key)
    out = []
    for i in range(0, len(nodes), cap):
        nd = Node(False)
        nd.kids = nodes[i:i + cap]
        nd.mbr = mbr_of(nd.kids)
        out.append(nd)
    return out


def build_rtree(points: Iterable[Point], leaf_size: int = 32) -> Node | None:
    pts = list(points)
    if not pts:
        return None
    leaves = []
    for i in range(0, len(pts), leaf_size):
        nd = Node(True)
        nd.kids = pts[i:i + leaf_size]
        nd.mbr = mbr_of(nd.kids)
        leaves.append(nd)
    if len(leaves) == 1:
        return leaves[0]
    nodes = leaves
    # 自底向上按 STR 风格：叶子先按 x 中心排序；上层交替按中心排序
    while len(nodes) > 1:
        nodes = _pack(nodes, leaf_size)
    return nodes[0]


def query_rtree(node: Node | None, bbox: BBox, out: list[Point] | None = None) -> list[Point]:
    if out is None:
        out = []
    if node is None:
        return out
    xmin, ymin, xmax, ymax = bbox
    m = node.mbr
    if m[2] < xmin or m[0] > xmax or m[3] < ymin or m[1] > ymax:
        return out
    if node.leaf:
        for p in node.kids:
            if xmin <= p[0] <= xmax and ymin <= p[1] <= ymax:
                out.append(p)
    else:
        for k in node.kids:
            query_rtree(k, bbox, out)
    return out


class PackedRTree:
    """便捷封装：build() + query() + 统计树高/节点数。"""

    def __init__(self, points: Iterable[Point], leaf_size: int = 32):
        self.leaf_size = leaf_size
        self.root = build_rtree(points, leaf_size=leaf_size)
        self.node_count = 0
        self.leaf_count = 0
        self.height = 0
        self._walk(self.root, 1)

    def _walk(self, node: Node | None, depth: int) -> None:
        if node is None:
            return
        self.node_count += 1
        self.height = max(self.height, depth)
        if node.leaf:
            self.leaf_count += 1
        else:
            for k in node.kids:
                self._walk(k, depth + 1)

    def query(self, bbox: BBox) -> list[Point]:
        return query_rtree(self.root, bbox)
