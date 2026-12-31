# 1-13｜GIS 数据一多就乱？先搭一个能交付的数据工程

- 对应视频文案：[1-13_数据工程.md](../../../视频文案/第一季/1-13_数据工程.md)
- 演示入口：`python 示例/第一季/1-13/run.py`（仓库根目录执行，约 3–5 秒）
- 本机实测状态：**全部 5 个步骤已在本机实测通过（23 项断言）**；不需要 Docker、不联网、不修改 `数据/` 原始文件
- 外部预演项：无；`ogr2ogr`（Parquet 驱动）、GDAL、DuckDB、geopandas 均为本机已有工具

## 这一集演示什么

把“数据一多就乱”变成可交付的数据工程：清点 14 个目录、核对 `MANIFEST.csv` 123 条登记的缺失/字节/SHA-256、排除运行时 `.aux.xml` 缓存后统计磁盘文件与未登记文件；抽检 OSM 六图层、Columbus 局部坐标、Natural Earth 与 Sentinel-2 堆栈的 CRS/字段/要素数；用 `ogr2ogr` 导出 GeoParquet 并用 DuckDB 校验；最后对 7 条 AI 数据字典说法逐条找证据纠错，生成一页审计报告与可复用的数据包字典。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1（已实测）：清点目录与 MANIFEST | 统计 14 个目录的文件数/字节数（不含 `.aux.xml`）；MANIFEST 123 条、21 个 dataset_id、11 列、登记字节合计 206,653,841 B | `outputs/directory_inventory.csv`、`outputs/manifest_issues.json` |
| 步骤 2（已实测）：审计脚本 `audit_data.py` 逻辑 | 缺失 0、字节不符 0、**全量 123 条 SHA-256 通过**；磁盘（排除缓存）139 个文件、未登记 16 个并分类；另单列 `.aux.xml` 缓存 | `outputs/manifest_records_audit.csv`、`outputs/manifest_issues.json`、`outputs/summary.json` |
| 步骤 3（已实测）：抽检 CRS、字段、要素数 | OSM 六层 7685/352/6942/160/129/37；parks 几何（GPKG 352 MultiPolygon；GeoJSON 345 Polygon+7 MultiPolygon）；Columbus 49 局部坐标；Natural Earth land 127 / places 243 / rivers 13 / lakes 24；S2 1640×1290、6 波段、EPSG:32648、10 m；另抽 DEM 与 WorldCover 头部 | `outputs/crs_register.csv`、`outputs/dataset_fields.csv` |
| 步骤 4（已实测）：导出 GeoParquet | `ogr2ogr -f Parquet ... -lco GEOMETRY_ENCODING=WKB`：parks.geojson 195,326 B → parks.geoparquet **95,773 B**；DuckDB `read_parquet` 352 行，`geo` 元数据 1.1.0 保留；`ST_Read` 边界实测失败并记录原因 | `outputs/parks.geoparquet`、`outputs/geoparquet_check.json` |
| 步骤 5：AI 数据字典审计 | 7 条 AI 说法逐条核对（坐标、许可、几何类型、S2 元数据、area_km2、_unused IO LULC、roads 口径），写入报告与 CSV | `outputs/ai_dictionary_audit.csv`、`outputs/audit_report.md`、`outputs/data_package_dictionary.md` |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网；需要 PATH 中有 ogr2ogr 与 gdalinfo
python 示例/第一季/1-13/run.py
```

- 依赖：Python 3.12、GDAL 3.13+（`ogr2ogr`、`gdalinfo`、Parquet 驱动）、geopandas/pyogrio、duckdb 2.0.1（仅连接本地数据库，无需联网）、pandas、matplotlib。
- 耗时：本机约 3–5 秒；只读 `数据/`，派生结果仅写入本集 `outputs/`。
- 自检：控制台 23 个 `[CHECK] PASS`，退出码 0。

## 实测结果

- 清单：**123 条记录、21 个 dataset_id、11 列**（`utf-8-sig` 读取）；登记字节合计 **206,653,841 B**，比文案所记 206,653,218 B 多 623 B，逐条字节与当前清单完全一致（以当前 MANIFEST 为准）。`crs_or_space` 中 EPSG:32648 **26** 条、EPSG:4326 **15** 条。
- 完整性：`missing 0`、`bad_bytes 0`、全量 123 条 SHA-256 校验失败 0（首条 `natural_earth_110m.gpkg` 的哈希与清单一致）。
- 磁盘覆盖：全部文件 159 个，其中 `.aux.xml` 运行时缓存 **20** 个（GDAL 访问栅格时产生，并行示例可能新增；本示例不删除）；排除缓存后 **139** 个文件、未登记 **16** 个：`MANIFEST.csv` 自身 1、按集索引 2、`_staging` **10**、`_unused` **3**，与文案当前口径一致（封版时为 137/14）。
- 目录清点（排除缓存）：主题数据目录 11 个，`_staging` 10 个文件、`_unused` 3 个文件、`许可` 13 个文件；最大目录为 03_遥感影像 105.5 MB。
- CRS/字段：`chengdu_osm.gpkg` 六层 **roads 7685、parks 352、pois 6942、water 160、hospitals 129、universities 37**，均 EPSG:4326；parks 命名 135、面积 13.445 km²；GPKG 中 parks 为 352 个 MultiPolygon，GeoJSON 副本为 **345 Polygon + 7 MultiPolygon**（格式差异，易被 AI 数据字典写错）。Columbus **49** 个面、标 EPSG:4326，实际范围 X 5.8749–11.2874 / Y 10.7886–14.7424，**局部坐标不可作位置图**。Natural Earth land 127 / places 243 / rivers 13 / lakes 24；S2 堆栈 **1640×1290、6 波段、EPSG:32648（WGS 84 / UTM 48N）、10 m**；DEM 与 WorldCover 也已抽检头部。
- GeoParquet：源 `parks.geojson` 195,326 B → `parks.geoparquet` **95,773 B**（约 2.04× 压缩）；DuckDB `read_parquet` 计数 **352**，列含 `geometry`、`geometry_bbox` 与全部属性；`geo` 元数据版本 **1.1.0**、WKB 编码与 bbox 保留。`ST_Read` 在本机 DuckDB 2.0.1 报 `Could not open GDAL dataset`（GDAL 子集未带 Parquet 驱动），与文案边界一致，改用 `read_parquet` 或 `ogrinfo`。
- AI 审计：7 条中 4 条错误、1 条不准确、1 条正确、1 条口径混淆（详见 `outputs/ai_dictionary_audit.csv`）。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 清点、MANIFEST 审计、CRS 抽检、GeoParquet 边界与 AI 审计的结构化摘要 |
| `outputs/audit_report.md` | 一页《数据交付包审计报告》（目录、MANIFEST、CRS、GeoParquet、许可、AI 审计） |
| `outputs/data_package_dictionary.md` | 抽检数据字典（数据集/图层/规模/CRS/字段或波段） |
| `outputs/directory_inventory.csv` | 每个目录的文件数、字节数、`.aux.xml` 缓存数、是否主题目录 |
| `outputs/manifest_issues.json` | 缺失/字节不符/哈希失败、未登记文件分类、许可与 CRS 计数、字节合计差异说明 |
| `outputs/manifest_records_audit.csv` | 123 条逐条审计（存在、字节、SHA-256、许可、CRS） |
| `outputs/crs_register.csv` | CRS 登记表（证据范围、可制图判断、注意项） |
| `outputs/dataset_fields.csv` | 抽检图层/栅格字段与要素数 |
| `outputs/ai_dictionary_audit.csv` | 7 条 AI 数据字典说法的判定、证据与纠正 |
| `outputs/geoparquet_check.json` | GeoParquet 体积、行数、列、geo 元数据与 `ST_Read` 边界 |
| `outputs/parks.geoparquet` | 导出的 GeoParquet（352 行，95,773 B） |
| `outputs/audit_chart.png` | 目录清点与 MANIFEST 审计摘要图 |

## 数据、许可与边界

- 审计对象为课程 `数据/` 目录：`MANIFEST.csv`、`按集索引.csv`、`_staging/`、`_unused/`、`许可/`、`chengdu_osm.gpkg`、`parks.geojson`、`natural_earth_110m.gpkg`、`columbus_neighborhoods.gpkg`、`s2_l2a_20230903_stack.tif`、`dem_chengdu_30m.tif`、`worldcover_2021_chengdu.tif` 等。
- 许可与署名：OSM 为 **ODbL 1.0**（© OpenStreetMap contributors，不是 CC0）；Sentinel-2 为 Copernicus Sentinel Data Licence；USGS 公有领域；Mapzen/SRTM 为 CC BY 4.0；Brighton Beach 为 BSD-2-Clause；GeoDa Columbus 教学研究使用并引用 Anselin (1988)。逐条见 `MANIFEST.csv` 的 `license` 列与 `数据/许可/` 原文。
- 边界：`.aux.xml` 是 GDAL 访问缓存，不属于交付物，审计时排除且未删除；`_unused/` 的 IO LULC 已弃用、不进交付包；Columbus 不可作位置图；`roads 7685` 与 `roads_major 2081` 是不同图层；MANIFEST 字节合计比文案多 623 B，以当前清单为准；本示例不修改原始数据。

## 外部环境与预演说明

- 本示例 5 个步骤均在本机实跑，无外部预演项；GDAL 的 Parquet 驱动、`ogr2ogr`、`gdalinfo` 与 DuckDB 均可直接使用。
- 已知工具边界：DuckDB 2.0.1 的 `ST_Read` 不能打开 GeoParquet（GDAL 子集未带 Parquet 驱动），这是文案已指出的边界；本示例记录该失败并用 `read_parquet` 校验，不把它写成成功。

## 作业与自检

- 对应“作业与验收”：`outputs/audit_report.md` + `outputs/data_package_dictionary.md` + `outputs/crs_register.csv` + `outputs/manifest_records_audit.csv` 可作为《数据交付包》的审计报告、数据字典、CRS 登记与 MANIFEST 审计四件套；作业可替换为自选 10 个文件并复用 `run.py` 的审计逻辑。报告已覆盖必含内容 ①–⑥（目录、清单、2 个矢量 + 2 个栅格、许可署名、审计结果、AI 错误纠正）。
- 自检命令：`python 示例/第一季/1-13/run.py`（应输出 `missing 0`、`bad_bytes 0`、`sha256_failed 0`、`disk ... 139`、`unregistered 16`，以及 `parks.geoparquet 95,773 B` 与 `read_parquet 352`）；复验哈希可执行 `Get-FileHash 数据/01_全球底图/natural_earth_110m.gpkg -Algorithm SHA256`。