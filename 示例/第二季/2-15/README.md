# 2-15｜分析建模报告评审：用六维度与三把尺子，把“我做完了”变成“别人能验收”

- 对应视频文案：[2-15 分析建模报告评审](../../../视频文案/第二季/2-15_分析建模报告评审.md)
- 演示入口：`python 示例/第二季/2-15/run.py`（从仓库根执行；支持任意 cwd）
- 本机实测状态：**已实跑通过**（Python 3.12.16 + GDAL 3.13.4，约 2.6–2.9 秒，退出码 0）
- 外部预演/沿用项：随机森林 CV 沿用 2-11 实测（本集未重跑）；OLS AICc 讲稿参考值 369.99 与 statsmodels 公式口径存在差异（已注明）

## 这一集演示什么

以“别人能否验收”为尺子，对三份教学样例报告做可复现评审：本机重算 AHP 权重/一致性、OLS 经典与 HC1 稳健标准误、Moran's I 置换检验（CRIME 与残差）、GWR 四档带宽的 R²/AICc/RSS/显著数，以及报告 B 的 NDVI 五年均值、Markov 首尾转移、医院 1/2/3 km 覆盖；同时生成六维度评审记录表、8 条样例审计发现、关键数字对账表与交付清单。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 0：评审准备（读 MANIFEST 与数据核对） | 读 MANIFEST.csv 123 行 × 11 列，核对 OSM/WorldCover/Sentinel/GeoDa/USGS/SRTM 等许可关键字；核对 roads 7,685、earthquakes 66,453 与 CRS | 入口断言；`outputs/summary.json` 的 data_check |
| 步骤 1：报告 A 关键数字复算（AHP） | 4×4 判断矩阵特征向量法 + 几何平均法互校；λmax、CI、CR；核对 Top10 阈值 82.59/211,560（沿用 2-14 本机实跑） | 权重 0.4768/0.1740/0.0795/0.2696；λmax=4.0593、CI=0.0198、CR=0.0220、最大差 0.0024；`outputs/ahp_weights.csv`、`outputs/ahp_matrix.csv`、`outputs/ahp_ols_review.png` |
| 步骤 2：报告 C 复算（OLS 经典/HC1 与残差 Moran's I） | OLS 闭式解、经典 SE 与 HC1 三明治 SE；k=8 行标准化、999 次置换（seed=42）；GWR 自适应 bisquare k=8/12/20/30 逐位置加权最小二乘 | R²=0.6855、调整 R²=0.6569、RSS=4225.8；HOVAL p 0.0308→0.2441 翻转；CRIME Moran I=0.3967（p=0.001）、残差 I=0.0258（p=0.705）；GWR k=8/12/20/30：R²=0.9832/0.9521/0.8883/0.8310、AICc=236.53/301.65/382.96/505.73、显著数 37/9/14/9/16 等；`outputs/ols_coefficients.csv`、`outputs/moran_results.csv`、`outputs/gwr_results.csv`、`outputs/moran_gwr_review.png` |
| 步骤 3：报告 B/C 其余数字复算 | NDVI 五年均值与 CI；Markov 首尾转移；医院 1/2/3 km 覆盖与距离分位；RF CV 列入评审清单（不重跑） | NDVI 0.3874/0.3303/0.3678/0.3419/0.4058；低→高 8.24%、高→低 7.64%；医院 AOI 内 36 家质心/命中 35 像元，覆盖 50.77%/75.84%/89.50%，中位 984 m、最大 5,191 m；`outputs/hospital_coverage.csv`、`outputs/markov_transition.csv`、`outputs/key_numbers_recomputed.csv` |
| 步骤 4：AI 审计与交付清单检查 | 6 维度 × 5 分评审表、8 条审计发现、6 项交付清单、`review_check.json`（含路径检查） | 平均分 3.50/5；`outputs/review_sheet.csv`、`outputs/sample_audit_findings.csv`、`outputs/delivery_checklist.csv`、`outputs/review_radar.png`、`outputs/review_check.json`、`outputs/final_analysis_report.md`、`outputs/ai_audit.md` |

