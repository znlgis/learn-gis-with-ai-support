# AI_AUDIT｜2-05 PostGIS 性能调优

## 文案中“AI 翻车回答”的 4 类问题与本示例的对策

| AI 典型错误 | 风险 | 本示例如何避免 / 验证 |
|---|---|---|
| `CREATE INDEX ... USING btree (geom)` | 空间列用 B-tree 无法支持范围/KNN | 目标 SQL 一律 `USING gist (geom)`，并在 `sql/04_verify.sql` 查 `pg_indexes` 的 indexdef 核对方法；本机以 cKDTree（球面空间索引）演示同类“空间粗筛 + 精判”思想 |
| 不改 `ST_Distance < 3` 为 `ST_DWithin`，或用 `enable_seqscan=off` 强行“变快” | 索引不生效或语义仍错 | 目标 SQL 用 `ST_DWithin(geom::geography, ref::geography, 300000)`；不写 `enable_seqscan=off`；本机复算错误写法命中 181 条、正确 172 条，用数字说明单位错误 |
| 把 4326 上的 3 当成 3 公里 | 语义错误（实际约 287×332 km 半径/半宽范围） | `wrong_unit_query.png` 与报告第 3 节给出 3° 平面圆（181 条）vs 300 km（172 条、M≥6 2 条）对比；DuckDB 复算一致 |
| 建议 `SELECT *`、加无用索引、不做 `ANALYZE` 就声称“3 秒→30 毫秒” | 无证据的性能结论 | 本机不伪造 PostGIS 耗时：PostGIS 部分全部标注“环境前提，未在本机实跑”，`postgis_plan_preview.md` 仅留回填表；本机基准只报 Python 中位耗时（重复 200/50/25 次）并说明其局限，不承诺固定加速比 |

## 额外防线

- **本机实测 vs 目标环境严格分区**：`outputs/` 中所有耗时来自 Python/DuckDB；SQL/ops 只是可审查的目标配置；`report.md`、`summary.json`、`README.md`、`meta.unverified_external` 四处一致声明“未在本机实跑”。
- **结果一致性先于性能**：三条查询都断言“暴力 == 索引”的结果/顺序完全一致，再比较耗时；避免“加速了但答案错”。
- **反例与边界**：解释 DuckDB 无索引下推时仍为 Sequential Scan（不把 DuckDB 的 Seq Scan 说成 PostGIS GiST 无效）；说明 2024 年 141 条不完整、全球目录≠成都风险；不输出密码、不暴露 0.0.0.0。
- **可审计性**：`explain_duckdb.txt` 保留原始 EXPLAIN 文本；`benchmark.csv` 记录重复次数与行数；`sql/03_queries.sql` 注明 geography 表达式可能不走索引时的“投影列 + GiST”备选方案。
