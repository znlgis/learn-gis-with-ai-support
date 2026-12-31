# 2-04｜分析报告与不确定性：从结果到结论

- **对应视频文案**：[2-04_分析报告与不确定性.md](../../../视频文案/第二季/2-04_分析报告与不确定性.md)
- **演示入口**：从仓库根执行 `python 示例/第二季/2-04/run.py`（任意 cwd 亦可；本机实测约 4.3 秒）。
- **本机实测状态**：已验证（`verified: true`），步骤 1–6 全部实跑；`report_check.py` PASS，`pytest` 4 项通过；outputs 0.65 MB。
- **外部预演项**：GeoDa、esda/libpysal（可选对照）——环境前提，未在本机实跑；主线用 numpy/scipy/geopandas 自写，已列于 `meta.unverified_external`。

## 这一集演示什么

以 GeoDa Columbus 49 个街区（1980 年口径）为例，把“一个 R² 就下结论”拆成可复核的证据链：样本内 OLS（β=[68.619, −1.597, −0.274]，R²=0.552），随机 5 折交叉验证（RMSE 12.79、R² 0.403，并用 200 个种子说明 0.21–0.53 的波动），空间分块 3×3 交叉验证（块大小 4–7，RMSE 12.60、全样本均值基准 R² 0.421、块内均值基准 R² 0.117；另给 `pd.qcut` 对照 12.68/0.414 说明分箱实现影响），以及探索性 LISA 与全局 Moran's I（0.5002，999 次置换 p=0.001）。再用 2019–2023 年度 NDVI 堆栈展示“时序不确定性”补充案例。最终产出一页纸 `report.md`，用 `report_check.py` 自动审计样本量、三种 R² 口径、不可推断/局限小节与因果化措辞，并记录 AI 初稿常见越界与修改（`AI_AUDIT.md`）。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：读取与核对 Columbus 数据 | `geopandas.read_file` 读 49 个 Polygon；断言字段、total_bounds 为局部平面坐标 [5.875, 10.789, 11.287, 14.742]；核对均值与 `area_km2` 误投影陷阱 | `outputs/descriptive_stats.csv`、`outputs/summary.json`；n=49，HOVAL 均值 38.436、INC 14.375、CRIME 35.129；`area_km2` 均值约 43,563 km²（无真实物理意义） |
| 步骤 2：描述统计与 OLS | numpy 最小二乘 + scipy t 分布求 se/t/p；另算调整 R²、残差均值与 INC–HOVAL 相关 | `outputs/ols_results.json`；β=[68.619, −1.597, −0.274]；R²=0.552（调整 0.533）；t=[14.49, −4.78, −2.65]；p=[<0.001, <0.001, 0.011]；corr(INC, HOVAL)=0.50；残差均值 −0.0000 |
| 步骤 3：随机 5 折交叉验证 | `KFold(n_splits=5, shuffle=True, random_state=42)` 手写循环；额外扫描 200 个种子并留直方图 | `outputs/cv_results.json`、`outputs/cv_comparison.png`；seed 42 RMSE 12.79、R² 0.403；200 种子 RMSE 11.35–14.73、R² 0.21–0.53（均值 0.436） |
| 步骤 4：空间分块交叉验证 | `KBinsDiscretizer(n_bins=3, strategy='quantile', encode='ordinal')` 对 cx_m/cy_m 分箱，`blk=b0*3+b1`，每折留一整块；另用 `pd.qcut` 做实现对照 | `outputs/cv_results.json`、`outputs/cv_block_details.csv`、`outputs/spatial_blocks_lisa.png`；块大小排序 [4,4,5,5,6,6,6,6,7]，RMSE 12.60、R² 全样本基准 0.421、块内基准 0.117；qcut 块 [4,4,5,5,5,6,6,6,8]，RMSE 12.675、R² 0.414 |
| 步骤 5：LISA 与分组对比（探索性） | shapely 构造 queen 邻接（共享边或点，236 条有向邻接，无孤立）；行标准化；全局 Moran's I + 999 次置换；经典条件置换 LISA（seed 42，双侧 p≤0.05）并比较 HH 与其余街区 INC/HOVAL（Welch t 检验） | `outputs/global_moran_crime.json`、`outputs/lisa_results.csv`、`outputs/lisa_results.json`、`outputs/spatial_blocks_lisa.png`；I=0.5002、p=0.001、sim 均值 −0.0241、SD 0.0913；本实现 LISA HH 10 / LL 3 / LH 1 / ns 35（HH POLYID 11/15/16/18/24/25/26/28/29/37），与文案参考 HH 7 不同，已如实说明；HH INC 10.25 vs 15.43（Welch p=0.0011），HOVAL 30.66 vs 40.43（p=0.115） |
| 步骤 6：写出结论并审计（流程） | `run.py` 自动生成 `report.md`；`report_check.py` 检查样本量/年份、三种 R² 口径、不可推断/局限小节，并审计“导致/证明/必然/一定” | `outputs/report.md`、`outputs/report_check_output.txt`；`report_check: PASS`，因果化词命中 0 处；NDVI 5 年堆栈补充写入 `ndvi_stats.json` 与 `ndvi_uncertainty.png` |
| 可选环境前提 | GeoDa / esda / libpysal 对照：未安装、未实跑；主线不依赖 | `meta.unverified_external` 与 README 如实标注；如需对照，先 `pip install esda libpysal` 并先对齐“行标准化、置换次数、双侧/单侧”口径 |

