# 《跟着AI学GIS》实验数据包

> 版本：1.1 ｜ 面向《跟着AI学GIS：两季50集两年方案》50 集 AI 视频课
> 所有数据均来自公开、可追溯、逐项披露许可的来源，于 2026-12-27 采集并裁剪为教学用小样本；不包含任何未公开或商业数据。许可边界：Brighton Beach 18 张无人机图像来自 BSD-2-Clause 仓库但图片未单独声明许可（仅作公开教学样例，商业再分发前需联系原作者确认）；GeoDa Columbus 为教学研究免费使用的示例数据（引用 Anselin 1988），无标准开源许可原文，商用需另行确认；其余数据为公有领域/CC0、CC BY 4.0、ODbL 1.0 或 Copernicus/USGS 开放许可。

## 一、怎么找数据

- 逐期对应关系、用法与许可：见 [按集索引.md](按集索引.md) / [按集索引.csv](按集索引.csv)。
- 文件级来源、许可、字节数、SHA-256：见 [MANIFEST.csv](MANIFEST.csv)。
- 各数据目录内的 README 说明了字段、波段、CRS、处理步骤和限制。原始许可/署名说明见 [许可/](许可/)。

## 二、数据设计原则

1. **少而够用**：优先一数多用（同一套成都 Sentinel-2 影像支撑 NDVI、波段、指数、分类、时序与预处理多集），避免 50 套重复下载。
2. **小体量、便于录制与分发**：单个数据集通常 < 30 MB；裁剪均在成都及少数公开教学区完成，原始大文件不入库。
3. **公开合规**：只取公有领域、CC0、CC BY、ODbL、MIT 镜像等来源；对 Brighton Beach 图片未单列许可、GeoDa 教学使用条款两处边界逐项披露；不用来源不明的“网盘数据”，不下载需登录/商业授权的数据。
4. **可复现**：采集与加工脚本在 [../scripts/](../scripts/)，每个文件在 MANIFEST 中登记来源 URL、获取日期、处理方式与 SHA-256。
5. **审图合规**：不使用未审图的国界/行政区划图层；全球底图只用 Natural Earth 的陆地、河流、湖泊与城市点（非官方边界，不作国界表达）；中国案例只用成都局部 OSM 城市数据与卫星影像，不展示国界。所有地图用于教学示意，正式发布须按《地图管理条例》履行审核。

## 三、数据总览

| 目录 | 数据集 | 主要服务集数 | 来源与许可 |
|---|---|---|---|
| 01_全球底图 | natural_earth_110m.gpkg（land / places / rivers / lakes） | 1-01, 1-02, 1-10, 1-13 | Natural Earth，公有领域 |
| 02_城市OSM | chengdu_osm.gpkg（roads / parks / pois / water / hospitals / universities）及 GeoJSON | 1-03, 1-06, 1-07, 1-10, 1-11, 1-12, 1-14, 2-02, 2-03, 2-05, 2-16~2-22, 2-24 | OpenStreetMap，ODbL 1.0 |
| 02_城市OSM/qc_exercise | parks_clean.geojson / parks_dirty.geojson / answer_key.csv | 1-03 | 由 OSM 公园派生，ODbL |
| 03_遥感影像 | Sentinel-2 L2A 2023-09-03 多波段（B02/B03/B04/B08/B11/B12/SCL/TCI/堆栈） | 1-04, 1-20, 1-22, 2-01 | Copernicus Sentinel-2 L2A（Earth Search / AWS），免费开放 |
| 03_遥感影像 | ndvi_2019_2023_stack.tif / 年度 NDVI / 中值（2019–2023） | 1-24, 2-13 | 同上，2019–2023 年度低云场景派生 |
| 04_DEM与地形 | dem_chengdu_30m.tif、slope_chengdu.tif、hillshade_chengdu.tif、dem_dujiangyan_30m.tif、slope_dujiangyan.tif、dem_sample_points.csv | 1-08, 2-03, 2-09, 2-10 | Mapzen Terrain Tiles / SRTMGL1（NASA/USGS；Mapzen 汇总，CC BY 4.0） |
| 05_土地覆盖 | worldcover_2021_chengdu.tif | 1-23, 2-10, 2-11 | ESA WorldCover（CC BY 4.0） |
| 06_点云与无人机 | Brighton Beach 18 张无人机影像（1600×900）、lidar_plot.laz/lidar_plot_raw.laz/lidar_dem.tif/lidar_dem_smrf.tif | 1-17, 1-18, 1-19, 2-23 | 无人机为 pierotofy/drone_dataset_brighton_beach 公开样例（仓库 BSD-2-Clause；图片未单列许可）；LiDAR 为 USGS 3DEP 公有领域 |
| 07_测量控制点 | control_points.gpkg / .csv（NGS，华盛顿市中心 681 点） | 1-16 | NOAA/NGS，公有领域 / CC0 |
| 08_夜间灯光与热红外 | chengdu_viirs_nightlight.tif；chengdu_landsat_st_b10.tif 等 | 1-25, 2-24 | VNL V2 2023（CC BY 4.0）；USGS Landsat 9 C2 L2，公有领域 |
| 09_社会经济统计 | columbus_neighborhoods.gpkg / .geojson / .csv（49 街区） | 1-05, 1-09, 2-06, 2-07, 2-12, 2-14 | GeoDa Data & Lab，教学研究免费使用，引用 Anselin (1988) |
| 10_三维 | 3d_tiles_sample/、gltf/（Box CC BY 4.0、Duck SCEA 1.0）、campus_buildings.geojson（1,097 栋） | 2-23 | CesiumGS 3D Tiles Samples（CC0）；Khronos glTF（Box CC BY 4.0；Duck SCEA 1.0）；OSM ODbL |
| 11_地震事件 | usgs_earthquakes_2015_2024_m45.gpkg / .csv（66,453 条） | 1-06, 2-05, 2-16, 2-18, 2-20, 2-24 | USGS 地震目录（公有领域），经 GitHub 镜像获取，MIT |

