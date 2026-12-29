# 09_社会经济统计 数据说明（GeoDa Columbus 街区数据）

- **文件**：columbus_neighborhoods.gpkg（图层 columbus，49 个 Polygon）、columbus_neighborhoods.geojson、columbus_neighborhoods.csv。
- **来源**：GeoDa Data & Lab 的 Columbus neighborhood crime 数据集，俄亥俄州哥伦布市 49 个街区，1980 年普查/犯罪统计口径；https://geodacenter.github.io/data-and-lab//data/columbus.zip；教学研究免费使用，引用 Anselin (1988) Spatial Econometrics: Methods and Models。
- **字段**：NEIG 邻域编号、HOVAL 房价（千美元，均值 38.44）、INC 收入（千美元，均值 14.37）、CRIME 犯罪率（每千人入室盗窃+车辆盗窃，均值 35.13）、OPEN、PLUMB、DISCBD 等；附加列 cx_m/cy_m/area_km2 为误投影派生结果（无真实物理意义，见下条警告，不要当作米制质心坐标或面积使用）。
- **重要限制**：源数据 .prj 标为 WGS84，但坐标数值实际为局部平面坐标（约 5.9–14.7）；本包保留该局部坐标性质，**不可**当作真实经纬度在底图上落位，只用于 Moran's I、LISA、GWR、空间回归等基于邻接/距离的统计演示。1-05 专题制图不要用本数据做位置图。
- **附加列警告（`cx_m`/`cy_m`/`area_km2`）**：这三列是把局部坐标直接当作 EPSG:4326 经纬度再投影到 EPSG:32617 算出的，实测 `cx_m` 约 13,564,286–15,158,545 m、`area_km2` 约 7,298–168,267 km²（均值约 43,563 km²），**无真实物理意义，不得用于面积、距离或质心计算**，仅保留以兼容字段；请用源变量 X/Y、DISCBD、HOVAL 等或邻接权重矩阵。
- **许可文本**：数据/许可/GeoDa_Columbus_notice.txt。
