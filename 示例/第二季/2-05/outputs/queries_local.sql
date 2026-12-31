-- 2-05 本地等价 SQL（在 DuckDB Spatial 2.0.1 上实跑，不是 PostGIS 结果）
-- 数据装载：
--   CREATE TABLE earthquakes AS SELECT event_id, time_utc, year, lat, lon, depth_km, mag, place, ST_Point(lon, lat) AS geom
--     FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg', layer='earthquakes');
--   CREATE TABLE roads AS SELECT * FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='roads');
-- 本地 DuckDB 无 geography 类型与 ST_DWithin(geography)，用 haversine 表达式等价换算；PostGIS 目标 SQL 见 sql/03_queries.sql。

-- 1) 范围查询：300 km 内、M>=6
SELECT count(*) FROM earthquakes WHERE mag >= 6 AND 2*6371008.8*asin(sqrt(pow(sin(radians(lat-30.67)/2),2)+cos(radians(30.67))*cos(radians(lat))*pow(sin(radians(lon-104.0)/2),2))) <= 300000;

-- 2) KNN：M>=6 最近 10 次
SELECT event_id, mag, depth_km, place, 2*6371008.8*asin(sqrt(pow(sin(radians(lat-30.67)/2),2)+cos(radians(30.67))*cos(radians(lat))*pow(sin(radians(lon-104.0)/2),2)))/1000.0 AS dist_km FROM earthquakes WHERE mag >= 6 ORDER BY dist_km LIMIT 10;

-- 3) 物化视图等价：按年汇总
CREATE TABLE mv_eq_year AS SELECT year, count(*) AS total, sum(CASE WHEN mag >= 6 THEN 1 ELSE 0 END) AS m6 FROM earthquakes GROUP BY year ORDER BY year;
SELECT * FROM mv_eq_year ORDER BY year;

-- 4) 错误写法（4326 上把 3 度当 3 km）：结果为 3 度缓冲区内的地震数，不是 3 km
SELECT count(*) FROM earthquakes WHERE ST_Distance(geom, ST_Point(104.0, 30.67)) < 3.0;