## 运行方式

```powershell
python 示例/第二季/2-15/run.py
```

- 依赖：Python 3.12、GDAL/osgeo 3.13、geopandas、pandas、numpy、scipy、statsmodels（仅用于 OLS AICc 交叉核对）、matplotlib、pyproj。
- 固定随机种子：Moran 置换 seed=42；无网络；预计约 3 秒；只读 `数据/`，只写本集 `outputs/`。
- 未安装 libpysal/esda/mgwr 也能运行：OLS/HC1/Moran/GWR 均为自包含 numpy 实现（GWR 与 2-12 口径一致）。

## 实测结果

- **MANIFEST**：123 行 × 11 列；roads 7,685、earthquakes 66,453（EPSG:4326）。
- **AHP**：w=[0.4768, 0.1740, 0.0795, 0.2696]，λmax=4.0593，CI=0.0198，CR=0.0220（<0.10），几何平均法最大差 0.0024。
- **OLS**：R²=0.6855、调整 R²=0.6569、RSS=4225.8；INC β=-0.9805（p 0.0042→HC1 0.0317）、HOVAL β=-0.2175（p 0.0308→0.2441，**显著性翻转**）、PLUMB β=0.6381（0.1862→0.2564）、DISCBD β=-3.9272（0.0177→0.0026）。
- **Moran's I**：CRIME I=0.3967、p=0.001；OLS 残差 I=0.0258、p=0.705（置换均值 -0.0203、sd 0.0585）；k=8 行标准化，999 次置换，seed=42。
- **GWR**：k=8：R²=0.9832、AICc=236.53、RSS=225.8、显著数 37/9/14/9/16；k=12：0.9521/301.65/643.6、43/9/11/0/10；k=20：0.8883/382.96/1501.0、49/10/11/0/6；k=30：0.8310/505.73/2271.0、49/14/14/0/8。PLUMB 系数范围 k=8 为 -15.3~125.9，k=12 为 -8.0~21.0。
- **报告 B**：NDVI 各年均值 0.3874/0.3303/0.3678/0.3419/0.4058，全有效 1,041,264（89.13%）；Markov 低→高 8.24%、高→低 7.64%；医院 AOI 内 36 家质心、栅格命中 35 像元，1/2/3 km 覆盖 50.77%/75.84%/89.50%，距离中位 984 m、P90 3,041 m、P99 4,229 m、最大 5,191 m（分母为 AOI 全部 1,168,272 像元；若改用五年全有效掩膜则为 46.60%/73.26%/88.30%）。
- **口径差异**：OLS AICc 按 statsmodels 对数似然式（k=5）为 368.85，讲稿参考 369.99；2-12 已注明 OLS AICc 依公式不同可得 371.46/377.29，本集以 GWR 四档 AICc 为准，不强行对齐。随机森林随机 CV 68.94% vs 空间块 CV 68.46% 沿用 2-11 实测，未重跑。
- **评审**：六维度自评 4/4/3/3/3/4，平均 3.50/5；8 条审计发现；6 项交付清单全部通过。

## 产物清单

