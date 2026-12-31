# 1-06｜PostGIS 第一次跑通：10 条 SQL 解决空间问题

- 对应视频文案：[1-06_PostGIS与空间SQL.md](../../../视频文案/第一季/1-06_PostGIS与空间SQL.md)
- 演示入口：`python 示例/第一季/1-06/run.py`（仓库根目录执行，约 3–4 秒）
- 本机实测状态：**已在本地运行并通过全部 11 项断言**；PostGIS 服务端未实跑（环境前提，见下）
- 外部预演项：Docker、PostGIS 16-3.4 容器、`ogr2ogr` 导入、`psql`、`EXPLAIN (ANALYZE, BUFFERS)`、GiST 索引前后耗时

## 这一集演示什么

用 10 条空间 SQL 回答 10 个关于成都与全球地震目录的问题：总量、属性过滤、S2 影像外框范围查询、米制邻近、最近邻、聚合、1 km 缓冲并集、空间连接、年计数与索引执行计划。
本机没有 Docker 与 PostGIS 服务端，因此 `run.py` 用 geopandas/Shapely 对每条 SQL 的预期结果做**独立复算**并逐项断言；同时把目标环境可直接执行的 SQL、docker-compose、导入与验证命令保存在 `sql/` 与 `ops/`，拿到 PostGIS 环境即可预演。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1（需预演）：启动 PostGIS 容器 | `ops/docker-compose.yml`（postgis/postgis:16-3.4，仅监听 127.0.0.1，口令走环境变量）+ `ops/README.md`；**未在本机实跑** | `ops/docker-compose.yml`、`ops/README.md` |
| 步骤 2（需预演）：导入 GeoPackage | `ops/README.md` 给出 `ogr2ogr` 两条导入命令与建表口径；**未在本机实跑** | `outputs/unverified_external_note.md` |
| 步骤 3（需预演）：最快跑通一条 SQL | `ops/README.md` 提供 `psql` 验证；本机等价实现统计各图层行数 | `outputs/sql_results.csv` 第 1 行 |
| 步骤 4（本机独立验证）：核心行数核对 | `run.py` 读取真实 GPKG 复算 4 张表行数、过滤计数、S2 外框范围、年计数并断言 | `outputs/sql_results.csv`、`outputs/eq_year_counts.csv`、`outputs/summary.json` |
| 步骤 5（本机独立验证）：华西医院 500 m POI 与 1 km 缓冲 | `run.py` 转 EPSG:32648 复算：500 m 内 POI 21、1 km 内公园 8、医院 8；并集 246.51 km²、覆盖 107/6921/28 | `outputs/huaxi_500m_map.png`、`outputs/buffer_union_map.png`、`outputs/summary.json` |
| 步骤 6（需预演）：10 条 SQL 清单 | `sql/10_queries.sql`（10 条可执行 SQL，行内注释为独立验证值）；本机复算结果落表 | `sql/10_queries.sql`、`outputs/sql_results.csv`、`outputs/hospital_top_parks_1km.csv` |
| 步骤 7（需预演）：索引前后对比 | `sql/20_index_explain.sql`（GiST 索引 + `EXPLAIN (ANALYZE, BUFFERS)` 前后对比模板）；**未在本机实跑，不伪造耗时** | `sql/20_index_explain.sql`、`outputs/unverified_external_note.md` |

## 运行方式

```powershell
# 在仓库根目录；非交互，无需联网
python 示例/第一季/1-06/run.py
```

- 依赖：Python 3.12、geopandas、Shapely、pyogrio、GDAL/osgeo、matplotlib、pandas。
- 耗时：本机约 3–4 秒；固定随机种子 2026；输出只写到本集 `outputs/`。
- 自检：运行日志逐条打印 `[CHECK] PASS`，最终退出码 0；也可查看 `outputs/summary.json` 的 `checks_passed`。

## 实测结果

