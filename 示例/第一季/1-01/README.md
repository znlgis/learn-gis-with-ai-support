# 1-01｜GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线

> 对应视频文案：[视频文案/第一季/1-01_GIS到底学什么.md](../../../视频文案/第一季/1-01_GIS到底学什么.md)  
> 演示入口：`python 示例/第一季/1-01/run.py`（仓库根目录执行）  
> 本机实测：✅ 通过（2026-12-30，Python 3.12.16 / GDAL 3.13.4 / geopandas 1.2.1）  
> 外部预演项：GeoLibre 实时工作台（本机未连接，已用本地静态图降级；见下文“外部环境与预演说明”）

## 这一集演示什么

从两张真实数据出发，回答“GIS 到底学什么”：

- 打开 Natural Earth 110m 与成都 OSM 快照，数清 **4 个图层** 与 **6 个图层** 的要素数、字段和 CRS；
- 用 Python 独立复核 **parks 352 个面、135 个有名称**，算清面积口径（全部 1,344.49 公顷、命名面 993.03 公顷、最大凤凰山公园 150.30 公顷），并说清“352 不等于成都公园总数”；
- 把课程 50 集压成一张 **8 周学习地图**，配套 8 题开篇自测、参考答案与作业截图卡；
- 对“GeoLibre 实时地图”这一步给出离线降级方案，并保留真实数据静态图。

## 文案步骤对照

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：确认环境 | 调用 `gdalinfo --version`、`ogrinfo --version`、`python --version` 并记录库版本 | `outputs/summary.json` 的 `environment` |
| 步骤 2：列出 Natural Earth 图层与要素数 | 用 `pyogrio.list_layers` + geopandas 读取 `natural_earth_110m.gpkg` 四个图层并统计要素数、范围、字段 | `outputs/layer_summary.csv`；断言 127 / 243 / 13 / 24 |
| 步骤 3：读取成都 OSM 并核对 6 个图层 | 读取 `chengdu_osm.gpkg` 全部六图层，断言 7685 / 352 / 6942 / 160 / 129 / 37，全部 EPSG:4326 | `outputs/layer_summary.csv`、`outputs/overview_map.png` |
| 步骤 4：用 Python 核对“352 不等于成都公园总数” | 统计 `parks` 的要素数、命名数、`area_m2` 合计与最大值，生成逐要素表与截图卡 | `outputs/parks_stats.csv`、`outputs/parks_count.png`；断言 352 / 135 / 1,344.49 ha / 993.03 ha / 1,503,010.4 m² |
| 步骤 5（环境前提，需预演）：GeoLibre 实时地图 | 本机未连接工作台（`E_NOT_CONNECTED`），改用真实数据静态图 `overview_map.png` 降级；README 标注预演要求 | `outputs/overview_map.png`；`meta.json.unverified_external` |
| 作业：8 题开篇自测 + 8 周学习计划 + 截图 | 自动生成 8 题参考答案、8 周计划表（含学什么/可验收产物/预计投入）与 `parks_count.png` 截图卡 | `outputs/self_test_and_plan.md`、`outputs/parks_count.png`、`outputs/learning_map.png` |

## 运行方式

- 环境：Windows + PowerShell、Python 3.12（OSGeo4W）、GDAL 3.13+（`gdalinfo` / `ogrinfo` 在 PATH）、geopandas 1.2+、pandas、matplotlib（中文字体 Microsoft YaHei / SimHei）。
- 命令（仓库根目录）：

```powershell
python 示例/第一季/1-01/run.py
```

- 预计耗时：约 3–6 秒；无需联网；只读 `数据/`，只写本集 `outputs/` 与 `meta.json`。

## 实测结果

2026-12-30 运行结果（与视频文案预期一致）：

