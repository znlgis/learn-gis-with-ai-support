# 2-25｜结营作品集与路演（第二季结营）

> 对应视频文案：[视频文案/第二季/2-25_结营作品集与路演.md](../../../视频文案/第二季/2-25_结营作品集与路演.md)  
> 演示入口：`python 示例/第二季/2-25/run.py`（仓库根目录执行）  
> 本机实测：✅ 通过（2026-12-30，Python 3.12.16 / GDAL 3.13.4 / geopandas 1.2.1）  
> 外部预演项：WebGIS / API / Cesium 演示录屏（步骤 6 环境前提，本机未录制界面演示）

## 这一集演示什么

把 25 集作业收束成可验收的作品集，本示例做成一套**可复现的作品集自检工具包**：

- 按文案步骤 2 逐项核对作品集会引用的核心数字：parks 352/135、hospitals 129、ST_B10 299.43–329.28 K、VIIRS 均值 75.29、地震 66,453 条、WorldCover 建成区 54.91%、NDVI 五年均值、DEM/坡度、NGS 681 点、校园建筑 1,097 栋、LiDAR DEM 191×196 等；
- 按步骤 3 扫描“教学虚构样例作品集”中的敏感措辞与百分比（主导/独立完成/99%/落地/上线/精通/百分比），给出逐条改写规则；
- 按步骤 4 生成三行**作品矩阵与证据卡**（分析 / 工程·Web / 三维·行业），每行写清“不能得出什么”；
- 按步骤 5 生成 5 分钟路演逐字稿（五段结构、约 1,341 字，建议计时 4:40–5:10）；
- 按步骤 7 生成七项评分表（7 项 × 5 分 = 35 分，≥24 进路演，任一项 0 分退回）、一页简历模板、`AI_AUDIT.md` 与提交前自检清单；
- 步骤 6 的 WebGIS/API/Cesium 演示录屏为环境前提，本机未实跑，已如实标注并给出本地替代路径。

## 文案步骤对照

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：确认环境与工作目录 | 记录 Python/GDAL 版本；从仓库根相对路径读取 `数据/` | `outputs/summary.json` 的 `environment` |
| 步骤 2：逐项核对核心数字 | 用 geopandas/GDAL 读取 parks、hospitals、pois、roads_major、ST_B10、VIIRS、WorldCover、NDVI、DEM、坡度、地震、NGS、校园建筑、LiDAR DEM 并逐项断言 | `outputs/summary.json` 的 `core_facts`；14 条 `du.check` 断言全部 PASS |
| 步骤 3：扫描敏感措辞与百分比 | 只扫描本示例生成的 `sample_portfolio.md`、`portfolio_matrix.md`、`pitch_5min.md`，命中项逐条列出并给改写规则 | `outputs/sensitive_scan.csv`、`outputs/sensitive_scan.md`（11 处命中，含 1 条故意保留的反面样例） |
| 步骤 4：写作品矩阵与证据卡 | 生成 3 行作品矩阵（分析 / 工程·Web / 三维·行业），含问题、数据与许可、方法、核心数字、限制、个人贡献、链接；生成天府广场 1 km 证据卡 | `outputs/portfolio_matrix.md`、`outputs/evidence_card.png` |
| 步骤 5：计时演练 5 分钟路演 | 生成五段式路演逐字稿（问题 1:00 / 数据 1:00 / 方法 1:30 / 结果与边界 1:00 / 复盘 0:30），并做字数检查 | `outputs/pitch_5min.md`（正文 1,341 字）；`summary.json.pitch_5min` |
| 步骤 6（环境前提，需预演）：WebGIS / API / Cesium 演示录屏 | 本机未录制界面演示，不声称已上线；用课程已有本地 WebGIS/API 示例与数据核对替代，录屏需预演或备用素材 | README 本说明；`meta.json.unverified_external`；可运行 `示例/第一季/1-12/run.py`、`示例/第二季/2-19/run.py` 等 |
| 步骤 7：提交前自检（文件、隐私与 AI 审计） | 生成提交清单、AI 审计模板、一页简历模板；对样例文本做百分比/敏感词扫描 | `outputs/checklist.md`、`outputs/AI_AUDIT.md`、`outputs/resume_template.md`、`outputs/sensitive_scan.md` |
| 作业：作品集 / 路演 / 简历 / 许可 / 审计 | 作品矩阵、证据卡、路演稿、评分表、简历模板、许可清单与 AI 审计可直接作为结营提交底稿（替换为个人真实经历） | 见下方产物清单 |

