# 1-21｜遥感预处理：辐射、大气与几何校正

- **对应视频文案**：[1-21_遥感预处理：辐射、大气与几何校正.md](../../../视频文案/第一季/1-21_遥感预处理：辐射、大气与几何校正.md)
- **演示入口**：`python 示例/第一季/1-21/run.py`（仓库根目录执行，也支持任意 cwd）
- **本机实测状态**：已实跑通过（Python 3.12.16 / GDAL 3.13.4 / NumPy 2.5.5，耗时约 3.3 秒，退出码 0）
- **外部预演项**：Sen2Cor 大气校正、Sentinel-2 L1C 下载与处理、QGIS / GeoLibre 界面叠图 —— 环境前提，未在本机实跑；本机以 GDAL/Python 等价处理和独立统计验证。

## 这一集演示什么

这一集澄清“预处理”到底该做什么：课程数据已是 Sentinel-2 **L2A 地表反射率**，本示例只做应用级预处理——DN×0.0001 换算反射率、DN=0 剔除、NDVI 计算、按 SCL 类别同时掩掉云（8/9/10）与云影（3）及无效类（0/1）、DEM 双线性重采样到 30 m、以及把堆栈对齐到 WorldCover 的 1640×1290 / 10 m 网格。**没有 L1C 输入，未跑 Sen2Cor，因此不做大气校正前后对比。**

核心对照：未掩膜 NDVI 均值 0.4186，去云后 0.4337，差 0.0151；云区均值低至 0.0525，而云影 NDVI 均值仍有 0.2906——云影并不“黑”，漏掩会抬高均值。DEM 从 10 m 网格重采样到 30 m 后均值几乎不变（508.864→508.859 m），极值向均值收敛，说明重采样是平滑而非新增精度。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认环境 | 打印 Python/GDAL/NumPy 版本并断言 GDAL 3.x | 终端输出 + `outputs/summary.json` 的 environment |
| 步骤 2：查看堆栈与 SCL 元数据 | 读取堆栈 1640×1290×6 UInt16、BAND_NAMES；SCL Byte、min 2 / max 9；B04 均值 1040.299、B08 均值 2551.895 | `outputs/summary.json` 的 stack_metadata/scl_metadata 与终端断言 |
| 步骤 3：跑预处理脚本（保存为 `preprocess_ndvi.py`） | `preprocess_ndvi.py` 实现 DN→反射率、NDVI、SCL 掩膜并写出 Float32 去云栅格 | `outputs/ndvi_clear.tif`（NoData=-9999，有效像元 1,971,748，均值 0.4337）；`outputs/preprocess_stats.json` |
| 步骤 4：检查云与阴影占比 | 统计 SCL 2–9 各类计数、NDVI 均值与云/云影合计；校验合计 2,115,600 | `outputs/scl_stats.csv`；云 48,020（2.27%）、云+云影 143,852（6.80%） |
| 步骤 5：DEM 与重采样实验（可选验证） | 读取 DEM 与坡度统计，双线性 Warp 到 30 m（547×430）并落盘 | `outputs/dem_30m.tif`、`outputs/dem_resample_compare.png`；均值 508.859 m、范围 484.715–543.823 m |
| 步骤 6：裁剪与对齐 | 以 WorldCover 范围与 10 m 像元内存 Warp 堆栈，校验尺寸/原点/像元并与 WorldCover 网格对照 | `outputs/grid_alignment.csv`；1640×1290、原点 (392642.028, 3399661.19) |
| 步骤 7（环境前提，需预演）：Sen2Cor、L1C 与界面叠图 | 提供 Sen2Cor/L1C 与 QGIS/GeoLibre 预演手册；不声称已执行 | `ops/sen2cor_l1c_preflight.md` |

## 运行方式

