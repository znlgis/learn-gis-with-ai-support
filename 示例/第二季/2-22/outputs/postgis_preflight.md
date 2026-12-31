# 2-22 PostGIS 预演与 EXPLAIN 预期（环境前提，未在本机实跑）

本机未安装 Docker/PostgreSQL 服务端，以下步骤仅作预演清单，**未在本机执行**。

1. `docker compose up -d db`（端口仅绑定 127.0.0.1:5432，密码从本地 .env 注入，不提交）。
2. 导入 OSM 与 USGS 数据（见 `import_osm.ps1`）。
3. `SELECT postgis_full_version();` 验证 PostGIS 可用。
4. `SELECT count(*) FROM parks;` 预期 352；`hospitals` 129；`earthquakes` 66,453。
5. `EXPLAIN (ANALYZE, BUFFERS)` 对 `/parks/near` 与 `/earthquakes` 查询预期出现 `Index Scan using parks_geom_gix` / `earthquakes_geom_gix`（或 Bitmap Index Scan），不应出现 Seq Scan（小表 parks 可能被规划器选择 Seq Scan，需按实际计划说明）。
6. 口径差异：PostGIS `ST_DWithin(geom::geography, ...)` 按公园/医院**面边界**计算距离，内存 sqlite 版按**质心**计算；1 km 内公园数量（10 个）与最近距离（497.7 m）会因口径不同而变化，报告中必须说明。
7. 安全：`Test-NetConnection 127.0.0.1 -Port 5432` 与 `docker compose config` 确认 5432 未发布到 0.0.0.0；数据库账号使用最小权限，禁止使用 postgres 超级用户对外提供服务。
8. 本机未执行 `EXPLAIN ANALYZE`，因此不声称索引命中结果已实测；计划需在 PostGIS 预演环境补充截图/输出。
