# 2-05 PostGIS 预演说明（环境前提，未在本机实跑）

本目录是给**有 Docker 与 PostgreSQL/PostGIS 的预演环境**准备的目标配置与脚本；本机（Windows + Python 3.12 + GDAL 3.13）**没有 Docker 与 PostgreSQL 服务端**，以下步骤均未在本机执行，`outputs/` 中的任何“耗时”都不是 PostGIS 实测值。

## 文件

| 文件 | 用途 |
|---|---|
| `docker-compose.yml` | 启动 `postgis/postgis:17-3.5`，端口仅绑 `127.0.0.1:5432`；`POSTGRES_PASSWORD` 仅从本地环境变量读取，无默认密码 |
| `preflight.ps1` | 预演主机一键脚本：启动容器 → 等 healthy → `sql/01_setup.sql` → `ogr2ogr` 导入（无空间索引）→ `sql/03_queries.sql` → `sql/04_verify.sql`，日志写入 `ops/plan_capture/` |
| `../sql/01_setup.sql` | 建 `postgis` 扩展与版本核对 |
| `../sql/02_import.sh` | bash 版导入命令（`SPATIAL_INDEX=NONE`，保证“优化前”无索引） |
| `../sql/03_queries.sql` | 三条查询优化前后 `EXPLAIN (ANALYZE, BUFFERS)`、GiST 索引 + `ANALYZE`、KNN `<->`、医院连接、物化视图与并发刷新 |
| `../sql/04_verify.sql` | 条数、年度计数、300 km/100 km 范围、索引方法、物化视图一致性核对 |

## 预演步骤（在预演机，不在本机）

1. 安装/启动 Docker Desktop，确认 `docker version` 可用。
2. 设置本地强密码（**不要写入仓库或截图**）：PowerShell `$env:POSTGRES_PASSWORD = "<本地强密码>"`；bash `export POSTGRES_PASSWORD='<本地强密码>'`。
3. 在仓库根执行 `pwsh -File 示例/第二季/2-05/ops/preflight.ps1`（或按 4–6 手动执行）。
   - 脚本要求在宿主机有 `ogr2ogr` 与 `psql`/`docker`；若没有 `ogr2ogr`，可在容器内装 `gdal-bin` 并挂载 `数据/` 后执行与 `sql/02_import.sh` 等价命令。
4. 核对 `ops/plan_capture/03_queries.log`：范围查询应出现 `idx_eq_geom`（Bitmap/Index Scan）；KNN 应出现 `Index Scan using idx_eq_geom` 且没有额外 Sort；连接查询应使用 GiST 索引；若 geography 表达式导致 Seq Scan，见 `sql/03_queries.sql` 中“投影列 + GiST”备选方案。
5. 把真实 Planning Time / Execution Time / Buffers / 返回行数回填 `outputs/postgis_plan_preview.md`，并更新 `outputs/summary.json` 的 `postgis_rehearsal`，再声称 PostGIS 步骤通过。
6. 收尾：`docker compose -f 示例/第二季/2-05/ops/docker-compose.yml down`（如需清除数据卷加 `-v`；只操作本地课程库）。

## 安全与合规

- 端口只绑 `127.0.0.1`，禁止改成 `0.0.0.0` 或公网可达；不连真实业务库。
- 密码只通过环境变量注入；仓库、日志、截图均不出现密码；`preflight.ps1` 不打印密码。
- 预演机实测前，不写“PostGIS 已通过/已加速 N 倍”；本机结果只代表 Python/DuckDB 等价实验。
