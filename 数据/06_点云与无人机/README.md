# 06_点云与无人机 数据说明

> 用于 1-17 摄影测量、1-18 无人机航测、1-19 LiDAR 点云、2-23 点云展示。全部为真实公开数据的小体量教学样本；两类数据均**不是成都本地数据**。

## 一、无人机影像（Brighton Beach 18 张，1600×900）

- **来源**：pierotofy/drone_dataset_brighton_beach（https://github.com/pierotofy/drone_dataset_brighton_beach），OpenDroneMap 社区公开样例；18 张 `DJI_0018.JPG`–`DJI_0035.JPG` 为原仓库 `images/` 中的连续子集，等比缩至 **1600×900**（JPEG q88），保留 EXIF。
- **位置与重叠**：EXIF GPS 约 46.8423–46.8430°N、-91.9946–-91.9935°W（美国明尼苏达州 Duluth 附近），高度约 198m，相机 DJI FC300S；相邻照片有较高重叠，可用于讲“重叠度—立体像对—空三连接点”，但**只是 18 张子集、无 GCP/RTK**，不能承诺 ODM 一次重建出高精度完整正射/DSM。
- **文件**：`images/DJI_0018.JPG` … `DJI_0035.JPG`（共 18 张，约 10.3MB）；`image_inventory.csv`（filename, width, height, lat, lon, alt_m, gps_ok, sha256, bytes）；`LICENSE_brighton_beach_BSD-2-Clause.txt`。
- **许可（重要）**：原仓库 `LICENSE` 为 **BSD 2-Clause License**（Copyright (c) 2017, Piero Toffanin），本包保存原文。该许可覆盖仓库中的软件/文档；**原仓库未对图片单独声明许可**，课程按公开教学样例使用并保留署名与来源，不声称图片为 CC0 或公有领域。若用于商业再分发，请先联系原作者确认图片授权。
- **用途**：1-17 用 2–3 张相邻照片讲立体像对、基高比、航向/旁向重叠；1-18 用 18 张跑最小 ODM 演示。两者都必须说明“课程样例是 18 张缩采样、无 GCP/RTK”，不得写成 77 张全量或已生成正射。
- **ODM 命令示例（需 Docker，本机未装，录制前预演/录屏）**：
  ```powershell
  docker run --rm -v "$($PWD.Path)/数据/06_点云与无人机:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --dsm --orthophoto-resolution 5 --feature-quality medium --max-concurrency 4
  ```
  说明：ODM 的 `--project-path` 指向“项目根”（其下每个数据集一个子目录，默认数据集名 `code`），位置参数 `brighton` 才是数据集名；每个数据集目录下需有 `images/`。本目录挂载为 `/datasets/brighton`，其中已有 `images/`，因此 `--project-path /datasets brighton` 可直接运行；输出在挂载目录的 `odm_orthophoto/odm_orthophoto.tif`、`odm_dem/dsm.tif`、`odm_dem/dtm.tif` 等。若运行失败，通常是 18 张子集覆盖不足/无 GCP，可据此讨论航线与地面控制。

## 二、LiDAR 点云（USGS 3DEP 公开 EPT 小裁块，公有领域）

- **来源**：USGS 3DEP Lidar 公开 Entwine Point Tile，项目 `MD_PotomacP2_TB_2021`（美国马里兰州 Poolesville 附近，2021 年采集）；入口 `https://s3-us-west-2.amazonaws.com/usgs-lidar-public/MD_PotomacP2_TB_2021/ept.json`。USGS 数据为公有领域（许可链接见 `数据/MANIFEST.csv`；`数据/许可/` 未单列 LiDAR 专文）。**这是美国样例，不是成都数据**。
- **范围与点数**：LAZ 裁切框约 390m × 390m（EPSG:3857，X -8,675,299.26 至 -8,674,919.30，Y 4,809,803.70 至 4,810,193.70），实际地面覆盖约 293m × 300m；**782,682 点**；Z 104.16–294.72m；WGS84 外接框约 -77.9315–-77.9281°E，39.6126–39.6153°N。
- **文件**：
- lidar_plot.laz（5.21MB）：原始分类保留（LAS 1.4，点格式 7，含 RGB；PDAL 实测分类：class 1 未分类 427,369、class 2 地面 147,800、class 7 低点/噪点（ASPRS low point, noise）46,130、class 8 模型键点 1,248、class 9 水体 156,925、class 10 铁路 647、class 13 路面 2,250、class 18 建筑 313，合计 782,682）。
  - `lidar_plot_raw.laz`（5.13MB）：Classification 全部清零（直方图 {0:782682}），用于现场跑 SMRF 地面分类并对比。
  - `lidar_dem.tif`（146KB，191×196，Float64，EPSG:3857，2m 像元，NoData -9999，DEFLATE）：由原始 class 2 地面点（147,800 点）经 PDAL `writers.gdal`（idw，radius 4）生成，高程 108.85–118.78m，有效像元 53.6%。
  - `lidar_dem_smrf.tif`（182KB，190×196，Float64，2m，EPSG:3857，NoData -9999）：对原始点云重跑 PDAL `filters.smrf`（scalar 1.25, slope 0.15, threshold 0.45, window 18, cell 1.0）得到地面点 290,073 个（67.9% 覆盖），高程 105.23–118.97m；SMRF 可能把水体/低矮地物误判为地面，**建议只作对照，主 DEM 用 `lidar_dem.tif`**。
  - `image_inventory.csv`、`README.md`、许可文件。
- **CRS 提醒**：EPSG:3857（WGS 84 / Pseudo-Mercator），不是等距投影；面积/长度/坡度计算前应重投影到当地 UTM（本区约 EPSG:32618）；本包保留 EPT 原生坐标以便复现。
- **PDAL 处理命令（PDAL 2.10 已在本机验证）**：
  ```powershell
  pdal info --summary 数据/06_点云与无人机/lidar_plot.laz
  pdal info --summary 数据/06_点云与无人机/lidar_plot_raw.laz
  # 完整管线见 scripts/edge/drone_lidar_3d/01_ept_merge_crop.json、03_ground_dem_smrf.json、04_reset_classification.json
  ```
- **教学提醒**：SMRF 默认参数不是万能；分类前后对比要看地面点比例、DEM 差异和坡度变化；点云只覆盖小范围，不要外推到整个测区。

## 三、许可与复现

- 无人机：Brighton Beach 公开样例（pierotofy/drone_dataset_brighton_beach）；仓库 BSD-2-Clause，图片未单列许可（见上文）。
- LiDAR：USGS 3DEP，公有领域；PDAL 采集/处理脚本与节点清单见 `scripts/edge/drone_lidar_3d/`，元数据见 `数据/_staging/edge_drone_lidar_3d_meta.json`。
- 本目录没有成都本地无人机/LiDAR 数据；成都地形与遥感分别见 04、03 目录。
