# 2-02｜网络分析：从缓冲区到真实路网，1 公里到底能走到哪

- **对应视频文案**：[2-02_网络分析从缓冲区到真实路网.md](../../../视频文案/第二季/2-02_网络分析从缓冲区到真实路网.md)
- **演示入口**：从仓库根执行 `python 示例/第二季/2-02/run.py`（任意 cwd 亦可；本机实测约 3.8 秒）。
- **本机实测状态**：已验证（`verified: true`），步骤 1–4 全部实跑，输出 0.94 MB；`pytest` 4 项通过。
- **外部预演项**：OSMnx（步骤 5，可选对照）——环境前提，未在本机实跑；本机未安装 osmnx，已保留 `osmnx_optional_preview.py` 与 `requirements-optional.txt`，主线用本机 geopandas/networkx/scipy 复现。

## 这一集演示什么

以成都主城 OSM 数据为例，把“1 km 直线缓冲区”与“真实路网 1 km 服务区”并排算一遍：读取 7,685 条道路、129 家医院、352 个公园（命名 135）等图层，投影到 EPSG:32648，用 8 m 格点节点化建无向图（30,274 节点 / 35,226 边 / 53 个连通分量），在最大连通分量上计算设施吸附距离；再用 Dijkstra 截断 1,000 m 从 129 家医院出发做路网服务区，与 1 km 直线缓冲的多种口径逐一对比。结论很直观：直线 1 km 命中 101/135 个命名公园质心，但路网 1 km 节点口径只有 70/135，把两端吸附距离算进去的“门到门口径”只剩 36/135；把阈值放宽到 1.2 km（15 分钟步行）门到门口径回到 48/135。顺带回答“直线到底高估了多少、为什么”。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：看数据与字段 | 用 `geopandas.read_file` 读 6 个图层与 `roads_major.geojson`，核对数量、字段、oneway/lanes、范围 | `outputs/layer_counts.csv`、`outputs/layer_audit.json`；roads 7,685、hospitals 129、parks 352（命名 135）、pois 6,942、water 160、universities 37、roads_major 2,081；oneway yes/no/空 = 2,098/83/5,504，lanes 非空 768；roads 范围 103.9757–104.1400°E、30.6070–30.7551°N |
| 步骤 2：投影与节点化建图 | `build_graph()`：`to_crs(32648)`，坐标 /8 四舍五入为节点键，相邻异键连无向边，边长按取整格点 `hypot(dx,dy)`，同节点对保留较短边 | `outputs/graph_stats.json`；30,274 节点、35,226 边、53 个连通分量；最大分量 29,836 节点（98.6%），其余 52 个分量共 438 节点、次大 128 节点 |
| 步骤 3：连通性与吸附检查 | 在最大连通分量节点上建 `cKDTree`，对 129 家医院质心、135 个命名公园质心求最近节点距离；对全部 352 个公园质心也求吸附 | `outputs/hospital_snap_distances.csv`、`outputs/park_snap_distances.csv`、`outputs/snap_distance_hist.png`；医院中位 89.4 m、P90 2,582.8 m、最大 5,105.9 m，≤500 m 89 家、≤1,500 m 103 家；命名公园中位 85.2 m、≤500 m 109 个、≤1,500 m 132 个 |
| 步骤 4：1 km 直线缓冲对照与路网服务区 | 直线：医院质心/面 1 km buffer 并集 ∩ 各类公园口径；路网：每院 Dijkstra 截断 1,000 m（另算 1,200 m），分别按“节点可达”与“医院吸附+路网+公园吸附≤阈值”门到门两种口径统计；青羊区妇幼保健院单院样例 | `outputs/accessibility_compare.csv`、`outputs/park_accessibility.csv`、`outputs/qingyang_hospital.json`、`outputs/accessibility_map.png`、`outputs/qingyang_service_area.png`、`outputs/report.md`；直线 101/111/270/284，路网节点 70、门到门 36、1.2 km 门到门 48；青羊区妇幼保健院质心 1 km 缓冲裁剪道路 349 段、52.80 km |
| 步骤 5（可选，环境前提）：OSMnx | 本机未安装，未实跑；保留 `osmnx_optional_preview.py`（`ox.graph_from_bbox(30.76, 30.60, 104.14, 103.97, network_type='walk')` → 投影 → `ox.basic_stats`）与 `requirements-optional.txt` | `meta.unverified_external` 如实标注；如预演环境安装后运行，可比较节点/边量级，注意 OSMnx 含复杂交叉口展开、不能与自建图直接逐数相等 |

## 运行方式

