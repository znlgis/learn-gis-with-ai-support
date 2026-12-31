# 2-22 预演导入命令（环境前提：需 PostGIS 服务端；本机未执行）
# 1) 启动数据库（仅本机）：docker compose up -d db
# 2) 导入 OSM 公园（保留原属性与几何）：
ogr2ogr -f PostgreSQL "PG:host=127.0.0.1 port=5432 dbname=gis user=gis" "数据/02_城市OSM/chengdu_osm.gpkg" -nln osm_parks parks -lco GEOMETRY_NAME=geom -t_srs EPSG:4326
# 3) 若需与 schema 一致，可在 psql 中执行：
#    CREATE TABLE parks AS SELECT osm_id::bigint, name, area_m2, geom FROM osm_parks;
#    ALTER TABLE parks ADD PRIMARY KEY (osm_id);
#    CREATE INDEX parks_geom_gix ON parks USING GIST (geom);
# 4) 导入地震事件（先建 earthquakes 表，再 ogr2ogr -append）
# 5) 验证：SELECT postgis_full_version(); SELECT count(*) FROM parks; -- 预期 352
# 6) EXPLAIN (ANALYZE, BUFFERS) SELECT ... WHERE ST_DWithin(...) -- 预期 Index Scan using parks_geom_gix
# 7) 安全：Test-NetConnection 127.0.0.1 -Port 5432；docker compose config 确认未发布 0.0.0.0:5432