- **依赖**：Python 3.12、GDAL 3.13+（`osgeo.gdal`）、NumPy、matplotlib（自动选择中文字体）。无需联网、Docker 或外部服务。
- **一键命令**（仓库根目录）：`python 示例/第一季/1-21/run.py`；分步脚本：`python 示例/第一季/1-21/preprocess_ndvi.py`。
- **预计耗时**：约 3–5 秒；运行会重建 `outputs/` 下全部产物，不修改 `数据/`。
- **输出体积说明**：`outputs/ndvi_clear.tif` 为全网格 Float32 DEFLATE 压缩约 6.22 MB，整套 `outputs/` 约 8.9 MB（超过 5 MB 建议值、低于 10 MB 上限）；为保持 `gdalinfo -stats` 的有效像元 1,971,748 与均值 0.4337 验收口径，未降采样、未转 Int16 量化。

## 实测结果

- **环境**：Python 3.12.16、GDAL 3.13.4、NumPy 2.5.5；图中文字体 Microsoft YaHei。
- **堆栈/SCL**：堆栈 1640×1290、6 波段 UInt16，BAND_NAMES 为 B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22；B04 均值 1040.299、B08 均值 2551.895；SCL Byte，最小 2、最大 9。
- **NDVI 对照**：总像元 2,115,600、有效 2,115,600、clear 1,971,748（93.2%）；未掩膜均值 0.4186 / 中位 0.4029；去云均值 0.4337 / 中位 0.4224；云区均值 0.0525（n=48,020）；未掩膜与去云相差 0.0151。
- **SCL 计数**：2 暗区 4（NDVI 0.4482）；3 云影 95,832（4.53%，NDVI 0.2906）；4 植被 783,620（37.04%，0.6894）；5 裸地/建成 1,183,268（55.93%，0.2657）；6 水体 1,844（0.09%，0.0903）；7 未分类 3,012（0.14%，0.1491）；8 中概率云 13,264（0.63%，0.1632）；9 高概率云 34,756（1.64%，0.0102）；本景无 0/1/10/11。八类合计 2,115,600。
- **云占比**：云（8/9/10）48,020（2.27%），云+云影（3）143,852（6.80%）；场景云量 0.87% 只是整景口径。
- **回读校验**：`outputs/ndvi_clear.tif` 有效像元 1,971,748、均值 0.4337、最小 -0.6210、最大 0.9633、NoData=-9999。
- **DEM**：10 m 网格 1640×1290，483.364–544.958 m、均值 508.864 m、NoData=-9999；坡度 0–24.706°、均值 2.412°；30 m 双线性重采样 547×430，484.715–543.823 m、均值 508.859 m。
- **网格对齐**：内存 Warp 结果 1640×1290、10 m、原点 (392642.028, 3399661.19)，与 WorldCover 完全一致。
- **自检**：`run.py` 内 47 项断言全部 PASS；`python 示例/verify_examples.py --ep 1-21` 通过。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：堆栈/SCL 元数据、NDVI 统计、DEM 统计、网格对齐、检查与边界说明 |
| `outputs/ndvi_clear.tif` | SCL 去云 NDVI 栅格（1640×1290 Float32，DEFLATE，NoData=-9999，有效 1,971,748、均值 0.4337） |
| `outputs/scl_stats.csv` | SCL 2–9 各类像元数、占比、去云前 NDVI 均值 |
| `outputs/preprocess_stats.json` | 与 `summary.json` 对应的预处理统计与云占比说明 |
| `outputs/ndvi_preview.png` | 三面板图：未掩膜 NDVI / 去云 NDVI / SCL 掩膜分类，含均值标注、色标、坐标与署名 |
| `outputs/dem_30m.tif` | 30 m 双线性重采样 DEM（547×430 Float32，DEFLATE，NoData=-9999） |
| `outputs/dem_resample_compare.png` | DEM 10 m 网格图 + 重采样前后 min/mean/max 对比柱状图与说明 |
| `outputs/grid_alignment.csv` | 堆栈、WorldCover、AOI 内存 Warp 三者的尺寸、原点、像元与 CRS 对照 |
| `outputs/preprocessing_report.md` | 预处理报告：含未掩膜/去云/云区均值、SCL 表、DEM 重采样、对齐、300 字解释与许可边界 |
| `ops/sen2cor_l1c_preflight.md` | 步骤 7 的 Sen2Cor/L1C 与 QGIS/GeoLibre 叠图预演清单（未在本机实跑） |