## 运行方式

- 环境：Windows + PowerShell、Python 3.12（OSGeo4W）、GDAL 3.13+、geopandas 1.2+、pandas、numpy、matplotlib（中文字体 Microsoft YaHei / SimHei）。
- 命令（仓库根目录）：

```powershell
python 示例/第二季/2-25/run.py
```

- 预计耗时：约 8–15 秒；无需联网；只读 `数据/`，只写本集 `outputs/` 与 `meta.json`。

## 实测结果

2026-12-30 运行结果（与视频文案预期一致）：

- **核心数字复核**（全部 PASS）：
  - parks **352** 面、**135** 个有名称（面积合计 1,344.49 ha、命名面 993.03 ha）；hospitals **129** 家；pois **6,942** 点；主要道路 **2,081** 条；
  - ST_B10 亮度温度 **299.427–329.285 K**，均值 **309.582 K**（未做发射率校正，非 LST）；
  - VIIRS 夜光 **1000×686**，0–2,569.965，均值 **75.287**（2023 年年均、原生约 500 m）；
  - 地震目录 **66,453** 条（M 4.5+，2015–2024；2024 年仅到抓取时点）；
  - WorldCover 2021：建成区 **54.91%**、树木 25.56%、农田 11.16%、草地 4.44%、裸地 3.50%、水体 0.43%；
  - NDVI 2019–2023 均值 **0.387 / 0.330 / 0.368 / 0.342 / 0.406**（单景年度值，非严格变化检测）；
  - 成都 DEM **483.36–544.96 m**、均值 508.86 m；坡度均值 **2.41°**；NGS 控制点 **681** 个（华盛顿特区，NAD83/NAVD88）；校园建筑 **1,097** 栋；`lidar_dem.tif` **191×196**。
- **天府广场 1 km 公园证据链**：以 (104.0657, 30.6570) 为圆心、半径 1,000 m，按公园面质心等距近似（与 2-19 同口径），命中 **10** 个公园质心，最近 **496.4 m**（`osm_id 993208574`，无名称，面积 11,682.7 m²）。
  - 说明：视频文案写“最近约 496.3 m”；本机按同一口径算得 496.39 m（四舍五入 496.4 m），差异 0.1 m 来自质心/舍入，本示例如实报告 496.4 m，不硬编码凑数；结论仍限定为“按质心口径，1 公里内有 10 个公园”。
- **路演稿**：正文 1,341 字，五段结构齐全（0:00–1:00 / 1:00–2:00 / 2:00–3:30 / 3:30–4:30 / 4:30–5:00），建议用手机秒表实测 4:40–5:10。
- **评分表**：示例自评 **31 / 35**，无零分项，结论“可进入路演”（≥24 分）；同时演示“数据与许可为 0 分则退回修改”。
- **敏感措辞扫描**：命中 **11** 处（含 1 条故意保留的“主导/独立完成/99%/落地/上线”反面样例）；改写规则见 `outputs/sensitive_scan.md`。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 全部核心数字、天府广场 1 km 命中明细、作品矩阵、路演稿摘要、评分表、扫描结果与外部说明 |
| `outputs/evidence_card.png` | 天府广场 1 km 证据卡（10 个公园质心、最近 496.4 m、文件/方法/边界/复现） |
| `outputs/portfolio_matrix.md` | 3 行作品矩阵（分析 / 工程·Web / 三维·行业）+ 三问自测 |
| `outputs/pitch_5min.md` | 5 分钟路演逐字稿（五段结构，1,341 字） |
| `outputs/rubric.md`、`outputs/rubric.png` | 七项 35 分评分表（示例自评 31/35，≥24 进路演，零分退回） |
| `outputs/sensitive_scan.csv`、`outputs/sensitive_scan.md` | 敏感措辞/百分比命中明细与改写规则 |
| `outputs/checklist.md` | 提交前自检清单（交付物、数字与措辞、隐私密钥、环境预演、提交方式） |
| `outputs/AI_AUDIT.md` | AI 审计模板（含本示例真实 AI 参与与验证记录） |
| `outputs/sample_portfolio.md` | 教学虚构样例作品集（3 个案例 + 反面措辞样例，仅用于演示扫描与改写，不对应真实学员） |
| `outputs/resume_template.md` | 一页简历模板（教学虚构，不对应真实个人；请替换为真实信息） |