## 运行方式

```powershell
# 仓库根执行；任意 cwd 均可
python 示例/第二季/2-04/run.py
python 示例/第二季/2-04/report_check.py     # 独立自检报告
python -m pytest 示例/第二季/2-04/tests -q   # run.py 末尾也会自动跑
```

- **依赖**：Python 3.12 + numpy + pandas + geopandas + scipy + scikit-learn（仅 KFold/KBinsDiscretizer）+ matplotlib + GDAL（读 NDVI）+ pytest；不需要 statsmodels、GeoDa、esda。
- **预计耗时**：本机约 4.3 秒（OLS/CV/200 种子/LISA 合计约 1.5 s，出图约 2 s）。随机部分固定 `random_state=42` 与 `default_rng(42)`，结果确定。
- **联网**：不需要；输出只写本集 `outputs/`。

## 实测结果（本机实跑）

- **数据**：49 个 Polygon，字段含 HOVAL/INC/CRIME/OPEN/PLUMB/DISCBD/cx_m/cy_m/area_km2；total_bounds = [5.875, 10.789, 11.287, 14.742]（局部平面坐标，非经纬度，不作位置图）。均值 HOVAL 38.436、INC 14.375、CRIME 35.129；CRIME 范围 0.178–68.892。
- **OLS**：β = [68.619, −1.597, −0.274]；se = [4.7354, 0.3341, 0.1032]；t = [14.49, −4.78, −2.65]；p = [<0.001, <0.001, 0.011]；样本内 R²=0.552、调整 R²=0.533、σ≈11.08；残差均值 0；corr(INC, HOVAL)=0.50。
- **随机 5 折**（seed 42）：RMSE 12.792、R² 0.403；200 个种子（seed 42 与 0–198）RMSE 11.351–14.730、R² 0.209–0.530，均值 R² 0.436。
- **空间块 3×3**：块大小（排序）[4,4,5,5,6,6,6,6,7]；RMSE 12.602；全样本均值基准 R² 0.421、块内均值基准 R² 0.117；`pd.qcut` 对照块 [4,4,5,5,5,6,6,6,8]、RMSE 12.675、R² 0.414（两位显示 12.68；文案 ≈12.67 为截断，差异在 0.01 内）。
- **空间依赖**：queen 有向邻接 236、无孤立、对角线 0；CRIME 全局 Moran's I=0.5002（通式同值），999 次置换 p=0.001，零分布均值 −0.0241、SD 0.0913，E[I]=−0.0208。
- **LISA（探索性）**：本实现（经典条件置换，固定 z_i，从其余 48 个值无放回抽邻居数，999 次，双侧 p≤0.05）HH 10、LL 3、LH 1、HL 0、ns 35；HH POLYID 11/15/16/18/24/25/26/28/29/37；HH 平均 INC 10.25 vs 其余 15.43（Welch t=−3.70，p=0.0011）；HH 平均 HOVAL 30.66 vs 其余 40.43（p=0.115）。**与文案参考值（HH 7、LL 3、LH 1、ns 38；HH 名单 11/15/16/25/28/29/30）不同**：文案已注明 LISA 未校正、不同实现可能不同；本示例按自己的条件置换实现如实报告，不硬凑。两者都指向“HH 集中在若干相邻高犯罪街区、其余街区 INC 较低”，但具体显著街区对置换实现敏感。
- **NDVI 补充**：2019–2023 有效像元比例 100.00% / 98.88% / 96.94% / 100.00% / 92.69%，均值 0.3874 / 0.3303 / 0.3678 / 0.3419 / 0.4058（与文案数据表一致）；单景年度值受物候与残余云影响，不能当严格变化检测。
- **报告自检**：`report_check: report_chars≈3,500 n=49 R2=[0.552, 0.403, 0.421, 0.117]`、不可推断/局限小节 OK、因果词（导致/证明/必然/一定）命中 0 处、PASS；`pytest` 4 passed。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：描述统计、OLS、随机/空间块 CV、全局 Moran、LISA、NDVI、报告自检与测试结果 |
| `outputs/ols_results.json` | OLS 系数、标准误、t、p、R²、调整 R²、σ、INC–HOVAL 相关与口径说明 |
| `outputs/descriptive_stats.csv` | 各变量 min/max/mean/std |
| `outputs/cv_results.json` | 随机 5 折（seed 42）、200 种子扫描（含 r2_list/rmse_list）、KBins 空间块明细、qcut 对照 |
| `outputs/cv_block_details.csv` | 空间块每折的测试样本数与 RMSE |
| `outputs/lisa_results.csv` | 49 个街区的 POLYID、NEIG、CRIME、z、局部 Ii、条件置换 p、聚类类别（HH/LL/LH/HL/ns） |
| `outputs/lisa_results.json` | LISA 计数、HH/LL/LH 名单、分组均值、Welch 检验、置换参数、与文案参考值差异说明 |
| `outputs/global_moran_crime.json` | 全局 Moran's I（行标准化/通式）、999 次置换 p、零分布均值/SD、E[I]、S0、seed |
| `outputs/ndvi_stats.json` | 2019–2023 年度 NDVI 有效比例、均值、SD、min/max 与边界说明 |
| `outputs/report.md` | 一页纸分析报告：数据范围与年份、方法与结果、三种证据、空间依赖与分组、结论强度分级、不可推断事项/如果错了最可能错在哪 |
| `outputs/report_check_output.txt` | `report_check.py` 的自检输出（PASS、因果词 0 处） |
| `outputs/diagnostics.png` | 三面板：样本内拟合散点、残差 vs 预测、随机 CV vs 空间块 CV 预测对比 |
| `outputs/spatial_blocks_lisa.png` | 双面板：3×3 空间块划分（标注块号与样本数）、LISA 聚类图（标注 POLYID；明确“局部平面坐标，非经纬度，不作位置图”） |
| `outputs/cv_comparison.png` | 三种 R² 口径柱状对比 + 200 个种子 R² 直方图（标注 seed 42 与范围） |
| `outputs/ndvi_uncertainty.png` | 2019–2023 NDVI 均值±SD 与有效像元比例双面板 |
| `outputs/pytest_output.txt` | `pytest tests -q` 输出（4 passed） |
| `report_check.py` | 报告自检脚本：样本量、三种 R² 口径、不可推断/局限小节、因果化措辞审计；退出码 0/1 |
| `tests/test_report.py` | 4 个 pytest：OLS 数字、CV 数字、LISA/NDVI、报告与自检脚本 |
| `AI_AUDIT.md` | AI 典型翻车回答（只报样本内 R²、因果化、忽略 1980 与 49 样本）与本示例的逐条修改记录 |

