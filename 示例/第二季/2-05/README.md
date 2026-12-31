# 2-05｜PostGIS 性能调优：索引、执行计划、慢查询

- **对应视频文案**：[2-05_PostGIS性能调优.md](../../../视频文案/第二季/2-05_PostGIS性能调优.md)
- **演示入口**：从仓库根执行 `python 示例/第二季/2-05/run.py`（任意 cwd 亦可；本机实测约 12 秒）。
- **本机实测状态**：已验证（`verified: true`），步骤 7 的数据核对、本机等价基准（Python cKDTree + DuckDB Spatial 2.0.1）与全部输出已实跑；`pytest` 4 项通过；outputs 0.44 MB。
- **外部预演项**：Docker、PostgreSQL/PostGIS 服务端、ogr2ogr → PostgreSQL 导入与 EXPLAIN (ANALYZE, BUFFERS) —— **环境前提，未在本机实跑**（本机无 Docker/PostgreSQL）。目标配置、SQL 与预演脚本见 `ops/`、`sql/`，真实计划/耗时须在预演环境回填 `outputs/postgis_plan_preview.md`。

## 这一集演示什么

本集讲“为什么空间查询慢、怎样用执行计划说话”。因为本机没有 Docker 与 PostgreSQL/PostGIS，示例把工作分成两条清晰分开的轨道：