> 上表已按实际落盘数据复核（2026-12-27，对应 MANIFEST.csv 123 行）；文件级字节数、SHA-256 与许可链接以 MANIFEST.csv 为准。

## 四、关键约定

- **主要研究区**
  - 成都遥感 AOI：WGS84 约 103.88°E–104.05°E，30.61°N–30.725°N；投影 EPSG:32648（WGS 84 / UTM 48N），10 m 网格。Sentinel-2 场景为 S2A_48RUU_20230903_1_L2A（2023-09-03，云量 0.87%）。
  - 成都 OSM AOI：约 103.99°E–104.13°E，30.60°N–30.74°N（中心城区及周边）；道路原始查询范围 104.01–104.11°E，30.62–30.72°N。
  - 成都 DEM：Mapzen Terrain Tiles / SRTMGL1（1 arc-second），覆盖 30–31°N、103–105°E，裁剪到成都遥感 AOI（10 m 重采样，与 S2 网格一致）和都江堰龙门山小流域（103.32–103.48°E，30.84–30.97°N，10 m）。
  - 美国人口/空间统计案例：俄亥俄州哥伦布市 49 个街区（GeoDa Columbus，变量为 1980 年普查口径）。
  - 控制点案例：美国华盛顿特区市中心 NGS 控制点 681 个（NAD83 / NAVD88），用于演示 RTK/控制点→GIS 坐标转换，不是成都本地控制点。
  - 三维案例：四川大学望江校区周边 1,097 栋 OSM 建筑（151 栋有名称、20 栋有层数）+ CesiumGS 3D Tiles 样例 + Khronos glTF 模型（Box CC BY 4.0、Duck SCEA 1.0）+ 美国 USGS LiDAR 点云。
