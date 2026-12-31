# -*- coding: utf-8 -*-
"""2-18 空间算法对拍测试（标准库 unittest；直接读课程真实数据）。

运行（在示例/第二季/2-18 目录）：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import math
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EP = HERE.parent
REPO_ROOT = next(p for p in EP.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
if str(EP) not in sys.path:
    sys.path.insert(0, str(EP))

from gis_algo import (GridIndex, PackedRTree, brute_bbox, build_rtree, dijkstra, haversine_m,
                      load_earthquake_points, load_road_graph, nearest_node, query_rtree,
                      union_find_components, mbr_pairs_and_exact, brute_mbr_and_exact)
from gis_algo.graph import path_edge_weight_sum

QUAKE_GPKG = REPO_ROOT / '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'
OSM_GPKG = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
PARKS_GEOJSON = REPO_ROOT / '数据/02_城市OSM/parks.geojson'
BBOX = (102.5, 29.5, 105.0, 31.5)


class TestSyntheticIndexes(unittest.TestCase):
    """随机点 + 边界/负坐标：网格与 R-tree 均须与暴力结果完全一致。"""

    @classmethod
    def setUpClass(cls):
        rng = random.Random(20261230)
        # 含负坐标、边界点与重复点
        cls.pts = [(rng.uniform(-12.0, 12.0), rng.uniform(-8.0, 8.0)) for _ in range(1200)]
        cls.pts += [(-1.0, -1.0), (1.0, 1.0), (0.0, 0.0), (12.0, 8.0), (-12.0, -8.0), (-1.0, -1.0)]
        cls.grid = GridIndex(cls.pts, cell=1.0)
        cls.rtree = PackedRTree(cls.pts, leaf_size=16)

    def test_grid_matches_brute(self):
        boxes = [(-3.0, -2.0, 2.0, 3.0), (-12.0, -8.0, 12.0, 8.0), (0.0, 0.0, 0.0, 0.0),
                 (-5.2, -2.1, -4.9, -1.8), (11.0, 7.0, 13.0, 9.0)]
        for b in boxes:
            brute = brute_bbox(self.pts, b)
            got = self.grid.query(b)
            self.assertEqual(sorted(brute), sorted(got), f'bbox={b}')

    def test_rtree_matches_brute(self):
        boxes = [(-3.0, -2.0, 2.0, 3.0), (-12.0, -8.0, 12.0, 8.0), (0.0, 0.0, 0.0, 0.0),
                 (-5.2, -2.1, -4.9, -1.8), (11.0, 7.0, 13.0, 9.0)]
        for b in boxes:
            brute = brute_bbox(self.pts, b)
            got = self.rtree.query(b)
            self.assertEqual(sorted(brute), sorted(got), f'bbox={b}')

    def test_hollow_box_no_false_positive(self):
        # 只有四条边附近有点，内部为空；查询中心小框应命中 0
        pts = [(x, 0.0) for x in (-3.0, 3.0)] + [(0.0, y) for y in (-3.0, 3.0)]
        g = GridIndex(pts, cell=1.0)
        r = PackedRTree(pts, leaf_size=2)
        for idx in (g, r):
            self.assertEqual(sorted(idx.query((-1.0, -1.0, 1.0, 1.0))), [])


class TestRealEarthquakeIndexes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pts = load_earthquake_points(QUAKE_GPKG)
        cls.grid = GridIndex(cls.pts, cell=1.0)
        cls.rtree = PackedRTree(cls.pts, leaf_size=32)
        cls.brute = brute_bbox(cls.pts, BBOX)

    def test_dataset_size(self):
        self.assertEqual(len(self.pts), 66453)
        self.assertEqual(self.grid.cell_count, 5432)

    def test_bbox_hits_14_and_equal(self):
        self.assertEqual(len(self.brute), 14)
        self.assertEqual(sorted(self.grid.query(BBOX)), sorted(self.brute))
        self.assertEqual(sorted(self.rtree.query(BBOX)), sorted(self.brute))

    def test_wide_bbox_all_equal(self):
        b = (-180.0, -90.0, 180.0, 90.0)
        brute = brute_bbox(self.pts, b)
        self.assertEqual(len(brute), 66453)
        self.assertEqual(sorted(self.grid.query(b)), sorted(brute))
        self.assertEqual(sorted(self.rtree.query(b)), sorted(brute))


class TestRealRoadGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph, cls.total_m, cls.stats = load_road_graph(OSM_GPKG)
        cls.uf = union_find_components(cls.graph)

    def test_graph_stats(self):
        self.assertEqual(self.stats['lines'], 7685)
        self.assertEqual(self.stats['nodes'], 32431)
        self.assertEqual(self.stats['edges'], 37199)
        self.assertAlmostEqual(self.total_m / 1000.0, 1874.0, delta=0.1)

    def test_components(self):
        self.assertEqual(self.uf['components'], 57)
        self.assertEqual(self.uf['largest_component_nodes'], 31869)
        self.assertAlmostEqual(self.uf['largest_component_pct'], 98.3, delta=0.05)

    def test_main_route_matches_lecture(self):
        src = nearest_node(self.graph, 104.0657, 30.6570)
        dst = nearest_node(self.graph, 104.0836, 30.6300)
        d, path = dijkstra(self.graph, src, dst)
        self.assertAlmostEqual(d, 4299.7, delta=0.1)
        self.assertEqual(len(path) - 1, 86)
        # 路径相邻性 + 边权和等于返回距离
        self.assertAlmostEqual(path_edge_weight_sum(self.graph, path), d, places=6)
        straight = haversine_m((104.0657, 30.6570), (104.0836, 30.6300))
        self.assertAlmostEqual(straight, 3456.3, delta=0.1)
        self.assertAlmostEqual(d / straight, 1.24, delta=0.01)

    def test_route_legality_and_history(self):
        pairs = [((104.0657, 30.6570), (104.0803, 30.6553)),
                 ((104.0803, 30.6553), (104.0647, 30.6424)),
                 ((104.0657, 30.6570), (104.0718, 30.6970))]
        for a, b in pairs:
            s, e = nearest_node(self.graph, *a), nearest_node(self.graph, *b)
            d, path = dijkstra(self.graph, s, e)
            self.assertEqual(path[0], s)
            self.assertEqual(path[-1], e)
            self.assertAlmostEqual(path_edge_weight_sum(self.graph, path), d, places=6)
            # 路网距离不得短于手选坐标直线距离（否则吸附或权重有误）
            self.assertGreaterEqual(d, haversine_m(a, b) * 0.999)


class TestParkMBRFalsePositives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import geopandas as gpd
        pk = gpd.read_file(PARKS_GEOJSON)
        cls.geoms = list(pk.geometry)
        cls.names = [('' if v is None or (isinstance(v, float) and math.isnan(v)) else str(v)) for v in pk['name']]
        cls.res = mbr_pairs_and_exact(cls.geoms, cls.names)

    def test_counts(self):
        self.assertEqual(self.res['n_polygons'], 352)
        self.assertEqual(self.res['mbr_intersect_pairs'], 101)
        self.assertEqual(self.res['exact_intersect_pairs'], 11)
        self.assertEqual(self.res['false_positive_pairs'], 90)
        self.assertEqual(self.res['mbr_intersect_pairs'], self.res['exact_intersect_pairs'] + self.res['false_positive_pairs'])

    def test_brute_mbr_agrees(self):
        self.assertEqual(brute_mbr_and_exact(self.geoms), 101)

    def test_example_false_positive(self):
        pairs = {(e['name_i'], e['name_j']) for e in self.res['named_fp_examples']}
        self.assertIn(('后子门游园', '成都东华门遗址公园(外场遗址区)'), pairs)

    def test_false_positive_envelopes_overlap_but_geoms_disjoint(self):
        i, j = self.res['fp_pairs'][0]
        self.assertTrue(self.geoms[i].envelope.intersects(self.geoms[j].envelope))
        self.assertFalse(self.geoms[i].intersects(self.geoms[j]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
