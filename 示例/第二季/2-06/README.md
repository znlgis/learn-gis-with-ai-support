# 2-06｜Moran's I：空间自相关到底在说什么

- 对应视频文案：[2-06_Morans_I空间自相关.md](../../../视频文案/第二季/2-06_Morans_I空间自相关.md)
- 演示入口：`python 示例/第二季/2-06/run.py`（仓库根目录执行，约 2–4 秒）
- 本机实测状态：**步骤 1–5 已在本机实跑通过（24 项 CHECK 断言）**；步骤 6 的 GeoDa / esda / libpysal 对照**环境前提，未在本机实跑**
- 外部预演项：GeoDa、esda、libpysal（本机未安装）；无需联网

## 这一集演示什么

只用 numpy + shapely + geopandas，从零构造 Columbus 49 街区的 queen 与 rook 邻接矩阵，手算全局 Moran's I（行标准化写法为主、未标准化通式作对照），做 999 次置换检验并用三个随机种子检查稳定性，画 Moran 散点、置换零分布与空间打乱反例。数据是 1980 年教学样本、局部平面坐标，**只做邻接统计与局部坐标示意，不做位置图**。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1（已实测）：读取数据与坐标检查 | 读 `columbus` 图层：49 个 Polygon；字段 POLYID、NEIG、HOVAL、INC、CRIME、OPEN、PLUMB、DISCBD、cx_m、cy_m、area_km2；声明 EPSG:4326 但范围 (5.875, 10.789, 11.287, 14.742) 为局部坐标；与 CSV 交叉核对 POLYID=1 | `outputs/summary.json`、`outputs/report.md` |
| 步骤 2（已实测）：构造 queen / rook 邻接矩阵 | i<j 计算后对称化：queen=`touches` 或 `intersects`，rook=交叠为线且 length>0；queen 有向 236、rook 200；无孤立点、对角线 0、行标准化后行和为 1 | `outputs/queen_binary.npy`、`outputs/rook_binary.npy`、`outputs/adjacency_queen_edges.csv`、`outputs/adjacency_rook_edges.csv`、`outputs/weight_diff_queen_minus_rook.csv`、`outputs/adjacency_queen_rook.png` |
| 步骤 3（已实测）：手算全局 Moran's I | 4 变量 × 2 权重：行标准化写法与通式；产出表与逐项核对 | `outputs/morans_i_queen_rook.csv`、`outputs/summary.json` |
| 步骤 4（已实测）：999 次置换检验 | 固定种子 42，打乱中心化变量 999 次，双侧伪 p=(count+1)/(999+1)，记 sim 均值与 SD；另用 seed 7、123 复跑 | `outputs/permutation_tests.csv`、`outputs/seed_sensitivity.csv`、`outputs/permutation_hist.png` |
| 步骤 5（已实测）：Moran 散点与空间打乱反例 | z 为横轴、空间滞后 Wr·z 为纵轴，四象限与斜率线；CRIME 随机重排 999 次（seed=2026）得 I 分布，均值接近 −1/(n−1) | `outputs/moran_scatter.png`、`outputs/moran_scatter_points.csv`、`outputs/shuffle_null_example.png` |
| 步骤 6（环境前提）：GeoDa / esda 对照 | 未实跑；记录待对照项与口径对齐要求 | `outputs/external_comparison_note.json`、`outputs/report.md` 第 7 节 |

## 运行方式

```powershell
# 仓库根目录；非交互，无需联网
python 示例/第二季/2-06/run.py
```

- 依赖：Python 3.12、geopandas 1.2+、shapely 2.2+、numpy、pandas、networkx、matplotlib。
- 耗时：本机约 2–4 秒；输出只写本集 `outputs/`；随机性来自 numpy `default_rng`，固定 seed=42（主检验）、2026（打乱反例）。
- 自检：控制台 24 个 `[CHECK] PASS`，退出码 0。

## 实测结果

