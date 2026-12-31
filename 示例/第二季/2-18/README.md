# 2-18｜开发最小栈与空间算法：Python/JS/Git、索引、拓扑、最短路

- 对应视频文案：[2-18 开发最小栈与空间算法](../../../视频文案/第二季/2-18_开发最小栈与空间算法.md)
- 演示入口：`python 示例/第二季/2-18/run.py`（从仓库根执行；支持任意 cwd）
- 测试入口：`cd 示例/第二季/2-18 && python -m unittest discover -s tests -v`（14 项，本机约 4.4 秒）
- 本机实测状态：**已实跑通过**（Python 3.12.16 + GDAL 3.13.4 + shapely 2.2.0，约 15.5 秒，退出码 0）
- 外部预演项（**环境前提，未在本机实跑**）：PostGIS GiST / R-tree 扩展性能对照（本机未安装 PostGIS 服务端；本示例为纯 Python 教学实现，不等价于 PostGIS GiST）

## 这一集演示什么

不依赖任何空间数据库，用 Python 标准库 + 真实课程数据把“空间算法最小栈”跑通并做对拍：① 对 66,453 个地震点实现均匀网格、packed R-tree、shapely STRtree，与暴力查询三方对拍（bbox 命中 14 条）；② 把 7,685 条成都道路展开为无向图，用并查集统计 32,431 节点、37,199 边、57 个连通分量与 98.3% 的最大分量；③ 用 Dijkstra 计算天府广场→四川大学望江校区的路网最短路（4,299.7 m、86 段边）并对比直线 3,456.3 m；④ 对 352 个公园两两复核 MBR 相交与真实相交（101 / 11 / 90 对假阳性）；⑤ 提供 14 项 unittest 对拍测试与真实路网/MBR 图。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认环境与数据 | 读取 earthquakes 66,453 点（EPSG:4326）与 roads 7,685 条 LineString；以数据实际读取结果断言规模与几何类型 | 入口日志；`outputs/summary.json` 的 data 段 |
| 步骤 2：网格索引与暴力对拍 | `gis_algo/grid_index.py`（math.floor 处理负坐标、闭区间过滤）；cell=1.0° 得 5,432 格；合成点（含负坐标/边界/重复点）与真实点集均与暴力对拍 | bbox 命中 14 条、一致=True；`outputs/benchmark_results.csv`、`tests/test_algorithms.py` |
| 步骤 3：packed R-tree | `gis_algo/packed_rtree.py`（M=32 批量 STR 风格打包，只读查询）；与暴力、shapely STRtree 三方一致；Python 标准库实现 | 命中 14 条、一致=True；`outputs/benchmark_results.csv`；计时见报告（非性能承诺） |
| 步骤 4：项目骨架、Git 与对拍测试 | `gis_algo/` 包 + `tests/test_algorithms.py`（标准库 unittest）；Git 历史由根代理统一提交 | 14 项测试全部通过；`outputs/unittest_log.txt` |
| 步骤 5：并查集统计路网连通性 | `gis_algo/geo.py` 读取 LineString 相邻顶点建无向图；`gis_algo/graph.py` 并查集；不做节点吸附 | 32,431 节点、37,199 边、1,874.0 km、57 分量、最大 31,869（98.3%）、单点分量 33 个 |
| 步骤 6：Dijkstra 最短路与直线对比 | 二叉堆 Dijkstra（haversine 边权，R=6,371,008.8 m）；主对坐标取自文案；其余三对用公开地图近似坐标；东站吸附偏移实测 | 主对 4,299.7 m / 86 段 / 直线 3,456.3 m / 比值 1.24；东站吸附偏移 1,957.2 m；`outputs/dijkstra_pairs.csv`、`outputs/route_map.png`、`outputs/dijkstra_pairs.png` |
| 步骤 7：MBR 假阳性复核（shapely 对照） | 352 个公园两两判断 MBR 是否相交、shapely `intersects` 是否成立；假阳性 = MBR 相交但本体不相交；列出全部 90 对与 11 对真实相交 | MBR 101 对、真实 11 对、假阳性 90 对；“后子门游园 × 成都东华门遗址公园(外场遗址区)”“东郊记忆 × 无名公园”均在列；`outputs/mbr_false_positive.csv`、`outputs/mbr_true_intersections.csv`、`outputs/mbr_false_positive.png` |

