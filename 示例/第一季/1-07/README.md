# 1-07｜缓冲区不是随便画：矢量空间分析

- 对应视频文案：[1-07 缓冲与矢量空间分析](../../../视频文案/第一季/1-07_缓冲与矢量空间分析.md)
- 演示入口：`python 示例/第一季/1-07/run.py`（仓库根目录执行，也支持任意 cwd）
- 本机实测状态：步骤 1–5 已实跑并通过断言，`meta.verified=true`
- 外部预演项：步骤 6（环境前提）OSMnx 路网分析、QGIS 交互出图——环境前提，未在本机实跑；参考脚本 `pipeline/osmnx_reference.py`，说明见 `config/osmnx_qgis_reference.md`

## 这一集演示什么

这一集用成都 OSM 的公园、医院、POI、高校、道路五类数据，完整演示“为什么不能直接在 EPSG:4326 上 buffer(1000)”以及正确的 1 公里直线缓冲分析流程：先确认数据与 CRS，再对比 4326 缓冲陷阱与 0.01° 的真实距离；然后投影到 EPSG:32648，做 352 个公园的 1000 m 缓冲、求并集、统计医院/POI/高校覆盖与医院到最近公园的距离；接着检查单公园缓冲的体积感、按 Sentinel-2 范围做 intersects/within 筛选；最后输出地图、指标表、对比实验和口径说明。

关键结论：4326 上 `buffer(1000)` 的包围盒是 [-895.79, -968.97, 1104.06, 1030.28]（约 1000 度）；0.01° 在成都东西仅 0.958 km、南北 1.109 km；正确 1 km 缓冲面积求和 1385.07 km²（含重叠），并集只有 246.51 km²；医院覆盖 107/129（82.9%）、POI 6921/6942（99.7%）、高校 28/37（75.7%）；医院到最近公园距离中位数 397.5 m、≤500 m 有 84 家、≤1000 m 有 107 家、最大 5096.6 m。以上均为直线缓冲近似，**不是路网可达性**。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：确认数据与 CRS | 读取 parks 352、hospitals 129、pois 6942、universities 37、roads 7685、water 160，核对 CRS 全部 EPSG:4326 | `outputs/summary.json`（layer_counts、crs）；字段核对（hospitals 含 name/emergency/area_m2） |
| 步骤 2：验证 4326 缓冲陷阱与 0.01 度真实距离 | 对凤凰山公园在 4326 上 buffer(1000) 得错误包围盒；用 WGS84 椭球量 0.01° 的东/北向边长与面积；反推 1 km 对应度数 | `outputs/reach_metrics.json`（trap_4326）、`outputs/buffer_trap.png`；4326 bounds [-895.79, -968.97, 1104.06, 1030.28]；0.01° 东西 0.958 km、南北 1.109 km、面积 3.332 km²；1 km 经度差约 0.010435°、纬度差约 0.009020° |
| 步骤 3：正确的 1 公里缓冲并集与覆盖统计 | EPSG:32648 下 352 个公园各 buffer(1000) 并 unary_union；统计面积求和/并集、覆盖数、医院到最近公园距离；补 500 m 对照 | `outputs/accessibility_table.csv`、`outputs/comparison_500_vs_1000.csv`、`outputs/hospital_distance_to_park.csv`、`outputs/reach_map.png`、`outputs/distance_histogram.png`；sum 1385.07 km²、union 246.51 km²；医院 107/129（82.9%）、POI 6921/6942（99.7%）、高校 28/37（75.7%）；距离 ≤500 m 84、≤1000 m 107、中位 397.5 m、最大 5096.6 m、最小 0 m；研究区矩形 251.8 km²、覆盖率 97.9% |
| 步骤 4：单公园缓冲与体积感检查 | 对凤凰山公园单独测本体面积与 1 km 缓冲面积，绘制对照图 | `outputs/single_park_and_thresholds.png`、`outputs/reach_metrics.json`（single_park）；本体 1.503 km²，1 km 缓冲 9.845 km²（约 6.5 倍） |
| 步骤 5：裁剪/范围筛选（S2 范围） | 用 S2 外包框 103.8787–104.0511°E、30.6100–30.7250°N；面对 intersects、点用 within | `outputs/reach_metrics.json`（clip_s2）；parks intersects 153、hospitals intersects 48、pois within 2175 |
| 步骤 6（环境前提）：网络分析与交互出图 | 环境前提，未在本机实跑；提供 OSMnx 参考脚本（缺 osmnx 时优雅退出）与 QGIS/OSMnx 预演步骤 | `pipeline/osmnx_reference.py`（本机实测运行返回退出码 2 并提示未安装 osmnx）、`config/osmnx_qgis_reference.md` |

