# 1-19｜LiDAR 点云：从点云到 DEM

- 对应视频文案：[1-19_LiDAR点云：从点云到DEM.md](../../../视频文案/第一季/1-19_LiDAR点云：从点云到DEM.md)
- 演示入口：`python 示例/第一季/1-19/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（Python 3.12、PDAL 2.10.0、GDAL 3.13.4、pandas、numpy、matplotlib；约 10–11 秒；outputs 约 1.1 MB）
- 外部预演项：QGIS / CloudCompare 点云可视化（环境前提，未安装/未在本机实跑；以真实点云统计与渲染替代）

## 这一集演示什么

用 USGS 3DEP 马里兰小样区（`MD_PotomacP2_TB_2021`，约 390 m × 390 m 裁切框、实际地面覆盖约 293 m × 300 m，**不是成都**）的一对点云与两版 DEM，完整走一遍“点云质检 → 分类口径 → DEM 对比 → 坐标系陷阱”的流程：先读取 `lidar_plot.laz`（782,682 点，EPSG:3857，dataformat_id 7 含 RGB）与分类被清零的 `lidar_plot_raw.laz` 头信息；用 PDAL 导出**精简维度** CSV（只保留 X/Y/Z/Classification/ReturnNumber，写入系统临时目录并在运行结束删除，不留下 122 MB 全维度 CSV），统计分类直方图与各分类 Z；再核对两版 DEM 的尺寸、值域、均值、标准差与有效像元比例；用 `gdalwarp -t_srs EPSG:32618 -tr 2 2` 验证 3857 的 2 m 像元实际只对应地面约 1.54 m，不能直接在 3857 上算长度/面积/坡度；最后在 **PDAL 2.10 上实跑 SMRF 全流程**，重建 2 m DEM 并与提供的 `lidar_dem_smrf.tif` 对比，同时如实报告与 README 记录（290,073 地面点）的差异。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：查看两版点云头信息（本机实测） | `pdal info --summary` 读取 `lidar_plot.laz` 与 `lidar_plot_raw.laz`，比较点数、bounds、CRS、dataformat_id、压缩 | 两版均 782,682 点；bounds 完全一致（X −8,675,299.26~−8,674,919.30，Y 4,809,803.70~4,810,193.70，Z 104.16~294.72 m）；EPSG:3857；主点云 dataformat_id 7（含 RGB）、压缩 LAZ，raw 为 dataformat_id 1；`outputs/lidar_header_summary.json` |
| 步骤 2：导出 CSV 并统计分类直方图（本机实测） | `pdal translate` 导出精简 CSV（5 维 / 4 维），pandas 统计分类计数、Z 范围与均值；raw 验证 Classification 全 0 | 主点云 782,682 行；class 1=427,369、2=147,800、7=46,130、8=1,248、9=156,925、10=647、13=2,250、18=313（合计 782,682）；Z 104.16–294.72 m、均值 115.94 m；class 2 Z 108.85–118.86、均值 114.28；class 9 均值 109.00；class 18 Z 108.97–294.72、均值 117.84（高值离群线索，不直接解释为建筑高度）；raw 分类全 0；`outputs/classification_stats.csv`、`outputs/classification_histogram.png` |
| 步骤 3：查看两版 DEM 并计算有效像元（本机实测） | GDAL 读取两版 DEM，剔除 NoData=-9999 计算 min/max/mean/std/标准差与有效像元 | `lidar_dem.tif`：191×196、Float64、2 m、EPSG:3857、NoData −9999，108.85–118.783 m、均值 114.036、Std 2.489；有效 20,053/37,436 = 53.57%；`lidar_dem_smrf.tif`：190×196、105.229–118.97 m、均值 112.722、Std 3.459；有效 25,280/37,240 = 67.88%；网格差 1 列；`outputs/dem_stats.json`、`outputs/dem_comparison.png` |
| 步骤 4：重投影验证 3857 陷阱（本机实测） | `gdalwarp -t_srs EPSG:32618 -tr 2 2` 重投影主 DEM 并统计；按样区中心纬度计算 3857 比例因子与两点距离 | `outputs/lidar_dem_32618.tif`：152×156、2 m、EPSG:32618，有效 11,895/23,712 = 50.16%（文案记 11,894，差 1 像元），均值 114.033 m；中心约 39.6139°N，比例因子约 1.2981，3857 的 2 m 像元 ≈ 地面 1.54 m；3857 上 100 m ≈ 地面 77.17 m；`outputs/reprojection_check.json`、`outputs/reprojection_check.png` |
| 步骤 5：SMRF 分类与 DEM 生成（本机 PDAL 实跑；原稿标为环境前提/需预演） | 输入 `lidar_plot_raw.laz` → 表达式过滤 → `filters.smrf`（scalar 1.25 / slope 0.15 / threshold 0.45 / window 18 / cell 1.0）→ `Classification == 2` → `writers.gdal`（idw，2 m，radius 4，nodata −9999） | 实跑成功（约 3 秒）：重分类地面点 297,984（README 记录 290,073，差 +7,911，参数/实现差异）；地面 Z 104.16–119.0 m、均值 111.65 m；重建 DEM 190×196、均值 112.708 m、有效 25,332/37,240 = 68.02%；与提供 `lidar_dem_smrf.tif` 共同有效 25,280 像元，均值差 −0.0228 m，RMSE 0.1223 m，最大绝对差 3.232 m（网格原点差约 0.73 m）；`outputs/smrf_run.json`、`outputs/smrf_dem_rebuilt.tif` |
| 步骤 6：环境前提与替代方案 | 记录 QGIS/CloudCompare 不可用；对照成都/都江堰 DEM 元数据（非本样区）；用真实点云统计与栅格渲染替代 GUI 可视化 | `outputs/other_dems.json`：成都 1640×1290、483.364–544.958 m、均值 508.864 m；都江堰 1550×1463、839.505–2862.285 m、均值 1539.312 m（均 Mapzen/SRTMGL1，CC BY 4.0，仅作对照）；`outputs/classification_histogram.png`、`outputs/dem_comparison.png`、`outputs/reprojection_check.png` |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-19/run.py
```

