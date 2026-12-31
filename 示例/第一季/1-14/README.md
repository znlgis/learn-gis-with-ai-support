# 1-14｜DuckDB Spatial：不装 PostGIS 也能做空间 SQL

- 对应视频文案：[1-14_DuckDB_Spatial.md](../../../视频文案/第一季/1-14_DuckDB_Spatial.md)
- 演示入口：`python 示例/第一季/1-14/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（DuckDB 2.0.1 + spatial 扩展、GDAL 3.13.4、Python 3.12；约 4–5 秒）
- 外部预演项：PostGIS 服务端 / Docker（环境前提，未在本机实跑；仅提供对照 SQL 与 Compose 配置）

## 这一集演示什么

不安装 PostGIS，只用 DuckDB 的 `spatial` 扩展完成一套“空间 SQL”分析：读取成都 OSM 六图层与 USGS 2015–2024 全球 M≥4.5 地震目录，做公园统计、面积 Top3、UTM 48N 下的米制距离与 `ST_DWithin`、四川矩形范围筛选，并把 ≥1 km² 的公园导出为 GeoPackage。示例同时复现文案强调的两个边界：**经纬度上不能直接量米**（必须先 `SET geometry_always_xy = true` 并投影到 EPSG:32648），以及 **DuckDB 的普通 Parquet 不等于 GeoParquet**（GeoParquet 由 `ogr2ogr -f Parquet` 生成，DuckDB 用 `read_parquet()` 计数）。最后给出 PostGIS 对照 SQL 与 Docker Compose 预演配置，但不声称在本机运行。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：安装并加载 spatial 扩展 | `LOAD spatial`（缺失时再 `INSTALL`），`SET geometry_always_xy = true`，查询 `duckdb_extensions()` 与 `ST_AsText(ST_Point(104.06,30.67))` | 终端输出 `('spatial', True, True)` 与 `POINT (104.06 30.67)`；`summary.json` 的 `spatial_extension` |
| 步骤 2：读 GPKG 图层与地震数据 | `ST_Read` 读取 parks/hospitals/roads/pois/water/universities 与地震 GPKG，按年分组并核对总数 | `parks 352`、`hospitals 129`、`roads 7685`、`pois 6942`、`water 160`、`universities 37`；地震 66,453 条，分年之和一致；见 `outputs/results.md` |
| 步骤 3：SQL 1–2 公园统计与面积 Top3 | 用 `CAST(area_m2 AS DOUBLE)` 统计公园数、命名数、总面积，排序取 Top3，筛选 ≥1 km² | 352 / 命名 135 / 13.445 km²；Top3 凤凰山公园 150.3 ha、百仁城市文化公园 112.6 ha、成都露天音乐公园 38.5 ha；≥1 km² 共 2 个；`outputs/parks_analysis.png` 右上面板 |
| 步骤 4：SQL 3–4 距离与 DWithin | 宽窄巷子参考点 (104.051, 30.666) 先 `ST_SetCRS` 再 `ST_Transform` 到 EPSG:32648，计算医院/公园最近距离与 1 km 内公园数；另用天府广场 (104.066, 30.657) 交叉验证 | 最近医院 362.0 m（成都市妇女儿童中心医院实业街院区）；最近公园人民公园 582.5 m；1 km 内公园 7 个；天府广场 1 km 内 12 个、最近医院中山骨科医院 797.0 m；`outputs/parks_analysis.png` 左图与右下条形图 |
| 步骤 5：SQL 5 全球与四川范围地震 | 统计全球总数、震级范围、≥6 级、深度 <70 km；四川矩形 (102.5–105.5°E, 29.5–32.0°N) 用 `ST_Intersects` 筛选并取 Top3 | 66,453 条，震级 4.5–8.3，≥6 级 1,237，浅源 52,398；四川矩形内 31 条；最大为 48 km W of Linqiong M5.8 (2022)；全球最大 48 km W of Illapel, Chile M8.3 (2015, 22.44 km)；`outputs/earthquakes_analysis.png` |
| 步骤 6：导出 GPKG 与 GeoParquet 的边界 | `COPY ... TO ... WITH (FORMAT GDAL, DRIVER 'GPKG')` 导出并读回；`ogr2ogr -f Parquet -lco GEOMETRY_ENCODING=WKB` 生成 GeoParquet 后 `read_parquet` 计数；反例：DuckDB `COPY (FORMAT PARQUET)` 后 `ST_Read` 读回报错 | `outputs/parks_big.gpkg`（2 条，读回 凤凰山公园、百仁城市文化公园）；`outputs/parks.geoparquet`（95,773 B，`read_parquet` 计数 352）；普通 Parquet 的 `ST_Read` 报 `Could not open GDAL dataset` |
| 步骤 7：PostGIS 对照（本机未装，仅讲解/预演） | 生成 `sql/postgis_equivalent.sql` 与 `config/postgis_compose.yml`；`run.py` 检测 docker 可用性并记录为未执行 | `summary.json` 的 `postgis_demo.executed = false`；同题基准为 352 / 2 / 362.0 m / 7 / 31 |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-14/run.py
```

