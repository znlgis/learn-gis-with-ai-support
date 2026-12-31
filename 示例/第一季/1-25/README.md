# 1-25｜多源遥感与年度项目评审（第一季收官）

- **对应视频文案**：[1-25_多源遥感与年度项目评审.md](../../../视频文案/第一季/1-25_多源遥感与年度项目评审.md)
- **演示入口**：`python 示例/第一季/1-25/run.py`（仓库根目录执行，也支持任意 cwd）
- **本机实测状态**：已实跑通过（Python 3.12.16 / GDAL 3.13.4 / PDAL 2.10.0，约 3.5 秒，退出码 0）
- **外部预演项**：CesiumJS 浏览器 3D Tiles 加载 —— 环境前提，未在本机实跑；PDAL 与 ogrinfo/GeoJSON 核对已在本机实跑。

## 这一集演示什么

第一季收官，把多源遥感放到同一张网格上：核对 VIIRS 夜光、Landsat ST_B10 与 DN、QA_PIXEL 四份文件元数据；用三条 gdalwarp 把它们对齐到 EPSG:32648 的热红外 15 km×15 km、1000×1000 网格；复现 **DN→K** 校验（K=DN×0.00341802+149，最大差 4.109 K、平均差 0.1485 K）与多源相关——全窗口 1,000,000 像元 **corr(VIIRS, K)=0.241**，四分位亮温 307.95→310.35 K；S2 重叠 347,116 像元 **NDVI 均值 0.508、corr(NDVI, K)=−0.385**。

同时完成步骤 4 的 LiDAR / 三维数据核对：PDAL 2.10.0 实跑读取 `lidar_plot.laz` 782,682 点（美国马里兰 3DEP 小样区，非成都），核对 `campus_buildings.geojson` 1,097 个 Polygon、151 栋有 name、20 栋有 building:levels、**无 height 字段**，并核对 glTF 与 Dragon 3D Tiles 样例。最后输出可填写的年度评审表、数据与许可清单。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：核对四份热红外/夜光文件的元数据 | 读取 VIIRS/ST_B10/DN/QA 尺寸、CRS、dtype、NoData、min/max/mean、QA 唯一值与位计数；校验 686,000 全有效、QA 999,728+272 | `outputs/file_metadata.csv`、`outputs/summary.json`；终端断言 |
| 步骤 2：三条 gdalwarp 重采样到公共网格 | 以 EPSG:32648 + bounds (385230,3389370,400230,3404370) + 1000×1000 落盘 VIIRS（双线性）、B04/B08（最近邻），保留 NoData=-9999 | `outputs/viirs_on_landsat.tif`、`outputs/b04_on_landsat.tif`、`outputs/b08_on_landsat.tif` |
| 步骤 3：DN→K 校验与多源相关（保存为 `multi_source_check.py`） | `multi_source_check.py` 重算 DN→K、QA 位、VIIRS-K 相关与四分位、top/bottom 5%、S2 重叠 NDVI-K 相关 | `outputs/multi_source_stats.json`、`outputs/quartile_bins.csv`、`outputs/multi_source_scatter.png`、`outputs/multi_source_maps.png`、`outputs/quartile_thermal_bars.png` |
| 步骤 4（环境前提，PDAL 可选）：LiDAR 与三维数据核对（不作为成都案例） | 本机 PDAL 2.10.0 实跑 summary/stats；核对 lidar_dem、campus 字段/层数、glTF、tileset；CesiumJS 加载留预演 | `outputs/3d_data_audit.json`、`outputs/lidar_3d_audit.png`、`ops/cesium_3d_tiles_preflight.md` |
| 作业：年度评审与许可清单 | 生成五项评分评审表（含 3 分钟路演提纲、下一季技能/数据动作）与许可清单 | `outputs/season_review.md`、`outputs/license_inventory.md` |

## 运行方式

- **依赖**：Python 3.12、GDAL 3.13+（`osgeo.gdal`）、NumPy、matplotlib（自动选中文字体）；步骤 4 需要 PATH 中有 `pdal`（本机 2.10.0）；无需联网、Docker 或外部服务；CesiumJS 浏览器未使用。
- **一键命令**（仓库根目录）：`python 示例/第一季/1-25/run.py`；分步脚本：`python 示例/第一季/1-25/multi_source_check.py`。
- **预计耗时**：约 3–5 秒；运行会重建 `outputs/` 产物，不修改原始数据。整套输出约 4.9 MB。
- **落盘栅格**：三张 1000×1000 Float32 GeoTIFF 用 DEFLATE 压缩（`viirs_on_landsat.tif` 约 1.59 MB、`b04_on_landsat.tif` 0.60 MB、`b08_on_landsat.tif` 0.65 MB）。

## 实测结果

