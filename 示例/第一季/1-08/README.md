# 1-08｜DEM 能做什么？从坡度到流域：把每一格高程算成地形结论

- 对应视频文案：[1-08 DEM 从坡度到流域](../../../视频文案/第一季/1-08_DEM从坡度到流域.md)
- 演示入口：`python 示例/第一季/1-08/run.py`（仓库根目录执行，也支持任意 cwd）
- 本机实测状态：步骤 1–5 已实跑并通过断言，`meta.verified=true`
- 外部预演项：步骤 6 WhiteboxTools 流域提取——环境前提，未在本机实跑；目标命令见 `config/whitebox_preview.md` 与 `pipeline/whitebox_reference.py`

## 这一集演示什么

这一集用两份真实 DEM（都江堰龙门山小流域、成都 30 m 重采样 10 m 网格）走完从“读高程”到“算地形结论”的全过程：先核对 DEM、坡度、山影的尺寸/类型/统计；查看 90 个抽样点并核对它们与成都 DEM 的关系；用 `gdaldem` 复现坡度与山体阴影并逐像元对比随带文件；用 Priority-Flood + epsilon 填洼并评估改变像元数与最大填深；最后用 D8 最陡下降算汇流累积，找到边界出口，提取上游流域与沟道阈值。

关键结论：都江堰 DEM 839.505–2862.285 m（均值 1539.312 m，中位 1487.474 m），坡度 0–84.872°（均值 27.809°，>15° 占 87.18%）；成都 DEM 483.364–544.958 m（均值 508.864 m，高差约 62 m），坡度均值 2.412°；`gdaldem` 复现坡度与随带文件最大差 0、复现山影在随带有效区最大差 0；填洼改变 24,300 像元（1.072%），最大填深 58.17 m；D8 最大汇流累积 1,550,633 像元 ≈ 155.06 km²，出口在第 0 行第 1335 列（高程约 840.3 m），上游流域占 DEM 226.77 km² 的 68.4%，沟道（≥1000 像元）34,962 像元 ≈ 3.50 km²。填洼与 D8 均为**本机 Python 参考实现**，不是 WhiteboxTools 输出。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：读取两份 DEM 与坡度、山影元数据 | 读取 5 个栅格，统计尺寸、类型、NoData、min/max/mean/std/median 与有效像元；坡度分级占比 | `outputs/dem_metadata.json`、`outputs/dem_stats.csv`；都江堰 DEM 1550×1463 Float32 10 m，839.505–2862.285 m，均值 1539.312，中位 1487.474；坡度 0–84.872° 均值 27.809；成都 DEM 483.364–544.958 m 均值 508.864；成都坡度 0–24.706° 均值 2.412；山影 101–238 均值约 180.005，有效 2,109,744（99.72%，边缘 5,856 NoData） |
| 步骤 2：查看抽样点 | 读 90 行样点，统计 elev_m，抽查 S001，并与成都 DEM 最近像元核对 | `outputs/sample_points_check.json`；90 行；elev 均值 508.76、最小 491.24、最大 532.00、标准差 9.54；S001 坐标与高程 502.95 一致；与最近像元最大差约 0.005 m（两位小数舍入，同源抽样，非独立精度验证） |
| 步骤 3：用 gdaldem 复现坡度与山体阴影 | 调用 `gdaldem slope ... -compute_edges` 与 `gdaldem hillshade ... -az 315 -alt 45 -compute_edges`，与随带文件逐像元比较 | `outputs/gdaldem_check.json`、`outputs/terrain_slope_dujiangyan.png`、`outputs/terrain_chengdu.png`；坡度最大绝对差 0；山影在随带有效区最大差 0（边缘 5,856 NoData 差异为边界处理不同） |
| 步骤 4（本机实测参考）：填洼前后对比 | Priority-Flood + epsilon（8 邻域，eps=1e-4）填洼，统计改变像元、填深；不覆盖原 DEM | `outputs/fill_sink_stats.json`、`outputs/hydrology_fill_flow.png`；改变 24,300 像元（1.072%），最大填深 58.17 m，全图平均 0.057 m，填洼后处处 >= 原 DEM；耗时约 7–8 秒 |
| 步骤 5（本机实测参考）：D8 汇流与边界出口流域 | D8 最陡下降（正交 10 m、对角 14.142 m）；汇流累积；取最大累积点为出口并反向标记上游流域；统计 ≥1000 像元沟道 | `outputs/d8_stats.json`、`outputs/hydrology_fill_flow.png`；最大累积 1,550,633 像元 ≈ 155.06 km²；出口 (0, 1335)，高程约 840.3 m；流域 155.06 km² 占 68.4%；沟道 34,962 像元 ≈ 3.50 km² |
| 步骤 6（需预演 / 环境前提）：WhiteboxTools 流域提取 | 环境前提，未在本机实跑；记录本机无 whitebox_tools，提供 5 条目标命令、参考脚本（缺工具时打印命令并返回 2）与验收清单 | `outputs/whitebox_environment.json`、`pipeline/whitebox_reference.py`、`config/whitebox_preview.md` |

