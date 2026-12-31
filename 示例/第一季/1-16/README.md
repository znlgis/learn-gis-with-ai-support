# 1-16｜GIS 里的坐标从哪来？测量学与 GNSS 入门

- 对应视频文案：[1-16_测量学与GNSS.md](../../../视频文案/第一季/1-16_测量学与GNSS.md)
- 演示入口：`python 示例/第一季/1-16/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（Python 3.12、geopandas 1.2.1、pyproj 3.8.0、GDAL 3.13.4；约 1.5–2 秒）
- 外部预演项：QGIS GUI 叠加底图（环境前提，未安装/未实跑；以 geopandas + matplotlib 落图替代）

## 这一集演示什么

用 NOAA/NGS 华盛顿特区 681 个真实控制点（NAD 83 / NAVD 88）讲清“坐标从哪里来”：先核对数据结构与范围，确认它是**美国华盛顿**、不是成都也不是 CGCS2000；再统计基准、正高/椭球高/大地水准面差距、等级与标石；用 pyproj 做 EPSG:4326 ↔ EPSG:26918 正反算，复现文案的毫米级差；故意把经纬度当 EPSG:3857 坐标，看它落到几内亚湾“零点”；解释 `h ≈ H + N` 的高程基准关系。最后用 3 个**教学模拟** RTK 点走一遍“RTK → CSV → GPKG → 落图”，并输出 AI 审计清单与纠错记录。所有图件均用真实课程数据绘制并带署名。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：核对控制点结构与范围 | `geopandas.read_file` 读取 `control_points.gpkg`，核对要素数、CRS、几何类型、字段、范围，并对照 CSV 行数与唯一 ID | 681 个 Point，EPSG:4326，范围 (−77.07957, 38.86028)–(−76.96, 38.93944)，唯一 ID 681，CSV 681 行；位于华盛顿；见 `outputs/control_points_stats.json` 与 `outputs/results.md` |
| 步骤 2：基准、高程与等级统计 | 统计 horizontal/vertical datum、county、elev_m、geoid_height_m、ellipsoid_height_m、pos_order、vert_order | 水平基准 NAD 83 × 681；NAVD 88 648 + 空 33；county：DC 605 / ARLINGTON 72 / PRINCE GEORGES 3 / C OF ALEXANDRIA 1；elev_m 648 个 −25.058~181.300 m（均值 18.861）；geoid 681 个 −32.254~−31.964 m（均值 −32.093，GEOID18）；椭球高 34 个，同时有正高与椭球高 33 个；pos_order 2 等 159/3 等 128/1 等 7/空 387；vert_order 1 等 248/2 等 83/3 等 12/空 338；`outputs/elevation_datum.png`、`outputs/dc_control_points_map.png` |
| 步骤 3：坐标正反算（到毫米级） | 用 `Transformer.from_crs('EPSG:4326','EPSG:26918', always_xy=True)` 正算 AH7372 并对全 681 点求残差；再用反向 Transformer 反算 | AH7372：lat 38.892800719、lon −77.036550903；记录 easting 323377.741 / northing 4306851.99；复算 323377.7411 / 4306851.9902；差 0.0001 m（东）/ 0.0002 m（北）；反算差约 −1.29e−9° / −1.93e−9°；全 681 点最大残差 0.0005 m；`elev_m=3.144`、`geoid_height_m=−32.08`、`marker=DD = SURVEY DISK` |
| 步骤 4：故意用错 CRS，观察落点 | 把 AH7372 经纬度当作 EPSG:3857 坐标，再用 EPSG:3857→4326 转换；同时列出把 easting/northing 当经纬度的数值范围 | 落点 (−0.000692, 0.000349)，在几内亚湾“零点”附近，距正确位置约 8,891.0 km；而华盛顿到天府广场大圆距离约 12,303.5 km（口径不同，不混用）；easting 范围 319,583.809–330,027.154、northing 4,303,112.618–4,312,057.565 明显不是经纬度；`outputs/wrong_crs_world.png` |
| 步骤 5：高程基准关系 | 取 33 个同时有 `elev_m` 与 `ellipsoid_height_m` 的点，计算 h−H 并与 `geoid_height_m` 对照 | 33 个点；h−H 范围 −32.211~−31.987 m，均值 −32.086 m；geoid 均值 −32.093 m；公式 h ≈ H + N，N 为负 → 椭球高比正高低约 32 m；GEOID18 仅适用美国；`outputs/elevation_datum.png` 右图 |
| 步骤 6：RTK → CSV → GPKG → 落图（教学模拟） | 写入 3 个模拟点（RTK001 FIXED/RTK002 FLOAT/RTK003 SINGLE）→ `outputs/rtk_demo.csv` → GeoDataFrame → `outputs/rtk_points.gpkg`（layer `rtk_points`）→ 叠加成都 OSM 公园/道路落图 | 读回 3 点、EPSG:4326、字段含 point_id/lat/lon/elev_m/datum/crs/fix_status/time_utc/note；范围 [104.0618, 30.6521, 104.0702, 30.6605] 在成都中心城区；`outputs/rtk_map.png`；全程标注“教学模拟，非真实外业成果” |
| 步骤 7：AI 审计（流程） | 输出 9 项审计清单（基准站/CORS、基准、投影、高程系统、固定解、观测时间、天线高、精度评定、复测规则）+ 3 条 AI 错误与纠正 + RTK 字段清单 | `outputs/ai_audit.md`；summary.json 的 `ai_audit` |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-16/run.py
```