- **VIIRS**：1000×686、EPSG:4326、Float32、NoData=-9999；0–2569.965，均值 75.287；686,000 像元全部有效；P50 30.0、P90 238.1、P99 457.6。
- **ST_B10**：1000×1000、EPSG:32648、Float32，299.427–329.285 K，均值 **309.582 K**（36.43 ℃）；DN 43,982–52,794，均值 46,981.074；DN→K 重算最大差 **4.109 K**、平均差 **0.1485 K**（30 m→15 m 重采样顺序差异）。
- **QA_PIXEL**：21824（Clear）999,728 个、21952（Clear+Water）272 个；Clear 位全为 1（1,000,000）、水体位 272。
- **公共网格**：三文件 1000×1000、EPSG:32648、原点 (385230, 3404370)、15 m；VIIRS 重采样后仍带 NoData=-9999（本窗口无 NoData 像元）。
- **VIIRS 重采样均值说明**：`viirs_on_landsat.tif` 均值 **145.267**，高于原始全量 **75.287**。原稿预期“重采样后均值与 75.287 接近（允许轻微变化）”，但实测差异来自空间覆盖口径而非重采样误差：Landsat 窗口位于成都主城偏西的 15 km×15 km，而原 VIIRS 网格覆盖 103.6–104.7°E、30.3–31.05°N（含大片西部山区 0 值，零值占 26.0%）；窗口内均值自然更高。本示例以实测记录并在 summary 中说明。
- **多源相关**：公共网格 1,000,000 像元，**corr(VIIRS, K)=0.241**；VIIRS 四分位边界 0.0 / 77.8 / 126.2 / 191.3 / 675.3，对应亮温均值 307.95 / 309.76 / 310.27 / 310.35 K（34.80 / 36.61 / 37.12 / 37.20 ℃）；亮温 top5% 316.66 K 对应夜光 170.1，bottom5% 304.69 K 对应夜光 88.1。
- **S2 重叠**：347,116 像元（窗口 2,115,600 的 16.4%），NDVI 均值 **0.508**，**corr(NDVI, K)=−0.385**。
- **LiDAR**：PDAL 2.10.0 读取 `lidar_plot.laz` 782,682 点；X −8,675,299.26…−8,674,919.30、Y 4,809,803.70…4,810,193.70、Z 104.16–294.72 m（EPSG:3857）；Z 平均 115.94、std 7.06；`lidar_dem.tif` 191×196、Float64、108.85–118.78 m、有效 20,053/37,436（53.6%）。均为美国马里兰 Poolesville 小样区，非成都数据。
- **campus / 三维**：`campus_buildings.geojson` 1,097 个 Polygon，EPSG:4326，范围 104.0741–104.0959°E、30.6246–30.6462°N；151 栋有 name、20 栋有 building:levels（29 层 8 栋、7 层 4 栋、5 层 2 栋、10 层 2 栋、16/40/4/6 层各 1 栋），**无 height 字段**；Box.glb 1,664 字节、Duck.glb 120,484 字节；tileset.json asset 1.0、root children 1、dragon_low/medium/high.b3dm 共 3 个。
- **自检**：`run.py` 内 50 项断言全部 PASS；`python 示例/verify_examples.py --ep 1-25` 通过。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：四源元数据、公共网格、DN→K、多源相关、3D 审计、检查与边界 |
| `outputs/file_metadata.csv` | 四份热红外/夜光/QA 文件的尺寸、dtype、EPSG、NoData、min/max/mean、有效像元与说明 |
| `outputs/multi_source_stats.json` | 公共网格定义、对齐均值、ST_B10 统计、QA 位、VIIRS-K 与 NDVI-K 相关、四分位与极值 |
| `outputs/quartile_bins.csv` | VIIRS 四等分区间、像元数、亮温均值（K/℃） |
| `outputs/viirs_on_landsat.tif` | VIIRS 双线性重采样到公共 15 m 网格（1000×1000 Float32，DEFLATE，NoData=-9999） |
| `outputs/b04_on_landsat.tif` | S2 B04 最近邻重采样到公共网格（1000×1000 Float32，DEFLATE） |
| `outputs/b08_on_landsat.tif` | S2 B08 最近邻重采样到公共网格（1000×1000 Float32，DEFLATE） |
| `outputs/multi_source_scatter.png` | 夜光 vs 亮温（分箱线+四分位标注）与 NDVI vs 亮温双散点图，含 r、重叠数、署名与边界 |
| `outputs/multi_source_maps.png` | 公共 15 km 窗口的 VIIRS、ST_B10、NDVI 三面板空间对照图（含坐标、色标、日期与署名） |
| `outputs/quartile_thermal_bars.png` | 夜光四分位对应的亮温均值柱状图（含 K/℃ 标注与“相关≠因果”说明） |
| `outputs/3d_data_audit.json` | PDAL summary/Z 统计、lidar_dem 统计、campus 字段与层数分布、glTF 大小、tileset 结构 |
| `outputs/lidar_3d_audit.png` | 点云平面范围示意 + campus 层数分布柱状图，含署名与“非成都/无 height”边界 |
| `outputs/season_review.md` | 年度评审表：五项评分与理由、关键实测数字、第二季开营前技能/数据动作、3 分钟路演提纲 |
| `outputs/license_inventory.md` | 第一季核心数据与许可清单（来源、署名、本集用途、边界与统一声明） |
| `ops/cesium_3d_tiles_preflight.md` | 步骤 4 的 CesiumJS 3D Tiles 加载预演清单、校园三维边界与降级方案（未在本机实跑） |

