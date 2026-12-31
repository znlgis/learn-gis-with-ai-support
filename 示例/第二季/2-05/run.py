# -*- coding: utf-8 -*-
"""2-05 一键复现：PostGIS 性能调优的本地等价实验 + 目标 SQL/预演配置。

环境事实：本机无 Docker、无 PostgreSQL/PostGIS 服务端，PostGIS 步骤无法在本机实跑；
本脚本做三件事：
1) Python/DuckDB 对课程数据的独立核对（66,453 条地震、7,685 条道路等数据事实）；
2) 用 Python + scipy cKDTree（3D 单位球 + haversine 精过滤）与暴力扫描对比，
   做“范围查询 / 空间连接 / KNN”的优化前后实测，对应 PostGIS 的 Seq Scan vs GiST 索引；
3) 用 DuckDB Spatial 2.0.1 复算 SQL（EXPLAIN ANALYZE 显示 Sequential Scan）并建/查询物化视图等价表。
PostGIS 的真实执行计划与耗时必须在预演环境跑 sql/ 与 ops/ 后回填，本脚本不伪造。
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import duckdb
import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (EP_DIR, *EP_DIR.parents) if (p / "数据").is_dir() and (p / "视频文案").is_dir())
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
import demo_utils as du  # noqa: E402

OUT = EP_DIR / "outputs"
EQ_PATH = REPO_ROOT / "数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg"
OSM_PATH = REPO_ROOT / "数据/02_城市OSM/chengdu_osm.gpkg"
R_EARTH = 6371008.8
REF_LAT, REF_LON = 30.67, 104.0
SEED = 42


def haversine(lat1, lon1, lat2, lon2):
    """向量化 haversine（米），R=6,371,008.8 m（IUGG 平均半径）。"""
    p1 = np.radians(lat1); p2 = np.radians(lat2)
    dphi = p2 - p1; dl = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return 2.0 * R_EARTH * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def to_xyz(lat_deg, lon_deg):
    la = np.radians(lat_deg); lo = np.radians(lon_deg)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def chord_threshold(dist_m: float) -> float:
    """单位球上弧长 dist_m 对应的弦长阈值。"""
    return 2.0 * math.sin(dist_m / (2.0 * R_EARTH))


def brute_range(lat, lon, mag, center_lat, center_lon, radius_m, m_min=None):
    d = haversine(center_lat, center_lon, lat, lon)
    m = d <= radius_m
    if m_min is not None:
        m &= mag >= m_min
    return np.where(m)[0]


def indexed_range(tree, lat, lon, mag, center_lat, center_lon, radius_m, m_min=None):
    q = to_xyz(np.array([center_lat]), np.array([center_lon]))[0]
    idx = np.asarray(tree.query_ball_point(q, chord_threshold(radius_m) * 1.000001), dtype=int)
    if idx.size == 0:
        return idx
    d = haversine(center_lat, center_lon, lat[idx], lon[idx])
    m = d <= radius_m
    if m_min is not None:
        m &= mag[idx] >= m_min
    return np.sort(idx[m])


def brute_knn(lat, lon, mag, center_lat, center_lon, m_min, k):
    d = haversine(center_lat, center_lon, lat, lon)
    cand = np.where(mag >= m_min)[0]
    order = cand[np.argsort(d[cand], kind="stable")][:k]
    return order, d[order]


def indexed_knn(tree, lat, lon, mag, center_lat, center_lon, m_min, k):
    """在 3D 单位球 KDTree 上按距离递增批量取候选，再用 haversine 精排；结果与暴力一致。"""
    q = to_xyz(np.array([center_lat]), np.array([center_lon]))[0]
    need = k
    got = np.empty(0, dtype=int)
    while True:
        kk = min(len(lat), max(need * 20, 200))
        _, idx = tree.query(q, k=kk)
        idx = np.atleast_1d(idx)
        sel = idx[mag[idx] >= m_min]
        if sel.size >= k or kk >= len(lat):
            d = haversine(center_lat, center_lon, lat[sel], lon[sel])
            order = np.argsort(d, kind="stable")[:k]
            return sel[order], d[order]
        need *= 2


def median_time(fn, repeats: int) -> tuple[float, object]:
    times = []
    out = None
    for _ in range(repeats):
        t = time.perf_counter()
        out = fn()
        times.append(time.perf_counter() - t)
    return float(np.median(times)), out


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    print("== 步骤 7（先做）：Python/DuckDB 独立核对数据事实 ==")
    eq = gpd.read_file(EQ_PATH, layer="earthquakes")
    roads = gpd.read_file(OSM_PATH, layer="roads")
    hosp = gpd.read_file(OSM_PATH, layer="hospitals")
    du.check(len(eq) == 66453, f"earthquakes 66,453 条（实测 {len(eq)}）")
    du.check(str(eq.crs) == "EPSG:4326", "earthquakes CRS = EPSG:4326")
    du.check(len(roads) == 7685, f"roads 7,685 条（实测 {len(roads)}）")
    du.check(len(hosp) == 129, f"hospitals 129 个（实测 {len(hosp)}）")
    lat = eq["lat"].to_numpy(dtype="float64"); lon = eq["lon"].to_numpy(dtype="float64")
    mag = eq["mag"].to_numpy(dtype="float64")
    year = eq["year"].to_numpy(dtype="int64")
    depth = eq["depth_km"].to_numpy(dtype="float64")
    m_min, m_max = float(mag.min()), float(mag.max())
    n_m6, n_m7 = int((mag >= 6).sum()), int((mag >= 7).sum())
    du.check(abs(m_min - 4.5) < 1e-9 and abs(m_max - 8.3) < 1e-9, f"mag 4.5–8.3（实测 {m_min}–{m_max}）")
    du.check(n_m6 == 1237 and n_m7 == 128, f"M≥6 {n_m6}、M≥7 {n_m7}")
    yc = eq.groupby("year").size().to_dict()
    exp_yc = {2015: 7121, 2016: 7423, 2017: 6356, 2018: 7484, 2019: 7188, 2020: 6493, 2021: 8936, 2022: 7765, 2023: 7546, 2024: 141}
    du.check({int(k): int(v) for k, v in yc.items()} == exp_yc, "2015–2024 逐年计数与文案一致")
    du.write_csv(OUT / "year_counts.csv", [{"year": int(k), "count": int(v), "m6": int((eq["year"].eq(k) & (eq["mag"] >= 6)).sum()),
                                            "m7": int((eq["year"].eq(k) & (eq["mag"] >= 7)).sum())} for k, v in sorted(yc.items())])
    d300_all = haversine(REF_LAT, REF_LON, lat, lon)
    n300 = int((d300_all <= 300000).sum())
    n300_m6 = int(((d300_all <= 300000) & (mag >= 6)).sum())
    n100 = int((d300_all <= 100000).sum())
    max_in_300 = float(mag[d300_all <= 300000].max())
    du.check(n300 == 172 and n300_m6 == 2 and n100 == 7 and abs(max_in_300 - 6.6) < 1e-9,
             f"距成都中心 300 km 内全部 {n300} 条、M≥6 {n300_m6} 条、最大 M{max_in_300}；100 km 内 {n100} 条")
    facts = {
        "earthquakes": {"n": 66453, "crs": "EPSG:4326", "mag_min": 4.5, "mag_max": 8.3, "mag_mean": round(float(mag.mean()), 3),
                        "m_ge_6": n_m6, "m_ge_7": n_m7, "depth_min_km": round(float(depth.min()), 2), "depth_max_km": round(float(depth.max()), 2),
                        "depth_mean_km": round(float(depth.mean()), 2), "depth_median_km": round(float(np.median(depth)), 2),
                        "year_counts": {int(k): int(v) for k, v in sorted(yc.items())}},
        "roads": {"n": 7685, "crs": "EPSG:4326"}, "hospitals": {"n": 129, "crs": "EPSG:4326"},
        "distance_checks": {"ref": [104.0, 30.67], "method": "haversine R=6,371,008.8 m",
                            "within_300km_all": n300, "within_300km_m_ge_6": n300_m6, "within_100km_all": n100,
                            "max_mag_within_300km": max_in_300},
        "data_notes": ["2024 年仅 141 条，为镜像抓取时点截断，不代表完整年份，年度比较须剔除或说明",
                       "USGS 全球地震目录不等于成都本地地震风险"],
    }
    near = eq.loc[d300_all <= 300000, ["event_id", "time_utc", "year", "lat", "lon", "depth_km", "mag", "place"]].copy()
    near["dist_km"] = np.round(d300_all[d300_all <= 300000] / 1000.0, 2)
    near.sort_values("dist_km").to_csv(OUT / "nearby_300km.csv", index=False, encoding="utf-8-sig")
    print(f"  n=66453, M>=6 {n_m6}, M>=7 {n_m7}; 300km: {n300} (M>=6 {n300_m6}), 100km: {n100}, max M{max_in_300}")

    print("== 本机等价基准：暴力扫描 vs 空间索引 ==")
    tree = cKDTree(to_xyz(lat, lon))
    # --- 范围查询 ---
    radius = 300000.0
    rng_brute_idx = brute_range(lat, lon, mag, REF_LAT, REF_LON, radius, m_min=6)
    rng_idx_idx = indexed_range(tree, lat, lon, mag, REF_LAT, REF_LON, radius, m_min=6)
    du.check(len(rng_brute_idx) == 2 and set(rng_brute_idx.tolist()) == set(rng_idx_idx.tolist()), "范围查询（300 km、M≥6）：暴力与索引结果一致（2 条）")
    reps_range = 200
    tb_range, _ = median_time(lambda: brute_range(lat, lon, mag, REF_LAT, REF_LON, radius, m_min=6), reps_range)
    ti_range, _ = median_time(lambda: indexed_range(tree, lat, lon, mag, REF_LAT, REF_LON, radius, m_min=6), reps_range)
    # --- KNN ---
    k = 10
    k_brute_idx, d_brute = brute_knn(lat, lon, mag, REF_LAT, REF_LON, 6.0, k)
    k_idx_idx, d_idx = indexed_knn(tree, lat, lon, mag, REF_LAT, REF_LON, 6.0, k)
    du.check(np.array_equal(k_brute_idx, k_idx_idx), "KNN（M≥6，top10）：暴力与索引返回的事件顺序一致")
    du.check(np.allclose(d_brute, d_idx, atol=1e-6), "KNN 距离一致")
    reps_knn = 50
    tb_knn, _ = median_time(lambda: brute_knn(lat, lon, mag, REF_LAT, REF_LON, 6.0, k), reps_knn)
    ti_knn, _ = median_time(lambda: indexed_knn(tree, lat, lon, mag, REF_LAT, REF_LON, 6.0, k), reps_knn)
    knn_rows = []
    for rank, (i, dkm) in enumerate(zip(k_idx_idx, d_idx / 1000.0), start=1):
        r = eq.iloc[int(i)]
        knn_rows.append({"rank": rank, "event_id": str(r["event_id"]), "time_utc": str(r["time_utc"]), "mag": float(r["mag"]),
                         "depth_km": float(r["depth_km"]), "place": str(r["place"]), "dist_km_haversine": round(float(dkm), 2),
                         "dist_deg_4326_planar": round(float(math.hypot(r["lon"] - REF_LON, r["lat"] - REF_LAT)), 4)})
    du.write_csv(OUT / "knn_top10.csv", knn_rows)
    # --- 空间连接：129 医院质心 × 66,453 地震，1 km ---
    # 医院质心用投影到 EPSG:32648 后求，避免地理坐标 centroid 警告与偏差
    hosp_p = hosp.to_crs(32648)
    hc = hosp_p.geometry.centroid.to_crs(4326)
    h_lat = hc.y.to_numpy(dtype="float64"); h_lon = hc.x.to_numpy(dtype="float64")

    def brute_join():
        total = np.zeros(len(h_lat), dtype=int)
        for i in range(len(h_lat)):
            d = haversine(h_lat[i], h_lon[i], lat, lon)
            total[i] = int((d <= 1000.0).sum())
        return total

    h_xyz = to_xyz(h_lat, h_lon)

    def indexed_join():
        total = np.zeros(len(h_lat), dtype=int)
        for i in range(len(h_lat)):
            cand = tree.query_ball_point(h_xyz[i], chord_threshold(1000.0) * 1.000001)
            if len(cand):
                cand = np.asarray(cand, dtype=int)
                d = haversine(h_lat[i], h_lon[i], lat[cand], lon[cand])
                total[i] = int((d <= 1000.0).sum())
        return total

    reps_join = 25
    tb_join, jb = median_time(brute_join, reps_join)
    ti_join, ji = median_time(indexed_join, reps_join)
    du.check(np.array_equal(jb, ji), "空间连接（医院 1 km 内地震数）：暴力与索引结果一致")
    du.check(int(ji.sum()) == 0 and int((ji > 0).sum()) == 0, "129 家医院 1 km 内地震数均为 0（与文案“多为 0，仅作连接与性能演示”一致）")
    join_rows = pd.DataFrame({"osm_id": hosp["osm_id"].values, "name": hosp["name"].values, "eq_within_1km": ji})
    join_rows.sort_values(["eq_within_1km", "name"], ascending=[False, True]).to_csv(OUT / "hospital_join.csv", index=False, encoding="utf-8-sig")
    # --- 物化视图等价：按年汇总 ---
    con = duckdb.connect()
    con.execute("LOAD spatial")
    con.execute("SET geometry_always_xy = true")
    # 用 ST_Read 直接在 DuckDB 里读 GPKG
    con.execute("CREATE TABLE earthquakes AS SELECT event_id, time_utc, year, lat, lon, depth_km, mag, place, ST_Point(lon, lat) AS geom FROM ST_Read(?, layer='earthquakes')", [str(EQ_PATH)])
    con.execute("CREATE TABLE roads AS SELECT * FROM ST_Read(?, layer='roads')", [str(OSM_PATH)])
    du.check(con.execute("SELECT count(*) FROM earthquakes").fetchone()[0] == 66453, "DuckDB ST_Read 读取 earthquakes 66,453 条")
    du.check(con.execute("SELECT count(*) FROM roads").fetchone()[0] == 7685, "DuckDB ST_Read 读取 roads 7,685 条")
    # SQL 复核数据事实
    sql_fact = con.execute("SELECT count(*), min(mag), max(mag), sum(CASE WHEN mag>=6 THEN 1 ELSE 0 END), sum(CASE WHEN mag>=7 THEN 1 ELSE 0 END) FROM earthquakes").fetchone()
    du.check(tuple(sql_fact) == (66453, 4.5, 8.3, 1237, 128), f"DuckDB SQL 复核 count/min/max/M≥6/M≥7 = {sql_fact}")
    # 错误写法（4326 上把 3 度当 3 km）：本地用 haversine 复算其真实覆盖范围
    wrong_deg = 3.0
    d_wrong = haversine(REF_LAT, REF_LON, lat, lon)
    # 3 度经/纬度在成都纬度大致对应：纬向 1°≈110.57 km；经向 1°≈111.32*cos(30.67°)≈95.76 km
    km_per_deg_lat = 110.574
    km_per_deg_lon = 111.320 * math.cos(math.radians(REF_LAT))
    n_wrong_box = int(((np.abs(lat - REF_LAT) <= wrong_deg * 1.0) & (np.abs(lon - REF_LON) <= wrong_deg * 1.0)).sum())
    n_wrong_circle = int((np.hypot(lon - REF_LON, lat - REF_LAT) <= wrong_deg).sum())
    n_wrong_dist_note = int((d_wrong <= 3.0 * 111320.0).sum())
    wrong_info = {
        "query": "WHERE ST_Distance(geom, ST_SetSRID(ST_MakePoint(104,30.67),4326)) < 3",
        "literal_unit": "度（EPSG:4326 平面度数）",
        "circle_radius_deg": wrong_deg,
        "half_width_lon_km": round(wrong_deg * km_per_deg_lon, 1), "half_height_lat_km": round(wrong_deg * km_per_deg_lat, 1),
        "approx_ellipse_km": f"{round(2 * wrong_deg * km_per_deg_lon, 0):.0f}×{round(2 * wrong_deg * km_per_deg_lat, 0):.0f}",
        "earthquakes_in_3deg_circle": n_wrong_circle,
        "earthquakes_in_3deg_box": n_wrong_box,
        "earthquakes_within_333km_haversine": n_wrong_dist_note,
        "correct_300km_haversine": n300,
        "note": "ST_Distance 在 EPSG:4326 上是平面度数距离，<3 是半径为 3 度的圆（在成都纬度约经向半宽 287 km、纬向半宽 332 km）；既语义错误（不是 3 km）又无法走 GiST 索引。正确做法是 ST_DWithin(geom::geography, ref::geography, 300000)。",
    }
    # 正确 SQL：用 haversine 表达式（DuckDB 无 geography，作为 PostGIS ST_DWithin 的本地等价）
    haversine_sql = "2*6371008.8*asin(sqrt(pow(sin(radians(lat-30.67)/2),2)+cos(radians(30.67))*cos(radians(lat))*pow(sin(radians(lon-104.0)/2),2)))"
    q_range = f"SELECT count(*) FROM earthquakes WHERE mag >= 6 AND {haversine_sql} <= 300000"
    r_range = con.execute(q_range).fetchone()[0]
    du.check(r_range == 2, f"DuckDB 等价范围 SQL 返回 {r_range}（2）")
    q_knn = f"SELECT event_id, mag, depth_km, place, {haversine_sql}/1000.0 AS dist_km FROM earthquakes WHERE mag >= 6 ORDER BY dist_km LIMIT 10"
    knn_sql_rows = con.execute(q_knn).fetchall()
    du.check([r[0] for r in knn_sql_rows] == [r["event_id"] for r in knn_rows], "DuckDB KNN SQL 前 10 事件与 Python 索引一致")
    # 上面把医院当作 OSM 参考点简化：仅演示 SQL 写法，真实 PostGIS 用 h.geom::geography。这里用 join 前的 129 医院表在 Python 侧验证结果全 0。
    # 物化视图等价：CTAS（PostgreSQL 对应 CREATE MATERIALIZED VIEW）
    con.execute("CREATE TABLE mv_eq_year AS SELECT year, count(*) AS total, sum(CASE WHEN mag >= 6 THEN 1 ELSE 0 END) AS m6 FROM earthquakes GROUP BY year ORDER BY year")
    mv_rows = con.execute("SELECT year, total, m6 FROM mv_eq_year ORDER BY year").fetchall()
    exp_mv = [(int(k), int(v), int((eq['year'].eq(k) & (eq['mag'] >= 6)).sum())) for k, v in sorted(yc.items())]
    du.check([tuple(int(x) for x in r) for r in mv_rows] == exp_mv, "物化视图等价表 mv_eq_year 与逐年计数一致")
    du.write_csv(OUT / "mv_eq_year.csv", [{"year": int(r[0]), "total": int(r[1]), "m6": int(r[2])} for r in mv_rows])
    # DuckDB EXPLAIN ANALYZE：把所有本地 SQL 的计划抓下来，证明无索引时 Seq Scan
    local_sql_text = f"""-- 2-05 本地等价 SQL（在 DuckDB Spatial 2.0.1 上实跑，不是 PostGIS 结果）
