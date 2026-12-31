# 1-20｜遥感物理：波段、分辨率与辐射定标

- **对应视频文案**：[1-20_遥感物理：波段、分辨率与辐射定标.md](../../../视频文案/第一季/1-20_遥感物理：波段、分辨率与辐射定标.md)
- **演示入口**：`python 示例/第一季/1-20/run.py`（仓库根目录执行，也可从任意 cwd 运行）
- **本机实测状态**：已实跑通过（Python 3.12.16 / GDAL 3.13.4 / NumPy 2.5.5，约 3 秒，退出码 0）
- **外部预演项**：QGIS GUI 波段合成、GeoLibre 工作台波段合成 —— 环境前提，未在本机实跑；本机用 GDAL 生成的真/假彩色 GeoTIFF 与对比图做等价验证。

## 这一集演示什么

本集把“遥感影像是物理量，不是一张图片”落到可核对的数字上：Sentinel-2 L2A 6 波段堆栈保留 UInt16 DN（反射率 = DN×0.0001），B11/B12 原生 20 m，其他波段原生 10 m；TCI 只是 8 位展示产品，不能拿来做定量。示例读取真实成都影像，逐波段统计有效像元与反射率均值，并校验 Landsat 9 ST_B10 的定标公式 `K = DN×0.00341802 + 149.0`，说明 ST_B10 是未做发射率校正的地表亮度温度，不是 LST。

同时按文案生成真彩色（B04/B03/B02）与标准假彩色（B08/B04/B03）显示产品，形成三面板对照图（含官方 TCI），并把“波段合成”这一界面操作留给外部预演清单。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认环境 | 打印 Python/GDAL/NumPy 版本，断言 GDAL 3.x | 终端输出 + `outputs/summary.json` 的 environment |
| 步骤 2：看波段与原生分辨率 | 读取 B08、B11、堆栈与 TCI 的尺寸、CRS、原点、像元与波段名 | `outputs/raster_metadata.csv`；断言 B08 1640×1290/10m、B11 820×645/20m、同原点、BAND_NAMES 顺序 |
| 步骤 3：看 DN 范围（不是反射率） | 读取 B08/B11/TCI 统计，TCI 排除 NoData=0 | 断言 B08 47–16776、均值 2551.895；B11 均值 2063.648；TCI 3/9/1–255、Byte；`outputs/tci_stats.csv` |
| 步骤 4：DN→反射率 | `refl_stats.py` 按 DN>0 逐波段统计 DN×0.0001 | `outputs/band_table.csv`、`outputs/band_table.md`；六个反射率均值 0.0924/0.1113/0.1040/0.2552/0.2064/0.1485 全部断言通过 |
| 步骤 5：看 TCI 与堆栈的区别 | 对比位深、值域、B11 堆栈双线性均值 2063.679 与原生 2063.648 | `outputs/raster_metadata.csv`、`outputs/tci_stats.csv` 与终端对比输出 |
| 步骤 6：Landsat ST_B10 的 DN→K | `st_b10_check.py` 重算 K 并对比已换算 K 文件 | `outputs/st_b10_check_output.txt`；K 299.427–329.285、均值 309.582 K、最大差 4.1087 K、平均差 0.1485 K |
| 步骤 7：看波段组合 | 2%–98% 线性拉伸生成真彩色与标准假彩色 GeoTIFF（JPEG 压缩） | `outputs/true_color.tif`、`outputs/false_color.tif`、`outputs/band_combo_preview.png` |
| 步骤 8（环境前提，需预演）：QGIS / GeoLibre 波段合成 | 提供外部预演手册与降级方案；本机不做界面实测 | `ops/qgis_geolibre_band_combos.md` |

## 运行方式

- **依赖**：Python 3.12、GDAL 3.13+（`osgeo.gdal`）、NumPy、matplotlib（自动选用 Microsoft YaHei 或 SimHei 等中文字体）。不需要联网、Docker 或其他服务。
- **一键命令**（仓库根目录）：`python 示例/第一季/1-20/run.py`；也可运行分步脚本 `python 示例/第一季/1-20/refl_stats.py`、`python 示例/第一季/1-20/st_b10_check.py`。
- **预计耗时**：约 3 秒。运行会重建本集 `outputs/` 下全部产物，不改动原始数据。

## 实测结果