- 依赖：Python 3.12、geopandas、pyproj、pandas、numpy、shapely、matplotlib；不需要联网；不需要 QGIS。
- 运行时间：本机约 1.5–2 秒（图 4 张，`outputs/` 约 1.5 MB）。
- 输出只写入本集 `outputs/`，不修改课程数据；每次运行会覆盖本集 `outputs/rtk_points.gpkg`。
- 自检：`python 示例/verify_examples.py --ep 1-16`；也可直接查看 `outputs/results.md` 与 `outputs/summary.json`。

## 实测结果

本机实跑（2026-12-30）关键数字与文案预期全部一致，`du.check` 断言全部 PASS：

- 结构：681 点、EPSG:4326、Point；范围 (−77.079570689, 38.860277778)–(−76.96, 38.939444444)；CSV 681 行；唯一 ID 681 个。
- 基准与等级：horizontal_datum 全为 NAD 83；vertical_datum NAVD 88 648、缺失 33；county 为 DC 605 / ARLINGTON 72 / PRINCE GEORGES 3 / C OF ALEXANDRIA 1；pos_order 空 387、2 等 159、3 等 128、1 等 7；vert_order 空 338、1 等 248、2 等 83、3 等 12。
- 高程：elev_m 非空 648（−25.058~181.300 m，均值 18.861 m）；geoid_height_m 681 个（−32.254~−31.964 m，均值 −32.093 m，GEOID18）；ellipsoid_height_m 34 个；两者同时有值 33 个，h−H 均值 −32.086 m、范围 −32.211~−31.987 m。
- 正反算：AH7372 正算差 0.0001 m（东）/0.0002 m（北）；反算回原经纬度差 −1.29e−9° / −1.93e−9°；全 681 点正算最大残差 0.0005 m（东、北）；elev_m 3.144、geoid −32.08、marker DD = SURVEY DISK。
- 错用 CRS：把 (−77.036550903, 38.892800719) 当 EPSG:3857 → (−0.000692, 0.000349)；错误落点距正确位置约 8,891.0 km；华盛顿到天府广场大圆距离约 12,303.5 km。
- RTK 模拟：`rtk_demo.csv` 3 行 → `rtk_points.gpkg` 读回 3 点、EPSG:4326、fix_status = FIXED/FLOAT/SINGLE、范围 [104.0618, 30.6521, 104.0702, 30.6605]。
- 审计：`ai_audit.md` 9 项审计清单、3 条纠错、RTK 字段清单。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：结构/基准统计、正反算、错用 CRS、高程关系、RTK 模拟、AI 审计 |
| `outputs/results.md` | 人读版实测结果（步骤 1–7） |
| `outputs/control_points_stats.json` | 控制点完整统计与正反算、错用 CRS、高程关系明细 |
| `outputs/ai_audit.md` | AI 审计清单、典型错误与纠正、RTK→GIS 字段清单 |
| `outputs/dc_control_points_map.png` | 681 个 NGS 控制点按正高着色，无正高点空心红圈，AH7372 标注（NAD83/NAVD88，非成都） |
| `outputs/elevation_datum.png` | 正高分布直方图 + 椭球高−正高 vs GEOID18 散点 |
| `outputs/wrong_crs_world.png` | Natural Earth 世界底图上的正确落点（华盛顿）与错用 3857 后的落点（几内亚湾） |
| `outputs/rtk_map.png` | 3 个教学模拟 RTK 点叠加成都 OSM 公园/道路，按 fix_status 着色 |
| `outputs/rtk_demo.csv` | 教学模拟 RTK 成果表（UTF-8 BOM，3 行） |
| `outputs/rtk_points.gpkg` | 教学模拟 RTK 点 GeoPackage（layer `rtk_points`，3 点，EPSG:4326） |

