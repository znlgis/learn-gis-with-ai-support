# 跟着 AI 学 GIS · 实验数据包与课程示例

《跟着AI学GIS：两季50集两年方案》配套的公开教学仓库（`learn-gis-with-ai-support`），由两部分组成：
`数据/` 实验数据包（课程统一使用的真实教学数据）与 `示例/` 两季 50 集可运行示例（每集一个目录，读取 `数据/` 产出真实结果）。

- **数据版本**：1.1（2026-12-27 采集并裁剪为教学小样本）
- **数据规模**：11 个数据专题、123 个登记文件、约 198 MB
- **示例规模**：50 集（第一季 1-01~1-25、第二季 2-01~2-25）、1,114 个文件、约 110 MB；每集含 `run.py` 一键复现入口、`meta.json` 元数据与 `outputs/` 真实运行产物（首次实测 2026-12-30，复审 2026-12-31）
- **原则**：公开可追溯、逐项披露许可、一数多用、小体量易分发；不含任何未公开或商业数据

## 快速入口

| 想找什么 | 看这里 |
|---|---|
| 50 集示例索引、每集入口与实测状态 | [示例/README.md](示例/README.md) |
| 示例编写契约、公共工具与集数清单 | [示例/_shared/AUTHORING_SPEC.md](示例/_shared/AUTHORING_SPEC.md) · [示例/_shared/episodes_manifest.json](示例/_shared/episodes_manifest.json) |
| 示例 Python 依赖清单 | [示例/requirements.txt](示例/requirements.txt) |
| 数据包总说明、设计原则、关键约定 | [数据/README.md](数据/README.md) |
| 每集用哪些数据（50 集对照表） | [数据/按集索引.md](数据/按集索引.md) · [数据/按集索引.csv](数据/按集索引.csv) |
| 字段、波段、CRS、计算公式 | [数据/数据字典.md](数据/数据字典.md) |
| 文件级来源 URL、字节数、SHA-256、许可 | [数据/MANIFEST.csv](数据/MANIFEST.csv) |
| 原始许可与署名原文 | [数据/许可/](数据/许可/) |
| 各目录的字段、处理步骤与限制 | 各数据目录内的 `README.md` |

## 仓库结构

```text
.
├── README.md                  # 本文件
├── LICENSE                    # MIT（适用于仓库文档/代码，数据另按原许可）
├── 数据/                      # 实验数据包（约 198 MB、123 个登记文件）
│   ├── README.md              # 数据包总说明（先读这个）
│   ├── 按集索引.md / .csv     # 第一季 1-01~1-25、第二季 2-01~2-25 数据对照
│   ├── 数据字典.md            # 图层/字段/波段/CRS/公式速查
│   ├── MANIFEST.csv           # 文件级清单：来源、许可、SHA-256
│   ├── 许可/                  # 13 份原始许可/署名说明
│   ├── 01_全球底图/           # Natural Earth 110m
│   ├── 02_城市OSM/            # 成都 OSM 矢量 + qc_exercise 脏数据练习
│   ├── 03_遥感影像/           # Sentinel-2 L2A 多波段 + 2019–2023 NDVI 时序
│   ├── 04_DEM与地形/          # 成都/都江堰 DEM、坡度、山体阴影、样点
│   ├── 05_土地覆盖/           # ESA WorldCover 2021 成都
│   ├── 06_点云与无人机/       # 18 张无人机影像 + LiDAR 点云与 DEM
│   ├── 07_测量控制点/         # NGS 控制点 681 个（华盛顿特区）
│   ├── 08_夜间灯光与热红外/   # VIIRS 夜光 + Landsat 9 地表亮度温度
│   ├── 09_社会经济统计/       # GeoDa Columbus 49 街区
│   ├── 10_三维/               # 3D Tiles 样例、glTF、校园建筑面
│   ├── 11_地震事件/           # USGS 2015–2024 M≥4.5 地震目录 66,453 条
│   ├── _staging/              # 加工元数据（非教学数据）
│   └── _unused/               # 已弃用数据存档（不进 MANIFEST，不用于课程）
└── 示例/                      # 两季 50 集可运行示例（约 110 MB、1,114 个文件）
    ├── README.md              # 50 集示例索引（由 build_index.py 自动生成）
    ├── requirements.txt       # 示例 Python 依赖清单
    ├── run_all.py             # 批量运行入口（--jobs / --season / --ep）
    ├── verify_examples.py     # 结构 / 元数据 / 产物校验
    ├── build_index.py         # 重新生成示例索引 README
    ├── _shared/               # demo_utils.py、AUTHORING_SPEC.md、episodes_manifest.json
    ├── 第一季/1-01 … 1-25/    # 每集：README.md + run.py + meta.json + outputs/
    └── 第二季/2-01 … 2-25/    # 部分集附带 site/、app/、pipeline/、sql/、config/、tests/
```

## 数据总览

