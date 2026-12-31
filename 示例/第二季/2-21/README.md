# 2-21｜前端交互与性能：弹窗、过滤、画框、懒加载，让地图能查又不卡

- 对应视频文案：[2-21_前端交互与性能.md](../../../视频文案/第二季/2-21_前端交互与性能.md)
- 演示入口：`python 示例/第二季/2-21/run.py`（从仓库根执行，约 1 分钟；含本地服务启动与两次 headless 截图）
- 本机实测状态：✅ 已实跑（Python 统计真实数据 + Node 9 项逻辑测试 + 本地 HTTP/API 服务 + Edge headless 截图）
- 外部/手动项：真实鼠标点选与 DevTools Network 逐步验收（浏览器交互预演，未自动化）

## 这一集演示什么

把“能看的地图”做成“能查、能筛、能画、不卡”的页面：点击公园弹出空名称占位与 HTML 转义后的属性，三档 `setFilter`（全部 / ≥10 万 m² / 仅带名称），POI 按需懒加载 + 类型切换（restaurant/cafe/hotel/museum），两次点击成框查询地震（含主城 0 条空状态），`moveend` + 300 ms 防抖 + `AbortController` 懒加载当前视野地震。所有统计量均用真实课程数据实测；前端过滤表达式与距离/转义函数抽成纯模块，用 Node 对真实数据单独验证。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：数据规模与统计复核（已实测） | Python 统计 352/135/26、6,942、129、2,081；POI 1 km 内 341/414；POI 类型 996/385/219/14、amenity 空 2,546、shop 空 4,789；POI 到最近公园质心中位 389.7 m、≤500 m 4,683、≤1000 m 6,858；首屏体积账本 | `outputs/stats.json`、`outputs/data_ledger.png` |
| 步骤 2：API 联动口径（与 2-19 一致，已实测） | 本地 `site/server.py`（标准库）提供 `/parks/near`（count 10、最近 496.4 m、osm_id 993208574）与 `/earthquakes`（默认 14 条、主城 0 条、limit ≤200） | 终端实测；`outputs/summary.json` 的 stats |
| 步骤 3：页面五个交互动作（代码结构，浏览器需预演） | `site/index.html` + `site/app.js`：图层事件弹窗 + esc 转义、三档公园过滤、POI 懒加载与类型切换、两次点击画框 + 0 条文案、moveend 300 ms 防抖 + AbortController；本地 vendor 无 CDN | `outputs/page_default.png`、`outputs/page_maincity_zero.png`（Edge headless 实截） |
| 步骤 4：Node 逻辑测试（可本机执行） | `tests/logic.test.mjs` 读取真实 parks/pois/hospitals：352/26/135、996/385/219/14、空值 2,546/4,789、esc 转义、341/414、bbox、180 move → 1 请求、abort 账本 | `outputs/node_test_output.txt`（9 pass / 0 fail） |

## 运行方式

```powershell
# 仓库根目录：一键复现（约 1 分钟）
python 示例/第二季/2-21/run.py
# 只跑 Node 逻辑测试（约 0.4 秒）
node --test 示例/第二季/2-21/tests/logic.test.mjs
# 手动打开交互页（含本地 API）
python 示例/第二季/2-21/site/server.py --port 8080
# 浏览器访问 http://127.0.0.1:8080/index.html
```

依赖：Python 3.12、GDAL/OGR（osgeo）、numpy、shapely、matplotlib、Node 26、Chromium 系浏览器（自动查找 Edge/Chrome，也可用 `EXAMPLE_BROWSER` 指定；找不到浏览器时跳过页面截图并在 summary 中如实标注）。MapLibre GL JS 5.9.0 已本地化到 `site/vendor/`，页面运行不联网；本地 API 用标准库服务器实现，不依赖 uvicorn/FastAPI。

## 实测结果

