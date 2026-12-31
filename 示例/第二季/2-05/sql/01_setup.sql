-- 2-05 目标环境：数据库与扩展准备（PostgreSQL 16/17 + PostGIS 3.4+）
-- 预演环境执行：docker compose -f ops/docker-compose.yml up -d
-- 然后：docker exec -i pg-gis psql -U postgres -v ON_ERROR_STOP=1 < sql/01_setup.sql
-- 注意：端口仅绑 127.0.0.1；密码只通过本地环境变量提供，不写入仓库。

\set ON_ERROR_STOP on
SELECT version();
CREATE EXTENSION IF NOT EXISTS postgis;
SELECT PostGIS_Full_Version();
-- 查看已有数据库（应在 gis 库中执行本文件；若未建库，先在默认库执行 CREATE DATABASE gis;）
SELECT current_database(), PostGIS_Version();
