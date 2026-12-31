# 《跟着AI学GIS》两季 50 集示例与 Demo

> 本目录是《跟着AI学GIS》两季 50 集视频文案的配套示例集：每集一个独立目录，按该集文案的
> **演示步骤 / 本期数据与许可 / 作业与验收 / AI 翻车现场** 生成可运行、可复现的示例或 Demo，
> 统一使用课程 `数据/` 中的真实数据，运行产物写入各集 `outputs/`。

## 快速开始

```powershell
# 仓库根目录执行：运行某一集（以 1-01 为例）
python 示例/第一季/1-01/run.py

# 校验全部 50 集结构、元数据、产物与 README（不重新运行）
python 示例/verify_examples.py

# 重新运行全部 50 集（串行；可加 --jobs 4 并行，--season 第一季 限定一季）
python 示例/run_all.py
python 示例/run_all.py --jobs 4 --timeout 300 --report _tmp_plan/run_report.json

# 只校验/运行指定集
python 示例/verify_examples.py --ep 1-01,2-25 --run
python 示例/run_all.py --ep 1-01,2-25

# 重新生成本索引
python 示例/build_index.py
```

- 环境：Windows + PowerShell、Python 3.12（OSGeo4W，含 GDAL 3.13+ / geopandas / shapely / pyproj /
  scikit-learn / statsmodels / matplotlib / duckdb spatial 等）、PDAL 2.10+、Node.js 22+、Microsoft Edge（可选截图）。
  依赖清单见 [requirements.txt](requirements.txt)，编写契约见 [_shared/AUTHORING_SPEC.md](_shared/AUTHORING_SPEC.md)。
- 每集目录结构：`README.md`（步骤对照、实测结果、许可与边界）、`run.py`（一键复现入口）、
  `meta.json`（结构化元数据）、`outputs/`（真实运行产物）；按需附带 `site/`、`app/`、`pipeline/`、
  `sql/`、`config/`、`tests/` 等。
- 外部服务类集（PostGIS、GeoServer、ODM、Docker、Cesium 等）若本机不可用，均提供**可运行的本地等价实现**
  与目标工具配置/脚本，并在各集 README 与 `meta.json.unverified_external` 中如实标注“环境前提，未在本机实跑”。
- 所有示例仅用于教学演示，不构成测绘、规划、灾害、投资或法律依据；数据许可与署名要求见各集 README 与
  [数据 README](../数据/README.md)。

## 目录结构

```text
示例/
├─ README.md                  # 本索引
├─ requirements.txt           # Python 依赖清单
├─ _shared/                   # 公共工具 demo_utils.py、编写规范、集数清单
├─ verify_examples.py         # 结构/元数据/产物校验
├─ run_all.py                 # 批量运行入口
├─ build_index.py             # 生成本索引
├─ 第一季/1-01 ... 1-25/      # 第一季 25 集示例
└─ 第二季/2-01 ... 2-25/      # 第二季 25 集示例
```

## 50 集示例总览

### 第一季（25/25 集已生成）

