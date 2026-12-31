# 1-23｜遥感分类：99% 精度是真的吗

- **对应视频文案**：[1-23_遥感分类：99%精度是真的吗.md](../../../视频文案/第一季/1-23_遥感分类：99%精度是真的吗.md)
- **演示入口**：`python 示例/第一季/1-23/run.py`（仓库根目录执行，也支持任意 cwd）
- **本机实测状态**：已实跑通过（Python 3.12.16 / GDAL 3.13.4 / scikit-learn 1.10.0，约 17 秒，退出码 0）
- **外部预演项**：QGIS 分类结果展示、GeoLibre 分类结果展示 —— 环境前提，未在本机实跑；本机以 Python/sklearn 流程与预览图、预测栅格做等价验证。

## 这一集演示什么

本集用真实课程数据反驳“99% 分类精度”的幻觉：以 Sentinel-2 L2A 6 波段反射率 + NDVI + NDBI 共 8 维特征，对 ESA WorldCover 2021 参考标签（6 类）做随机森林分类。平衡抽样 6 类 × 6,000 = 36,000；训练集准确率虽为 1.0，但随机 5 折仅 **0.5497**、空间块 5 折 **0.5298**、留出法 OA **0.5521** / Kappa **0.4626**，全图一致率 **49.41%**。

同时展示精度数字如何被抽样与基线扭曲：按真实占比抽 30,000 像元时随机 5 折升到 **0.6829**，多数类基线已有 **0.5471**（只高 13.6 个百分点）；WorldCover 是 2021 自动分类参考、不是真值，且与 2023 影像相差两年。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：确认环境与数据元信息 | 打印 sklearn 1.10.0 等版本；核对 WorldCover 1640×1290 Byte 10–80 NoData=0、六类计数与占比；S2 堆栈 6 波段与 BAND_NAMES | `outputs/summary.json` 的 environment/worldcover；46 项断言 |
| 步骤 2：跑分类脚本 `rf_accuracy.py`（平衡抽样 + 随机/空间两种验证） | 8 维特征、6×6,000 平衡样本；RF(120 树, seed 42)；随机 5 折、空间块 5 折（129×164 像元块，GroupKFold）、70/30 留出法、混淆矩阵、每类 F1 | `outputs/accuracy_metrics.json`、`outputs/cv_folds.csv`、`outputs/confusion_matrix.csv`、`outputs/confusion_matrix.png`、`outputs/class_metrics.csv` |
| 步骤 3：不平衡抽样与多数类基线对照 | 30,000 真实占比样本（seed 7）随机 5 折 RF 0.6829，Dummy 多数类 0.5471 | `outputs/accuracy_metrics.json` 的 unbalanced；终端与报告对照 |
| 步骤 4：特征重要性与全图一致率 | 8 维重要性合计 1.000；rf2 对全图 mask 预测，一致率 49.41% 及分类别一致率 | `outputs/feature_importance.png`、`outputs/classification_preview.png`、`outputs/predicted_worldcover_rf.tif` |
| 步骤 5（环境前提，需预演）：QGIS / GeoLibre 分类结果展示 | 提供外部预演清单与降级方案；本机不做界面实测 | `ops/qgis_geolibre_classification_preflight.md` |

## 运行方式

- **依赖**：Python 3.12、GDAL 3.13+（`osgeo.gdal`）、NumPy、scikit-learn 1.10+、matplotlib（自动选择中文字体）。无需联网、Docker 或外部服务；`n_jobs=-1` 会并行使用本机 CPU。
- **一键命令**（仓库根目录）：`python 示例/第一季/1-23/run.py`；分步脚本：`python 示例/第一季/1-23/rf_accuracy.py`。
- **预计耗时**：约 17 秒（本机实测 16.8–17.3 秒）；运行会重建 `outputs/` 产物，不修改原始数据。整套输出约 1.5 MB。
- **可复现性**：固定 `random_state=42`、`default_rng(42)/default_rng(7)`；sklearn 版本不同时末位小数可能变化 0.001–0.005。

## 实测结果