## 运行方式

依赖：Python 3.12、geopandas 1.2+、shapely 2.2+、pyproj 3.8+、pyogrio、pandas、numpy、matplotlib（中文字体由 `示例/_shared/demo_utils.py` 自动选择）。无需联网，不修改 `数据/`，不依赖 osmnx/QGIS。

```powershell
python 示例/第一季/1-07/run.py
```

实测耗时约 6.8 秒；脚本无随机性，重复运行结果一致。

## 实测结果

- **数据与 CRS**：parks 352、hospitals 129、pois 6942、universities 37、roads 7685、water 160；全部 EPSG:4326。
- **4326 陷阱**：凤凰山公园在 EPSG:4326 上 `buffer(1000)` 的 bounds 为 [-895.79, -968.97, 1104.06, 1030.28]（约 1000 度，毫无意义）；必须先投影。
- **0.01° 实测**：在 (104.0, 30.67)，东西 0.958 km、南北 1.109 km，测地面积 3.332 km²；1 km 经度差约 0.010435°、1 km 纬度差约 0.009020°。把 0.01° 当 1 km 在东西向会少算约 42 m。
- **1 km 直线缓冲（EPSG:32648）**：352 个公园缓冲面积求和 1385.07 km²（含重叠）；并集 246.51 km²（重叠重复面积 1138.56 km²）；研究区矩形（OSM 公园包络）251.8 km²，并集覆盖率 97.9%。
- **覆盖统计**：
  - 医院：107/129 = 82.9%（代表点在并集内）；
  - POI：6921/6942 = 99.7%（点在并集内）；
  - 高校：28/37 = 75.7%（代表点在并集内）。
