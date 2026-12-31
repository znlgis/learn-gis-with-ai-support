# 1-13 数据交付包审计报告

> 本报告由 `示例/第一季/1-13/run.py` 对课程 `数据/` 只读审计自动生成；数字与 `outputs/summary.json`、`outputs/manifest_issues.json` 一致。

## 1. 目录树与命名规范

- 主题数据目录 11 个：01_全球底图、02_城市OSM、03_遥感影像、04_DEM与地形、05_土地覆盖、06_点云与无人机、07_测量控制点、08_夜间灯光与热红外、09_社会经济统计、10_三维、11_地震事件；另有 `_staging/`（过程元数据）、`_unused/`（弃用数据）与 `许可/`。
- 各目录清点见 `outputs/directory_inventory.csv`；命名约定：`<序号>_<主题>/`，弃用文件加 `_UNUSED` 后缀并移入 `_unused/`；派生结果不写回 `数据/`。

## 2. MANIFEST.csv

- 123 条记录、21 个 dataset_id、11 列（utf-8-sig 读取），登记字节合计 **206,653,841 B**（文案所记 206,653,218 B，当前多 623 B，以当前清单为准）。
- 登记文件缺失 0、字节不符 0、SHA-256 全量 123 条校验失败 0；逐条见 `outputs/manifest_records_audit.csv`。
- 必含字段核对：file_path、bytes、sha256、source、license、crs_or_space 均存在且非空。
- 磁盘（排除 .aux.xml 缓存）139 个文件；未登记 16 个：MANIFEST.csv 自身、按集索引 csv/md、_staging 10 个、_unused 3 个；.aux.xml 缓存 20 个另计。

## 3. 抽检 CRS、字段、要素数

| 数据 | 类型 | 要素/像元 | CRS 证据 | 可制图 |
|---|---|---|---|---|
| chengdu_osm.gpkg:roads | vector | 7685 | EPSG:4326：范围 [103.976, 30.607, 104.14, 30.755] | 是 |
| chengdu_osm.gpkg:parks | vector | 352 | EPSG:4326：范围 [103.981, 30.594, 104.134, 30.748] | 是 |
| chengdu_osm.gpkg:pois | vector | 6942 | EPSG:4326：范围 [103.989, 30.599, 104.131, 30.741] | 是 |
| chengdu_osm.gpkg:water | vector | 160 | EPSG:4326：范围 [103.99, 30.591, 104.151, 30.763] | 是 |
| chengdu_osm.gpkg:hospitals | vector | 129 | EPSG:4326：范围 [103.95, 30.58, 104.169, 30.759] | 是 |
| chengdu_osm.gpkg:universities | vector | 37 | EPSG:4326：范围 [103.943, 30.581, 104.2, 30.774] | 是 |
| columbus_neighborhoods.gpkg:columbus | vector | 49 | EPSG:4326：范围 X 5.8749–11.2874、Y 10.7886–14.7424，非经纬度 | 否 |
| natural_earth_110m.gpkg | vector | 407 | EPSG:4326：layers={'land': 127, 'places': 243, 'rivers': 13, 'lakes': 24} | 是 |
| s2_l2a_20230903_stack.tif | raster | 1640×1290 px × 6 | EPSG:32648（WGS 84 / UTM zone 48N）：size=[1640, 1290], bands=6, geoTransform=[392642.0278395305, 10.0, 0.0, 3399661.1896178434, 0.0, -10.0] | 是 |
| dem_chengdu_30m.tif | raster | 1640×1290 px × 1 | EPSG:32648：size=[1640, 1290], bands=1, geoTransform=[392642.0278395305, 10.0, 0.0, 3399661.1896178434, 0.0, -10.0] | 是 |
| worldcover_2021_chengdu.tif | raster | 1640×1290 px × 1 | EPSG:32648：size=[1640, 1290], bands=1, geoTransform=[392642.0278395305, 10.0, 0.0, 3399661.1896178434, 0.0, -10.0] | 是 |

- `chengdu_osm.gpkg` 六层：roads 7685、parks 352、pois 6942、water 160、hospitals 129、universities 37；parks 字段含 name/leisure/access/opening_hours/area_m2（GPKG 中 352 个 MultiPolygon；GeoJSON 副本为 345 Polygon + 7 MultiPolygon）。
- `columbus_neighborhoods.gpkg`：49 个面、标 EPSG:4326、实际范围 X 5.8749–11.2874 / Y 10.7886–14.7424，**局部平面坐标，不可作位置图**；`area_km2` 不作真实面积。
- `s2_l2a_20230903_stack.tif`：1640×1290、6 波段、EPSG:32648（WGS 84 / UTM 48N）、10 m、UInt16，反射率 = DN × 0.0001，0 为 NoData。

## 4. GeoParquet 导出