- 依赖：Python 3.12、DuckDB 2.0.1（已装 `spatial` 扩展）、GDAL 3.13（`ogr2ogr`）、geopandas、matplotlib、pyproj。
- 运行时间：本机约 4–5 秒；仅首次若缺 `spatial` 扩展需要联网 `INSTALL spatial`（本机已安装，离线可跑）。
- 输出：全部写入本集 `outputs/`，临时文件在 `_tmp/` 运行结束即删除，不修改原始数据。
- 作业 SQL：可直接参考 `sql/duckdb_analysis.sql`（5 条核心查询 + 导出 + 读回验证），按作业要求另存为 `duckdb_homework.sql`。

## 实测结果

本机实跑（2026-12-30，DuckDB 2.0.1 / spatial 已装 / GDAL 3.13.4）关键数字与文案预期全部一致，脚本内 `du.check` 断言全部 PASS：

- 扩展：`[('spatial', True, True)]`；`ST_AsText(ST_Point(104.06, 30.67)) = POINT (104.06 30.67)`。
- OSM 六图层：parks 352、hospitals 129、roads 7685、pois 6942、water 160、universities 37。
- 公园：总数 352、有名称 135、面积合计 13.445 km²；Top3 为 凤凰山公园 150.3 ha、百仁城市文化公园 112.6 ha、成都露天音乐公园 38.5 ha；≥1 km² 共 2 个（1.503、1.126 km²）。
- 距离（EPSG:32648 米制）：最近医院 362.0 m、580.6 m、646.9 m；最近公园 人民公园 582.5 m；宽窄巷子 1 km 内公园 7 个。天府广场交叉验证：1 km 内 12 个、最近医院 797.0 m。
- 地震：66,453 条；2015–2023 年每年 6,356–8,936 条，**2024 年仅 141 条**（时间范围止于 2024-01-08T20:48:42Z，是镜像抓取时点导致，不能解读为全年或“地震减少”）；震级 4.5–8.3；≥6 级 1,237；深度 <70 km 52,398；四川矩形内 31 条，Top3 为 48 km W of Linqiong M5.8 (2022)、Western Sichuan M5.3 (2022)、49 km WNW of Jiangyou M5.3 (2020)；全球最大 48 km W of Illapel, Chile M8.3 (2015-09-16, 深度 22.44 km)。
- 导出：`parks_big.gpkg` 读回 2 条；`parks.geoparquet` 95,773 B，`read_parquet` 计数 352；普通 Parquet 的 `ST_Read` 复现报错 `Could not open GDAL dataset`（本机内置 GDAL 无 Parquet 驱动）。
- PostGIS：本机无 Docker/PostgreSQL，**未执行**；`postgis_demo.executed=false`。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化实测摘要：扩展状态、图层计数、地震统计与四川筛选、距离结果、导出与 PostGIS 状态 |
| `outputs/results.md` | 人读版实测结果（对应 5 条 SQL 与导出边界） |
| `outputs/parks_analysis.png` | 宽窄巷子 1 km 缓冲区、1 km 内公园、最近医院与面积 Top3 组合图（含 OSM 署名） |
| `outputs/earthquakes_analysis.png` | 全球地震散点（震级/深度）+ 四川矩形 + 分年计数柱状图（标注 2024 不完整） |
| `outputs/parks_big.gpkg` | ≥1 km² 公园（2 条，name/area_m2/geom），由 DuckDB `COPY ... FORMAT GDAL` 导出 |
| `outputs/parks.geoparquet` | 由 `ogr2ogr -f Parquet` 生成的 GeoParquet（352 条，WKB 几何，95,773 B） |
| `sql/duckdb_analysis.sql` | 作业参考 SQL：5 条核心查询 + GPKG 导出读回 + GeoParquet 边界 |
| `sql/postgis_equivalent.sql` | PostGIS 对照 SQL（环境前提，未实跑） |
| `config/postgis_compose.yml` | PostGIS 16-3.4 Compose 预演配置（环境前提，未实跑） |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`（parks 352、hospitals 129、roads 7685、pois 6942、water 160、universities 37）与 `数据/02_城市OSM/parks.geojson`：© OpenStreetMap contributors，ODbL 1.0；公开传播须保留署名。
- `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`：USGS Earthquake Catalog（ANSS ComCat，公有领域），经 GitHub 镜像 `nadeeshafdo/SeismicDataWorldwide`（MIT）获取；2015-01-01 至 2024-12-31、M≥4.5、type=earthquake、去重后 66,453 条。
- 边界：① `area_m2` 源字段为字符串，比较/求和前必须 `CAST(... AS DOUBLE)`；② 距离仅在 EPSG:32648 下计算，直接在 EPSG:4326 上量“米”是错的；③ 2024 年 141 条为覆盖不完整，不能做年度趋势；④ 结果仅用于教学，不构成地震灾害或规划依据；⑤ 不修改课程原始数据，导出文件只写入本集 `outputs/`。

## 外部环境与预演说明

- **PostGIS 服务端与 Docker**（环境前提，未在本机实跑）：本机未安装 Docker 与 PostgreSQL，**未在本机实跑**。`sql/postgis_equivalent.sql` 给出导入（必须显式指定图层名 `parks`，否则默认导入 GPKG 首层 roads）、建 GiST 索引、`VACUUM/ANALYZE` 与同题查询；`config/postgis_compose.yml` 提供 PostGIS 16-3.4 服务定义。预演时先 `docker compose up -d`，再用 `ogr2ogr -f PostgreSQL` 导入并用 `psql -f` 执行；结果应与本示例 DuckDB 基准一致（352、2、362.0 m、7、31）。
- 降级路径：DuckDB 的同题结果作为 PostGIS 基准，不把“本机已跑 PostGIS”写入任何结论。

## 作业与自检

- 作业要求提交 `duckdb_homework.sql`（或 Python 脚本）+ 结果文本/截图 + 一页《DuckDB vs PostGIS 选型对比》。本示例可直接支撑：① `sql/duckdb_analysis.sql` 覆盖 5 条 SQL、导出与读回；② `outputs/results.md` 与 `summary.json` 提供真实结果与验证口径；③ 常见报错与修复见下。
- 一条真实报错与修复：忘记 `SET geometry_always_xy = true` 时 `ST_Transform` 轴序异常；忘记 `ST_SetCRS` 时报 “Source geometry must have a coordinate reference system”；修复为先 `SET geometry_always_xy = true`，再 `ST_SetCRS(ST_Point(lon, lat), 'EPSG:4326')`，最后投影到 EPSG:32648。
- 自检命令：

```powershell
python 示例/第一季/1-14/run.py
python 示例/verify_examples.py --ep 1-14
```

脚本内断言覆盖：spatial 扩展、六图层计数、公园 352/135/13.445、Top3、≥1 km² 共 2 个、最近医院 362.0 m、1 km 内公园 7 个、地震 66,453/4.5–8.3/1,237/52,398、四川 31 条、GPKG 读回 2 条、GeoParquet 计数 352、普通 Parquet 读回报错。全部通过后退出码为 0。
