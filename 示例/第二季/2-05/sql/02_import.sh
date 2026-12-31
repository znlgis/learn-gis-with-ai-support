#!/usr/bin/env bash
# 2-05 目标环境：导入课程数据到 PostGIS（环境前提，未在本机实跑；本机无 Docker/PostgreSQL）
# 用法（在仓库根、已启动 ops/docker-compose.yml 并执行 sql/01_setup.sql 后）：
#   PGPASSWORD="<本地密码>" bash 示例/第二季/2-05/sql/02_import.sh
# 密码只从环境变量读取，不要写进脚本或提交到仓库。
set -euo pipefail

PGHOST="127.0.0.1"
PGPORT="5432"
PGUSER="postgres"
PGDATABASE="gis"
EQ_GPKG="数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg"
OSM_GPKG="数据/02_城市OSM/chengdu_osm.gpkg"
PG="PG:host=${PGHOST} port=${PGPORT} user=${PGUSER} dbname=${PGDATABASE}"

echo "[import] earthquakes (66,453) -> PostGIS（先不建空间索引，便于对比优化前计划）"
ogr2ogr -f PostgreSQL "${PG}" "${EQ_GPKG}" earthquakes \
  -nln earthquakes -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid

echo "[import] roads (7,685) -> PostGIS（SPATIAL_INDEX=NONE）"
ogr2ogr -f PostgreSQL "${PG}" "${OSM_GPKG}" roads \
  -nln roads -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid

echo "[import] hospitals (129) -> PostGIS"
ogr2ogr -f PostgreSQL "${PG}" "${OSM_GPKG}" hospitals \
  -nln hospitals -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid

echo "[import] 完成。请执行：psql -h 127.0.0.1 -U postgres -d gis -f 示例/第二季/2-05/sql/04_verify.sql"