- 邻接：queen 有向邻接 **236**（无向 118），rook **200**（无向 100）；无孤立点、对角线为 0、矩阵对称、行标准化后行和均为 1；queen 比 rook 多 36 条有向关系（仅点相接，清单见 `weight_diff_queen_minus_rook.csv`）。
- 全局 Moran's I（行标准化写法，主值）：queen **CRIME 0.5002、HOVAL 0.1801、INC 0.4156、OPEN −0.0617**；rook **CRIME 0.5237、HOVAL 0.2243、INC 0.4319、OPEN −0.0671**。
- 999 次置换（seed=42，双侧）：queen **CRIME 0.5002（p=0.001）、HOVAL 0.1801（p=0.030）、INC 0.4156（p=0.001）、OPEN −0.0617（p=0.422）**；rook **CRIME 0.5237（p=0.001）、HOVAL 0.2243（p=0.021）、INC 0.4319（p=0.001）、OPEN −0.0671（p=0.425）**。置换 sim 均值约 −0.019 至 −0.027，接近理论 −1/(n−1) = −0.0208。
- 种子敏感性（queen）：seed 42/7/123 下 CRIME 的 p 均为 0.001；HOVAL 的 p 为 0.030 / 0.048 / 0.047，说明边界显著变量的 p 对置换随机性敏感，仍 < 0.05 且同量级。
- 空间打乱反例（seed=2026，999 次）：打乱 CRIME 后的 I 均值 **−0.0176**（SD 约 0.075 量级），与理论 −1/(n−1)≈−0.0208 接近；打乱 I 范围远小于真实 CRIME I=0.5002。
- **与文案的公式差异（如实说明）**：文案称“行标准化写法与通式（S0=236）数值一致”。本次复算表明两者并不相等：行标准化 I 为 0.5002（queen CRIME），而用未标准化 0/1 权重 W 的通式 (n/S0)(zᵀWz)/(zᵀz)（S0=236）得 0.5155（HOVAL 为 0.1801 vs 0.2214）；只有当权重本身已行标准化（S0=n=49）时，通式才与行标准化写法一致（差值 < 1e-9）。原因是各行邻接度不等（queen 每行 4–9 个邻居）。本示例以行标准化 I 为主值，通式值在 `morans_i_queen_rook.csv` 中另列对照，不硬凑“相等”。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 数据核对、邻接统计、Moran I 两套公式、置换检验、种子敏感性、打乱反例与断言数 |
| `outputs/report.md` | 《空间自相关核查报告》（数据/邻接/I/置换/散点/边界/AI 审计） |
| `outputs/morans_i_queen_rook.csv` | queen/rook × 4 变量的行标准化 I、未标准化通式 I、行标准化权重通式 I 与 S0 |
| `outputs/permutation_tests.csv` | 8 组 999 次置换的 I、p、sim 均值与标准差、seed、公式 |
| `outputs/seed_sensitivity.csv` | seed 42/7/123 对 queen CRIME/HOVAL 的 p 稳定性 |
| `outputs/moran_scatter_points.csv` | 49 街区 × 4 变量的 z、空间滞后与四象限分类 |
| `outputs/adjacency_queen_edges.csv`、`adjacency_rook_edges.csv` | 邻接边清单（只列 i<j 的无向对） |
| `outputs/weight_diff_queen_minus_rook.csv` | queen 有而 rook 无的 18 对仅点相接关系 |
| `outputs/queen_binary.npy`、`rook_binary.npy` | 49×49 0/1 邻接矩阵 |
| `outputs/ai_audit.csv` | 7 条 AI 说法的判定、证据与纠正 |
| `outputs/external_comparison_note.json` | GeoDa/esda 未实跑说明与口径对齐要求 |
| `outputs/moran_scatter.png` | 4 变量 Moran 散点（queen 行标准化，四象限计数与斜率线） |
| `outputs/permutation_hist.png` | queen CRIME/HOVAL 的 999 次置换直方图与观测 I |
| `outputs/shuffle_null_example.png` | 真实 CRIME 与空间打乱对照 + 999 次打乱 I 分布 |
| `outputs/adjacency_queen_rook.png` | queen/rook 邻接网络示意（局部坐标，非地理位置） |

## 数据、许可与边界

- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`（`columbus` 图层）：GeoDa Data & Lab，教学研究免费使用，引用 Anselin (1988)；见 `数据/许可/GeoDa_Columbus_notice.txt`。
- 边界：Columbus 为 1980 年美国俄亥俄州哥伦布市教学样本，不构成对任何城市或人群的现实结论，不能外推到成都或当下；数据标注 EPSG:4326 实为局部平面坐标，`cx_m`/`cy_m`/`area_km2` 为误投影派生列，不作真实距离/面积；全部图件只作局部坐标示意，无底图、无位置图。
- 统计解释边界：Moran's I 是全局空间自相关指标，不是解释比例，也不是因果；“显著”不等于“强”，四象限不等于局部显著热点（需 LISA/Gi* 与多重比较校正，见 2-07）；p=0.001 是 999 次置换可报告的最小值，不是“99.9% 为真”。

## 外部环境与预演说明

- 本机未安装 GeoDa、esda、libpysal：步骤 6 属**环境前提，未在本机实跑**；主线全部用 numpy/shapely 自写，不依赖这些库。
- 待对照：`libpysal.weights.Queen.from_dataframe` / `Rook` 与 `esda.Moran(y, w, permutations=999)`；先对齐行标准化、置换次数与单/双侧 p 口径，再比较 I 与 p。`outputs/external_comparison_note.json` 记录对照项。

## 作业与自检

- 对应“作业与验收”：《空间自相关核查报告》可直接用 `outputs/report.md` 作为骨架；`outputs/morans_i_queen_rook.csv`、`outputs/permutation_tests.csv`、`outputs/moran_scatter.png`、`outputs/permutation_hist.png` 与 `outputs/ai_audit.csv` 对应提交物中的 I 与 p 值表、置换分布图与 AI_AUDIT。
- 报告已逐条回应验收清单：权重对角线 0/无孤立点/行标准化；n=49、I、置换次数、p 计算方式与 seed；queen 与 rook 同时给出并讨论差异；解释“各变量 I 不同却都显著/显著不等于强”并避免“强聚集/因果/高-高聚集区”式表述；不把局部坐标当经纬度作图。
- 自检命令：`python 示例/第二季/2-06/run.py`；重点核对日志与 `outputs/morans_i_queen_rook.csv`：`queen CRIME I=0.5002`、`rook CRIME I=0.5237`；`outputs/permutation_tests.csv`：`queen CRIME p=0.001`、`queen HOVAL p=0.030`、`queen OPEN p=0.422`；`queen_binary.npy` 行和标准化后全为 1、对角线和为 0。