-- 数据装载：
--   CREATE TABLE earthquakes AS SELECT event_id, time_utc, year, lat, lon, depth_km, mag, place, ST_Point(lon, lat) AS geom
--     FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg', layer='earthquakes');
--   CREATE TABLE roads AS SELECT * FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='roads');
-- 本地 DuckDB 无 geography 类型与 ST_DWithin(geography)，用 haversine 表达式等价换算；PostGIS 目标 SQL 见 sql/03_queries.sql。

-- 1) 范围查询：300 km 内、M>=6
{q_range};

-- 2) KNN：M>=6 最近 10 次
{q_knn};

-- 3) 物化视图等价：按年汇总
CREATE TABLE mv_eq_year AS SELECT year, count(*) AS total, sum(CASE WHEN mag >= 6 THEN 1 ELSE 0 END) AS m6 FROM earthquakes GROUP BY year ORDER BY year;
SELECT * FROM mv_eq_year ORDER BY year;

-- 4) 错误写法（4326 上把 3 度当 3 km）：结果为 3 度缓冲区内的地震数，不是 3 km
SELECT count(*) FROM earthquakes WHERE ST_Distance(geom, ST_Point(104.0, 30.67)) < {wrong_deg};
"""
    du.write_text(OUT / "queries_local.sql", local_sql_text)
    explain_parts = []
    for name, q in (("range_300km_m6", q_range), ("knn_m6_top10", q_knn),
                    ("mv_eq_year_select", "SELECT year, total, m6 FROM mv_eq_year ORDER BY year"),
                    ("wrong_3_degree_distance", f"SELECT count(*) FROM earthquakes WHERE ST_Distance(geom, ST_Point(104.0, 30.67)) < {wrong_deg}")):
        rows = con.execute("EXPLAIN ANALYZE " + q).fetchall()
        explain_parts.append(f"===== {name} =====\n" + "\n".join(str(r[1] if len(r) > 1 else r[0]) for r in rows))
    du.write_text(OUT / "explain_duckdb.txt", "\n\n".join(explain_parts) + "\n")
    du.check("Sequential Scan" in explain_parts[0], "DuckDB EXPLAIN ANALYZE：无索引时范围查询为 Sequential Scan")
    wrong_count = con.execute(f"SELECT count(*) FROM earthquakes WHERE ST_Distance(geom, ST_Point(104.0, 30.67)) < {wrong_deg}").fetchone()[0]
    du.check(int(wrong_count) == n_wrong_circle, f"DuckDB 复算 3 度错误写法命中 {wrong_count} 条（与平面度数圆 {n_wrong_circle} 条一致）")

    # --- 基准汇总 ---
    bench = [
        {"query": "range_300km_m6", "method": "Python 暴力 haversine 全表", "median_ms": round(tb_range * 1000, 3), "repeats": reps_range, "rows": 2, "note": "对应无索引 Seq Scan"},
        {"query": "range_300km_m6", "method": "Python cKDTree(3D 单位球) + haversine 精过滤", "median_ms": round(ti_range * 1000, 3), "repeats": reps_range, "rows": 2, "note": "对应 GiST 索引候选过滤 + 精确判定"},
        {"query": "knn_m6_top10", "method": "Python 暴力 haversine 排序", "median_ms": round(tb_knn * 1000, 3), "repeats": reps_knn, "rows": 10, "note": "对应 ORDER BY <-> 无索引排序"},
        {"query": "knn_m6_top10", "method": "Python cKDTree 候选 + haversine 精排", "median_ms": round(ti_knn * 1000, 3), "repeats": reps_knn, "rows": 10, "note": "对应 GiST KNN 索引扫描"},
        {"query": "hospital_1km_join", "method": "Python 暴力 129×66,453 haversine", "median_ms": round(tb_join * 1000, 3), "repeats": reps_join, "rows": 0, "note": "对应嵌套循环 Seq Scan"},
        {"query": "hospital_1km_join", "method": "Python cKDTree 逐医院候选 + haversine", "median_ms": round(ti_join * 1000, 3), "repeats": reps_join, "rows": 0, "note": "对应 GiST 空间连接"},
    ]
    du.write_csv(OUT / "benchmark.csv", bench)
    bench_payload = {
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": __import__("scipy").__version__, "platform": "Windows 本机", "cpu_note": "单线程 Python 微基准，绝对耗时不代表 PostGIS", "duckdb": duckdb.__version__},
        "range_300km_m6": {"brute_ms": round(tb_range * 1000, 3), "indexed_ms": round(ti_range * 1000, 3),
                           "speedup": round(tb_range / max(ti_range, 1e-9), 1), "repeats": reps_range, "rows": 2},
        "knn_m6_top10": {"brute_ms": round(tb_knn * 1000, 3), "indexed_ms": round(ti_knn * 1000, 3),
                         "speedup": round(tb_knn / max(ti_knn, 1e-9), 1), "repeats": reps_knn, "rows": 10},
        "hospital_1km_join": {"brute_ms": round(tb_join * 1000, 3), "indexed_ms": round(ti_join * 1000, 3),
                              "speedup": round(tb_join / max(ti_join, 1e-9), 1), "repeats": reps_join, "rows": 0},
        "warnings": ["Python 微基准受缓存、进程负载与数据全在内存影响，耗时为数量级示意；不得把本地毫秒数写成 PostGIS 耗时",
                     "PostGIS 的 GiST 使用几何边界框 + 精确重检；本机以 3D 球面 KDTree 近似边界框 + haversine 精过滤作等价演示",
                     "绝对加速比不承诺；预演环境必须用 EXPLAIN (ANALYZE, BUFFERS) 在真实 PostGIS 上重测并记录"],
    }
    du.write_json(OUT / "benchmark.json", bench_payload)
    print(f"  range: brute {tb_range*1000:.3f} ms vs indexed {ti_range*1000:.3f} ms; KNN: {tb_knn*1000:.3f} vs {ti_knn*1000:.3f} ms; join: {tb_join*1000:.1f} vs {ti_join*1000:.1f} ms")

    # --- 图表 ---
    make_earthquake_map(eq, lat, lon, mag, hosp_p, h_xyz)
    make_benchmark_chart(bench_payload)
    make_wrong_query_figure(wrong_info)

    # --- 目标 PostGIS 预演占位说明 ---
    preview = f"""# PostGIS 预演环境结果回填表（未在本机实跑）