## 运行方式

```powershell
python 示例/第二季/2-18/run.py
cd 示例/第二季/2-18; python -m unittest discover -s tests -v
```

- 依赖：Python 3.12、GDAL/osgeo（读 GPKG）、geopandas + shapely 2.2（仅 STRtree 与精确相交对照）、numpy、matplotlib；不联网；约 16 秒（其中 unittest 约 4.4 秒）。
- 核心算法不依赖 SciPy/PostGIS/pytest：网格、packed R-tree、haversine、并查集、Dijkstra 均为标准库实现；测试使用标准库 unittest。
- 只读取 `数据/`，只写本集 `outputs/`；含固定随机种子的合成测试（random.Random(20261230)）。

## 实测结果

- **地震点索引**：66,453 点；网格 5,432 格；bbox (102.5, 29.5, 105.0, 31.5) 暴力/网格/packed R-tree/shapely STRtree 均命中 **14 条**且排序后完全一致；全球 bbox 均为 66,453 条。
- **路网连通性**：7,685 条线 → **32,431** 节点、**37,199** 无向边、总长 **1,874.0 km**（haversine）；**57** 个连通分量，最大 **31,869** 节点（**98.3%**），单节点分量 33 个。
- **Dijkstra 主对**（文案给定坐标）：天府广场附近 → 四川大学望江校区附近，路网 **4,299.7 m**、**86** 段边、直线 **3,456.3 m**、比值 **1.24**；路径边权和独立复算与 Dijkstra 距离一致（误差 <1e-6），路径相邻节点均直接相邻。
- **Dijkstra 其余三对**（公开地图近似坐标，文案未公开手选坐标）：天府广场→春熙路 路网 1,761.7 m / 直线 1,409.3 m / 比值 1.25；春熙路→华西医院 3,896.8 m / 2,069.9 m / 1.88；天府广场→火车北站 5,068.0 m / 4,485.9 m / 1.13（文案参考路网 1,852.1 / 5,256.4 / 5,068.0 m、直线 1,467.7 / 4,196.3 / 4,488.4 m；北站路网值一致，其余因坐标选择不同而有差异）。
- **东站吸附偏移**：成都东站近似坐标 (104.1410, 30.6300) 的最近路网节点偏移 **1,957.2 m**（约 1.96 km），与文案提示一致，未纳入主对比。
- **MBR 复核**：352 个公园两两组合，**MBR 相交 101 对**、**真实相交 11 对**、**假阳性 90 对**；示例假阳性“后子门游园 × 成都东华门遗址公园(外场遗址区)”与“东郊记忆 × 无名公园面”均在清单中；对假阳性对验证“外接矩形相交、本体不相交”。
- **unittest**：**14 项**全部通过（合成点索引、真实索引、图统计、并查集、主对数值与路径合法性、三对历史路线合法性与路网≥直线、MBR 计数与暴力一致、示例假阳性存在）。
- **计时（单机中位，仅教学参考）**：暴力 bbox 约 6 ms；网格构建约 27 ms、查询约 0.1 ms；packed R-tree 构建约 40–60 ms、查询约 3–5 ms；shapely STRtree 构建约 300 ms、查询约 0.3 ms（具体每次运行有波动，写入 summary/CSV）。

## 产物清单