- 依赖：Python 3.12、PDAL 2.10 CLI（`pdal`）、GDAL 3.13+（`osgeo.gdal` 与 `gdalwarp`）、pandas、numpy、pyproj、matplotlib。
- 运行时间：本机约 10–11 秒（PDAL 导出精简 CSV 约 3–4 秒，SMRF 约 3 秒）；outputs 约 1.1 MB，**无大文件残留**。
- 临时文件：精简 CSV（约 33.6 MB）与 SMRF 地面点 CSV 写入系统 **ASCII 临时目录**（`tempfile.mkdtemp(prefix='gis_119_')`），在 `finally` 中删除；不写入仓库、不作为交付物。若本集目录存在 `_tmp/` 也会在结束时清理。
- 不联网；不修改原始点云与 DEM；`outputs/` 仅覆盖本集产物。
- 注意：PDAL `writers` 对含中文路径会报编码错误，因此 run.py 特意使用系统 ASCII 临时目录；本机数据路径含中文时 `readers.las` 读取正常，但建议整体迁移到英文路径更稳妥。

## 实测结果

本机实跑（2026-12-30，PDAL 2.10.0 / GDAL 3.13.4）关键数字与文案预期一致，脚本内 `du.check` 断言全部 PASS：

- 头信息：两版均 782,682 点，bounds 相同（X −8,675,299.26~−8,674,919.30、Y 4,809,803.70~4,810,193.70、Z 104.16~294.72 m）；EPSG:3857；主点云 dataformat_id 7、压缩；raw 为 dataformat_id 1。
- 分类直方图：1=427,369；2=147,800；7=46,130；8=1,248；9=156,925；10=647；13=2,250；18=313；合计 782,682。Z 全局 104.16–294.72 m，均值 115.94 m；class 2 Z 108.85–118.86、均值 114.28 m；class 9 Z 均值 109.00 m；class 18 Z 108.97–294.72、均值 117.84 m。raw CSV 782,682 行且分类全 0。
- DEM：`lidar_dem.tif` 191×196、Float64、2 m、EPSG:3857、NoData −9999，108.85–118.783 m、均值 114.036 m、Std 2.489 m、有效 20,053/37,436（53.57%）；`lidar_dem_smrf.tif` 190×196、105.229–118.97 m、均值 112.722 m、Std 3.459 m、有效 25,280/37,240（67.88%）；网格差 1 列。
- 重投影：`lidar_dem_32618.tif` 152×156、2 m、EPSG:32618，有效 11,895/23,712（50.16%，文案记 11,894，差 1 像元），均值 114.033 m；中心约 39.6139°N，3857 比例因子 1.2981，2 m 像元 ≈ 地面 1.54 m（文案约 1.55 m），3857 上 100 m ≈ 地面 77.17 m。
- SMRF（本机实跑）：地面点 297,984（README 记录 290,073，差 +7,911）；地面 Z 104.16–119.0 m、均值 111.65 m；重建 DEM 190×196、均值 112.708 m、有效 25,332/37,240（68.02%）；与提供对照 DEM 共同有效 25,280 像元，均值差 −0.0228 m，RMSE 0.1223 m，最大绝对差 3.232 m。
- 其他 DEM：成都 1640×1290、483.364–544.958 m、均值 508.864 m；都江堰 1550×1463、839.505–2862.285 m、均值 1539.312 m（仅对照）。
- 与文案差异说明：① 重投影有效像元文案 11,894，本机实测 11,895（差 1 像元，边界重采样差异），占比同为 50.16%；② 原稿将 SMRF 全流程标为“环境前提/需预演、未在本机完整实测”，本示例在 PDAL 2.10 实测成功，地面点数与 README 的 290,073 存在差异（297,984，差 7,911），DEM 与对照版本均值差仅 0.02 m 级但最大差 3.23 m 且网格原点相差约 0.73 m；③ 2 m 3857 像元地面约 1.54 m（文案约 1.55 m）。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：头信息、分类、DEM、重投影、SMRF 实跑、其他 DEM、数据边界 |
| `outputs/results.md` | 人读版实测结果（步骤 1–6） |
| `outputs/lidar_header_summary.json` | 两版点云 PDAL 头信息（点数、bounds、CRS、dataformat_id、压缩、维度） |
| `outputs/classification_stats.csv` | 各分类计数、占比、Z 范围与均值（8 个分类） |
| `outputs/dem_stats.json` | 两版 DEM 的尺寸、像元、值域、均值、标准差、有效像元与口径说明 |
| `outputs/reprojection_check.json` | 重投影 DEM 统计、中心纬度、3857 比例因子、像元地面大小与 100 m 距离对照 |
| `outputs/reprojection_check.png` | EPSG:3857 与 EPSG:32618 两版 DEM 对照图（含 1.54 m 与 50.16% 标注） |
| `outputs/smrf_run.json` | SMRF 实跑记录：参数、耗时、地面点数、与 README 差异、重建 DEM 统计、与对照 DEM 差值 |
| `outputs/smrf_dem_rebuilt.tif` | 本机 PDAL SMRF 重建的 2 m DEM（190×196，idw，DEFLATE，NoData −9999，约 182 KB，仅作对照） |
| `outputs/other_dems.json` | 成都/都江堰 DEM 元数据（Mapzen/SRTMGL1，CC BY 4.0，仅作对照） |
| `outputs/classification_histogram.png` | 分类直方图（对数刻度）与各分类 Z 范围/均值图（含 class 18 离群说明） |
| `outputs/dem_comparison.png` | 两版 DEM 渲染、有效像元掩膜、高程分布直方图（2×2） |
| `outputs/lidar_dem_32618.tif` | gdalwarp 重投影到 EPSG:32618 的 2 m DEM（152×156，DEFLATE，约 89 KB） |
| `ops/smrf_pipeline.json` | PDAL SMRF 管线模板（参数与数据 README 一致；中文路径下请在 ASCII 临时目录运行） |
| `ops/run_smrf.ps1` | 独立运行 SMRF 的说明脚本（推荐直接运行 run.py 复现） |
| `config/smrf_params.json` | SMRF 参数、输出设置与已知差异说明 |

