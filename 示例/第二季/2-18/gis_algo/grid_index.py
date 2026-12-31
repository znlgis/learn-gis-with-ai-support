# -*- coding: utf-8 -*-
"""均匀网格空间索引（支持负坐标：使用 math.floor 而非截断）。"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Iterable

Point = tuple[float, float]
BBox = tuple[float, float, float, float]


def brute_bbox(points: Iterable[Point], bbox: BBox) -> list[Point]:
    """O(n) 暴力范围查询，闭区间 [xmin, xmax] × [ymin, ymax]。"""
    xmin, ymin, xmax, ymax = bbox
    return [p for p in points if xmin <= p[0] <= xmax and ymin <= p[1] <= ymax]


class GridIndex:
    """固定格距网格索引：适合均匀分布点集的批量装载 + 只读范围查询。"""

    def __init__(self, points: Iterable[Point], cell: float = 1.0):
        if cell <= 0:
            raise ValueError('cell 必须为正数')
        self.cell = float(cell)
        self.grid: dict[tuple[int, int], list[Point]] = defaultdict(list)
        self.n = 0
        for p in points:
            self.grid[(math.floor(p[0] / self.cell), math.floor(p[1] / self.cell))].append(p)
            self.n += 1

    @property
    def cell_count(self) -> int:
        return len(self.grid)

    def query(self, bbox: BBox) -> list[Point]:
        xmin, ymin, xmax, ymax = bbox
        out: list[Point] = []
        for gx in range(math.floor(xmin / self.cell), math.floor(xmax / self.cell) + 1):
            for gy in range(math.floor(ymin / self.cell), math.floor(ymax / self.cell) + 1):
                for p in self.grid.get((gx, gy), ()):
                    if xmin <= p[0] <= xmax and ymin <= p[1] <= ymax:
                        out.append(p)
        return out