1. **本机可复现的等价实验**：直接读课程数据核对 66,453 条地震、7,685 条道路、129 家医院；用 DuckDB Spatial 2.0.1 复算 SQL（`EXPLAIN ANALYZE` 显示无索引时 Sequential Scan）；用 Python 内存基准对比“暴力全表扫描”与“空间索引（3D 单位球 cKDTree 候选 + haversine 精确判定）”，分别对应无索引 Seq Scan 与 GiST 候选过滤 + 精确重检。三条查询——300 km 内 M≥6 范围计数、M≥6 最近 10 次 KNN、129 家医院 1 km 内地震数空间连接——前后结果严格一致，耗时从毫秒/百毫秒级降到亚毫秒级（仅数量级示意，不承诺固定倍数）。
2. **目标 PostGIS 方案（未实跑，不冒充结果）**：给出 `ops/docker-compose.yml`（postgis/postgis:17-3.5，端口只绑 127.0.0.1，密码读环境变量）、`ops/preflight.ps1`、`sql/01_setup.sql`、`sql/02_import.sh`（SPATIAL_INDEX=NONE，保证“优化前”无索引）、`sql/03_queries.sql`（三条查询的前后 `EXPLAIN (ANALYZE, BUFFERS)`、GiST 索引 + ANALYZE、KNN `<->`、医院连接、物化视图与并发刷新）与 `sql/04_verify.sql`。同时在报告与图中复算文案的“把 4326 的 3 度当 3 km”陷阱：错误写法覆盖半径约 3°（约 574×663 km 椭圆），命中 181 条，而正确 300 km 内仅 172 条。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：环境准备（预演环境，需预演） | 本机无 Docker/PostgreSQL，未执行；提供 `ops/docker-compose.yml`（postgis/postgis:17-3.5、127.0.0.1:5432、POSTGRES_PASSWORD 环境变量必填）与 `ops/preflight.ps1` | `ops/docker-compose.yml`、`ops/README.md`；`meta.unverified_external` 与 README 均标注“环境前提，未在本机实跑” |
| 步骤 2：导入地震与道路（预演环境，需预演） | 未在本机导 PostgreSQL；提供 `sql/02_import.sh`（ogr2ogr、`-lco SPATIAL_INDEX=NONE` 导入 earthquakes/roads/hospitals）；本机用 DuckDB `ST_Read` 与 geopandas 读同一 GPKG 并核对条数 | `sql/02_import.sh`、`outputs/year_counts.csv`、`outputs/data_facts.json`；earthquakes 66,453、roads 7,685、hospitals 129、mag 4.5–8.3、M≥6 1,237、M≥7 128 |
| 步骤 3：优化前 `EXPLAIN (ANALYZE, BUFFERS)`（预演环境） | PostGIS 未执行；本机用 DuckDB `EXPLAIN ANALYZE` 复算 300 km/M≥6 等价 SQL，确认 Sequential Scan；提供 `sql/03_queries.sql` 的目标 EXPLAIN 段 | `outputs/explain_duckdb.txt`（含 Sequential Scan）、`outputs/queries_local.sql`、`outputs/postgis_plan_preview.md`（回填表，预演机字段为空） |
| 步骤 4：建 GiST 索引并对比（预演环境） | PostGIS 未执行；本机用 cKDTree 候选 + haversine 精过滤对比暴力扫描（范围查询）；`sql/03_queries.sql` 含 `CREATE INDEX ... USING gist (geom)`、`ANALYZE`、优化后再 EXPLAIN 与“投影列 + GiST”备选 | `outputs/benchmark.csv`、`outputs/benchmark.json`、`outputs/benchmark_chart.png`；范围查询暴力 3.26 ms → 索引 0.07 ms（×44，单次实测，重复 200 次取中位） |
| 步骤 5：KNN 最近邻（预演环境） | 本机 Python 暴力排序 vs cKDTree 候选 + haversine 精排 10 次（M≥6）；DuckDB 等价 SQL 复算同一 top10；`sql/03_queries.sql` 含 `ORDER BY geom <-> ST_SetSRID(ST_MakePoint(104.0,30.67),4326) LIMIT 10` 与 geography 公里数复核 | `outputs/knn_top10.csv`、`outputs/benchmark.json`；top1 为 202.2 km 的 M6.6（us7000i59t，Kangding），前 10 事件与 Python 索引一致；暴力 2.40 ms → 索引 0.14 ms（×18） |
| 步骤 6：空间连接与物化视图（预演环境） | 本机暴力 129×66,453 haversine vs cKDTree 逐医院候选；结果全部 0 对；DuckDB CTAS `mv_eq_year` 等价 PostgreSQL 物化视图，10 行与逐年计数一致；`sql/03_queries.sql` 含医院左连接、`mv_eq_year`、唯一索引与 `REFRESH MATERIALIZED VIEW CONCURRENTLY` | `outputs/hospital_join.csv`、`outputs/mv_eq_year.csv`、`outputs/benchmark.json`；连接暴力 303.3 ms → 索引 0.95 ms（×320）；医院 1 km 内地震数全部 0，与文案“多为 0，仅作连接与性能演示”一致 |
| 步骤 7：本机独立核对（Python/DuckDB，已实测） | 全部用 Python/GDAL 读真实 GPKG 并用 DuckDB Spatial 2.0.1 复算；含 300 km/100 km 距离核对与 2024 截断说明 | `outputs/data_facts.json`、`outputs/nearby_300km.csv`、`outputs/mv_eq_year.csv`；300 km 内全部 172、M≥6 2、最大 M6.6、100 km 内 7；2024 年 141 条 |
| 步骤 8：慢查询排查清单（流程） | 写入报告第 5 节（7 条清单），并在 SQL 中给出索引/ANALYZE/物化视图示例与错误对照 | `outputs/report.md`、`sql/03_queries.sql`、`AI_AUDIT.md` |
| 工作量最大项：慢查询排查清单 | 同步骤 8 | 同上 |

## 运行方式

```powershell
# 仓库根执行；任意 cwd 均可（本机基准约 12 秒）
python 示例/第二季/2-05/run.py
python -m pytest 示例/第二季/2-05/tests -q   # run.py 末尾会自动跑

# 以下仅在有 Docker + PostgreSQL/PostGIS 的预演环境执行（本机未实跑）：
# $env:POSTGRES_PASSWORD = "<本地强密码>"
# pwsh -File 示例/第二季/2-05/ops/preflight.ps1
```

- **依赖**：Python 3.12 + geopandas + shapely + scipy + numpy + pandas + duckdb 2.0.1（spatial 扩展已装）+ matplotlib + pytest；**不需要 Docker/PostGIS 即可跑本机部分**。
- **预计耗时**：本机约 12 秒（基准重复：范围 200 次、KNN 50 次、连接 25 次；DuckDB 读 GPKG 与 EXPLAIN 约 2–3 秒；出图约 1 秒）。
- **联网**：不需要；不下载数据、不启动服务。

