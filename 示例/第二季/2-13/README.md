# 2-13｜时空分析：时序、时空立方体与新兴热点：五年 NDVI 里，哪些在变绿，哪些在退坡

- 对应视频文案：[2-13 时空分析：时序、时空立方体与新兴热点](../../../视频文案/第二季/2-13_时空分析时序时空立方体与新兴热点.md)
- 演示入口：`python 示例/第二季/2-13/run.py`（从仓库根执行；支持任意 cwd）
- 本机实测状态：**已实跑通过**（Python 3.12.16 + GDAL 3.13.4，约 4.1 秒，退出码 0）
- 外部预演项：无（全部本机可复现；不依赖 Esri 软件、QGIS 或网络）

## 这一集演示什么

用 2019–2023 五年 Sentinel-2 年度 NDVI 堆栈，把“时空立方体”落到真实栅格上：先做五年全有效掩膜（1,041,264 像元，占 89.13%），再算逐年有效比例、均值与 95% 置信区间，接着对每个像元拟合 5 年线性趋势，最后按透明规则做 8 类新兴热点分类，并用 0.45/0.50/0.55 三档阈值做敏感性检查。所有数字来自课程真实数据实跑，地图使用真实 UTM 坐标与 2023 真彩色影像切片。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 0：数据核对 | 读取 1159×1008×5 堆栈、EPSG:32648、10 m、NoData -9999；核对 2022 单文件与堆栈第 4 波段均值一致；单独核对中值合成均值 0.3672 | 入口日志 24 项断言；`outputs/ndvi_year_stats.csv` |
| 步骤 1：五年有效掩膜、均值与置信区间 | `valid = np.all(A != -9999, axis=0)`；逐年非 -9999 均值、标准差与 1.96×sd/√n 半宽 | 有效 1,041,264（89.13%）；各年均值 0.3874/0.3303/0.3678/0.3419/0.4058；CI 半宽 0.00042/0.00037/0.00041/0.00034/0.00045 |
| 步骤 2：逐像元趋势 | 五年 OLS 斜率（至少 3 年有效，本数据覆盖全图）；全图与五年全有效子集两种口径 | 全图均值 +0.00357、中位 +0.0041；全有效子集 +0.00446/+0.0055；分档 28.88%/12.10%/29.90%/9.09%/20.03%；`outputs/ndvi_trend.png` |
| 步骤 3：简化新兴热点分类 | 阈值 0.50 高值年，透明 8 类规则；阈值 0.45/0.50/0.55 各跑一次 | 8 类计数 138,634/128,485/532,463/87,844/32,448/61,161/33,745/26,484；和 = 1,041,264；`outputs/pattern_summary.csv`、`outputs/threshold_sensitivity.csv`、`outputs/hotspot_categories.tif`、`outputs/hotspot_categories.png` |
| 步骤 4：地图核查与 AI 审计 | 对 new_hot、diminishing、persistent_hot 各取最大连通斑块内部核心像元 57×57 窗口，叠加 2023-09-03 TCI 与 2019/2023 NDVI；写审计记录 | 3 个核查样点（含经纬度、WorldCover 2021 类别、NDVI 首末值）；`outputs/hotspot_zoom_checks.png`、`outputs/hotspot_check_samples.csv`、`outputs/ai_audit.md` |

## 运行方式

```powershell
python 示例/第二季/2-13/run.py
```

- 依赖：Python 3.12、GDAL/osgeo 3.13、numpy、scipy、matplotlib、pyproj；中文字体由 `du.setup_matplotlib()` 自动选择。
- 不联网；从仓库根或任意目录执行均可；只读取 `数据/`，只写本集 `outputs/`。
- 预计耗时：约 4 秒（本机实测 4.1 s）；全部为确定性计算，无随机种子需求。

## 实测结果

- 五年全有效像元 **1,041,264**，占全图 1,168,272 的 **89.13%**；2019/2022 年 100% 有效，2020 年 98.88%，2021 年 96.94%，2023 年 92.69%。
- 各年均值 0.3874 / 0.3303 / 0.3678 / 0.3419 / 0.4058；95%CI 半宽 0.00042 / 0.00037 / 0.00041 / 0.00034 / 0.00045；中值合成均值 0.3672。
- 趋势（全图，至少 3 年有效）：均值 +0.00357、中位 +0.0041；全有效子集均值 +0.00446、中位 +0.0055。
- 8 类热点（阈值 0.50，分母 1,041,264）：no_pattern 138,634（13.31%）、persistent_hot 128,485（12.34%）、persistent_cold 532,463（51.14%）、new_hot 87,844（8.44%）、intensifying 32,448（3.12%）、historical_hot 61,161（5.87%）、diminishing 33,745（3.24%）、oscillating 26,484（2.54%）；8 类计数之和经断言等于 1,041,264。
- 阈值敏感性：0.45 时 new_hot=87,584、persistent_hot=174,985；0.50 时 87,844 / 128,485；0.55 时 87,406 / 88,016。
- 高值年数分布：0 年 51.14%、1 年 10.99%、2 年 8.01%、3 年 8.40%、4 年 9.13%、5 年 12.34%。
- 切片核查：new_hot 中心 103.9589°E, 30.6491°N（2019 NDVI 0.1603 → 2023 0.6638，高值 1/5，WorldCover 建成区）；diminishing 103.9470°E, 30.7061°N（0.8850 → 0.1439，高值 4/5，农田）；persistent_hot 103.9281°E, 30.6572°N（0.7941 → 0.8584，高值 5/5，树木）。

