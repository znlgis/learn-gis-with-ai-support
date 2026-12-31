# 步骤 6（环境前提）｜OSMnx 路网分析与 QGIS 交互出图预演说明

> 环境前提，未在本机实跑：本机未安装 osmnx，也未安装 QGIS GUI。以下命令与步骤需在装有对应工具的环境预演；本集步骤 1–5 已在本机实跑，直线缓冲指标见 outputs/reach_metrics.json。

## 1. OSMnx 路网服务区（对照直线缓冲）

1. 安装（目标环境）：`pip install osmnx`（osmnx 2.x 需 Python 3.10+，依赖 networkx/geopandas/shapely）。
2. 输入：`数据/02_城市OSM/roads_major.geojson`（2081 条主干道）或 `chengdu_osm.gpkg` 的 `roads`（7685 条）。注意：课程只有主要道路子集，不是完整步行路网；如需真实步行分析，应通过 OSMnx 下载研究区完整路网（需联网，且应缓存）。
3. 建图要点：
   - 先 `to_crs(32648)` 再 `osmnx.graph_from_gdfs` / 或下载后 `ox.project_graph(G, to_crs=32648)`，保证边长单位为米。
   - 用 `ox.add_edge_lengths(G)`、`ox.basic_stats(G)` 检查连通分量、孤立节点、单行与限速缺失；处理最大强连通分量（`ox.truncate.largest_component` / `nx.strongly_connected_components`）。
   - 直线缓冲忽略了河流、铁路、快速路阻隔；路网分析需保留 `highway` 类型与步行可用边（去掉 motorway 等）。
4. 服务区：
   ```python
   # 示例（目标环境，未在本机执行）
   from shapely.geometry import Point
   G = ox.project_graph(G_ll, to_crs='EPSG:32648')
   G = ox.add_edge_lengths(G)
   # 对每个医院代表点找最近节点
   nodes = ox.distance.nearest_nodes(G, X=hospitals_utm.geometry.x, Y=hospitals_utm.geometry.y)
   # 1000 m 截断的服务区子图
   sub = ox.truncate.truncate_graph_dist(G, source=nodes[0], max_dist=1000, weight='length')
   # 生成服务区面：ox.utils_geo / 或对子图边做缓冲并集作为近似
   ```
5. 与直线缓冲对照：分别汇总 1000 m 路网服务区的覆盖医院/POI/高校数与面积，与 `outputs/comparison_500_vs_1000.csv` 的直线结果并列；**不要**把未实跑的路网数字写进本机报告。参考脚本：`pipeline/osmnx_reference.py`（缺 osmnx 时优雅提示并返回 2）。

## 2. QGIS 交互出图（可选）

1. 加载 `数据/02_城市OSM/chengdu_osm.gpkg` 的 parks/hospitals/pois/universities 与 `s2_l2a_20230903_stack.tif`。
2. 建缓冲区：处理工具箱 → 矢量几何 → 缓冲区（Buffer），输入 `parks`，距离 1000，**先重投影到 EPSG:32648**（或对图层导出 32648 副本），段数 8–12；得到 352 个缓冲面。
3. 并集：处理工具箱 → 矢量几何 → 融合（Dissolve），对缓冲面做融合，得到并集并量面积；或 `Vector geometry → Union` 后融合。
4. 叠置：把并集、公园、医院、POI、道路叠在一起；符号化：并集浅蓝半透明、公园绿、医院红点、POI 灰小点、道路浅灰细线；加图例、比例尺（10 km）、指北针、来源“© OpenStreetMap contributors（ODbL 1.0）”与“直线缓冲非路网可达性”说明。
5. 用“按位置选择”选医院/高校（代表点）与 POI，核对数量应与 `outputs/reach_metrics.json` 一致：医院 107、POI 6921、高校 28；不要用 4326 图层直接做 1000 m 缓冲。
6. 常见错误：忘记重投影导致 1000 度缓冲；把缓冲面积求和 1385.07 km² 当并集覆盖；对点用 intersects 后与面对面 intersects 数量混比；把直线缓冲称作“步行可达”。

## 3. 与 2-02 的衔接

本集只做直线近似并明确标注“非路网可达性”；第二季 2-02 会在真实路网上做 1 km/15 分钟步行服务区对照，并讨论单行、连通性与吸附误差。
