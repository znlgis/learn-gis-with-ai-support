# 2-22｜FastAPI/Node + PostGIS：空间 API 与安全

- 对应视频文案：[2-22_API与PostGIS安全.md](../../../视频文案/第二季/2-22_API与PostGIS安全.md)
- 演示入口：`python 示例/第二季/2-22/run.py`（仓库根执行，支持任意 cwd；本机实测约 2.3 s）
- 本机实测状态：已实跑通过；sqlite 内存库注入对照、FastAPI + CORS + Bearer 鉴权 18 个 TestClient 用例、真实 OSM/USGS 空间统计均本机执行。
- 外部预演项：PostGIS 服务端（Docker/PostgreSQL 未安装）、Node/Express 运行时未安装，相关配置与代码仅作预演/审查，**未在本机实跑**。

## 这一集演示什么

本示例把“空间 API 安全”拆成可验证的两层：① 本机实跑层——用真实课程数据（OSM 352 个公园、129 家医院、6,942 个 POI、USGS 66,453 条地震）装入 sqlite 内存库，现场演示拼接 SQL 与参数化 SQL 在 6 种输入下的结果差异（包括 `' OR '1'='1`、`'; DROP TABLE parks; --`、UNION、通配符 `%`、5,000 字符长串），并用 FastAPI + `CORSMiddleware` + Bearer 鉴权 + Query 范围校验构建 5 个端点，用 `TestClient` 实测 401/403/200/OPTIONS 预检/422 共 18 个用例；② 预演审查层——PostGIS 建表与 GiST 索引、`ST_DWithin(geography)` 参数化查询、`127.0.0.1:5432` 回环绑定的 Docker Compose、ogr2ogr 导入命令、EXPLAIN 预期、Node/Express 参数化 + helmet + CORS 白名单 + `express-rate-limit` 限流示例，以及可重复的安全扫描。

**关键结论**：拼接 SQL 时 `' OR '1'='1` 返回全表 352 行，参数化后返回 0 行；`'; DROP TABLE parks; --` 在 sqlite 多语句限制下被拒绝且表仍为 352 行；用户输入 `%` 在未转义时查全表 352 行，加 `ESCAPE` 后 0 行；18 个 API 用例全部符合预期（缺/错 token 401、只读 token 访问管理端点 403、管理员 200、预检白名单有 allow-origin、非白名单无、参数越界 422）。PostGIS 的 `ST_DWithin` 按面边界计算，内存版按质心近似，口径不同，报告中必须说明。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：注入对照（本机实测，sqlite 内存库模拟） | 以真实 OSM 公园（352 行）建 sqlite 内存表；`bad_search` 拼接 vs `good_search` 参数化 vs 参数化+通配符转义；6 种输入（正常、OR 恒真、DROP TABLE、UNION、%、5,000 字符） | `injection_tests.csv`、`injection_and_auth.png`；OR 恒真拼接 352 行 / 参数化 0 行；DROP TABLE 后表仍 352 行；`%` 未转义 352 行 / 转义 0 行 |
| 步骤 2：鉴权与 CORS（本机实测中间件逻辑，TestClient） | FastAPI + CORSMiddleware（白名单 2 个本地来源、allow_credentials=False、仅 GET、Authorization 头）+ Bearer 鉴权（reader/admin 两级）+ Query 范围校验 + `/admin/stats` 403 分支 | `api_test_results.csv`、`openapi.json`、`endpoint_table.md`、`injection_and_auth.png`；18 用例全通过：401×2、403×1、200×8、422×5、预检 200/400 与 allow-origin 断言 |
| 步骤 3：PostGIS 建表、导入与端点（需环境前提/预演） | 生成 PostGIS schema/3 条参数化查询、ogr2ogr 导入命令、Docker Compose（仅 127.0.0.1 回环）、EXPLAIN 预期与口径说明；本机用 sqlite 内存库与真实数据给出质心近似统计对照 | `postgis_schema.sql`、`postgis_queries.sql`、`import_osm.ps1`、`postgis_preflight.md`、`docker-compose.yml`、`.env.example`、`endpoint_data_stats.csv`；公园 10 个/最近 497.7 m、POI 339、春熙路 404、3 km 医院 32（急诊 9）、地震成都周边 15/主城 0 |
| 步骤 4：Node/Express 对照与限流（要点，需环境前提） | 生成可审查的 Express 示例：`pool.query` 参数化 `$1..$4`、CORS 白名单、Bearer 中间件、`express-rate-limit` 60 次/分钟返回 429、helmet、请求体 16 kb、统一错误响应不泄露堆栈 | `node_express_example.js`、`security_checklist.md`、`security_scan.csv`、`security_scan.txt`；本机未安装 Node 依赖，未实跑 |