## 数据、许可与边界

- `数据/07_测量控制点/control_points.gpkg`、`control_points.csv`、`_source/`：NOAA/NGS Datasheets Feature Service（item 6eee2eaa804842b385c9298160cc6e70），**公有领域 / CC0 1.0**（见 `数据/07_测量控制点/LICENSE_NGS_CC0.txt`）；2026-12-27 快照，681 个点。
- `数据/02_城市OSM/chengdu_osm.gpkg`：© OpenStreetMap contributors，ODbL 1.0（仅作 RTK 落图参照底图）。
- `数据/01_全球底图/natural_earth_110m.gpkg`：Natural Earth 110m（公有领域）。
- **重要边界**：① 控制点是美国华盛顿特区（NAD 83 / NAVD 88），**不是成都、不是 CGCS2000**；不可当成都项目控制网，跨基准使用需正式转换。② `elev_m` 是 NAVD 88 正高，不是椭球高；椭球高仅 34 个点有值。③ GEOID18 仅适用美国区域，不能把 −32 m 的 N 值套到成都。④ `rtk_demo.csv` / `rtk_points.gpkg` 为**教学模拟数据**，不是真实外业 RTK 成果，不得作为测绘成果提交或使用。⑤ 所有结果仅用于教学；成果数据未修改。
- 合规提示：公开传播保留 “NOAA/NGS · CC0 1.0”“© OpenStreetMap contributors · ODbL 1.0” 与 Natural Earth 署名；真实测绘项目须使用合规来源与资质。

## 外部环境与预演说明

- **QGIS GUI 叠加 OSM 底图**（环境前提，未安装/未实跑）：文案步骤 6 的验证提到在 QGIS 叠加 OSM 公园底图。本示例用 geopandas 读取 OSM 公园/道路并落到 `outputs/rtk_map.png` 替代，未在 QGIS 中操作，也不声称已在 QGIS 中验证。
- 降级路径：所有统计、正反算、错用 CRS、高程关系与 RTK 落图均由本机 Python 栈独立完成并断言，不依赖 QGIS。
- **RTK 全流程为教学模拟**：未连接真实 CORS/基准站，未做真实观测、天线高与精度评定；这些在 `ai_audit.md` 中列为“真实项目需补充”。

## 作业与自检

- 作业要求《一个点从 RTK 到 GIS 图层》说明 + 代码/命令截图 + AI 审计记录。本示例支撑：① 流程图要素 → 见 `outputs/ai_audit.md` 的流程审计表与 README 步骤 6；② 字段清单 → `outputs/rtk_demo.csv` 与 `ai_audit.md`；③ 控制点实测统计（681、648、33、34、NAD 83、NAVD 88、elev 范围、easting/northing 复算差）→ `outputs/results.md`；④ 错用 CRS 对照 → `outputs/wrong_crs_world.png`；⑤ “华盛顿/NAD83/NAVD88，不是成都/CGCS2000”已写入图面、summary 与 audit；⑥ AI 审计记录 → `outputs/ai_audit.md`。
- 自检命令：

```powershell
python 示例/第一季/1-16/run.py
python 示例/verify_examples.py --ep 1-16
# 也可独立核对：
ogrinfo -so 数据/07_测量控制点/control_points.gpkg control_points | Select-String "Feature Count|Extent"
```

脚本断言覆盖：681 点/CSV 681 行、EPSG:4326/Point、范围在华盛顿、唯一 ID 681、NAD 83/NAVD 88 648+33、county 分布、elev/geoid 统计、33 点 h−H 均值 −32.086、等级统计、AH7372 正算 0.0001/0.0002 m、反算 <1e−8°、全点残差 ≤1 mm、错用 CRS 落点、RTK GPKG 3 点/EPSG:4326/FIXED-FLOAT-SINGLE/成都范围。全部通过后退出码为 0。
