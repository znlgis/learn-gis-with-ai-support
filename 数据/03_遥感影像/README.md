# 03_遥感影像 数据说明（Sentinel-2 L2A）

- **来源**：Copernicus Sentinel-2 L2A，Element84 Earth Search（https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a），AWS Open Data COG；许可见 许可/Copernicus_Sentinel_license.txt。
- **主场景**：S2A_48RUU_20230903_1_L2A，2023-09-03，云量 0.87%。AOI：103.88–104.05°E，30.61–30.725°N；EPSG:32648（UTM 48N）；10 m；1640×1290。
- **文件**：
  - s2_l2a_20230903_stack.tif：6 波段 B02/B03/B04/B08/B11/B12（10m 对齐），UInt16 地表反射率，实际值 = DN × 0.0001；0 为 NoData；25MB COG。
  - s2_S2A_20230903_B02/B03/B04/B08/B11/B12.tif：单波段裁剪（B11/B12 原生 20m）；SCL.tif（场景分类）；TCI.tif（真彩色 3 波段）。
  - ndvi_2019_103.92.tif … ndvi_2023_103.92.tif：年度 NDVI（Float32，10m，EPSG:32648，-9999=NoData/云）；AOI 103.92–104.04°E，30.62–30.71°N。
  - ndvi_2019_2023_stack.tif：5 波段年度 NDVI 堆栈（Band1–5 = 2019–2023）；ndvi_2019_2023_median.tif：像元中值。
- **年度 NDVI 关键统计**（SCL 去云，0/1/3/8/9/10 置 -9999）：
  | 年份 | 场景 | 日期 | 场景云量% | AOI 有效像元% | 有效像元均值 NDVI |
  |---|---|---|---|---|---|
  | 2019 | S2B_48RUU_20190823_0_L2A | 08-23 | 21.0 | 100.0 | 0.387 |
  | 2020 | S2B_48RUU_20200827_0_L2A | 08-27 | 3.0 | 98.9 | 0.330 |
  | 2021 | S2B_48RUU_20210928_0_L2A | 09-28 | 6.9 | 96.9 | 0.368 |
  | 2022 | S2B_48RUU_20220708_0_L2A | 07-08 | 3.5 | 100.0 | 0.342 |
  | 2023 | S2A_48RUU_20230903_1_L2A | 09-03 | 0.87 | 92.7 | 0.406 |
- **用法提醒**：L2A 已做地表反射率与大气校正产品处理；年度 NDVI 是单景（7–9 月）值，受物候、残余薄云/阴影影响，不能直接当作严格变化检测。SCL 编码：4 植被、5 裸地、6 水体、7 未分类、8 云中、9 云影、10 卷云、11 雪/冰。NDVI=(B08-B04)/(B08+B04)，DN=0 需先置 NoData，不能直接参与除法。
- **加工脚本**：scripts/core/build_imagery.py、build_s2_ts_finish.py；元数据：数据/_staging/core_imagery_meta.json。