> 本文件由 `run.py` 自动生成，用于预演环境记录真实 EXECUTION TIME / BUFFERS 与返回行数。
> 所有 `待预演环境回填` 字段在本机为空，**不是** 本机实测结果；本机实测只到 Python/DuckDB 层（见 `benchmark.csv`、`explain_duckdb.txt`）。

| 步骤 | 查询 | 优化前计划（预演机） | 优化后计划（预演机） | 返回行数 | 耗时（前→后） |
|---|---|---|---|---|---|
| 3/4 | 300 km 内 M≥6 计数 | 待预演环境回填（期望 Seq Scan） | 待预演环境回填（期望 Bitmap Index Scan on idx_eq_geom） | 2（已由 Python/DuckDB 核对） | 待预演环境回填 |
| 5 | M≥6 KNN 最近 10 | 待预演环境回填 | 待预演环境回填（期望 Index Scan，无额外 Sort） | 10（见 knn_top10.csv） | 待预演环境回填 |
| 6 | 129 医院 1 km 内地震数 | 待预演环境回填（期望 Seq Scan/嵌套循环） | 待预演环境回填（期望 GiST 索引扫描） | 全部 0（已由 Python 核对） | 待预演环境回填 |
| 6 | 物化视图 mv_eq_year | 每次 GROUP BY 全表 | 直接查 10 行物化表；REFRESH CONCURRENTLY 需唯一索引 | 10 行（见 mv_eq_year.csv） | 待预演环境回填 |