## 实测结果（本机实跑）

- **数据核对**：earthquakes 66,453 条、EPSG:4326；mag 4.5–8.3（均值 4.804）；M≥6 1,237、M≥7 128；深度 −0.57–683.36 km；年计数 2015 7,121 / 2016 7,423 / 2017 6,356 / 2018 7,484 / 2019 7,188 / 2020 6,493 / 2021 8,936 / 2022 7,765 / 2023 7,546 / 2024 **141**（不完整）。roads 7,685、hospitals 129。
- **距离核对**：距成都中心 (104.0°E, 30.67°N) 300 km 内全部 **172** 条、M≥6 **2** 条、最大 **M6.6**；100 km 内 **7** 条。
- **本机等价基准（Python 内存，中位耗时，非 PostGIS；计时随机器负载略有浮动，最新一次运行以 `outputs/summary.json` 与 `outputs/benchmark.csv` 为准，下列为其中一次实测）**：
  - 范围查询（300 km、M≥6）：暴力 **3.261 ms** → cKDTree 候选 + haversine **0.074 ms**（×44，重复 200 次）；两者均返回 2 条。
  - KNN（M≥6、top 10）：暴力排序 **2.399 ms** → cKDTree 候选 + 精排 **0.135 ms**（×18，重复 50 次）；10 条事件与顺序完全一致。
  - 空间连接（129 医院 × 66,453 震，1 km）：暴力 **303.302 ms** → 逐医院 cKDTree 候选 **0.946 ms**（×320，重复 25 次）；结果均为 0 对（全部医院 1 km 内无地震，与文案一致）。
  - 绝对耗时与加速比受缓存/负载影响，仅作数量级示意；不承诺固定倍数，更不等于 PostGIS 的实测值。
