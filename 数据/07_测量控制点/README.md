# 07 测量控制点（NOAA/NGS Datasheets，华盛顿市中心）

获取日期：**2026-12-27**（Asia/Shanghai）。本目录是一份真实、权威、许可清晰的公开大地控制点数据，用于 1-16《GIS 里的坐标从哪来？测量学与 GNSS 入门》的“一个点从 RTK 到 GIS 图层”教学演示。

## 1. 数据来源与许可

- **数据源**：NOAA National Geodetic Survey（NGS）Datasheets Feature Service（ArcGIS Online 公共要素服务，owner `NGS.GIS_noaa`，item id `6eee2eaa804842b385c9298160cc6e70`）。
  - 服务地址：`https://services2.arcgis.com/C8EMgrsFcRFL6LrL/arcgis/rest/services/NGS_Datasheets_Feature_Service/FeatureServer`（图层 1 `ALL_DATASHEETS`）
  - 数据说明：美国国家大地测量局维护的测量控制点（大地控制站/水准点）官方数据表，每周更新；每条记录是 NGS 数据中心发布的最终平差/观测成果。
- **获取方式**：ArcGIS REST `query`（`f=geojson`，`outSR=4326`，`outFields=*`），按华盛顿市中心矩形 bbox **(-77.08, 38.86, -76.96, 38.94)** 空间相交查询，共返回 **681** 个点（原始 GeoJSON 保存在 `_source/ngs_datasheets_dc_downtown.geojson`，完整查询参数见 `_source/query_info.json`）。未做人工增删或坐标修改。
- **许可**：**Public Domain — CC0 1.0 Universal Public Domain Dedication**。NGS 官方 item 的 `licenseInfo` 原文：*“These data were produced by NOAA and are not subject to copyright protection in the United States. NOAA waives any potential copyright and related rights in these data worldwide through the Creative Commons Zero 1.0 Universal Public Domain Dedication (CC0 1.0)”*。原文与链接存于 `LICENSE_NGS_CC0.txt`、`_source/arcgis_item_ngs_datasheets.json`、`_source/ngs_service_metadata.json`。
- **为何不用 USGS 3DEP Consolidated Survey-Grade Checkpoints**：本环境访问 `www.sciencebase.gov`、`geodesy.noaa.gov`、`maps2.dcgis.dc.gov`、`opendata.dc.gov` 均 TLS 握手失败（SSL EOF，2026-12-27 实测）；ScienceBase 直链不可达。改用 NOAA/NGS 在 ArcGIS Online 上官方维护、同样为 CC0 且字段更完整（含正高、椭球高、UTM/SPC、等级、标记类型）的 Datasheets 服务，满足“真实、许可清晰、30–500 个点、含经纬度/投影坐标/高程”的要求。

## 2. 交付文件

| 文件 | 说明 | 大小 |
|---|---|---|
| `control_points.gpkg` | GeoPackage，图层 `control_points`，681 个 Point，CRS EPSG:4326（WGS 84），字段见下 | 397,312 B |
| `control_points.csv` | 同一属性表的 CSV（UTF-8 with BOM，便于 Excel 中文环境打开；无几何列，坐标见 lat/lon/easting/northing） | 222,317 B |
| `LICENSE_NGS_CC0.txt` | NGS 官方许可原文（CC0 1.0） | 552 B |
| `_source/ngs_datasheets_dc_downtown.geojson` | 服务返回的原始 GeoJSON（1,585 个特征中按矩形裁剪出 681 个的查询响应原样，未经改动的原始字段） | 1.06 MB |
| `_source/arcgis_item_ngs_datasheets.json`、`ngs_service_metadata.json`、`query_info.json` | 原始 item 元数据、服务元数据、查询参数与时间 | 约 11 KB |

## 3. 字段说明

核心字段（满足任务要求）：

| 字段 | 类型 | 含义 | 示例 |
|---|---|---|---|
| `id` | string | NGS PID（永久标识，唯一，681 个均不同） | `AH7372` |
| `name` | string | NGS 点名字符串 | `868 H 90002` |
| `lat` | double | 十进制度纬度（WGS 84，来自服务 DEC_LAT；缺失时回退几何坐标） | 38.892800719 |
| `lon` | double | 十进制度经度（WGS 84，负数为西经） | -77.036550903 |
| `easting` | double | NAD83 / UTM zone 18N（EPSG:26918）东坐标，米；由 lat/lon 用 pyproj 统一变换得到（不是服务原始 UTM 值，保证 681 点同一投影基准） | 323377.741 |
| `northing` | double | NAD83 / UTM zone 18N 北坐标，米 | 4306851.99 |
| `elev_m` | double | 高程，米；此处取 **正高 ORTHO_HT（NAVD 88 正常高/水准高程）**；无正高的点留空（33 个） | 3.144 |
| `horizontal_datum` | string | 水平基准，服务原值；全部 681 点为 `NAD 83` | NAD 83 |
| `vertical_datum` | string | 高程基准，服务原值；`NAVD 88`（648 个），33 个缺失 | NAVD 88 |
| `source` | string | 来源与 PID，如 `NOAA/NGS Datasheets (PID AH7372)` | — |

附加可追溯字段：`source_url`（NGS Datasheet 页面）、`utm_zone`(`18N`)、`utm_epsg`(`26918`)、`ellipsoid_height_m`（ELLIP_HT，椭球高，仅 34 点有值，供 GNSS/大地高对比）、`geoid_height_m`（GEOID_HT，例如 -32.116 m）、`geoid_model`（如 GEOID18）、`state`、`county`、`quad`、`data_src_url`、`data_date`、`pos_order`（水平等级）、`vert_order`（垂直等级）、`marker`（标石类型）、`stability`（稳定性）。

