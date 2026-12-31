# -*- coding: utf-8 -*-
"""2-05 本机核对与等价基准校验（pytest）。"""
from __future__ import annotations

import json
from pathlib import Path

EP = Path(__file__).resolve().parents[1]
OUT = EP / "outputs"


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_data_facts():
    f = _load("data_facts.json")
    e = f["earthquakes"]
    assert (e["n"], e["mag_min"], e["mag_max"], e["m_ge_6"], e["m_ge_7"]) == (66453, 4.5, 8.3, 1237, 128)
    assert {int(k): v for k, v in e["year_counts"].items()} == {2015: 7121, 2016: 7423, 2017: 6356, 2018: 7484, 2019: 7188, 2020: 6493,
                                                               2021: 8936, 2022: 7765, 2023: 7546, 2024: 141}
    assert f["roads"]["n"] == 7685 and f["hospitals"]["n"] == 129
    d = f["distance_checks"]
    assert (d["within_300km_all"], d["within_300km_m_ge_6"], d["within_100km_all"]) == (172, 2, 7)
    assert d["max_mag_within_300km"] == 6.6


def test_local_benchmark_consistency():
    b = _load("benchmark.json")
    assert b["range_300km_m6"]["rows"] == 2 and b["knn_m6_top10"]["rows"] == 10
    assert b["hospital_1km_join"]["rows"] == 0
    assert b["range_300km_m6"]["indexed_ms"] < b["range_300km_m6"]["brute_ms"]
    assert b["knn_m6_top10"]["indexed_ms"] < b["knn_m6_top10"]["brute_ms"]
    assert b["hospital_1km_join"]["indexed_ms"] < b["hospital_1km_join"]["brute_ms"]
    w = _load("summary.json")["wrong_query_3deg"]
    assert w["earthquakes_in_3deg_circle"] == 181 and w["earthquakes_in_3deg_box"] == 187
    assert w["earthquakes_in_3deg_circle"] > w["correct_300km_haversine"]
    assert 280 <= w["half_width_lon_km"] <= 295 and 325 <= w["half_height_lat_km"] <= 340


def test_knn_and_join_outputs():
    import csv
    with open(OUT / "knn_top10.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10
    assert rows[0]["event_id"] == "us7000i59t" and rows[0]["mag"] == "6.6"
    assert abs(float(rows[0]["dist_km_haversine"]) - 202.25) < 0.1
    with open(OUT / "mv_eq_year.csv", encoding="utf-8-sig") as f:
        mv = list(csv.DictReader(f))
    assert len(mv) == 10 and mv[-1]["year"] == "2024" and mv[-1]["total"] == "141"
    with open(OUT / "hospital_join.csv", encoding="utf-8-sig") as f:
        hj = list(csv.DictReader(f))
    assert len(hj) == 129 and sum(int(r["eq_within_1km"]) for r in hj) == 0


def test_outputs_and_external_honesty():
    for name in ("summary.json", "report.md", "benchmark.csv", "explain_duckdb.txt", "postgis_plan_preview.md",
                 "queries_local.sql", "earthquake_map.png", "benchmark_chart.png", "wrong_unit_query.png"):
        p = OUT / name
        assert p.is_file() and p.stat().st_size > 0, name
    exp = (OUT / "explain_duckdb.txt").read_text(encoding="utf-8")
    assert "Sequential Scan" in exp
    report = (OUT / "report.md").read_text(encoding="utf-8")
    assert "未在本机实跑" in report and "待预演环境回填" in report
    s = _load("summary.json")
    assert s["duckdb_checks"]["explain_has_sequential_scan"] is True
    assert any("PostGIS" in x for x in s["unverified_external"]) or any("未在本机实跑" in x for x in s["unverified_external"])
