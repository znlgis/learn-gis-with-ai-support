# 1-11｜从图层到服务：GeoServer 发布 WMS/WFS，让一个 URL 替你出图给数

- 对应视频文案：[1-11_从图层到服务.md](../../../视频文案/第一季/1-11_从图层到服务.md)
- 演示入口：`python 示例/第一季/1-11/run.py`（仓库根目录执行，约 2–3 秒）
- 本机实测状态：**步骤 1–3 已实测通过（源数据核对、Shapefile 导出与 ZIP、SLD XML 校验与本地等效预览）**；步骤 4–7 属**环境前提，未在本机实跑**
- 外部预演项：Docker、GeoServer 3.0.2、WMS/WFS/Capabilities 在线请求

## 这一集演示什么

把课程 OSM 图层变成可发布服务：用 GDAL 导出带 UTF-8 编码和完整 `.prj/.cpg` 的 Shapefile，剥离无关字段并把每个图层打成不套目录的 ZIP；准备 Warm Orange 公园 SLD 与分级道路 SLD 并做 XML 校验；再用 `ops/` 中的 docker-compose、REST 发布脚本与请求清单，在预演环境发布 `chengdu:parks` 与 `chengdu:roads_major`、用 WMS GetMap 出图、用 WFS GetFeature 给数。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1（已实测）：核对源数据 | 读取 GPKG `parks`/`roads` 与 `roads_major.geojson`：352 / 7685 / 2081，CRS 均 EPSG:4326；命名公园 135、面积 13.445 km²（命名 9.93 km²） | `outputs/summary.json` |
| 步骤 2（已实测）：导出 Shapefile 与精简字段 | `ogr2ogr` 导出 parks（name,leisure,area_m2）、roads_major（name,highway,oneway,lanes,maxspeed）、roads 子集（name,highway,oneway；1633 条），逐个检查 `.shp/.shx/.dbf/.prj/.cpg`、字段 ≤10 字符、ZIP 无嵌套目录 | `site/geoserver_data/parks/`、`roads_major/`、`roads/`、`zips/*.zip`、`outputs/export_manifest.json` |
| 步骤 3（已实测）：准备 SLD 样式 | `sld/parks.sld`、`sld/roads_major.sld`；ElementTree 校验命名空间、NamedLayer、CssParameter name 与颜色；失败样例缺命名空间被识别；Python 本地等效预览 | `sld/*.sld`、`outputs/sld_validation.json`、`outputs/sld_style_preview.png` |
| 步骤 4（需预演）：启动 GeoServer | `ops/docker-compose.yml`（docker.osgeo.org/geoserver:3.0.2，127.0.0.1:8080）；**未在本机实跑** | `ops/docker-compose.yml`、`ops/README.md` |
| 步骤 5（需预演）：四层发布 parks 与 roads_major | `ops/rest_publish.py`（建 workspace、上传 ZIP 到 file.shp、上传并绑定 SLD）与清单步骤；**未在本机实跑** | `ops/rest_publish.py`、`outputs/publish_checklist.md` |
| 步骤 6（需预演）：WMS GetMap 验证 | `ops/verify_requests.ps1` 与 `outputs/wms_wfs_requests.md` 给出 WMS 1.3.0 请求（含 EPSG:4326 轴序警告）；**未实跑，无 WMS 返回图** | `outputs/wms_wfs_requests.md`、`ops/verify_requests.ps1` |
| 步骤 7（需预演）：WFS 与 Capabilities 验证 | 提供 GetCapabilities、WFS GetFeature 命令与预期（352/2081）；**未实跑，无 Capabilities/WFS 输出** | `outputs/wms_wfs_requests.md`、`outputs/publish_checklist.md` |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网；需要 PATH 中有 ogr2ogr
python 示例/第一季/1-11/run.py
```

- 依赖：Python 3.12、GDAL 3.13+（`ogr2ogr` CLI）、geopandas、numpy、pandas、matplotlib。
- 耗时：本机约 2–3 秒；产出写入本集 `outputs/` 与 `site/geoserver_data/`（可被 GeoServer 发布的导出件）。
- 自检：控制台 56 个 `[CHECK] PASS`，退出码 0。

## 实测结果

- 源数据：`parks` 352（135 个命名公园，全部 13.445 km²，命名 9.93 km²）、`roads` 7685、`roads_major` 2081；三者 CRS 均为 EPSG:4326。
- 导出：`parks.shp` 352 条，字段 `name, leisure, area_m2`；`roads_major.shp` 2081 条，字段 `name, highway, oneway, lanes, maxspeed`；`roads.shp` 按 `highway IN ('primary','secondary','tertiary','trunk','motorway')` 过滤得 **1633** 条（primary 605、tertiary 429、secondary 409、trunk 188、motorway 2）。`roads_major` 额外含 `trunk_link` 等 448 条 link 道路，因此 2081 ≠ 1633，报告须写明口径。
- ZIP（无顶层目录）：`parks.zip` 68,757 B、`roads_major.zip` 234,635 B、`roads.zip` 204,855 B。
- SLD 校验：两份 SLD 解析通过且带 `http://www.opengis.net/sld` 命名空间，CssParameter `name` 合法、颜色为十六进制；`invalid_missing_namespace.sld` 被识别为“根元素缺少 SLD 命名空间”。
- **未实测项**：GeoServer 启动、REST 发布、WMS GetMap、WFS GetFeature、GetCapabilities 均未在本机执行；本示例不输出伪造的 `parks.png`、`wms_cap.xml`、`parks_wfs.geojson`。`outputs/sld_style_preview.png` 是 Python 按 SLD 配色规则的本地预览，**不是 GeoServer 出图**。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 源数据核对、导出清单、SLD 校验、预演状态与预期要素数 |
| `outputs/export_manifest.json` | 三个图层的源、字段、要素数、CRS、文件与 ZIP 字节数 |
| `outputs/sld_validation.json` | 两份 SLD 校验结果与失败样例检测 |
| `outputs/sld_style_preview.png` | 按 SLD 配色渲染的成都公园与主要道路本地等效预览（含图例、OSM 署名与非 WMS 声明） |
| `outputs/publish_checklist.md` | 《GeoServer 服务发布清单》作业骨架（已实测项与待预演项分开） |
| `outputs/wms_wfs_requests.md` | 预演环境 WMS/WFS/Capabilities 请求命令、轴序说明与预期结果（未实跑） |
| `site/geoserver_data/parks/`、`roads_major/`、`roads/` | Shapefile 导出件（.shp/.shx/.dbf/.prj/.cpg） |
| `site/geoserver_data/zips/parks.zip`、`roads_major.zip`、`roads.zip` | 用于 GeoServer 上传的 ZIP（无嵌套目录） |
| `sld/parks.sld`、`sld/roads_major.sld`、`sld/invalid_missing_namespace.sld`、`sld/README.md` | SLD 样式与失败样例 |
| `ops/docker-compose.yml`、`ops/rest_publish.py`、`ops/verify_requests.ps1`、`ops/README.md` | 预演环境编排、REST 发布与验证脚本 |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`、`roads_major.geojson`、`parks.geojson`：© OpenStreetMap contributors，ODbL 1.0（`数据/许可/OSM_ODbL_notice.txt`）；发布服务与任何公开地图都必须保留署名与许可说明。
- 边界：本机无 Docker/GeoServer，发布、GetMap、GetFeature、Capabilities 均未实际运行；REST 脚本与 compose 是预演材料而非已验证脚本。`roads.shp` 口径与 `roads_major` 不同；WMS 1.3.0 + EPSG:4326 的 BBOX 轴序为 lat,lon，写反可能空白或报错，需在预演环境实际验证后再写入报告。
- Docker 编排不写明文口令；GeoServer 管理员口令与账号按官方镜像/现场环境配置，不进入仓库或截图。

## 外部环境与预演说明

- 预演步骤：`ops/README.md` 给出启动、上传 ZIP、用 `rest_publish.py` 发布并绑定 SLD、运行 `verify_requests.ps1` 的完整命令；预期图层 `chengdu:parks`（352）与 `chengdu:roads_major`（2081），WMS/WFS 成功响应须在预演环境实际生成后再补入报告。
- 降级路径：无 Docker 时用 `run.py` 完成导出与 SLD 校验，用 `sld_style_preview.png` 做课堂展示，并如实说明“服务未启动、未实跑”；不要用本示例的本地预览图冒充 WMS 返回。

## 作业与自检

- 对应“作业与验收”：`outputs/publish_checklist.md` 已覆盖必含内容 ①–⑨ 的骨架与已实测项，待预演环境补上 WMS 图片、Capabilities 片段、WFS 输出与失败案例记录；`outputs/export_manifest.json`、`sld/*.sld`、`site/geoserver_data/zips/*.zip` 可直接作为配套提交物。
- 自检命令：`python 示例/第一季/1-11/run.py`；在预演环境执行 `powershell -File 示例/第一季/1-11/ops/verify_requests.ps1` 后，用 `Select-String -Path outputs/wms_cap.xml -Pattern "chengdu:parks"` 与 WFS `features` 计数（应为 352）复核。