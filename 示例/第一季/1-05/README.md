# 1-05｜地图不是越花越好：专题制图与误导地图

- 对应视频文案：[1-05 专题制图与误导地图](../../../视频文案/第一季/1-05_专题制图与误导地图.md)
- 演示入口：`python 示例/第一季/1-05/run.py`（仓库根目录执行，也支持任意 cwd）
- 本机实测状态：步骤 1–4 已实跑并通过断言，`meta.verified=true`
- 外部预演项：步骤 5（可选）QGIS 交互出图、GeoLibre 交互出图——环境前提，未在本机实跑，预演步骤见 `config/qgis_styling.md`

## 这一集演示什么

这一集用成都 OSM `parks` 图层做一次“会误导人的专题图 vs 经过修正的专题图”对照：先核对 352 个面里只有 135 个有 `name`，明确“不是全市公园总数”；再投影到 EPSG:32648 按几何重算面积；然后分别用等间隔、分位数、自定义三种方法分级并核对数量；最后用 Python/matplotlib 生成三张带完整图面要素的专题图、一张分级数量对比图和一张面积分布图。

教学核心是“分级方法会改变读者看到的故事”：等间隔断点 0–37.58–75.15–112.73–150.31 ha 把 132 个公园（97.8%）压进第一类，图上几乎只有两三个深色点；分位数得到 34/33/34/34 的均衡四类；自定义 0/1/5/15/50/160 ha 得到 41/45/36/11/2 的五级，更适合讲“成都大多数公园很小、少数几个超大”。前两名（凤凰山公园 150.3 ha、百仁城市文化公园 112.6 ha）合计占命名公园总面积的 26.5%。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：核对公园图层与命名口径 | 读 `chengdu_osm.gpkg` 的 `parks`，统计总数、有 name/无 name、字段面积前两名 | `outputs/parks_naming_audit.json`；total 352、named 135、unnamed 217；字段最大 150.3 ha、第二 112.6 ha |
| 步骤 2：投影到 EPSG:32648 并重算面积 | 对 135 个命名公园 `to_crs(32648)`，按几何重算 ha，与 area_m2 字段对照，统计分位断点 | `outputs/parks_named_area.csv`；n=135、total 993.0 ha、mean 7.36、median 2.98、max 150.3、min 0.12；分位断点原始 [0.1175, 0.5447, 2.9775, 7.5379, 150.301]；字段与几何最大差约 5e-6 ha |
| 步骤 3：三种分级数量核对 | 等间隔 / 分位数（精确断点 + 左闭右开）/ 自定义三级计数，并断言总数 135 | `outputs/classification_counts.csv`；等间隔 [132, 1, 1, 1]，分位数 [34, 33, 34, 34]，自定义 [41, 45, 36, 11, 2] |
| 步骤 4：出图与图面要素 | matplotlib 绘制三张专题图（单色顺序色带、图例+单位、10 km 比例尺、指北针、道路底图、口径副标题、OSM 署名），加分级对比图与面积分布图 | `outputs/parks_equal_interval.png`、`parks_quantile.png`、`parks_custom.png`、`classification_comparison.png`、`area_distribution.png`；图面含标题/图例/比例尺/指北针/来源/日期/口径 |
| 步骤 5（可选，需环境）：GeoLibre 或 QGIS 交互出图 | 环境前提，未在本机实跑；提供 QGIS 分级符号化、筛选表达式、打印布局与 GeoLibre 样式预演步骤 | `config/qgis_styling.md` |

## 运行方式

依赖：Python 3.12、geopandas 1.2+、pyogrio、pandas、numpy、matplotlib（中文字体由 `示例/_shared/demo_utils.py` 自动选择）。无需联网，不修改 `数据/`，不调用 QGIS/GeoLibre。

```powershell
python 示例/第一季/1-05/run.py
```

实测耗时约 3.6 秒。脚本无随机性，重复运行覆盖本集 `outputs/`，结果一致。

## 实测结果

- **命名口径**：`parks` 352 个面；有 name 135 个；无 name 217 个。字段 `area_m2/10000` 最大 150.3 ha、第二 112.6 ha。
- **面积重算（EPSG:32648）**：n=135，合计 993.0 ha，均值 7.36 ha，中位数 2.98 ha，最大 150.3 ha，最小 0.12 ha；分位断点（精确值）0.1175、0.5447、2.9775、7.5379、150.301 ha（显示为 0.12、0.54、2.98、7.54、150.30）；前两名 150.3 + 112.6 ha 合计占 26.5%；字段 `area_m2` 与几何重算最大差约 5e-6 ha。
- **三种分级**：
  - 等间隔 `[0, 37.58, 75.15, 112.73, 150.31]`（右开，最大值 150.301 落入最后一类）→ **132 / 1 / 1 / 1**；
  - 分位数精确断点（边界 ±1e-9 构造左闭右开）→ **34 / 33 / 34 / 34**；
  - 自定义 `[0, 1, 5, 15, 50, 160]` → **41 / 45 / 36 / 11 / 2**；
  - 三者合计均为 135。
