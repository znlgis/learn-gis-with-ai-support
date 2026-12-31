# 1-10｜AI 直接改地图？GeoLibre 实时工作台：让每一次修改都可预览、可回滚、可审计

- 对应视频文案：[1-10_AI直接改地图.md](../../../视频文案/第一季/1-10_AI直接改地图.md)
- 演示入口：`python 示例/第一季/1-10/run.py`（仓库根目录执行，约 4–6 秒）
- 本机实测状态：**步骤 1、2、4、5（本地渲染）、6b、7（Python 降级）已实测通过**；GeoLibre 实时工作台步骤 3、5、6 **未实跑**（本机返回 `E_NOT_CONNECTED`，环境前提）
- 外部预演项：GeoLibre 实时工作台（`geolibre_status/propose/apply/render/view`）、QGIS GUI

## 这一集演示什么

给 AI 改图加上“护栏”：先核对数据与阈值，再准备合规的 MapLibre 过滤表达式、样式与图例，经 propose → 人确认 → apply → render 留下修订号与验收证据；视图/高亮不写入文档。本机没有连接 GeoLibre 工作台，也没有 QGIS GUI，因此用 Python/geopandas 复算 352→2 的过滤结果并出“改图前/改图后/本地复核”三张图，同时把工作台所需的 ops 草案、视图计划和会话记录保存在 `ops/` 与 `outputs/`，拿到工作台即可预演。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：核对 OSM 数据与阈值 | 读取 4 个 GeoJSON + GPKG 对照：352/6942/160/2081，命名公园 135，`area_m2` 为字符串、GPKG 中为数值 | `outputs/summary.json`、`outputs/parks_filtered_attrs.json` |
| 步骤 2：本地核对过滤后剩几个 | `>= 1,000,000 m²` 仅 2 个：凤凰山公园、百仁城市文化公园；`>= 1000 m²` 346 个；全部 13.445 km²、命名 9.93 km² | `outputs/parks_area_ge_1km2.geojson`、`outputs/parks_filtered_attrs.json` |
| 步骤 3（需预演）：GeoLibre 读状态与写前确认 | 记录会话真实返回 `connected=false, E_NOT_CONNECTED`；不编造 `docRevision` 与截图 | `outputs/geolibre_session_note.json`、`ops/geolibre_ops_proposal.json` |
| 步骤 4：准备合规样式与过滤表达式 | `filter=[">=",["get","area_m2"],1000000]`（兜底 `to-number` 版）；填充 `#f59e0b`、描边 `#92400e`、宽 1.5；图例标题与过滤条件一致 | `ops/geolibre_ops_proposal.json`、`outputs/summary.json` |
| 步骤 5（需预演）：propose → 人确认 → apply → render | 未在工作台实跑；提供含 3 个 ops 的草案（无删除/隐藏）与本地等价渲染 | `ops/geolibre_ops_proposal.json`、`outputs/parks_before_after.png` |
| 步骤 6（需预演）：视图与高亮（不改文档） | `ops/geolibre_view_plan.json` 记录 center/zoom/highlight/clear 计划；以本地高亮图等价展示 | `ops/geolibre_view_plan.json`、`outputs/kuanzhai_500m_poi.png` |
| 步骤 6b：本地复核宽窄巷子 500 m 内 POI | 精确匹配 `name == '宽窄巷子'`（attraction），转 EPSG:32648：500 m 内 131 个、餐饮类 44（restaurant 23 / cafe 12 / fast_food 7 / bar 2）；模糊匹配会取到酒店点得 123（反例） | `outputs/kuanzhai_500m_poi.png`、`outputs/summary.json` |
| 步骤 7：降级方案（无工作台也能上课） | QGIS GUI 不可用，用 Python/geopandas 渲染复核图并保留图例、OSM 署名；工作台预演材料保留在 `ops/` | `outputs/parks_local_verify.png`、`outputs/parks_before_after.png`、`outputs/audit_sheet.md` |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网
python 示例/第一季/1-10/run.py
```

- 依赖：Python 3.12、geopandas、Shapely、numpy、pandas、matplotlib。
- 耗时：本机约 4–6 秒；输出只写本集 `outputs/` 与 `ops/`（ops 草案为静态文件，run.py 只写 outputs）。
- 自检：控制台 14 个 `[CHECK] PASS`，退出码 0；`outputs/audit_sheet.md` 可直接作为作业骨架。

## 实测结果

- 数据核对：parks 352（命名 135；其中 `area_m2` 在 GeoJSON 中为字符串，直接与数字比较会 `TypeError`）、pois 6942、water 160、roads_major 2081，CRS 均为 EPSG:4326；GPKG 中 `area_m2` 为数值。
- 过滤：`area_m2 >= 1,000,000` 得 **2 个**：凤凰山公园 1,503,010.4 m²（150.3 公顷）、百仁城市文化公园 1,125,510.8 m²（112.6 公顷）；`>= 1000 m²` 得 346 个；全部面积 13.445 km²，命名公园 9.93 km²。
- 宽窄巷子（attraction，104.0510, 30.6661）：500 m 内 POI **131** 个，餐饮类 **44** 个：restaurant 23、cafe 12、fast_food 7、bar 2；若用“名称包含宽窄巷子”取首条“美居酒店（宽窄巷子店）”，会得到 123 个（错误口径）。
- GeoLibre 实时工作台：本机 `geolibre_status` 真实返回 `connected=false`、`code=E_NOT_CONNECTED`；因此 baseRevision、apply 后修订号与工作台渲染图均未产生，审计单中保持“待预演回填”，不虚构。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 数据核对、过滤结果、样式/表达式/图例、宽窄巷子复核与预演状态 |
| `outputs/audit_sheet.md` | 《GeoLibre 改图审计单》（指令原文、ops 摘要、修订号记录、验收、风险、作业对照） |
| `outputs/parks_before_after.png` | 改图前（352 个灰色）与改图后（仅 2 个橙色大公园）本地等价渲染，含图例、标注与 OSM 署名 |
| `outputs/parks_local_verify.png` | 步骤 7 Python 降级复核图（含图例标题与 OSM 署名） |
| `outputs/kuanzhai_500m_poi.png` | 宽窄巷子 500 m 内 POI 分类图（131 个 / 餐饮 44 个） |
| `outputs/parks_area_ge_1km2.geojson` | 过滤后的 2 个公园（EPSG:4326，小体积） |
| `outputs/parks_filtered_attrs.json` | 过滤阈值、数量与两个公园的面积（m²/公顷） |
| `outputs/geolibre_session_note.json` | 工作台未连接的真实记录（`E_NOT_CONNECTED`）与后果说明 |
| `ops/geolibre_ops_proposal.json` | 拟提交的 ops 草案（setFilter/setStyle/legend.set；无删除/隐藏） |
| `ops/geolibre_view_plan.json` | 步骤 6 视图与高亮计划（不改文档） |

## 数据、许可与边界

- `数据/02_城市OSM/parks.geojson`、`pois.geojson`、`water.geojson`、`roads_major.geojson`、`chengdu_osm.gpkg`：© OpenStreetMap contributors，ODbL 1.0（`数据/许可/OSM_ODbL_notice.txt`）。
- 边界：本地渲染图不是 GeoLibre 工作台截图；改图前/后与复核图均由 Python 生成，底图为课程 OSM 数据，仅作教学示意；正式发布须保留 OSM 署名并履行地图审核。`baseRevision`/`docRevision` 未获取，不得填写虚构修订号。

## 外部环境与预演说明

- 本机不可用：GeoLibre 实时工作台（`E_NOT_CONNECTED`）、QGIS GUI；步骤 3、5、6 属**环境前提，未在本机实跑**。
- 预演方式：打开 GeoLibre 工作台并加载 parks/pois/roads_major，调用 `geolibre_status` 取 `docRevision` 作为 `baseRevision`，按 `ops/geolibre_ops_proposal.json` 的 ops 调用 `geolibre_change(propose)`，查看渲染预览，由人确认后 `apply`（带相同 baseRevision 与 proposalId），再 `geolibre_status` 核对修订号 +1、`geolibre_render(includeLegend:true)` 出验收图；步骤 6 用 `geolibre_view` 的 set/highlight/clear，核对修订号不变。
- 降级路径：无工作台时用本示例的本地前/后图 + 审计单 + `geolibre_session_note.json` 完成课堂演示，并如实注明环境。

## 作业与自检

- 对应“作业与验收”：`outputs/audit_sheet.md` 已含必含内容 ①–⑥（指令原文、ops 摘要、修订号记录、验收结论、风险、许可署名）；三张图分别为 `parks_before_after.png`（改图前 + 本地等价改图后）、`parks_local_verify.png`（本地复核图）与 `kuanzhai_500m_poi.png`。
- 拿到工作台后需补：真实 baseRevision / apply 后 docRevision、工作台渲染截图（含图例与 OSM 署名）并把审计单中的未勾选项补齐。
- 自检命令：`python 示例/第一季/1-10/run.py`；核对 `outputs/parks_filtered_attrs.json` 中 2 个公园、`outputs/summary.json` 中 `kuanzhai_500m.pois_within_500m=131` 与 `food_count=44`。