| 目录 | 主要内容 | 主要服务集数 | 来源与许可 |
|---|---|---|---|
| 01_全球底图 | `natural_earth_110m.gpkg`（land / places / rivers / lakes） | 1-01, 1-02, 1-10, 1-13 | Natural Earth，公有领域 |
| 02_城市OSM | `chengdu_osm.gpkg`（roads / parks / pois / water / hospitals / universities）及 GeoJSON | 1-03, 1-06, 1-07, 1-10~1-12, 1-14, 2-02, 2-03, 2-05, 2-16~2-22, 2-24 | OpenStreetMap，ODbL 1.0 |
| 02_城市OSM/qc_exercise | `parks_clean.geojson` / `parks_dirty.geojson` / `answer_key.csv` | 1-03 | 由 OSM 公园派生，ODbL |
| 03_遥感影像 | Sentinel-2 L2A 2023-09-03 多波段（B02/B03/B04/B08/B11/B12/SCL/TCI/堆栈） | 1-04, 1-15, 1-20~1-23, 2-01 | Copernicus Sentinel-2 L2A，免费开放 |
| 03_遥感影像 | `ndvi_2019_2023_stack.tif` / 年度 NDVI / 5 年中值 | 1-24, 2-13 | 同上，2019–2023 年度低云场景派生 |
| 04_DEM与地形 | 成都与都江堰 DEM、坡度、山体阴影、`dem_sample_points.csv` | 1-08, 2-03, 2-08~2-10, 2-14 | Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0） |
| 05_土地覆盖 | `worldcover_2021_chengdu.tif` | 1-23, 2-10, 2-11 | ESA WorldCover（CC BY 4.0） |
| 06_点云与无人机 | Brighton Beach 18 张无人机影像；`lidar_plot.laz` 等 LiDAR 点云与 DEM | 1-17~1-19, 2-23 | 无人机：BSD-2-Clause 仓库（图片未单列许可）；LiDAR：USGS 3DEP 公有领域 |
| 07_测量控制点 | `control_points.gpkg` / `.csv`（华盛顿市中心 681 点） | 1-16 | NOAA/NGS，公有领域 / CC0 |
| 08_夜间灯光与热红外 | `chengdu_viirs_nightlight.tif`；Landsat 9 `ST_B10` 等 | 1-25, 2-24 | VNL V2 2023（CC BY 4.0）；USGS Landsat 9，公有领域 |
| 09_社会经济统计 | `columbus_neighborhoods.gpkg` / `.geojson` / `.csv`（49 街区） | 1-05, 1-09, 2-04, 2-06, 2-07, 2-12, 2-14 | GeoDa Data & Lab，教学研究免费使用（引用 Anselin 1988） |
| 10_三维 | `3d_tiles_sample/`、`gltf/`、`campus_buildings.geojson`（1,097 栋） | 2-23 | CesiumGS 3D Tiles Samples（CC0）；Box CC BY 4.0、Duck SCEA 1.0；OSM ODbL |
| 11_地震事件 | `usgs_earthquakes_2015_2024_m45.gpkg` / `.csv`（66,453 条） | 1-06, 2-05, 2-16, 2-18, 2-20, 2-24 | USGS 地震目录，公有领域 |

> 文件级字节数、SHA-256 与许可链接以 [数据/MANIFEST.csv](数据/MANIFEST.csv) 为准。

## 课程示例总览

`示例/` 是两季 50 集视频文案的配套示例集：每集一个独立目录，按该集文案的**演示步骤 / 本期数据与许可 / 作业与验收 / AI 翻车现场**生成可运行、可复现的示例或 Demo，统一读取 `数据/` 中的真实数据，运行产物写入各集 `outputs/`。完整逐集索引（主题、示例内容、入口、实测状态）见 [示例/README.md](示例/README.md)。

- **组织方式**：`第一季/1-01 … 1-25`、`第二季/2-01 … 2-25`；每集含 `README.md`（步骤对照、实测结果、许可与边界）、`run.py`（一键复现入口）、`meta.json`（结构化元数据）、`outputs/`（真实运行产物）；按需附带 `site/`、`app/`、`pipeline/`、`sql/`、`config/`、`tests/`。
- **覆盖主题**：数据质检与坐标系投影、PostGIS / DuckDB 空间 SQL、缓冲与矢量分析、DEM 与流域、空间统计与不确定性、专题制图、WebGIS（Leaflet / MapLibre）、GeoServer 服务与 MVT 瓦片、COG + STAC、Sentinel-2 指数与预处理、无人机摄影测量、LiDAR 点云、夜光与热红外、Cesium 三维、API / 测试 / Docker、部署运维、行业应用与结营作品集等。
- **实测口径**：全部 50 集已在本机实测（首次实测 2026-12-30，复审更新 2026-12-31），关键数字写入各集 `outputs/summary.json`；外部服务类集（PostGIS、GeoServer、ODM、Docker、Cesium 等）本机不可用时均提供**本地等价实现 + 预演配置**，并在 `meta.json.unverified_external` 与各集 README 中如实标注。
- **工程工具**：`示例/_shared/AUTHORING_SPEC.md` 为编写契约，`episodes_manifest.json` 为集数清单，`demo_utils.py` 为公共工具；`verify_examples.py` 校验结构 / 元数据 / 产物，`run_all.py` 批量重跑，`build_index.py` 重新生成示例索引。

