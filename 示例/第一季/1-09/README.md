# 1-09｜数据会骗人：空间统计与不确定性：同一份数据，为什么结论会变

- 对应视频文案：[1-09_数据会骗人.md](../../../视频文案/第一季/1-09_数据会骗人.md)
- 演示入口：`python 示例/第一季/1-09/run.py`（仓库根目录执行，约 4–5 秒）
- 本机实测状态：**已在本机实跑通过，23 项断言全部通过**；不需要联网、无外部服务
- 外部预演项：无；GeoDa/esda 等外部空间统计库未安装，Moran's I 与置换检验均为本机从零实现（不依赖外部库）

## 这一集演示什么

同一份 Columbus 街区数据，换一种聚合尺度或取像元规则，结论就可能翻转或误差放大两个数量级。本示例用 49 个街区的 HOVAL/INC/CRIME 属性与 90 个成都 DEM 样点，从零实现描述统计、Pearson/Spearman 相关、k 近邻行标准化 Moran's I 与 999 次置换、MAUP 四象限聚合和 DEM 取像元规则对照，并自动生成《空间统计审计报告》与 AI 结论审计表。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认数据可读与坐标范围 | 读取 GPKG/CSV，打印 49 条、范围 X 5.8749–11.2874 / Y 10.7886–14.7424，与 CSV 的 POLYID=1 交叉核对 | `outputs/summary.json`、`outputs/descriptive_stats.csv` |
| 步骤 2：描述统计与相关矩阵 | 均值/中位数/极值 + Pearson/Spearman 相关矩阵 | `outputs/descriptive_stats.csv`、`outputs/correlation_pearson.csv`、`outputs/correlation_spearman.csv` |
| 步骤 3：从零实现 Moran's I 与 999 次置换 | kNN 行标准化权重（k=5 主口径，k=3、8 敏感性），seed=42，双侧置换 p；输出 Moran 散点与零分布 | `outputs/morans_i.csv`、`outputs/moran_scatter.png`、`outputs/moran_permutation_null.png` |
| 步骤 4：MAUP 四象限聚合 | 按质心 X/Y 中位数切四象限，统计街区数、三变量均值与相关方向变化 | `outputs/quadrant_maup.csv`、`outputs/maup_quadrants.png` |
| 步骤 5：误差传播——样点对 DEM 与取像元规则对照 | 最近邻、中心校正双线性、朴素双线性、3×3/5×5 均值 5 种规则逐点对比；附样点残差图 | `outputs/dem_pixel_rules.csv`、`outputs/dem_pixel_rules.png`、`outputs/dem_sample_residuals.png` |
| 步骤 6：AI 结论审计 | 6 条 AI 风格结论逐条判定与证据，写入报告第 6 节 | `outputs/ai_claims_audit.csv`、`outputs/audit_report.md` |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网
python 示例/第一季/1-09/run.py
```

- 依赖：Python 3.12、geopandas、Shapely、numpy、pandas、GDAL/osgeo、matplotlib。
- 耗时：本机约 4–5 秒；固定随机种子 42（置换检验）；输出仅写入本集 `outputs/`。
- 自检：控制台应依次出现 23 个 `[CHECK] PASS`，退出码 0；也可直接查看 `outputs/audit_report.md`。

## 实测结果

- 描述统计（n=49）：HOVAL 均值 38.436、中位数 33.5；INC 均值 14.375、中位数 13.38；CRIME 均值 35.129、中位数 34.001（与 `columbus_neighborhoods.csv` 一致）。
- Pearson：HOVAL–INC **0.500**、HOVAL–CRIME **-0.574**、INC–CRIME **-0.696**；Spearman：**0.591 / -0.614 / -0.735**。
- Moran's I（k=5、行标准化、999 次置换、seed=42）：HOVAL **0.157（p=0.041）**、INC **0.425（p=0.001）**、CRIME **0.578（p=0.001）**。
- 敏感性：k=3 时 HOVAL 0.219（p=0.023）、INC 0.435、CRIME 0.584；k=8 时 HOVAL 0.136（p=0.012）、INC 0.303、CRIME 0.392。I 与 p 随 k 变化，报告必须写明权重类型、k、置换次数与种子。
- MAUP 四象限：东北 11 个（HOVAL 42.44 / CRIME 32.03 / INC 15.10）、东南 14 个（33.67 / 35.66 / 15.15）、西北 14 个（41.08 / 41.51 / 11.23）、西南 10 个（37.01 / 28.85 / 16.90）；街区级 HOVAL–CRIME r = **-0.574**，象限均值（n=4）r = **+0.172**，相关方向翻转。
- DEM 样点（n=90）：最近邻/整数截断 MAE **0.0022 m**、最大 0.0049 m；中心校正双线性 MAE 0.0023 m、最大 0.0058 m（文案约 0.006）；朴素双线性 MAE **0.1724 m**、最大 0.8294 m；3×3 均值 MAE 0.0647 m、最大 0.3589 m；5×5 均值 MAE 0.1644 m、最大 0.7303 m。
- 样点均值 508.761 m 与 DEM 全局均值 508.864 m 接近，但样点由同一 DEM 抽取、`elev_m` 仅两位小数，只能验证坐标列与取像元规则，**不能当作独立精度检验**。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 关键统计、Moran 全表、MAUP、DEM 误差、审计结论与自检计数 |
| `outputs/audit_report.md` | 可直接作为作业骨架的《空间统计审计报告》（两页以内） |
| `outputs/descriptive_stats.csv` | HOVAL/INC/CRIME 描述统计 |
| `outputs/correlation_pearson.csv`、`outputs/correlation_spearman.csv` | 3×3 相关矩阵 |
| `outputs/morans_i.csv` | k=5/3/8 × 三变量的 Moran's I 与置换 p |
| `outputs/quadrant_maup.csv` | 四象限街区数与均值 |
| `outputs/dem_pixel_rules.csv` | 5 种取像元规则的平均差、MAE、最大绝对差 |
| `outputs/ai_claims_audit.csv` | 6 条 AI 结论的审计判定与证据 |
| `outputs/moran_scatter.png` | 三变量 Moran 散点（k=5） |
| `outputs/moran_permutation_null.png` | CRIME 的 999 次置换零分布与观测 I |
| `outputs/maup_quadrants.png` | 四象限地图 + 街区级/象限级相关翻转散点 |
| `outputs/dem_pixel_rules.png` | 取像元规则 MAE 柱状图与残差逐点对照 |
| `outputs/dem_sample_residuals.png` | 成都 DEM 底图与 90 个样点残差 |

## 数据、许可与边界

- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`（及 `.csv`/`.geojson`）：GeoDa Data & Lab，教学研究使用，引用 Anselin (1988)；见 `数据/许可/GeoDa_Columbus_notice.txt`。文件虽标 EPSG:4326，实为局部平面坐标，**不可作位置图**；`area_km2`、`cx_m`、`cy_m` 不作真实面积/距离使用。
- `数据/04_DEM与地形/dem_chengdu_30m.tif` 与 `dem_sample_points.csv`：Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0；见 `数据/许可/Mapzen_SRTM_license.txt`。DEM 为约 30 m 源重采样到 10 m 网格，垂直精度约 ±10 m。
- 边界：Moran's I 使用局部平面质心坐标构造 kNN 权重，不具真实地理距离含义；MAUP 仅用 4 个象限作示意，不作为稳健结论；置换 p 值是零假设下的尾部概率，不代表结论为真的概率；横断面相关不构成因果。

## 外部环境与预演说明

- 本示例无需外部服务，也未使用 libpysal/esda/mgwr/GeoDa 等外部库；Moran's I、置换检验与 MAUP 均为本机 Python/numpy 从零实现。
- 若安装 GeoDa 或 esda，可对照 kNN 权重与 999 次置换结果，但不同软件默认权重/置换方式/随机种子可能不同，报告须固定口径。

## 作业与自检

- 对应“作业与验收”：本示例直接产出两页以内的《空间统计审计报告》（`outputs/audit_report.md`），包含数据许可与坐标判断、描述统计与双相关矩阵、Moran's I 与敏感性、DEM 样点与取像元规则、拒绝的因果结论与 AI 审计记录。
- 改写为自己的作业时，保留口径声明（k、权重、置换次数、seed=42、局部坐标不可制图、样点非独立），并补上你实际使用的 AI 对话审计记录。
- 自检命令：`python 示例/第一季/1-09/run.py`；核对 `outputs/morans_i.csv` 中 k=5 的数值（0.157/0.425/0.578）与 `outputs/dem_pixel_rules.csv` 的 MAE（0.0022/0.1724）。