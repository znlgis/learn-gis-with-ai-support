# -*- coding: utf-8 -*-
"""2-02 可选对照（环境前提，未在本机实跑）：OSMnx 步行路网。

本机未安装 osmnx；本脚本仅供预演环境在安装 osmnx 后手动运行，
结果不参与 outputs/ 生成，也不在 run.py 中调用。

用法（预演环境）：
    pip install osmnx
    python 示例/第二季/2-02/osmnx_optional_preview.py --out 示例/第二季/2-02/outputs/osmnx_preview.json

提醒：
- 需联网下载 OSM 数据；bbox 顺序为 (north, south, east, west) = (30.76, 30.60, 104.14, 103.97)。
- 文案要求 network_type='walk'；得到 MultiDiGraph 后检查 crs 已投影，并与本示例自建图
  （30,274 节点 / 35,226 边 / 53 分量）对照节点、边、连通性量级，不可直接等同。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="outputs/osmnx_preview.json")
    args = ap.parse_args()
    try:
        import osmnx as ox
    except Exception as exc:  # noqa: BLE001
        print("OSMnx 未安装（环境前提，未在本机实跑）:", exc)
        return 2
    G = ox.graph_from_bbox(30.76, 30.60, 104.14, 103.97, network_type="walk")
    try:
        G = ox.project_graph(G)
    except Exception:  # noqa: BLE001
        pass
    stats = ox.basic_stats(G)
    payload = {"crs": str(G.graph.get("crs")), "nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
               "basic_stats": {k: (float(v) if isinstance(v, (int, float)) else str(v)) for k, v in stats.items()}}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