## 快速运行示例

```powershell
# 仓库根目录执行（先 pip install -r 示例/requirements.txt，环境要求见 示例/README.md）
python 示例/第一季/1-01/run.py              # 运行某一集
python 示例/verify_examples.py              # 校验全部 50 集结构、元数据与产物
python 示例/run_all.py --jobs 4             # 重新运行全部 50 集（可 --season / --ep 限定）
python 示例/build_index.py                  # 更新示例后重新生成 示例/README.md 索引
```

## 关键约定与使用提醒

- **主要研究区**：成都遥感 AOI 约 103.88°E–104.05°E、30.61°N–30.725°N，统一投影 EPSG:32648、10 m 网格；成都 OSM AOI 约 103.99°E–104.13°E、30.60°N–30.74°N。
- **Sentinel-2 像元值**：UInt16 地表反射率，实际反射率 = DN × 0.0001；0 为 NoData；NDVI 已按 SCL 去云（0/1/3/8/9/10 置 -9999）。
- **NDVI 年度时序**：每年为 7–9 月单景，已去云，但仍受物候与残余薄云影响；“单景年度对比”不能当作严格变化检测。
- **Columbus 数据**：源坐标为局部平面坐标，**不是经纬度**，只用于统计/回归，禁止用来画位置图；派生列 `cx_m` / `cy_m` / `area_km2` 无真实物理意义，不得用于距离、面积或质心计算。
- **夜光**：VNL V2 2023 年均夜光，原生分辨率约 500 m，不能声称 120 m。
- **热红外**：Landsat 9 `ST_B10` 是地表亮度温度（K，`K = DN × 0.00341802 + 149`），未做发射率校正，不是通常所说的 LST。
- **DEM**：SRTMGL1 重采样到 10 m，垂直精度约 ±10 m，仅用于教学，不得用于工程测量。
- **控制点**：NGS 控制点位于华盛顿特区（NAD83/NAVD88），不是成都本地控制点。
- **无人机与 LiDAR**：无人机为 Brighton Beach 18 张（1600×900，无 GCP/RTK）；LiDAR 为 USGS 3DEP 美国马里兰小块（782,682 点，EPSG:3857），主 DEM 用 `lidar_dem.tif`，SMRF 版仅作对照。
- **已弃用数据**：IO LULC 2018/2023 裁剪结果经交叉核对失真，已移入 `数据/_unused/` 存档，不进 MANIFEST，不用于任何课程演示。
- **三维**：校园建筑为 1,097 栋 OSM 二维面，仅 151 栋有名称、20 栋有层数、无 height，挤出高度为估算，非实景三维/BIM。
- **地图合规**：不使用未审图的国界/行政区划图层；全球底图不含国界，中国案例只展示成都局部，正式发布须按《地图管理条例》履行审核。

## 快速验证数据

```powershell
# 环境：GDAL 3.13+、Python 3.12（geopandas/shapely/pyogrio/osgeo）、PDAL 2.10+
ogrinfo -so 数据/02_城市OSM/chengdu_osm.gpkg roads
gdalinfo -stats 数据/03_遥感影像/s2_l2a_20230903_stack.tif
ogrinfo -so 数据/09_社会经济统计/columbus_neighborhoods.gpkg columbus
gdalinfo -stats 数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif
```

## 许可与署名

- 仓库文档与代码（含 `示例/` 的 Python / JS / SQL / HTML 脚本）采用 [MIT License](LICENSE)。
- `示例/*/outputs/` 为运行 `数据/` 后生成的产物：图片、CSV、GeoTIFF、报告等若包含或派生自原始数据，其许可仍随原数据，不受 MIT 约束。
- **数据文件不适用 MIT**，各自沿用原始来源许可（公有领域 / CC0 / CC BY 4.0 / ODbL 1.0 / Copernicus 与 USGS 开放许可等），逐文件记录见 [数据/MANIFEST.csv](数据/MANIFEST.csv)，原文见 [数据/许可/](数据/许可/)。
- 两处需注意的许可边界：
  - Brighton Beach 18 张无人机影像来自 BSD-2-Clause 仓库，但图片本身未单独声明许可，仅作公开教学样例，商业再分发前需联系原作者确认。
  - GeoDa Columbus 街区数据为教学研究免费使用的示例数据（引用 Anselin 1988），无标准开源许可原文，商用需另行确认。
- 公开截图、回放、切片须注明数据来源与许可，不得去除 OSM、Copernicus、CC BY 等署名。
- 所有分析结论仅用于教学演示，不构成规划、灾害、测绘或投资依据。