- **KNN top10（M≥6）**：第 1 名 us7000i59t（M6.6，202.2 km，44 km SE of Kangding, China）；第 2 名 us2000a5x1（M6.5，280.8 km）；第 3–10 名距离 674.5–1275.2 km（大理、青海南部、四川青海交界、印度、缅甸、老挝等）。
- **DuckDB Spatial 2.0.1**：`ST_Read` 读 earthquakes 66,453、roads 7,685；SQL 聚合复核 66,453 / 4.5 / 8.3 / 1,237 / 128；等价范围 SQL 返回 2；KNN SQL 前 10 与 Python 一致；`mv_eq_year` 10 行与逐年计数一致；`EXPLAIN ANALYZE` 对范围查询显示 **Sequential Scan**（DuckDB 无可用 geography/RTREE 下推）。
- **3 度单位陷阱**：`ST_Distance(geom, ST_Point(104,30.67)) < 3` 是平面度数圆（成都纬度约经向半宽 287.2 km、纬向半宽 331.7 km，约 574×663 km 椭圆），命中 **181** 条（DuckDB 复算同为 181）；±3° 方框参照 187 条；正确 300 km 内仅 172 条、M≥6 仅 2 条。
- **报告自检**：`pytest` 4 passed（0.08 s）；`run.py` 内全部 `[CHECK] PASS`。
- **PostGIS 状态**：**未实跑**。`outputs/postgis_plan_preview.md` 中所有 Execution Time、Planning Time、Buffers、计划节点均为“待预演环境回填”，未填任何虚构数值。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：数据事实、3 度错误口径、本机基准、DuckDB 核对、KNN top10、外部未实跑项与测试结果 |
| `outputs/data_facts.json` | 地震/道路/医院条数、震级与深度统计、逐年计数、300/100 km 距离核对与数据边界 |
| `outputs/year_counts.csv` | 2015–2024 逐年总数、M≥6、M≥7（2024 仅 141 条） |
| `outputs/nearby_300km.csv` | 300 km 内全部 172 条地震明细（event_id、时间、坐标、深度、震级、地点、haversine 距离 km） |
| `outputs/knn_top10.csv` | M≥6 最近 10 次地震：排名、event_id、时间、震级、深度、地点、haversine 距离与 4326 度距离 |
| `outputs/hospital_join.csv` | 129 家医院 1 km 内地震数（全部 0） |
| `outputs/mv_eq_year.csv` | 物化视图等价表：year、total、m6（10 行，与逐年计数一致） |
| `outputs/benchmark.csv` | 三类查询 × 两种方法的中位耗时、重复次数、行数、说明 |
| `outputs/benchmark.json` | 基准结构化结果、环境、加速比与边界警告 |
| `outputs/queries_local.sql` | 本机 DuckDB 实跑的等价 SQL（含错误写法对照）与装载说明 |
| `outputs/explain_duckdb.txt` | DuckDB `EXPLAIN ANALYZE` 原始输出（范围、KNN、物化视图查询、错误 3 度查询），含 Sequential Scan |
| `outputs/postgis_plan_preview.md` | PostGIS 预演机回填表（模板）：计划节点、耗时、返回行数、待回填项与本机对账数字 |
| `outputs/report.md` | 报告：环境声明、数据核对、三条查询前后对比、为什么变快/为何不能说固定倍数、3 度错误写法、目标 PostGIS 方案与预演清单、排查清单、边界 |
| `outputs/earthquake_map.png` | 成都中心 100/300 km 圆、300 km 内地震与两条 M≥6 震中标注、图例与数据署名（明确“非本地风险区划”） |
| `outputs/benchmark_chart.png` | 左：三类查询暴力 vs 索引耗时的对数柱状图；右：相对加速倍数（log 轴，标注“非 PostGIS/不承诺固定倍数”） |
| `outputs/wrong_unit_query.png` | 3 度平面圆 vs 300 km 正确范围 vs 100 km 示意，标注命中 181 条与半宽公里数 |
| `outputs/pytest_output.txt` | `pytest tests -q` 输出（4 passed） |
| `sql/01_setup.sql` | 目标环境：启动/版本核对、`CREATE EXTENSION postgis` |
| `sql/02_import.sh` | 目标环境：ogr2ogr 导入 earthquakes/roads/hospitals（`SPATIAL_INDEX=NONE`），密码读环境变量 |
| `sql/03_queries.sql` | 目标环境：三条查询优化前/后 `EXPLAIN (ANALYZE, BUFFERS)`、GiST 索引 + ANALYZE、KNN `<->`、医院连接、物化视图 + 并发刷新、投影列+GiST 备选 |
| `sql/04_verify.sql` | 目标环境：条数、年度计数、300 km/100 km、索引方法、物化视图一致性、医院 1 km 结果核对 |
| `ops/docker-compose.yml` | 目标环境：postgis/postgis:17-3.5，端口仅绑 127.0.0.1:5432，POSTGRES_PASSWORD 从环境变量读取，无默认密码 |
| `ops/preflight.ps1` | 预演一键脚本：起容器 → 等待 healthy → setup → ogr2ogr 导入 → 查询 → 核对，输出保存到 `ops/plan_capture/`，不打印密码 |
| `ops/README.md` | 预演步骤、回填说明、安全合规与“本机未实跑”声明 |
| `tests/test_facts.py` | 4 个 pytest：数据事实、基准一致性与错误口径、KNN/物化视图/连接输出、外部诚实性（报告含“未在本机实跑/待预演环境回填”） |
| `AI_AUDIT.md` | 针对文案“AI 翻车现场”（btree 索引、不改 ST_DWithin、3 度当 3 km、不 ANALYZE 就宣称加速）的逐条对策 |

## 数据、许可与边界