- **环境**：Python 3.12.16、GDAL 3.13.4、scikit-learn 1.10.0、matplotlib 3.11.2；中文字体 Microsoft YaHei。
- **WorldCover**：1640×1290 Byte，min 10 / max 80 / NoData=0；像元数 Built 1,161,647（54.91%）、Tree 540,796（25.56%）、Crop 236,036（11.16%）、Grass 93,930（4.44%）、Bare 74,094（3.50%）、Water 9,097（0.43%）；合计 2,115,600。
- **平衡样本**：36,000（{10: 6000, 30: 6000, 40: 6000, 50: 6000, 60: 6000, 80: 6000}），`X.shape=(36000, 8)`。
- **随机 5 折**：0.5432 / 0.5474 / 0.5485 / 0.5514 / 0.5581，均值 **0.5497**。
- **空间块 5 折**：0.5554 / 0.5280 / 0.5335 / 0.5470 / 0.4851，均值 **0.5298**（块编号 rows//129×1000+cols//164）。
- **留出法**（70/30，n_test=10,800）：OA **0.5521**，Kappa **0.4626**，对角线和 5,963；训练集准确率 1.0。
- **每类 F1**：Tree 0.527、Grass 0.435、Crop 0.470、Built 0.482、Bare 0.499、Water 0.886。
- **不平衡抽样**：30,000（seed 7；各类计数 Built 16,412、Tree 7,719、Crop 3,402、Grass 1,289、Bare 1,035、Water 143）；随机 5 折逐折 0.6818/0.6842/0.6848/0.6848/0.6790，均值 **0.6829**；多数类基线 **0.5471**。
- **特征重要性**：B12 0.162、B11 0.149、NDVI 0.122、B08 0.119、B03 0.116、B02 0.114、B04 0.110、NDBI 0.107（合计 0.999，四舍五入为 1.000）。
- **全图一致率**：**49.41%**；分类别 Water 95.64%、Bare 54.98%、Tree 49.71%、Built 49.68%、Crop 46.30%、Grass 43.37%。
- **自检**：`run.py` 内 46 项断言全部 PASS；`python 示例/verify_examples.py --ep 1-23` 通过。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：环境、样本、随机/空间 CV、留出法、不平衡对照、特征重要性、全图一致率、检查与边界 |
| `outputs/accuracy_metrics.json` | 完整精度指标：逐折准确率、混淆矩阵、F1/精确率/召回率、特征重要性、分类别全图一致率 |
| `outputs/cv_folds.csv` | 随机 5 折、空间块 5 折、不平衡 5 折与 Dummy 基线逐折准确率 |
| `outputs/confusion_matrix.csv` | 留出法 6×6 混淆矩阵（行=参考、列=预测，带类别名表头） |
| `outputs/class_metrics.csv` | 每类精确率/召回率/F1 与全图一致率 |
| `outputs/confusion_matrix.png` | 6×6 混淆矩阵热图（样本数 + 行归一化比例），含 OA/Kappa/对角线和与署名 |
| `outputs/feature_importance.png` | 8 维特征重要性水平条形图，含数值标注与“非因果”说明 |
| `outputs/classification_preview.png` | 参考 vs 预测分类图 + 分类别全图一致率条形图，含图例、坐标与数据署名 |
| `outputs/predicted_worldcover_rf.tif` | 全图 RF 预测栅格（1640×1290 Byte，DEFLATE，NoData=0；mask 内 2,115,600 有效像元，类别码 10/30/40/50/60/80） |
| `outputs/accuracy_report.md` | 精度报告：随机/空间 CV、混淆矩阵、每类 F1、不平衡基线、“99%”反驳、约 55% 的 200 字解释与边界 |
| `ops/qgis_geolibre_classification_preflight.md` | 步骤 5 的 QGIS / GeoLibre 展示预演清单与降级方案（未在本机实跑） |

## 数据、许可与边界

- **Copernicus Sentinel-2 L2A**（免费开放，需署名）：`数据/03_遥感影像/s2_l2a_20230903_stack.tif`（2023-09-03，S2A_48RUU_20230903_1_L2A）；许可原文 `数据/许可/Copernicus_Sentinel_license.txt`。
- **ESA WorldCover 2021 v200**（CC BY 4.0）：`数据/05_土地覆盖/worldcover_2021_chengdu.tif`，参考标签；许可原文 `数据/许可/ESA_WorldCover_license.txt`。
- **边界**：① WorldCover 是 2021 年自动分类参考标签，**不是地面真值**，且与 2023-09-03 影像相差两年；② 本示例未用 SCL 额外云掩膜，WorldCover≠0 且 B04/B08>0 的像元全部参与（本景该 mask 为 2,115,600，与全图一致）；③ 分类器仅用于教学与精度审计，输出精度不代表生产可用精度；④ 不平衡抽样 0.6829 与平衡样本 0.5497 先验不同，不可直接比较；⑤ 空间块大小 129×164 像元沿用文案口径（约 1.29 km × 1.64 km），不是多尺度敏感性实验；⑥ 未修改 `数据/` 下任何文件。

## 外部环境与预演说明

**QGIS 分类结果展示** 与 **GeoLibre 分类结果展示** 属环境前提，本机未在 QGIS 或 GeoLibre 界面实测，**未在本机实跑**。预演步骤（加载参考与预测栅格、相同唯一值配色、NoData=0 透明、叠加对比混淆区域）见 `ops/qgis_geolibre_classification_preflight.md`；本机以 `outputs/predicted_worldcover_rf.tif`、`outputs/classification_preview.png`、`outputs/confusion_matrix.png`、`outputs/feature_importance.png` 作为等价验证。

## 作业与自检

- **作业对应**：`rf_accuracy.py` 可直接运行复现文案步骤 2（约 15–20 秒）；`outputs/accuracy_report.md` 为“成都 WorldCover 监督分类精度报告”，含随机 CV、空间 CV、Kappa、每类 F1、多数类基线、对 99% 的反驳与约 200 字“为什么约 55% 而不是 99%”的解释；`outputs/confusion_matrix.png` 为混淆矩阵图。
- **自检命令**（仓库根目录）：
  - `python 示例/第一季/1-23/run.py`（全部 [CHECK] PASS，退出码 0）
  - `python 示例/第一季/1-23/rf_accuracy.py`（输出 `random5 ... mean 0.5497`、`spatial5 ... mean 0.5298`）
  - `python 示例/verify_examples.py --ep 1-23`（结构与元数据校验）
- **验收核对点**：样本 36,000；随机 0.5497、空间 0.5298、留出 0.5521 / Kappa 0.4626；Water F1 0.886、Grass F1 0.435；多数类基线 0.5471（全图建成区占比 54.91%）；明确 WorldCover 是 2021 参考标签而非真值；说明训练集 1.0 过拟合与先验不同不可比等至少一种精度虚高机制。
