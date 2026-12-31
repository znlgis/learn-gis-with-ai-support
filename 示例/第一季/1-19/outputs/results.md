# 1-19 LiDAR 点云实测结果

## 步骤 1 两版点云头信息

- pdal 2.10.0 (git-version: eb9126)；lidar_plot.laz：782,682 点，EPSG:3857，dataformat_id 7（含 RGB），压缩 True，范围 {'maxx': -8674919.3, 'maxy': 4810193.7, 'maxz': 294.72, 'minx': -8675299.26, 'miny': 4809803.7, 'minz': 104.16}
- lidar_plot_raw.laz：782,682 点，dataformat_id 1，同 bounds；Classification 全为 0
- 地点：USGS 3DEP MD_PotomacP2_TB_2021，美国马里兰（约 39.61°N、−77.93°W），不是成都

## 步骤 2 分类直方图与 Z 统计

- 精简 CSV：782,682 行；文件大小 33.59 MB / raw 29.11 MB（临时目录，已删除）
- 分类计数：class 1 未分类 = 427,369（Z 107.93–143.98，均值 119.73）；class 2 地面 = 147,800（Z 108.85–118.86，均值 114.28）；class 7 低点/噪点 = 46,130（Z 104.16–125.89，均值 110.38）；class 8 模型键点 = 1,248（Z 104.56–106.28，均值 105.62）；class 9 水体 = 156,925（Z 108.41–124.95，均值 109.0）；class 10 铁路 = 647（Z 108.75–115.53，均值 110.09）；class 13 路面 = 2,250（Z 107.63–122.93，均值 110.48）；class 18 建筑/高值 = 313（Z 108.97–294.72，均值 117.84）
- Z 全局：min 104.16，max 294.72，均值 115.94 m；raw CSV 782,682 行，分类全 0 = True
- 详见 outputs/classification_stats.csv 与 outputs/classification_histogram.png

## 步骤 3 两版 DEM 统计

- lidar_dem.tif：191×196，float64，2 m，EPSG:3857，NoData -9999.0；108.85–118.783 m，均值 114.036，Std 2.489；有效 20,053/37,436（53.57%）
- lidar_dem_smrf.tif：190×196，float64，2 m，EPSG:3857；105.229–118.97 m，均值 112.722，Std 3.459；有效 25,280/37,240（67.88%）
- 两版网格差 1 列；均值不可直接比较“谁更准”；SMRF 可能把水体/低矮地物误判为地面，主 DEM 仍用 lidar_dem.tif

## 步骤 4 重投影验证 3857 陷阱

- gdalwarp -t_srs EPSG:32618 -tr 2 2 → outputs/lidar_dem_32618.tif：152×156，2 m，EPSG:32618；有效 11,895/23,712（50.16%），均值 114.033 m
- 文案记 11,894 有效像元；本机实测 11,895（差 1 像元，边界重采样差异），占比同为 50.16%
- 样区中心约 39.6139°N：3857 比例因子约 1.2981，2 m 像元对应地面约 1.54 m；在 3857 上量 100 m 对应地面约 77.17 m

## 步骤 5 SMRF 分类与 DEM 生成（本机 PDAL 实跑）

- 参数：{'scalar': 1.25, 'slope': 0.15, 'threshold': 0.45, 'window': 18.0, 'cell': 1.0}；输入 lidar_plot_raw.laz（分类全 0）→ filters.expression → filters.smrf → Classification==2 → writers.gdal（idw，2 m，radius 4）
- 实跑结果：executed=True，耗时 3.54 s；重分类地面点 297984（README 记录 290,073，差 7911）；Z [104.16, 119.0]，均值 111.65 m
- 重建 DEM：[190, 196]，均值 112.708 m，有效 68.02%；与提供对照 DEM 共同有效 25280 像元，均值差 -0.0228 m，RMSE 0.1223 m，最大绝对差 3.232 m
- 说明：原稿将 SMRF 全流程标为“环境前提/需预演、未在本机完整实测”；本示例在 PDAL 2.10 上补做本机实测并如实报告与 README 口径的差异（地面点数、网格原点差约 0.73 m），不把重建 DEM 当唯一正确，主 DEM 仍以 lidar_dem.tif 为准

## 步骤 6 环境前提与替代方案

- 未在本机实测：QGIS / CloudCompare 点云可视化（本机未安装/未实跑；用真实点云统计与渲染替代）
- 本机已实测：pdal info/translate、pandas 分类与 Z 统计、gdalinfo/DEM 统计、gdalwarp 32618 重投影、SMRF 全流程（PDAL 2.10）
- 对照 DEM：成都 1640×1290，483.364–544.958 m，均值 508.864 m；都江堰 1550×1463，839.505–2862.285 m，均值 1539.312 m（均非马里兰 LiDAR、非成都 LiDAR）
