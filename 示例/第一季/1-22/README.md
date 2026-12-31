# 1-22｜NDVI、NDWI、NDBI：遥感指数为什么算错

- **对应视频文案**：[1-22_NDVI_NDWI_NDBI：遥感指数为什么算错.md](../../../视频文案/第一季/1-22_NDVI_NDWI_NDBI：遥感指数为什么算错.md)
- **演示入口**：`python 示例/第一季/1-22/run.py`（仓库根目录执行，也支持任意 cwd）
- **本机实测状态**：已实跑通过（Python 3.12.16 / GDAL 3.13.4 / NumPy 2.5.5，约 3.3 秒，退出码 0）
- **外部预演项**：QGIS 栅格计算器出图、GeoLibre 界面出图 —— 环境前提，未在本机实跑；本机以 GDAL/Python 计算与预览图做等价验证。

## 这一集演示什么

这一集用同一景 Sentinel-2 L2A 说明“指数算错”通常不是公式抄错，而是口径错：网格不齐（B11 原生 20 m 必须最近邻对齐到 10 m，不能用双线性堆栈第 5 波段冒充）、位深溢出（UInt16 直接相减相除会出现 284.383）、漏掩云与云影（SCL 3 的 NDVI 均值 0.2906 并不低）、错波段（B12 代 B11）与错公式（Gao 版 NDWI 把 70.31% 像元判成 >0）。

本示例计算 NDVI / NDWI（McFeeters 1996）/ NDBI（Zha et al. 2003），clear 口径（SCL 不含 0/1/3/8/9/10）均值分别为 **0.4337 / −0.4028 / −0.0872**，并做五组排错实验与 SCL/WorldCover 交叉检查，强调 WorldCover 只是参考分类而非真值。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认环境 | 打印 Python/GDAL/NumPy 版本并断言 GDAL 3.x | 终端输出 + `outputs/summary.json` |
| 步骤 2：核对网格并重采样 B11 | 核对 B11 820×645/20m、B08 1640×1290/10m；最近邻重采样 B11 到 10m（均值 2063.648），对照堆栈第 5 波段 2063.679 | `outputs/b11_10m.tif`；断言通过 |
| 步骤 3：核对单波段与堆栈波段顺序 | 读取堆栈 BAND_NAMES，确认 B03=第 2、B04=第 3、B08=第 4、B11=第 5、B12=第 6 | `outputs/summary.json` 的 grid_and_bands |
| 步骤 4：跑三指数脚本（保存为 `indices.py`） | `indices.py` 计算三指数并按 clear 口径统计（均值/中位/min/max/>0 数） | `outputs/index_stats.csv`、`outputs/indices_preview.png`；0.4337 / −0.4028 / −0.0872 |
| 步骤 5：错误实验（至少做三种） | 实测 5 组：UInt16 溢出、未掩膜、B12 代 B11、Gao 版 NDWI、漏掩 SCL 3 | `outputs/error_experiments.csv`、`outputs/troubleshooting_table.md` |
| 步骤 6：SCL 与 WorldCover 交叉检查 | SCL 水体/NDWI 交叉表；WorldCover 全图与 clear 计数、分层三指数均值；年度 NDVI 口径对照 | `outputs/scl_water_crosscheck.json`、`outputs/worldcover_crosscheck.csv` |
| 步骤 7（环境前提，需预演）：QGIS / GeoLibre 出图 | 提供预演清单与 NoData 渲染注意事项；本机不做界面实测 | `ops/qgis_geolibre_indices_preflight.md` |

## 运行方式

- **依赖**：Python 3.12、GDAL 3.13+（`osgeo.gdal`，内含 `gdal.Warp`）、NumPy、matplotlib（自动选择中文字体）。无需联网、Docker 或外部服务。
- **一键命令**（仓库根目录）：`python 示例/第一季/1-22/run.py`；分步脚本：`python 示例/第一季/1-22/indices.py`。
- **预计耗时**：约 3–5 秒；运行会重建 `outputs/` 产物，不修改原始数据。整套输出约 3.1 MB。
- **体积取舍**：三指数全网格 Float32 栅格各约 6.5 MB，为控制输出体积未落盘；公式、统计、排错与预览图均已保留，并保留 `b11_10m.tif` 验证最近邻口径。

## 实测结果

- **网格/波段**：B11 原生 820×645、20 m，均值 2063.648；B11 最近邻 10 m 均值 2063.648；堆栈第 5 波段双线性均值 2063.679；B08 1640×1290、10 m；堆栈 BAND_NAMES=B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22。
- **clear 口径**：1,971,748 像元（总像元 2,115,600 的 93.20%）；valid 2,115,600。
- **三指数**（clear）：
  - NDVI 均值 **0.4337**、中位 0.4224、min −0.6210、max 0.9633；>0 为 1,935,251（98.15%）。
  - NDWI（McFeeters）均值 **−0.4028**、中位 −0.4033、min −0.8485、max 0.7449；>0 为 **24,564**（1.25%）。
  - NDBI 均值 **−0.0872**、中位 −0.0848、min −0.5622、max 0.8120；>0 为 **584,212**（29.63%）。
