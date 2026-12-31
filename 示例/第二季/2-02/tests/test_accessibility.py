# -*- coding: utf-8 -*-
"""2-02 输出与关键数字校验（pytest）。

在运行 run.py 之后执行：python -m pytest 示例/第二季/2-02/tests -q
"""
from __future__ import annotations

import json
from pathlib import Path

EP = Path(__file__).resolve().parents[1]
OUT = EP / "outputs"


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_graph_and_layer_counts():
    g = _load("graph_stats.json")
    assert (g["nodes"], g["edges"], g["components"]) == (30274, 35226, 53)
    assert g["largest_component_nodes"] == 29836
    assert g["rest_components_nodes"] == 438 and g["second_largest_nodes"] == 128
    la = _load("layer_audit.json")
    assert la["layer_counts"]["roads"] == 7685
    assert la["layer_counts"]["hospitals"] == 129
    assert la["layer_counts"]["parks"] == 352
    assert la["layer_counts"]["pois"] == 6942
    assert la["layer_counts"]["water"] == 160
    assert la["layer_counts"]["universities"] == 37
    assert la["oneway"] == {"yes": 2098, "no": 83, "null": 5504}
    assert la["lanes_non_null"] == 768
    assert la["parks_named"] == 135


def test_snap_distances():
    s = _load("summary.json")["snap"]
    h, p = s["hospitals"], s["named_parks"]
    assert (h["median_m"], h["p90_m"], h["max_m"]) == (89.4, 2582.8, 5105.9)
    assert (h["le_500m"], h["le_1500m"]) == (89, 103)
    assert p["median_m"] == 85.2
    assert (p["le_500m"], p["le_1500m"]) == (109, 132)


def test_straight_and_network_comparison():
    s = _load("summary.json")
    st = s["straight_line_1km"]
    assert st["hospital_centroid_buffer_vs_named_park_centroid"] == 101
    assert st["vs_named_park_polygon"] == 111
    assert st["vs_all_352_park_polygon"] == 270
    assert st["hospital_polygon_buffer_vs_all_352_park_polygon"] == 284
    nt = s["network_1km"]
    assert nt["named_parks_node_only"] == 70
    assert nt["named_parks_door_to_door"] == 36
    assert nt["named_parks_door_to_door_1200m"] == 48
    q = s["qingyang"]
    assert q["buffer_1km_road_segments"] == 349
    assert abs(q["buffer_1km_road_length_km"] - 52.8) < 0.05


def test_outputs_and_report_exist():
    for name in ("summary.json", "accessibility_map.png", "snap_distance_hist.png", "qingyang_service_area.png",
                 "accessibility_compare.csv", "hospital_snap_distances.csv", "park_snap_distances.csv",
                 "park_accessibility.csv", "report.md"):
        p = OUT / name
        assert p.is_file() and p.stat().st_size > 0, name
    report = (OUT / "report.md").read_text(encoding="utf-8")
    assert "EPSG:32648" in report and "2026-12-27" in report
    assert "质心不等于" in report or "质心不等于医院入口" in report
    assert "无向图" in report and "1 km" in report
