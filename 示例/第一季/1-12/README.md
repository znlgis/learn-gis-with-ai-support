# 1-12｜不会前端也能做 WebGIS？用 100 行 HTML 做出能点、能开关的最小地图

- 对应视频文案：[1-12_不会前端也能做WebGIS.md](../../../视频文案/第一季/1-12_不会前端也能做WebGIS.md)
- 演示入口：`python 示例/第一季/1-12/run.py`（仓库根目录执行，约 13–16 秒；需要本机 Edge 无头模式）
- 本机实测状态：**步骤 1、2、3、5 已实测通过**（数据核对、站点与本地 HTTP 服务、Edge 真实渲染截图与浏览器内自检）；步骤 4（GeoServer WMS/WFS）为**环境前提，未在本机实跑**
- 外部预演项：GeoServer（步骤 4 WMS/WFS 叠加）；外网仅在“OSM 底图”勾选时需要，离线时可用空白底图

## 这一集演示什么

用 `site/index.html` + `site/app.js` + 本地 Leaflet 1.9.4 + 三个课程 GeoJSON 做一个能点、能开关、带署名与图例的最小 WebGIS：公园点击显示名称与面积（公顷），医院点击显示名称与急诊状态，主要道路点击显示名称与等级；右上角图层控件可分别开关公园、医院、主要道路与底图；GeoServer WMS 叠加做成默认关闭的可选开关。`run.py` 自动起 `ThreadingHTTPServer`、做 HTTP 200/404 检查、用 Edge `--dump-dom --selftest=1` 验证图层开关/弹窗/控件/署名，并截取联网底图与离线底图两张 1440×900 截图。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1（已实测）：核对数据与字段 | parks 352（命名 135，13.445 km²）、hospitals 129（命名 123，急诊 yes 16，空值 113）、roads_major 2081，均为 EPSG:4326 | `outputs/summary.json` |
| 步骤 2（已实测）：搭建目录与本地服务 | `site/data/` 复制三个 GeoJSON，`site/vendor/` 本地化 Leaflet 1.9.4（无 CDN 依赖）；`run.py` 启动本地 HTTP 服务并检查 200/404 | `outputs/local_server_log.txt`、`site/` |
| 步骤 3（已实测）：最小页面 | `site/index.html` + `site/app.js` + `site/style.css`；图层控件、弹窗、图例、OSM 署名；Edge 真实渲染与浏览器内自检 | `outputs/webgis_screenshot.png`、`outputs/webgis_screenshot_offline.png`、`outputs/summary.json` |
| 步骤 4（需预演）：接入 GeoServer WMS/WFS | 页面内提供“GeoServer WMS 叠加（预演环境，默认关闭）”勾选框（`L.tileLayer.wms`，version 1.3.0，图层 `chengdu:parks`）；WMS/WFS 服务未启动，未实跑；WFS 代码示例见 `ops/geoserver_integration.md` | `site/app.js`、`ops/geoserver_integration.md`、`outputs/summary.json` |
| 步骤 5（已实测）：排错检查清单 | HTTP 响应码（含 404 反例）、`file://` 限制、坐标顺序、字段空值处理均写入日志与说明；页面用 `?basemap=0` 支持离线 | `outputs/local_server_log.txt`、`outputs/summary.json` |

## 运行方式

```powershell
# 方式 A（推荐，一键复现 + 自检 + 截图）：仓库根目录执行
python 示例/第一季/1-12/run.py

# 方式 B（手动起服务并在浏览器交互）
cd 示例/第一季/1-12/site
python -m http.server 8000
# 打开 http://localhost:8000/index.html?basemap=1 （需联网加载 OSM 瓦片）
# 或 http://localhost:8000/index.html?basemap=0 （空白底图，完全离线）
```

- 依赖：Python 3.12、geopandas、numpy、pandas、Pillow、Chromium 系浏览器（自动查找 Edge/Chrome，也可用环境变量 `EXAMPLE_BROWSER` 指定浏览器可执行文件路径）；找不到浏览器时 `run.py` 会明确断言失败并提示安装路径，页面本身仍可手动用 `python -m http.server` 打开。
- 耗时：本机约 13–16 秒（主要是 Edge 无头两次启动）；若不跑浏览器可手动用 `python -m http.server`。
- 自检：控制台 42 个 `[CHECK] PASS`，退出码 0。
- 联网：页面本身与 Leaflet 已本地化；仅 OSM 底图瓦片需联网，断网时 `?basemap=0` 仍能完整显示三个矢量图层。

## 实测结果

