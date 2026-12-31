-- 2-05 目标环境：三条查询的前后对比 + 物化视图（PostgreSQL 16/17 + PostGIS 3.4+）
-- 环境前提：本机未安装 Docker/PostgreSQL，本文件未在本机实跑；请在预演环境执行并把真实计划/耗时回填 outputs/postgis_plan_preview.md。
-- 执行：PAGER=cat psql -h 127.0.0.1 -U postgres -d gis -f 示例/第二季/2-05/sql/03_queries.sql
-- 不要把真实密码写入本文件；使用 PGPASSWORD 环境变量或 ~/.pgpass（本地）。

\set ON_ERROR_STOP on
\pset pager off

-- ============================================================
-- 0. 优化前基线核对（应与本机 Python/DuckDB 结果一致）
-- ============================================================
SELECT count(*) AS earthquakes,
       min(mag) AS mag_min, max(mag) AS mag_max,
       count(*) FILTER (WHERE mag >= 6) AS m6,
       count(*) FILTER (WHERE mag >= 7) AS m7
FROM earthquakes;
SELECT count(*) AS roads FROM roads;
SELECT count(*) AS hospitals FROM hospitals;

-- 确认 earthquakes 上没有空间索引（应为空或只有主键）
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'earthquakes';

-- ============================================================
-- 1. 范围查询：ST_DWithin + geography（单位米）
--    错误对照（不要用于结论）：
--      WHERE ST_Distance(geom, ST_SetSRID(ST_MakePoint(104,30.67),4326)) < 3   -- 3 是度，不是 3 km！
-- ============================================================
\echo '--- [1-before] 范围查询：优化前（无 GiST，期望 Seq Scan）---'
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT count(*) AS n_within_300km_m6
FROM earthquakes
WHERE mag >= 6
  AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000);

-- 作为对照：用 100 km 与 300 km 核对结果数（Python 实测 100 km 内 7、300 km 内 172、M>=6 2）
SELECT count(*) AS n_within_300km_all
FROM earthquakes
WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000);

-- ============================================================
-- 2. 建 GiST 索引并 ANALYZE（不 ANALYZE 就下结论是常见错误）
-- ============================================================
\echo '--- [index] 建 GiST 索引 ---'
CREATE INDEX idx_eq_geom ON earthquakes USING gist (geom);
ANALYZE earthquakes;

-- 若还需要让 geography 表达式走索引（可选，预演机视计划决定）：
-- CREATE INDEX idx_eq_geog ON earthquakes USING gist ((geom::geography));
-- ANALYZE earthquakes;
-- 注意：ST_DWithin(geom::geography, ...) 里的强制转换可能使 idx_eq_geom 不被使用；
-- 若预演机仍为 Seq Scan，请优先使用下面的“投影列 + GiST”方案：
-- ALTER TABLE earthquakes ADD COLUMN geom_32648 geometry(Point, 32648)
--   GENERATED ALWAYS AS (ST_Transform(geom, 32648)) STORED;
-- CREATE INDEX idx_eq_geom_32648 ON earthquakes USING gist (geom_32648);
-- 查询改为：ST_DWithin(geom_32648, ST_Transform(ST_SetSRID(ST_MakePoint(104.0,30.67),4326), 32648), 300000)
-- 注意：300 km 的球面/平面差异在 UTM 48N 边缘会引入几百米误差，教学口径可接受但需说明。

\echo '--- [1-after] 范围查询：优化后（期望 Bitmap/Index Scan using idx_eq_geom）---'
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT count(*) AS n_within_300km_m6
FROM earthquakes
WHERE mag >= 6
  AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography, 300000);

-- 显式查看索引方法
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'earthquakes' AND indexname = 'idx_eq_geom';

-- ============================================================
-- 3. KNN 最近邻：<-> 距离算子 + GiST，LIMIT 10（M>=6）
-- ============================================================
\echo '--- [2-before] KNN：优化前（无索引，全表排序）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT event_id, mag, depth_km, place
FROM earthquakes
WHERE mag >= 6
ORDER BY geom <-> ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)
LIMIT 10;

\echo '--- [2-after] KNN：优化后（期望 Index Scan using idx_eq_geom，无额外 Sort）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT event_id, mag, depth_km, place
FROM earthquakes
WHERE mag >= 6
ORDER BY geom <-> ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)
LIMIT 10;

