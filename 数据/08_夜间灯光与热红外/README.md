# 08 夜间灯光与热红外（成都区域）

本目录为《跟着AI学GIS》课程采集的两类真实、公开、可地理配准的多源遥感数据（获取日期：2026-12-27，Asia/Shanghai）：

| 文件 | 数据 | 分辨率 / 尺寸 | CRS | 体积 |
|---|---|---|---|---|
| `chengdu_viirs_nightlight.tif` | VIIRS/VNL V2 2023 年年平均夜光辐射亮度（Float32，COG） | 原生 15″（约 500 m）；展示网格 1000×686 px（≈0.0011°，约 120 m） | EPSG:4326（WGS 84） | 2.00 MB |
| `chengdu_landsat_st_b10.tif` | Landsat 9 OLI/TIRS C2 L2 `lwir11`（ST_B10）地表亮度温度，已换算为 K（Float32，COG） | 原生 30 m；展示网格 1000×1000 px（15 m 重采样，覆盖 15 km×15 km） | EPSG:32648（WGS 84 / UTM 48N） | 3.59 MB |
| `chengdu_landsat_st_b10_dn.tif` | 同一窗口、同一 1000×1000 网格的原始量化值 DN（UInt16，COG） | 1000×1000 px，30 m 原生重采样到 15 m | EPSG:32648 | 0.98 MB |
| `chengdu_landsat_qa_pixel.tif` | QA_PIXEL 质量位（UInt16，最近邻重采样） | 1000×1000 px | EPSG:32648 | 7.5 KB |
| `metadata/` | STAC Item JSON、MTL.txt、Earth Search 查询与候选清单、处理记录（含统计） | — | — | 约 64 KB |

## 1. 夜间灯光 `chengdu_viirs_nightlight.tif`

