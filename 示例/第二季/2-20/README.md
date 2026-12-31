# 2-20｜MapLibre 与矢量瓦片样式：把地图做快，让样式会说话

- 对应视频文案：[2-20_MapLibre与矢量瓦片样式.md](../../../视频文案/第二季/2-20_MapLibre与矢量瓦片样式.md)
- 演示入口：`python 示例/第二季/2-20/run.py`（从仓库根执行，约 13 秒）
- 本机实测状态：✅ 已实跑（GDAL 3.13.4 生成 MVT/MBTiles 与统计；Edge headless + 本地 HTTP 服务验证 MapLibre 页面 GeoJSON 模式渲染）
- 外部/手动项：MVT 模式在 headless 下加载不稳定，未自动化验证；DevTools Network 面板逐项验收为课堂手动步骤

## 这一集演示什么

把 352 个成都公园切成 z10–14 的 MVT 瓦片目录、把 6,942 个 POI 打成 MBTiles，核对瓦片数量与字节数；再用本地化的 MapLibre GL JS 5.9.0 搭一个最小矢量地图页：GeoJSON 与 MVT 两种数据源可切换，公园按 `area_m2` 三档做数据驱动着色，并附本地医院图层开关与 OSM 署名。核心结论：小数据用 GeoJSON，中大数据用 MVT 或按视野接口；瓦片总数不等于首屏体积。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：输入核对 | 核对 parks 352/195,326 B、pois 6,942/1,749,990 B、roads_major 2,081/901,132 B、hospitals 129/63,021 B | `outputs/summary.json` 的 inputs；终端 CHECK |
| 步骤 2：把 parks 切成 MVT 目录（已实测） | `ogr2ogr -f MVT` z10–14、EXTENT=4096、nln parks；实测 92 个 pbf、124,945 B，z10–14 分布 3/4/6/19/60，metadata name=parks | `outputs/mvt_stats.json`；瓦片目录 `site/tiles/parks.mvt/` |
| 步骤 3：把 pois 打成 MBTiles（已实测） | `ogr2ogr -f MBTiles` z10–14、nln pois；实测 99 瓦片、986,062 B、z10–14 | `outputs/pois.mbtiles`、`outputs/mbtiles_stats.json` |
| 步骤 4：MapLibre 最小页面与加载瓦片（需预演） | `site/index.html` 本地加载 `vendor/maplibre-gl.js`（5.9.0，无 CDN、无 token）；GeoJSON/MVT 双源切换、三档面积填充、医院图层切换；本地 HTTP + CDP 截图 GeoJSON 渲染成功 | `outputs/map_geojson.png`（1360×860 实截）；MVT 目录/URL/source-layer 已核对，headless MVT 渲染未稳定，详见“外部环境” |
| 步骤 5：10 万级要素的取舍与验证（方法） | 对比 GeoJSON 与瓦片二进制总量，给出按规模选型与首屏/Network 验收口径；Perf 对比图 | `outputs/perf_comparison.png` |

## 运行方式

```powershell
# 仓库根目录
python 示例/第二季/2-20/run.py
# 手动打开页面（含 MVT 模式切换）
python -m http.server 8080 --directory 示例/第二季/2-20/site
# 浏览器访问 http://127.0.0.1:8080/index.html?mode=geojson 或 ?mode=mvt
```

依赖：Python 3.12、GDAL/ogr2ogr 3.13.4（含 MVT/MBTiles 驱动）、Node 26（CDP 截图脚本 `tools/shot.mjs`）、Chromium 系浏览器（自动查找 Edge/Chrome，也可用 `EXAMPLE_BROWSER` 指定）。页面所需 JS/CSS 已本地化在 `site/vendor/`，运行不联网。实测耗时约 13–22 秒。

## 实测结果

- MVT：**92 个 .pbf、合计 124,945 字节**，z10:3、z11:4、z12:6、z13:19、z14:60；`metadata.json` 顶层 name=parks，`json.vector_layers[0].id`=parks，minzoom 10、maxzoom 14。
- MBTiles：tiles 表 **99 行、tile_data 合计 986,062 字节**，zoom 10–14；文件 1,060,864 字节。
- 页面：GeoJSON 模式经 Edge headless 实截，`outputs/map_geojson.png` 显示公园按 area_m2 三档着色（<1 万、1 万–100 万、≥100 万 m²）；状态栏显示“已加载 4 个图层 · 渲染完成”。MVT 源模板、`source-layer=parks`、`metadata.json` 与实际 pbf 路径一致，HTTP 取瓦片 200。
- 与文案一致：92/124,945 B（MVT）与 99/986,062 B（MBTiles）；GDAL 版本同为 3.13.4。

