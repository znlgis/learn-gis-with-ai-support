# 外部环境未实跑说明（1-06）

- 本机无 Docker、无 PostgreSQL/PostGIS 服务端；步骤 1–3、6–7 的容器启动、`ogr2ogr` 导入与 `EXPLAIN` 均**未在本机实跑**。
- 本脚本已用 geopandas/Shapely 独立复算 10 条 SQL 的预期结果，并逐项断言通过；`sql/` 与 `ops/` 保留目标环境可执行文件。
- `EXPLAIN (ANALYZE, BUFFERS)` 的计划节点（Seq Scan / Index Scan / Bitmap Index Scan）与耗时不作承诺，需在现场环境运行后记录；本示例未伪造任何耗时。
- 容器口令通过 `POSTGRES_PASSWORD` 环境变量注入，仅用于本地教学；端口只绑定 127.0.0.1。
