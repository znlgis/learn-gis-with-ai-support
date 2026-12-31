# 1-23 步骤 5 外部预演：QGIS / GeoLibre 分类结果展示

> 状态：**环境前提，未在本机实跑**。本机以 Python/sklearn 命令行流程与 `outputs/classification_preview.png`、`outputs/predicted_worldcover_rf.tif` 为等价验证，不声称在 QGIS 插件或 GeoLibre 界面完成实测。

## QGIS 预演清单

1. 加载 `outputs/predicted_worldcover_rf.tif` 与 `数据/05_土地覆盖/worldcover_2021_chengdu.tif`。
2. 参考标签：按类别 10/30/40/50/60/80 唯一值渲染（树木深绿、草地浅绿、农田黄、建成区红、裸地灰、水体蓝），NoData 透明。
3. 预测栅格使用相同类别配色与 NoData=0 透明，便于逐像元对比。
4. 叠加两图层（上：预测，下：WorldCover；或使用栅格计算器差分），标出建成区/裸地、草地/农田混淆集中区与类别交界混合像元带。
5. 对照 `outputs/classification_preview.png` 与 `outputs/accuracy_report.md` 的混淆矩阵核对错分方向。
6. 注意：`predicted_worldcover_rf.tif` 只在 WorldCover≠0 且 B04/B08>0 的 mask 内有效，其余为 0；不要把 0 当一类。

## GeoLibre 预演清单

1. 在已连接的工作台分别添加参考与预测栅格，配置相同的唯一值分类色带。
2. 用卷帘/透明度对比，或将预测图层置于上方并设置 NoData=0 透明。
3. 若工作台未连接：使用本地 `outputs/classification_preview.png` 与混淆矩阵截图替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-23/run.py`：环境与数据核对、RF 训练与双 CV、不平衡抽样、全图预测与一致率、三张图与报告。
- `python 示例/第一季/1-23/rf_accuracy.py`：复现文案步骤 2 的核心输出（约 15–20 秒）。
