# -*- coding: utf-8 -*-
"""MBR 相交假阳性复核：外接矩形只做过滤，必须再做精确相交。"""
from __future__ import annotations

from typing import Sequence


def mbr_pairs_and_exact(geoms: Sequence, names: Sequence[str] | None = None) -> dict:
    """对两两组合逐一判断：MBR 相交对数、精确相交对数、假阳性对（仅 MBR 相交而本体不相交）。

    使用 shapely 的精确 predicates；geoms 为 shapely Polygon/MultiPolygon 列表。
    """
    n = len(geoms)
    names = list(names) if names is not None else [''] * n
    mbr_pairs = []
    real_pairs = []
    for i in range(n):
        gi = geoms[i]
        ei = gi.envelope
        for j in range(i + 1, n):
            gj = geoms[j]
            if ei.intersects(gj.envelope):
                mbr_pairs.append((i, j))
                if gi.intersects(gj):
                    real_pairs.append((i, j))
    real_set = set(real_pairs)
    fp_pairs = [ij for ij in mbr_pairs if ij not in real_set]
    examples = []
    for i, j in fp_pairs:
        if names[i] or names[j]:
            examples.append({'i': i, 'j': j, 'name_i': names[i], 'name_j': names[j]})
    return {
        'n_polygons': n,
        'mbr_intersect_pairs': len(mbr_pairs),
        'exact_intersect_pairs': len(real_pairs),
        'false_positive_pairs': len(fp_pairs),
        'mbr_pairs': mbr_pairs,
        'real_pairs': real_pairs,
        'fp_pairs': fp_pairs,
        'named_fp_examples': examples,
    }


def brute_mbr_and_exact(geoms: Sequence) -> int:
    """与 STRtree 版本独立的最简双重循环，仅用于测试对拍（返回 MBR 相交对数）。"""
    n = len(geoms)
    cnt = 0
    for i in range(n):
        for j in range(i + 1, n):
            if geoms[i].envelope.intersects(geoms[j].envelope):
                cnt += 1
    return cnt
