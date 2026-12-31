-- 1-06 目标环境 SQL 清单（PostGIS 3.x / PostgreSQL 16；本机未实跑，需在预演环境执行）
-- 导入示例见 ops/README.md：osm_* 为 chengdu_osm.gpkg 各图层，eq 为地震 GPKG。
-- 空间参考：osm_* / eq 原生 EPSG:4326；米制计算统一 ST_Transform(..., 32648)。

-- 1 总量
SELECT count(*) AS parks FROM osm_parks;          -- 352
SELECT count(*) AS hospitals FROM osm_hospitals;  -- 129
SELECT count(*) AS pois FROM osm_pois;            -- 6942
SELECT count(*) AS eq FROM eq;                    -- 66453

-- 2 属性过滤
SELECT count(*) FROM osm_hospitals WHERE emergency = 'yes';       -- 16
SELECT count(*) FROM osm_parks WHERE area_m2 > 100000;           -- 26
SELECT count(*) FROM osm_parks WHERE name LIKE '%公园%';         -- 80

-- 3 范围查询（S2 外框）
WITH s2 AS (SELECT ST_MakeEnvelope(103.8787, 30.6100, 104.0511, 30.7250, 4326) AS geom)
SELECT count(*) FROM osm_parks, s2 WHERE ST_Intersects(osm_parks.geom, s2.geom);    -- 153
SELECT count(*) FROM osm_hospitals, s2 WHERE ST_Intersects(osm_hospitals.geom, s2.geom); -- 48
SELECT count(*) FROM osm_pois, s2 WHERE ST_Within(osm_pois.geom, s2.geom);          -- 2175

-- 4 米制邻近（EPSG:32648）：华西医院代表点 500 m 内 POI
-- 注意：本机独立验证用 representative_point；以下 SQL 用面质心 ST_Centroid，若要严格对齐代表点需自行取点。
SELECT count(*) FROM osm_pois p
WHERE ST_DWithin(
  ST_Transform(p.geom, 32648),
  ST_Transform((SELECT geom FROM osm_hospitals WHERE name = '华西医院' LIMIT 1), 32648), 500); -- 独立验证 21（以 representative_point 为圆心）

-- 5 最近邻（KNN）：成都中心点 104.0668, 30.5728 最近的地震
SELECT eq.place, eq.mag, eq.year, eq.depth_km
FROM eq
ORDER BY ST_Transform(eq.geom, 32648) <-> ST_Transform(ST_SetSRID(ST_MakePoint(104.0668, 30.5728), 4326), 32648)
LIMIT 1;  -- 独立验证：43 km SSE of Deyang, China / M4.8 / 2020 / depth 10.04 km / 约 49.34 km

-- 6 聚合：M≥6 / M≥7 / 深度 <10 km
SELECT count(*) FROM eq WHERE mag >= 6;        -- 1237
SELECT count(*) FROM eq WHERE mag >= 7;        -- 128
SELECT count(*) FROM eq WHERE depth_km < 10;   -- 1937

-- 7 1 km 缓冲并集面积
SELECT ST_Area(ST_Union(ST_Buffer(ST_Transform(geom, 32648), 1000))) / 1e6 AS km2 FROM osm_parks; -- 约 246.51

-- 8 空间连接：每院 1 km 内公园数（面到面 ST_DWithin）
SELECT h.name, count(p.*) AS parks_1km
FROM osm_hospitals h
LEFT JOIN osm_parks p
  ON ST_DWithin(ST_Transform(h.geom, 32648), ST_Transform(p.geom, 32648), 1000)
GROUP BY h.name ORDER BY parks_1km DESC LIMIT 10; -- 独立验证最多 12 个（成都市第七人民医院）

-- 9 年计数
SELECT year, count(*) FROM eq GROUP BY year ORDER BY year; -- 2015..2024 见 outputs/eq_year_counts.csv

-- 10 索引与计划（见 20_index_explain.sql）
CREATE INDEX IF NOT EXISTS idx_parks_geom ON osm_parks USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_hospitals_geom ON osm_hospitals USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_pois_geom ON osm_pois USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_eq_geom ON eq USING GIST (geom);
ANALYZE osm_parks; ANALYZE osm_hospitals; ANALYZE osm_pois; ANALYZE eq;