-- 返回 10 行 + 球面公里数复核（注意：<-> 在 4326 上是度距离，仅用于近邻排序；公里数用 geography 复算）
SELECT event_id, mag, depth_km, place,
       ROUND((ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)::geography) / 1000.0)::numeric, 2) AS dist_km
FROM earthquakes
WHERE mag >= 6
ORDER BY geom <-> ST_SetSRID(ST_MakePoint(104.0, 30.67), 4326)
LIMIT 10;

-- ============================================================
-- 4. 空间连接：医院 1 km 内地震数（多为 0，仅作连接与性能演示）
--    先给 hospitals 建 GiST 索引（否则连接一侧全表扫）
-- ============================================================
\echo '--- [index] hospitals GiST ---'
CREATE INDEX idx_hosp_geom ON hospitals USING gist (geom);
ANALYZE hospitals;

\echo '--- [3-before] 空间连接：优化前（earthquakes 已经建索引前的结果仅供参考；若需无索引对照，请先 DROP INDEX idx_eq_geom 后执行本段再重建）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT h.name, count(e.event_id) AS eq_cnt
FROM hospitals h
LEFT JOIN earthquakes e
  ON ST_DWithin(h.geom::geography, e.geom::geography, 1000)
GROUP BY h.name
ORDER BY eq_cnt DESC
LIMIT 10;

-- 说明：本段在已有 idx_eq_geom 时执行；要得到真正“优化前”计划，请在预演机先 DROP INDEX idx_eq_geom;
-- 跑一次同一 EXPLAIN，再 CREATE INDEX idx_eq_geom ON earthquakes USING gist (geom); ANALYZE earthquakes; 后再跑。
-- 若 geography 表达式未走索引，可按上面 2 的投影列方案；或先用 4326 度近似 bbox 预过滤（1 km 约 0.009°）再精确判定，注意纬度修正。

-- 结果行数核对（129 家医院，全部 eq_cnt=0，与本机 Python 一致）
SELECT count(*) AS hospitals_checked, sum(eq_cnt) AS total_pairs
FROM (
  SELECT h.name, count(e.event_id) AS eq_cnt
  FROM hospitals h LEFT JOIN earthquakes e ON ST_DWithin(h.geom::geography, e.geom::geography, 1000)
  GROUP BY h.name
) t;

-- ============================================================
-- 5. 物化视图：按年汇总（10 行；含 M>=6 计数）
-- ============================================================
\echo '--- [4] 物化视图 mv_eq_year ---'
DROP MATERIALIZED VIEW IF EXISTS mv_eq_year;
CREATE MATERIALIZED VIEW mv_eq_year AS
SELECT year, count(*) AS total, count(*) FILTER (WHERE mag >= 6) AS m6
FROM earthquakes
GROUP BY year
ORDER BY year;
CREATE UNIQUE INDEX idx_mv_eq_year ON mv_eq_year (year);
ANALYZE mv_eq_year;
SELECT * FROM mv_eq_year ORDER BY year;

-- 先测一次全量 REFRESH，再测并发刷新（需上面唯一索引）
EXPLAIN (ANALYZE, BUFFERS) REFRESH MATERIALIZED VIEW mv_eq_year;
EXPLAIN (ANALYZE, BUFFERS) REFRESH MATERIALIZED VIEW CONCURRENTLY mv_eq_year;
SELECT count(*) AS mv_rows FROM mv_eq_year;

\echo '--- [5] 慢查询排查演示：看计划节点、估算 vs 实际行数、Buffers ---'
-- 人工检查要点：
-- 1) 范围查询应出现 idx_eq_geom（Bitmap Index Scan 或 Index Scan）；若仍是 Seq Scan，检查是否 geography 转换阻止索引使用；
-- 2) KNN 应出现 Index Scan using idx_eq_geom，Order By: geom <-> 'POINT(...)'，不应有额外 Sort；
-- 3) 空间连接看是否对 earthquakes 使用 GiST 索引扫描；嵌套循环大表会爆炸；
-- 4) 记录 Planning Time / Execution Time / Buffers，回填 outputs/postgis_plan_preview.md。