- **环境**：Python 3.12.16、GDAL 3.13.4、NumPy 2.5.5；图中文字体 Microsoft YaHei。
- **B08 单波段**：1640×1290、UInt16、10 m，DN 最小 47、最大 16776、均值 2551.894；×0.0001 = 0.2552。
- **B11 原生 20 m**：820×645、DN 均值 2063.648；堆栈第 5 波段（10 m 双线性对齐）均值 2063.679。
- **TCI**：3 波段 Byte，排除 NoData=0 后三通道最小值 3/9/1、最大值 255、均值 99.250/106.144/86.090；仅作显示。
- **六波段反射率均值**（有效像元 DN>0）：B02 0.0924（有效 2,115,599，仅 1 个 DN=0）、B03 0.1113、B04 0.1040、B08 0.2552、B11 0.2064、B12 0.1485（后五个各 2,115,600）。
- **ST_B10 定标**：DN 43,982–52,794；K 299.427–329.285、均值 309.582 K（36.43 ℃）；重算最大差 4.1087 K（显示 4.109）、平均差 0.1485 K。差值来自“30 m DN→K 后双线性重采样”与“DN 先最近邻到 15 m 再换算”的处理顺序差异，不是公式错误。
- **自检**：`run.py` 内 28 项断言全部 PASS；`python 示例/verify_examples.py --ep 1-20` 通过。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：环境、关键数字、断言清单、外部未实跑项与边界说明 |
| `outputs/band_table.csv` | 六波段物理量对照表（波长、原生/堆栈分辨率、有效像元、DN/反射率统计、典型用途） |
| `outputs/band_table.md` | 小报告：Sentinel-2 六波段对照表 + ST_B10 定标校验 + “亮度温度≠LST”150 字说明 |
| `outputs/raster_metadata.csv` | B08、B11、堆栈、TCI 的尺寸、位深、CRS、原点、像元大小、波段名 |
| `outputs/tci_stats.csv` | TCI 三通道统计（排除 NoData=0） |
| `outputs/st_b10_check_output.txt` | `st_b10_check.py` 等价的运行输出文本 |
| `outputs/true_color.tif` | 真彩色显示 GeoTIFF（1640×1290×3 Byte，B04/B03/B02，2%–98% 拉伸，JPEG 压缩） |
| `outputs/false_color.tif` | 标准假彩色显示 GeoTIFF（1640×1290×3 Byte，B08/B04/B03，JPEG 压缩） |
| `outputs/band_combo_preview.png` | 真彩色 / 标准假彩色 / 官方 TCI 三面板对比图，含标题、坐标、面板标注与数据署名 |
| `ops/qgis_geolibre_band_combos.md` | 步骤 8 的 QGIS / GeoLibre 界面预演清单与降级方案（未在本机实跑） |

## 数据、许可与边界

- **Copernicus Sentinel-2 L2A**：`数据/03_遥感影像/s2_l2a_20230903_stack.tif`、`s2_S2A_20230903_B08.tif`、`s2_S2A_20230903_B11.tif`、`s2_S2A_20230903_TCI.tif`；来源 Copernicus Sentinel-2 L2A（S2A_48RUU_20230903_1_L2A，2023-09-03，场景云量 0.87%），免费开放、需署名；许可原文见 `数据/许可/Copernicus_Sentinel_license.txt`。
- **USGS/NASA Landsat 9 Collection 2**：`数据/08_夜间灯光与热红外/chengdu_landsat_st_b10_dn.tif`、`chengdu_landsat_st_b10.tif`（LC09_L2SP_130039_20230415_02_T1，2023-04-15，15 km×15 km），公有领域；许可原文见 `数据/许可/USGS_Landsat_license.txt`。
- **边界**：① B11/B12 原生 20 m，堆栈内为 10 m 对齐结果，不能把堆栈均值当原生观测；② TCI 是 8 位展示产品，仅用于目视对比；③ ST_B10 是地表亮度温度而非 LST，未做发射率校正，309.58 K（36.43 ℃）不是气温；④ 真/假彩色 GeoTIFF 为显示用途，采用 JPEG 有损压缩，定量计算必须回到原始 DN 堆栈；⑤ 本示例未修改 `数据/` 下任何文件，仅用于教学演示。

## 外部环境与预演说明

步骤 8 的 **QGIS GUI 波段合成** 与 **GeoLibre 工作台波段合成** 属环境前提，本机未启动 QGIS GUI 或连接 GeoLibre 工作台，**未在本机实跑**，不声称界面实测通过。预演清单、软件内 Band 编号对照与降级方案见 `ops/qgis_geolibre_band_combos.md`；本机以行列均来自真实数据的 `outputs/band_combo_preview.png`、`outputs/true_color.tif`、`outputs/false_color.tif` 作为等价验证，并已核对假彩色中植被鲜红、水体暗蓝黑、建成区灰青，与官方 TCI 同址一致。

## 作业与自检

- **作业对应**：本示例直接生成“Sentinel-2 六波段物理量对照表”（`outputs/band_table.csv` + `band_table.md`）、“ST_B10 定标校验”（`outputs/st_b10_check_output.txt`）与“亮度温度≠LST”说明；分步脚本保留文案要求的文件名 `refl_stats.py`、`st_b10_check.py`。
- **自检命令**（仓库根目录）：
  - `python 示例/第一季/1-20/run.py`（应打印全部 [CHECK] PASS 并以 0 退出）
  - `python 示例/第一季/1-20/st_b10_check.py`（应输出 `K range 299.43 329.29 mean 309.58`）
  - `python 示例/verify_examples.py --ep 1-20`（结构与元数据校验）
- **验收核对点**：六波段反射率均值 0.0924/0.1113/0.1040/0.2552/0.2064/0.1485；ST_B10 均值 309.582 K、范围 299.427–329.285 K；公式与“未做发射率校正”在报告中明确出现；原始数据未被改动。
