-- 2-22 PostGIS 预演脚本（环境前提：Docker/PostgreSQL 服务端未在本机实跑）
-- 仅绑定本机回环，不要把 5432 发布到公网；密码通过环境变量传入，不写入仓库。
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE IF NOT EXISTS parks (osm_id bigint PRIMARY KEY, name text, area_m2 double precision, geom geometry(MultiPolygon, 4326));
CREATE TABLE IF NOT EXISTS hospitals (osm_id bigint PRIMARY KEY, name text, emergency boolean, geom geometry(Polygon, 4326));
CREATE TABLE IF NOT EXISTS earthquakes (event_id text PRIMARY KEY, time_utc timestamptz, lat double precision, lon double precision, depth_km double precision, mag double precision, place text, geom geometry(Point, 4326));
CREATE INDEX IF NOT EXISTS parks_geom_gix ON parks USING GIST (geom);
CREATE INDEX IF NOT EXISTS hospitals_geom_gix ON hospitals USING GIST (geom);
CREATE INDEX IF NOT EXISTS earthquakes_geom_gix ON earthquakes USING GIST (geom);
