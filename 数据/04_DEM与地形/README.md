# 04_DEM与地形 数据说明（Mapzen Terrain Tiles / SRTMGL1）

- **来源**：Mapzen Terrain Tiles（AWS Open Data，s3://elevation-tiles-prod/skadi），底层 NASA/USGS SRTMGL1 1 arc-second（约 30m），CC BY 4.0（见 许可/Mapzen_SRTM_license.txt）。
- **文件**：
  - dem_chengdu_30m.tif：成都遥感 AOI（103.88–104.05°E，30.61–30.725°N），10m 重采样，EPSG:32648，Float32；高程 483.4–545.0m，均值 508.9m，1640×1290。
  - slope_chengdu.tif / hillshade_chengdu.tif：成都 AOI 坡度（度）/山体阴影。
  - dem_dujiangyan_30m.tif：都江堰龙门山小流域（103.32–103.48°E，30.84–30.97°N），10m，EPSG:32648；高程 839.5–2862.3m，均值 1539.3m，1550×1463。
  - slope_dujiangyan.tif：小流域坡度（度）。
  - dem_sample_points.csv：成都 DEM 上随机抽取的 90 个点（sample_id、lon、lat、x_utm48n、y_utm48n、elev_m 491.24–532.00m），用于克里金/插值演示。
- **用法提醒**：10m 为从约 30m SRTM 重采样，并不新增真实细节；SRTM 垂直精度约 ±10m，仅用于教学；高程基准为数据源发布值（EGM96 等），不做工程测量。成都 AOI 地势平缓（高差约 62m），讲坡度/适宜性需如实说明；小流域区高差约 2023m，适合讲地形/流域。
- **加工脚本**：scripts/core/build_dem.py；元数据：数据/_staging/core_dem_meta.json。
