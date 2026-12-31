# GeoServer 服务发布清单（1-11 作业骨架）

> 本机实测：步骤 1–3（数据核对、Shapefile 导出、SLD XML 校验与本地预览）。
> **环境前提，未在本机实跑**：步骤 4–7（Docker/GeoServer 启动、REST 发布、WMS GetMap、WFS/Capabilities）。以下 `[ ]` 待在预演环境勾选并附证据。

## 1. 工作区与图层

- Workspace：`chengdu`（新建）；Store：Shapefile Store（上传 ZIP，ZIP 内不套目录）。
- [ ] `chengdu:parks` 已发布，要素数 352，原生/发布 CRS 均 EPSG:4326；
- [ ] `chengdu:roads_major` 已发布，要素数 2081，原生/发布 CRS 均 EPSG:4326；
- 另导出 `roads/roads.zip`（1633 条，GPKG roads 按 5 类 highway 过滤）作为口径对照，不默认发布。

## 2. 导出文件（本机已实测）

- `site/geoserver_data/parks/parks.shp`（含 .shx/.dbf/.prj/.cpg），ZIP：`site/geoserver_data/zips/parks.zip`；字段 `name, leisure, area_m2`。
- `site/geoserver_data/roads_major/roads_major.shp`，ZIP：`site/geoserver_data/zips/roads_major.zip`；字段 `name, highway, oneway, lanes, maxspeed`。
- `site/geoserver_data/roads/roads.shp`，ZIP：`site/geoserver_data/zips/roads.zip`；字段 `name, highway, oneway`。
- 所有字段名 ≤10 字符，编码 UTF-8（.cpg），CRS EPSG:4326（.prj）；逐项见 `outputs/export_manifest.json`。

## 3. SLD 样式（本机已校验 XML）

- `sld/parks.sld`：Title `Parks Orange`，填充 `#f59e0b`、fill-opacity 0.75、描边 `#92400e`、stroke-width 1.5。
- `sld/roads_major.sld`：Title `Roads Major`，trunk 红 / primary 橙 / secondary 琥珀 / 其余灰。
- 校验结果见 `outputs/sld_validation.json`；`sld/invalid_missing_namespace.sld` 演示缺少 SLD 命名空间会被识别为失败。
- [ ] 预演环境：通过 REST 上传样式、绑定到图层，并在 Layer Preview 中确认 `Parks Orange` 生效。

## 4. 启动与发布（预演环境）

```powershell
$env:GEOSERVER_PASSWORD = "<现场输入，勿写入仓库>"
docker compose -f 示例/第一季/1-11/ops/docker-compose.yml up -d
$env:GEOSERVER_URL = "http://localhost:8080/geoserver"; $env:GEOSERVER_USER = "admin"
python 示例/第一季/1-11/ops/rest_publish.py
```

详细步骤、WMS/WFS 请求与预期见 `ops/README.md` 与 `ops/verify_requests.ps1`。

## 5. WMS / WFS 验收（预演环境，待执行）

- [ ] WMS GetMap（1.3.0、EPSG:4326、BBOX 轴序 minLat,minLon,maxLat,maxLon=30.59,103.97,30.76,104.14）返回非空 PNG 且可见橙色公园；
- [ ] 把 BBOX 轴序写反（103.97,30.59,104.14,30.76）观察空白/报错，记录失败与修复；
- [ ] WMS GetCapabilities 含 `chengdu:parks` 与 `chengdu:roads_major`；
- [ ] WFS GetFeature（application/json，srsName=EPSG:4326）返回 features 数 `parks=352`、`roads_major=2081`；
- [ ] 服务元数据/免责声明含 `© OpenStreetMap contributors (ODbL 1.0)` 署名；
- [ ] 无管理口令、无内网敏感地址写入报告或截图。

## 6. 本机未实跑声明

- 本机无 Docker、无 GeoServer；`outputs/` 中没有任何 WMS 返回图片、Capabilities XML 或 WFS GeoJSON；`outputs/sld_style_preview.png` 为 Python 本地等效预览，不是 GeoServer 出图。
- `outputs/wms_wfs_requests.md` 中的请求为可复制命令与预期，不代表已执行成功。
- 失败案例（轴序写反、图层名大小写）需在预演环境实际触发后记录，本清单不预填实测结论。
