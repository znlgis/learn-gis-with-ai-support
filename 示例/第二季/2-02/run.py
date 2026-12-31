# -*- coding: utf-8 -*-
"""2-02 一键复现：成都医院—公园可达性（1 km 直线缓冲 vs 真实路网服务区）。

运行（仓库根或任意 cwd）：python 示例/第二季/2-02/run.py
输出：outputs/ 下 summary.json、CSV、3 张图、report.md 与 pytest 输出。
全部使用本机 geopandas/shapely/networkx/scipy，不需要 OSMnx 联网。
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

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from shapely.ops import unary_union

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (EP_DIR, *EP_DIR.parents) if (p / "数据").is_dir() and (p / "视频文案").is_dir())
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
import demo_utils as du  # noqa: E402

OUT = EP_DIR / "outputs"
DATA = REPO_ROOT / "数据" / "02_城市OSM" / "chengdu_osm.gpkg"
ROADS_MAJOR = REPO_ROOT / "数据" / "02_城市OSM" / "roads_major.geojson"
UTM = 32648
SNAP_M = 8.0
TOL = 8.0


def build_graph(roads_proj: gpd.GeoDataFrame):
    """把道路线按 8 m 网格节点化：坐标/8 四舍五入为节点键，相邻点连无向边，同一对节点保留较短边。"""
    G = nx.Graph()
    for geom in roads_proj.geometry:
        if geom is None or geom.is_empty:
            continue
        lines = list(geom.geoms) if geom.geom_type == "MultiLineString" else [geom]
        for ln in lines:
            pts = list(ln.coords)
            keys = [(int(round(p[0] / SNAP_M)), int(round(p[1] / SNAP_M))) for p in pts]
            for a, b in zip(keys[:-1], keys[1:]):
                if a == b:
                    continue
                w = math.hypot((a[0] - b[0]) * SNAP_M, (a[1] - b[1]) * SNAP_M)
                if G.has_edge(a, b):
                    if w < G[a][b]["weight"]:
                        G[a][b]["weight"] = w
                else:
                    G.add_edge(a, b, weight=w)
    return G


def nearest_node_dist(keys: list, pts) -> tuple[np.ndarray, np.ndarray]:
    coords = np.array([(k[0] * SNAP_M, k[1] * SNAP_M) for k in keys], dtype="float64")
    tree = cKDTree(coords)
    d, idx = tree.query(np.column_stack([pts.x, pts.y]))
    return np.asarray(d, dtype="float64"), np.asarray(idx, dtype="int64")


def _legend_handles(plt, items):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    handles = []
    for kind, label, kw in items:
        if kind == "patch":
            handles.append(Patch(**kw, label=label))
        elif kind == "line":
            handles.append(Line2D([0], [0], label=label, **kw))
    return handles


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    print("== 步骤 1：图层与字段核对 ==")
    layers = {}
    for lyr in ("roads", "hospitals", "parks", "pois", "water", "universities"):
        g = gpd.read_file(DATA, layer=lyr)
        layers[lyr] = g
        print(f"  {lyr}: {len(g)} features, CRS={g.crs}, geom={g.geom_type.value_counts().to_dict()}")
    roads = layers["roads"]
    roads_major = gpd.read_file(ROADS_MAJOR)
    du.check(len(roads) == 7685, f"roads 7,685 条（实测 {len(roads)}）")
    du.check(len(layers["hospitals"]) == 129, f"hospitals 129 个（实测 {len(layers['hospitals'])}）")
    du.check(len(layers["parks"]) == 352, f"parks 352 个（实测 {len(layers['parks'])}）")
    du.check(len(layers["pois"]) == 6942, f"pois 6,942 个（实测 {len(layers['pois'])}）")
    du.check(len(layers["water"]) == 160, f"water 160 个（实测 {len(layers['water'])}）")
    du.check(len(layers["universities"]) == 37, f"universities 37 个（实测 {len(layers['universities'])}）")
    du.check(len(roads_major) == 2081, f"roads_major 2,081 条（实测 {len(roads_major)}）")
    bounds = roads.total_bounds
    print(f"  roads bounds: {bounds[0]:.4f}–{bounds[2]:.4f}°E, {bounds[1]:.4f}–{bounds[3]:.4f}°N")
    oneway = roads["oneway"].value_counts(dropna=False)
    ow_yes = int(oneway.get("yes", 0)); ow_no = int(oneway.get("no", 0)); ow_null = int(oneway.get(np.nan, 0))
    lanes_nonnull = int(roads["lanes"].notna().sum())
    du.check((ow_yes, ow_no, ow_null, lanes_nonnull) == (2098, 83, 5504, 768),
             f"oneway yes/no/空 = {ow_yes}/{ow_no}/{ow_null}，lanes 非空 {lanes_nonnull}")
    layer_rows = []
    for lyr in ("roads", "hospitals", "parks", "pois", "water", "universities"):
        g = layers[lyr]
        layer_rows.append({"layer": lyr, "count": len(g), "geometry_types": "|".join(sorted(g.geom_type.unique())),
                           "crs": str(g.crs)})
    layer_rows.append({"layer": "roads_major(geojson)", "count": len(roads_major), "geometry_types": "|".join(sorted(roads_major.geom_type.unique())), "crs": str(roads_major.crs)})
    du.write_csv(OUT / "layer_counts.csv", layer_rows)
    du.write_json(OUT / "layer_audit.json", {
        "source": "数据/02_城市OSM/chengdu_osm.gpkg", "crs": "EPSG:4326", "osm_date": "2026-12-27",
        "layer_counts": {r["layer"]: r["count"] for r in layer_rows},
        "roads_bounds_wgs84": [round(float(v), 6) for v in bounds],
        "oneway": {"yes": ow_yes, "no": ow_no, "null": ow_null}, "lanes_non_null": lanes_nonnull,
        "parks_named": int(layers["parks"]["name"].fillna("").str.strip().ne("").sum()),
    })

    print("== 步骤 2：投影与节点化建图 ==")
    roads_p = roads.to_crs(UTM)
    G = build_graph(roads_p)
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    n_nodes, n_edges, n_comp = G.number_of_nodes(), G.number_of_edges(), len(comps)
    largest = comps[0]
    rest_nodes = sum(len(c) for c in comps[1:])
    du.check((n_nodes, n_edges, n_comp) == (30274, 35226, 53),
             f"图规模：{n_nodes} 节点 / {n_edges} 边 / {n_comp} 连通分量")
    du.check(len(largest) == 29836, f"最大分量 {len(largest)} 节点（{len(largest)/n_nodes*100:.1f}%）")
    du.check(rest_nodes == 438 and len(comps[1]) == 128, f"其余 52 个分量合计 {rest_nodes} 节点、次大 {len(comps[1])}")
    Gm = G.subgraph(largest).copy()
    keys_l = list(largest)
    graph_stats = {
        "nodes": n_nodes, "edges": n_edges, "components": n_comp,
        "largest_component_nodes": len(largest), "largest_component_share": round(len(largest) / n_nodes, 4),
        "rest_components_nodes": rest_nodes, "rest_components_count": n_comp - 1,
        "second_largest_nodes": len(comps[1]), "top5_component_sizes": [len(c) for c in comps[:5]],
        "method": "EPSG:32648；节点键=(round(x/8), round(y/8))；相邻异键连无向边，边长按取整格点 hypot(dx,dy)；同节点对保留较短边",
        "snap_tolerance_m": TOL,
    }
    du.write_json(OUT / "graph_stats.json", graph_stats)
    print(f"  graph: {n_nodes} nodes / {n_edges} edges / {n_comp} components; largest {len(largest)} ({len(largest)/n_nodes*100:.1f}%)")

    print("== 步骤 3：连通性、吸附距离 ==")
    hosp_p = layers["hospitals"].to_crs(UTM)
    parks_p = layers["parks"].to_crs(UTM)
    named_p = parks_p[parks_p["name"].fillna("").str.strip().ne("")].copy()
    du.check(len(named_p) == 135, f"命名公园 {len(named_p)} 个")
    h_cent = hosp_p.geometry.centroid
    p_cent = named_p.geometry.centroid
    hd, hi = nearest_node_dist(keys_l, h_cent)
    pd_, pi_ = nearest_node_dist(keys_l, p_cent)
    h_med, h_p90, h_max = float(np.median(hd)), float(np.percentile(hd, 90)), float(hd.max())
    du.check(abs(h_med - 89.4) < 0.1 and abs(h_p90 - 2582.8) < 0.2 and abs(h_max - 5105.9) < 0.2,
             f"医院吸附距离：中位 {h_med:.1f} m，P90 {h_p90:.1f} m，最大 {h_max:.1f} m")
    du.check(int((hd <= 500).sum()) == 89 and int((hd <= 1500).sum()) == 103,
             f"医院 ≤500 m {int((hd<=500).sum())} 家、≤1500 m {int((hd<=1500).sum())} 家")
    du.check(abs(float(np.median(pd_)) - 85.2) < 0.1, f"命名公园吸附中位 {float(np.median(pd_)):.1f} m")
    du.check(int((pd_ <= 500).sum()) == 109 and int((pd_ <= 1500).sum()) == 132,
             f"命名公园 ≤500 m {int((pd_<=500).sum())} 个、≤1500 m {int((pd_<=1500).sum())} 个")
    hosp_snap = pd.DataFrame({"osm_id": hosp_p["osm_id"].values, "name": hosp_p["name"].values,
                              "snap_m": np.round(hd, 2), "node_key": [f"{keys_l[i][0]},{keys_l[i][1]}" for i in hi],
                              "within_500m": hd <= 500, "within_1500m": hd <= 1500})
    hosp_snap.sort_values("snap_m", ascending=False).to_csv(OUT / "hospital_snap_distances.csv", index=False, encoding="utf-8-sig")
    park_snap = pd.DataFrame({"osm_id": named_p["osm_id"].values, "name": named_p["name"].values,
                              "snap_m": np.round(pd_, 2), "node_key": [f"{keys_l[i][0]},{keys_l[i][1]}" for i in pi_],
                              "within_500m": pd_ <= 500, "within_1500m": pd_ <= 1500})
    park_snap.sort_values("snap_m", ascending=False).to_csv(OUT / "park_snap_distances.csv", index=False, encoding="utf-8-sig")
    snap_stats = {
        "hospitals": {"n": 129, "median_m": round(h_med, 1), "p90_m": round(h_p90, 1), "max_m": round(h_max, 1),
                      "le_500m": int((hd <= 500).sum()), "le_1500m": int((hd <= 1500).sum()),
                      "excluded_from_network_if_strict": int((hd > 1500).sum())},
        "named_parks": {"n": 135, "median_m": round(float(np.median(pd_)), 1), "p90_m": round(float(np.percentile(pd_, 90)), 1), "max_m": round(float(pd_.max()), 1),
                        "le_500m": int((pd_ <= 500).sum()), "le_1500m": int((pd_ <= 1500).sum())},
        "note": "吸附到最大连通分量的最近格点（节点坐标=键×8 m）；未把无路径点混同为不可达，而是分别报告吸附距离。",
    }

    print("== 步骤 4：1 km 直线缓冲对照与路网服务区 ==")
    hb_cent_1k = unary_union(h_cent.buffer(1000))
    hb_poly_1k = unary_union(hosp_p.geometry.buffer(1000))
    c_cent = int(p_cent.within(hb_cent_1k).sum())
    c_named_poly = int(named_p.geometry.intersects(hb_cent_1k).sum())
    c_all_poly = int(parks_p.geometry.intersects(hb_cent_1k).sum())
    c_hosp_poly_all = int(parks_p.geometry.intersects(hb_poly_1k).sum())
    c_hosp_poly_named_poly = int(named_p.geometry.intersects(hb_poly_1k).sum())
    c_hosp_poly_named_cent = int(p_cent.within(hb_poly_1k).sum())
    du.check((c_cent, c_named_poly, c_all_poly, c_hosp_poly_all) == (101, 111, 270, 284),
             f"直线 1 km 缓冲：命名公园质心 {c_cent}/135，命名公园面 {c_named_poly}/135，全部公园面 {c_all_poly}/352，医院面缓冲∩全部公园面 {c_hosp_poly_all}/352")
    hb_cent_1200 = unary_union(h_cent.buffer(1200))
    c_cent_1200 = int(p_cent.within(hb_cent_1200).sum())
    c_named_poly_1200 = int(named_p.geometry.intersects(hb_cent_1200).sum())
    all_cent = parks_p.geometry.centroid
    ad, ai = nearest_node_dist(keys_l, all_cent)

    def network_cover(cutoff: float):
        node_cov = np.zeros(len(parks_p), dtype=bool)
        min_total = np.full(len(parks_p), np.inf)
        dinfo = []
        for i in range(len(hosp_p)):
            src = keys_l[hi[i]]
            dists = nx.single_source_dijkstra_path_length(Gm, src, cutoff=cutoff, weight="weight")
            dinfo.append(len(dists))
            reach = set(dists.keys())
            for j in range(len(parks_p)):
                k = keys_l[ai[j]]
                if k in reach:
                    node_cov[j] = True
                    tot = float(hd[i]) + dists[k] + float(ad[j])
                    if tot < min_total[j]:
                        min_total[j] = tot
        return node_cov, min_total, np.array(dinfo)

    t_net = time.time()
    node_cov_1k, min_total_1k, reach_nodes_1k = network_cover(1000.0)
    door_cov_1k = min_total_1k <= 1000.0
    node_cov_1200, min_total_1200, reach_nodes_1200 = network_cover(1200.0)
    door_cov_1200 = min_total_1200 <= 1200.0
    net_elapsed = time.time() - t_net
    named_mask = parks_p["name"].fillna("").str.strip().ne("").values
    du.check(int(node_cov_1k[named_mask].sum()) == 70, f"路网 1 km 节点口径覆盖命名公园 {int(node_cov_1k[named_mask].sum())}/135")
    du.check(int(door_cov_1k[named_mask].sum()) == 36, f"路网 1 km 门到门口径覆盖命名公园 {int(door_cov_1k[named_mask].sum())}/135")
    print(f"  network cover ({net_elapsed:.2f}s): node 1km {int(node_cov_1k[named_mask].sum())}/135, door 1km {int(door_cov_1k[named_mask].sum())}/135, door 1200m {int(door_cov_1200[named_mask].sum())}/135")

    qy_mask = hosp_p["name"].fillna("").str.contains("青羊区妇幼保健院")
    du.check(int(qy_mask.sum()) == 1, "找到 青羊区妇幼保健院 1 家")
    qy_idx = int(np.where(qy_mask.values)[0][0])
    qy_geom = hosp_p.geometry.iloc[qy_idx]
    qy_cent = qy_geom.centroid
    qy_buf = qy_cent.buffer(1000)
    qy_clip = roads_p.geometry.intersection(qy_buf)
    qy_seg = qy_clip[~qy_clip.is_empty]
    qy_seg_n = int(len(qy_seg))
    qy_seg_len_km = float(qy_seg.length.sum() / 1000.0)
    du.check(qy_seg_n == 349 and abs(qy_seg_len_km - 52.8) < 0.05,
             f"青羊区妇幼保健院质心 1 km 缓冲裁剪道路 {qy_seg_n} 段、总长 {qy_seg_len_km:.2f} km")
    qy_src = keys_l[hi[qy_idx]]
    qy_dists = nx.single_source_dijkstra_path_length(Gm, qy_src, cutoff=1000.0, weight="weight")
    qy_reached_nodes = set(qy_dists.keys())
    qy_reached_edges = [(u, v, d["weight"]) for u, v, d in Gm.edges(data=True) if u in qy_reached_nodes and v in qy_reached_nodes]
    qy_reach_len_km = float(sum(e[2] for e in qy_reached_edges) / 1000.0)
    qy_reach_named = int(sum(1 for j in range(len(parks_p)) if named_mask[j] and keys_l[ai[j]] in qy_reached_nodes and hd[qy_idx] + qy_dists[keys_l[ai[j]]] + ad[j] <= 1000.0))
    qy_shared = int((hi == hi[qy_idx]).sum())
    du.write_json(OUT / "qingyang_hospital.json", {
        "name": "青羊区妇幼保健院", "osm_id": str(hosp_p["osm_id"].iloc[qy_idx]),
        "centroid_utm": [round(float(qy_cent.x), 2), round(float(qy_cent.y), 2)],
        "snap_m": round(float(hd[qy_idx]), 2), "snap_node": f"{qy_src[0]},{qy_src[1]}", "hospitals_sharing_snap_node": qy_shared,
        "buffer_1km_road_segments": qy_seg_n, "buffer_1km_road_length_km": round(qy_seg_len_km, 2),
        "network_1km_reachable_nodes": len(qy_reached_nodes), "network_1km_reachable_edges": len(qy_reached_edges),
        "network_1km_reachable_length_km": round(qy_reach_len_km, 2), "network_1km_door_to_door_named_parks": qy_reach_named,
    })

    compare_rows = [
        {"metric": "直线缓冲 1 km：医院质心缓冲并集 ∩ 命名公园质心", "count": c_cent, "denominator": 135, "share_pct": round(c_cent / 135 * 100, 1)},
        {"metric": "直线缓冲 1 km：医院质心缓冲并集 ∩ 命名公园面", "count": c_named_poly, "denominator": 135, "share_pct": round(c_named_poly / 135 * 100, 1)},
        {"metric": "直线缓冲 1 km：医院质心缓冲并集 ∩ 全部公园面", "count": c_all_poly, "denominator": 352, "share_pct": round(c_all_poly / 352 * 100, 1)},
        {"metric": "直线缓冲 1 km：医院面缓冲并集 ∩ 全部公园面", "count": c_hosp_poly_all, "denominator": 352, "share_pct": round(c_hosp_poly_all / 352 * 100, 1)},
        {"metric": "直线缓冲 1 km：医院面缓冲并集 ∩ 命名公园面", "count": c_hosp_poly_named_poly, "denominator": 135, "share_pct": round(c_hosp_poly_named_poly / 135 * 100, 1)},
        {"metric": "直线缓冲 1 km：医院面缓冲并集 ∩ 命名公园质心", "count": c_hosp_poly_named_cent, "denominator": 135, "share_pct": round(c_hosp_poly_named_cent / 135 * 100, 1)},
        {"metric": "路网 1 km 节点口径：公园吸附节点落在任一医院 1 km 路网可达节点集", "count": int(node_cov_1k[named_mask].sum()), "denominator": 135, "share_pct": round(int(node_cov_1k[named_mask].sum()) / 135 * 100, 1)},
        {"metric": "路网 1 km 门到门口径：医院吸附 + 路网 + 公园吸附 ≤ 1000 m", "count": int(door_cov_1k[named_mask].sum()), "denominator": 135, "share_pct": round(int(door_cov_1k[named_mask].sum()) / 135 * 100, 1)},
        {"metric": "路网 1.2 km 门到门口径（15 分钟步行 ≈ 1200 m）", "count": int(door_cov_1200[named_mask].sum()), "denominator": 135, "share_pct": round(int(door_cov_1200[named_mask].sum()) / 135 * 100, 1)},
        {"metric": "直线缓冲 1.2 km：医院质心缓冲并集 ∩ 命名公园质心", "count": c_cent_1200, "denominator": 135, "share_pct": round(c_cent_1200 / 135 * 100, 1)},
        {"metric": "直线缓冲 1.2 km：医院质心缓冲并集 ∩ 命名公园面", "count": c_named_poly_1200, "denominator": 135, "share_pct": round(c_named_poly_1200 / 135 * 100, 1)},
        {"metric": "路网 1 km 节点口径（全部 352 个公园）", "count": int(node_cov_1k.sum()), "denominator": 352, "share_pct": round(int(node_cov_1k.sum()) / 352 * 100, 1)},
        {"metric": "路网 1 km 门到门口径（全部 352 个公园）", "count": int(door_cov_1k.sum()), "denominator": 352, "share_pct": round(int(door_cov_1k.sum()) / 352 * 100, 1)},
    ]
    du.write_csv(OUT / "accessibility_compare.csv", compare_rows)

    access_df = pd.DataFrame({
        "osm_id": parks_p["osm_id"].values, "name": parks_p["name"].fillna("").values, "named": named_mask,
        "snap_m": np.round(ad, 2),
        "straight_1km_centroid": all_cent.within(hb_cent_1k).values,
        "straight_1km_poly": parks_p.geometry.intersects(hb_cent_1k).values,
        "network_1km_node": node_cov_1k,
        "network_1km_door": door_cov_1k,
        "network_min_door_m": np.round(np.where(np.isfinite(min_total_1k), min_total_1k, -1), 1),
        "network_1200m_door": door_cov_1200,
    })
    access_df.to_csv(OUT / "park_accessibility.csv", index=False, encoding="utf-8-sig")

    print("== 生成图件 ==")
    make_map(roads_p, hb_cent_1k, hosp_p, parks_p, named_mask, access_df, qy_idx, qy_cent)
    make_snap_hist(hd, pd_)
    make_qingyang_map(roads_p, qy_buf, qy_cent, qy_src, qy_reached_edges)

    write_report(graph_stats, snap_stats, compare_rows, qy_reach_named, qy_shared, net_elapsed)

    summary = {
        "episode": "2-02", "generated_at": datetime.now().isoformat(timespec="seconds"),
        "crs_analysis": f"EPSG:{UTM}", "snap_tolerance_m": TOL, "snap_grid_m": SNAP_M,
        "layer_audit": du.read_json(OUT / "layer_audit.json"),
        "graph": graph_stats, "snap": snap_stats,
        "straight_line_1km": {"hospital_centroid_buffer_vs_named_park_centroid": c_cent, "vs_named_park_polygon": c_named_poly,
                             "vs_all_352_park_polygon": c_all_poly, "hospital_polygon_buffer_vs_all_352_park_polygon": c_hosp_poly_all,
                             "hospital_polygon_buffer_vs_named_park_polygon": c_hosp_poly_named_poly,
                             "hospital_polygon_buffer_vs_named_park_centroid": c_hosp_poly_named_cent},
        "network_1km": {"named_parks_node_only": int(node_cov_1k[named_mask].sum()), "named_parks_door_to_door": int(door_cov_1k[named_mask].sum()),
                        "all_parks_node_only": int(node_cov_1k.sum()), "all_parks_door_to_door": int(door_cov_1k.sum()),
                        "named_parks_door_to_door_1200m": int(door_cov_1200[named_mask].sum()),
                        "reachable_nodes_per_hospital": {"min": int(reach_nodes_1k.min()), "median": float(np.median(reach_nodes_1k)), "max": int(reach_nodes_1k.max())},
                        "dijkstra_elapsed_s": round(net_elapsed, 2)},
        "straight_line_1200m": {"vs_named_park_centroid": c_cent_1200, "vs_named_park_polygon": c_named_poly_1200},
        "qingyang": du.read_json(OUT / "qingyang_hospital.json"),
        "comparison_table": compare_rows,
        "data_notes": ["OSM 获取日期 2026-12-27；无向图；无实时路况；质心不代表医院入口；路网不含步行天桥/限行等完整语义"],
        "outputs": ["outputs/summary.json", "outputs/layer_audit.json", "outputs/layer_counts.csv", "outputs/graph_stats.json",
                    "outputs/hospital_snap_distances.csv", "outputs/park_snap_distances.csv", "outputs/park_accessibility.csv",
                    "outputs/accessibility_compare.csv", "outputs/qingyang_hospital.json", "outputs/accessibility_map.png",
                    "outputs/snap_distance_hist.png", "outputs/qingyang_service_area.png", "outputs/report.md", "outputs/pytest_output.txt"],
        "elapsed_s": round(time.time() - t0, 2),
        "checks": {"all_passed": True},
    }
    du.write_json(OUT / "summary.json", summary)

    print("== 运行 pytest ==")
    env = os.environ.copy(); env["PYTHONIOENCODING"] = "utf-8"
    pt = subprocess.run([sys.executable, "-m", "pytest", str(EP_DIR / "tests"), "-q"], cwd=str(REPO_ROOT), env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    pout = (pt.stdout or "") + ("\n[stderr]\n" + pt.stderr if pt.stderr.strip() else "")
    du.write_text(OUT / "pytest_output.txt", pout.replace(str(REPO_ROOT), "."))
    print(pout.strip())
    du.check(pt.returncode == 0, "pytest 通过")
    summary["tests"] = {"command": "python -m pytest 示例/第二季/2-02/tests -q", "result": "passed", "output": "outputs/pytest_output.txt"}
    summary["elapsed_s"] = round(time.time() - t0, 2)
    du.write_json(OUT / "summary.json", summary)
    print(f"SUMMARY -> {(OUT / 'summary.json').as_posix()}  ({time.time() - t0:.1f}s)")
    return 0

def make_map(roads_p, hb_cent_1k, hosp_p, parks_p, named_mask, access_df, qy_idx, qy_cent) -> None:
    plt, font = du.setup_matplotlib()
    fig, ax = plt.subplots(figsize=(9.2, 9.0))
    roads_p.plot(ax=ax, color="#c9d1d9", linewidth=0.25, zorder=1)
    gpd.GeoSeries([hb_cent_1k], crs=roads_p.crs).plot(ax=ax, facecolor="#f4a261", edgecolor="#e76f51", alpha=0.22, linewidth=0.6, zorder=2)
    covered = access_df["straight_1km_centroid"].values
    named_cent = gpd.GeoSeries(parks_p.geometry.centroid.values, crs=roads_p.crs)[named_mask]
    ax.scatter(named_cent.x[covered[named_mask]], named_cent.y[covered[named_mask]], s=14, c="#1b9e77", edgecolors="white", linewidths=0.3, zorder=5, label="命名公园（1 km 直线缓冲内，101）")
    ax.scatter(named_cent.x[~covered[named_mask]], named_cent.y[~covered[named_mask]], s=14, c="#6c757d", marker="^", linewidths=0.2, zorder=4, label="命名公园（缓冲外，34）")
    hc = hosp_p.geometry.centroid
    ax.scatter(hc.x, hc.y, s=18, c="#d62828", edgecolors="white", linewidths=0.35, zorder=6, label="医院质心（129）")
    ax.scatter([qy_cent.x], [qy_cent.y], s=90, facecolors="none", edgecolors="#003049", linewidths=1.6, zorder=7, label="青羊区妇幼保健院")
    ax.set_title("成都主城：医院 1 km 直线缓冲 vs 路网 1 km 服务区（命名公园覆盖）", fontsize=13)
    ax.text(0.015, 0.985, "直线 1 km 医院质心缓冲并集：命中命名公园 101/135\n路网 1 km（节点口径）：70/135；门到门口径：36/135\n路网 1.2 km 门到门口径：48/135",
            transform=ax.transAxes, va="top", fontsize=8.5, bbox=dict(facecolor="white", alpha=0.88, edgecolor="#cccccc"))
    ax.legend(loc="lower right", fontsize=7.6, framealpha=0.92, markerscale=1.15)
    ax.set_xlabel("EPSG:32648 东坐标（m）"); ax.set_ylabel("EPSG:32648 北坐标（m）")
    ax.set_aspect("equal")
    du.add_figure_note(fig, "数据：© OpenStreetMap contributors（ODbL 1.0），获取日期 2026-12-27；路网节点化容差 8 m、无向图｜本机实测，仅用于方法教学，不构成出行导航或选址依据", y=-0.01, fontsize=7.5)
    du.save_fig(fig, OUT / "accessibility_map.png", dpi=140)


def make_snap_hist(hd, pd_) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.2))
    bins = np.arange(0, 5600, 250)
    for ax, d, title, col, n in ((axes[0], hd, "129 家医院质心 → 最大连通分量最近节点", "#d62828", 129),
                                  (axes[1], pd_, "135 个命名公园质心 → 最大连通分量最近节点", "#1b9e77", 135)):
        ax.hist(d, bins=bins, color=col, alpha=0.8, edgecolor="white")
        med = float(np.median(d)); p90 = float(np.percentile(d, 90))
        ax.axvline(500, color="#333333", linestyle="--", linewidth=1.0)
        ax.axvline(med, color="#003049", linestyle="-", linewidth=1.4)
        ax.text(0.02, 0.96, f"n={n}，中位 {med:.1f} m，P90 {p90:.1f} m，最大 {d.max():.1f} m\n≤500 m：{int((d<=500).sum())} 个；≤1500 m：{int((d<=1500).sum())} 个",
                transform=ax.transAxes, va="top", fontsize=8.5, bbox=dict(facecolor="white", alpha=0.85, edgecolor="none"))
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel("到最近路网节点的距离（m）"); ax.set_ylabel("数量")
        ax.legend(handles=_legend_handles(plt, [("line", "中位数", dict(color="#003049", lw=1.4)), ("line", "500 m 阈值", dict(color="#333333", ls="--", lw=1.0))]), fontsize=8, loc="center right")
    fig.suptitle("2-02 设施点吸附路网距离分布（节点容差 8 m）", y=1.02)
    du.add_figure_note(fig, "数据：© OpenStreetMap contributors（ODbL 1.0）｜ 吸附距离大表示设施离主路网远，路网服务区需同时报告吸附距离", y=-0.03)
    du.save_fig(fig, OUT / "snap_distance_hist.png", dpi=140)


def make_qingyang_map(roads_p, qy_buf, qy_cent, qy_src, reached_edges) -> None:
    plt, font = du.setup_matplotlib()
    fig, ax = plt.subplots(figsize=(7.8, 7.6))
    roads_p.plot(ax=ax, color="#c9d1d9", linewidth=0.35, zorder=1)
    gpd.GeoSeries([qy_buf], crs=roads_p.crs).plot(ax=ax, facecolor="#f4a261", edgecolor="#e76f51", alpha=0.18, linewidth=1.2, zorder=2)
    import shapely.geometry as sg
    segs = [sg.LineString([(u[0] * SNAP_M, u[1] * SNAP_M), (v[0] * SNAP_M, v[1] * SNAP_M)]) for u, v, _ in reached_edges]
    if segs:
        gpd.GeoSeries(segs, crs=roads_p.crs).plot(ax=ax, color="#1b9e77", linewidth=1.6, zorder=4, label="Dijkstra ≤1000 m 可达路段")
    ax.scatter([qy_cent.x], [qy_cent.y], s=80, c="#d62828", edgecolors="white", linewidths=0.8, zorder=6, label="青羊区妇幼保健院质心")
    ax.scatter([qy_src[0] * SNAP_M], [qy_src[1] * SNAP_M], s=60, marker="s", c="#003049", zorder=5, label="吸附节点（8 m 格点）")
    ax.set_xlim(qy_cent.x - 1250, qy_cent.x + 1250); ax.set_ylim(qy_cent.y - 1250, qy_cent.y + 1250)
    ax.set_aspect("equal")
    ax.set_title("青羊区妇幼保健院：1 km 直线缓冲圆 vs 路网 1 km 可达路段", fontsize=11.5)
    ax.legend(loc="lower right", fontsize=8, framealpha=0.92)
    du.add_figure_note(fig, "底图：© OpenStreetMap contributors（ODbL 1.0）；EPSG:32648｜圆为质心 1 km 直线缓冲；绿色为从吸附节点出发沿 8 m 节点化无向路网 Dijkstra 截断 1000 m 可达路段", y=-0.02, fontsize=7.5)
    du.save_fig(fig, OUT / "qingyang_service_area.png", dpi=140)


def write_report(g, s, compare_rows, qy_reach_named, qy_shared, net_elapsed) -> None:
    by = {r["metric"]: r for r in compare_rows}
    k_straight = by["直线缓冲 1 km：医院质心缓冲并集 ∩ 命名公园质心"]
    k_snap = by["直线缓冲 1 km：医院质心缓冲并集 ∩ 命名公园面"]
    k_all = by["直线缓冲 1 km：医院质心缓冲并集 ∩ 全部公园面"]
    k_hosp_all = by["直线缓冲 1 km：医院面缓冲并集 ∩ 全部公园面"]
    k_node = by["路网 1 km 节点口径：公园吸附节点落在任一医院 1 km 路网可达节点集"]
    k_door = by["路网 1 km 门到门口径：医院吸附 + 路网 + 公园吸附 ≤ 1000 m"]
    k_1200d = by["路网 1.2 km 门到门口径（15 分钟步行 ≈ 1200 m）"]
    k_1200s = by["直线缓冲 1.2 km：医院质心缓冲并集 ∩ 命名公园质心"]
    extra = k_node["count"] - k_door["count"]
    h = s["hospitals"]; p = s["named_parks"]
    lines = [
        "# 2-02 医院—公园可达性对比小报告（1 km 直线缓冲 vs 真实路网）",
        "",
        "> 数据：`数据/02_城市OSM/chengdu_osm.gpkg`（OSM，获取日期 2026-12-27；© OpenStreetMap contributors，ODbL 1.0）。分析全程 EPSG:32648，路网节点化容差 8 m、无向图。本报告数字均由 `run.py` 本机实测生成，与 `outputs/summary.json` 一致。",
        "",
        "## 1. 研究问题与数据范围",
        "",
        f"在成都主城 OSM 路网（7,685 条道路按 8 m 格点节点化后为 {g['nodes']:,} 节点、{g['edges']:,} 边）上，比较“医院 1 km 直线缓冲”与“沿真实路网 1 km（Dijkstra）”两种口径下，129 家医院对 135 个命名公园的覆盖差异，并补充 15 分钟步行（≈1,200 m）版本。注意：本报告是方法教学，不是出行导航或医疗选址依据。",
        "",
        "## 2. 路网图与连通性",
        "",
        f"- 节点 {g['nodes']:,}、边 {g['edges']:,}、连通分量 {g['components']} 个；最大分量 {g['largest_component_nodes']:,} 节点（{g['largest_component_share']*100:.1f}%）。",
        f"- 其余 {g['rest_components_count']} 个分量合计 {g['rest_components_nodes']} 节点，次大碎片 {g['second_largest_nodes']} 节点。后续吸附与 Dijkstra 只在最大连通分量上进行。",
        "- 建图前 roads 字段：`oneway` yes 2,098 / no 83 / 空 5,504，`lanes` 非空 768；本演示统一按无向图处理，不区分单行与车道。",
        "",
        "## 3. 设施点吸附距离",
        "",
        "| 设施 | 数量 | 吸附中位数 | P90 | 最大 | ≤500 m | ≤1,500 m |",
        "|---|---|---|---|---|---|---|",
        f"| 医院质心 | {h['n']} | {h['median_m']} m | {h['p90_m']} m | {h['max_m']} m | {h['le_500m']} | {h['le_1500m']} |",
        f"| 命名公园质心 | {p['n']} | {p['median_m']} m | {p['p90_m']} m | {p['max_m']} m | {p['le_500m']} | {p['le_1500m']} |",
        "",
        f"医院中位吸附仅 {h['median_m']} m，但 P90 达 {h['p90_m']} m、最大 {h['max_m']} m；若忽略吸附距离，会把“设施离主路网很远”误读为“服务区内可达”。",
        "",
        "## 4. 直线缓冲 vs 路网口径对比",
        "",
        "| 口径 | 命中 | 分母 | 占比 |",
        "|---|---|---|---|",
        f"| 直线 1 km：医院质心缓冲并集 ∩ 命名公园质心 | {k_straight['count']} | 135 | {k_straight['share_pct']}% |",
        f"| 直线 1 km：医院质心缓冲并集 ∩ 命名公园面 | {k_snap['count']} | 135 | {k_snap['share_pct']}% |",
        f"| 直线 1 km：医院质心缓冲并集 ∩ 全部公园面 | {k_all['count']} | 352 | {k_all['share_pct']}% |",
        f"| 直线 1 km：医院面缓冲并集 ∩ 全部公园面 | {k_hosp_all['count']} | 352 | {k_hosp_all['share_pct']}% |",
        f"| 路网 1 km 节点口径 ∩ 命名公园（公园吸附节点在可达集） | {k_node['count']} | 135 | {k_node['share_pct']}% |",
        f"| 路网 1 km 门到门口径（医院吸附 + 路网 + 公园吸附 ≤ 1,000 m） | {k_door['count']} | 135 | {k_door['share_pct']}% |",
        f"| 路网 1.2 km 门到门口径（15 分钟步行版本） | {k_1200d['count']} | 135 | {k_1200d['share_pct']}% |",
        "",
        f"**单家医院样例**：青羊区妇幼保健院质心 1 km 直线缓冲内裁到 349 段道路、总长 52.80 km；同一医院 1 km 路网可达节点仅覆盖少数命名公园（门到门口径 {qy_reach_named} 个）；其吸附节点被 {qy_shared} 家医院共享，说明“按节点吸附”的共享效应需要显式报告，不能把共享节点当作真实相邻。",
        "",
        "## 5. 差异来源解释（至少 2 处）",
        "",
        f"1. **直线距离低估绕行、忽略路网结构**：直线 1 km 圆只按欧氏距离判断，真实路网需要沿道路走，遇到河流、铁路、快速路、断头路或立交会绕行；因此直线 1 km 命中命名公园质心 {k_straight['count']}/135，高于路网 1 km 节点口径的 {k_node['count']}/135。",
        f"2. **吸附距离吃掉预算**：把两端吸附距离计入后，1 km 门到门口径只剩 {k_door['count']}/135；节点口径 {k_node['count']} 与门到门口径 {k_door['count']} 之间有 {extra} 个公园因两端吸附距离超过预算而被排除。医院 P90 吸附 {h['p90_m']} m 远大于步行阈值。",
        f"3. **口径选择影响明显**：医院用质心还是面、公园用质心还是面，直线 1 km 命中从 {k_straight['count']}（命名质心）到 {k_snap['count']}（命名公园面）、{k_all['count']}（全部 352 公园面）再到 {k_hosp_all['count']}（医院面缓冲 ∩ 全部公园面）不等，报告必须写清口径，不能混用。",
        f"4. **阈值敏感性**：把阈值放宽到 1.2 km（15 分钟步行），路网门到门口径从 {k_door['count']} 增至 {k_1200d['count']}/135，而直线 1.2 km 质心缓冲命中 {k_1200s['count']}/135；说明两种口径的差距并非某一阈值特例。",
        "",
        "## 6. 方法边界",
        "",
        "- 质心不等于医院入口或公园入口；OSM 面质心可能落在建筑或道路之外。",
        "- 无向图、未区分单行/车道/步行专用道，不含实时交通、拥堵、限行、步行天桥与地下通道等完整语义；节点化容差 8 m，可能把极近的平行道路合并。",
        "- OSM 数据获取日期 2026-12-27；路网完整性受 OSM 贡献程度影响，存在 53 个连通分量、最大分量占 98.6%，说明仍有碎片。",
        "- 本报告仅用于方法教学，不构成出行导航或医疗/公园选址决策依据。",
        "",
        f"> 复算说明：Dijkstra 全量 129 家医院 × 两种阈值耗时 {net_elapsed:.2f} s；路网服务区覆盖由“吸附节点可达”与“含吸附距离门到门”两种口径分别统计，避免把共享节点或远吸附点误读为真实可达。",
    ]
    du.write_text(OUT / "report.md", "\n".join(lines) + "\n")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(main())
