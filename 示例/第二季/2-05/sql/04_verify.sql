-- 2-05 目标环境：核对查询（部分可在本机 Python/DuckDB 对账）
-- 预演环境：psql -h 127.0.0.1 -U postgres -d gis -f 示例/第二季/2-05/sql/04_verify.sql
\set ON_ERROR_STOP on
\pset pager off

-- 1) 数据条数与震级范围（应为 66453 / 4.5 / 8.3）
SELECT count(*) AS earthquakes, min(mag) AS min_mag, max(mag) AS max_mag,
       count(*) FILTER (WHERE mag >= 6) AS m6, count(*) FILTER (WHERE mag >= 7) AS m7
FROM earthquakes;

-- 2) 道路与医院数量（应为 7685 / 129）
SELECT (SELECT count(*) FROM roads) AS roads, (SELECT count(*) FROM hospitals) AS hospitals;

-- 3) 逐年计数（2024 仅 141 条，不完整）
SELECT year, count(*) AS total, count(*) FILTER (WHERE mag >= 6) AS m6
FROM earthquakes GROUP BY year ORDER BY year;

-- 4) 300 km 内：全部 172、M>=6 2；100 km 内 7；最大 M6.6
SELECT count(*) FILTER (WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000)) AS within_300km_all,
       count(*) FILTER (WHERE mag >= 6 AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000)) AS within_300km_m6,
       count(*) FILTER (WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 100000)) AS within_100km_all,
       max(mag) FILTER (WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000)) AS max_mag_300km
FROM earthquakes;

-- 5) 索引存在性与方法（应为 gist）
SELECT tablename, indexname, indexdef FROM pg_indexes
WHERE tablename IN ('earthquakes', 'hospitals', 'roads') ORDER BY tablename, indexname;

-- 6) 物化视图与基表逐年计数一致（应返回 0 行）
SELECT m.year, m.total AS mv_total, b.total AS base_total, m.m6 AS mv_m6, b.m6 AS base_m6
FROM mv_eq_year m
JOIN (SELECT year, count(*) AS total, count(*) FILTER (WHERE mag >= 6) AS m6 FROM earthquakes GROUP BY year) b USING (year)
WHERE m.total <> b.total OR m.m6 <> b.m6;

-- 7) 医院 1 km 内地震数（全部 0；total_pairs 应为 0）
SELECT count(*) AS hospitals_with_eq_within_1km
FROM (
  SELECT h.name, count(e.event_id) AS cnt
  FROM hospitals h LEFT JOIN earthquakes e ON ST_DWithin(h.geom::geography, e.geom::geography, 1000)
  GROUP BY h.name HAVING count(e.event_id) > 0
) t;
