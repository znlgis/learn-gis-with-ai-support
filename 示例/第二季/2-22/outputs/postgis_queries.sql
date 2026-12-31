-- 2-22 参数化 PostGIS 查询（%s 由 psycopg 传入；本机未连接 PostGIS 服务端实跑）
-- 1) /parks/near：按面边界最近距离（geography，米）
SELECT osm_id, name, area_m2,
       ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS dist_m
FROM parks
WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
ORDER BY dist_m LIMIT %s;

-- 2) /earthquakes：bbox + 最小震级，走 GiST 索引
SELECT event_id, time_utc, lon, lat, mag, depth_km, place FROM earthquakes
WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
  AND ST_Intersects(geom, ST_MakeEnvelope(%s, %s, %s, %s, 4326))
  AND mag >= %s ORDER BY mag DESC LIMIT %s;

-- 3) /hospitals/near：附近 3 km 且有急诊的医院
SELECT osm_id, name, emergency,
       ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS dist_m
FROM hospitals WHERE emergency = true
  AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
ORDER BY dist_m LIMIT %s;