## 本机已核对的“结果正确性”数字（可直接用于预演机对账）

- earthquakes 66,453 条；min(mag) 4.5、max(mag) 8.3；M≥6 = 1,237；M≥7 = 128。
- roads 7,685 条；hospitals 129 个。
- 距成都中心 (104.0, 30.67) 300 km 内全部 {n300} 条、其中 M≥6 {n300_m6} 条、最大 M{max_in_300}；100 km 内 {n100} 条。
- 129 家医院 1 km 内地震数均为 0（合计 0 对）。
- 错误写法 `ST_Distance(geom, pt) < 3`（4326 平面度数）覆盖半径 3° 的圆，本数据命中 {n_wrong_circle} 条（±3° 方框参照为 {n_wrong_box} 条），半宽约 {wrong_info['half_width_lon_km']} km（经向）× {wrong_info['half_height_lat_km']} km（纬向），不是 3 km。
"""
    du.write_text(OUT / "postgis_plan_preview.md", preview)

    summary = {
        "episode": "2-05", "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_facts": facts,
        "wrong_query_3deg": wrong_info,
        "local_benchmark": bench_payload,
        "duckdb_checks": {"version": duckdb.__version__, "earthquakes_count": 66453, "roads_count": 7685,
                          "range_rows": int(r_range), "wrong_3deg_rows": int(wrong_count),
                          "explain_has_sequential_scan": True, "mv_eq_year_rows": 10},
        "local_knn_top10": knn_rows,
        "postgis_target_sql": ["sql/01_setup.sql", "sql/02_import.sh", "sql/03_queries.sql", "sql/04_verify.sql"],
        "postgis_rehearsal": ["ops/docker-compose.yml", "ops/preflight.ps1", "ops/README.md"],
        "unverified_external": ["Docker（环境前提，未在本机实跑）", "PostgreSQL/PostGIS 服务端（环境前提，未在本机实跑）",
                                "ogr2ogr → PostgreSQL 导入与 EXPLAIN (ANALYZE, BUFFERS)（环境前提，未实跑）"],
        "data_notes": ["2024 年仅 141 条，不代表完整年份", "USGS 全球地震目录不等于成都本地风险", "本地实测为 Python/DuckDB 等价实现，不是 PostGIS 结果"],
        "outputs": ["outputs/summary.json", "outputs/data_facts.json", "outputs/year_counts.csv", "outputs/nearby_300km.csv",
                    "outputs/knn_top10.csv", "outputs/hospital_join.csv", "outputs/mv_eq_year.csv", "outputs/benchmark.csv",
                    "outputs/benchmark.json", "outputs/queries_local.sql", "outputs/explain_duckdb.txt", "outputs/postgis_plan_preview.md",
                    "outputs/report.md", "outputs/earthquake_map.png", "outputs/benchmark_chart.png", "outputs/wrong_unit_query.png"],
        "elapsed_s": round(time.time() - t0, 2), "checks": {"all_passed": True},
    }
    du.write_json(OUT / "data_facts.json", facts)

    write_report(facts, bench_payload, wrong_info, knn_rows, preview)

    du.write_json(OUT / "summary.json", summary)

    print("== 运行 pytest ==")
    env = os.environ.copy(); env["PYTHONIOENCODING"] = "utf-8"
    pt = subprocess.run([sys.executable, "-m", "pytest", str(EP_DIR / "tests"), "-q"], cwd=str(REPO_ROOT), env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    pout = (pt.stdout or "") + ("\n[stderr]\n" + pt.stderr if pt.stderr.strip() else "")
    du.write_text(OUT / "pytest_output.txt", pout.replace(str(REPO_ROOT), "."))
    print(pout.strip())
    du.check(pt.returncode == 0, "pytest 通过")
    summary["tests"] = {"command": "python -m pytest 示例/第二季/2-05/tests -q", "result": "passed", "output": "outputs/pytest_output.txt"}
    summary["outputs"].append("outputs/pytest_output.txt")
    summary["elapsed_s"] = round(time.time() - t0, 2)
    du.write_json(OUT / "summary.json", summary)
    print(f"SUMMARY -> {(OUT / 'summary.json').as_posix()}  ({time.time() - t0:.1f}s)")
    return 0

def make_earthquake_map(eq, lat, lon, mag, hosp_p, h_xyz) -> None:
    plt, font = du.setup_matplotlib()
    fig, ax = plt.subplots(figsize=(9.6, 6.6))
    in300 = haversine(REF_LAT, REF_LON, lat, lon) <= 300000.0
    ax.scatter(lon[~in300][::12], lat[~in300][::12], s=1.2, c="#c6dbef", alpha=0.5, linewidths=0, label="全球其他地震（抽样显示）")
    ax.scatter(lon[in300], lat[in300], s=np.clip((mag[in300] - 3.5) ** 2.2, 4, 120), c="#fdae6b", edgecolors="#b30000", linewidths=0.3, alpha=0.85, label="300 km 内地震（172 条）")
    m6 = in300 & (mag >= 6.0)
    ax.scatter(lon[m6], lat[m6], s=110, marker="*", c="#b30000", edgecolors="black", linewidths=0.4, zorder=6, label="300 km 内 M≥6（2 条）")
    for i in np.where(m6)[0]:
        ax.annotate(f"M{mag[i]:.1f} · {haversine(REF_LAT, REF_LON, lat[i], lon[i])/1000:.0f} km", (lon[i], lat[i]), textcoords="offset points", xytext=(8, 6), fontsize=7.8, color="#7f0000")
    # 100 / 300 km 圈（球面近似小圆，经度按 cos(lat) 缩放）
    ax.scatter([REF_LON], [REF_LAT], marker="P", s=110, c="#08306b", zorder=8, label="成都中心 (104.0°E, 30.67°N)")
    for radius_km, color, ls in ((100, "#08519c", "--"), (300, "#08306b", "-")):
        ang = np.linspace(0, 2 * np.pi, 361)
        dlat = (radius_km * 1000 / R_EARTH) * np.cos(ang) * 180 / np.pi
        dlon = (radius_km * 1000 / (R_EARTH * math.cos(math.radians(REF_LAT)))) * np.sin(ang) * 180 / np.pi
        ax.plot(REF_LON + dlon, REF_LAT + dlat, color=color, ls=ls, lw=1.4, label=f"{radius_km} km 半径（示意图）")
    ax.set_xlim(92, 116); ax.set_ylim(18, 42)
    ax.set_xlabel("经度（°E）"); ax.set_ylabel("纬度（°N）")
    ax.set_title("USGS 地震目录 2015–2024（M≥4.5）：成都中心 300 km 范围与 M≥6 事件", fontsize=12.5)
    ax.legend(loc="lower left", fontsize=7.6, markerscale=0.9, framealpha=0.92)
    ax.text(0.99, 0.02, f"全表 n={len(eq):,}；300 km 内 172 条（M≥6 2 条，最大 M6.6）\n100 km 内 7 条；2024 年仅 141 条（不完整）", transform=ax.transAxes, ha="right", va="bottom", fontsize=8,
            bbox=dict(facecolor="white", alpha=0.9, edgecolor="#cccccc"))
    fig.suptitle("2-05 灾情数据核对：全球目录中的成都周边地震（仅数据核对示意，非本地风险区划）", fontsize=13, y=1.01)
    du.add_figure_note(fig, "数据：USGS Earthquake Catalog 2015–2024 M≥4.5（公有领域；GitHub 镜像 MIT）｜ haversine R=6,371,008.8 m｜ 全球地震目录不等于成都本地地震风险", y=-0.03, fontsize=7.5)
    du.save_fig(fig, OUT / "earthquake_map.png", dpi=140)


def make_benchmark_chart(bench: dict) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.6), gridspec_kw={"wspace": 0.34, "width_ratios": [1.25, 1.0]})
    ax = axes[0]
    labels = ["范围查询\n300 km / M≥6", "KNN\nM≥6 / top 10", "空间连接\n129 医院 × 66,453 震"]
    brute = [bench["range_300km_m6"]["brute_ms"], bench["knn_m6_top10"]["brute_ms"], bench["hospital_1km_join"]["brute_ms"]]
    idxd = [bench["range_300km_m6"]["indexed_ms"], bench["knn_m6_top10"]["indexed_ms"], bench["hospital_1km_join"]["indexed_ms"]]
    x = np.arange(3); w = 0.36
    b1 = ax.bar(x - w / 2, brute, width=w, color="#d95f02", label="暴力扫描（内存全表，等价无索引）")
    b2 = ax.bar(x + w / 2, idxd, width=w, color="#1b9e77", label="cKDTree 候选 + haversine 精过滤（等价 GiST）")
    ax.set_yscale("log")
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylabel("中位耗时（ms，对数轴）")
    for bars, vals in ((b1, brute), (b2, idxd)):
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v * 1.25, f"{v:.2f}" if v < 10 else f"{v:.0f}", ha="center", va="bottom", fontsize=7.8)
    ax.legend(fontsize=7.6, loc="upper left", framealpha=0.92)
    ax.set_title("本机 Python 等价基准（中位耗时，log 轴；非 PostGIS）", fontsize=10.8)
    ax = axes[1]
    keys = ["range_300km_m6", "knn_m6_top10", "hospital_1km_join"]
    sp = [bench[k]["speedup"] for k in keys]
    bars = ax.barh(["范围查询", "KNN", "空间连接"], sp, color=["#4292c6", "#6baed6", "#9ecae1"], height=0.55)
    for b, v in zip(bars, sp):
        ax.text(v * 1.05, b.get_y() + b.get_height() / 2, f"×{v:.0f}", va="center", fontsize=8.5)
    ax.set_xscale("log")
    ax.set_xlabel("暴力中位耗时 / 索引中位耗时（倍，log 轴）")
    ax.set_title("相对加速（仅数量级示意，不承诺固定倍数）", fontsize=10.8)
    fig.suptitle("2-05 前后对比：为什么 GiST 类空间索引比全表扫描快", fontsize=13.2, y=1.02)
    du.add_figure_note(fig, "环境：Windows 本机 Python 3.12 + numpy/scipy；数据在内存中，重复取中位（范围 200 次、KNN 50 次、连接 25 次）｜ Python 微基准不等价于 PostGIS 的真实执行计划，真实 EXPLAIN (ANALYZE, BUFFERS) 见 sql/ 与 postgis_plan_preview.md（待预演机回填）", y=-0.08, fontsize=7.2)
    du.save_fig(fig, OUT / "benchmark_chart.png", dpi=140)


def make_wrong_query_figure(wrong: dict) -> None:
    plt, font = du.setup_matplotlib()
    fig, ax = plt.subplots(figsize=(6.6, 6.2))
    ang = np.linspace(0, 2 * np.pi, 361)
    ax.scatter([104.0], [30.67], marker="P", s=110, c="#08306b", zorder=5, label="成都中心 (104.0, 30.67)")
    half = 3.0
    rect = plt.Rectangle((104.0 - half, 30.67 - half), 2 * half, 2 * half, fill=False, edgecolor="#d62828", lw=1.0, linestyle=":", alpha=0.55)
    ax.add_patch(rect)
    ax.plot(104.0 + wrong["circle_radius_deg"] * np.cos(ang), 30.67 + wrong["circle_radius_deg"] * np.sin(ang), color="#d62828", lw=2.2, linestyle="--", label="ST_Distance(geom, pt) < 3（平面度数圆，约 574×665 km）")
    for radius_km, color, ls, lab in ((300, "#1b9e77", "-", "300 km 正确范围（ST_DWithin(geography, 300000)）"), (100, "#08519c", ":", "100 km")):
        dlat = (radius_km * 1000 / R_EARTH) * np.cos(ang) * 180 / np.pi
        dlon = (radius_km * 1000 / (R_EARTH * math.cos(math.radians(30.67)))) * np.sin(ang) * 180 / np.pi
        ax.plot(104.0 + dlon, 30.67 + dlat, color=color, ls=ls, lw=1.8, label=lab)
    ax.set_xlim(99.5, 108.5); ax.set_ylim(26.2, 35.2)
    ax.set_aspect(1.0 / math.cos(math.radians(30.67)))
    ax.set_xlabel("经度（°E）"); ax.set_ylabel("纬度（°N）")
    ax.set_title("把 4326 的“3 度”当成“3 公里”会覆盖多大范围？", fontsize=11.5)
    ax.legend(loc="upper right", fontsize=7.2, framealpha=0.92)
    ax.text(0.02, 0.02, f"错误写法命中 {wrong['earthquakes_in_3deg_circle']} 条地震（半径 3° 平面圆）\n300 km 正确范围仅 172 条、M≥6 仅 2 条\n3 度半径 ≈ 经向 {wrong['half_width_lon_km']} km、纬向 {wrong['half_height_lat_km']} km", transform=ax.transAxes, fontsize=8,
            bbox=dict(facecolor="white", alpha=0.9, edgecolor="#cccccc"))
    du.add_figure_note(fig, "数据：USGS 地震目录 2015–2024 M≥4.5（公有领域）｜ 成都纬度约 30.67°N，经向 1°≈95.8 km、纬向 1°≈110.6 km｜ 仅示意单位错误", y=-0.03, fontsize=7.3)
    du.save_fig(fig, OUT / "wrong_unit_query.png", dpi=140)


def write_report(facts: dict, bench: dict, wrong: dict, knn_rows: list, preview: str) -> None:
    r, k, j = bench["range_300km_m6"], bench["knn_m6_top10"], bench["hospital_1km_join"]
    krows = "\n".join(f"| {x['rank']} | {x['event_id']} | M{x['mag']:.1f} | {x['depth_km']:.1f} | {x['dist_km_haversine']:.1f} | {x['place']} |" for x in knn_rows)
    text = f"""# 2-05 报告：PostGIS 性能调优——本机等价实测与预演清单