## 产物清单

- `outputs/summary.json`：全部关键数字、数据 SHA-256、检查项与耗时。
- `outputs/ndvi_year_stats.csv`：逐年有效像元数、有效率、均值、标准差、标准误与 95%CI 半宽。
- `outputs/pattern_summary.csv`：8 类热点类号、英文名、中文名、像元数、占比与判定规则。
- `outputs/threshold_sensitivity.csv`：0.45/0.50/0.55 三档阈值下的 new_hot、persistent_hot、diminishing、oscillating 计数与占比。
- `outputs/hotspot_categories.tif`：8 类热点 GeoTIFF（DEFLATE 压缩，EPSG:32648，10 m，NoData=255，0–7 对应 8 类）。
- `outputs/hotspot_categories.png`：8 类热点空间分布图 + 占比条形图（含规则说明与数据署名）。
- `outputs/ndvi_trend.png`：五年均值、逐像元趋势、年度均值±95%CI、趋势分档四联图。
- `outputs/hotspot_zoom_checks.png`：new_hot / diminishing / persistent_hot 三类切片核查图（2023 真彩色 TCI + 2019/2023 NDVI + 五年均值）。
- `outputs/hotspot_check_samples.csv`：切片核查样点坐标、高值年数、WorldCover 类别、首末 NDVI 与斑块像元数。
- `outputs/timespace_report.md`：完整实测报告（口径、表格、规则、边界与自检）。
- `outputs/ai_audit.md`：AI 审计与典型错误纠正记录。

## 数据、许可与边界

- 使用数据：`数据/03_遥感影像/ndvi_2019_2023_stack.tif`（主数据）、`ndvi_2019_103.92.tif`…`ndvi_2023_103.92.tif`（单文件核对，本脚本核对 2022 年）、`ndvi_2019_2023_median.tif`、`s2_S2A_20230903_TCI.tif`（核查底图）、`数据/05_土地覆盖/worldcover_2021_chengdu.tif`（参考类别）。
- 来源与许可：Sentinel-2 L2A（Copernicus，免费开放，见 `数据/许可/Copernicus_Sentinel_license.txt`）；ESA WorldCover 2021 v200（CC BY 4.0，见 `数据/许可/ESA_WorldCover_license.txt`）。
- 边界：年度 NDVI 为每年 7–9 月单景（5 个时点），受物候、残余云/阴影影响；趋势未做显著性检验；8 类分类是教学规则、非 Esri 官方 17 类，不构成生态或规划结论；“持续冷点”不等于生态差；高 NDVI 不等同绿地面积；未使用已弃用的 IO LULC 数据；真彩色仅 2023 年一景、WorldCover 为 2021 年，切片仅作影像目视对照。
- 数据署名：© Copernicus Sentinel-2；ESA WorldCover 2021 v200（CC BY 4.0）。

## 外部环境与预演说明

本集不涉及 Docker、PostGIS、GeoServer、QGIS GUI 等外部工具，全部步骤在本机用 GDAL + numpy/scipy/matplotlib 完成；无需预演降级。若要在 QGIS 中目视检查，可直接打开 `outputs/hotspot_categories.tif`（NoData 255，0–7 为 8 类）或配合同目录 `pattern_summary.csv` 查类别。

## 作业与自检

- 作业要求中的五年全有效掩膜、趋势图与均值表、8 类占比表、0.45/0.55 敏感性、三类切片核查、200 字局限说明和 AI 审计，均可由本示例的 `outputs/timespace_report.md`、`outputs/ai_audit.md` 与图件直接参考。
- 自检命令：`python 示例/第二季/2-13/run.py`，末尾应打印 `OK: valid_pct=89.13 new_hot=87844 persistent_hot=128485`；脚本内断言检查 8 类计数之和等于全有效像元数、GeoTIFF NoData 像元数等于全图减全有效。
- 结构校验：`python 示例/verify_examples.py --ep 2-13`。