- **环境**：GDAL 3.13.4、Python 3.12.16、geopandas 1.2.1、pandas 3.1.2。
- **Natural Earth 110m**：`land` 127 面、`places` 243 点、`rivers` 13 线、`lakes` 24 面，EPSG:4326。
- **成都 OSM 快照**：`roads` 7,685、`parks` 352、`pois` 6,942、`water` 160、`hospitals` 129、`universities` 37，全部 EPSG:4326；主要道路 `roads_major.geojson` 2,081 条。
- **parks 口径**：352 个面，其中 135 个有名称（`name` 非空）、217 个未命名；`area_m2` 合计 **1,344.49 公顷**，135 个命名面合计 **993.03 公顷**；最大面为**凤凰山公园**（1,503,010.4 m²，150.30 公顷）。
- **范围**：parks 约 103.980948–104.134376°E、30.593706–30.748203°N（与文案一致）。
- **自检**：脚本内 7 条 `du.check` 断言全部 PASS（四图层要素数、六图层要素数、主要道路 2,081、CRS、352/135、面积合计、最大面）。
- 说明：`352` 是“2026-12-27 成都 OSM 快照的 `parks` 图层要素数”，不等于成都市公园总数，也不等于官方公园名录；面积是 `area_m2` 字段口径，不是全市绿地面积。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 环境、图层要素数、parks 口径统计、8 周计划摘要、自检结果与外部说明 |
| `outputs/overview_map.png` | 双栏真实数据图：左为 Natural Earth 四图层与 Chengdu 标注；右为成都 parks（有名称/未命名）与主要道路 |
| `outputs/parks_count.png` | 作业截图卡：`Feature Count: 352`、`features= 352`、`named= 135` 与面积口径说明 |
| `outputs/learning_map.png` | 8 周学习地图（8 个模块、交付物、预计投入） |
| `outputs/layer_summary.csv` | Natural Earth 与成都 OSM 全部 10 个图层的几何类型、要素数、CRS、字段与范围 |
| `outputs/parks_stats.csv` | parks 352 条记录的 `osm_id`、`name`、`leisure`、`area_m2`、`named` |
| `outputs/self_test_and_plan.md` | 8 题开篇自测（含参考答案）、8 周学习计划、口径说明、奶茶店选址四栏任务与自检命令 |

## 数据、许可与边界

- 使用数据：
  - `数据/01_全球底图/natural_earth_110m.gpkg`（Natural Earth 110m，公有领域；仅作教学示意，不作国界表达）；
  - `数据/02_城市OSM/chengdu_osm.gpkg`、`数据/02_城市OSM/parks.geojson`、`数据/02_城市OSM/roads_major.geojson`（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）。
- 边界：Natural Earth 的 `pop_max` 是底图自带字段，不代表 2026 年成都常住人口；OSM 是志愿者快照，公园/道路收录不一定完整；面积字段 `area_m2` 与几何重算可能有差异，本示例直接使用字段口径并注明。
- 公开截图/录屏/二次剪辑须保留“© OpenStreetMap contributors（ODbL 1.0）”与 Natural Earth 来源；数据仅用于教学演示，不构成规划、测绘或投资依据。

## 外部环境与预演说明

- **GeoLibre 实时工作台（步骤 5）**：本机未连接 GeoLibre 工作台（返回 `E_NOT_CONNECTED`），因此 `run.py` 不假装连通，改用本地真实数据静态图 `overview_map.png` 完成同等的“打开数据、看图层”演示。
- 预演方式：在 DSH 中打开 GeoLibre 工作台并连接当前会话，打开 `数据/02_城市OSM/chengdu_osm.gpkg` 或 `parks.geojson`、`roads_major.geojson`，核对 352 个公园面与 2,081 条主要道路；若仍不可用，用 `overview_map.png` 作为备用截图，并以 `ogrinfo` / Python 数字做独立验证。
- 该预演项已写入 `meta.json.unverified_external`；其余步骤均已在本机实跑。

## 作业与自检

- 本示例直接生成作业底稿 `outputs/self_test_and_plan.md` 与截图卡 `outputs/parks_count.png`，可复制到 `homework/1-01/` 后按个人情况修改（8 周计划、第 8 题作品目标可替换为自己的选题）。
- 自检命令（仓库根目录）：

```powershell
ogrinfo -ro -so 数据\02_城市OSM\chengdu_osm.gpkg parks | Select-String "Feature Count"
python 示例/verify_examples.py --ep 1-01
```

- 预期：`Feature Count: 352`；校验脚本输出 `[PASS] 1-01`。
- 验收要点：8 题全部作答；计划恰好 8 周且每周有可验收产物与预计投入；截图能看清 352 或 135；能用一句话说明 352 的口径与限制。
