# 1-03｜Shapefile 又坏了？矢量数据质检 5 步法

- 对应视频文案：[1-03 矢量数据质检](../../../视频文案/第一季/1-03_矢量数据质检.md)
- 演示入口：`python 示例/第一季/1-03/run.py`（仓库根目录执行，也支持任意 cwd）
- 本机实测状态：步骤 1–4 已实跑并通过自检，`meta.verified=true`
- 外部预演项：步骤 5（选做）QGIS 目视复核——环境前提，未在本机实跑，预演步骤见 `qgis/qc_visual_check.md`

## 这一集演示什么

这一集用课程注入缺陷的 `parks_dirty.geojson`（22 条）走完矢量质检 5 步法：先看结构与字段；再逐要素检查几何有效性与属性问题，定位 P01–P05、P22 共 6 个问题并与 `answer_key.csv` 对照；接着用 `make_valid` 修复坏几何、补名、替换负面积哨兵值、去重，并重算 EPSG:32648 面积后复验；最后输出一步自检（22 3 1 1）与修复副本（21 0 0 0）。

核心教学点：`make_valid` 只做拓扑修复，不等于业务定稿。P01 蝴蝶结被拆成两叶后面积 305.6 ha，是字段值 150.3 ha 的两倍；P02 壳外约 110 km 的孔洞被变成独立多边形，面积由 112.6 ha 变成 179.8 ha。两者都必须旗标复核，不能直接把修复面积写回字段交付。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：查看脏数据与干净数据的结构 | 读取 dirty / clean / 原始 OSM parks，核对要素数、字段、CRS、范围 | `outputs/qc_structure.json`；dirty 22、clean 21、原始 parks 352、字段一致、范围 103.98095–104.12673°E / 30.59885–30.75284°N |
| 步骤 2：几何有效性与问题清单（核心脚本） | 逐条 `is_valid` + `explain_validity`；检查缺名、负面积、重复 osm_id；6 个问题与 `answer_key.csv` 对照 | `outputs/qc_geometry_report.csv`、`outputs/qc_issues.csv`、`outputs/answer_key_check.csv`；22/19/3；P01 Self-intersection、P02 Hole lies outside shell、P03 Ring Self-intersection；P04 缺名、P05 -999、P22 与 P06 重复 |
| 步骤 3：修复、重算与复验 | `make_valid` + 提取面部件 + 补名 + 哨兵面积重算 + 去重，另存修复副本并复验三项统计 | `outputs/repair_area_comparison.csv`、`outputs/parks_repaired.geojson`、`outputs/qc_reverify.json`、`outputs/qc_defects.png`；P01 150.3→305.6 ha、P02 112.6→179.8 ha、P03 38.5→38.4 ha；修复副本 21 条、无效 0、缺名 0、重复 0；P05=285109.4 m²；P04=天府艺术公园 |
| 步骤 4：一步自检与交付前终检 | 复跑有效性 / 空值 / 重复三项统计，输出终检清单与字段表 | `outputs/final_check.json`、`outputs/qc_report.md`；dirty 一步自检 22 3 1 1，repaired 21 0 0 0 |
| 步骤 5（选做，环境前提）：在 QGIS 里目视复核 | 环境前提，未在本机实跑；提供逐条对照表、QGIS 操作与常见错误 | `qgis/qc_visual_check.md` |

## 运行方式

依赖：Python 3.12、geopandas 1.2+、shapely 2.2+、pyogrio、pandas、numpy、matplotlib（中文字体由 `示例/_shared/demo_utils.py` 自动选择）。无需联网，不修改 `数据/` 原始文件，不调用 QGIS。

```powershell
python 示例/第一季/1-03/run.py
```

实测耗时约 3.3 秒。脚本固定不涉及随机性；重复运行覆盖本集 `outputs/`，结果一致。

## 实测结果

- **结构**：`parks_dirty.geojson` 22 条、`parks_clean.geojson` 21 条、`chengdu_osm.gpkg` 的 `parks` 352 条；dirty 与 clean 字段完全一致（park_id、osm_type、osm_id、name、leisure、access、opening_hours、area_m2、geometry）；dirty 范围 103.98095–104.12673°E、30.59885–30.75284°N。
- **有效性**：valid 19、invalid 3。原因原文：
  - P01 凤凰山公园：`Self-intersection[104.079416576372 30.740840691725]`
  - P02 百仁城市文化公园：`Hole lies outside shell[104.984674087757 31.6937288091343]`
  - P03 成都露天音乐公园：`Ring Self-intersection[104.0731349 30.7330461]`
- **属性问题**：缺 name 仅 P04（osm_id=837167065）；负面积仅 P05（area_m2=-999.0）；重复 osm_id 为 P06 与 P22（均为 299412561）。6 个问题全部与 `answer_key.csv` 的 `injected_defect` / `is_valid` 一致。
- **修复与面积**（EPSG:32648 重算，字段/修复后/buffer(0) 对照）：
  - P01：字段 150.30 ha，make_valid 后 305.57 ha（+103.3%），buffer(0) 152.79 ha；MultiPolygon；与 clean 参考 150.30 ha 差异显著，旗标 `area_review_required`，不直接改字段。
  - P02：字段 112.55 ha，make_valid 后 179.77 ha（+59.7%），buffer(0) 112.55 ha；MultiPolygon；与 clean 参考 112.55 ha 差异显著，旗标 `area_review_required`。
  - P03：字段 38.48 ha，make_valid 后 38.37 ha（-0.3%）；make_valid 原始类型 GeometryCollection，提取面部件后为 Polygon；记录微差并旗标复核。