- `ogr2ogr -f Parquet outputs/parks.geoparquet 数据/02_城市OSM/parks.geojson -lco GEOMETRY_ENCODING=WKB`。
- 源 `parks.geojson` 195,326 B → `parks.geoparquet` **95,773 B**（95.8 KB，约 2.04× 压缩）；保留 352 行与全部属性列、`geometry`/`geometry_bbox`。
- DuckDB `read_parquet` 计数 **352** 行；`geo` 键元数据版本 1.1.0、WKB 编码与 bbox 保留。`ST_Read` 读取结果：失败（本机 DuckDB 的 GDAL 子集未带 Parquet 驱动；改用 read_parquet 或 ogrinfo）。

## 5. 许可与署名

- 主要许可：ODbL 1.0（OSM，11 条）、Copernicus Sentinel Data Licence（15 条）、Public domain（USGS，14 条）、CC0 1.0（8 条）、CC BY 4.0（Mapzen/SRTM 7 条）；`数据/许可/` 13 个说明/原文文件。
- OSM 必须署名 © OpenStreetMap contributors 并遵守 ODbL 1.0，不得写成 CC0；Brighton Beach 无人机样例为 BSD-2-Clause（图像未单列许可）；GeoDa Columbus 教学研究使用并引用 Anselin (1988)。
- 逐条许可见 `source`/`license` 列（`MANIFEST.csv`）与 `outputs/crs_register.csv` 说明。

## 6. AI 数据字典审计（抽 7 条）

| 编号 | AI 说法 | 判定 | 证据与纠正 |
|---|---|---|---|
| D1 | Columbus 文件标注 EPSG:4326，可直接叠加底图制作位置图。 | 错误 | 实际范围 X 5.8749–11.2874、Y 10.7886–14.7424，为局部平面坐标；只能用于教学统计。 → 数据字典标注：EPSG:4326 标签不成立于制图用途，仅作局部坐标，不可作位置图。 |
| D2 | OSM 数据是 CC0/公有领域，可自由使用无需署名。 | 错误 | MANIFEST 中 osm_chengdu 的 license=ODbL 1.0（11 条 ODbL 记录），数据/许可/OSM_ODbL_notice.txt 明确署名要求。 → OSM 为 ODbL 1.0，须署名 © OpenStreetMap contributors 并遵守 share-alike。 |
| D3 | parks 图层为 352 个 Polygon。 | 不准确 | GPKG 中 parks 为 352 个 MultiPolygon；GeoJSON 副本为 {'Polygon': 345, 'MultiPolygon': 7}（Polygon 345 + MultiPolygon 7），同一数据在两种格式下几何类型不同。 → 写为“352 个面（GPKG：MultiPolygon×352；GeoJSON：Polygon 345 + MultiPolygon 7）”。 |
| D4 | S2 堆栈是 1640×1290、EPSG:32648、6 波段、10 m；反射率 = DN × 0.0001。 | 正确（元数据可复核） | gdalinfo：size=[1640, 1290]、bands=6、WKT 含 WGS 84 / UTM zone 48N、geoTransform=[392642.0278395305, 10.0, 0.0, 3399661.1896178434, 0.0, -10.0]；反射率换算来自 数据/03_遥感影像/README.md。 → 保留；补一句“0 为 NoData”。 |
| D5 | Columbus 的 area_km2 字段是街区真实面积，可直接用于计算密度。 | 错误 | 数据为局部坐标，area_km2/cx_m/cy_m 系误投影派生，无真实物理意义；数据说明与许可均注明不可当真实面积/距离。 → 数据字典标注“不可用于真实面积/距离计算”。 |
| D6 | 数据目录里的 IO LULC 2018/2023 可以直接作为成都土地覆盖数据分析。 | 错误 | 两份 IO LULC 位于 数据/_unused/，文件名带 _UNUSED，且不在 MANIFEST 的 123 条登记中；交叉核对类别明显失真。 → 不进 MANIFEST、不进交付包；土地覆盖用 ESA WorldCover 2021。 |
| D7 | 成都道路全量是 2081 条。 | 错误（混淆图层） | chengdu_osm.gpkg 的 roads=7685 条；roads_major.geojson 为 2081 条（另含 link 道路）。 → 明确写出“roads 7685 条；roads_major 2081 条（主次干道及 link）”。 |

## 7. 边界与未纳入项

- `.aux.xml` 是 GDAL 访问栅格时生成的缓存（本机并行测试期间存在），不属于课程交付物，审计时排除且未删除。
- `_unused/` 的 IO LULC 2018/2023 已弃用，不进 MANIFEST、不进交付包。
- 本示例只读审计课程数据；作业可替换为自己的 10 个文件，按 `outputs/manifest_issues.json` 的检查项复用审计脚本逻辑。
