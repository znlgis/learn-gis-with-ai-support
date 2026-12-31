-- 1-06 步骤 7：索引与 EXPLAIN（需在 PostGIS 预演环境执行；本机未实跑）
-- 不要伪造耗时；建议每条查询运行多次取中位数，并记录节点类型。

\timing on

-- 7.1 地震范围计数：建索引后 EXPLAIN
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM eq WHERE ST_Intersects(geom, ST_MakeEnvelope(103, 30, 105, 31, 4326));

-- 7.2 去掉索引（事务内，最后回滚）再 EXPLAIN，用于对比 Seq Scan 与 Index/Bitmap Scan
BEGIN;
DROP INDEX IF EXISTS idx_eq_geom;
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM eq WHERE ST_Intersects(geom, ST_MakeEnvelope(103, 30, 105, 31, 4326));
ROLLBACK;

-- 7.3 公园范围过滤（小表可能仍走 Seq Scan，取决于统计信息与选择率）
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM osm_parks WHERE ST_Intersects(geom, ST_MakeEnvelope(103.8787, 30.6100, 104.0511, 30.7250, 4326));

-- 7.4 反例：在 WHERE 中对 geom 套 ST_Transform 会让普通 GiST 索引失效
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM osm_pois WHERE ST_DWithin(ST_Transform(geom, 32648), ST_Transform(ST_SetSRID(ST_MakePoint(104.051, 30.666), 4326), 32648), 500);
-- 改进：建表达式索引，或增加 EPSG:32648 的 geometry 列并建索引
-- CREATE INDEX idx_pois_geom_32648 ON osm_pois USING GIST (ST_Transform(geom, 32648));

-- 7.5 记录模板（运行后手工回填，不要预填）：
-- query | index_before_ms | index_after_ms | plan_nodes | run_count