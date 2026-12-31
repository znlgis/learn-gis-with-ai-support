# 1-06 预演环境操作说明（PostGIS 容器）

> 本机未安装 Docker/PostgreSQL 服务端，以下命令**未在本机实跑**；`run.py` 中的结果全部由 geopandas/Shapely 独立复算。

## 1. 启动 PostGIS 容器（步骤 1）

```powershell
# 在仓库根执行；口令用环境变量，勿写入脚本/截图
$env:POSTGRES_PASSWORD = '换成你的本地口令'
docker compose -f 示例/第一季/1-06/ops/docker-compose.yml up -d
docker exec gis-pg psql -U postgres -c "SELECT postgis_full_version();"
```

## 2. 导入 GeoPackage（步骤 2）

```powershell
$pg = 'PG:host=localhost port=5432 dbname=postgres user=postgres'
ogr2ogr -f PostgreSQL $pg 数据/02_城市OSM/chengdu_osm.gpkg -nln osm -lco GEOMETRY_NAME=geom -lco FID=gid -lco SPATIAL_INDEX=GIST
ogr2ogr -f PostgreSQL $pg 数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg -nln eq -lco GEOMETRY_NAME=geom -lco FID=gid -lco SPATIAL_INDEX=GIST
```

多图层 GPKG 一次导入会按图层生成 `osm_parks`、`osm_hospitals`、`osm_pois`、`osm_roads`、`osm_water`、`osm_universities` 六张表，另有 `eq`。

## 3. 运行 10 条 SQL 与索引对比（步骤 3、6、7）

```powershell
docker exec -i gis-pg psql -U postgres -v ON_ERROR_STOP=1 < 示例/第一季/1-06/sql/10_queries.sql
docker exec -i gis-pg psql -U postgres -v ON_ERROR_STOP=1 < 示例/第一季/1-06/sql/20_index_explain.sql
```

- 步骤 4、5 的期望值与 `outputs/sql_results.csv`、`outputs/summary.json` 逐项对照；
- `EXPLAIN (ANALYZE, BUFFERS)` 的节点与耗时以现场为准（小表/大范围可能走 Seq Scan），不要套用固定值；
- 索引前后对比建议多次运行取中位数；
- 跑完后可按现场结果更新 `outputs/unverified_external_note.md` 的说明。

## 4. 已知口径差异

- 本机 `pois_500m_huaxi=21` 用华西医院面 `representative_point()` 为圆心；`ST_Centroid` 可能得到不同的邻近计数，报告须写清圆心口径。
- 本机 `hospital_top_parks_1km` 用“医院面到公园面距离 ≤ 1000 m”；SQL 第 8 条与之相同。若改用代表点则结果不同（文案数值对应该口径）。
- 华西医院 500 m 口径以文案为准；换圆心/几何口径后请重算并注明。