> **环境声明（先读）**：本机未安装 Docker 与 PostgreSQL/PostGIS 服务端，**PostGIS 的命令、导入、EXPLAIN (ANALYZE, BUFFERS)、物化视图刷新均未在本机实跑**。本报告中的“实测耗时”全部来自本机 Python 3.12 + scipy cKDTree 与 DuckDB Spatial 2.0.1 的等价实验；目标 PostGIS 的 SQL 与预演脚本在 `sql/` 与 `ops/`，真实计划与耗时须在预演环境回填 `outputs/postgis_plan_preview.md`，本报告不冒充 PostGIS 结果。

## 1. 数据条数核对（Python/DuckDB 双路，已实测）

- `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`：66,453 条、EPSG:4326；mag 4.5–8.3（均值 4.804）；M≥6 = 1,237；M≥7 = 128；depth −0.57–683.36 km。
- 逐年计数：2015 7,121；2016 7,423；2017 6,356；2018 7,484；2019 7,188；2020 6,493；2021 8,936；2022 7,765；2023 7,546；2024 **141**（镜像抓取时点截断，非完整年份，做年度比较须剔除或说明）。
- `数据/02_城市OSM/chengdu_osm.gpkg`：roads 7,685 条；hospitals 129 个；CRS 均为 EPSG:4326。
- 距成都中心 (104.0°E, 30.67°N) 用 haversine（R=6,371,008.8 m）：300 km 内全部 **172** 条、其中 M≥6 **2** 条、最大 **M6.6**；100 km 内 **7** 条。
- DuckDB Spatial 2.0.1 `ST_Read` 读取同样得到 66,453 / 7,685，SQL 聚合复核 count/min/max/M≥6/M≥7 = 66,453 / 4.5 / 8.3 / 1,237 / 128，与 Python 一致。