## 4. 范围与统计（已用 ogrinfo / GeoPandas 实测）

- 要素数 **681**；几何类型全部 Point；坐标范围 lon −77.07957° 至 −76.96000°、lat 38.86028° 至 38.93944°（华盛顿特区市中心及波托马克河对岸弗吉尼亚/马里兰边缘约 10 km × 9 km，含白宫、国会山、国家广场、阿灵顿一带）；所属 `county` 以 `DISTRICT OF COLUMBIA` 为主（605），另有 `ARLINGTON`（72）、`PRINCE GEORGES`（3）、`C OF ALEXANDRIA`（1）。
- 水平基准：全部 `NAD 83`（服务 `DATUM_TAG` 有 `(1993)` 等实现标记，原始字段保留在 `_source` GeoJSON 中）。
- 高程：`elev_m` 非空 **648**（NAVD 88，范围 −25.058 m 至 181.300 m，负值为低于平均海平面的河岸/低地水准点，属真实值）；缺失 33 个（仅水平控制或该点无正高成果）；椭球高非空 34 个；同时有正高与椭球高的点 33 个；`geoid_height_m` 681 个均有值（GEOID18，−32.254 m 至 −31.964 m，说明“正高 ≠ 椭球高”，差值为大地水准面差距）。`pos_order`：2 等 159、3 等 128、1 等 7、空缺 387；`vert_order`：1 等 248、2 等 83、3 等 12、空缺 338；`data_date` 范围 20240712–20261204。
- **字段为空的原因**：原始 NGS 服务以空格字符串表示“无成果”，本数据把纯空格清洗为 CSV 空值/GPKG NULL，不填 0、不插补。

## 5. 处理说明（`scripts/edge/nightlight_thermal_survey/fetch_ngs_control_points.py`）

1. 按矩形 bbox 向 NGS 公共 Feature Service 发 GeoJSON 查询（`resultRecordCount=2000`，覆盖 681 条，无分页截断）；
2. 读取 `PID, NAME, DEC_LAT, DEC_LON, ORTHO_HT, ELLIP_HT, POS_DATUM, VERT_DATUM, UTM_*` 等字段，空格串清洗为缺失值；
3. 用 `pyproj.Transformer` 将经纬度统一投影为 EPSG:26918 的 `easting/northing`（原始服务自带的 UTM 值仅 327/681 点有，且部分为空格，故不直接采用，统一重算）；
4. 按 `PID` 去重、排序，写入 GeoPackage（EPSG:4326）与 CSV（UTF-8-SIG）；
5. 同步保存原始响应、许可原文、item 与服务元数据、查询参数，供审计复现。

## 6. 教学用法：一个点如何从 RTK 到 GIS 图层（1-16）

1. **RTK/控制点概念**：外业 RTK 流动站需要已知基准站或 CORS 网络；控制点（如本数据中带 `POS_ORDER`/`VERT_ORDER` 等级的 NGS 点）就是“已知坐标+精度等级”的框架点。可用 `pos_order`、`vert_order`、`stability`、`marker` 讲控制点等级与标石类型。
2. **从观测到成果表**：NGS Datasheet 就是从 GNSS/水准观测 → 基线解算 → 网平差 → 发布成果的最终产物；`source_url`/`data_src_url` 可让学生现场打开某点（如 `https://geodesy.noaa.gov/datasheet2/` + PID）对照原始记簿说明（若网络不可达，用 `_source` 原始查询结果对照）。
3. **坐标转换演示**：同一行同时给出 `lat/lon`（EPSG:4326）与 `easting/northing`（EPSG:26918）。在 QGIS 中加载 GPKG 后：① 直接看经纬度；② `矢量 → 数据管理工具 → 重投影图层` 到 EPSG:26918，核对与 CSV 的 easting/northing 差异（应在 mm 级）；③ 对比服务原始 UTM/SPC 字段（`_source` 里）与本数据统一重算值，讲“基准/投影参数/软件轴序”造成的差异。
4. **误差与高程演示**：挑 33 个同时有 `elev_m`（NAVD 88 正高）和 `ellipsoid_height_m`（椭球高）的点，计算 `椭球高 − 正高 ≈ 大地水准面差距 N`（约 32–33 m，可用全部 681 点均有的 `geoid_height_m` 核对），直观解释“GNSS 直接测的是椭球高，工程/地图常用正常高，必须做高程基准转换（GEOID）”。
5. **空间误差/精度演示**：CSV 导入时故意用错 CRS（如把经纬度当 Web Mercator）或对调 lat/lon，观察点飞到何处；用 `easting/northing` 与 `lat/lon` 正反算检查轴序与单位。
6. **RTK→GIS 图层工作流**：外业记录（PID、经纬度、高程、时间、固定解状态）→ 导出 CSV → GIS 添加 XY 点 → 指定 EPSG:4326/26918 → 与 NGS 控制点叠加检查 → 保存 GeoPackage；本数据的 GPKG/CSV 可作为目标图层与检查基准。

## 7. 局限

- 教学区为美国华盛顿特区市中心，不是成都本地（中国大陆大地控制点成果未公开在同类 ArcGIS 服务上；美国 NGS 数据是公开许可最明确的替代）。经纬度基准为 NAD 83（北美基准），不可当作 WGS 84/ CGCS2000；跨基准使用需转换。
- `elev_m` 是正高（NAVD 88），不是椭球高；`ellipsoid_height_m` 仅 34 点有值，33 个点没有高程（`elev_m` 为空）。
- 数据为 NGS 服务 2026-12-27 快照；NGS 每周更新，后续可能有新点或修订。
- 原始 `_source` GeoJSON 的 DEC_LAT/DEC_LON 为字符串并带前导空格，输出已转数值并保留原始文件以便核对。
