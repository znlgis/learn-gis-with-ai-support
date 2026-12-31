# 2-16｜GeoServer 进阶与矢量瓦片：权限、SLD、缓存、MVT

- 对应视频文案：[2-16 GeoServer 进阶与矢量瓦片](../../../视频文案/第二季/2-16_GeoServer进阶与矢量瓦片权限SLD缓存MVT.md)
- 演示入口：`python 示例/第二季/2-16/run.py`（从仓库根执行；支持任意 cwd）
- 本机实测状态：**本机部分实跑通过**（Python 3.12.16 + GDAL 3.13.4 + ogr2ogr，约 6.6 秒，退出码 0）：数据核对、Shapefile 打包、MVT 导出/回读、SLD/Compose/脚本静态校验
- 外部预演项（**环境前提，未在本机实跑**）：GeoServer 3.0.2 服务端（Docker 或 Java 17/21）、GeoWebCache 缓存/seeding/truncate、GeoServer REST 发布与权限验证（WFS/WMS/WFS-T）、Docker Compose 运行

## 这一集演示什么

先在本机用真实课程数据完成“不依赖 GeoServer”的硬核实测：核对 66,453 条地震与 7,685 条成都道路的字段、CRS、年份/震级分布与投影长度；用 `ogr2ogr -f MVT` 把 roads 导出为 zoom 10–14 的 83 个矢量瓦片文件，并用 GDAL MVT 驱动回读最大瓦片；同时生成 Shapefile 发布包 roads.zip。随后为环境前提步骤准备可审查的 GeoServer 3.0.2 预演资产：compose 编排、两套 SLD、REST 请求体、发布与权限验证 PowerShell 脚本、角色矩阵、缓存策略和 20 条上线预检清单，并如实说明**未在本机启动或验证 GeoServer 服务端**。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 0：环境与数据核对（本机实测） | 核对 earthquakes 66,453 条（EPSG:4326，字段含 mag/time_utc，mag 4.5–8.3、均值 4.804、最大深度 683.36 km，年份分布与 2024 年 141 条）；roads 7,685 条 LineString（投影到 EPSG:32648 总长 1,872.5 km，带 name 2,842 条，highway 前五类）；bbox 内地震 14 条 | 入口断言；`outputs/data_check.json`；`outputs/data_overview.png` |
| 步骤 1：本机 MVT 导出实测（不依赖 GeoServer） | `ogr2ogr -f MVT ... -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads`；统计 83 个文件（82 个 .pbf + metadata.json），回读最大瓦片 11/1615/840.pbf（4,440 要素、图层 roads）；补充导出地震 bbox 子集 76 个文件 | 83 个文件、1,144,285 字节；metadata minzoom=10/maxzoom=14/format=pbf；`outputs/mvt_test_log.txt`、`publish/mvt_roads/` |
| 步骤 2：GeoServer 3.0.2 启动与 REST 发布（环境前提，未在本机实跑） | 提供 3.0.2 compose（127.0.0.1:8080、SKIP_DEMO_DATA、密码来自环境变量）与 `scripts/publish_geoserver.ps1`（版本探测→建 workspace→上传 Shapefile zip→绑定样式→回读→GWC seed） | `config/geoserver-compose.yaml`、`scripts/publish_geoserver.ps1`、`config/rest/*.json`；状态码为预期、未验证 |
| 步骤 3：发布 Shapefile 图层（预演） | 生成 roads.zip（含 shp/shx/dbf/prj/cpg，UTF-8 属性）；脚本运行时按需生成 earthquakes.zip；REST 回读与 WFS 验证步骤写入脚本 | `publish/roads.zip`（741,957 字节）；脚本中 GET 回读与 WFS 路径；未对真实服务执行 |
| 步骤 4：SLD 样式与上传绑定（预演） | `config/quakes.sld`（3 条规则，mag 分档）、`config/roads.sld`（3 条规则，highway 分档）；XML 解析与字段引用校验；绑定请求体 bind_quakes/bind_roads | 两份 SLD XML 合法；字段 mag/highway 与真实数据一致；未向 GeoServer 上传 |
| 步骤 5：权限、GWC 与 MVT（预演） | 角色矩阵（匿名/viewer/admin）、`scripts/verify_permissions.ps1`（匿名读 200、匿名 WFS-T 401/403、viewer 403、admin 写允许）、GWC seed/truncate 请求体 | `config/layers.json`、`config/rest/gwc_seed_roads.json`、`config/rest/gwc_truncate_roads.json`、`scripts/verify_permissions.ps1`；状态码为预期、未验证 |
| 步骤 6（环境前提）：无 Docker/Java 17–21 的替代路径 | 本机替代证据为数据核对 + MVT 导出与回读 + SLD/配置静态校验；脚本通过 PowerShell AST 语法解析（需 UTF-8 BOM）；明确记录环境缺口 | `outputs/geoserver_dryrun_validation.json`（executed_against_live_geoserver: false）、`outputs/report.md`、`outputs/publish_security_checklist.md`、`outputs/ai_audit.md` |