## 运行方式

依赖：Python 3.12、GDAL 3.13+（`gdaldem`）、numpy、pandas、matplotlib（中文字体由 `示例/_shared/demo_utils.py` 自动选择）。无需联网，不修改 `数据/`；gdaldem 中间栅格写入系统临时目录并在读取后删除。

```powershell
python 示例/第一季/1-08/run.py
```

实测耗时约 11–18 秒（主要耗时为 Python 填洼 7–12 秒）。脚本无随机性；D8 平局按固定方向顺序处理，重复运行结果一致。

## 实测结果

- **都江堰 DEM**（dem_dujiangyan_30m.tif）：1550×1463，Float32，EPSG:32648，10 m，NoData=-9999，100% 有效；839.505–2862.285 m，均值 1539.312 m，中位 1487.474 m，标准差 364.343 m。
- **都江堰坡度**（slope_dujiangyan.tif）：0–84.872°，均值 27.809°；>15° 占 87.18%、>25° 占 57.80%、>35° 占 25.85%。
- **成都 DEM**（dem_chengdu_30m.tif）：1640×1290，Float32，10 m，100% 有效；483.364–544.958 m，均值 508.864 m，标准差 9.532 m，高差约 62 m。
- **成都坡度**（slope_chengdu.tif）：0–24.706°，均值 2.412°，90% 分位 4.30°。
- **成都山影**（hillshade_chengdu.tif）：Byte，NoData=0，101–238，有效均值约 180.005，有效像元 2,109,744（99.72%），边缘 5,856 个 NoData。
- **抽样点**：90 行，elev_m 均值 508.76 m、最小 491.24、最大 532.00、标准差 9.54；S001 (103.968075, 30.641591, x 401117.0, y 3390336.2, elev 502.95)。90 个样点与成都 DEM 最近像元最大差约 0.005 m、平均约 0.002 m（两位小数舍入），属同源抽样，**不能当作独立精度验证**。
- **gdaldem 复现**：复现坡度统计与随带文件最大绝对差 0，逐像元一致；复现山影（`-az 315 -alt 45 -compute_edges`）与随带 hillshade 在有效区（排除 5,856 个边缘 NoData）最大绝对差 0；复现文件全部 2,115,600 像元有效（全图均值 180.006），随带文件有效均值 180.005，差异来自是否加 `-compute_edges`，非算法差异。
- **填洼**：Priority-Flood + epsilon（8 邻域，eps=1e-4）；改变像元（填深 >0.01 m）24,300 个（1.072%）；最大填深 58.17 m；全图平均填深 0.0572 m；填洼后最小高程 840.606 m（原 839.505 m），处处 >= 原 DEM。
- **D8 汇流**：最大累积 1,550,633 像元 ≈ 155.06 km²；出口位于第 0 行第 1335 列（边界），高程约 840.3 m；出口上游流域 155.06 km²，占 DEM 226.77 km² 的 68.4%；累积 ≥1000 像元（约 10 km²）沟道 34,962 像元 ≈ 3.50 km²。该 155.06 km² 是**该小流域 DEM 内边界出口的上游流域**，不是整个都江堰或岷江流域面积。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：DEM/坡度/山影统计、样点、gdaldem 复现、填洼、D8、Whitebox 环境状态、产物字节数 |
| `outputs/dem_metadata.json` | 5 个栅格的尺寸、类型、NoData、像元、CRS 与统计，坡度分级占比 |
| `outputs/dem_stats.csv` | 5 个栅格统计的表格版（min/max/mean/std/median/有效像元/百分比） |
| `outputs/sample_points_check.json` | 90 个样点统计、S001 记录、与成都 DEM 最近像元差值核对 |
| `outputs/gdaldem_check.json` | 两条 gdaldem 复现命令、复现统计、与随带文件的逐像元差值及边缘 NoData 说明 |
| `outputs/fill_sink_stats.json` | 填洼算法、改变像元数/占比、最大与平均填深、耗时、可接受性备注 |
| `outputs/d8_stats.json` | D8 算法、最大汇流累积、出口行列与高程、流域面积与占比、沟道阈值统计 |
| `outputs/whitebox_environment.json` | WhiteboxTools 本机可用性（未安装）与 5 条目标命令（环境前提） |
| `outputs/terrain_slope_dujiangyan.png` | 都江堰坡度分级图（6 级图例）+ 高程图，含标题、数据署名、10 m 重采样与精度说明 |
| `outputs/terrain_chengdu.png` | 成都 DEM + 复现山影 + 坡度分布直方图（标均值 2.412°、90% 分位 4.30°） |
| `outputs/hydrology_fill_flow.png` | 填洼改变像元图（log10 填深）+ D8 汇流累积与红色出口上游流域边界、出口标注 |
| `outputs/terrain_notes.md` | 作业支撑说明：统计表、样点、复现与边缘差异、填洼评价、D8 限制、Whitebox 预演 |
| `pipeline/whitebox_reference.py` | 步骤 6 WhiteboxTools 参考脚本（未装时仅打印命令并返回 2；加 --run 才执行） |
| `config/whitebox_preview.md` | 步骤 6 WhiteboxTools 安装、5 条命令、验收对照与常见错误（环境前提，未在本机实跑） |

