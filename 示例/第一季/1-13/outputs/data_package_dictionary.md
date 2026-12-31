# 数据字典（1-13 抽检样本）

> 字段与 CRS 由 `ogrinfo`/GDAL 头部信息与 geopandas 读取核对；完整字段清单见 `outputs/dataset_fields.csv`。

| 数据 | 图层/栅格 | 规模 | CRS | 关键字段/波段 |
|---|---|---|---|---|
| chengdu_osm.gpkg | roads | 7685 | EPSG:4326 | osm_type, osm_id, name, highway, oneway, lanes, maxspeed, surface, bridge, tunnel |
| chengdu_osm.gpkg | parks | 352 | EPSG:4326 | osm_type, osm_id, name, leisure, access, opening_hours, area_m2 |
| chengdu_osm.gpkg | pois | 6942 | EPSG:4326 | osm_type, osm_id, name, amenity, tourism, shop, cuisine, healthcare |
| chengdu_osm.gpkg | water | 160 | EPSG:4326 | osm_type, osm_id, name, natural, waterway, water, area_m2 |
| chengdu_osm.gpkg | hospitals | 129 | EPSG:4326 | osm_type, osm_id, name, amenity, healthcare, emergency, area_m2 |
| chengdu_osm.gpkg | universities | 37 | EPSG:4326 | osm_type, osm_id, name, amenity, area_m2 |
| columbus_neighborhoods.gpkg | columbus | 49 | EPSG:4326（局部平面坐标） | AREA, PERIMETER, COLUMBUS_, COLUMBUS_I, POLYID, NEIG, HOVAL, INC, CRIME, OPEN, PLUMB, DISCBD, X, Y, NSA, NSB, EW, CP, THOUS, NEIGNO, cx_m, cy_m, area_km2 |
| natural_earth_110m.gpkg | land | 127 | EPSG:4326 | featurecla, scalerank, min_zoom |
| natural_earth_110m.gpkg | places | 243 | EPSG:4326 | name, pop_max, pop_min, adm0name, adm0_a3, featurecla, scalerank, min_zoom |
| natural_earth_110m.gpkg | rivers | 13 | EPSG:4326 | name, name_en, name_zh, featurecla, scalerank, min_zoom |
| natural_earth_110m.gpkg | lakes | 24 | EPSG:4326 | name, name_en, name_zh, featurecla, scalerank, min_zoom |
| s2_l2a_20230903_stack.tif | (raster) | 1640×1290 px | EPSG:32648 | , , , , ,  |
| dem_chengdu_30m.tif | (raster) | 1640×1290 px | EPSG:32648 |  |
| worldcover_2021_chengdu.tif | (raster) | 1640×1290 px | EPSG:32648 |  |

注：Columbus 为局部平面坐标；S2 波段为 B02/B03/B04/B08/B11/B12（B11/B12 原生 20 m 对齐到 10 m 网格）。