## 运行方式

```powershell
python 示例/第二季/2-16/run.py
```

- 依赖：Python 3.12、GDAL/osgeo 3.13（含 ogr2ogr、MVT 驱动）、geopandas、matplotlib、PowerShell（仅用于脚本 AST 语法检查）；不联网；约 7 秒。
- 生成/覆盖：`publish/mvt_roads/`、`publish/mvt_quakes_bbox/`、`publish/roads.zip`、`outputs/*`；不修改 `数据/`。
- 预演（需另有 Docker 或 Java 17/21 环境）：设置环境变量 `GS_ADMIN_PASSWORD`（compose）及 `GS_URL`/`GS_USER`/`GS_PASS`（脚本）后执行 compose 与两份 ps1；密码不得写入仓库。

## 实测结果

- **earthquakes**：66,453 条 Point，EPSG:4326；年份 2015:7,121、2016:7,423、2017:6,356、2018:7,484、2019:7,188、2020:6,493、2021:8,936、2022:7,765、2023:7,546、2024:141（不完整）；mag 4.5–8.3、均值 4.804；深度最大 683.36 km、中位 14.29 km；reviewed 66,452、automatic 1；成都周边 bbox 14 条。
- **roads**：7,685 条 LineString，EPSG:4326；投影总长 **1,872.5 km**；带 name 2,842 条；highway 前五类 service 1,686、footway 1,348、residential 1,336、primary 605、unclassified 595。
- **MVT 导出**：**83 个文件**（82 个 .pbf + metadata.json），共 1,144,285 字节；metadata 的 vector_layers id=roads、minzoom=10、maxzoom=14、format=pbf；最大瓦片 11/1615/840.pbf（102,922 字节）回读为 roads 图层 4,440 要素，字段含 highway/name；10/807/420.pbf 100,309 字节。地震 bbox 子集导出 76 个文件（14 条）。
- **roads.zip**：741,957 字节，含 roads.shp/shx/dbf/prj/cpg，属性 UTF-8，可由 GeoServer Shapefile 数据存储读取（预演环境验证）。
- **静态校验**：两份 SLD XML 合法（各 3 条规则，分别引用 mag/highway）；compose 仅绑定 127.0.0.1:8080、无 0.0.0.0、密码来自环境变量、SKIP_DEMO_DATA=true；扫描 14 个配置/脚本文件未发现明文密码或个人绝对路径；两份 ps1 通过 PowerShell AST 解析（0 错误），但**未在真实 GeoServer 上执行**。
- **未验证**：GeoServer 3.0.2 的 version.json、REST 201/409、WFS 200、匿名 WFS-T 401/403、GWC seed 200/202、WMTS MVT 200 等状态码均为预期值，未在本机观察。

## 产物清单