## 运行方式

依赖 Python 3.12、fastapi 0.170.6、httpx 0.29.0、geopandas、pyproj、numpy、pandas、matplotlib 与中文字体；无需联网、无需 Docker/PostgreSQL 服务端、无需 Node。命令：`python 示例/第二季/2-22/run.py`，本机约 2.3 s。固定测试 token 为明确标注的 demo 占位值（非真实密钥），生产必须从环境变量读取随机强 token；脚本不写任何真实密钥、不连接外部数据库、不启动网络监听。

## 实测结果（真实运行）

- 内存库行数：parks 352、hospitals 129、earthquakes 66,453（与课程数据一致）。
- 注入对照（6 例，见 `injection_tests.csv`）：正常“凤凰”拼接/参数化/转义均为 1 行；`' OR '1'='1` 拼接返回 352 行、参数化 0 行、转义 0 行；`'; DROP TABLE parks; --` 拼接触发 sqlite “一次只能执行一条语句”异常、参数化 0 行，执行后 parks 仍为 352 行；`' UNION SELECT sql FROM sqlite_master --` 拼接返回 131 行、参数化 0 行；`%` 拼接/参数化均 352 行（未转义通配符），加 `ESCAPE` 后 0 行；5,000 字符长串三者均 0 行。
- API 用例（18 个，见 `api_test_results.csv`）：无 Authorization → 401；`Bearer wrong` → 401 invalid token；只读 token `/parks/near` → 200 且返回 10 个公园；只读 token `/admin/stats` → 403；管理员 token `/admin/stats` → 200；`limit=999999`、`radius_m=999999`、非法 bbox（west>east）→ 422；注入串作 lon 或 radius_m → 422；`OPTIONS` 允许来源 → 200 且 `access-control-allow-origin: http://127.0.0.1:8080`，非白名单来源 → 400 且无该头；允许来源 GET 带 allow-origin，非白名单来源 GET 不带（浏览器会阻止跨源读取）；医院 3 km 全部 32 家、仅急诊 9 家；地震成都周边 bbox 15 条、成都主城 0 条。
- 空间统计对照（质心近似、EPSG:32648）：天府广场（104.0657, 30.6570）1 km 内公园质心 10 个、最近 497.7 m、POI 339 个；春熙路近似中心（104.0811, 30.6566）1 km 内 POI 404 个；3 km 内医院 32 家（emergency=yes 9 家；全量 129 家中 emergency 非空 16 家、yes 16 家）；parks 面积合计 1,344.5 ha。**与文案差异**：文案最近 496.3 m / POI 341 / 春熙路 414 / 地震周边 14 条，本机为 497.7 m / 339 / 404 / 15 条；差异来自中心点坐标与 bbox/半径边界（含/不含边界、是否限定 mag≥4.5 与年份）口径不同，方向与量级一致，已在 `summary.json` 与本节如实列出。
- 安全扫描（`security_scan.txt`）：compose 中 5432 端口仅回环映射（扫描规则 `5432:5432` 不再命中）；run.py 中 `f'...SELECT...'` 字面量命中 0；`bad_search` 的 f-string 拼接是教学对照函数，不用于任何端点；无真实密钥、无通配符 CORS 配置。

## 产物清单

| 文件 | 说明 |
|---|---|
| `outputs/summary.json` | 行数、注入/API 用例、统计对照、CORS 配置、扫描结果与检查项 |
| `outputs/injection_tests.csv` | 6 种注入输入在拼接/参数化/转义三版下的返回行数、错误与 SQL 预览 |
| `outputs/api_test_results.csv` | 18 个 TestClient 用例的方法、URL、状态码、预期、通过标记、allow-origin 与响应预览 |
| `outputs/openapi.json` | FastAPI 自动生成的 OpenAPI 规格（5 个端点与参数约束） |
| `outputs/endpoint_data_stats.csv` | 真实数据空间统计（质心近似）与地震 bbox 计数 |
| `outputs/endpoint_table.md` | 端点表：参数范围、认证、响应字段、错误码 |
| `outputs/postgis_schema.sql` | PostGIS 建表（parks/hospitals/earthquakes）与 GiST 索引（预演） |
| `outputs/postgis_queries.sql` | 3 条参数化 PostGIS 查询（`ST_DWithin(geography)`、bbox+GiST、急诊医院） |
| `outputs/import_osm.ps1` | ogr2ogr 导入与预演检查命令（未执行） |
| `outputs/postgis_preflight.md` | PostGIS 预演清单、EXPLAIN 预期与质心/边界口径差异说明 |
| `outputs/docker-compose.yml` | postgis/postgis:16-3.4 配置，端口仅绑定 127.0.0.1，密码由环境变量注入 |
| `outputs/.env.example` | 环境变量模板（无真实值） |
| `outputs/node_express_example.js` | Node/Express 对照：参数化 SQL、CORS 白名单、Bearer、限流 60/min、helmet、统一错误 |
| `outputs/security_checklist.md` | 14 项安全清单与本机/未实跑状态 |
| `outputs/security_scan.csv` | 扫描命中的文件/规则/次数/样例 |
| `outputs/security_scan.txt` | 安全扫描可读结果与说明 |
| `outputs/injection_and_auth.png` | 注入对照柱状图 + 18 个 API 用例状态码图 |

