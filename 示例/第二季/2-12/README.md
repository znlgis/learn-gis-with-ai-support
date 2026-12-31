# 2-12｜空间回归与 GWR：相关不是因果

- 对应视频文案：[2-12_空间回归与GWR相关不是因果.md](../../../视频文案/第二季/2-12_空间回归与GWR相关不是因果.md)
- 演示入口：`python 示例/第二季/2-12/run.py`（仓库根执行，支持任意 cwd；本机实测约 3.6 s）
- 本机实测状态：已实跑通过；`libpysal`/`esda`/`mgwr` 未安装，OLS、HC1、Moran 置换与 GWR 全部自写 numpy/scipy 实现，相关外部库调用未在本机实跑。
- 外部预演项：libpysal/esda、mgwr（环境前提，未实跑）。

## 这一集演示什么

用 GeoDa Columbus 49 个街区（1980 年口径）复现本集完整流程：OLS（CRIME ~ INC + HOVAL + PLUMB + DISCBD）点估计、经典 SE 与 HC1 稳健标准误、R²/调整 R²/RSS/AICc；k=8 行标准化 kNN 权重的 Moran's I 999 次置换（CRIME 与 OLS 残差）及 k=6/8/12 敏感性；自适应 bisquare 权重 GWR（k=8/12/20/30）的 R²、AICc、RSS、系数范围与显著街区数、系数分面图；并以 HOVAL 为例展示经典 SE 与 HC1 下的显著性翻转。**所有图只画局部平面坐标示意，不叠加真实底图，不作真实位置图。**

**关键结论**：OLS R²=0.6855、调整 R²=0.6569、RSS=4225.8；HOVAL 系数 -0.2175 在经典 SE 下 p=0.0308 显著，但 HC1 稳健 SE 下 p=0.2441 不显著（显著性翻转）；CRIME 的 Moran's I=0.3967（双侧置换 p=0.001），OLS 残差 I=0.0258（双侧 p=0.705），说明模型吸收了大部分空间自相关但并非全部；GWR 的 R² 随带宽缩小从 k=30 的 0.8310 升到 k=8 的 0.9832，但 AICc 从 505.73 降到 236.53 的同时模型复杂度上升，k=8 的高 R² 不能单独当“模型更好”或因果证据。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 0：数据核对与坐标红线 | 读 `columbus` 图层 49 行；断言范围 [5.8749,10.7886,11.2874,14.7424] 为局部平面坐标；不用 `cx_m/cy_m/area_km2` 解释真实距离/面积 | `[CHECK] PASS`；`summary.json` 的 `crs_note` |
| 步骤 1：OLS 与 HC1 稳健标准误 | `np.linalg.lstsq` 拟合；经典 SE 与 HC1 三明治 SE；t 分布自由度 n-p；R²、调整 R²、RSS、AICc（公式注明） | `ols_coefficients.csv`、`ols_coefficients.png`；R²=0.6855、调整 R²=0.6569、RSS=4225.8；HOVAL classic p=0.0308 → HC1 p=0.2441 |
| 步骤 2：Moran's I 与置换检验（含残差） | kNN k=6/8/12 行标准化（沿用文案口径以 `cx_m/cy_m` 构造相对邻近，仅用于权重，不作距离解释）；999 次置换；主口径双侧 p=(#{|sim|≥|I|}+1)/(999+1)，同时保留上尾 p | `moran_results.csv`、`moran_simulation.png`；k=8：CRIME I=0.3967、双侧 p=0.001；残差 I=0.0258、双侧 p=0.705（置换均值 -0.0203、标准差 0.0585）；k=6/12 敏感性 |
| 步骤 3：GWR（自适应 bisquare 权重） | 自适应 bisquare：带宽=第 k+1 近邻距离×1.0001，每个位置 i 用全部 49 个观测加权回归；k=8/12/20/30 计算 R²、AICc、RSS、系数范围、|t|>1.96 显著数；k=45 逼近 OLS 验证 | `gwr_summary.csv`、`gwr_coefficients.png`；k=8 R²=0.9832/AICc=236.53/RSS=225.8；k=12 R²=0.9521/AICc=301.65/RSS=643.6；k=20 R²=0.8883/AICc=382.96；k=30 R²=0.8310/AICc=505.73 |

## 运行方式