| 集数 | 主题 | 示例内容 | 入口与主要产物 | 实测状态 |
|---|---|---|---|---|
| [1-01](<第一季/1-01/README.md>) | [GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线](<../视频文案/第一季/1-01_GIS到底学什么.md>) | 用 ogrinfo/Python 核对 Natural Earth 四图层与成都 OSM 六图层，讲清 352 个公园面 ≠ 全市公园总数，并产出 8 周学习地图、8 题自测与作业截图卡。 | `python 示例/第一季/1-01/run.py`<br>`summary.json`, `overview_map.png`, `parks_count.png`, `learning_map.png` 等 7 项 | ✅ 已实测；外部预演 1 项 |
| [1-02](<第一季/1-02/README.md>) | [为什么你的地图会歪？10 分钟讲透坐标系和投影](<../视频文案/第一季/1-02_坐标系与投影.md>) | 对四份课程数据做 CRS 体检（识破 Columbus 局部坐标陷阱），用 pyproj 复现 681 个 NGS 控制点 easting/northing（亚毫米级），演示成都中心点在 EPSG:32648/3857/26918 的转换与 0.01° 实测（东西 0.958 km、南北 1.109 km），并生成图件与作业体检表。 | `python 示例/第一季/1-02/run.py`<br>`summary.json`, `crs_audit.csv`, `coordinate_checklist.md`, `ngs_attributes.json` 等 8 项 | ✅ 已实测；外部预演 1 项 |
| [1-03](<第一季/1-03/README.md>) | [Shapefile 又坏了？矢量数据质检 5 步法](<../视频文案/第一季/1-03_矢量数据质检.md>) | 对 22 条公园脏数据完成质检 5 步法：定位 P01–P05/P22 共 6 个问题并与 answer_key 对齐，用 make_valid 修复重算（P01 150.3→305.6 ha、P02 112.6→179.8 ha、P03 38.5→38.4 ha），旗标 P01/P02 面积复核，另存 21 条修复副本并复验无效 0 / 缺名 0 / 重复 0。 | `python 示例/第一季/1-03/run.py`<br>`summary.json`, `qc_structure.json`, `qc_geometry_report.csv`, `qc_issues.csv` 等 11 项 | ✅ 已实测；外部预演 1 项 |
| [1-04](<第一季/1-04/README.md>) | [遥感影像一打开全是黑？栅格与 NDVI 入门](<../视频文案/第一季/1-04_栅格与NDVI.md>) | 读取 Sentinel-2 六波段堆栈/SCL/年度 NDVI 元数据，生成真彩色预览并用 gdal_calc 计算 1640×1290 Float32 NDVI（均值 0.4186），完成 SCL 去云对比（143,852 云像元；去云均值 0.4337）与 EPSG:3857 重投影验证（像元 10 m→约 11.62 m）。 | `python 示例/第一季/1-04/run.py`<br>`summary.json`, `raster_metadata.json`, `ndvi_20230903.tif`, `scl_stats.json` 等 8 项 | ✅ 已实测 |
| [1-05](<第一季/1-05/README.md>) | [地图不是越花越好：专题制图与误导地图](<../视频文案/第一季/1-05_专题制图与误导地图.md>) | 以成都 OSM 135 个命名公园为例（总 352 面，另 217 个无名称），在 EPSG:32648 重算面积并核对等间隔 132/1/1/1、分位数 34/33/34/34、自定义 41/45/36/11/2 三种分级，输出三张完整要素专题图、分级对比图、面积分布图与五条自我批评。 | `python 示例/第一季/1-05/run.py`<br>`summary.json`, `parks_naming_audit.json`, `parks_named_area.csv`, `classification_counts.csv` 等 10 项 | ✅ 已实测；外部预演 2 项 |
| [1-06](<第一季/1-06/README.md>) | [PostGIS 第一次跑通：10 条 SQL 解决空间问题](<../视频文案/第一季/1-06_PostGIS与空间SQL.md>) | 用 geopandas/Shapely 独立复算 10 条空间 SQL 的期望结果，产出 2 张地图、结果表与 summary，并提供 PostGIS 预演用 SQL/docker-compose/EXPLAIN 脚本。 | `python 示例/第一季/1-06/run.py`<br>`summary.json`, `sql_results.csv`, `eq_year_counts.csv`, `hospital_top_parks_1km.csv` 等 7 项 | ✅ 已实测；外部预演 3 项 |
| [1-07](<第一季/1-07/README.md>) | [缓冲区不是随便画：矢量空间分析](<../视频文案/第一季/1-07_缓冲与矢量空间分析.md>) | 用成都 OSM 公园/医院/POI/高校/道路数据演示 4326 buffer(1000) 陷阱与 0.01° 实测（东西 0.958 km、南北 1.109 km），在 EPSG:32648 完成 352 个公园 1 km 缓冲并集（246.51 km²，求和 1385.07 km²）、覆盖统计（医院 107/129、POI 6921/6942、高校 28/37）与医院到最近公园距离中位 397.5 m，并输出地图与 500/1000 m 对比。 | `python 示例/第一季/1-07/run.py`<br>`summary.json`, `reach_metrics.json`, `accessibility_table.csv`, `comparison_500_vs_1000.csv` 等 10 项 | ✅ 已实测；外部预演 2 项 |
| [1-08](<第一季/1-08/README.md>) | [DEM 能做什么？从坡度到流域：把每一格高程算成地形结论](<../视频文案/第一季/1-08_DEM从坡度到流域.md>) | 读取都江堰与成都两份 DEM、坡度、山影与 90 个样点，用 gdaldem 逐像元复现坡度（最大差 0）与山影（有效区最大差 0），用 Priority-Flood 填洼（24,300 像元、最大填深 58.17 m）和 D8 汇流（最大 1,550,633 像元≈155.06 km²，出口 (0,1335) 高程 840.3 m，流域占 68.4%）完成本机参考实现，并输出 3 张地形/水文图。 | `python 示例/第一季/1-08/run.py`<br>`summary.json`, `dem_metadata.json`, `dem_stats.csv`, `sample_points_check.json` 等 12 项 | ✅ 已实测；外部预演 1 项 |
| [1-09](<第一季/1-09/README.md>) | [数据会骗人：空间统计与不确定性：同一份数据，为什么结论会变](<../视频文案/第一季/1-09_数据会骗人.md>) | 用 Columbus 49 街区与 90 个 DEM 样点，从零实现描述统计、相关、Moran's I 与 999 次置换、MAUP 和取像元规则对照，自动生成审计报告与 5 张图。 | `python 示例/第一季/1-09/run.py`<br>`summary.json`, `audit_report.md`, `descriptive_stats.csv`, `correlation_pearson.csv` 等 14 项 | ✅ 已实测 |
| [1-10](<第一季/1-10/README.md>) | [AI 直接改地图？GeoLibre 实时工作台：让每一次修改都可预览、可回滚、可审计](<../视频文案/第一季/1-10_AI直接改地图.md>) | 本地复算公园面积过滤（352→2）与宽窄巷子 500 m POI（131/44），输出改图前后/复核/高亮图与改图审计单，并提供 GeoLibre ops 草案与未连接记录。 | `python 示例/第一季/1-10/run.py`<br>`summary.json`, `audit_sheet.md`, `parks_before_after.png`, `parks_local_verify.png` 等 8 项 | ✅ 已实测；外部预演 2 项 |
| [1-11](<第一季/1-11/README.md>) | [从图层到服务：GeoServer 发布 WMS/WFS，让一个 URL 替你出图给数](<../视频文案/第一季/1-11_从图层到服务.md>) | 实测导出 parks/roads_major/roads 的 Shapefile 与 ZIP、校验 SLD 并出本地等效预览；提供 GeoServer docker-compose、REST 发布与 WMS/WFS 请求脚本作为预演材料。 | `python 示例/第一季/1-11/run.py`<br>`summary.json`, `export_manifest.json`, `sld_validation.json`, `sld_style_preview.png` 等 6 项 | ✅ 已实测；外部预演 3 项 |
| [1-12](<第一季/1-12/README.md>) | [不会前端也能做 WebGIS？用 100 行 HTML 做出能点、能开关的最小地图](<../视频文案/第一季/1-12_不会前端也能做WebGIS.md>) | 本地部署 Leaflet 1.9.4 与三个课程 GeoJSON 的最小 WebGIS，自检 HTTP 响应并用 Edge 无头真实渲染截图、验证图层开关与弹窗。 | `python 示例/第一季/1-12/run.py`<br>`summary.json`, `webgis_screenshot.png`, `webgis_screenshot_offline.png`, `local_server_log.txt` | ✅ 已实测；外部预演 1 项 |
| [1-13](<第一季/1-13/README.md>) | [GIS 数据一多就乱？先搭一个能交付的数据工程](<../视频文案/第一季/1-13_数据工程.md>) | 只读审计课程 数据/ 的目录、MANIFEST（123 条记录/21 个数据集/全量 SHA-256）、CRS 与字段抽检、GeoParquet 导出与 DuckDB 校验，并审计 7 条 AI 数据字典说法。 | `python 示例/第一季/1-13/run.py`<br>`summary.json`, `audit_report.md`, `data_package_dictionary.md`, `directory_inventory.csv` 等 12 项 | ✅ 已实测 |
| [1-14](<第一季/1-14/README.md>) | [DuckDB Spatial：不装 PostGIS 也能做空间 SQL](<../视频文案/第一季/1-14_DuckDB_Spatial.md>) | 用 DuckDB spatial 扩展复现 5 条空间 SQL（公园统计、Top3、UTM 距离/DWithin、地震与四川筛选）、GPKG/GeoParquet 导出边界，并给出 PostGIS 预演配置；产出 2 张图、结果报告与导出数据。 | `python 示例/第一季/1-14/run.py`<br>`summary.json`, `results.md`, `parks_analysis.png`, `earthquakes_analysis.png` 等 6 项 | ✅ 已实测；外部预演 1 项 |
| [1-15](<第一季/1-15/README.md>) | [COG + STAC：遥感影像的云原生打开方式](<../视频文案/第一季/1-15_COG与STAC.md>) | 验证课程堆栈 COG、由 B08 生成并校验 COG、只读窗口与本地 HTTP Range 等价读取、真实 STAC 检索、最小 STAC Item 与 Landsat Item 核对；rio-cogeo/TiTiler/Docker 预检并保留预演配置。 | `python 示例/第一季/1-15/run.py`<br>`summary.json`, `results.md`, `b08_cog.tif`, `es_search.json` 等 10 项 | ✅ 已实测；外部预演 3 项 |
| [1-16](<第一季/1-16/README.md>) | [GIS 里的坐标从哪来？测量学与 GNSS 入门](<../视频文案/第一季/1-16_测量学与GNSS.md>) | 用 NOAA/NGS 华盛顿 681 个控制点复现基准/高程/等级统计、EPSG:4326↔26918 毫米级正反算、错用 CRS 落点与高程基准关系，并以教学模拟 RTK 点走通 CSV→GPKG→落图与 AI 审计。 | `python 示例/第一季/1-16/run.py`<br>`summary.json`, `results.md`, `control_points_stats.json`, `ai_audit.md` 等 10 项 | ✅ 已实测；外部预演 1 项 |
| [1-17](<第一季/1-17/README.md>) | [一张照片怎么变成地图？摄影测量基础](<../视频文案/第一季/1-17_一张照片怎么变成地图：摄影测量基础.md>) | 用 Brighton Beach 18 张教学子集复现清单/哈希/EXIF、相邻间距与带假设的重叠估算，生成接触表、几何图与摄影测量示意图，并核对 LiDAR 对照与 ODM 预演边界。 | `python 示例/第一季/1-17/run.py`<br>`summary.json`, `results.md`, `inventory_qc.json`, `spacing.csv` 等 9 项 | ✅ 已实测；外部预演 2 项 |
| [1-18](<第一季/1-18/README.md>) | [无人机航测：从照片到正射与点云](<../视频文案/第一季/1-18_无人机航测：从照片到正射与点云.md>) | 对 Brighton Beach 18 张子集做清单质检、哈希校验与飞行几何波动检查，生成航测任务书与 ODM 预演配置（未执行），并用成都 DEM 与 USGS LiDAR 做不依赖 ODM 的替代验证。 | `python 示例/第一季/1-18/run.py`<br>`summary.json`, `qc_report.md`, `qc_report.json`, `odm_plan.md` 等 8 项 | ✅ 已实测；外部预演 3 项 |
| [1-19](<第一季/1-19/README.md>) | [LiDAR 点云：从点云到 DEM](<../视频文案/第一季/1-19_LiDAR点云：从点云到DEM.md>) | 复现 USGS 3DEP 马里兰 LiDAR 两版点云头信息、精简 CSV 分类直方图、两版 DEM 有效像元对比、EPSG:3857→32618 重投影验证，并在本机 PDAL 2.10 实跑 SMRF 重建对照 DEM。 | `python 示例/第一季/1-19/run.py`<br>`summary.json`, `results.md`, `lidar_header_summary.json`, `classification_stats.csv` 等 13 项 | ✅ 已实测；外部预演 1 项 |
| [1-20](<第一季/1-20/README.md>) | [遥感物理：波段、分辨率与辐射定标](<../视频文案/第一季/1-20_遥感物理：波段、分辨率与辐射定标.md>) | 读取 Sentinel-2 L2A 单波段与 6 波段堆栈，核对原生分辨率、DN 值域、DN×0.0001 反射率与 TCI 区别，校验 Landsat ST_B10 的 DN→K 定标，并生成真/假彩色 GeoTIFF 与对比图。 | `python 示例/第一季/1-20/run.py`<br>`summary.json`, `band_table.csv`, `band_table.md`, `raster_metadata.csv` 等 10 项 | ✅ 已实测；外部预演 2 项 |
| [1-21](<第一季/1-21/README.md>) | [遥感预处理：辐射、大气与几何校正](<../视频文案/第一季/1-21_遥感预处理：辐射、大气与几何校正.md>) | 基于 Sentinel-2 L2A 堆栈与 SCL，复现 DN→反射率、NDVI、云/云影掩膜前后对比（0.4186→0.4337）、SCL 占比、DEM 30m 重采样与 AOI 网格对齐，并输出去云 NDVI 栅格与报告。 | `python 示例/第一季/1-21/run.py`<br>`summary.json`, `ndvi_clear.tif`, `scl_stats.csv`, `preprocess_stats.json` 等 10 项 | ✅ 已实测；外部预演 3 项 |
| [1-22](<第一季/1-22/README.md>) | [NDVI、NDWI、NDBI：遥感指数为什么算错](<../视频文案/第一季/1-22_NDVI_NDWI_NDBI：遥感指数为什么算错.md>) | 对 Sentinel-2 L2A 一景做 B11 最近邻重采样与 NDVI/NDWI/NDBI 计算，复现 clear 口径均值（0.4337/-0.4028/-0.0872）、五组排错实验，以及 SCL 与 WorldCover 交叉检查。 | `python 示例/第一季/1-22/run.py`<br>`summary.json`, `b11_10m.tif`, `index_stats.csv`, `error_experiments.csv` 等 9 项 | ✅ 已实测；外部预演 2 项 |
| [1-23](<第一季/1-23/README.md>) | [遥感分类：99% 精度是真的吗](<../视频文案/第一季/1-23_遥感分类：99%精度是真的吗.md>) | 以 Sentinel-2 6 波段+NDVI/NDBI 8 维特征和 WorldCover 2021 参考标签，复现随机森林平衡抽样、随机/空间块 5 折 CV、留出法、不平衡抽样与多数类基线、特征重要性与全图一致率。 | `python 示例/第一季/1-23/run.py`<br>`summary.json`, `accuracy_metrics.json`, `cv_folds.csv`, `confusion_matrix.csv` 等 11 项 | ✅ 已实测；外部预演 2 项 |
| [1-24](<第一季/1-24/README.md>) | [变化检测与时序遥感](<../视频文案/第一季/1-24_变化检测与时序遥感.md>) | 读取 2019–2023 年 NDVI 五波段堆栈与中值、WorldCover，复现逐年统计、两两差值、OLS 趋势、中值对照与分层统计，输出 2.1 MB 图表与报告，并强调单景年度值不是严格变化检测；并逐个核对 2019–2023 五个单年 NDVI 文件网格一致、2023 单年与堆栈 Band5 逐像元一致。 | `python 示例/第一季/1-24/run.py`<br>`summary.json`, `yearly_stats.csv`, `pairwise_change.csv`, `adjacent_corr.csv` 等 10 项 | ✅ 已实测；外部预演 2 项 |
| [1-25](<第一季/1-25/README.md>) | [多源遥感与年度项目评审（第一季收官）](<../视频文案/第一季/1-25_多源遥感与年度项目评审.md>) | 核对 VIIRS 夜光、Landsat ST_B10/DN/QA 元数据，将三源重采样到 15 km 公共网格，复现 DN→K 校验、夜光-亮温相关 r=0.241 与 NDVI-亮温 r=-0.385，并实跑 PDAL/GeoJSON 三维数据核对，产出年度评审表与许可清单。 | `python 示例/第一季/1-25/run.py`<br>`summary.json`, `file_metadata.csv`, `multi_source_stats.json`, `quartile_bins.csv` 等 15 项 | ✅ 已实测；外部预演 1 项 |

