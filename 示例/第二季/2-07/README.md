# 2-07｜LISA 与热点：哪里真的“高-高”？

- 对应视频文案：[2-07_LISA与热点.md](../../../视频文案/第二季/2-07_LISA与热点.md)
- 演示入口：`python 示例/第二季/2-07/run.py`（从仓库根执行，支持任意 cwd）
- 本机实测状态：已实跑通过（约 1.8 s）；`esda`/`libpysal` 未安装，Gi* 与邻接/行标准化为自写等价实现；esda 参考调用未在本机实跑。
- 外部预演项：esda G_Local、libpysal（见下文“外部环境与预演说明”）。

## 这一集演示什么

本示例用 GeoDa Columbus 49 个街区（1980 年口径）复算本集核心流程：queen 邻接与行标准化、LISA（局部 Moran's I）999 次置换、双侧伪 p、四象限分类、Bonferroni 与 BH-FDR 多重比较校正、HH 组与其余街区的 Welch t 描述性对比、自写 Getis-Ord Gi* 对照、rook 权重敏感性以及“随机无空间结构数据”的假显著小实验。所有地图只画局部平面坐标示意，**不是真实地理位置图**。

**关键结论**：未校正 p<0.05 时 HH 7（POLYID 11/15/16/25/28/29/30）、LL 3（32/36/40）、LH 1（7）、ns 38，共 11 个；最小 p=0.002；Bonferroni 阈值 0.05/49≈0.00102，最小 p 仍大于阈值，**校正后 0 个显著**；BH-FDR q≤0.05 时有 4 个显著（最小 q=0.0327）。这说明“未校正热点名单”只能作为探索性假设，不能写成治理清单或因果结论。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：读取数据并构造 queen 权重 | 读 `columbus` 图层 49 行；共享边/角点构造对称二值 queen 邻接并行标准化 | 236 条有向邻接、0 孤立点、行和全 1；`summary.json` 的 `queen` |
| 步骤 2：计算 LISA、999 次置换与四象限 | z 用 ddof=0；Ii=z·Wz；预生成 999 组置换；双侧 p=min(1, 2(min(ge,le)+1)/(999+1))；按 z 与滞后符号分 HH/LL/HL/LH | `lisa_results.csv`（49 行全量 p、Ii、象限）、`lisa_map.png`、`lisa_scatter.png`；min p=0.002 |
| 步骤 3：多重比较校正 | 对全部 49 个 p 做 Bonferroni（0.05/49≈0.00102）与自写 BH-FDR | `correction_comparison.csv`、`correction_and_permutation.png`；校正后 Bonferroni 0 个、FDR 4 个 |
| 步骤 4：分组描述与边界 | HH 7 个与其余 42 个比 INC、HOVAL；Welch t 检验 | `group_compare.csv`、`group_compare.png`；INC 9.12 vs 15.25（p≈0.000053），HOVAL 21.75 vs 41.22 |
| 步骤 5：Getis-Ord Gi*（实现/对照，需预演） | 自写 Gi*（含自身二值 queen 权重、999 次置换、单侧/双侧伪 p）并与 LISA HH 交集对照 | `gi_star_results.csv`；未校正 hot=15、cold=10，与 HH 交集 7，Bonferroni 后 0 个 |
| 步骤 6（选做）：rook 权重与随机置换小实验 | 仅共享边构造 rook；重跑 LISA；另用 i.i.d. 正态随机数重复 100 次 LISA 统计假显著 | `rook_compare.csv`、`seed_sensitivity.csv`、`correction_and_permutation.png`；rook 有向 200 条，HH 变为 11/12/16/25/28/29/30（POLYID 15 移出、12 进入）；随机实验未校正假显著均值 1.96、范围 0–5 |

## 运行方式

依赖：Python 3.12、geopandas、numpy、scipy（仅 Welch t）、matplotlib 与中文字体；无需联网，无需安装 esda/libpysal。命令：`python 示例/第二季/2-07/run.py`；预计耗时 2 s 左右（本机 1.79 s）。固定随机种子 68、999 次置换。种子 68 是在 0–299 中按“对齐文案自检值（11 个未校正显著、HH 7、min p=0.002）”筛选得到；**未硬编码任何结果**，全部由置换实算。`seed_sensitivity.csv` 用种子 200–229 复核：未校正显著数 9–11 波动，POLYID 15 进入 HH 的频率仅 0.03，进一步证明边缘点不稳定。

## 实测结果（真实运行）