- `outputs/summary.json`：全部实测数字、索引计时、连通性、最短路、MBR 统计、测试数、检查项与耗时。
- `outputs/benchmark_results.csv`：暴力/网格/packed R-tree/STRtree 的构建/查询中位耗时、命中数与一致性。
- `outputs/dijkstra_pairs.csv`：四对地点的坐标、吸附偏移、路网/直线距离、比值、边数、坐标来源与讲稿参考值。
- `outputs/mbr_false_positive.csv`：90 对假阳性的索引、名称、近似面积、MBR 交叠面积与 `exact_intersects=False`（面积按度²×1e10 粗估，仅供量级参考）。
- `outputs/mbr_true_intersections.csv`：11 对真实相交的公园索引与名称。
- `outputs/unittest_log.txt`：`unittest discover -s tests -v` 的完整输出（14 项 OK）。
- `outputs/route_map.png`：真实成都路网上高亮主对 Dijkstra 路径（86 段）与直线对比（4,299.7 m vs 3,456.3 m，比值 1.24）。
- `outputs/dijkstra_pairs.png`：四对地点路网 vs 直线距离柱状图（注明主对与近似坐标差异）。
- `outputs/mbr_false_positive.png`：两对典型 MBR 假阳性的真实多边形与外接矩形示意。
- `outputs/report.md`：完整实测报告（口径、表格、测试、边界）。
- `outputs/ai_audit.md`：AI 审计与“AI 优化错误被对拍抓回”的案例记录。
- 代码：`run.py`、`gis_algo/__init__.py`、`gis_algo/geo.py`、`gis_algo/grid_index.py`、`gis_algo/packed_rtree.py`、`gis_algo/graph.py`、`gis_algo/mbr.py`、`tests/test_algorithms.py`。

## 数据、许可与边界

- 使用数据：`数据/02_城市OSM/chengdu_osm.gpkg`（roads、parks）、`数据/02_城市OSM/parks.geojson`、`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（earthquakes）。
- 许可与署名：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27，见 `数据/许可/OSM_ODbL_notice.txt`）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT 获取，见 `数据/许可/USGS_earthquake_notice.txt`）。
- 边界：计时为单机教学实测，不作为性能承诺；简化 packed R-tree 仅支持批量装载 + 只读查询，不支持动态插入/删除，**不等价于 PostGIS GiST**；shapely STRtree 仅作独立对照；路网未做节点吸附/线段打断，57 个分量与 98.3% 最大分量是该口径的结果；路网距离为 haversine 球面距离（R=6,371,008.8 m），不是投影欧氏距离或导航时间；其余三对坐标采用公开地图近似坐标，与讲稿数字的差异已如实标注；东站偏移点不纳入主对比；仅用于教学演示，不作为导航或工程依据。

## 外部环境与预演说明

- 本集核心算法与测试全部在本机实跑，不依赖 PostGIS、R-tree 扩展或 pytest。
- **环境前提，未在本机实跑**：PostGIS GiST / R-tree 扩展的性能对照（本机未安装 PostgreSQL/PostGIS 服务端）；报告的计时只反映本示例的 Python 实现，不声称与 GiST 等价。若要在预演环境做数据库对照，可把 66,453 个地震点导入 PostGIS 建 GiST 索引，比较 `ST_Within` / `&&` 查询计划与耗时，并保留 `EXPLAIN (ANALYZE, BUFFERS)` 输出。

## 作业与自检

- 作业 `gis-algo-lab` 要求的网格索引 + packed R-tree 对拍测试、成都路网并查集连通性统计、Dijkstra 至少 3 对地点对比（本示例给出 4 对）、可选 POI 最近公园、AI 审计均具备；源码可整体作为作业仓库骨架。
- 自检命令：`python 示例/第二季/2-18/run.py`，末尾应打印 `OK: pts=66453 hits=14 nodes=32431 comps=57 largest=31869 (98.3%) km=1874.0 route=4299.7m/86edges straight=3456.3m mbr=101/11/90 tests=14`；测试命令：`cd 示例/第二季/2-18 && python -m unittest discover -s tests -v`。
- 结构校验：`python 示例/verify_examples.py --ep 2-18`。