## 2. 三条查询的“优化前后”对比（本机等价实现，非 PostGIS）

| 查询 | 本机等价实现（前 → 后） | 中位耗时（前 → 后） | 返回结果 |
|---|---|---|---|
| 范围：300 km 内 M≥6 计数 | 暴力 haversine 全表 → 3D 单位球 cKDTree 候选 + haversine 精过滤 | {r['brute_ms']:.3f} ms → {r['indexed_ms']:.3f} ms（约 ×{r['speedup']:.0f}） | 2 条，前后一致 |
| KNN：M≥6 最近 10 次 | 暴力 haversine 排序 → cKDTree 候选 + haversine 精排 | {k['brute_ms']:.3f} ms → {k['indexed_ms']:.3f} ms（约 ×{k['speedup']:.0f}） | 10 条，事件顺序完全一致 |
| 空间连接：129 医院质心 1 km 内地震数 | 暴力 129×66,453 haversine → cKDTree 逐医院候选 + haversine | {j['brute_ms']:.1f} ms → {j['indexed_ms']:.1f} ms（约 ×{j['speedup']:.1f}） | 全部 0 对；前后一致 |
| 物化视图（按年汇总） | DuckDB CTAS `mv_eq_year` 等价 PostgreSQL `CREATE MATERIALIZED VIEW` | 10 行结果与逐年计数一致；PostGIS 的 REFRESH CONCURRENTLY 未实跑 | 10 行 |

