# 2-14｜不确定性：MAUP、Monte Carlo 与误差传播：同一份数据，结论能有多稳

- 对应视频文案：[2-14 不确定性：MAUP、Monte Carlo 与误差传播](../../../视频文案/第二季/2-14_不确定性MAUP-MonteCarlo与误差传播.md)
- 演示入口：`python 示例/第二季/2-14/run.py`（从仓库根执行；支持任意 cwd）
- 本机实测状态：**已实跑通过**（Python 3.12.16 + GDAL 3.13.4 + geopandas 1.2.1，约 44–47 秒，退出码 0）
- 外部预演项：无（不依赖 libpysal/esda/mgwr；AHP 四层评分按 2-09 公开代码本机重建，Monte Carlo 1000 次完整重跑）

## 这一集演示什么

同一份数据，换聚合尺度、换随机分组、换抽样、换权重，结论会变多少？本示例在真实课程数据上完成四类不确定性实验：① Columbus 49 街区的 MAUP 尺度实验（2×2/3×3/4×4）与 10 组 × 500 次随机分区；② DEM 90 样点 bootstrap（2000 次有放回）与 95%CI，并核对样点是否都在栅格内、elev_m 是否即像元值；③ AHP 四层评分重建 + 1000 次对数正态权重扰动的核心稳定区分析；④ 2019–2023 NDVI 年均值 95%CI 半宽。所有数字均为本机实跑。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 0：数据核对 | 核对 Columbus 49 Polygon 与局部坐标范围 5.875–11.287 × 10.789–14.742；核对 dem_sample_points 90 行及高程 491.24–532.00、均值 508.761、sd 9.538 | 入口日志断言；`outputs/summary.json` |
| 步骤 1：MAUP 尺度实验与随机分区 | 按 cx_m/cy_m 分位分箱 2×2/3×3/4×4；rng.integers(0,10,49) 随机 10 组 × 500 次（种子 20261227） | 尺度 r_CI=-0.9549/-0.9130/-0.6981，r_CH=-0.1830/-0.7336/-0.4758；随机 r_CI p5/p50/p95=-0.924/-0.752/-0.252、负相关 98.8%，r_CH=-0.848/-0.616/-0.065、96.8%；`outputs/maup_results.csv`、`outputs/random_partition_summary.csv`、`outputs/random_partition_samples.csv`、`outputs/maup_random_partition.png` |
| 步骤 2：DEM bootstrap 与 NDVI 均值区间 | pandas sample 有放回 2000 次（random_state=i）、边界核对与逐点像元差；NDVI 五年有效掩膜与 1.96×sd/√n | 均值 508.761 m、sd 9.538 m、95%CI 506.80–510.76 m（半宽 1.98 m，解析半宽 1.97 m）；90 点全在栅格内、最大像元差 0.004938 m；NDVI 全有效 1,041,264（89.13%），CI 半宽 0.00042/0.00037/0.00041/0.00034/0.00045；`outputs/bootstrap_summary.csv`、`outputs/bootstrap_dem.png`、`outputs/ndvi_ci.csv` |
| 步骤 3：Monte Carlo 权重扰动（AHP，沿用 2-09 实测口径） | 重建 2-09 四层评分（道路/水体栅格化 + 距离变换 + 坡度/土地覆盖打分），1000 次 w⊙exp(N(0,0.25)) 归一化并每次重取 90 分位阈值 | 道路/水体命中 60,806/8,292 像元；Top10 阈值 82.59、211,560 像元；核心稳定区 168,182（占基线 Top10 79.5%）、freq>0.5 204,092、从未入选 1,624,326；`outputs/mc_summary.json`、`outputs/mc_stability_freq.tif`、`outputs/mc_core_stability.png` |
| 步骤 4：NDVI 均值区间对照（沿用 2-13 实测） | 本机重算五年 NDVI 均值与 CI 半宽，并注明 CI 只反映空间抽样 | `outputs/ndvi_ci.csv`；报告第 3 节 |

## 运行方式

```powershell
python 示例/第二季/2-14/run.py
```

- 依赖：Python 3.12、GDAL/osgeo 3.13、geopandas、pandas、numpy、scipy、matplotlib、pyproj；无需 libpysal/esda/mgwr。
- 固定随机种子：MAUP 随机分区、AHP 权重扰动均为 20261227；bootstrap 用 pandas `sample(random_state=i)`，i=0..1999。
- 不联网；约 44–47 秒（其中 Monte Carlo 1000 次约 39–43 秒）；只读 `数据/`，只写本集 `outputs/`。

## 实测结果

