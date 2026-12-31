# 2-08｜地统计：变异函数与克里金——90 个平缓样点能告诉我们什么

- 对应视频文案：[2-08_地统计变异函数与克里金.md](../../../视频文案/第二季/2-08_地统计变异函数与克里金.md)
- 演示入口：`python 示例/第二季/2-08/run.py`（仓库根执行，支持任意 cwd；本机实测约 5 s）
- 本机实测状态：已实跑通过；普通克里金、指数拟合、LOOCV、网格预测与方差均为自写 numpy/scipy 实现，未依赖 gstat/R。
- 外部预演项：gstat / R 参考实现（环境前提，未在本机实跑）。

## 这一集演示什么

从 90 个由课程 DEM 采样派生的样点出发（491.24–532.00 m，均值 508.761 m，EPSG:32648），先验证样点与 DEM 同源，再计算 4,005 对样点的经验半变异函数（12 等分、11 个非空箱），网格搜索拟合指数模型（nugget=0、partial sill=400、range=30 km，**range 触及搜索上界**），用同一组样点做普通克里金留一交叉验证（LOOCV），并与 IDW（k=4/8 × p=1/2/3）、均值基线、二阶多项式趋势面（随机 5 折与 20 空间块）对比；再在 100 m 降采样网格上输出克里金预测面与方差，最后做去趋势与 range≤15 km 的选做敏感性。

**关键结论**：Kriging LOOCV RMSE=2.26 m，IDW k4p1=2.23 m，均值基线=9.48 m；90 个同源样点重建平缓高程场时，简单 IDW 并不比克里金差，“克里金一定最优/可替代高精度 DEM”的说法不成立；range=30 km 是搜索上界，不能当真实空间相关尺度；克里金方差只是插值方差项，不是总不确定性。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：读取样点与 DEM，确认同源 | 读 90 行 CSV 与 DEM（1640×1290、10 m、EPSG:32648、Float32）；按坐标取 DEM 像元与 elev_m 比较 | 同源最大残差 0.0049 m、RMS 0.0027 m；`samples_and_dem.png`、`summary.json` |
| 步骤 2：经验半变异函数 | 两两 4,005 对，距离 km，γ=0.5(z_i-z_j)²，12 等分边（0–0.6×max h）得 11 个非空箱 | `empirical_variogram.csv`、`variogram_fit.png`；半方差 3.37→153.90，点对 46–409 |
| 步骤 3：拟合指数模型 | 网格搜索 nugget 0–200、partial sill 50–1200、range 2–30 km 最小 SSE | `exponential_fit`：nugget=0、partial_sill=400、range=30 km（触上界）、sill=400 |
| 步骤 4：普通克里金 LOOCV | 对每个 i 用其余 89 点构建协方差增广矩阵解权重，Σλ=1 | `loocv_comparison.csv`；RMSE=2.260 m、MAE=1.773 m；均值基线 9.485 m |
| 步骤 5：IDW 与趋势面对比 | IDW k=4/8×p=1/2/3 LOOCV；二阶多项式趋势面随机 5 折 + 20 分位空间块 CV | `loocv_comparison.csv`、`interpolation_comparison.png`；IDW 2.225–2.516 m；趋势面 R²=0.9488、随机 5 折 2.223 m、20 块 2.369 m |
| 步骤 6：插值表面与不确定性（需预演网格计算） | 在 DEM 范围 100 m 网格（164×129）对样点包围盒外扩 2 km 内 21,156 像元做普通克里金预测与方差；写 DEFLATE GeoTIFF | `kriging_pred.tif`、`kriging_var.tif`、`kriging_surface.png`；预测 491.32–532.08 m、与 DEM(100 m) RMSE=2.51 m；方差 0.19–42.38 m²，远离样点处大 |
| 步骤 7（选做）：去趋势与参数敏感性 | 二阶趋势面残差再拟合半变异函数并做“残差克里金+趋势面”LOOCV；range 上限收窄 15 km 重拟合并做 LOOCV | 残差半方差首末 2.71/4.47、拟合 psill=50/range=30，LOOCV 2.198 m；≤15 km 拟合 range=13 km、psill=200，LOOCV 2.284 m |

## 运行方式

依赖 Python 3.12、numpy 2.x、pandas、scipy、GDAL(osgeo)、matplotlib 与中文字体；无需联网、无需 gstat/R。执行 `python 示例/第二季/2-08/run.py`，约 5 s（本机 5.16 s）；种子 20261227。网格计算为控制耗时采用 100 m 降采样（164×129），并仅在样点包围盒外扩 2 km 内预测，其余为 NoData -9999；如需全分辨率 10 m 可自行改 `cell=10.0`（耗时显著增加）。

## 实测结果（真实运行）