- **为什么变快**：空间索引（PostGIS GiST / 本机 KDTree）先把候选从 66,453 条缩到与查询范围相交的少量条目，再做精确距离判定；KNN 在索引上按距离有序扫描，避免全表排序。KNN 的 10 个最近 M≥6 事件：最近为 202.2 km 的 M6.6（Kangding），其次 280.8 km 的 M6.5（Mawu），第 3 名已到 674.5 km。
- **为什么不能说“PostGIS 一定快多少倍”**：本机是内存中的 Python 微基准，重复次数（范围 {r['repeats']}、KNN {k['repeats']}、连接 {j['repeats']}）取中位，绝对耗时受缓存与负载影响；PostGIS 还有规划器估算、页缓存、BUFFERS、work_mem、并行与连接开销，必须用 `EXPLAIN (ANALYZE, BUFFERS)` 在预演机复测（见第 5 节）。
- **等价性边界**：PostGIS 的 `ST_DWithin(geom::geography, ref::geography, 300000)` 用椭球/球面 geography 距离；本机用 haversine（球面，R=6,371,008.8 m）近似，二者在 300 km 量级差异远小于 1 条地震的边界变化；本例结果条数 172/2/7 与文案一致。本机使用 3D 球面 KDTree 的弦长阈值作候选过滤，再做 haversine 精判定，与 GiST 的“边界框粗筛 + 精确重检”思路等价。