```powershell
# 仓库根执行；任意 cwd 均可
python 示例/第二季/2-02/run.py

# 可选自检（run.py 末尾会自动运行并写入 outputs/pytest_output.txt）
python -m pytest 示例/第二季/2-02/tests -q
```

- **依赖**：Python 3.12 + geopandas 1.2.1 + shapely 2.2.0 + networkx 3.7 + scipy 1.18.1 + pandas + matplotlib + pytest（本机均已装）。**不需要 OSMnx、不联网**。
- **预计耗时**：本机约 3.8 秒（建图约 1.5 s、两轮 129 院 Dijkstra 共 0.17 s、出图约 1 s）。固定参数，无随机数。
- **输出**：仅写本集 `outputs/`，不修改 `数据/`。

## 实测结果（本机实跑）

- **研究区**：roads 外接范围 103.9757–104.1400°E、30.6070–30.7551°N（OSM 获取日期 2026-12-27）；分析 CRS 全程 EPSG:32648。
- **图与连通性**：30,274 节点、35,226 边、53 个连通分量；最大分量 29,836 节点（98.6%）；其余 52 个分量合计 438 节点，次大碎片 128 节点。`oneway` yes 2,098 / no 83 / 空 5,504，`lanes` 非空 768。
- **吸附距离**：医院中位 89.4 m、P90 2,582.8 m、最大 5,105.9 m；≤500 m 89 家、≤1,500 m 103 家（其余 26 家 >1,500 m 需注意）。命名公园中位 85.2 m、≤500 m 109 个、≤1,500 m 132 个。
- **直线 1 km 缓冲口径**：医院质心缓冲并集 ∩ 命名公园质心 **101/135**；∩ 命名公园面 **111/135**；∩ 全部 352 个公园面 **270/352**；医院面缓冲并集 ∩ 全部公园面 **284/352**（医院面缓冲 ∩ 命名公园面 115/135，∩ 命名公园质心 109/135）。
- **路网 1 km 口径**（文案未给网络口径的预期值，以下为本机实测）：节点可达口径（公园吸附节点落在任一医院 1 km 可达节点集）命中命名公园 **70/135**（51.9%）；计入两端吸附距离的门到门口径（医院吸附 + 路网 + 公园吸附 ≤ 1,000 m）命中 **36/135**（26.7%），节点口径与门到门口径之间相差 34 个公园（因吸附距离超预算被排除）。Dijkstra 每院可达节点 5–1,025 个，中位 193。
- **15 分钟步行版本**：直线 1.2 km 质心缓冲 ∩ 命名公园质心 115/135、∩ 命名公园面 125/135；路网 1.2 km 门到门口径 48/135（全量 352 个公园：节点口径 210、门到门 103）。
- **单院样例（青羊区妇幼保健院）**：质心 1 km 直线缓冲裁剪道路 349 段、总长 52.80 km；吸附节点被 2 家医院共享；该院 1 km 门到门口径覆盖命名公园 13 个。其直线缓冲圆明显大于沿路网 1 km 可达路段，见 `qingyang_service_area.png`。
- **自检**：`outputs/pytest_output.txt` 4 项通过，耗时 0.05 s；`run.py` 内全部 `[CHECK] PASS`。
- **与文案预期对齐**：图规模、连通性、吸附距离、四种直线缓冲口径、青羊区样例数字均与文案实测值一致；路网覆盖为新增实测指标，无文案预期可对，已在报告中解释。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：图层核对、图统计、吸附统计、直线/路网对比、青羊样例、pytest 结果与产物列表 |
| `outputs/layer_audit.json` | 各图层数量、字段/几何类型、oneway/lanes 统计、roads 范围、命名公园数 |
| `outputs/layer_counts.csv` | 图层 → 要素数、几何类型、CRS 一览 |
| `outputs/graph_stats.json` | 节点/边/连通分量、最大分量占比、前 5 大分量、建图方法与 8 m 容差说明 |
| `outputs/hospital_snap_distances.csv` | 129 家医院到最近路网节点距离、节点键、500/1,500 m 标记（按距离降序） |
| `outputs/park_snap_distances.csv` | 135 个命名公园到最近路网节点距离（按距离降序） |
| `outputs/park_accessibility.csv` | 全部 352 个公园的直线/路网可达性逐项标记与最小门到门距离（m） |
| `outputs/accessibility_compare.csv` | 13 行口径对比：直线 1 km 多口径、路网节点/门到门、1.2 km 步行版本、全量 352 公园 |
| `outputs/qingyang_hospital.json` | 青羊区妇幼保健院单院样例：质心坐标、吸附距离、共享节点医院数、缓冲裁剪 349 段/52.80 km、路网可达节点/边/长度 |
| `outputs/accessibility_map.png` | 主地图：道路底图、1 km 直线缓冲并集、命名公园命中/未命中、医院质心、青羊区医院标记与统计框、图例、署名 |
| `outputs/snap_distance_hist.png` | 医院/命名公园吸附距离分布直方图（中位线、500 m 阈值、P90 与计数标注） |
| `outputs/qingyang_service_area.png` | 青羊区妇幼保健院放大图：1 km 直线缓冲圆 vs Dijkstra 1 km 可达路段、质心与吸附节点 |
| `outputs/report.md` | 《医院—公园可达性对比小报告》：数据范围、图统计、吸附、对比表、差异来源与边界 |
| `outputs/pytest_output.txt` | `pytest tests -q` 输出（4 passed） |
| `tests/test_accessibility.py` | 4 个 pytest 用例：图层/图统计、吸附距离、直线/路网对比与青羊样例、产物与报告边界 |
| `osmnx_optional_preview.py` | OSMnx 可选对照预演脚本（环境前提，未实跑；不参与 run.py） |
| `requirements-optional.txt` | 可选对照依赖说明（仅 osmnx） |
| `AI_AUDIT.md` | 针对文案“AI 翻车现场”的对应设计与核对记录 |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`（roads、hospitals、parks、pois、water、universities）与 `数据/02_城市OSM/roads_major.geojson`：© OpenStreetMap contributors，ODbL 1.0；获取日期 2026-12-27。本示例未使用外部实时下载，全部来自课程数据。
- 方法边界：医院/公园用面质心参与吸附与统计，**质心不等于入口**；路网统一按**无向图**处理，未区分单行、车道、限行、步行天桥/地下通道；不含实时交通与拥堵；节点化容差 8 m 可能合并极近的平行道路；OSM 路网存在 53 个连通分量，分析只在最大分量上做吸附与 Dijkstra。
- 吸附口径：节点坐标为取整格点 ×8 m；同一节点被多家医院共享时，服务区会重叠（青羊区妇幼保健院吸附节点即被 2 家医院共享），报告用“节点可达”和“门到门口径”两套结果显式暴露该影响，未把共享节点当作真实相邻。
- 路网服务区不是严格等时圈：只计算节点到节点的路网距离并截断，未对每条道路做线性参考插值；直连边按 8 m 格点近似。
- 数据与结果仅用于方法教学，**不构成出行导航、医疗或公园选址决策依据**；本报告为课程作业口径，不宣称因果。

## 外部环境与预演说明

- **OSMnx（步骤 5，可选）**：本机未安装，未实跑，`meta.unverified_external` 已列明。预演步骤：`pip install osmnx` → 联网 → 运行 `python 示例/第二季/2-02/osmnx_optional_preview.py`（bbox 30.76, 30.60, 104.14, 103.97，`network_type='walk'`，投影后 `basic_stats`）。预期得到带投影的 MultiDiGraph，用于与自建图的节点/边量级对照；因节点化方法不同（OSMnx 会展开交叉口），数值不会逐项相等。**在安装并实跑前，本示例不声称 OSMnx 已通过。**
- **主线不依赖任何外部服务**：下载、建图、吸附、Dijkstra、绘图均在本机完成，断网可复现。

## 作业与自检

作业要求提交《医院—公园可达性对比小报告》：`report.md`、`analysis.py`（本示例为 `run.py`）、对比地图、吸附距离 CSV、`AI_AUDIT.md`。本示例已全部生成：

1. **全程 EPSG:32648**：所有 buffer、距离、Dijkstra 都用投影坐标，无 4326 直接算米制距离。
2. **节点数/边数/连通分量/最大分量占比**：30,274 / 35,226 / 53 / 98.6%，写入 `graph_stats.json` 与报告。
3. **吸附距离统计**：中位数、P90、≤500/≤1,500 m 纳入数与最大距离均在 `hospital_snap_distances.csv` 与 `park_snap_distances.csv`。
4. **直线 vs 路网数量对比与 ≥2 处差异来源**：报告第 4–5 节给出 13 行对比表与 4 条解释（绕行/路网结构、吸附距离吃掉预算、质心/面口径、阈值敏感性）。
5. **方法边界**：报告第 6 节写明质心≠入口、无向图、无实时路况、OSM 数据日期 2026-12-27、仅方法教学。
6. **自检命令**：`python 示例/第二季/2-02/run.py`（打印研究区、点数、图规模、吸附与对比数字）；`python -m pytest 示例/第二季/2-02/tests -q`；再对照 `ogrinfo -so 数据/02_城市OSM/chengdu_osm.gpkg roads` 应为 7,685。`python 示例/verify_examples.py --ep 2-02` 应通过。
