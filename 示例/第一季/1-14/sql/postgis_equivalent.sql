-- 1-14 PostGIS 对照 SQL（环境前提：需 PostgreSQL + PostGIS 服务端；未在本机实跑）
-- 预演步骤（目标环境）：
--   1) docker compose -f 示例/第一季/1-14/config/postgis_compose.yml up -d
--   2) ogr2ogr -f PostgreSQL "PG:host=localhost port=5432 dbname=gis user=gis password=gis" \
--        数据/02_城市OSM/chengdu_osm.gpkg parks -nln parks -lco GEOMETRY_NAME=geom
--      （必须显式指定图层名 parks；否则默认导入 GPKG 首层 roads）
--   3) ogr2ogr -f PostgreSQL "PG:host=localhost port=5432 dbname=gis user=gis password=gis" \
--        数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg earthquakes -nln earthquakes -lco GEOMETRY_NAME=geom
--   4) psql -h localhost -U gis -d gis -f 示例/第一季/1-14/sql/postgis_equivalent.sql
-- 注意：本机未安装 Docker/PostgreSQL，以上命令未执行；结果以 DuckDB 同题基准为准。

CREATE INDEX IF NOT EXISTS parks_geom_gix ON parks USING GIST (geom);
CREATE INDEX IF NOT EXISTS hospitals_geom_gix ON hospitals USING GIST (geom);
CREATE INDEX IF NOT EXISTS earthquakes_geom_gix ON earthquakes USING GIST (geom);
ANALYZE parks; ANALYZE hospitals; ANALYZE earthquakes;

-- 0. 环境自检
SELECT postgis_full_version();

-- 1. 图层统计
SELECT 'parks' AS layer, count(*) AS n FROM parks
UNION ALL SELECT 'hospitals', count(*) FROM hospitals
UNION ALL SELECT 'roads', count(*) FROM roads
UNION ALL SELECT 'pois', count(*) FROM pois;

-- 2. 公园统计（预期：352 / 135 / 13.445）
SELECT count(*) AS n,
       count(*) FILTER (WHERE name IS NOT NULL AND name <> '') AS named,
       round(sum(area_m2::double precision) / 1e6, 3) AS km2
FROM parks;

-- 3. 面积 Top3（预期：凤凰山公园 150.3、百仁城市文化公园 112.6、成都露天音乐公园 38.5）
SELECT name, round(area_m2::double precision / 1e4, 1) AS ha
FROM parks ORDER BY area_m2::double precision DESC LIMIT 3;

-- 4. 距离与 DWithin：参考点 4326 → 32648（注意 ST_Transform 使用 EPSG 轴序，PostGIS 默认经度在前）
WITH ref AS (
  SELECT ST_Transform(ST_SetSRID(ST_MakePoint(104.051, 30.666), 4326), 32648) AS pt
)
SELECT name, round(ST_Distance(ST_Transform(geom, 32648), ref.pt)::numeric, 1) AS d_m
FROM hospitals, ref ORDER BY d_m LIMIT 3;  -- 预期首条 362.0 m

WITH ref AS (
  SELECT ST_Transform(ST_SetSRID(ST_MakePoint(104.051, 30.666), 4326), 32648) AS pt
)
SELECT count(*) AS parks_within_1km
FROM parks, ref
WHERE ST_DWithin(ST_Transform(geom, 32648), ref.pt, 1000);  -- 预期 7

-- 5. 地震统计与四川矩形（预期：66,453 / 1,237 / 52,398 / 31）
SELECT count(*) AS n, min(mag) AS mmin, max(mag) AS mmax,
       count(*) FILTER (WHERE mag >= 6) AS ge6,
       count(*) FILTER (WHERE depth_km < 70) AS shallow_lt70km
FROM earthquakes;

SELECT count(*) AS sichuan_n
FROM earthquakes
WHERE ST_Intersects(geom, ST_SetSRID(ST_MakeEnvelope(102.5, 29.5, 105.5, 32.0, 4326), 4326));

SELECT place, mag, year
FROM earthquakes
WHERE ST_Intersects(geom, ST_SetSRID(ST_MakeEnvelope(102.5, 29.5, 105.5, 32.0, 4326), 4326))
ORDER BY mag DESC LIMIT 3;

-- 6. 导出 ≥1 km² 公园（预期读回 2 条）
DROP TABLE IF EXISTS parks_big;
CREATE TABLE parks_big AS
SELECT name, area_m2::double precision AS area_m2, geom
FROM parks WHERE area_m2::double precision >= 1000000;
SELECT count(*), string_agg(name, ', ' ORDER BY name) FROM parks_big;
