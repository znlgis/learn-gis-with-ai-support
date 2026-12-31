# 2-19｜API、测试与 Docker：把空间算法包成别人敢调用的接口

- 对应视频文案：[2-19_API测试与Docker.md](../../../视频文案/第二季/2-19_API测试与Docker.md)
- 演示入口：`python 示例/第二季/2-19/run.py`（从仓库根执行，约 26 秒）
- 本机实测状态：✅ 已实跑（FastAPI 0.170.6 + TestClient + pytest 9.2.0 + 注入 bug 验证 + 地图）
- 外部预演项：uvicorn + curl、Docker / docker compose（环境前提，未在本机实跑）

## 这一集演示什么

把成都 OSM 公园/医院与 USGS 地震目录包成只读空间 API：`/healthz` 真实读取内存数据规模，`/parks` 分页与中文模糊查询，`/parks/near` 质心等距近似距离排序，`/earthquakes` 用 1° 网格索引 + bbox 精确过滤；再用 6 个精确断言测试锁住契约，并通过注入 3 个 bug 验证测试会变红。核心口径：REST 是契约——输入、输出、错误、上限都要写清；测试必须断言具体数字与 422，不能只判 200 或“非空”。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：输入与数据规模核对 | 用 osgeo.ogr 读取 `chengdu_osm.gpkg` 的 parks/hospitals 与地震 GPKG；核对 352/135/129/16/66,453/5,432 | `outputs/summary.json` 的 `data_scale`；终端 CHECK |
| 步骤 2：环境准备（本机实测口径） | 本机已有 fastapi 0.170.6、httpx 0.29.0、pytest 9.2.0，直接实跑；依赖写入 `requirements.txt` | `outputs/pytest_output.txt` |
| 步骤 3：应用与端点 | `app/main.py` 实现 /healthz、/parks、/parks/near、/earthquakes 与 /parks/{osm_id}；运行时配置 CONFIG 支持 bug 注入 | 13 个 TestClient 场景写入 `outputs/endpoints_demo.json`、`outputs/openapi.json`、`outputs/api_contract.md` |
| 步骤 4：测试（六个用例） | `tests/test_api.py`：健康检查精确计数、分页、中文查询、附近公园、地震默认 bbox + min_mag、非法 bbox/limit/radius | `python -m pytest tests/test_api.py -q` → 6 passed（`outputs/pytest_output.txt`） |
| 步骤 5：uvicorn + curl 与注入 bug 验证（预演） | 注入 bug 已本机实跑：默认 bbox 改 0、取消 limit 上限、删 min_mag 过滤，分别挂 1/1/1 个用例，同时注入挂 2 个；uvicorn+curl 仅给出预演命令 | `outputs/bug_injection.json`、`outputs/curl_preview.txt`；uvicorn/curl 未实跑 |
| 步骤 6：Docker（需预演/环境前提） | 提供 `Dockerfile`、`compose.yaml`、`.env.example` 草案，端口只绑 127.0.0.1，数据以只读卷挂载 | 配置可审查；本机未安装 Docker，未执行 build/up |

## 运行方式

```powershell
# 在仓库根目录
python 示例/第二季/2-19/run.py
# 单独跑测试
python -m pytest 示例/第二季/2-19/tests/test_api.py -q
```

依赖：Python 3.12、GDAL/OGR（osgeo）、fastapi、httpx、pytest、matplotlib、shapely（均本机已有）。不需要联网。实测耗时约 26–33 秒（其中 pytest 约 12 秒）。

## 实测结果