## 产物清单

- `outputs/summary.json`：输入、MVT/MBTiles 统计、截图状态、检查项与环境版本。
- `outputs/mvt_stats.json`：parks MVT 命令、pbf 数、字节数、分级分布、metadata 关键字段。
- `outputs/mbtiles_stats.json`：pois MBTiles 命令、tiles 表统计、缩放范围与 metadata。
- `outputs/pois.mbtiles`：实测生成的 MBTiles（约 1.0 MB；MapLibre 不直接读 SQLite，仅作统计与预习）。
- `outputs/map_geojson.png`：本地 MapLibre 页面（GeoJSON 模式）实截。
- `outputs/perf_comparison.png`：原始 GeoJSON 与瓦片二进制总量对比 + z10–14 瓦片数柱状图。
- 站点文件：`site/index.html`、`site/vendor/maplibre-gl.js`、`site/vendor/maplibre-gl.css`、`site/data/parks.geojson`、`site/data/hospitals.geojson`、`site/tiles/parks.mvt/`（92 个 pbf + metadata.json）。
- 脚本与文档：`make_tiles.ps1`（复现切瓦片命令）、`PERF.md`、`AI_AUDIT.md`、`tools/shot.mjs`（CDP 截图工具）。

## 数据、许可与边界

- 数据：`数据/02_城市OSM/parks.geojson`（352 面）、`pois.geojson`（6,942 点）、`roads_major.geojson`（2,081 线）、`hospitals.geojson`（129 面），© OpenStreetMap contributors，ODbL 1.0，取于 2026-12-27；页面页脚保留署名。
- 边界：MVT/MBTiles 瓦片数量与字节数随 GDAL 版本与参数变化，本报告固定在 GDAL 3.13.4、MINZOOM=10、MAXZOOM=14、EXTENT=4096、nln parks/pois；瓦片总量不是首屏体积，首屏只请求当前视野覆盖的瓦片；本页未加载第三方底图，只用本地浅色背景 + 真实课程数据，无商业 token；不把 66,453 个地震点全量前端加载（见 2-19/2-21 的按视野 API 与 `limit`）。

## 外部环境与预演说明

- **浏览器截图（可选）**：本机 Edge headless + CDP 可生成 GeoJSON 模式截图 `outputs/map_geojson.png`；若机器上没有 Chromium 系浏览器（Edge/Chrome），脚本会跳过截图并在 `summary.json` 中如实标注，MVT 模式在 headless 下不稳定、保留手动校验。
- MapLibre 资源：**已本地化**到 `site/vendor/`（maplibre-gl 5.9.0，来自 jsDelivr 下载一次），运行时不依赖 CDN；`site/index.html` 用绝对 URL 解析本地瓦片模板。
- 浏览器验证：通过本地 `python -m http.server` + Edge headless（SwiftShader WebGL）+ CDP 截图实测 GeoJSON 模式可渲染；headless 下 MVT 模式加载不稳定（页面可读但公园未绘出），因此 MapLibre MVT 模式浏览器渲染**未完成自动化验证**，页面保留 MVT 切换按钮供真实浏览器手动核验，默认显示 GeoJSON。DevTools Network 逐请求验收与 source-layer 错误实验为课堂手动步骤，未脚本化。

## 作业与自检

对应作业《最小矢量地图页》：`site/index.html`（MapLibre 加载 parks，三档面积颜色 + 医院开关 + OSM 署名）、`make_tiles.ps1`、MBTiles 统计、`PERF.md`、`AI_AUDIT.md`。自检命令：`python 示例/第二季/2-20/run.py`，确认 MVT 92 个 pbf/124,945 B、MBTiles 99/986,062 B；发现 Chromium 系浏览器时确认 GeoJSON 截图非空（无浏览器则跳过并在 summary 中标注）；手动打开页面后切换“MVT 瓦片（z10–14，实验）”确认 `source-layer=parks`，并检查页面无密钥、无绝对路径。