依赖 Python 3.12、numpy、scipy、geopandas、matplotlib 与中文字体；无需联网、无需 libpysal/esda/mgwr。命令 `python 示例/第二季/2-12/run.py`，约 4 s（本机 3.62 s）。固定种子 42、999 次置换。坐标红线：Columbus 虽带 EPSG:4326 标签，但数值为局部平面坐标，禁止画真实位置图或叠加底图。

## 实测结果（真实运行）

- n=49；CRIME 0.178–68.892；HOVAL 均值 38.436、INC 14.375、CRIME 35.129；范围 X 5.875–11.287、Y 10.789–14.742。
- OLS（CRIME ~ INC + HOVAL + PLUMB + DISCBD）：const 67.2748（classic t=14.107，HC1 t=14.669）；INC -0.9805（classic p=0.0042，HC1 p=0.0317）；HOVAL -0.2175（classic p=0.0308，HC1 p=0.2441，**显著性翻转**）；PLUMB 0.6381（p=0.1862 / 0.2564）；DISCBD -3.9272（p=0.0177 / 0.0026）；R²=0.6855、调整 R²=0.6569、RSS=4225.8；AICc=315.46（本脚本公式 `n·ln(RSS/n)+n·ln(2π)+n(k+2)/(n-k-3)`，k=4；与文案 371.46/377.29 差异来自 AICc 常数/参数计数定义，本脚本在 summary 注明公式，**口播只用 OLS R²/RSS 与 GWR AICc 四档**）。
- Moran's I（kNN、行标准化、999 次置换、种子 42）：
  - k=6：CRIME I=0.5172（双侧 p=0.001、上尾 p=0.001）；残差 I=0.0756（双侧 p=0.339、上尾 p=0.114）。
  - k=8：CRIME I=0.3967（双侧 p=0.001、上尾 p=0.001）；残差 I=0.0258（双侧 p=0.705、上尾 p=0.193）；残差置换均值 -0.0203、标准差 0.0585——与文案 0.3967/0.0258/0.705 完全一致。
  - k=12：CRIME I=0.2723（双侧 p=0.002）；残差 I=-0.0623（双侧 p=0.229、上尾 p=0.824）。
  - 口径说明：文案的“p=0.705”对应双侧绝对偏差口径；上尾 p 约 0.193。两列均在 `moran_results.csv` 中，避免只报一个 p 造成误解。
- GWR 自适应 bisquare（距离矩阵沿用文案 `cx_m/cy_m` 口径，仅表示相对邻近）：
  - k=8：R²=0.9832、AICc=236.53、RSS=225.8、显著数（const/INC/HOVAL/PLUMB/DISCBD）=37/9/14/9/16、PLUMB 系数范围 -15.28~125.90、最大条件数 4.53e+07（k=12 为 6.79e+05、k=20 为 2.33e+05、k=30 为 9.70e+04；k=8 时局部共线性很强，需注意）。
  - k=12：R²=0.9521、AICc=301.65、RSS=643.6、显著数 43/9/11/0/10、PLUMB -8.04~21.02。
  - k=20：R²=0.8883、AICc=382.96、RSS=1501.0、显著数 49/10/11/0/6、PLUMB -2.39~5.73。
  - k=30：R²=0.8310、AICc=505.73、RSS=2271.0、显著数 49/14/14/0/8、PLUMB -0.19~2.05。
  - k=45 验证：R²=0.7583、RSS=3247.5，随带宽增大向 OLS（R²=0.6855、RSS=4225.8）收敛。
- 所有数字由自写脚本实算，与文案 GWR 四档 R²/AICc/RSS/显著数逐项一致（PLUMB 范围也一致）。

## 产物清单

| 文件 | 说明 |
|---|---|
| `outputs/summary.json` | OLS、Moran 三档、GWR 四档、系数范围、公式说明与检查项 |
| `outputs/ols_coefficients.csv` | 截距与 4 个自变量的系数、经典/HC1 SE、t 与 p |
| `outputs/moran_results.csv` | k=6/8/12 × CRIME/残差的 Moran's I、双侧与上尾置换 p、模拟均值/标准差 |
| `outputs/gwr_summary.csv` | k=8/12/20/30 的 R²、AICc、RSS、各系数显著数、系数范围与最大条件数 |
| `outputs/ols_coefficients.png` | OLS 系数与经典/HC1 95% 置信区间对比图 |
| `outputs/moran_simulation.png` | CRIME 与残差的 999 次置换 Moran's I 分布及观测值 |
| `outputs/gwr_coefficients.png` | GWR k=12 局部系数分面图（6 格：const/INC/HOVAL/PLUMB/DISCBD/|残差|，黑线为 |t|>1.96，局部坐标示意） |