- 数据核对：parks 352（135 个命名，面积 13.445 km²）；hospitals 129（命名 123，`emergency=='yes'` 16、空值 113）；roads_major 2081；CRS 均 EPSG:4326。
- HTTP 自检：`/index.html`、`/app.js`、`/vendor/leaflet.js`、三个 GeoJSON 均 **200**，不存在的 `/data/not-exist.geojson` 返回 **404**；HTTP 返回的 parks 含 352 个要素。
- 浏览器自检（Edge `--dump-dom` + `?basemap=0&selftest=1`）：`loaded`（352/129/2081）、`toggleParkLayer`、`toggleAllLayers`、`popups`（每个 feature 均有非空 popup）、`parkPopup`（凤凰山公园 / 150.3 公顷）、`hospitalPopup`（有急诊）、`layerControl`、`attribution`（OSM + ODbL 1.0）、`legend`、`basemapLayer`、`noErrors` 全部为 **true**，`ok=true`。
- 截图：`webgis_screenshot.png` 与 `webgis_screenshot_offline.png` 均为 **1440×900**；联网版可见 OSM 街道底图、橙色公园、红色医院、蓝色主干道、右上图层控件与右下“图例”；离线版可见空白底图与三个矢量图层。
- 预演未实跑：GeoServer 的 WMS 叠加未连接 8080 服务，页面默认不勾选；未伪造 WMS 返回图或 WFS 响应。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 数据核对、HTTP 检查、浏览器自检结果、截图尺寸与预演状态 |
| `outputs/webgis_screenshot.png` | Edge 无头截图（含 OSM 底图、三图层、图层控件、图例、署名） |
| `outputs/webgis_screenshot_offline.png` | Edge 无头截图（空白底图，完全离线） |
| `outputs/local_server_log.txt` | 本地服务启动方式与 HTTP 响应自检记录 |
| `site/index.html`、`site/app.js`、`site/style.css` | 最小 WebGIS 页面、交互逻辑与样式 |
| `site/vendor/leaflet.js`、`site/vendor/leaflet.css` | Leaflet 1.9.4 本地副本（BSD-2-Clause） |
| `site/data/parks.geojson`、`hospitals.geojson`、`roads_major.geojson` | 站点用课程 GeoJSON 副本 |
| `ops/geoserver_integration.md` | 步骤 4 的 WMS/WFS 接入代码与 CORS 说明（预演，未实跑） |

## 数据、许可与边界

- 数据：`数据/02_城市OSM/{parks,hospitals,roads_major}.geojson`，© OpenStreetMap contributors，ODbL 1.0（`数据/许可/OSM_ODbL_notice.txt`）；站点 `site/data/` 为副本，不修改原始数据。
- Leaflet 1.9.4：BSD-2-Clause，已本地化到 `site/vendor/`；OSM 底图瓦片遵循 OSMF 瓦片使用政策，课堂演示请控制刷新，不得批量抓取。
- 边界：医院在源数据中是面，本页用 Leaflet 的 `pointToLayer` 显示为面中心圆点并保留面样式，弹窗读取真实字段；公园 `area_m2` 在 GeoJSON 中为字符串，页面用 `Number()` 转换后 ÷10000 显示公顷；未填名称的要素显示“未命名公园/医院/道路”，`emergency` 空值显示“急诊信息未知”，不把空值当“否”。
- 页面不能通过 `file://` 直接双击打开（fetch 本地 GeoJSON 会被拦截），必须经 HTTP 服务访问；`setView` 坐标顺序为 `[lat, lng]`；图层控件基必须传 `L.tileLayer` 实例而非 `map`。

## 外部环境与预演说明

- GeoServer（步骤 4）为**环境前提，未在本机实跑**：依赖 1-11 的 GeoServer 服务；`ops/geoserver_integration.md` 给出 WMS 瓦片图层与 WFS GeoJSON 请求示例、CORS 说明与失败排查。页面中勾选后若服务不可达，仅记录 tileerror，不影响本地图层。
- 降级路径：默认演示不勾选 WMS，三个本地 GeoJSON 图层与离线空白底图即可完成课堂；有 GeoServer 时在预演环境勾选并核对公园范围与数量（352）。

## 作业与自检

- 对应“作业与验收”：提交物可直接用 `site/`（index.html + vendor + data）与 `outputs/webgis_screenshot.png`；作业说明可引用 `outputs/local_server_log.txt` 与 `outputs/summary.json` 的 42 项自检、404 反例与排错记录。
- 作业要求“至少两个本地 GeoJSON 图层、图层开关、点击弹窗真实字段、OSM 署名、启动命令、一条报错与修复”：本示例覆盖三个图层、开关/弹窗/署名/启动命令；排错可写“`file://` 打开时 fetch 被拦 → 改 `python -m http.server`”与“404 路径检查”。
- 自检命令：`python 示例/第一季/1-12/run.py`（应看到 42 个 `[CHECK] PASS` 与 `浏览器内全部自检通过`）；手动访问 `http://localhost:8000/index.html?basemap=1` 可在浏览器中验证点击弹窗与右上图层开关。