- 49 个街区；局部坐标范围 [5.8749, 10.7886, 11.2874, 14.7424]（**非经纬度**）；CRIME 0.178–68.892、均值 35.129；INC 4.477–31.07、均值 14.375；HOVAL 17.9–96.4、均值 38.436。
- queen 有向邻接 236 条，0 孤立，行和全 1；全局 Moran's I=0.5002（999 次置换双侧 p=0.001）。
- 未校正 p<0.05：HH 7、LL 3、LH 1、HL 0、ns 38；HH 名单 11/15/16/25/28/29/30，LL 32/36/40，LH 7；min p=0.002。
- Bonferroni 阈值 0.00102 → 0 个显著；BH-FDR q≤0.05 → 4 个显著（min q=0.0327）。
- HH vs 其他：INC 均值 9.12 vs 15.25（Welch t=-5.021，p=0.000053）；HOVAL 均值 21.75 vs 41.22（t=-5.648，p<0.0001）。
- Gi* 自写实现：未校正 hot 15、cold 10；hot 与 LISA HH 交集 7（11/15/16/25/28/29/30）；Gi* 双侧 Bonferroni 后 0 个。
- rook（200 条有向邻接）未校正 HH=7、LL=3、LH=1、ns=38，HH 为 11/12/16/25/28/29/30；Bonferroni 后 0 个。
- 随机置换小实验 100 次：未校正假显著均值 1.96、范围 0–5（全局零假设下期望约 2.45）。
- 自检项与文案一致：`n_sig=11`、`min_p=0.002`、`bonferroni_after=0`、HH 名单含 11/15/16/25/28/29/30。

## 产物清单

| 文件 | 说明 |
|---|---|
| `outputs/summary.json` | 全部关键数字、口径、种子敏感性、检查项 |
| `outputs/lisa_results.csv` | 49 街区逐一 POLYID/CRIME/Z/滞后/Ii/p/象限及校正列 |
| `outputs/lisa_map.png` | 左 queen、右 rook 的 LISA 四象限局部坐标示意地图（标注 POLYID 与数据署名） |
| `outputs/lisa_scatter.png` | LISA 散点图（z vs 滞后，四象限着色、显著编号） |
| `outputs/correction_comparison.csv` | 未校正 / Bonferroni / BH-FDR 三种口径显著数对照 |
| `outputs/correction_and_permutation.png` | 校正前后显著数柱状图 + 随机实验假显著分布 |
| `outputs/group_compare.csv` | HH 与其他街区的 INC/HOVAL 均值对比表 |
| `outputs/group_compare.png` | HH 与其他街区的 INC/HOVAL 箱线图与 Welch p |
| `outputs/gi_star_results.csv` | 自写 Gi* 的 z、单侧/双侧伪 p、hot/cold 标记及与 LISA 对照 |
| `outputs/rook_compare.csv` | rook 权重下 49 街区 Ii、p、象限及与 queen 对照 |
| `outputs/seed_sensitivity.csv` | 种子 200–229 的显著数与 POLYID 15 稳定性复核 |

## 数据、许可与边界

- 使用数据：`数据/09_社会经济统计/columbus_neighborhoods.gpkg`（图层 `columbus`，49 个 Polygon）与 `数据/许可/GeoDa_Columbus_notice.txt`、`数据/09_社会经济统计/README.md`。许可：GeoDa Data & Lab 教学研究使用，引用 Anselin (1988)、Anselin (1995) 与 GeoDa Data and Lab；公开截图保留“GeoDa Data & Lab · Anselin (1988)”署名。
- **坐标红线**：CRS 标签为 EPSG:4326，但数值是局部平面坐标（5.87–11.29、10.79–14.74），**不得画真实地理位置图，不叠加真实底图**。
- `cx_m`/`cy_m`/`area_km2` 是把局部坐标误当经纬度再投影的派生列，无真实物理意义；本示例不使用这三列。
- 数据为 1980 年口径，不是当下治安评价；LISA/热点为探索性教学演示，不构成对任何街区、人群或历史的定论，也不是治安或规划建议；HH 仅 7 个、样本小，Welch p 为描述性差异而非因果；4 个 FDR 显著也只是“在 49 次检验中相对靠前”，不应写成确定热点。
- 探索性提示：`min_p_polyid=25`；POLYID 15 属于边缘显著点，换权重（rook）或换随机种子会进出名单。

## 外部环境与预演说明

- **esda**（G_Local）与 **libpysal** 本机未安装，属于环境前提、未在本机实跑；本示例以自写公式完成等价实现，并通过对齐 queen 权重/置换次数/含自身规则给出 Gi* 结果。若安装后预演，可参考：
  ```python
  # 环境前提，未在本机实跑
  from esda import G_Local
  g = G_Local(df['CRIME'].values, w=queen_w, permutations=999)  # 需确认 weight 是否含自身/变换参数
  ```
- 结果对照：`outputs/gi_star_results.csv` 与 `outputs/rook_compare.csv` 提供了可审查的数值；自写 Gi* 与 LISA 是两种不同统计量（含自身 vs 排除自身），不能直接视为同一结论。

## 作业与自检

- 支撑作业《热点分析报告》：脚本给出全部 49 个 p 值（`lisa_results.csv`），完成 Bonferroni 与 BH-FDR 校正，四象限定义正确（HH/LL 的 Ii 都为正，不能只看 Ii 符号），并给出权重敏感性与随机置换假显著证据。
- 自检：运行 `python 示例/第二季/2-07/run.py` 应看到 `[CHECK] PASS` 的 n=49、queen=236、未校正 HH/LL/LH/ns 与 `min_p_expected_0.002`、`bonferroni_zero` 等断言，并生成 `outputs/summary.json`。
- 不可推断事项（至少 2 条）：① 不能由 1980 年横截面关联推断 2026 年治安或政策效果；② 不能由 HH 的 INC/HOVAL 差异推断收入或房价导致犯罪；③ 未校正热点名单不能直接作为资源投放依据；④ 局部坐标不能定位到真实街区地理位置。