## 数据、许可与边界

- `数据/06_点云与无人机/lidar_plot.laz`、`lidar_plot_raw.laz`、`lidar_dem.tif`、`lidar_dem_smrf.tif`：USGS 3DEP `MD_PotomacP2_TB_2021`（公有领域），美国马里兰 Poolesville 附近（约 39.61°N、−77.93°W）；**不是成都**。点云原生 EPSG:3857，裁切框约 390 m × 390 m、实际地面覆盖约 293 m × 300 m，不能外推到整个测区。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`、`dem_dujiangyan_30m.tif`：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0），仅作对照，地点/类型/来源均与马里兰 LiDAR 不同。
- **重要边界**：① EPSG:3857 非等距投影，不能直接算长度、面积、坡度、体积；本区应重投影到 EPSG:32618 后再算；② 原始 class 2（147,800 点）与 SMRF 重分类地面点（本机 297,984；README 记录 290,073）是两个口径；③ SMRF 可能把水体/低矮地物误判为地面（class 9 水体 156,925 点，Z 均值 109.00 m），主 DEM 仍以 `lidar_dem.tif` 为准，SMRF 版仅作对照；④ 两版 DEM 网格差 1 列，均值不能直接断言“谁更准”；⑤ 未做填洼、平滑与坡度分析；⑥ class 18 的 294.72 m 为高值离群线索，不直接解释为真实建筑高度；⑦ 点云仅覆盖小样区，不外推到马里兰全州或成都。

## 外部环境与预演说明

- **QGIS / CloudCompare 点云可视化**（环境前提，未安装/未在本机实跑）：本机未在 QGIS 或 CloudCompare 中打开点云；本示例用真实点云统计与栅格渲染（分类直方图、两版 DEM、有效掩膜、重投影对照）替代，并在图面标注来源与“非本航片重建成果”。
- **SMRF 全流程**：原稿标为“环境前提，需预演，未在本机完整实测”。本示例使用本机已有的 PDAL 2.10 实际跑通（约 3 秒），产物 `outputs/smrf_dem_rebuilt.tif` 仅作对照；与 README 口径的差异已在 `outputs/smrf_run.json` 与 README 中如实报告。若在无 PDAL 的环境运行，run.py 会将 SMRF 记录为 `executed=false` 并继续其余步骤（但 `meta.outputs` 中的 `smrf_dem_rebuilt.tif` 需在 PDAL 环境中生成）。
- 降级路径：无 GUI 时以统计表 + 渲染图展示；PDAL 不可用时，头信息/分类/SMRF 步骤降级记录，DEM 与重投影仍可由 GDAL 完成。

## 作业与自检

- 作业“USGS 3DEP 马里兰小样区点云质检与 DEM 对比报告”：`outputs/results.md` 为报告正文（点数、分类、Z 极值、DEM 统计对比、3857 陷阱与重投影验证、SMRF 实跑与差异）；`outputs/classification_stats.csv` 为分类直方图数据；`outputs/classification_histogram.png`、`outputs/dem_comparison.png`、`outputs/reprojection_check.png` 为渲染与有效像元掩膜；`ops/smrf_pipeline.json` 为可复用 PDAL 管线。
- 自检命令：

```powershell
python 示例/第一季/1-19/run.py
python 示例/verify_examples.py --ep 1-19
# 独立核对：
pdal info --summary 数据/06_点云与无人机/lidar_plot.laz
gdalinfo -stats 数据/06_点云与无人机/lidar_dem.tif
```

脚本断言覆盖：PDAL 可用与 ASCII 临时目录、两版点数与 bounds 一致、主点云 dataformat_id 7/EPSG:3857/压缩、精简 CSV 行数与分类计数（8 类合计 782,682）、Z 104.16–294.72/均值 115.94、raw 全 0、两版 DEM 尺寸/均值/标准差/有效像元、重投影 152×156/2 m/EPSG:32618/有效 11,895/均值 114.033、SMRF 实跑地面点与对比统计、成都/都江堰 DEM 元数据。全部通过后退出码为 0。
