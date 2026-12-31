# 1-14 DuckDB Spatial 实测结果

- DuckDB：2.0.1；spatial 扩展 loaded=True installed=True；geometry_always_xy = true
- 参考点：宽窄巷子 (104.051, 30.666)；天府广场 (104.066, 30.657)；距离均先投影到 EPSG:32648（UTM 48N）

## 步骤 2 图层与地震

| 图层 | 要素数 |
|---|---:|
| parks | 352 |
| hospitals | 129 |
| roads | 7685 |
| pois | 6942 |
| water | 160 |
| universities | 37 |

- 地震总数：66,453；时间范围 2015-01-01T05:01:10Z ~ 2024-01-08T20:48:42Z
- 分年：2015: 7,121，2016: 7,423，2017: 6,356，2018: 7,484，2019: 7,188，2020: 6,493，2021: 8,936，2022: 7,765，2023: 7,546，2024: 141

## 步骤 3 公园统计

- 公园 352 个；有名称 135 个；面积合计 13.445 km²（按 area_m2 字符串 CAST 为 DOUBLE）
- 面积 Top3：凤凰山公园 150.3 ha；百仁城市文化公园 112.6 ha；成都露天音乐公园 38.5 ha
- 面积 ≥ 1 km²：2 个 —— 凤凰山公园（1.503 km²）、百仁城市文化公园（1.126 km²）

## 步骤 4 距离与 DWithin

- 最近 3 家医院（m）：成都市妇女儿童中心医院实业街院区 362.0；成都军区联勤部机关医院 580.6；新世纪妇儿医院 646.9
- 最近 3 个公园（m）：人民公园 582.5；(未命名) 690.5；(未命名) 690.5
- 宽窄巷子 1 km 内公园：7 个（ST_DWithin，EPSG:32648 米制）
- 交叉验证：天府广场 1 km 内公园 12 个；最近医院 中山骨科医院 797.0 m

## 步骤 5 地震空间筛选

- 全球：66,453 条，震级 4.5–8.3，≥6 级 1,237 条，深度 <70 km 52,398 条
- 四川矩形（102.5–105.5°E, 29.5–32.0°N）：31 条
- 四川矩形 Top3：48 km W of Linqiong, China M5.8 (2022, 深度 12.0 km)；Western Sichuan, China M5.3 (2022, 深度 10.0 km)；49 km WNW of Jiangyou, China M5.3 (2020, 深度 10.0 km)
- 全球最大：48 km W of Illapel, Chile M8.3（2015-09-16T22:54:32Z，深度 22.44 km）

## 步骤 6 导出与边界

- outputs/parks_big.gpkg：读回 2 条 —— 凤凰山公园, 百仁城市文化公园
- outputs/parks.geoparquet：{'generated': True, 'tool': 'ogr2ogr -f Parquet -lco GEOMETRY_ENCODING=WKB', 'bytes': 95773, 'read_parquet_count': 352}
- 普通 Parquet 边界：DuckDB COPY ... (FORMAT PARQUET) 后用 ST_Read 读回报错：IO Error: Could not open GDAL dataset；不能当 GeoParquet 交付。

## 步骤 7 PostGIS 对照（环境前提，未在本机实跑）

- 本机无 Docker / PostgreSQL 服务端；sql/postgis_equivalent.sql 与 config/postgis_compose.yml 仅作为目标环境预演配置。
- 同题基准结果：parks 352、≥1 km² 公园 2 个、最近医院 362.0 m、1 km 内公园 7 个、四川矩形内 31 条。