- 数据规模：parks 352（有名称 135，最大凤凰山公园 1,503,010.4 m²）、hospitals 129（emergency=yes 16）、earthquakes 66,453 点、非空 1° 网格 5,432。
- `/healthz` → 200，`{"status":"ok","data":{"parks":352,"hospitals":129,"quake_cells":5432}}`。
- `/parks?limit=2` → total 352，第二条为“人民公园”，area_m2=114,196.3；`q=凤凰山` → 1 条“凤凰山公园”，area_m2=1,503,010.4。
- `/parks/near?lon=104.0657&lat=30.6570&radius_m=1000&limit=3` → count=10，最近为无名称公园 osm_id 993208574、面积 11,682.7 m²。**距离实测 496.4 m**（原始 496.3907 m）；视频文案写 496.3 m，差异来自取整/实现口径，未硬凑数字。
- `/earthquakes` 默认 bbox → 14 条，首条 mag 5.8、depth_km 12.0、place “48 km W of Linqiong, China”、time_utc 2022-06-01T09:00:08Z；min_mag=5.0 → 4 条；成都主城 bbox → 0 条。
- 非法 bbox → 422 `invalid bbox`；limit=0 → 422；limit=101 → 422；radius_m=999999 → 422；未知 osm_id → 404 `park not found`。
- 测试：6 passed；注入 bug 后基线 6/6、bbox=0 挂 1、limit 上限取消挂 1、删 min_mag 挂 1、三 bug 同注挂 2（`test_earthquakes_default_bbox` 与 `test_invalid_bbox_and_limits`）。

## 产物清单

- `outputs/summary.json`：关键数字、bug 注入结果、环境版本与外部未实跑声明。
- `outputs/pytest_output.txt`：pytest 六用例实跑输出（6 passed）。
- `outputs/bug_injection.json`：5 种配置（基线 + 3 单 bug + 全注入）的通过/失败明细。
- `outputs/endpoints_demo.json`：13 个 TestClient 请求的路径、参数、状态码与响应体。
- `outputs/openapi.json`：FastAPI 自动生成的 OpenAPI 文档。
- `outputs/api_contract.md`：端点、参数范围、响应字段与错误码契约表。
- `outputs/parks_near_map.png`：天府广场 1 km 内 10 个公园质心、最近无名公园与等距近似圆。
- `outputs/earthquakes_bbox_map.png`：默认 bbox 内 14 条地震（大小=震级、颜色=深度）与主城 0 条标注。
- `outputs/curl_preview.txt`：uvicorn + curl 预演命令与预期输出。

## 数据、许可与边界

- 数据：`数据/02_城市OSM/chengdu_osm.gpkg`（parks 352、hospitals 129，© OpenStreetMap contributors，ODbL 1.0，取于 2026-12-27）；`数据/02_城市OSM/parks.geojson`、`hospitals.geojson`、`pois.geojson`、`roads_major.geojson`（同许可）；`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（66,453 点，USGS 公有领域，GitHub 镜像 MIT，2024 年仅到镜像抓取时点）。
- 边界：`/parks/near` 为质心等距近似（111,320×cos(lat) m/度经度、110,540 m/度纬度），不是边界最近点、步行距离或测绘级距离；地震目录为 M≥4.5 不全目录，主城 0 条不等于无地震风险；API 仅本地教学、未做认证与公网部署（认证/CORS/SQL 注入见 2-22）；数据更新后验收数字需重算。

## 外部环境与预演说明

- uvicorn + curl 对外服务：本机未安装 uvicorn，未启动对外服务；预演命令与预期见 `outputs/curl_preview.txt`，逻辑层已由 TestClient 覆盖。
- Docker / docker compose 构建与启动：本机未安装 Docker，未执行构建与启动；提供 `Dockerfile`（基于 osgeo/gdal 镜像以自带 GDAL 绑定）、`compose.yaml`（`127.0.0.1:8000:8000`、数据只读挂载、healthcheck、只读根文件系统）与 `.env.example`（API_TOKEN 留空）。预演验证顺序：`docker compose up -d --build` → `docker compose ps` → `curl.exe -s http://127.0.0.1:8000/healthz` → `docker compose logs --tail=50 api`，并确认 .env 未入库、镜像无密钥、端口未暴露 0.0.0.0。

## 作业与自检

本示例对应作业《空间 API 文档 + 测试 + Docker 草案》：`app/main.py`、`tests/test_api.py`（6 个用例）、`requirements.txt`、`.env.example`、`Dockerfile`、`compose.yaml`、`README.md`、`AI_AUDIT.md` 均已给出。自检命令：`python 示例/第二季/2-19/run.py`，确认终端全部 `[CHECK] PASS`、`outputs/pytest_output.txt` 含 `6 passed`、`outputs/bug_injection.json` 中三个单 bug 均至少挂 1 个用例；并搜索 `sk-|password|secret` 确认无真实密钥。
