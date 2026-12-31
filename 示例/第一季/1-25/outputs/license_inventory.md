# 1-25 数据与许可清单（第一季核心数据）

| 数据 | 文件/目录 | 来源与获取 | 许可/署名 | 本集用途 | 边界 |
|---|---|---|---|---|---|
| VNL V2 2023 年均夜光 | `数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif` | Hengl (2025) / OpenGeoHub 基于 NOAA/EOG VNL V2（Zenodo DOI 10.5281/zenodo.17294744），500 m 原生，成都窗口 1000×686 展示网格 | **CC BY 4.0**，需引用 Hengl (2025) 与 Elvidge et al. (2021)；原文 `数据/许可/VIIRS_VNL_V2_license.txt` | 夜光均值/分位统计、双线性对齐到 15 m 公共网格、与亮温相关 | 2023 年年均、非单晚；展示网格非原生 500 m；双线性放大不增信息 |
| Landsat 9 ST_B10 | `数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif`（及 `_dn.tif`、`qa_pixel.tif`） | USGS/NASA Landsat Collection 2 Level-2，`LC09_L2SP_130039_20230415_02_T1`，2023-04-15，15 km×15 km 窗口，30 m 原生→15 m 展示网格 | **公有领域**；原文 `数据/许可/USGS_Landsat_license.txt` | DN→K 校验（K=DN×0.00341802+149）、亮温统计、QA 位核对、与夜光/NDVI 相关 | 地表**亮度温度**未做发射率校正，不是 LST/气温；2023-04-15 上午单景；窗口为成都主城偏西 |
| Sentinel-2 L2A | `数据/03_遥感影像/s2_S2A_20230903_B04.tif`、`B08.tif` 等 | Copernicus Sentinel-2 L2A，`S2A_48RUU_20230903_1_L2A`，2023-09-03，AOI 约 103.88–104.05°E、30.61–30.725°N | **免费开放，需署名**；原文 `数据/许可/Copernicus_Sentinel_license.txt` | 重采样到公共网格，计算重叠区 NDVI 及与亮温相关 | 单景 2023-09-03；与本集 Landsat 2023-04-15 相差近 5 个月、与夜光年均日期不同 |
| 成都地形 DEM | `数据/04_DEM与地形/dem_chengdu_30m.tif` | Mapzen Terrain Tiles / SRTMGL1，10 m 重采样网格 | **CC BY 4.0**；原文 `数据/许可/Mapzen_SRTM_license.txt` | 第一季地形背景（本集不作为主计算） | 10 m 为重采样网格，不代表 10 m 实测精度 |
| ESA WorldCover 2021 | `数据/05_土地覆盖/worldcover_2021_chengdu.tif` | ESA WorldCover 2021 v200，10 m | **CC BY 4.0**；原文 `数据/许可/ESA_WorldCover_license.txt` | 第一季分类参考/分层（本集未参与数值计算） | 2021 自动分类参考，不是地面真值 |
| LiDAR 点云 | `数据/06_点云与无人机/lidar_plot.laz`、`lidar_dem.tif` | USGS 3DEP `MD_PotomacP2_TB_2021`，马里兰 Poolesville 小样区 | **公有领域**（USGS 3DEP 为美国联邦作品）；相关说明见 `数据/06_点云与无人机/README.md` | 步骤 4 元数据核对与 PDAL 演示 | **非成都数据**；lidar_dem 仅为地面点派生示意 |
| 校园建筑 OSM | `数据/10_三维/campus_buildings.geojson` | OpenStreetMap，四川大学望江校区及周边 | **© OpenStreetMap contributors，ODbL 1.0**；原文 `数据/许可/OSM_ODbL_notice.txt` | 校园建筑数量/字段核对与层数分布图 | 1,097 个 Polygon，无 height 字段，仅 20 栋有 building:levels |
| glTF 示例 | `数据/10_三维/gltf/Box.glb`、`Duck.glb` | Khronos glTF-Sample-Assets | Box：**CC BY 4.0**；Duck：**SCEA 1.0**；原文 `数据/10_三维/gltf/Box_LICENSE.md`、`Duck_LICENSE.md` | 文件存在性/大小核对 | 示例模型，非 BIM/校园模型 |
| 3D Tiles 示例 | `数据/10_三维/3d_tiles_sample/` | CesiumGS/3d-tiles-samples 的 Stanford Dragon 3 级 LOD | **CC0 1.0**；原文 `数据/许可/Cesium_3D_Tiles_Samples_license.txt` | tileset 结构核对 | 非校园实景；CesiumJS 浏览器加载未在本机实跑 |

**统一声明**：公开截图、录屏与二次剪辑须标注 “Hengl (2025)/OpenGeoHub 基于 NOAA/EOG VNL V2，CC BY 4.0”“USGS/NASA Landsat”“Copernicus Sentinel-2”“ESA WorldCover (CC BY 4.0)”“Mapzen Terrain Tiles / SRTMGL1 (CC BY 4.0)”“© OpenStreetMap contributors (ODbL 1.0)”“CesiumGS (CC0)”“Khronos (CC BY 4.0 / SCEA 1.0)”。本集分析仅用于教学演示，不构成规划、灾害、测绘或投资依据；未修改原始数据。