- 公园：352 个，命名 135，≥10 万 m² 共 26 处，中位面积 9,459.5 m²，最大 1,503,010.4 m²。
- POI：6,942；类型 restaurant 996、cafe 385、hotel 219、museum 14、attraction 40、artwork 50；amenity 空 2,546、shop 空 4,789。
- 1 km 内 POI（haversine）：天府广场 **341**、春熙路 **414**；春熙路 1 km 内 restaurant 74、cafe 43、hotel 25。
- POI 到最近公园质心：中位 **389.7 m**，≤500 m **4,683** 个，≤1000 m **6,858** 个。视频文案为 390.5 m / 4,665 / 6,844；本机用 shapely 质心 + haversine（R=6371008.8）复算，差异 <0.5%，源于质心/距离实现口径，已如实写入 `outputs/summary.json` 与 `outputs/stats.json`，不硬凑数字。
- API 联动：`/parks/near` count=10、最近 496.4 m（等距近似值；文案 496.3 m，原始 496.3907 m）；`/earthquakes` 默认 bbox 14 条、成都主城 bbox 0 条。
- 请求账本：3 秒 60 fps 拖拽约 180 次 `move` → 经 `moveend` + 300 ms 防抖仅 1 次请求（不防抖则 180 次）；5 段快速拖拽最多 5 次请求，旧请求被 abort，被取消的请求不再产生响应。
- 首屏体积：懒加载只取 parks 195,326 B + hospitals 63,021 B = 258,347 B；POI 1,749,990 B 在点击“加载 POI”后才请求；若全量含 roads_major 901,132 B 约 2.77 MB。
- Node 逻辑测试：**9 pass / 0 fail**（真实数据验证 352/26/135、996/385/219/14、2,546/4,789、341/414 等）。
- 页面截图：Edge headless + CDP 实截默认页与主城 0 条空态页（见产物清单；无 Chromium 系浏览器时自动跳过并在 summary 中标注；找不到 Node 时会报错）。

## 产物清单

- `outputs/summary.json`：关键数字、与文案差异说明、Node 测试、请求账本、截图状态、检查项。
- `outputs/stats.json`：数据规模、1 km 统计、POI 类型、API 联动口径与口径差异。
- `outputs/node_test_output.txt`：`node --test tests/logic.test.mjs` 原始输出（9 pass / 0 fail）。
- `outputs/data_ledger.png`：四联图——公园三档过滤、POI 类型计数、交互查询口径核对、首屏体积账本。
- `outputs/page_default.png`：交互页默认状态（默认视野 14 条地震）headless 截图。
- `outputs/page_maincity_zero.png`：主城 bbox 0 条空状态 headless 截图。
- `outputs/request_ledger.json`：单次拖拽与 5 段快速拖拽的请求/取消/首屏账本。
- `outputs/INTERACTION.md`：交互记录（实测数字、请求策略、空/错/超时文案、浏览器验证口径）。
- 站点与代码：`site/index.html`、`site/app.js`、`site/logic.mjs`、`site/server.py`、`site/vendor/`、`site/data/`、`site/shot.mjs`；测试 `tests/logic.test.mjs`。

## 数据、许可与边界

- 数据：`数据/02_城市OSM/parks.geojson`、`pois.geojson`、`hospitals.geojson`、`roads_major.geojson`、`chengdu_osm.gpkg`（© OpenStreetMap contributors，ODbL 1.0，取于 2026-12-27）；`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（USGS 公有领域，GitHub 镜像 MIT，2024 年仅到镜像抓取时点）。页面页脚与图表均保留署名。
- 边界：1 km POI 为 haversine 球面距离；最近公园按质心近似，不代表边界/入口/步行距离；地震目录为 M≥4.5 不全目录，主城 0 条不代表无风险；POI 数量不能当作游客量或营收；`queryRenderedFeatures`/图层事件只命中所属渲染要素，过滤后隐藏要素不参与弹窗；本页不加载任何商业底图与 token。

## 外部环境与预演说明

- MapLibre 资源已本地化 (`site/vendor/maplibre-gl.js/css` 5.9.0)，离线可用；本地 API 用 `site/server.py` 标准库实现，复用了 2-19 的数据口径。
- 真实鼠标点选与 DevTools Network 逐步验收为**浏览器交互预演**步骤，本机未做自动化点选；自动化部分为 Node 逻辑测试、Python 统计、本地 API 请求与 Edge headless 页面截图（地图渲染与默认/空态状态）。
- 2-21 的主截图与交互依赖本地 HTTP 服务：务必通过 `server.py` 或 `python -m http.server` 打开，不要用 `file://`。

## 作业与自检

对应作业《可交互成都地图页 + INTERACTION.md + AI_AUDIT.md》：页面包含弹窗（空值与转义）、3 种公园过滤、POI 类型切换、画框查询（0 条提示）、拖拽懒加载（防抖 + AbortController），并附交互记录。自检命令：`node --test 示例/第二季/2-21/tests/logic.test.mjs` 应 9 pass / 0 fail；`python 示例/第二季/2-21/run.py` 应全部 `[CHECK] PASS` 并输出 `page_default.png`、`page_maincity_zero.png`；核对页面无密钥、无绝对路径、保留 OSM/USGS 署名。