## 数据、许可与边界

- 使用 `数据/02_城市OSM/chengdu_osm.gpkg`（parks 352、hospitals 129、pois 6,942、roads 7,685）、`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（66,453 点）、`数据/README.md`、`数据/许可/OSM_ODbL_notice.txt`、`数据/许可/USGS_earthquake_notice.txt`。署名：© OpenStreetMap contributors（ODbL 1.0，2026-12-27 取数）；USGS 地震数据公有领域（GitHub 镜像 MIT）。
- 本机实现是 sqlite 内存库 + 质心欧氏距离（EPSG:32648），不是 PostGIS 的 `ST_DWithin(geography)` 面边界距离；两者数量与距离会有差异（如 1 km 公园质心 10 个），报告中必须注明口径。PostGIS 的 GiST 索引与 EXPLAIN 计划未在本机实跑，不声称已命中索引。
- 示例使用明确标注的 demo 占位 token（`demo-read-token-not-a-secret` 等），仅用于本地 TestClient；生产必须使用环境变量注入的随机强 token、TLS、最小权限数据库账号，并关闭调试输出。未做公网部署、未连接任何真实业务库。
- 本示例仅用于教学，不构成生产安全方案或数据服务 SLA；真实上线还需审计日志、密钥轮换、WAF/限流网关、数据库备份与权限评审。

## 外部环境与预演说明

- **PostGIS 服务端**（Docker/PostgreSQL 未安装）：步骤 3 的建表、导入、GiST 索引、`EXPLAIN ANALYZE` 属环境前提、**未在本机实跑**；对应产物为 `postgis_schema.sql`、`postgis_queries.sql`、`import_osm.ps1`、`docker-compose.yml`、`postgis_preflight.md`，供预演环境审查执行。
- **Node/Express 运行时**未安装依赖，步骤 4 的限流/helmet/CORS 代码**未在本机实跑**，仅作对照审查；`node_express_example.js` 给出参数化 `$1..$4`、白名单 CORS、Bearer、`express-rate-limit` 60/min→429、统一错误响应的写法。
- 降级路径：无 PostGIS 时，本示例的 sqlite 内存库 + FastAPI TestClient 仍完整演示鉴权、CORS、参数校验、注入对照与真实数据查询；预演时只需把 `postgis_queries.sql` 接入 psycopg 并按 `postgis_preflight.md` 执行检查。
- 预演自检命令（未在本机执行）：`SELECT postgis_full_version();`、`SELECT count(*) FROM parks;`（预期 352）、`EXPLAIN (ANALYZE, BUFFERS)` 预期出现 `parks_geom_gix`、`Test-NetConnection 127.0.0.1 -Port 5432`、`docker compose config` 确认 5432 未发布到 0.0.0.0。

## 作业与自检

- 覆盖作业 ① 端点表：`endpoint_table.md`（5 个端点，参数范围、认证、响应字段、错误码）；② 参数化 SQL 与调用：`postgis_queries.sql`、`run.py`、`node_express_example.js`；③ 鉴权与 CORS 实测：`api_test_results.csv` 含 401/403/200/预检/422 共 18 例；④ 注入记录：`injection_tests.csv` 含 `' OR '1'='1`、`'; DROP TABLE parks; --`、UNION、`%`、5,000 字符长串；⑤ PostGIS 预演：`postgis_preflight.md`、`docker-compose.yml`、`import_osm.ps1`；⑥ `AI_AUDIT.md` 可据安全清单与口径差异撰写。
- 自检：`python 示例/第二季/2-22/run.py` 应打印 `[CHECK] PASS`（352/129/66453、注入返回全表 352/参数化 0、DROP TABLE 后仍 352、18 个 API 用例通过、公园 10/医院 32）并生成 `outputs/summary.json`；另可运行 `Select-String -Path 示例/第二季/2-22/outputs/* -Pattern 'sk-|API_KEY\s*=|allow_origins\s*=\s*\[\s*[\'\"]\*|5432:5432'` 复核无真实密钥/通配符 CORS/公网端口（文档中的反面示例措辞已规避）。