- `outputs/summary.json`：全部核对结果、评审摘要、检查项与耗时。
- `outputs/final_analysis_report.md`：终稿分析建模报告（问题、数据、方法、结果、不确定性、AI 审计、许可、自检）。
- `outputs/review_sheet.csv`：六维度 × 5 分制评审记录表 + 综合平均分，每条含证据与修改去向。
- `outputs/key_numbers_recomputed.csv`：17 项关键数字对账表（预期、本机复算、状态、方法）。
- `outputs/sample_audit_findings.csv`：8 条教学样例审计发现（严重度、证据、修改去向）。
- `outputs/delivery_checklist.csv`：6 项交付清单检查。
- `outputs/review_check.json`：自检脚本结果（CR、Top10、OLS R²、残差 Moran I、GWR AICc k12、bootstrap CI、相对路径检查）。
- `outputs/ai_audit.md`：AI 使用记录、独立验证、典型错误与纠正。
- `outputs/ahp_weights.csv`、`outputs/ahp_matrix.csv`：AHP 权重（两种求法）与判断矩阵。
- `outputs/ols_coefficients.csv`：OLS 系数、经典/HC1 SE、t、p 与显著性翻转标记。
- `outputs/moran_results.csv`：CRIME 与残差 Moran's I、置换 p、置换均值/sd。
- `outputs/gwr_results.csv`：GWR 四档带宽 R²、AICc、RSS、各变量显著街区数、系数范围。
- `outputs/markov_transition.csv`：2019→2023 首尾 Markov 3×3 计数与行归一化概率。
- `outputs/hospital_coverage.csv`：医院覆盖与距离指标（含口径说明）。
- `outputs/ahp_ols_review.png`：AHP 权重互校 + OLS 经典/HC1 p 值对照。
- `outputs/moran_gwr_review.png`：Moran 999 次置换零分布 + GWR 四档 R²/AICc。
- `outputs/review_radar.png`：六维度评审雷达图。

## 数据、许可与边界

- 使用数据：`数据/MANIFEST.csv`、`数据/09_社会经济统计/columbus_neighborhoods.gpkg`、`数据/04_DEM与地形/dem_chengdu_30m.tif`、`数据/05_土地覆盖/worldcover_2021_chengdu.tif`、`数据/02_城市OSM/chengdu_osm.gpkg`、`数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg`、`数据/03_遥感影像/ndvi_2019_2023_stack.tif`。
- 许可与署名：GeoDa Data & Lab / Anselin (1988)（教学研究使用）；© OpenStreetMap contributors（ODbL 1.0）；Copernicus Sentinel-2（免费开放，需署名）；ESA WorldCover 2021 v200（CC BY 4.0）；Mapzen/SRTMGL1（CC BY 4.0）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT）。
- 边界：本集为教学评审示例，三份报告 A/B/C 是课程教学样例（真实数据 + 刻意保留的典型错误），不是真实学员投稿，不得据此评价个人/机构；Columbus 为 1980 年横截面、局部坐标，不作位置图、不作因果或 2026 政策建议；NDVI 单景受物候/云影响，不作真实城市扩张结论；医院覆盖为 10 m 栅格直线距离，不等于急救到达时间；未使用已弃用 IO LULC；无绝对路径、无密钥、无个人数据。

## 外部环境与预演说明

- 本集所有复算均在本机运行，不依赖 libpysal/esda/mgwr；GWR 采用 2-12 自包含 numpy 实现重算，AICc 公式为 n·ln(RSS/n)+n·ln(2π)+n(n+k)/(n−k−2)。
- **沿用但未重跑项**：随机森林随机 CV 与空间块 CV（随机 CV 68.94% vs 空间块 CV 68.46%，2-11 实测）——仅在评审清单中核对其报告是否区分两种 CV，不作本机复算声明。
- **公式口径差异项**：OLS AICc 讲稿参考 369.99；本机 statsmodels 式得 368.85；2-12 记录另两版公式 371.46/377.29。属口径差异而非数据错误，报告与 summary 均如实标注。

## 作业与自检

- 作业要求的终稿报告、评审记录表（6 维度 × 5 分 + ≥3 条修改去向）、可运行脚本/依赖/随机种子、AI_AUDIT、数据许可与署名、1 条因果/外推边界审查，均对应 `outputs/final_analysis_report.md`、`outputs/review_sheet.csv`、`outputs/ai_audit.md` 与第 6.4 节。
- 自检命令：`python 示例/第二季/2-15/run.py`，末尾应打印 `OK: CR=0.0220 OLS_R2=0.6855 resid_MoranI=0.0258 GWR_AICc_k12=301.65 HOVAL_p=0.0308->0.2441`；`outputs/review_check.json` 列出 6 项关键数字与路径检查，全部通过。
- 结构校验：`python 示例/verify_examples.py --ep 2-15`。