- **真实来源**：Zenodo 记录 [17294744](https://zenodo.org/records/17294744)（DOI: 10.5281/zenodo.17294744），Hengl, T. (2025)，*Annual time series of global VIIRS nighttime lights for 2000-2024 at 500-m spatial resolution extrapolated using logistic regression*（v2025-10-08）。其 2012–2024 年数据来自 Elvidge et al. (2021) 的 VIIRS VNL V2（NOAA / Colorado School of Mines EOG），由 OpenGeoHub 重处理为全球 500 m 年度 GeoTIFF。
- **实际下载文件**：`nightlights.average_viirs.v21_m_500m_s_20230101_20231231_go_epsg4326_v20250904.tif`（2023 年年平均，62,086,259 字节，原始 TIFF 内部文档名 `./VNL_npp_2023_global_vcmslcfg_v2_c202402081600.average_masked.dat.tif`）。
  - 源文件 URL：`https://zenodo.org/api/records/17294744/files/nightlights.average_viirs.v21_m_500m_s_20230101_20231231_go_epsg4326_v20250904.tif/content`
  - 获取方式：GDAL `/vsicurl/` HTTP Range 读取 COG 元数据，再 `gdal_translate -projwin 103.6 31.05 104.7 30.3` 直接裁剪成都窗口（264×181 px，15″ 网格，**全部 47,784 个像元有效**），未整文件下载。
- **图层含义**：2023 年年平均夜光辐射亮度（average DNB radiance）；年度产品由月均无云观测合成并剔除受雪/月光/眩光污染的像元。**单位：nW·cm⁻²·sr⁻¹**（原始 Int16 DN 的 GDAL `Scale=10, Offset=0`，即 辐射亮度 = DN × 10；输出文件已应用 scale，直接读像素值即为 nW·cm⁻²·sr⁻¹）。NoData = -9999。
- **处理**：Int16 → Float32 物理值；双线性重采样到 1000×686 px（便于录制与画面展示，**不代表真实分辨率提高到 120 m**）；负值截断为 0（本次未出现负值）；输出为 DEFLATE 压缩 COG（含 1 级金字塔）。
- **关键统计**：输出 686,000 像元全部有效；Min 0、Max 2569.97、Mean 75.29 nW·cm⁻²·sr⁻¹；P50 30.0、P90 238.1、P99 457.6、P99.9 1015.1。成都市中心（104.066°E, 30.657°N）约 **618** nW·cm⁻²·sr⁻¹；双流机场（103.947°E, 30.578°N）约 **344**；都江堰（103.62°E, 30.99°N）约 **238**；西部山区边缘接近 0（采样约 0–6，无成片灯光）。
- **许可**：数据集 **CC-BY 4.0**（https://creativecommons.org/licenses/by/4.0/），使用时请引用 Hengl (2025) 及底层 VNL V2（Elvidge et al., 2021, *Remote Sensing* 13(5):922, https://doi.org/10.3390/rs13050922）。VNL V2 由 NOAA/EOG 免费公开（https://eogdata.mines.edu/products/vnl/）。
- **为何不用 NASA GIBS WMS**：2026-12-27 实测 `gibs.earthdata.nasa.gov`、`wvs.earthdata.nasa.gov`、`earthdata.nasa.gov` 在本环境均 TLS 握手失败（SSL EOF），EOG 需登录，因此按任务允许的备选路线改用 Zenodo 上真实、全球地理配准的 VNL V2 年度 GeoTIFF 裁剪；该结果比 GIBS 合成瓦片更接近原始辐射量数据。
- **用途**：1-25 多源遥感对比（与 Landsat ST_B10 对照城市热岛/建成区强度）；2-24 行业案例（夜间经济、城市活力、灯光与人口/GDP 关系）。

## 2. 热红外 `chengdu_landsat_st_b10.tif`（附 DN 与 QA）

- **检索**：Earth Search STAC（`https://earth-search.aws.element84.com/v1`，集合 `landsat-c2-l2`），bbox `[103.8, 30.4, 104.4, 30.9]`，时间 2023-01-01 至 2025-12-31，云量 <30% 共命中 **92 景**（含 Landsat 7）；低云排序见 `metadata/earth_search_lowcloud_candidates.json`。
- **最终采用场景**：`LC09_L2SP_130039_20230415_02_T1`（Landsat 9，`landsat:scene_id = LC91300392023105LGN00`，WRS-2 Path 130 / Row 039）
  - 成像时间：**2023-04-15T03:39:24.760483Z**（当地约 11:39）；场景云量 **2.32%**（`eo:cloud_cover`，地表云量 `CLOUD_COVER_LAND`=2.32）；太阳高度角 60.77°；Collection 2 Level 2，`sci:doi = 10.5066/P9OGBGM6`。
  - **选景说明**：Earth Search 中云量最低的 `LC08_L2SP_129039_20230416_02_T1`（0.06%）经试裁发现受条带边缘影响，成都市中心 15 km 窗口东/北侧约 30% 为 NoData=0，不适合作为完整教学图；逐一检查 10 景低云 L8/L9 候选后，`LC09 130/039` 在成都西南部窗口 (103.88°E, 30.70°N) 覆盖 **100%**，且 QA_PIXEL 云/卷云/云影标志为 0，故改用本景。完整记录在 `metadata/landsat_st_b10_processing.json`。
- **数据访问路径**：Earth Search 返回的 `lwir11` 资产为 `s3://usgs-landsat/...`（Requester-Pays，匿名访问 403）。同一场景在 Microsoft Planetary Computer STAC（`https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2`）中提供公开 COG：`https://landsateuwest.blob.core.windows.net/landsat-c2/level-2/standard/oli-tirs/2023/130/039/LC09_L2SP_130039_20230415_20230428_02_T1/LC09_L2SP_130039_20230415_20230428_02_T1_ST_B10.TIF`。通过 PC 公开只读 SAS 令牌端点 `/api/sas/v1/token/landsat-c2-l2` 取得短时读令牌后，用 GDAL `/vsicurl/` + `gdal.Warp` 按窗口读取（令牌未写入任何文件，会过期）。
- **裁剪窗口**：EPSG:32648，`xmin=385230, ymin=3389370, xmax=400230, ymax=3404370`（**15 km × 15 km**，原生 500×500 px @30 m）；中心约 103.88°E, 30.70°N（成都主城偏西，温江—青羊—武侯一带）。窗口内 250,000 个原生像元**全部有效**，无 NoData；500 m 原生窗口 DN 范围 43,982–52,794。
- **DN → 开尔文换算（USGS Collection 2 Level-2 ST_B10 标准）**：
  - `K = DN × 0.00341802 + 149.0`（DN 为原始 UInt16；K 为经大气校正后的地表亮度温度 brightness temperature，单位 K；**未做发射率校正**，不是通常所说的、经过发射率校正的地表温度 LST，也不是 TOA 亮度温度）。
  - `chengdu_landsat_st_b10.tif` **已换算为 Kelvin（Float32）**，NoData = -9999；`chengdu_landsat_st_b10_dn.tif` 保留 **原始 DN（UInt16）**，NoData = 0。两版均为 1000×1000 px（双线性/最近邻重采样自 30 m 原生网格，像素 15 m，仅用于显示）。
  - 若需地表温度 LST（K）：`LST = K / (1 + (λ·K/ρ)·ln(ε))`，LandSat 9 TIRS Band 10 中心波长 λ≈10.9 μm，`ρ = h·c/σ ≈ 1.4388e-2 m·K`，发射率 ε 可用同场景 `ST_EMIS` 资产或 NDVI 阈值法估算。本数据未做该步，避免误标为 LST。
- **验证统计（1000×1000 输出）**：K 最小 **299.43**、最大 **329.28**、均值 **309.58** K（约 26.3–56.1 °C，均值 36.4 °C；2023-04-15 上午成像，符合成都春季白天地表亮温范围，高温像元集中在建成区/裸地，低温像元多在岷江/水系与山区边缘）。DN 最小 43,982、最大 52,794、无 0 值。
- **QA_PIXEL**：原窗口 250,000 像元中 bit 6（Clear）=250,000，bit 1/2/3/4/5（膨胀云、卷云、云、云影、雪）均为 0；bit 7（Water）=68。常见值：`21824`（Clear）、`21952`（Clear+Water）。`chengdu_landsat_qa_pixel.tif` 按最近邻重采样到 1000×1000，可用于课堂云/水掩膜演示。
- **许可**：USGS/NASA Landsat Collection 2 为美国联邦政府作品，**公有领域、免费开放**（https://www.usgs.gov/landsat-missions/landsat-collection-2）。**关于 `license: proprietary`**：该字段只出现在 Earth Search 的 **collection 级**元数据（`landsat-c2-l2` 与 `sentinel-2-l2a` 均如此），是 Earth Search 对“无标准开源许可字段”的占位写法，非商业限制；本目录保存的 Planetary Computer `landsat_stac_item.json` 及 Earth Search 的 item 级响应均**没有** `license` 字段。许可判定以 USGS 官方条款与 `数据/许可/USGS_Landsat_license.txt` 为准。数据托管在 Microsoft Planetary Computer，仅经由其公开只读通道获取。
- **用途**：1-25 多源遥感对比（热红外 vs 夜光，同一城市的“热岛/灯光”双视角；DN→K 辐射定标计算）；配合 QA 讲云掩膜。

## 3. 元数据与复现

- `metadata/landsat_stac_item.json`：选景的 Planetary Computer STAC Item（含全部资产 href、eo:cloud_cover、proj:*、raster:bands 的 scale/offset/nodata、`_provenance` 说明）。
- `metadata/LC09_L2SP_130039_20230415_20230428_02_T1_MTL.txt`：官方 MTL 元数据（云量、太阳高度角、K1/K2 常量、辐射定标系数等）。
- `metadata/landsat_st_b10_processing.json`、`metadata/nightlight_viirs_processing.json`：处理链、统计与许可；`metadata/earth_search_query.json`、`metadata/earth_search_lowcloud_candidates.json`：检索条件与低云候选清单。
- `scripts/edge/nightlight_thermal_survey/`：独立的 `fetch_viirs_nightlight.py`、`fetch_landsat_st_b10.py`、`fetch_ngs_control_points.py`、`build_meta.py`（路径相对课程根目录；热红外脚本会自动申请新的 PC SAS 令牌；重建后哈希见 `数据/_staging/edge_nightlight_thermal_survey_meta.json`）。

## 4. 局限与课堂提示

- 夜光为 2023 年**年平均**辐射亮度，非某一晚瞬时值；VNL V2 已做杂散光/背景校正，但仍受月相、云残留影响；原生 500 m，展示图 1000×686 是插值放大。
- 热红外为 2023-04-15 **上午约 11:39 当地时**的 Landsat 9 单景、单波段地表**亮度温度**；成都多云，全年无云且完全覆盖窗口的 Landsat 影像很少，本景场景云量 2.32% 但裁剪窗口内无云；未做地形/大气再校正与发射率校正，不可直接当作气温或精确 LST。
- 热红外覆盖成都主城偏西 15 km×15 km（103.88°E, 30.70°N），不是整座成都市；与夜光 103.6–104.7°E 全域范围不同，叠加对比时请按各自范围裁剪/对齐。
- 夜光与热红外投影不同（EPSG:4326 vs EPSG:32648），QGIS/GDAL 中需“动态投影/重投影到同一 CRS”后再做像元级对比（如统一到 EPSG:32648 或 4326 并按 500 m 网格重采样）。