- **图面**：三张专题图均含主标题“成都 OSM 公园面积专题图（135 个命名面）”、分级副标题（断点与数量）、图例（单位 ha）、10 km 比例尺、指北针、浅灰道路底图、OSM 署名与“非全市公园总数 / EPSG:32648 / 教学演示”边界说明。等间隔图视觉上几乎全为最浅色，分位数与自定义图层次清晰。
- **作业支撑**：`outputs/map_notes.md` 给出图注、断点、口径、五条自我批评（分级、色带、口径、坐标/面积、读者误读）与“修改前/后”建议，可直接对照作业要求。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：命名口径、面积统计、三种分级断点与数量、产物字节数、外部项说明 |
| `outputs/parks_naming_audit.json` | 352 / 135 / 217 命名口径与字段面积前两名 |
| `outputs/parks_named_area.csv` | 135 个命名公园的面积表（字段面积、UTM 重算 ha、三种分级标签），按面积降序 |
| `outputs/classification_counts.csv` | 三种分级每类的上下界、数量、占 135 的百分比 |
| `outputs/parks_equal_interval.png` | 等间隔分级专题图（反例：132/1/1/1，绝大多数同色） |
| `outputs/parks_quantile.png` | 分位数分级专题图（34/33/34/34，四类均衡） |
| `outputs/parks_custom.png` | 自定义五级专题图（41/45/36/11/2，推荐主图） |
| `outputs/classification_comparison.png` | 三种分级数量对比柱状图（等间隔被极端值主导 vs 分位数/自定义更均衡） |
| `outputs/area_distribution.png` | 135 个公园面积分布直方图（对数纵轴，标注中位数、Q3、等间隔首断点、Top3 公园、Top2 占比 26.5%） |
| `outputs/map_notes.md` | 制图说明与五条自我批评、修改前后建议、Columbus 不可用说明 |
| `config/qgis_styling.md` | 步骤 5 QGIS / GeoLibre 交互出图预演步骤（环境前提，未在本机实跑） |

## 数据、许可与边界

- `数据/02_城市OSM/chengdu_osm.gpkg`（`parks` 352 面的实际读取来源）：© OpenStreetMap contributors，ODbL 1.0（2026-12-27 取数）；同目录 `parks.geojson` 仅作为同一公园图层的对照口径，未参与本示例统计/出图。
- `数据/02_城市OSM/roads_major.geojson`（2081 条主干道）：© OpenStreetMap contributors，ODbL 1.0，用作浅灰底图。
- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`：仅作为反例说明（标签 EPSG:4326 但数值为局部坐标、area_km2 无真实物理意义），**本集未用其出图**，也不得用作位置图或面积依据。
- 边界：135 个命名面不是成都市官方公园总数，993.0 ha 也不是全市公园面积；本快照仅覆盖成都 OSM 研究区；所有面积均在 EPSG:32648 下按几何重算；未命名面（217 个）未入图。专题图仅用于教学与制图讨论，不构成规划或统计发布依据；公开地图发布须遵守《地图管理条例》并履行审核。
- `outputs/` 合计约 1.0 MB。

## 外部环境与预演说明

- 本机未安装 QGIS GUI、未连接 GeoLibre 工作台，步骤 5 的 QGIS 交互出图与 GeoLibre 交互出图均未在本机实跑，已在 `meta.unverified_external` 如实标注。
- 预演材料：`config/qgis_styling.md` 给出 QGIS 图层重投影、字段计算器 `$area/10000`、筛选表达式（135 个命名面）、三种分级断点与色带、打印布局要素，以及 GeoLibre 加载/样式/署名步骤；分级结果应与 `outputs/classification_counts.csv` 一致。
- 降级路径：本集步骤 1–4 全部由 Python 完成并已实跑，QGIS/GeoLibre 只是交互复现方式，不影响核心结论与产物。

## 作业与自检

对应作业：① 用 135 个命名公园做一张专题图，分级方法自选；② 写 5 条自我批评，至少覆盖分级、色带、口径、坐标/面积、读者误读中的 3 类；③ 附修改前后对比并说明改了什么、为什么。

- ① 可以 `outputs/parks_custom.png`（或分位数图）为参考，但需自己运行脚本、按自己的分级方法出图并写图注；切勿使用等间隔图作主图。
- ② `outputs/map_notes.md` 已给出覆盖全部 5 类的五条批评，可作为自查提纲，建议替换成自己的表述。
- ③ 等间隔图（`parks_equal_interval.png`）对比自定义图（`parks_custom.png`）+ `classification_comparison.png` 即为修改前后示例。
- 自检命令（应输出 `352 135`）：

```powershell
python -c "import geopandas as gpd; g=gpd.read_file('数据/02_城市OSM/chengdu_osm.gpkg', layer='parks'); print(len(g), int(g['name'].notna().sum()))"
```

- 完整复现：`python 示例/第一季/1-05/run.py` 应全部 `[CHECK] PASS` 且退出码 0；再运行 `python 示例/verify_examples.py --ep 1-05` 校验结构。