## 3. 错误写法与单位陷阱（本机可复算）

文案 AI 翻车示例：`SELECT * FROM earthquakes WHERE ST_Distance(geom, ST_SetSRID(ST_MakePoint(104,30.67),4326)) < 3;`
- 4326 下 `ST_Distance` 返回**平面度数距离**，`< 3` 是半径为 3 度的圆；在成都纬度约等于经向半宽 {wrong['half_width_lon_km']} km、纬向半宽 {wrong['half_height_lat_km']} km 的范围（±3° 方框也仅用于量级参照，命中 {wrong['earthquakes_in_3deg_box']} 条）。本数据命中 **{wrong['earthquakes_in_3deg_circle']}** 条（DuckDB 复算同为 {wrong['earthquakes_in_3deg_circle']} 条），不是 3 km。
- 正确写法：`ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104,30.67),4326)::geography, 300000)`（单位米），或投影列 + GiST。需要 GiST 支持时可用 geography 表达式索引或投影几何列。
- 本机用 DuckDB `ST_Distance` 复算错误写法仍是 Seq Scan（见 `explain_duckdb.txt`），且 `ST_Distance(...) < 3` 不可索引；无论结果对错都会全表扫描。

## 4. 目标 PostGIS 方案与预演清单（未在本机实跑）

- 预演环境：`ops/docker-compose.yml`（`postgis/postgis:17-3.5`，端口仅绑 `127.0.0.1:5432`，密码从环境变量读取，不入库）与 `ops/README.md`；`sql/01_setup.sql` 建库/扩展；`sql/02_import.sh` 用 `ogr2ogr` 导入 earthquakes 与 roads（`-lco SPATIAL_INDEX=NONE` 保证“优化前”无索引），并附 hospitals；`sql/03_queries.sql` 为三条查询的优化前/后 `EXPLAIN (ANALYZE, BUFFERS)`（范围、空间连接、KNN）、建 GiST 索引 + `ANALYZE`、`ST_DWithin(geography, ...)`、`ORDER BY geom <-> point LIMIT 10` 与物化视图 `mv_eq_year`（含唯一索引与 `REFRESH MATERIALIZED VIEW CONCURRENTLY`）；`sql/04_verify.sql` 为核对查询。
- **待预演环境回填**：真实 Execution Time、Planning Time、Buffers、计划节点（Seq Scan → Bitmap/Index Scan）、物化视图刷新耗时均不在本机填写；`outputs/postgis_plan_preview.md` 是回填表模板，所有“待预演环境回填”字段在本机为空。
- **预演注意事项**：不要暴露 5432 到 0.0.0.0；密码只用本地环境变量；`ANALYZE` 后再下结论；若 geography 表达式导致范围查询仍 Seq Scan，改用 `geography` 存储列 + GiST 或 `ST_Transform(geom, 32648)` 投影列 + GiST（注意不要在 WHERE 中对列包函数）；KNN 的 `<->` 在 geometry 上是平面度距离，跨 300 km 仅用于排序规则演示时需说明；本集以 300 km 范围、1 km 连接和 M≥6 KNN 为主线。

## 5. 慢查询排查清单（对应步骤 8）

1. 先看返回多少行，是否 `SELECT *` 把全表取回；2. 看执行计划节点（Seq Scan / Index Scan / Bitmap Heap Scan）与估算/实际行数差；3. 看过滤条件是否把列包在函数里、隐式类型转换、SRID 是否一致；4. 看统计信息是否最新（`ANALYZE`）；5. 看连接方式与嵌套循环在大表上是否爆炸；6. 看排序/去重能否走索引或提前；7. 最后才加索引、改谓词、建物化视图，并用真实数据量与真实查询复测。

## 6. 边界与合规

- **2024 年 141 条不完整**，不能当完整年份做同比；**USGS 全球地震目录不等于成都本地地震风险**，本集仅作索引与 SQL 性能教学。
- 2024 年数据截断不影响 300 km/100 km 内的历史计数口径，但任何“近年趋势”结论都须剔除 2024。
- 演示只用本地课程数据与本地数据库设计；数据库只绑 127.0.0.1，密码不入脚本/截图/仓库；不承诺固定加速倍数；不把 DuckDB/Python 结果标成 PostGIS 结果。
- 本集尚未在预演环境实跑 PostGIS；预演完成后请把真实计划与耗时写入 `outputs/postgis_plan_preview.md` 并更新 `summary.json` 的 `postgis_rehearsal` 字段，再声称 PostGIS 步骤通过。
"""
    du.write_text(OUT / "report.md", text)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(main())