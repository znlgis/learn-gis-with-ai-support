-- 1-14 DuckDB Spatial 作业参考 SQL（5 条核心查询 + 导出 + 读回验证）
-- 运行前提：DuckDB 2.x，已安装/加载 spatial 扩展；路径从仓库根执行。
-- 运行方式示例：duckdb < sql/duckdb_analysis.sql
LOAD spatial;
SET geometry_always_xy = true;

-- 0. 环境自检
SELECT extension_name, loaded, installed FROM duckdb_extensions() WHERE extension_name = 'spatial';
SELECT ST_AsText(ST_Point(104.06, 30.67)) AS point_wkt;

-- 1. 图层统计（parks 352 / hospitals 129 / roads 7685 / pois 6942）
SELECT 'parks' AS layer, count(*) AS n FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks')
UNION ALL SELECT 'hospitals', count(*) FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='hospitals')
UNION ALL SELECT 'roads', count(*) FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='roads')
UNION ALL SELECT 'pois', count(*) FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='pois')
UNION ALL SELECT 'water', count(*) FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='water')
UNION ALL SELECT 'universities', count(*) FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='universities');

-- 2. 公园统计：352 个、命名 135 个、面积合计 13.445 km²
SELECT count(*) AS n,
       count(*) FILTER (WHERE name IS NOT NULL AND name <> '') AS named,
       round(sum(CAST(area_m2 AS DOUBLE)) / 1e6, 3) AS km2
FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks');

-- 3. 面积 Top3 与 ≥1 km² 筛选（area_m2 源为字符串，必须 CAST）
SELECT name, round(CAST(area_m2 AS DOUBLE) / 1e4, 1) AS ha
FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks')
ORDER BY CAST(area_m2 AS DOUBLE) DESC LIMIT 3;

SELECT count(*) AS n, string_agg(name, ', ' ORDER BY name) AS names
FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks')
WHERE CAST(area_m2 AS DOUBLE) >= 1000000;

-- 4. 距离与 DWithin：宽窄巷子 (104.051, 30.666) → EPSG:32648（UTM 48N）米制
WITH ref AS (
  SELECT ST_Transform(ST_SetCRS(ST_Point(104.051, 30.666), 'EPSG:4326'), 'EPSG:32648') AS pt
)
SELECT name, round(ST_Distance(ST_Transform(geom, 'EPSG:32648'), ref.pt), 1) AS d_m
FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='hospitals'), ref
ORDER BY d_m LIMIT 3;

WITH ref AS (
  SELECT ST_Transform(ST_SetCRS(ST_Point(104.051, 30.666), 'EPSG:4326'), 'EPSG:32648') AS pt
)
SELECT count(*) AS parks_within_1km
FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks'), ref
WHERE ST_DWithin(ST_Transform(geom, 'EPSG:32648'), ref.pt, 1000);

-- 5. 地震统计与四川矩形筛选
SELECT count(*) AS n, round(min(mag), 2) AS mmin, round(max(mag), 2) AS mmax,
       count(*) FILTER (WHERE mag >= 6) AS ge6,
       count(*) FILTER (WHERE depth_km < 70) AS shallow_lt70km
FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg');

SELECT year, count(*) AS n
FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg')
GROUP BY year ORDER BY year;

WITH zone AS (
  SELECT ST_SetCRS(ST_GeomFromText('POLYGON((102.5 29.5, 105.5 29.5, 105.5 32.0, 102.5 32.0, 102.5 29.5))'), 'EPSG:4326') AS geom
)
SELECT count(*) AS n
FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'), zone
WHERE ST_Intersects(ST_SetCRS(geom, 'EPSG:4326'), zone.geom);

WITH zone AS (
  SELECT ST_SetCRS(ST_GeomFromText('POLYGON((102.5 29.5, 105.5 29.5, 105.5 32.0, 102.5 32.0, 102.5 29.5))'), 'EPSG:4326') AS geom
)
SELECT place, mag, year
FROM ST_Read('数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'), zone
WHERE ST_Intersects(ST_SetCRS(geom, 'EPSG:4326'), zone.geom)
ORDER BY mag DESC LIMIT 3;

-- 6. 导出 ≥1 km² 公园为 GPKG 并读回（输出目录可改为自己的 out/）
COPY (
  SELECT name, CAST(area_m2 AS DOUBLE) AS area_m2, geom
  FROM ST_Read('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks')
  WHERE CAST(area_m2 AS DOUBLE) >= 1000000
) TO '示例/第一季/1-14/outputs/parks_big.gpkg' WITH (FORMAT GDAL, DRIVER 'GPKG');
SELECT count(*), string_agg(name, ', ' ORDER BY name)
FROM ST_Read('示例/第一季/1-14/outputs/parks_big.gpkg');

-- 7. GeoParquet 边界：GeoParquet 用 ogr2ogr 生成，再用 read_parquet 计数
--    ogr2ogr -f Parquet 示例/第一季/1-14/outputs/parks.geoparquet 数据/02_城市OSM/parks.geojson -lco GEOMETRY_ENCODING=WKB
SELECT count(*) FROM read_parquet('示例/第一季/1-14/outputs/parks.geoparquet');
-- 反例：DuckDB COPY ... (FORMAT PARQUET) 写出的普通 parquet 不是 GeoParquet，
-- 本机 ST_Read('...parquet') 报 Could not open GDAL dataset（内置 GDAL 无 Parquet 驱动）。