## 数据、许可与边界

- 使用数据（全部来自课程 `数据/`，不新增数据）：
  - `数据/02_城市OSM/parks.geojson`、`hospitals.geojson`、`pois.geojson`、`roads_major.geojson`（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）；
  - `数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif`（USGS/NASA Landsat，公有领域；亮度温度 K，非 LST）；
  - `数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif`（Hengl 2025 / VNL V2 2023，CC BY 4.0；原生约 500 m，展示网格 1000×686）；
  - `数据/05_土地覆盖/worldcover_2021_chengdu.tif`（ESA WorldCover 2021 v200，CC BY 4.0）；
  - `数据/03_遥感影像/ndvi_2019_2023_stack.tif`（Copernicus Sentinel-2 L2A，免费开放，需署名；单景年度值）；
  - `数据/04_DEM与地形/dem_chengdu_30m.tif`、`slope_chengdu.tif`（Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0）；
  - `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`（USGS 公有领域；2024 年仅到抓取时点）；
  - `数据/07_测量控制点/control_points.gpkg`（NOAA/NGS，CC0 1.0；华盛顿特区，非成都、非 CGCS2000）；
  - `数据/10_三维/campus_buildings.geojson`（OSM ODbL 1.0；1,097 栋二维面，挤出为估算）；
  - `数据/06_点云与无人机/lidar_dem.tif`（USGS 3DEP，公有领域；美国马里兰小块，EPSG:3857）。
- 边界：作品集样例与简历均为**教学虚构**，不对应真实学员、真实产品或部门；不得把示例数字或样例经历写进自己的真实简历；Columbus 为局部平面坐标，本示例仅作统计引用、不作位置图；不得把“本地演示”写成“已上线/落地”，不得声称成果被采纳。
- 公开作品集、路演视频与截图须保留 OSM、Copernicus、ESA WorldCover、USGS/NASA、NOAA/NGS、Natural Earth、CesiumGS、Khronos 等署名；数据仅用于教学演示，不构成规划、测绘或投资依据。

## 外部环境与预演说明

- **步骤 6 WebGIS / API / Cesium 演示录屏（环境前提）**：本机未录制浏览器界面演示，也不声称已上线；该步骤已写入 `meta.json.unverified_external`。
- 预演/替代路径：
  1. 用本仓库的本地 WebGIS 示例（`示例/第一季/1-12/run.py`）或空间 API 示例（`示例/第二季/2-19/run.py`）作为 30 秒 Demo 的备用素材；
  2. 按文案要求，Demo 只演示一个动作（点击公园看属性 / 按面积筛选 / 查 1 公里内公园），画面保留数据署名；
  3. 如环境未就绪，使用提前录好的备用录屏/截图，并在路演中如实说明“这是预演环境”。
- 其余步骤（1–5、7）均在本机实跑并写入产物；外部依赖仅为步骤 6 的界面录屏。

## 作业与自检

- 本示例可直接作为结营提交的底稿：把 `outputs/portfolio_matrix.md`、`outputs/pitch_5min.md`、`outputs/rubric.md`、`outputs/resume_template.md`、`outputs/AI_AUDIT.md` 中的示例内容替换为自己的真实案例与经历，并逐项核对 `outputs/checklist.md`。
- 自检命令（仓库根目录）：

```powershell
python 示例/第二季/2-25/run.py
python 示例/verify_examples.py --ep 2-25
Select-String -Path .\\outputs\\*.md -Pattern '\\d+(\\.\\d+)?%|主导|独立完成|99%|落地|上线'
```

- 预期：脚本 14 条核心数字断言 + 证据链/路演/评分断言全部 PASS；校验输出 `[PASS] 2-25`；扫描命中逐条对照 `outputs/sensitive_scan.md` 处理。
- 验收要点：3–5 个案例覆盖分析 + 工程/Web；每个案例有可复现数字、限制与个人贡献；路演稿五段齐全并计时 4:40–5:10；无密钥、个人隐私、盘符绝对路径；许可与署名齐全；`AI_AUDIT.md` 真实完整。