- **医院到最近公园**：≤500 m 84 家、≤1000 m 107 家；中位 397.5 m、最小 0.0 m、最大 5096.6 m。1 km 内公园数最多 14 个（通用医疗三六三医院（武侯院区）、成都市第七人民医院、成都满地可医院并列；文案中简称“通用医疗三六三医院武侯院区”）；华西医院 8 个。
- **500 m vs 1000 m 对比**：并集 175.4 → 246.51 km²；医院覆盖 84 → 107；POI 覆盖 5434 → 6921；高校覆盖 21 → 28；医院 ≤500 m 84 家（与 500 m 覆盖一致）。
- **单公园体积感**：凤凰山公园本体 1.503 km²，1 km 缓冲 9.845 km²（约 6.5 倍）。
- **S2 范围筛选**：公园 intersects 153、医院 intersects 48、POI within 2175；面用 intersects、点用 within，不能混用后比较数量。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：图层计数、1 km/500 m 覆盖、4326 陷阱、单公园、S2 裁剪、全部产物字节数 |
| `outputs/reach_metrics.json` | 完整指标：1000 m 与 500 m 覆盖、4326 陷阱细节、单公园缓冲、S2 裁剪、1 km 内最多公园数、口径说明 |
| `outputs/accessibility_table.csv` | 作业用指标表（并集面积、覆盖率、医院/POI/高校覆盖数与比例、距离统计） |
| `outputs/comparison_500_vs_1000.csv` | 500 m 与 1000 m 两阈值全指标对照 |
| `outputs/hospital_distance_to_park.csv` | 129 家医院到最近公园距离、最近公园名、500/1000 m 内公园数、是否在 1 km 并集内 |
| `outputs/reach_map.png` | 可达性主图：研究区矩形、1 km 缓冲并集、公园、医院、POI、道路，含图例、10/5 km 比例尺、指北针、OSM 署名与“直线缓冲非路网”边界 |
| `outputs/buffer_trap.png` | 步骤 2 双联图：4326 buffer(1000) 错误示范 + 0.01° 与真 1 km 圆对比 |
| `outputs/distance_histogram.png` | 129 家医院到最近公园距离直方图，标 500/1000 m 阈值与中位数 397.5 m |
| `outputs/single_park_and_thresholds.png` | 凤凰山公园 1 km 缓冲体积感图 + 500 m vs 1000 m 指标对比柱状图 |
| `outputs/reach_notes.md` | 可达性分析说明：口径、指标表、4 组对比实验、限制与边界 |
| `pipeline/osmnx_reference.py` | 步骤 6 OSMnx 路网服务区参考脚本（环境前提，未在本机实跑；缺 osmnx 时返回退出码 2 并说明） |
| `config/osmnx_qgis_reference.md` | 步骤 6 OSMnx 与 QGIS 交互出图预演说明（环境前提，未在本机实跑） |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`（parks 352、hospitals 129、pois 6942、universities 37、roads 7685、water 160）及 `数据/02_城市OSM/parks.geojson`、`hospitals.geojson`、`pois.geojson`、`universities.geojson`、`roads_major.geojson`：© OpenStreetMap contributors，ODbL 1.0（2026-12-27 取数）。
- `数据/03_遥感影像/s2_l2a_20230903_stack.tif`：Copernicus Sentinel-2 L2A，免费开放需署名；本集用其 WGS84 外包范围（约 103.8787–104.0511°E、30.6100–30.7250°N）做裁剪筛选，未读取像元。
- 边界与口径：本集是 EPSG:32648 下 1000 m 直线缓冲近似，**不是步行/路网可达性**；研究区矩形取 OSM 公园包络 103.98–104.134°E、30.594–30.748°N（251.8 km²），不是行政边界也不是 S2 范围；医院/高校为面取代表点，POI 为点；并集 246.51 km² 不得与缓冲面积求和 1385.07 km² 混用；POI 99.7% 覆盖受研究区小与 OSM 收录口径影响，不能外推到全市；未考虑河流、铁路、单行、门禁与地形阻隔。仅用于教学，不构成规划、无障碍或公共服务评估依据。

## 外部环境与预演说明

- 本机未安装 osmnx（已实测 `pipeline/osmnx_reference.py` 返回退出码 2，提示 No module named 'osmnx'），也未安装 QGIS GUI；步骤 6 的 OSMnx 路网分析与 QGIS 交互出图均未在本机实跑，已在 `meta.unverified_external` 如实标注，不伪造路网服务区数字或 QGIS 截图。
- 预演材料：`config/osmnx_qgis_reference.md` 给出 OSMnx 安装、投影建图、连通性/单行检查、1000 m 路网服务区与 QGIS 加载/叠加步骤；`pipeline/osmnx_reference.py` 为可审查的目标脚本（不参与 run.py 执行）。
- 降级路径：本集步骤 1–5 已完整实现直线缓冲与覆盖统计，报告的“直线近似”限制明确；路网对比留待第二季 2-02，不改变本机实测数字。

## 作业与自检

对应作业：《公园 1 公里可达性分析》——① 地图一张（公园、缓冲并集、医院、POI 至少 4 类要素，含图例、比例尺、来源署名）；② 指标表（并集面积、医院/POI/高校覆盖数与比例、医院到最近公园距离中位数）；③ 口径说明；④ 对比实验至少 2 个。

- ① 可参考 `outputs/reach_map.png`，需自己运行脚本并检查图例/比例尺/署名/边界说明齐全。
- ② 直接对照 `outputs/accessibility_table.csv`、`outputs/hospital_distance_to_park.csv`；关键数字：并集 246.51 km²、医院 107/129（82.9%）、POI 6921/6942（99.7%）、高校 28/37（75.7%）、距离中位 397.5 m。
- ③ 口径要点见 `outputs/reach_notes.md` 第 1 节（研究区、EPSG:32648、代表点、并集/求和、直线近似）。
- ④ 对比实验在 `outputs/buffer_trap.png`、`outputs/comparison_500_vs_1000.csv`、`outputs/single_park_and_thresholds.png` 中提供了 4326 陷阱、0.01° 实测、500 vs 1000 m 三个可选实验。
- 自检命令（应含 unit_km2= 246.51 等关键行）：

```powershell
python 示例/第一季/1-07/run.py
```

应全部 `[CHECK] PASS` 且退出码 0；之后运行 `python 示例/verify_examples.py --ep 1-07` 校验结构。