- **MAUP 原始 49 街区**：r(CRIME, INC) = **-0.6956**、r(CRIME, HOVAL) = **-0.5745**（文案约 -0.5740，差异来自四舍五入/库版本）、r(CRIME, DISCBD) = **-0.7408**。
- **尺度聚合**：2×2 得 4 组、平均 12.2 个/组，r_CI=-0.9549、r_CH=-0.1830；3×3 得 9 组、平均 5.4 个/组，r_CI=-0.9130、r_CH=-0.7336；4×4 得 16 组、平均 3.1 个/组，r_CI=-0.6981、r_CH=-0.4758。
- **随机 10 组 × 500 次**：r_CI p5/p50/p95 = -0.924/-0.752/-0.252、负相关 98.8%；r_CH = -0.848/-0.616/-0.065、负相关 96.8%。
- **DEM bootstrap**：n=90，均值 508.761 m、sd 9.538 m；2000 次 95%CI **506.80–510.76 m**，半宽 1.98 m（解析 1.97 m）；extent X 392642.03–409042.03、Y 3386761.19–3399661.19；90 点全在栅格内；elev_m 与对应像元最大差 **0.004938 m**。
- **NDVI**：五年全有效 1,041,264（89.13%）；CI 半宽 0.00042/0.00037/0.00041/0.00034/0.00045。
- **Monte Carlo**：道路/水体命中 60,806/8,292 像元；综合得分 13.86–97.29、均值 70.1；基线 Top10 阈值 **82.59**、**211,560** 像元；1000 次扰动平均入选频率 0.100，核心稳定区（freq≥0.8）**168,182** 像元，占基线 Top10 **79.5%**；freq>0.5 为 **204,092**，从未入选 **1,624,326**；核心稳定区土地覆盖构成：建成区 84.82%、裸地 7.26%、农田 5.48%、草地 2.44%（树木/水体 0%）。

## 产物清单

- `outputs/summary.json`：全部关键数字、种子、检查项与耗时。
- `outputs/uncertainty_report.md`：完整实测报告（口径、r 表、bootstrap、MC、边界与自检）。
- `outputs/ai_audit.md`：AI 审计与典型错误纠正记录。
- `outputs/maup_results.csv`：原始与 2×2/3×3/4×4 尺度聚合的组数、平均样本量与三类相关系数。
- `outputs/random_partition_summary.csv`：随机分区 r_CI/r_CH/r_CD 的 p5、p50、p95、负相关比例、均值、极值。
- `outputs/random_partition_samples.csv`：500 次随机分区的逐次相关系数（可复绘箱线图）。
- `outputs/bootstrap_summary.csv`：bootstrapped 均值、sd、95%CI、解析半宽、样点范围与像元差。
- `outputs/ndvi_ci.csv`：2019–2023 NDVI 有效比例、均值、sd 与 95%CI 半宽。
- `outputs/mc_summary.json`：Monte Carlo 参数、核心稳定区、频率分布计数与土地覆盖构成。
- `outputs/mc_stability_freq.tif`：1000 次扰动入选频率栅格（Float32，DEFLATE 压缩，EPSG:32648，10 m）。
- `outputs/maup_random_partition.png`：随机分区箱线图（5%–95%）与 MAUP 尺度折线图。
- `outputs/bootstrap_dem.png`：bootstrap 分布直方图与 95%CI 标注。
- `outputs/mc_core_stability.png`：入选频率地图 + 核心稳定区/基线 Top10 边界 + 频率分布直方图。

## 数据、许可与边界

- 使用数据：`数据/09_社会经济统计/columbus_neighborhoods.gpkg`、`数据/04_DEM与地形/dem_sample_points.csv`、`dem_chengdu_30m.tif`、`slope_chengdu.tif`、`数据/05_土地覆盖/worldcover_2021_chengdu.tif`、`数据/02_城市OSM/chengdu_osm.gpkg`（roads、water）、`数据/03_遥感影像/ndvi_2019_2023_stack.tif`。
- 许可与署名：GeoDa Data & Lab / Columbus（教学研究使用，引用 Anselin 1988）；Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0，底层 NASA/USGS SRTM 公有领域）；Copernicus Sentinel-2（免费开放）；ESA WorldCover 2021 v200（CC BY 4.0）；© OpenStreetMap contributors（ODbL 1.0）。
- 边界：Columbus 为 1980 年横截面、n=49，局部平面坐标，**不可作真实位置图**；cx_m/cy_m/area_km2 为误投影派生，仅用于分位排序；bootstrap 只反映抽样误差、不是总误差；MC 的分布、σ=0.25、独立扰动均为建模假设，结果不是“真实概率”；核心稳定区不能作为规划依据；未使用 IO LULC。

## 外部环境与预演说明

本集不需要 Docker/PostGIS/GeoServer/QGIS 等外部工具；AHP 1000 次扰动并非沿用旧数字或占位，而是按 2-09 公开代码在本机完整重跑（约 40 秒）。如需在 QGIS 中查看 `outputs/mc_stability_freq.tif`，可按 0–1 连续色带渲染。

## 作业与自检

- 作业中的 MAUP 三尺度 + 随机分区、DEM bootstrap、AHP 1000 次权重扰动、NDVI 五年 CI、250 字不确定性说明与 AI 审计，均可由本示例产物直接支撑。
- 自检命令：`python 示例/第二季/2-14/run.py`，末尾应打印 `OK: raw=-0.6956 d2=-0.9549 d3=-0.9130 d4=-0.6981 bs_CI=506.80-510.76`。
- 结构校验：`python 示例/verify_examples.py --ep 2-14`。
