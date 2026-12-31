# 2-05 报告：PostGIS 性能调优——本机等价实测与预演清单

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
| 范围：300 km 内 M≥6 计数 | 暴力 haversine 全表 → 3D 单位球 cKDTree 候选 + haversine 精过滤 | 3.292 ms → 0.068 ms（约 ×49） | 2 条，前后一致 |
| KNN：M≥6 最近 10 次 | 暴力 haversine 排序 → cKDTree 候选 + haversine 精排 | 2.402 ms → 0.139 ms（约 ×17） | 10 条，事件顺序完全一致 |
| 空间连接：129 医院质心 1 km 内地震数 | 暴力 129×66,453 haversine → cKDTree 逐医院候选 + haversine | 295.6 ms → 1.0 ms（约 ×306.0） | 全部 0 对；前后一致 |
| 物化视图（按年汇总） | DuckDB CTAS `mv_eq_year` 等价 PostgreSQL `CREATE MATERIALIZED VIEW` | 10 行结果与逐年计数一致；PostGIS 的 REFRESH CONCURRENTLY 未实跑 | 10 行 |

- **为什么变快**：空间索引（PostGIS GiST / 本机 KDTree）先把候选从 66,453 条缩到与查询范围相交的少量条目，再做精确距离判定；KNN 在索引上按距离有序扫描，避免全表排序。KNN 的 10 个最近 M≥6 事件：最近为 202.2 km 的 M6.6（Kangding），其次 280.8 km 的 M6.5（Mawu），第 3 名已到 674.5 km。
- **为什么不能说“PostGIS 一定快多少倍”**：本机是内存中的 Python 微基准，重复次数（范围 200、KNN 50、连接 25）取中位，绝对耗时受缓存与负载影响；PostGIS 还有规划器估算、页缓存、BUFFERS、work_mem、并行与连接开销，必须用 `EXPLAIN (ANALYZE, BUFFERS)` 在预演机复测（见第 5 节）。
- **等价性边界**：PostGIS 的 `ST_DWithin(geom::geography, ref::geography, 300000)` 用椭球/球面 geography 距离；本机用 haversine（球面，R=6,371,008.8 m）近似，二者在 300 km 量级差异远小于 1 条地震的边界变化；本例结果条数 172/2/7 与文案一致。本机使用 3D 球面 KDTree 的弦长阈值作候选过滤，再做 haversine 精判定，与 GiST 的“边界框粗筛 + 精确重检”思路等价。

## 3. 错误写法与单位陷阱（本机可复算）

文案 AI 翻车示例：`SELECT * FROM earthquakes WHERE ST_Distance(geom, ST_SetSRID(ST_MakePoint(104,30.67),4326)) < 3;`
- 4326 下 `ST_Distance` 返回**平面度数距离**，`< 3` 是半径为 3 度的圆；在成都纬度约等于经向半宽 287.2 km、纬向半宽 331.7 km 的范围（±3° 方框也仅用于量级参照，命中 187 条）。本数据命中 **181** 条（DuckDB 复算同为 181 条），不是 3 km。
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