## 数据、许可与边界

- **Copernicus Sentinel-2 L2A**（免费开放，需署名）：`数据/03_遥感影像/s2_l2a_20230903_stack.tif`、`数据/03_遥感影像/s2_S2A_20230903_SCL.tif`；场景 S2A_48RUU_20230903_1_L2A（2023-09-03，场景云量 0.87%）；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。
- **Mapzen Terrain Tiles / SRTMGL1**（CC BY 4.0）：`数据/04_DEM与地形/dem_chengdu_30m.tif`、`数据/04_DEM与地形/slope_chengdu.tif`；许可原文 `数据/许可/Mapzen_SRTM_license.txt`。
- **ESA WorldCover 2021 v200**（CC BY 4.0）：`数据/05_土地覆盖/worldcover_2021_chengdu.tif`，仅作网格对齐参照；许可原文 `数据/许可/ESA_WorldCover_license.txt`。
- **边界**：① 本数据包不含 L1C 与 Sen2Cor 中间产品，未做大气校正前后对比；② L2A 已是地表反射率，本示例仅做应用级预处理；③ 10 m DEM 只是 10 m 重采样网格，不代表 10 m 实测精度；④ NDVI 为单景单日结果，受物候与残余薄云影响；⑤ 未复制落盘约 25 MB 的 `s2_aoi.tif`，而以内存 Warp 校验并记录，需要时可执行命令：`gdalwarp -te 392642.028 3386761.190 409042.028 3399661.190 -tr 10 10 数据/03_遥感影像/s2_l2a_20230903_stack.tif s2_aoi.tif`；⑥ 原始数据未被修改。

## 外部环境与预演说明

- **Sen2Cor 大气校正**、**Sentinel-2 L1C 下载与处理**：未安装、未下载、未在本机实跑，属环境前提；预演清单（L1C→L2A 流程、命令与验证要点）见 `ops/sen2cor_l1c_preflight.md`。本示例不产生“大气校正前后对比”结论。
- **QGIS / GeoLibre 界面叠图**：未在本机实测，属环境前提；以 `outputs/ndvi_preview.png`、`outputs/ndvi_clear.tif` 与统计表作为等价验证。预演步骤、NoData 渲染注意事项与降级方案见 `ops/sen2cor_l1c_preflight.md`。

## 作业与自检

- **作业对应**：交付物中 `preprocess_ndvi.py` 可直接在仓库根运行；`outputs/ndvi_clear.tif` 为去云 NDVI 栅格；`outputs/preprocessing_report.md` 含未掩膜均值 0.4186、去云均值 0.4337、云区均值 0.0525、SCL 各类占比、重采样前后对比与 300 字“为什么均值不同”解释。
- **自检命令**（仓库根目录）：
  - `python 示例/第一季/1-21/run.py`（全部 [CHECK] PASS，退出码 0）
  - `python 示例/第一季/1-21/preprocess_ndvi.py`（打印 `clear 1971748`、`NDVI clear-only mean 0.4337`）
  - `gdalinfo -stats 示例/第一季/1-21/outputs/ndvi_clear.tif`（有效像元 1,971,748、均值 0.4337、NoData=-9999）
  - `python 示例/verify_examples.py --ep 1-21`（结构与元数据校验）
- **验收核对点**：NoData=-9999；SCL 各类像元数相加 2,115,600；未掩膜 0.4186 / 去云 0.4337 / 云区 0.0525（±0.0005）；报告明确写明 L2A 已是地表反射率且未做大气校正前后对比。