- 总量：`parks=352`、`hospitals=129`、`pois=6942`、`eq=66453`（`water=160` 仅用于覆盖对照）。
- 属性过滤：急诊 `emergency='yes'` 16 家；公园 `area_m2>100000` 26 个；名称含“公园” 80 个。
- S2 外框（SQL 中四舍五入的 `ST_MakeEnvelope(103.8787,30.6100,104.0511,30.7250,4326)`）：`parks` 相交 153、`hospitals` 相交 48、`pois` 落入 2175。说明：实际栅格范围约 103.8787–104.0511°E、30.6086–30.7264°N，用实际栅格范围会得到 `pois` 2191；本示例与文案一致采用 SQL 外框口径，差异已在 `summary.json` 的 `actual_raster_extent_epsg4326` 记录。
- 华西医院（面 `representative_point` 为圆心，EPSG:32648）：500 m 内 POI **21** 个；1 km 内公园 **8** 个、医院 **8** 家。
- 1 km 缓冲：并集面积 **246.51 km²**；逐个求和 **1385.07 km²**（重叠被重复计算，故不可用求和代替并集）；医院落入并集 107/129（82.9%）、POI 6921/6942（99.7%）、高校 28/37（75.7%）；并集内水体 220.19 km² 量级仅作参考（见 `summary.json`）。
- 医院到最近公园（医院代表点到公园面距离）：中位数 **397.5 m**、最远 **5096.6 m**；≤500 m 84 家、≤1000 m 107 家，与文案一致；该口径与“面到面距离”不同（后者为中位数 350.5 m、≤500 m 89 家、≤1000 m 108 家），README 与 `summary.json` 均写明。
- 每院 1 km 内公园数（面到面 `ST_DWithin` 口径）：最多 12 个（成都市第七人民医院）；文案的 14 个来自另一几何口径，本示例不硬凑。Top 10 见 `outputs/hospital_top_parks_1km.csv`。
- 地震：M≥6 **1237**、M≥7 **128**、深度 <10 km **1937**；最近邻约 **49.34 km**，`43 km SSE of Deyang, China`、M4.8、2020 年、深度 10.04 km；年计数 2015:7121、2016:7423、2017:6356、2018:7484、2019:7188、2020:6493、2021:8936、2022:7765、2023:7546、2024:141。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 关键数字、环境、口径说明与自检结论 |
| `outputs/sql_results.csv` | 10 条 SQL 的逻辑、本机复算结果与对应的 PostGIS 构造 |
| `outputs/eq_year_counts.csv` | 地震 2015–2024 年计数 |
| `outputs/hospital_top_parks_1km.csv` | 每院 1 km 内公园数 Top 10 |
| `outputs/buffer_union_map.png` | 公园 1 km 缓冲并集与医院分布（EPSG:32648，含图例、面积注记、OSM 署名与“非 PostGIS 实跑”说明） |
| `outputs/huaxi_500m_map.png` | 华西医院 500 m 内 POI 与餐饮分类（含图例、口径注记、OSM 署名） |
| `outputs/unverified_external_note.md` | 未实跑外部项与回填说明 |
| `sql/10_queries.sql` | 10 条目标 PostGIS SQL（预演环境用） |
| `sql/20_index_explain.sql` | GiST 索引与 `EXPLAIN` 对比脚本（预演环境用） |
| `ops/docker-compose.yml`、`ops/README.md` | 容器编排与导入/验证步骤（预演环境用） |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`：© OpenStreetMap contributors，ODbL 1.0（见 `数据/许可/OSM_ODbL_notice.txt`）。
- `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`：USGS 地震目录（ANSS ComCat），公有领域（见 `数据/许可/USGS_earthquake_notice.txt`）；2024 年仅到镜像抓取时点 141 条，不代表完整年份。
- `数据/03_遥感影像/s2_l2a_20230903_stack.tif`：Copernicus Sentinel-2 L2A，免费开放需署名（见 `数据/许可/Copernicus_Sentinel_license.txt`）；本示例只读取其范围，用作范围查询外框。
- 边界：本机结果是 geopandas/Shapely 独立复算，不是 PostGIS 实测输出；缓冲/距离用 EPSG:32648 平面近似，未做大地线校正；点/面代表点口径不同会改变邻近计数；`ST_Union` 与逐个求和差异极大，报告中必须写明口径；教学演示不构成规划依据。

## 外部环境与预演说明

- 本机不可用：Docker、PostgreSQL/PostGIS 服务端；`psql` 仅有客户端。步骤 1–3、6–7 均属**环境前提，未在本机实跑**。
- 已提供可审查的目标产物：`ops/docker-compose.yml`、`ops/README.md`、`sql/10_queries.sql`、`sql/20_index_explain.sql`，以及独立复算的期望值 `outputs/sql_results.csv`。
- 降级路径：直接运行 `run.py` 完成本机等价演示；有 Docker 时按 `ops/README.md` 启动容器，执行 SQL 后把真实 `EXPLAIN` 节点与耗时回填报告；不要伪造耗时或把独立验证写成 PostGIS 实测。
- 容器口令通过 `POSTGRES_PASSWORD` 环境变量注入，端口仅绑定 `127.0.0.1`；仓库内不保存口令。

## 作业与自检

- 对应“作业与验收”：完成 10 条 SQL 并记录每条结果；至少 3 条附 `EXPLAIN` 与建索引前后对比；无 Docker 环境可提交等价 geopandas 脚本并注明“未在 PostGIS 实跑”。
- 本示例可直接作为等价脚本与 10 条 SQL 的起点；作业报告需补上预演环境的真实 `EXPLAIN` 输出，并说明 `geometry` 与 `geography`/投影米制距离的差别。
- 自检命令：`python 示例/第一季/1-06/run.py`（应看到 11 个 `[CHECK] PASS`）；有 PostGIS 时再执行 `sql/10_queries.sql` 与 `sql/20_index_explain.sql` 对照。