- **修复副本**：`outputs/parks_repaired.geojson` 共 21 条（删除重复 P22），字段保留原始 9 列并增加审计列；无效几何 0、缺 name 0、重复 osm_id 0、负/零面积 0；P05 面积重算 285109.4 m²；P04 补名“天府艺术公园”；P01/P02 保留原始 `area_m2`，`area_review_required=true`。
- **面积参考**：`parks_clean.geojson` 在 EPSG:32648 下重算合计 638.34 公顷；修复副本按 make_valid 几何重算合计 860.73 公顷，多出的 222.39 公顷全部来自 P01/P02 的业务口径差异（P01 多 155.27 ha、P02 多 67.22 ha、P03 少 0.11 ha），说明不能把 make_valid 结果当 clean 等价物。
- **一步自检**：dirty 输出 22 3 1 1；修复副本复验 21 0 0 0。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：步骤状态、结构、有效性与问题清单、面积对比、复验、一步自检、处置策略 |
| `outputs/qc_structure.json` | dirty / clean / 原始 OSM parks 的要素数、字段、CRS、范围与字段一致性 |
| `outputs/qc_geometry_report.csv` | 22 条逐要素质检表：字段面积、几何面积、is_valid、原因、注入缺陷类型 |
| `outputs/qc_issues.csv` | 6 个问题定位与处置表（P01–P05、P22），含与 answer_key 对照结果 |
| `outputs/answer_key_check.csv` | 6 个问题的 answer_key 对照精简表（自查用，不对外发放答案表） |
| `outputs/repair_area_comparison.csv` | 3 个坏几何的字段面积 / 修复后面积 / buffer(0) 对照 / 差值% / 修复后类型 / 处置 |
| `outputs/parks_repaired.geojson` | 另存的修复副本（21 条，EPSG:4326，原始 9 列 + 审计列，P01/P02 旗标复核） |
| `outputs/qc_reverify.json` | 修复副本复验统计、P05/P04 结果、clean 参考面积 |
| `outputs/final_check.json` | 一步自检命令与输出、终检清单、交付字段列表 |
| `outputs/qc_report.md` | 质检报告（作业参考）：五步法逐项检查、6 个问题、面积对比、复验、复现命令 |
| `outputs/qc_defects.png` | 3 个坏几何修复前后对照图（UTM 局部坐标 + P02 全貌 inset）+ 面积对比柱状图 + 结论盒，含数据署名 |
| `qgis/qc_visual_check.md` | 步骤 5 QGIS 目视复核预演步骤与逐条对照（环境前提，未在本机实跑） |

## 数据、许可与边界

- `数据/02_城市OSM/qc_exercise/parks_dirty.geojson`（22 条，CRS EPSG:4326）与 `parks_clean.geojson`（21 条）：由成都 OSM 公园派生，© OpenStreetMap contributors，ODbL 1.0；脏几何与缺陷为教学注入，不是真实数据质量问题。
- `数据/02_城市OSM/qc_exercise/answer_key.csv`：教师答案，仅作业自查对照，不应随练习包公开或发给他人抄答案；本示例只读取核对，不复制进 `parks_repaired.geojson`。
- `数据/02_城市OSM/chengdu_osm.gpkg`（`parks` 352 条）：© OpenStreetMap contributors，ODbL 1.0（2026-12-27 取数），用于说明练习数据不是原始 OSM 公园全集。
- 边界：EPSG:4326 下不能直接算面积；所有公顷数均在 EPSG:32648 下按几何重算。`make_valid` 与 `buffer(0)` 结果不同，不能混用；P01/P02 修复面积不能直接写回字段，需业务复核。修复副本是教学处置演示，不构成对真实公园边界的权威认定。

## 外部环境与预演说明

- 本机无 QGIS GUI，步骤 5“QGIS 目视复核”未在本机实跑，已在 `meta.unverified_external` 如实标注；不伪造 QGIS 截图或“已通过”结论。
- 预演材料：`qgis/qc_visual_check.md` 给出加载方式、三个坏几何的定位坐标、属性问题核对、与脚本结果对照表及常见错误。
- 降级路径：目视复核的全部结论均可由 `run.py` 的数值输出（`qc_defects.png`、`qc_report.md`、`qc_issues.csv`）独立验证，不依赖 QGIS。

## 作业与自检

对应作业：用 `parks_dirty.geojson` 完成质检报告（5 步法逐项、6 个问题、3 个坏几何修复前后面积对比与处置、复验统计），附 `answer_key.csv` 对照记录。

- 可直接参考 `outputs/qc_report.md` 的报告结构与 `outputs/qc_defects.png` 的图表，但应自己运行脚本并用自己的话解释 P01/P02 为何不能直接写回字段。
- 一步自检命令（预期输出 `22 3 1 1`）：

```powershell
python -c "import geopandas as gpd; d=gpd.read_file('数据/02_城市OSM/qc_exercise/parks_dirty.geojson'); print(len(d), int((~d.geometry.is_valid).sum()), int(d['name'].isna().sum()), int(d['osm_id'].duplicated().sum()))"
```

- 完整复现：`python 示例/第一季/1-03/run.py` 应全部 `[CHECK] PASS` 且退出码 0；之后运行 `python 示例/verify_examples.py --ep 1-03` 校验结构。
