# PostGIS 预演环境结果回填表（未在本机实跑）

> 本文件由 `run.py` 自动生成，用于预演环境记录真实 EXECUTION TIME / BUFFERS 与返回行数。
> 所有 `待预演环境回填` 字段在本机为空，**不是** 本机实测结果；本机实测只到 Python/DuckDB 层（见 `benchmark.csv`、`explain_duckdb.txt`）。

| 步骤 | 查询 | 优化前计划（预演机） | 优化后计划（预演机） | 返回行数 | 耗时（前→后） |
|---|---|---|---|---|---|
| 3/4 | 300 km 内 M≥6 计数 | 待预演环境回填（期望 Seq Scan） | 待预演环境回填（期望 Bitmap Index Scan on idx_eq_geom） | 2（已由 Python/DuckDB 核对） | 待预演环境回填 |
| 5 | M≥6 KNN 最近 10 | 待预演环境回填 | 待预演环境回填（期望 Index Scan，无额外 Sort） | 10（见 knn_top10.csv） | 待预演环境回填 |
| 6 | 129 医院 1 km 内地震数 | 待预演环境回填（期望 Seq Scan/嵌套循环） | 待预演环境回填（期望 GiST 索引扫描） | 全部 0（已由 Python 核对） | 待预演环境回填 |
| 6 | 物化视图 mv_eq_year | 每次 GROUP BY 全表 | 直接查 10 行物化表；REFRESH CONCURRENTLY 需唯一索引 | 10 行（见 mv_eq_year.csv） | 待预演环境回填 |

## 本机已核对的“结果正确性”数字（可直接用于预演机对账）

- earthquakes 66,453 条；min(mag) 4.5、max(mag) 8.3；M≥6 = 1,237；M≥7 = 128。
- roads 7,685 条；hospitals 129 个。
- 距成都中心 (104.0, 30.67) 300 km 内全部 172 条、其中 M≥6 2 条、最大 M6.6；100 km 内 7 条。
- 129 家医院 1 km 内地震数均为 0（合计 0 对）。
- 错误写法 `ST_Distance(geom, pt) < 3`（4326 平面度数）覆盖半径 3° 的圆，本数据命中 181 条（±3° 方框参照为 187 条），半宽约 287.2 km（经向）× 331.7 km（纬向），不是 3 km。