## 数据、许可与边界

- **Hengl (2025)/OpenGeoHub 基于 NOAA/EOG VNL V2（CC BY 4.0）**：`数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif`，2023 年年均，原生约 500 m，展示网格 1000×686；须引用 Hengl (2025) 与 Elvidge et al. (2021)；许可原文 `数据/许可/VIIRS_VNL_V2_license.txt`。
- **USGS/NASA Landsat 9 Collection 2（公有领域）**：`chengdu_landsat_st_b10.tif`、`chengdu_landsat_st_b10_dn.tif`、`chengdu_landsat_qa_pixel.tif`（LC09_L2SP_130039_20230415_02_T1，2023-04-15，15 km×15 km）；许可原文 `数据/许可/USGS_Landsat_license.txt`。
- **Copernicus Sentinel-2 L2A（免费开放，需署名）**：`数据/03_遥感影像/s2_S2A_20230903_B04.tif`、`s2_S2A_20230903_B08.tif`（2023-09-03）；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。
- **USGS 3DEP LiDAR（公有领域）**：`数据/06_点云与无人机/lidar_plot.laz`、`lidar_dem.tif`（马里兰 Poolesville 小样区，EPSG:3857，非成都）；`数据/10_三维/gltf/`、`3d_tiles_sample/` 为 CC BY 4.0/SCEA 1.0/CC0 样例，详见 `数据/许可/` 与 `outputs/license_inventory.md`。
- **© OpenStreetMap contributors（ODbL 1.0）**：`数据/10_三维/campus_buildings.geojson`，1,097 个 Polygon，无 height 字段；许可原文 `数据/许可/OSM_ODbL_notice.txt`。
- **边界**：① ST_B10 是地表亮度温度，未做发射率校正，不是 LST，更不是气温；② VIIRS 双线性重采样到 15 m 展示网格不代表原生 15 m；③ 夜光为 2023 年均、亮温为 2023-04-15 上午、NDVI 为 2023-09-03，时间口径不同，相关不等于因果；④ NDVI-K 相关仅基于 S2 与 Landsat 窗口重叠的 347,116 像元（约 16.4% 窗口），不代表整个成都；⑤ LiDAR 为马里兰数据，非成都案例；⑥ campus_buildings 无 height 字段，三维校园只能称“OSM 二维建筑 + 估算层高挤出”；Dragon 3D Tiles 为样例、非校园实景；⑦ 未修改 `数据/` 下任何文件。

## 外部环境与预演说明

- **CesiumJS 浏览器 3D Tiles 加载** 属环境前提，本机未启动 CesiumJS 页面、未做浏览器加载或点云转 3D Tiles，**未在本机实跑**。预演步骤（本地静态服务器 + `Cesium3DTileset.fromUrl` + Dragon LOD 验证）与降级方案见 `ops/cesium_3d_tiles_preflight.md`。
- **PDAL 与三维数据核对**已在本机实跑：PDAL 2.10.0 `pdal info --summary` 实读 782,682 点、`pdal info --stats --dimensions Z` 得 Z 统计；`campus_buildings.geojson` 字段/层数、`lidar_dem.tif`、glTF 与 tileset 均已在脚本中核对并写入 `outputs/3d_data_audit.json`（不是未实跑项）。
- 降级路径：无 Cesium/浏览器时，用 `outputs/multi_source_scatter.png`、`outputs/multi_source_maps.png`、`outputs/quartile_thermal_bars.png`、`outputs/lidar_3d_audit.png`、`outputs/3d_data_audit.json` 与 `outputs/season_review.md` 完成评审，不把未执行的浏览器加载写成已通过。

## 作业与自检

- **作业对应**：本示例输出 `outputs/season_review.md`（五项评审表、评分理由、关键实测数字、第二季开营前“一项技能 + 一项数据整理动作”、3 分钟路演提纲）、`outputs/license_inventory.md`（数据/来源/许可/署名/边界）、`outputs/multi_source_stats.json`（可复现的夜光—亮温—NDVI 小分析）以及 `multi_source_check.py` 分步脚本。
- **自检命令**（仓库根目录）：
  - `python 示例/第一季/1-25/run.py`（全部 [CHECK] PASS，退出码 0）
  - `python 示例/第一季/1-25/multi_source_check.py`（应输出 `common px 1000000 corr(viirs,K) 0.241` 与 `S2 overlap px 347116 NDVI mean 0.508 corr(NDVI,K) -0.385`）
  - `pdal info --summary 数据/06_点云与无人机/lidar_plot.laz`（核对 782,682 点）
  - `python 示例/verify_examples.py --ep 1-25`（结构与元数据校验）
- **验收核对点**：K 均值 309.582 K、r(VIIRS,K)=0.241、NDVI 重叠均值 0.508、r(NDVI,K)=−0.385；ST_B10 是亮度温度非 LST；LiDAR 非成都；campus 无 height；许可清单覆盖 VNL V2、Landsat、Sentinel-2、WorldCover、SRTM、OSM、CesiumGS、Khronos；明确第二季开营前技能与数据整理动作，无“包就业”等承诺。