- **Sentinel-2 L2A 像元值**：UInt16 地表反射率，实际反射率 = DN × 0.0001；0 为 NoData；SCL 为场景分类（4 植被、5 裸地、6 水体、8/9/10 云/卷云/云影、11 雪）。NDVI 已按 SCL 去云（0/1/3/8/9/10 置 -9999）。
- **NDVI 年度时序**：ndvi_2019–2023_103.92.tif 与 ndvi_2019_2023_stack.tif（5 波段，依次 2019–2023）、ndvi_2019_2023_median.tif 均为 10 m、EPSG:32648、Float32、-9999 为 NoData；AOI 103.92–104.04°E，30.62–30.71°N。各年场景：2019 S2B_48RUU_20190823_0_L2A（8-23，云量 21.0%，有效像元 100%，均值 NDVI 0.387）；2020 S2B_48RUU_20200827_0_L2A（8-27，3.0%，98.9%，0.330）；2021 S2B_48RUU_20210928_0_L2A（9-28，6.9%，96.9%，0.368）；2022 S2B_48RUU_20220708_0_L2A（7-08，3.5%，100%，0.342）；2023 S2A_48RUU_20230903_1_L2A（9-03，0.87%，92.7%，0.406）。有效像元比例按 SCL 去云后统计（0/1/3/8/9/10 置 -9999）；单景年度值仍受物候与残余薄云影响，视频文案与作业中必须说明“单景年度对比≠严格变化检测”。
- **OSM 数据**：所有 OSM 图层为 2026-12-27 通过 Overpass API 获取，坐标 WGS84；使用须署名 “© OpenStreetMap contributors” 并遵守 ODbL。POI 为 amenity/tourism/shop 节点与 amenity 面质心；公园/水体/大学含 relation 拼面。
- **1-03 脏数据**：qc_exercise/parks_clean.geojson 为 21 个真实 OSM 公园；parks_dirty.geojson 为 22 条记录，其中 P01 自交蝴蝶结、P02 孔洞在壳外、P03 重复顶点/尖刺、P04 缺 name、P05 负面积、P22 重复 osm_id。answer_key.csv 是教师答案，课前不要发给学员。
- **Columbus 数据坐标**：源文件 .prj 标记 WGS84，但坐标数值实际为局部平面坐标（约 5.9–14.7），属于 GeoDa 示例数据的坐标处理，**不可**当作真实经纬度制图；做空间自相关、LISA、GWR 等基于邻接/距离的统计时不受影响，但禁止声称“哥伦布位于几内亚湾”。**另注意**：文件附带的 `cx_m`/`cy_m`/`area_km2` 派生列，是按上述局部坐标直接当作 EPSG:4326 经纬度再投影到 EPSG:32617 算出的（实测 cx_m 约 1.36×10⁷–1.52×10⁷ m、area_km2 约 7,298–168,267 km²），数值无真实物理意义，**不得用于距离、面积或质心计算**，仅保留以兼容字段；统计请用源变量 X/Y、DISCBD 等。1-05 的专题制图示例请改用成都 OSM 公园面积或真实坐标数据。
- **夜光**：VNL V2 2023 年年均夜光，原生约 500 m，裁剪后为 1000×686 展示像元（EPSG:4326，NoData -9999，单位 nW·cm⁻²·sr⁻¹）；不能声称 120 m 分辨率。
- **热红外**：Landsat 9 C2 L2 ST_B10 亮度温度（K），2023-04-15，EPSG:32648，15 m，1000×1000；K = DN × 0.00341802 + 149；ST_B10 是经大气校正的地表亮度温度（USGS Level-2 产品名为 Surface Temperature），但**未做发射率校正**，不是通常所说的、经过发射率校正的地表温度 LST（也不是 TOA 亮度温度）。
- **地震**：2015-01-01 至 2024-12-31，M≥4.5，type=earthquake，共 66,453 条；2024 年仅到镜像抓取时点，不代表完整年份；time_utc 为 UTC 字符串。
- **无人机与 LiDAR 来源（重要）**：无人机 18 张来自 pierotofy/drone_dataset_brighton_beach（美国明尼苏达 Duluth，EXIF 约 46.8426°N/-91.9945°W，1600×900，无 GCP/RTK）；原仓库 LICENSE 为 BSD-2-Clause（Piero Toffanin 2017），图片本身未单列许可，按公开教学样例使用并保留署名，不写为 CC0/Aukerman。LiDAR 来自 USGS 3DEP 项目 MD_PotomacP2_TB_2021（美国马里兰 Poolesville 附近），782,682 点，EPSG:3857，Z 104.16–294.72m；主 DEM 用原始 class 2 地面点生成的 lidar_dem.tif（191×196，2m，108.85–118.78m，有效像元 53.6%），lidar_dem_smrf.tif 为 SMRF 对照（190×196，可把水体误判为地面，仅作对照）。
- **DEM 来源与许可**：使用 Mapzen Terrain Tiles（AWS Open Data 上的 SRTMGL1 1 arc-second 拼接），底层为 NASA/USGS SRTM 公共数据，Mapzen 汇总发布为 CC BY 4.0。裁剪后 10m 重采样，垂直精度约 ±10m，仅用于教学；不得用于工程测量。成都 AOI 高程 483–545m，都江堰龙门山小流域 839–2862m。
- **已弃用数据**：IO LULC 2018/2023 裁剪结果与 WorldCover 交叉核对后发现类别明显失真（建成区约 90%），**已弃用并移入 `数据/_unused/` 存档（仅留作审计/复现，不进 MANIFEST、不用于任何课程演示）**。2-10 的变化检测改用 2019–2023 NDVI 时序与 WorldCover 2021。

## 五、快速验证

```powershell
# 环境：GDAL 3.13+、Python 3.12（geopandas/shapely/pyogrio/osgeo）、PDAL 2.10+
ogrinfo -so 数据/02_城市OSM/chengdu_osm.gpkg roads
gdalinfo -stats 数据/03_遥感影像/s2_l2a_20230903_stack.tif
ogrinfo -so 数据/09_社会经济统计/columbus_neighborhoods.gpkg columbus
gdalinfo -stats 数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif
```

## 六、许可与合规提醒

- 每张公开截图/回放/切片注明数据来源与许可；不得去除 OSM、Copernicus、CC BY 数据的署名。
- 课程只使用公开数据，不采集、不上传个人信息；控制点不含个人数据。
- 所有分析结论仅用于教学演示，不构成规划、灾害、测绘或投资依据。
- 本数据包中的裁剪/派生数据保留原许可；引用与分发时请同时保留原始来源链接与许可说明。