## 数据、许可与边界

- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`：GeoDa Data & Lab Columbus 49 街区（1980 年普查/犯罪统计口径），教学研究免费使用，引用 Anselin (1988) Spatial Econometrics: Methods and Models；许可说明见 `数据/许可/GeoDa_Columbus_notice.txt`。坐标为局部平面坐标（5.875–11.287 × 10.789–14.742），**不是经纬度**，不能当真实位置制图或做真实距离/面积；`cx_m`/`cy_m`/`area_km2` 为误投影派生列，本示例仅用 `cx_m`、`cy_m` 做空间分块，不用 `area_km2` 做面积结论。
- `数据/03_遥感影像/ndvi_2019_2023_stack.tif`：Copernicus Sentinel-2 L2A 年度 NDVI 堆栈（2019–2023，5 波段、1159×1008、10 m、EPSG:32648、NoData −9999），免费开放、需署名；单景 7–9 月值、已按 SCL 去云，仍受物候/残余云影响，不能直接证明植被变化。
- **模型边界**：横断面 OLS 只说明“在本数据与本模型下”的相关，不是因果；n=49 且 1980 年单一截面，不能外推到 2026 年、成都或其他城市；HOVAL 与 INC 相关 0.50 存在共线性；LISA 49 次局部检验未做多重比较校正，仅探索性；随机 CV 会因相邻街区相似而偏乐观，空间块 CV 对分箱实现敏感（KBins 与 qcut 已对照）。
- `report.md` 显式列出“不可推断事项”与“如果错了最可能错在哪”，并声明不构成政策建议。

## 外部环境与预演说明

- **GeoDa、esda/libpysal（可选对照）**：本机未安装，未实跑；`meta.unverified_external` 已标注。预演环境可 `pip install esda libpysal` 后用 `libpysal.weights.Queen.from_dataframe` / `Rook` 与 `esda.Moran(y, w, permutations=999)` 对照 I 与 p，比较前须对齐行标准化、置换次数与单/双侧口径；本示例主线不依赖这些库，断网可复现。
- **statsmodels**：本机已装（0.15.0），但本示例主线的 OLS 用 numpy/scipy 自写，便于逐项核对自由度和 t 分布；未调用 statsmodels 不构成外部前提。

## 作业与自检

作业要求一页纸《分析报告》，含空间交叉验证或敏感性证据与边界声明，并提交复算脚本与 `AI_AUDIT.md`。本示例已满足：

1. 研究问题一句话可读，写明数据范围、年份（1980）与 49 个街区。
2. 结果数字可由脚本复现，同时报告样本内 R² 0.552、随机 5 折 R² 0.403（RMSE 12.79）与空间块 R² 0.421/0.117（RMSE 12.60）。
3. 至少一个空间交叉验证并解释含义：空间块显著低于随机 CV，说明相邻街区相似导致随机切分偏乐观；另给 200 种子波动 0.21–0.53。
4. 无因果化越界：`report_check.py` 审计“导致/证明/必然/一定”0 命中；报告含“不可推断事项与局限”和“如果错了最可能错在哪”。
5. `AI_AUDIT.md` 记录 AI 初稿问题与修改；`outputs/ai` 无需。

自检命令：

```powershell
python 示例/第二季/2-04/run.py
python 示例/第二季/2-04/report_check.py
python 示例/verify_examples.py --ep 2-04
```
