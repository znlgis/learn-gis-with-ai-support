# 11_地震事件 数据说明（USGS 地震目录 2015–2024，M≥4.5）

- **文件**：usgs_earthquakes_2015_2024_m45.gpkg（图层 earthquakes，66,453 点，EPSG:4326）与同名 CSV（7.4MB）。
- **来源**：USGS Earthquake Catalog（ANSS ComCat）公有领域数据；因本机访问 USGS/Census 等政府站点 TLS 失败，使用 GitHub 镜像 nadeeshafdo/SeismicDataWorldwide（MIT）中的 query_M4.5+_2000-2024.csv 并按时间筛选（https://github.com/nadeeshafdo/SeismicDataWorldwide）。
- **筛选**：2015-01-01 至 2024-12-31；magnitude ≥ 4.5；type=earthquake；去重（event_id）。共 66,453 条，mag 4.5–8.3。
- **字段**：event_id、time_utc（UTC，YYYY-MM-DDTHH:MM:SSZ）、year、lat、lon、depth_km、mag、mag_type、place、status、net。
- **年份分布**：2015 7121；2016 7423；2017 6356；2018 7484；2019 7188；2020 6493；2021 8936；2022 7765；2023 7546；2024 141（镜像抓取时点仅覆盖 2024 年初，不代表完整 2024 年，做年度比较时必须剔除或说明）。
- **坐标**：WGS84（EPSG:4326）；深度 km；用于 PostGIS 索引/KNN、MVT 矢量瓦片、空间 SQL、灾害案例等。
- **加工脚本**：scripts/core/build_vectors.py；许可见 数据/许可/USGS_earthquake_notice.txt。