## 数据、许可与边界

- `数据/04_DEM与地形/dem_dujiangyan_30m.tif`、`dem_chengdu_30m.tif`、`slope_dujiangyan.tif`、`slope_chengdu.tif`、`hillshade_chengdu.tif`、`dem_sample_points.csv`：Mapzen Terrain Tiles / SRTMGL1（底层 NASA/USGS SRTM，Mapzen 汇总，CC BY 4.0），原始约 30 m，课程重采样至 10 m 网格；垂直精度约 ±10 m，仅用于教学，**不得用于工程测量**；**10 m 是网格分辨率，不是 10 m 真实地形精度**。
- 范围：都江堰 DEM 1550×1463（UTM 网格约 15.5×14.63 km，226.77 km²），成都 DEM 1640×1290（约 211.56 km²）；都江堰小流域高差约 2023 m，成都 AOI 高差约 62 m、地势平缓，讲坡度需说明。
- 边界：填洼与 D8 是本机 Python 参考实现，不是 WhiteboxTools 输出；WhiteboxTools 未安装、步骤 6 未实跑。最大填深 58.17 m 是被填像元的垫高幅度，不是真实洼地深度；D8 在平坦区对微小高程误差与平局方向敏感；155.06 km² 只是该 DEM 内边界出口上游流域，不代表整个都江堰或岷江流域；样点为同源抽样，不是独立高程精度验证。
- 公开使用须署名 Mapzen / SRTMGL1（CC BY 4.0）；数据说明见 `数据/04_DEM与地形/README.md`。

## 外部环境与预演说明

- 本机未安装 WhiteboxTools（`shutil.which('whitebox_tools')` 返回 None；`pipeline/whitebox_reference.py` 实测返回退出码 2），步骤 6 “WhiteboxTools 流域提取”未在本机实跑，已在 `meta.unverified_external` 如实标注，不伪造 Whitebox 数值或流向编码。
- 预演材料：`config/whitebox_preview.md`（安装、5 条命令、验收对照、常见错误）、`pipeline/whitebox_reference.py`（目标命令模板，缺工具时只打印命令）、`outputs/whitebox_environment.json`（本机状态与参考命令）。参数须以安装后的 `--help` 为准。
- 降级路径：本机用 GDAL `gdaldem` 复现坡度/山影、Python Priority-Flood 填洼 + D8 汇流完成步骤 1–5 的核心教学，报告与图件明确区分“本机参考实现”与“Whitebox 目标环境”。

## 作业与自检

对应作业：① 两份 DEM 高程与坡度统计；② 一张都江堰坡度或山体阴影分级图；③ 填洼前后差值统计并评价可接受性；④ 一个汇流/流域结果并写清出口点、算法、阈值与限制。

- ① 直接对照 `outputs/dem_stats.csv` 与 `outputs/dem_metadata.json`；关键：都江堰 839.505–2862.285 m、坡度均值 27.809°；成都 483.364–544.958 m、坡度均值 2.412°。
- ② 可用 `outputs/terrain_slope_dujiangyan.png` 或 `outputs/terrain_chengdu.png` 作参考，需含图例、单位、来源、分辨率（10 m 网格，源自约 30 m）。
- ③ 见 `outputs/fill_sink_stats.json`：24,300 像元（1.072%）、最大填深 58.17 m；评价要点见 `outputs/terrain_notes.md` 第 4 节（仅 1% 像元改变，但极端洼地被垫平，只作汇流输入、不覆盖原 DEM）。
- ④ 见 `outputs/d8_stats.json`：本机参考实现、出口 (0, 1335)、高程约 840.3 m、阈值 ≥1000 像元、流域 155.06 km²（68.4%），并注明不是整个都江堰/岷江流域、非 Whitebox 输出。
- 自检命令（应看到 Size is 1550, 1463、最小值 839.505、最大值 2862.285、均值 1539.312）：

```powershell
gdalinfo -stats 数据/04_DEM与地形/dem_dujiangyan_30m.tif | Select-String "Size is|STATISTICS_MINIMUM|STATISTICS_MAXIMUM|STATISTICS_MEAN"
```

- 完整复现：`python 示例/第一季/1-08/run.py` 应全部 `[CHECK] PASS` 且退出码 0；之后运行 `python 示例/verify_examples.py --ep 1-08` 校验结构。
