# 2-24｜行业应用与移动 GIS：国土/规划/交通/环境/农业/灾害/文旅

- 对应视频文案：[2-24_行业应用与移动GIS.md](../../../视频文案/第二季/2-24_行业应用与移动GIS.md)
- 演示入口：`python 示例/第二季/2-24/run.py`（仓库根目录执行，约 9–12 秒）
- 本机实测状态：**步骤 1–7 全部在本机实跑通过（38 项 `[CHECK]` 断言）**；无需 Docker、无需联网、不修改 `数据/`
- 外部预演项：无；主流程不依赖 OSMnx、GeoDa/esda、QGIS，全部用本机 GDAL/OGR/geopandas/networkx/numpy 实现（参考 2-02/2-18 的路网 haversine 口径）

## 这一集演示什么

用工地上的一句话“GIS 能为行业做什么”，变成 7 个可复现的小案例，每个案例只回答一个可验证问题：国土/规划看 2021 年 WorldCover 占比与 DEM/坡度本底；交通看成都路网连通性、三条最短路与 1 km 生活圈；环境看 2023 年夜光均值与单景 ST_B10 亮度温度；农业看 2019–2023 NDVI 年度均值与有效像元；灾害看地震目录在四川框/成都周边框/主城框的计数；文旅看 POI、公园与大学；移动 GIS 看 NGS 控制点的 NAD83/NAVD88 坐标基准与 RTK 点 CSV→GeoPackage 闭环。每个案例都写明“本数据不能得出什么”。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：国土/规划——WorldCover 占比与地形本底 | `numpy.unique` 统计 1640×1290 分类占比；DEM/坡度有效像元统计；各覆盖类平均高程仅作本底描述 | `outputs/case1_landuse_dem.png`、`outputs/summary.json` |
| 步骤 2：交通——路网连通性与最短路 | 折点 6 位小数 + haversine 建多重图统计 32,431 节点 / 37,199 无向边 / 1,874.0 km / 57 连通分量；简单图 Dijkstra 算 3 条最短路与绕行系数；1 km POI 与 3 km 医院生活圈 | `outputs/case2_transport_network.png`、`outputs/shortest_paths.csv`、`outputs/summary.json` |
| 步骤 3：环境——夜光与 ST_B10 | VIIRS 2023 年均夜光 1000×686 统计；Landsat ST_B10 1000×1000 亮度温度统计；DN→K 公式复算 | `outputs/case3_environment_nightlight.png`、`outputs/summary.json` |
| 步骤 4：农业——NDVI 五年序列与有效像元 | 五期 1159×1008、NoData=−9999 有效比例与均值；输出逐年统计表与双轴图 | `outputs/case4_agriculture_ndvi.png`、`outputs/ndvi_annual_stats.csv` |
| 步骤 5：灾害——地震目录空间框 | 66,453 条地震的 M≥4.5 统计、深度分位、4 个矩形框计数与四川框 Top3（含误落入框内的青海玛多 M7.3） | `outputs/case5_disaster_earthquakes.png`、`outputs/summary.json` |
| 步骤 6：文旅——POI、公园、大学 | POI 6942 与 tourism 计数；公园 352（135 命名）与大学 37 面积 Top3；春熙路 1 km POI 分类图 | `outputs/case6_tourism_poi.png`、`outputs/summary.json` |
| 步骤 7：移动 GIS——控制点与坐标基准 | 681 个 NGS 控制点基准/高程/等级/行政区统计；3 个真实控制点字段演示 RTK CSV → EPSG:26918 GeoPackage 闭环 | `outputs/case7_mobile_ngs.png`、`outputs/mobile_gis_points.csv`、`outputs/mobile_gis_points.gpkg` |
| 总览与报告 | 7 案例关键数字卡片总览、逐行业报告、AI 审计（8 条）、数据来源与许可表 | `outputs/overview_7_cases.png`、`outputs/report.md`、`outputs/ai_audit.md`、`outputs/ai_audit.csv`、`outputs/industry_cases.csv`、`outputs/data_sources.csv` |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网；需要 GDAL 3.13+（gdal 相关 Python 绑定即可）
python 示例/第二季/2-24/run.py
```

- 依赖：Python 3.12、GDAL/osgeo 3.13+、geopandas、shapely、numpy、pandas、networkx、scipy（cKDTree）、matplotlib。
- 耗时：本机约 9–12 秒；输出写入本集 `outputs/`；固定 `numpy.random.seed(2026)`（本示例无随机过程，仅按规范固定）。
- 自检：控制台 38 个 `[CHECK] PASS`，退出码 0。

## 实测结果

### 1. 国土/规划
- WorldCover 2021：树木 25.56%、草地 4.44%、农田 11.16%、建成区 **54.91%**、裸地 3.50%、水体 0.43%（1640×1290，10 m，EPSG:32648）。
- 成都 DEM 483.36–544.96 m、均值 **508.86 m**；坡度均值 **2.41°**、P95 **5.26°**、最大 24.71°；都江堰 DEM 839.51–2862.28 m、均值 1,539.31 m。各覆盖类平均高程：建成区 506.6、树木 512.0、农田 512.2、草地 510.9、裸地 508.9、水体 507.1 m（仅本底描述）。
### 2. 交通
- 路网：**32,431 节点、37,199 条无向边、总长 1,874.0 km、57 个连通分量**；最大分量 31,869 节点（98.3%）。
- 最短路（参考点见 `run.py` 顶部常量）：天府广场→川大望江 **4,299.7 m**（直线 3,491.1 m，系数 1.23，86 段边）；→春熙路 **1,852.1 m**（直线 1,473.7 m，系数 1.26，43 段）；→火车北站 **5,068.1 m**（直线 4,444.3 m，系数 1.14，71 段）。
- 生活圈：天府广场 1 km 内 POI **339**、春熙路 1 km 内 POI **415**；天府广场 3 km 内医院 **32** 家（急诊 yes **9** 家；全量 129 家中 non-null 16 家）。
- **与文案的差异（如实说明）**：三条路网长度与段数与文案一致（4,299.7 / 1,852.1 / 5,068.1 m；86 / 43 / 71 段），但直线距离/系数随参考点显式坐标而变（文案记 3,456.3 / 1,467.7 / 4,488.4 m、系数 1.24 / 1.26 / 1.13）；1 km POI 实测 339 / 415，文案记 341 / 414。同一参考点无法同时对齐全部数字（例如 (104.0642, 30.6574) 可得天府 1 km POI 341，但川大望江最短路变为 4,357.3 m / 91 段），本示例优先统一参考点并复现三条最短路，差异在 summary 与报告中均注明，不硬凑。
### 3. 环境
- 夜光（VIIRS/VNL V2 2023 年均）：1000×686、EPSG:4326、686,000 像元全有效；0–2,569.97、均值 **75.29**、P50 30.0 / P90 238.1 / P99 **457.6** nW·cm⁻²·sr⁻¹。
- ST_B10（2023-04-15 亮度温度）：1000×1000、EPSG:32648、Float32，299.43–329.28 K、均值 **309.58 K**；DN 版 43,982–52,794，`K = DN×0.00341802 + 149` 复算 299.32–329.46 K。**是亮度温度，不是 LST/气温**。
### 4. 农业
- NDVI 五年均值：2019 **0.387**、2020 0.330、2021 0.368、2022 0.342、2023 **0.406**；有效像元比例：100% / 98.88% / 96.94% / 100% / **92.69%**（2020、2021、2023 含 −9999 无效像元：13,084 / 35,764 / 85,348 个）。
### 5. 灾害
- 地震目录：**66,453** 条（2015–2024、M≥4.5）；M 4.5–8.3、均值 4.80；深度中位 14.29 km、最大 683.36 km。
- 矩形框计数：中国框 4,163；四川框 **286**；成都周边 200 km 框 **76**；成都主城框 **0**。四川框 Top3：2021-05-21 M7.3 `Southern Qinghai, China`（34.60°N, 98.25°E，实为青海玛多，仅落入经纬度矩形）、2022-09-05 M6.6 康定附近、2017-08-08 M6.5。
### 6. 文旅
- POI 6,942（amenity 空 2,546、shop 空 4,789）；tourism Top10：hotel 219、artwork 50、attraction 40、hostel 36、museum 14、viewpoint 10、apartment 9、information 9、guest_house 6、gallery 6。
- 公园 352（135 个有名称），面积前三：凤凰山公园 **1.503 km²**、百仁城市文化公园 **1.126 km²**、成都露天音乐公园 **0.385 km²**；大学 37，前三：西南交通大学（犀浦校区）1.62 km²、四川大学（望江校区）1.42 km²、成都理工大学 1.40 km²。
- 春熙路 1 km POI **415**（参考点 104.080976, 30.655678），分类实测 restaurant 74 / cafe 44 / clothes 40 / hotel 24；文案记 414 与 74 / 43 / 41 / 25，总数与分类的小差来自参考点坐标和 OSM 标签口径，不硬凑。
### 7. 移动 GIS
- NGS 控制点 **681** 个，EPSG:4326，范围 lon −77.07957～−76.96、lat 38.86028～38.93944（**华盛顿特区，非成都、非 CGCS2000**）；水平基准全 **NAD 83**；垂直基准 **NAVD 88** 648、空 33；`elev_m` 非空 648（−25.058～181.300 m，NAVD88 正高）；`ellipsoid_height_m` 34；`geoid_height_m` 681（GEOID18，−32.254～−31.964 m，均值 −32.09 m）。
- county：DC 605、Arlington 72、Prince Georges 3、Alexandria 1；`pos_order`：2 等 159、3 等 128、1 等 7、空 387；`vert_order`：1 等 248、2 等 83、3 等 12、空 338。东/北坐标与 `utm_epsg` 为 NAD83 UTM 18N（EPSG:26918）。
- 移动 GIS 闭环：3 个真实控制点字段 → CSV → EPSG:26918 GeoPackage（`mobile_gis_points.gpkg`，已回读验证 3 条、CRS=EPSG:26918）。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 7 个案例全部实测数字、限制、参考点坐标与断言数 |
| `outputs/report.md` | 7 个行业小案例报告 + 行业数据缺陷对照表 |
| `outputs/ai_audit.md`、`outputs/ai_audit.csv` | 8 条行业 AI 编造/误读结论的判定、实测证据与纠正 |
| `outputs/industry_cases.csv` | 7 案例的问题、指标、结果、来源与限制汇总表 |
| `outputs/data_sources.csv` | 数据文件、内容与许可对照 |
| `outputs/ndvi_annual_stats.csv` | 2019–2023 NDVI 均值、有效比例、无效像元数、P10/P90 |
| `outputs/shortest_paths.csv` | 三条最短路的网络距离、直线距离、绕行系数与段数 |
| `outputs/mobile_gis_points.csv` | 3 个真实控制点字段（外业采集 CSV 示例） |
| `outputs/mobile_gis_points.gpkg` | 落图后的 GeoPackage（EPSG:26918，3 点） |
| `outputs/overview_7_cases.png` | 7 个案例关键数字总览卡片 |
| `outputs/case1_landuse_dem.png` | WorldCover 占比与各覆盖类平均 DEM 高程 |
| `outputs/case2_transport_network.png` | 成都路网与三条最短路、1 km 生活圈 |
| `outputs/case3_environment_nightlight.png` | 夜光与 ST_B10 亮度温度分布 |
| `outputs/case4_agriculture_ndvi.png` | NDVI 年度均值与有效像元比例双轴图 |
| `outputs/case5_disaster_earthquakes.png` | 地震目录、空间框与框内计数 |
| `outputs/case6_tourism_poi.png` | 春熙路 1 km POI 分类 + 公园/大学面积 Top3 |
| `outputs/case7_mobile_ngs.png` | NGS 控制点分布与基准/等级统计 |

## 数据、许可与边界

- `数据/05_土地覆盖/worldcover_2021_chengdu.tif`：ESA WorldCover 2021 v200，CC BY 4.0（`数据/许可/ESA_WorldCover_license.txt`）；**只有 2021 一期，只讲现状、不算扩张率**；IO LULC 2018/2023 已弃用，不进数字。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`、`slope_chengdu.tif`、`dem_dujiangyan_30m.tif`：Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0（`数据/许可/Mapzen_SRTM_license.txt`）；DEM 为约 30 m 源重采样到 10 m 网格。
- `数据/02_城市OSM/chengdu_osm.gpkg`：© OpenStreetMap contributors，ODbL 1.0（`数据/许可/OSM_ODbL_notice.txt`）。
- `数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif`：VIIRS/VNL V2 2023 年均，Hengl (2025)/Elvidge et al. (2021)，CC BY 4.0（`数据/许可/VIIRS_VNL_V2_license.txt`）；原生约 500 m，1000×686 展示网格约 120 m 为插值；均值不能直接等同人口/GDP。
- `数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif`、`chengdu_landsat_st_b10_dn.tif`：USGS/NASA Landsat C2 L2，公有领域（`数据/许可/USGS_Landsat_license.txt`）；ST_B10 是**亮度温度 K**，不是地表温度 LST，也不是气温；单景 2023-04-15，不推热岛强度。
- `数据/03_遥感影像/ndvi_2019_103.92.tif` … `ndvi_2023_103.92.tif`：Sentinel-2 L2A 派生，Copernicus 免费开放需署名（`数据/许可/Copernicus_Sentinel_license.txt`）；单景年度值、成像日期 7–9 月不同、受物候与残余云影响，不推产量/播种面积、不直接当严格变化检测。
- `数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`：USGS 公有领域（`数据/许可/USGS_earthquake_notice.txt`），经 GitHub 镜像获取（MIT）；M≥4.5 目录不完整记录小震，2024 年仅到镜像抓取时点 141 条；矩形≠行政区，0 条≠无风险，不能做灾害风险评估或预警。
- `数据/07_测量控制点/control_points.gpkg`：NOAA/NGS，公有领域/CC0 1.0（`数据/许可/NOAA_NGS_license.txt`）；华盛顿特区 NAD83/NAVD88/NAD83 UTM 18N，非成都、非 CGCS2000；`elev_m` 是正高不是椭球高。
- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`：仅作边界说明（局部平面坐标不可作位置图），本示例未用于行业数字；许可见 `数据/许可/GeoDa_Columbus_notice.txt`。
- 边界：本集不新增数据、不修改原始数据；所有数字仅为本机对课程数据的教学实测，不构成行业决策、规划审批、灾损评估或商业依据；OSM 标签与覆盖不均、POI 数量不能当游客量或营收。

## 外部环境与预演说明

- 本示例 7 个案例全部在本机实跑（GDAL/OGR/Python），无外部服务依赖；未使用 OSMnx、GeoDa/esda、QGIS，也不需要 Docker 或联网。
- 路网与最短路沿用 2-18/2-02 的 haversine 折点连边口径：多重图保留并行边用于 37,199 条边统计，最短路在“每对节点保留最短边”的简单图上计算；道路无单行、限速、转弯约束与实时路况，结果为长度最短路而非最快路径。
- 2-02 中基于 8 m 网格吸附的路网是另一口径（30,274 节点 / 35,226 边 / 53 分量），与本集 haversine 折点口径不同，两者不可混用。

## 作业与自检

- 对应“作业与验收”：可选任一行业，用 `outputs/report.md` 对应小节作为一页《行业小案例报告》骨架——已含①可验证问题、②指标与口径、③真实文件相对路径与字段、④至少 2 个实测数字与复算入口、⑤三条“本数据不能得出什么”限制；作业要求 ⑥移动 GIS 基准（NAD83/NAVD88/NAD83 UTM 18N，非成都、非 CGCS2000）与 ⑦AI 审计（`outputs/ai_audit.md`）也已准备。
- 验收清单对照：①问题具体、指标可计算；②至少 2 个实测数字可复现；③限制写清；④无编造指标（未写热岛强度/变化率/游客量/产量/增长率）；⑤热红外称“亮度温度 K”、夜光注明 2023 年均与约 500 m 原生；⑥WorldCover 只讲 2021 现状；⑦NDVI 提物候与残余云；⑧地震目录提不完整与 0 条解读；⑨NGS 提华盛顿/NAD83/NAVD88/非成都/非 CGCS2000；⑩数据署名与 AI 审计齐全。
- 自检命令：`python 示例/第二季/2-24/run.py`（应看到 38 个 `[CHECK] PASS`）；也可核对 `gdalinfo -stats 数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif` 与 `ogrinfo -so 数据/07_测量控制点/control_points.gpkg control_points` 是否与 `outputs/summary.json` 一致。