### 第二季（25/25 集已生成）

| 集数 | 主题 | 示例内容 | 入口与主要产物 | 实测状态 |
|---|---|---|---|---|
| [2-01](<第二季/2-01/README.md>) | [把批处理做成流水线：GDAL + Python + 测试，让“重跑”不心虚](<../视频文案/第二季/2-01_把批处理做成流水线.md>) | 用 GDAL + Python 搭建带配置校验、独立 verify、manifest 幂等、自愈和 unittest 的可重跑遥感预处理流水线：S2 裁剪 800×600、DEM 重投影到 EPSG:4326，并实跑首跑/重跑 SKIP/删文件自愈/坏配置非 0 退出全流程。 | `python 示例/第二季/2-01/run.py`<br>`summary.json`, `input_checks.json`, `scl_stats.csv`, `s2_clip.tif` 等 14 项 | ✅ 已实测 |
| [2-02](<第二季/2-02/README.md>) | [网络分析：从缓冲区到真实路网，1 公里到底能走到哪](<../视频文案/第二季/2-02_网络分析从缓冲区到真实路网.md>) | 用成都 OSM 数据在 EPSG:32648 下按 8 m 格点建无向路网（30,274 节点/35,226 边/53 分量），计算 129 家医院与 135 个命名公园的吸附距离，对比 1 km 直线缓冲（101/135）与 Dijkstra 路网服务区（节点口径 70/135、门到门口径 36/135），并给出 1.2 km 步行版本、青羊区单院样例、地图与测试。 | `python 示例/第二季/2-02/run.py`<br>`summary.json`, `layer_audit.json`, `layer_counts.csv`, `graph_stats.json` 等 14 项 | ✅ 已实测；外部预演 1 项 |
| [2-03](<第二季/2-03/README.md>) | [栅格建模：适宜性评价与多准则决策，权重一变结论还稳吗](<../视频文案/第二季/2-03_栅格建模适宜性评价.md>) | 在成都 1640×1290、10 m、EPSG:32648 模板上，用坡度、WorldCover 2021、OSM 道路/水体 EDT 距离四层打分并加权叠置，输出基准与 5 级 GeoTIFF；对比基准/地形优先/可达优先三套权重的前 10% Jaccard（0.657/0.632/0.462）与 Spearman（0.867/0.867/0.652），拆解高适宜区地类构成并给出三张图与 pytest。 | `python 示例/第二季/2-03/run.py`<br>`summary.json`, `input_stats.json`, `worldcover_stats.csv`, `slope_distribution.csv` 等 17 项 | ✅ 已实测 |
| [2-04](<第二季/2-04/README.md>) | [分析报告与不确定性：从结果到结论](<../视频文案/第二季/2-04_分析报告与不确定性.md>) | 以 Columbus 49 街区（1980）为例复现 OLS（R²=0.552）、随机 5 折 CV（RMSE 12.79/R² 0.403，200 种子 0.21–0.53）、空间块 3×3 CV（RMSE 12.60，R² 0.421/0.117）、探索性 LISA 与 NDVI 时序不确定性，生成可审计的一页纸报告、自检脚本与 4 张图，并解释 LISA 实现差异。 | `python 示例/第二季/2-04/run.py`<br>`summary.json`, `ols_results.json`, `descriptive_stats.csv`, `cv_results.json` 等 16 项 | ✅ 已实测；外部预演 2 项 |
| [2-05](<第二季/2-05/README.md>) | [PostGIS 性能调优：索引、执行计划、慢查询](<../视频文案/第二季/2-05_PostGIS性能调优.md>) | 在无 Docker/PostGIS 的本机，用 Python cKDTree 与 DuckDB Spatial 2.0.1 做三条查询的前后等价实测（300 km 范围、M≥6 KNN、129 医院 1 km 空间连接）与数据核对（66,453 条地震等），并交付目标 PostGIS 的 compose/SQL/预演脚本与待回填计划表；PostGIS 实跑标注环境前提、未在本机执行，不伪造耗时。 | `python 示例/第二季/2-05/run.py`<br>`summary.json`, `data_facts.json`, `year_counts.csv`, `nearby_300km.csv` 等 17 项 | ✅ 已实测；外部预演 3 项 |
| [2-06](<第二季/2-06/README.md>) | [Moran's I：空间自相关到底在说什么](<../视频文案/第二季/2-06_Morans_I空间自相关.md>) | 从零构造 Columbus 49 街区 queen/rook 邻接矩阵，手算全局 Moran's I 与 999 次置换检验，输出 Moran 散点、置换零分布、空间打乱反例与核查报告。 | `python 示例/第二季/2-06/run.py`<br>`summary.json`, `report.md`, `morans_i_queen_rook.csv`, `permutation_tests.csv` 等 17 项 | ✅ 已实测；外部预演 3 项 |
| [2-07](<第二季/2-07/README.md>) | [LISA 与热点：哪里真的“高-高”？](<../视频文案/第二季/2-07_LISA与热点.md>) | 自写 queen/rook 邻接、全局与局部 Moran's I（999 次置换）、Bonferroni/BH-FDR 校正、Gi* 对照与 Welch 分组检验，输出 LISA 地图、散点图、校正图与 49 街区 p 值表；结论限定为探索性热点，不作真实位置图与因果推断。 | `python 示例/第二季/2-07/run.py`<br>`summary.json`, `lisa_results.csv`, `lisa_map.png`, `lisa_scatter.png` 等 11 项 | ✅ 已实测；外部预演 2 项 |
| [2-08](<第二季/2-08/README.md>) | [地统计：变异函数与克里金——90 个平缓样点能告诉我们什么](<../视频文案/第二季/2-08_地统计变异函数与克里金.md>) | 用 90 个同源 DEM 样点实算经验半变异函数、指数模型拟合、普通克里金 LOOCV、IDW/均值/趋势面对比，输出 100 m 降采样克里金预测面与方差、去趋势与 15 km 范围敏感性及对比图表。 | `python 示例/第二季/2-08/run.py`<br>`summary.json`, `empirical_variogram.csv`, `loocv_comparison.csv`, `kriging_pred.tif` 等 9 项 | ✅ 已实测；外部预演 1 项 |
| [2-09](<第二季/2-09/README.md>) | [多准则决策：AHP 与适宜性评价——权重一变，结论变不变](<../视频文案/第二季/2-09_多准则决策与AHP适宜性评价.md>) | 复现 AHP 4×4 判断矩阵（权重 0.4768/0.1740/0.0795/0.2696，λmax=4.0593，CR=0.0220），栅格化 OSM 道路/水体并与 DEM/坡度/WorldCover 统一网格，输出适宜性 GeoTIFF、情景与 OAT 扰动重叠率/Jaccard、1000 次 Monte Carlo 核心稳定区与一票否决对比。 | `python 示例/第二季/2-09/run.py`<br>`summary.json`, `ahp_weights.csv`, `ahp_matrix.csv`, `suitability_ahp.tif` 等 11 项 | ✅ 已实测；外部预演 1 项 |
| [2-10](<第二季/2-10/README.md>) | [空间建模：CA/Markov 推演与医院选址](<../视频文案/第二季/2-10_空间建模CA-Markov与网络选址.md>) | 基于 2019–2023 五年 NDVI 堆栈与 OSM 医院/公园/道路数据，计算五年全有效掩膜、首尾与逐年 Markov 转移矩阵、逐像元趋势、固定种子 CA 5 步情景与不稳定度，并完成 1/2/3 km 医院直线覆盖基线与 3 个贪心候选点增益比较。 | `python 示例/第二季/2-10/run.py`<br>`summary.json`, `ndvi_yearly_summary.csv`, `state_shares.csv`, `markov_transition.csv` 等 12 项 | ✅ 已实测；外部预演 1 项 |
| [2-11](<第二季/2-11/README.md>) | [机器学习与空间交叉验证：99% 的精度，可能只是“自己考自己”](<../视频文案/第二季/2-11_机器学习与空间交叉验证.md>) | 用 Sentinel-2 6 波段与 WorldCover 2021 构造 9 维特征、固定种子抽 30,000 样本，比较 kNN 与随机森林在随机 5 折与 1 km 空间块 5 折下的 OA/宏召回/宏 F1/宏 IoU 与混淆矩阵，并做块尺度、200 m 缓冲带与新增特征敏感性实验。 | `python 示例/第二季/2-11/run.py`<br>`summary.json`, `metrics.csv`, `per_class_metrics.csv`, `confusion_matrix_rf_spatial.csv` 等 12 项 | ✅ 已实测 |
| [2-12](<第二季/2-12/README.md>) | [空间回归与 GWR：相关不是因果](<../视频文案/第二季/2-12_空间回归与GWR相关不是因果.md>) | 对 Columbus 49 街区自写 OLS（含 HC1 稳健标准误）、Moran's I 999 次置换（含残差与 k=6/8/12 敏感性）与自适应 bisquare GWR（k=8/12/20/30），输出 OLS 系数表、Moran 结果、GWR 四档指标、局部系数分面图与显著性翻转实例。 | `python 示例/第二季/2-12/run.py`<br>`summary.json`, `ols_coefficients.csv`, `moran_results.csv`, `gwr_summary.csv` 等 7 项 | ✅ 已实测；外部预演 2 项 |
| [2-13](<第二季/2-13/README.md>) | [时空分析：时序、时空立方体与新兴热点：五年 NDVI 里，哪些在变绿，哪些在退坡](<../视频文案/第二季/2-13_时空分析时序时空立方体与新兴热点.md>) | 读取 2019–2023 五年 NDVI 堆栈，复现五年全有效掩膜（89.13%）、逐年均值与 95%CI、逐像元趋势、8 类简化新兴热点与 0.45/0.55 阈值敏感性，并输出 GeoTIFF、地图/切片核查图与实测报告。 | `python 示例/第二季/2-13/run.py`<br>`summary.json`, `ndvi_year_stats.csv`, `pattern_summary.csv`, `threshold_sensitivity.csv` 等 11 项 | ✅ 已实测 |
| [2-14](<第二季/2-14/README.md>) | [不确定性：MAUP、Monte Carlo 与误差传播：同一份数据，结论能有多稳](<../视频文案/第二季/2-14_不确定性MAUP-MonteCarlo与误差传播.md>) | 在 Columbus 49 街区、DEM 90 样点、五年 NDVI 与 AHP 评分栅格上复现 MAUP 尺度/随机分区实验、bootstrap 95%CI、1000 次权重扰动核心稳定区与 NDVI 均值区间，输出可复现图表与报告。 | `python 示例/第二季/2-14/run.py`<br>`summary.json`, `uncertainty_report.md`, `ai_audit.md`, `maup_results.csv` 等 13 项 | ✅ 已实测 |
| [2-15](<第二季/2-15/README.md>) | [分析建模报告评审：用六维度与三把尺子，把“我做完了”变成“别人能验收”](<../视频文案/第二季/2-15_分析建模报告评审.md>) | 基于 MANIFEST 与真实课程数据复算 AHP、OLS/HC1、Moran 置换、GWR 四档带宽、Markov 与医院覆盖等关键数字，生成六维度评审表、关键数字对账、交付清单与终稿评审报告。 | `python 示例/第二季/2-15/run.py`<br>`summary.json`, `final_analysis_report.md`, `review_sheet.csv`, `key_numbers_recomputed.csv` 等 18 项 | ✅ 已实测；外部预演 2 项 |
| [2-16](<第二季/2-16/README.md>) | [GeoServer 进阶与矢量瓦片：权限、SLD、缓存、MVT](<../视频文案/第二季/2-16_GeoServer进阶与矢量瓦片权限SLD缓存MVT.md>) | 本机实测 66,453 条地震与 7,685 条成都道路核对、roads MVT 导出（83 个文件）与回读、roads.zip；并提供 GeoServer 3.0.2 的 compose、SLD、REST 请求体、发布/权限脚本与安全检查清单（服务端为环境前提，未在本机实跑）。 | `python 示例/第二季/2-16/run.py`<br>`summary.json`, `data_check.json`, `mvt_test_log.txt`, `data_overview.png` 等 10 项 | ✅ 已实测；外部预演 4 项 |
| [2-17](<第二季/2-17/README.md>) | [部署 WebGIS 与运维：Docker Compose、Nginx、HTTPS、监控](<../视频文案/第二季/2-17_部署WebGIS与运维.md>) | 构建纯离线静态站点并本机实测 HTTP 200/195,326 字节、/healthz、缺失 404、备份—删除—恢复哈希一致与 Edge 截图；提供 compose、nginx、Caddy 与运维 runbook，Docker/Nginx/HTTPS 为环境前提未实跑。 | `python 示例/第二季/2-17/run.py`<br>`summary.json`, `http_probe.json`, `backup_restore_drill.json`, `config_review.json` 等 19 项 | ✅ 已实测；外部预演 3 项 |
| [2-18](<第二季/2-18/README.md>) | [开发最小栈与空间算法：Python/JS/Git、索引、拓扑、最短路](<../视频文案/第二季/2-18_开发最小栈与空间算法.md>) | 用纯 Python 实现网格索引、packed R-tree、并查集与 Dijkstra，并在 66,453 个地震点、7,685 条成都道路、352 个公园上完成索引对拍、连通性统计、最短路对比、MBR 假阳性复核与 14 项 unittest。 | `python 示例/第二季/2-18/run.py`<br>`summary.json`, `benchmark_results.csv`, `dijkstra_pairs.csv`, `mbr_false_positive.csv` 等 11 项 | ✅ 已实测；外部预演 1 项 |
| [2-19](<第二季/2-19/README.md>) | [API、测试与 Docker：把空间算法包成别人敢调用的接口](<../视频文案/第二季/2-19_API测试与Docker.md>) | 用 FastAPI 将成都 OSM 公园/医院与 USGS 地震目录包成四个只读端点，实测 352/129/5432/14/496.4 m 与 422 契约，6 个 pytest 用例通过并注入 3 个 bug 验证测试变红；附带 Docker 与 uvicorn 预演草案。 | `python 示例/第二季/2-19/run.py`<br>`summary.json`, `pytest_output.txt`, `bug_injection.json`, `endpoints_demo.json` 等 9 项 | ✅ 已实测；外部预演 2 项 |
| [2-20](<第二季/2-20/README.md>) | [MapLibre 与矢量瓦片样式：把地图做快，让样式会说话](<../视频文案/第二季/2-20_MapLibre与矢量瓦片样式.md>) | 用 GDAL 将成都公园切成 z10–14 MVT（实测 92 个 pbf、124,945 字节）并把 6,942 个 POI 打成 MBTiles（99 瓦片、986,062 字节）；用本地化 MapLibre 5.9.0 页面做三档面积数据驱动样式，Edge headless 实截 GeoJSON 模式渲染结果。 | `python 示例/第二季/2-20/run.py`<br>`summary.json`, `mvt_stats.json`, `mbtiles_stats.json`, `perf_comparison.png` 等 6 项 | ✅ 已实测；外部预演 3 项 |
| [2-21](<第二季/2-21/README.md>) | [前端交互与性能：弹窗、过滤、画框、懒加载，让地图能查又不卡](<../视频文案/第二季/2-21_前端交互与性能.md>) | 用真实成都数据复算交互账本（341/414 个 1 km 内 POI、类型 996/385/219/14、过滤 26/135），Node 9 项逻辑测试全过，并在本地 MapLibre 交互页用 Edge headless 实截默认与主城 0 条空态；含弹窗转义、筛选、画框与防抖+AbortController 懒加载实现。 | `python 示例/第二季/2-21/run.py`<br>`summary.json`, `stats.json`, `node_test_output.txt`, `data_ledger.png` 等 8 项 | ✅ 已实测；外部预演 2 项 |
| [2-22](<第二季/2-22/README.md>) | [FastAPI/Node + PostGIS：空间 API 与安全](<../视频文案/第二季/2-22_API与PostGIS安全.md>) | 本机以 sqlite 内存库复现 SQL 注入对照（' OR '1'='1、DROP TABLE、UNION、通配符、超长串）、FastAPI Bearer 鉴权/CORS/参数校验 18 个 TestClient 用例与真实 OSM/USGS 空间查询，并产出 PostGIS SQL、Docker 绑定 127.0.0.1、Node/Express 限流示例与安全扫描；PostGIS 服务端与 Node 运行时未实跑。 | `python 示例/第二季/2-22/run.py`<br>`summary.json`, `injection_tests.csv`, `api_test_results.csv`, `openapi.json` 等 17 项 | ✅ 已实测；外部预演 2 项 |
| [2-23](<第二季/2-23/README.md>) | [Cesium/3D Tiles/点云/BIM+GIS：浏览器里的三维 GIS](<../视频文案/第二季/2-23_Cesium三维与点云BIM.md>) | 实测解析 tileset.json 三级 geometricError 与三个 b3dm 头、核对校园 1,097 栋建筑字段、对比两个 LiDAR DEM、用 PDAL 2.10 统计 782,682 点云分类，产出许可矩阵、三种三维边界说明、预渲染图与 Cesium 页面（CDN + 离线降级）；Cesium 浏览器自动化与点云转 3D Tiles 未实跑。 | `python 示例/第二季/2-23/run.py`<br>`summary.json`, `tileset_b3dm_check.csv`, `campus_buildings_summary.json`, `lidar_dem_stats.csv` 等 10 项 | ✅ 已实测；外部预演 2 项 |
| [2-24](<第二季/2-24/README.md>) | [行业应用与移动 GIS：国土/规划/交通/环境/农业/灾害/文旅](<../视频文案/第二季/2-24_行业应用与移动GIS.md>) | 用课程真实数据完成 7 个行业小案例（国土/规划、交通、环境、农业、灾害、文旅、移动 GIS），产出 8 张图、报告、AI 审计、指标表与移动 GIS GeoPackage。 | `python 示例/第二季/2-24/run.py`<br>`summary.json`, `report.md`, `ai_audit.md`, `ai_audit.csv` 等 18 项 | ✅ 已实测 |
| [2-25](<第二季/2-25/README.md>) | [结营作品集与路演（第二季结营）](<../视频文案/第二季/2-25_结营作品集与路演.md>) | 逐项复核 2-25 核心数字（352/129/ST_B10/VIIRS/地震/WorldCover/NDVI 等），生成作品矩阵、证据卡、5 分钟路演稿、七项评分表、敏感措辞扫描与提交前自检包。 | `python 示例/第二季/2-25/run.py`<br>`summary.json`, `evidence_card.png`, `portfolio_matrix.md`, `pitch_5min.md` 等 12 项 | ✅ 已实测；外部预演 1 项 |

## 数据、许可与边界

- 所有示例只读取课程 `数据/`，不修改原始数据；数据来源、许可与逐文件哈希以
  [数据/README.md](../数据/README.md)、[数据/MANIFEST.csv](../数据/MANIFEST.csv) 与各目录 README 为准。
- 主要署名：© OpenStreetMap contributors（ODbL 1.0）；Copernicus Sentinel-2 L2A（免费开放，需署名）；
  ESA WorldCover 2021（CC BY 4.0）；Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；Natural Earth（公有领域）；
  USGS/NASA Landsat、USGS 地震目录与 LiDAR（公有领域）；NOAA/NGS（CC0 1.0）；GeoDa Columbus（教学研究使用，
  引用 Anselin 1988）；CesiumGS 3D Tiles Samples（CC0）；Khronos glTF（Box CC BY 4.0、Duck SCEA 1.0）；
  Brighton Beach 样例（pierotofy/drone_dataset_brighton_beach，BSD-2-Clause，图片未单列许可）。
- 已知边界：Columbus 为局部平面坐标，不作位置图；ST_B10 是亮度温度 K（非经发射率校正的 LST）；
  夜光原生约 500 m；NDVI 为单景年度值，不是严格变化检测；无人机为 Brighton Beach 18 张公开样例
  （非 100 张全量、无 GCP/RTK）；LiDAR 为美国马里兰小块（EPSG:3857）；IO LULC 2018/2023 已弃用，不在任何示例中使用。
- 视频文案中的外部工具（Docker、PostGIS、GeoServer、QGIS GUI、ODM、Cesium、WhiteboxTools、OSMnx 等）
  若本机未实测，示例均按“本地等价实现 + 预演配置/命令”处理，详见各集 README 的“外部环境与预演说明”。

## 校验与复现口径

- `python 示例/verify_examples.py` 检查：50 集目录齐全；每集含 README / 入口 / meta / outputs；
  meta 字段与集号、标题一致；outputs 与 data_used 路径真实存在；README 覆盖运行、步骤、实测结果、许可与边界；
  Python 语法、Markdown 相对链接、临时目录、个人绝对路径、占位符与禁止目录名等。
- `python 示例/run_all.py` 重新运行各集入口并记录耗时与退出码；失败集不会被静默忽略。
- 各集“实测结果”以本机实际运行 `run.py` 的真实输出为准（首次实测 2026-12-30，复审更新 2026-12-31），关键数字同时写入 `outputs/summary.json`；
  若与视频文案预期存在口径差异，会在该集 README 中说明。

---

*本索引由 `python 示例/build_index.py` 根据各集 `meta.json` 自动生成，请勿手工编辑表格；更新示例后请重新运行。*