- `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`：USGS Earthquake Catalog 2015–2024、M≥4.5、type=earthquake，66,453 条、EPSG:4326；USGS 公有领域，GitHub 镜像 MIT；许可见 `数据/许可/USGS_earthquake_notice.txt`。
- `数据/02_城市OSM/chengdu_osm.gpkg`：roads 7,685、hospitals 129，© OpenStreetMap contributors（ODbL 1.0），获取日期 2026-12-27。
- **数据边界**：2024 年只有 141 条（镜像抓取时点截断），不代表完整年份，任何年度比较须剔除或说明；USGS 全球地震目录不等于成都本地地震风险，本集仅用于索引与 SQL 性能教学。
- **本机等价实现边界**：Python 微基准数据全在内存、单线程、重复取中位，仅用于解释“粗筛 + 精判”为何比全表扫描快；DuckDB 2.0.1 没有与 PostGIS `geography` 完全等价的索引下推，故 DuckDB 侧只用于数据事实与 SQL 语义复算，不把 DuckDB 结果标成 PostGIS 结果。300 km 用球面 haversine（R=6,371,008.8 m）近似，与 PostGIS geography 椭球距离在边界上可能有极少量差异，预演机需以 SQL 结果为准复核 172/2/7。
- **合规与安全**：数据库只绑 127.0.0.1；不连真实业务库；密码不入脚本/截图/仓库；不承诺固定加速倍数；预演机实测前不声称 PostGIS 通过。

## 外部环境与预演说明

- **未在本机实跑**：Docker、PostgreSQL/PostGIS 服务端、`ogr2ogr → PostgreSQL` 导入、`EXPLAIN (ANALYZE, BUFFERS)`、GiST 索引效果、物化视图与 `REFRESH ... CONCURRENTLY`。这些均在 `meta.unverified_external` 列出。
- **目标配置/SQL 位置**：`ops/docker-compose.yml`、`ops/preflight.ps1`、`ops/README.md`、`sql/01_setup.sql`～`sql/04_verify.sql`。
- **预演步骤**：见 `ops/README.md`。要点：本地设置 `POSTGRES_PASSWORD` → 起容器等待 healthy → 执行 setup → 导入（SPATIAL_INDEX=NONE）→ 按 `sql/03_queries.sql` 顺序跑优化前 EXPLAIN、建 GiST + ANALYZE、优化后 EXPLAIN、KNN、连接、物化视图 → 用 `sql/04_verify.sql` 核对 66,453 / 7,685 / 172 / 2 / 7 / 0 对 → 把真实计划与耗时回填 `outputs/postgis_plan_preview.md` 与 `summary.json`。
- **降级路径**：没有 Docker/PostGIS 时，`python 示例/第二季/2-05/run.py` 仍以退出码 0 完成本机等价实验、数据核对、图表与报告，不阻塞课程演示。

## 作业与自检

作业要求 3 条查询的前后对比（范围、空间连接、KNN）+ 1 个物化视图示例；无 PostGIS 时可用 DuckDB Spatial 替代并在报告写明环境与差异。本示例：

1. **数据条数核对**：earthquakes 66,453、roads 7,685、mag 4.5–8.3、M≥6 1,237、M≥7 128；300 km 内 172/M≥6 2、100 km 内 7、医院 1 km 内 0 对。
2. **每条查询的前后对比**：本机等价基准有真实中位耗时与结果一致性（范围 ×44、KNN ×18、连接 ×320）；目标 PostGIS 的 `EXPLAIN (ANALYZE, BUFFERS)` 在 `sql/03_queries.sql` 中给出并留待预演环境回填，**未伪造** PostGIS 数字。
3. **为什么变快/没变快**：报告第 2 节解释候选粗筛 + 精确重判与 KNN 避免全表排序；同时提醒 Python 微基准与缓存、DuckDB 无索引下推（解释 Sequential Scan）的局限，不把“建了索引”当成一定变快的证明。
4. **单位与安全**：全程 geography/米（SQL 目标）与 haversine/米（本机），并用 3 度错误写法复算（181 条 vs 172 条）；端口只绑 127.0.0.1、无明文密码。
5. **数据边界**：2024 年 141 条不完整、全球目录≠成都风险已写入报告与图注。
6. **自检命令**：`python 示例/第二季/2-05/run.py`、`python -m pytest 示例/第二季/2-05/tests -q`、`python 示例/verify_examples.py --ep 2-05`；预演机上另用 `sql/04_verify.sql` 与 `EXPLAIN (ANALYZE, BUFFERS)` 核对 `idx_eq_geom`。