- **错误实验**：UInt16 直接计算 min/max/mean = 0.0/284.383/1.202；未掩膜 NDVI 0.4186（差 0.0151）；NDBI 错用 B12（最近邻）均值 −0.2513、>0 12.60%（248,391）；NDWI 错用 Gao 版均值 +0.0872、>0 70.31%（1,386,324）；漏掩云影 clear 变为 2,067,580，NDVI 0.4271、NDWI −0.3955、NDBI −0.0876。
- **SCL 交叉**：SCL 水体（clear）1,844；NDWI>0 且 SCL 水体 870；NDWI>0 但非 SCL 水体 23,694（SCL 5 为 22,751、SCL 7 为 922、SCL 4 为 21）；SCL 6 但 NDWI≤0 为 974。
- **WorldCover 交叉**：全图计数 Trees 540,796 / Grass 93,930 / Crop 236,036 / Built 1,161,647 / Bare 74,094 / Water 9,097；clear 口径水体 8,114，其中 NDWI>0 为 5,102；NDWI>0 中落在建成区 12,800。分层 clear 均值（NDVI/NDWI/NDBI）：树木 0.6288/−0.5634/−0.1883；草地 0.4924/−0.4462/−0.1114；农田 0.5948/−0.5330/−0.1774；建成区 0.3158/−0.3082/−0.0226；裸地 0.2088/−0.2124/−0.0042；水体 0.0536/**0.0751**/0.0745。
- **与原稿数字差异**：原稿表格水体 NDWI 为 +0.0745，本机实测（clear 口径、最近邻 B11、McFeeters 公式）为 **0.0751**，差 0.0006，疑为原稿串列，已如实记录；原稿错误实验段 NDBI 用堆栈第 6 波段（双线性）得 −0.249/12.41%，本示例与 B11 一致采用最近邻 B12 得 −0.2513/12.60%，差异来自对齐方法，已在报告说明。
- **年度成品对照**：`ndvi_2023_103.92.tif` 为 1159×1008、有效 1,082,924、均值 0.4058，与本景 AOI 不同，不能直接比大小。
- **自检**：`run.py` 内 28 项断言全部 PASS；`python 示例/verify_examples.py --ep 1-22` 通过。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：网格/波段、三指数统计、交叉检查、错误实验、差异说明 |
| `outputs/b11_10m.tif` | B11 最近邻重采样到 10 m 的 GeoTIFF（1640×1290 UInt16，DEFLATE，均值 2063.648，NoData=0） |
| `outputs/index_stats.csv` | 三指数公式、clear 均值/中位/min/max/>0 数与占比 |
| `outputs/error_experiments.csv` | 五组错误实验：操作、现象、正确对照、验证方法 |
| `outputs/worldcover_crosscheck.csv` | WorldCover 六类全图/clear 像元数与三指数分层均值 |
| `outputs/scl_water_crosscheck.json` | SCL 水体与 NDWI 交叉、WorldCover 水体/建成区交叉与口径说明 |
| `outputs/indices_preview.png` | 三指数三面板图（clear 去云、2× 降采样显示），含色标、统计标注、坐标与署名 |
| `outputs/troubleshooting_table.md` | 排错表（5 行：错误操作—现象—验证—修正）+ 交叉检查 + 差异说明 |
| `ops/qgis_geolibre_indices_preflight.md` | 步骤 7 的 QGIS / GeoLibre 出图预演清单与降级方案（未在本机实跑） |

## 数据、许可与边界

- **Copernicus Sentinel-2 L2A**（免费开放，需署名）：`数据/03_遥感影像/s2_l2a_20230903_stack.tif`、`s2_S2A_20230903_B11.tif`、`s2_S2A_20230903_B12.tif`、`s2_S2A_20230903_B08.tif`、`s2_S2A_20230903_SCL.tif`、`ndvi_2023_103.92.tif`；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。
- **ESA WorldCover 2021 v200**（CC BY 4.0）：`数据/05_土地覆盖/worldcover_2021_chengdu.tif`，仅作交叉参考、不是真值；许可原文 `数据/许可/ESA_WorldCover_license.txt`。
- **边界**：① 所有 >0 计数均指 clear 像元内，WorldCover 全图与 clear 子集分别标注；② WorldCover 为 2021 年自动参考分类，与本景 2023-09-03 相差两年；③ 指数阈值结果不构成水体、建成区或规划认定依据；④ 年度成品 NDVI 与本景 AOI 不同，不可直接比较；⑤ 未改动 `数据/` 下任何文件。

## 外部环境与预演说明

**QGIS 栅格计算器出图** 与 **GeoLibre 界面出图** 属环境前提，本机未在 QGIS 或 GeoLibre 界面实测，**未在本机实跑**。预演步骤（三指数伪彩色带、NoData 透明、叠加 SCL 水体、与预览图对照）及降级方案见 `ops/qgis_geolibre_indices_preflight.md`；本机以 `outputs/indices_preview.png`、`outputs/index_stats.csv`、`outputs/troubleshooting_table.md` 作为等价验证，图中明确 NoData 已置空并采用发散色带，避免 −9999 被拉伸成黑/白块。

## 作业与自检

- **作业对应**：`indices.py` 可直接运行复现文案步骤 4；`outputs/troubleshooting_table.md` 为 ≥3 行排错表（实为 5 行，含错误操作—现象—验证—修正）；`outputs/indices_preview.png` 为三指数图；`outputs/summary.json` 记录全部关键数字与口径。
- **自检命令**（仓库根目录）：
  - `python 示例/第一季/1-22/run.py`（全部 [CHECK] PASS，退出码 0）
  - `python 示例/第一季/1-22/indices.py`（输出 `NDWI(B03-B08) clear mean -0.4028` 与 `NDBI(B11-B08) clear mean -0.0872`）
  - `python 示例/verify_examples.py --ep 1-22`（结构与元数据校验）
- **验收核对点**：NDVI clear 均值 0.4337、NDWI −0.4028、NDBI −0.0872（±0.0005）；写出 McFeeters 公式；说明 B11 原生 20 m 与最近邻重采样；验证 UInt16 溢出（284.383）与未掩膜差异（0.0151）；不把 WorldCover 称为真值。