- 样点 90 行；elev_m 491.24–532.00 m、均值 508.761；DEM 1640×1290、10 m、Float32、NoData -9999，高程 483.364–544.958 m、均值 508.864、标准差 9.532；同源残差最大 0.0049 m。
- 经验半变异函数：4,005 对、11 个非空箱；本脚本 12 等分边（0–0.6×max h）中点口径的箱中心 0.50/1.51/2.52/3.53/4.54/5.54/6.55/7.56/8.57/9.57/10.58 km（与文案 0.58/1.61/… 的小数位差异来自箱界实现，半方差值与点对数一致）；半方差 3.37、9.82、13.08、23.71、30.80、45.89、67.00、78.03、105.38、131.38、153.90；每箱点对 46–409。
- 指数拟合：nugget=0、partial_sill=400、range=30 km（搜索上界）、sill=400、SSE=4011.21。
- LOOCV RMSE（m）：Kriging 2.260；IDW k4p1 2.225、k4p2 2.344、k4p3 2.491、k8p1 2.484、k8p2 2.429、k8p3 2.516；均值基线 9.485。
- 趋势面：二阶多项式样本内 R²=0.9488；随机 5 折 RMSE 2.223 m、20 空间块 RMSE 2.369 m。**与文案 2.44 / 2.38 的差异**来自单次随机划分与块划分口径不同（文案未给出具体随机折/块代码），本示例按固定种子 20261227 单次随机 5 折与 4×5 分位块如实报告。
- 网格预测：164×129 @100 m、有效 21,156 像元；预测 491.32–532.08 m；与 100 m 粗采样 DEM 的 RMSE=2.51 m；方差 0.19–42.38 m²，样点附近趋于 0、远离样点处最高。
- 去趋势：残差半方差 2.71→4.47（显著低于原始 153.90）；残差拟合 psill=50、range=30 km（仍触上界）；“残差克里金+趋势面”LOOCV=2.198 m。range≤15 km：拟合 range=13 km、psill=200、SSE=5440.59，LOOCV=2.284 m。
- 与文案自检对齐：90、491.24、532.00、508.761、IDW k4p1 2.23、Kriging 2.26、均值 9.48 均一致（±0.01 四舍五入范围内）。

## 产物清单

| 文件 | 说明 |
|---|---|
| `outputs/summary.json` | 关键数字、拟合参数、LOOCV 表、表面统计与自检项 |
| `outputs/empirical_variogram.csv` | 11 个分箱的边界、中心距离、半方差与点对数 |
| `outputs/loocv_comparison.csv` | Kriging/IDW/均值/趋势面 RMSE 与 CV 口径对照表 |
| `outputs/kriging_pred.tif` | 100 m 降采样普通克里金预测面（Float32、EPSG:32648、DEFLATE、NoData -9999） |
| `outputs/kriging_var.tif` | 100 m 克里金插值方差（Float32、DEFLATE、NoData -9999） |
| `outputs/variogram_fit.png` | 经验半变异函数 + 指数拟合曲线 + 去趋势残差半方差对照 |
| `outputs/interpolation_comparison.png` | 10 种方法/口径 RMSE 对比柱状图 |
| `outputs/samples_and_dem.png` | 90 个样点在成都 DEM 上的分布与高程直方图 |
| `outputs/kriging_surface.png` | 克里金预测面与方差图（标注数据署名与限制） |

## 数据、许可与边界

- 使用数据：`数据/04_DEM与地形/dem_sample_points.csv`、`数据/04_DEM与地形/dem_chengdu_30m.tif`、`数据/04_DEM与地形/dem_dujiangyan_30m.tif`（作为山区对照，**不用于插值**）、`数据/04_DEM与地形/README.md`、`数据/许可/Mapzen_SRTM_license.txt`。署名：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0；底层 NASA/USGS SRTM）。
- 样点由课程 DEM 采样派生（同源，非独立高程测量），DEM 为约 30 m 源数据重采样到 10 m 网格；LOOCV 只反映“90 点重建平滑高程场”的相对方法差异，不代表可替代工程测量 DEM（DEM 垂直精度约 ±10 m）。
- 都江堰山区 839.5–2862.3 m 与样点范围差异巨大，本示例不将预测外推到山区；预测面限定在样点包围盒外扩 2 km。克里金方差仅插值方差项，不含 DEM/样点代表性/模型选择等不确定性。
- 文件名 `dem_chengdu_30m.tif` 的像元实际为 10 m（约 30 m 源数据重采样），已在步骤 1 断言；所有结果仅用于方法教学，不用于工程、灾害或规划决策。

## 外部环境与预演说明

- **gstat / R 参考实现**未安装，属环境前提、未在本机实跑；本示例以 numpy/scipy 自写普通克里金、指数拟合与 LOOCV 等价实现，并在 `summary.json` 保留完整参数与数值供审查。
- 若需 gstat 对照预演（未实跑）：
  ```r
  # 环境前提，未在本机实跑
  library(gstat); library(sp)
  v <- variogram(elev_m ~ 1, pts); fit <- fit.variogram(v, vgm(400, "Exp", 30000, 0))
  ```
- 网格计算为 100 m 降采样预演（21,156 像元）；全 10 m 约 211.6 万像元，文案已提醒逐像元全量解方程耗时过长，本示例主动降采样并在 README 说明。

## 作业与自检

- 支撑作业《插值对比小报告》：经验变异函数（`empirical_variogram.csv`）、指数拟合参数（nugget=0/psill=400/range=30）、普通克里金 LOOCV（2.260 m）、IDW/均值/趋势面对比、预测面与不确定性图，以及参数触界、同源限制与去趋势加餐。
- 自检：`python 示例/第二季/2-08/run.py` 应打印 `[CHECK] PASS`（90、491.24、532.00、508.761、11 箱、拟合 (0,400,30)、Kriging 2.26、IDW k4p1 2.23、均值 9.48）并生成 `outputs/summary.json`。
- 限制声明要点：不外推山区、不宣称替代高精度 DEM、不把状态/参数当真实物理参数、不把插值方差当总不确定性。