## 数据、许可与边界

- 使用 `数据/09_社会经济统计/columbus_neighborhoods.gpkg`（主）、`columbus_neighborhoods.geojson`、`columbus_neighborhoods.csv` 及 `数据/09_社会经济统计/README.md`、`数据/许可/GeoDa_Columbus_notice.txt`。许可：GeoDa Data & Lab · Anselin (1988)，教学研究免费使用；公开引用保留 GeoDa Data & Lab 与 Anselin (1988) 署名。
- **坐标红线**：EPSG:4326 标签但数值为局部平面坐标；`cx_m`/`cy_m`/`area_km2` 为误投影派生列，无真实米制/面积意义；本脚本仅沿用文案用 `cx_m/cy_m` 构造 kNN 邻近与 GWR 自适应带宽（相对邻接关系），不用作真实距离/面积解释，不画真实位置图。
- 数据为 1980 年普查横截面、n=49，不能推断个人层面或外推到 2026 年现实；OLS 回归系数不是因果效应（遗漏变量、内生性、空间依赖、生态谬误）；HC1 只能修正异方差，不能修正空间自相关或遗漏变量；GWR 的局部显著系数是探索性空间异质性描述，不是“哪些街区被某变量导致”的因果地图。
- AICc 口径：OLS AICc 的常数项/参数计数因实现而异（文案 371.46/377.29，本脚本 315.46），因此不用于与 GWR 直接比较；GWR AICc 按文案公式 `n·ln(RSS/n)+n·ln(2π)+n(n+k)/(n-k-2)` 计算，四档与文案一致。k=8 的 R² 高部分来自局部样本少与有效参数多，不能只看 R²。

## 外部环境与预演说明

- **libpysal / esda / mgwr** 未安装，属环境前提、未在本机实跑；本示例用 numpy/scipy 自写 Moran 置换与 GWR 替代，并在 `summary.json` 记录公式与参数。
- 若安装后做参考对照（未实跑）：
  ```python
  # 环境前提，未在本机实跑
  from esda.moran import Moran
  from mgwr.gwr import GWR
  from mgwr.sel_bw import Sel_BW
  # 注意：mgwr 默认坐标用投影坐标/米制；本数据的 cx_m/cy_m 无真实米制含义，只可作相对邻近对照
  ```
- 预演口径提醒：mgwr 的 AICc 与带宽选择（固定 vs 自适应、bisquare vs Gaussian、是否含截距）会给出与文案不同的数值；对照时必须统一权重/带宽/核函数与 AICc 公式。

## 作业与自检

- 支撑作业 ①：`ols_coefficients.csv` 与 `summary.json.ols` 提供系数、经典/HC1 SE、R²、调整 R²、RSS、AICc（写明公式）；②：`moran_results.csv` 给 CRIME 与残差 Moran's I（k=8 行标准化、999 次置换）及 k=6/8/12 敏感性；③：`gwr_summary.csv` 给 k=8/12/20/30 的 R²、AICc、系数范围、显著街区数，`gwr_coefficients.png` 给 k=12 系数分面图（局部坐标示意）；④：因果边界要点：HOVAL 从 classic p=0.0308 翻转为 HC1 p=0.2441，说明异方差稳健 SE 会改变显著性；即使显著也不能说 HOVAL 导致 CRIME（遗漏变量/反向因果/空间依赖/生态谬误）；⑤：`AI_AUDIT.md` 可据上述口径与限制填写。
- 自检：`python 示例/第二季/2-12/run.py` 应打印 `[CHECK] PASS`（n=49、局部坐标范围、R²=0.6855、调整 R²=0.6569、HOVAL 显著性翻转、k=8 CRIME I=0.3967、残差 I=0.0258 双侧 p=0.705、GWR k=12 R²=0.9521、k=8 RSS=225.8、k=45 逼近 OLS）并生成 `outputs/summary.json`。