- `outputs/summary.json`：本机实测数据、MVT 指标、静态校验摘要、未验证项与检查项。
- `outputs/data_check.json`：地震/道路字段、年份分布、震级/深度统计、bbox 地震、MVT metadata 与最大瓦片回读、roads.zip 信息。
- `outputs/mvt_test_log.txt`：ogr2ogr 命令、文件数/字节数、最大瓦片回读、roads.zip 信息与“GeoServer 未执行”声明。
- `outputs/data_overview.png`：成都路网、周边 14 条地震与年度记录分布（含 2024 不完整标注与署名）。
- `outputs/publish_security_checklist.md`：发布与安全检查清单（本机证据、预演步骤、URL、角色矩阵、缓存策略、20 条预检、常见错误）。
- `outputs/geoserver_dryrun_validation.json`：静态校验结果、预期但未验证的状态码、`executed_against_live_geoserver: false` 与原因。
- `outputs/report.md`：实测与预演报告（明确区分本机实测与环境前提）。
- `outputs/ai_audit.md`：AI 审计（已核对项、未验证项、典型错误与纠正）。
- `publish/mvt_roads/metadata.json`（及 82 个 .pbf 瓦片）、`publish/roads.zip`、`publish/mvt_quakes_bbox/`：本机 MVT 与发布包产物。
- 预演配置与脚本：`config/geoserver-compose.yaml`、`config/quakes.sld`、`config/roads.sld`、`config/layers.json`、`config/rest/*.json`、`scripts/publish_geoserver.ps1`、`scripts/verify_permissions.ps1`。

## 数据、许可与边界

- 使用数据：`数据/02_城市OSM/chengdu_osm.gpkg`（roads）、`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（earthquakes）。
- 许可与署名：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27，见 `数据/许可/OSM_ODbL_notice.txt`）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT，见 `数据/许可/USGS_earthquake_notice.txt`）；GeoServer 为开源软件（GPLv2）。
- 边界：本机只实测数据核对、Shapefile 打包、MVT 导出/回读与静态校验，**不声称 GeoServer/GWC/MVT 服务已部署成功**；不把 2024 年 141 条当地震完整年份；不在 EPSG:4326 上量道路长度；本机 MVT 是文件导出，不能替代服务端 WMTS/MVT 与权限/缓存验证；不向公网暴露 8080；配置与脚本不含密码/密钥/个人绝对路径；不安装重型依赖、不下载大文件。

## 外部环境与预演说明

- **环境前提（未在本机实跑）**：本机无 Docker 与 GeoServer，Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21）；因此 GeoServer 3.0.2 服务端、GeoWebCache 缓存/seeding/truncate、GeoServer REST 发布与权限验证（WFS/WMS/WFS-T）、Docker Compose 运行均只完成配置、脚本与静态校验，状态码均为预期值而非实测结果。
- 预演步骤：在具备 Docker（或 Java 17/21）的机器上设置 `GS_ADMIN_PASSWORD`，运行 `docker compose -f 示例/第二季/2-16/config/geoserver-compose.yaml up -d`，再设置 `GS_URL`/`GS_USER`/`GS_PASS` 运行 `scripts/publish_geoserver.ps1` 与 `scripts/verify_permissions.ps1`，把真实响应保存为证据后再把对应项标记为已验证。
- 降级路径：无 Docker/Java 17/21 时使用本机 GDAL 路径（数据核对 + MVT 导出/回读 + SLD 草稿 + 预检清单），并在报告中写明环境缺口；不得伪造 200/403 响应或 WMTS 瓦片。

## 作业与自检

- 作业要求的 ① 数据核对（66,453 / 7,685 / 字段 / CRS / 年份分布 / 震级范围 / 道路投影长度）、② 本机 MVT 导出（文件数、metadata、验证日志）、③ GeoServer 预演（环境不可用时提交“预演方案 + 无法执行原因 + 本机替代证据”）、④ 发布/安全清单（URL、图层名、字段、角色矩阵、缓存策略、常见错误）、⑤ AI 审计，均对应本示例产物。
- 自检命令：`python 示例/第二季/2-16/run.py`，末尾应打印 `OK: earthquakes=66453 roads=7685 mvt_files=83 mvt_zoom=10-14 roads_km=1872.5`；脚本断言 83 个文件、metadata zoom 10–14、最大瓦片回读、SLD 合法性、无明文密码等。
- 结构校验：`python 示例/verify_examples.py --ep 2-16`。
