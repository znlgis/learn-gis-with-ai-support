# 1-21 外部环境预演：Sen2Cor、L1C 与界面叠图

> 状态：**环境前提，未在本机实跑**。本机未安装 ESA Sen2Cor、未下载 Sentinel-2 L1C，也未在 QGIS/GeoLibre 中叠图；以下为流程讲解与预演清单，不产生“大气校正前后对比”的实测结论。

## 1. Sen2Cor（L1C → L2A）预演清单

1. 准备 Sentinel-2 **L1C** 原始产品（本数据包不含 L1C，只有 L2A 的成都 AOI 子集）。
2. 安装 ESA Sen2Cor（需单独配置 Python 环境与 DEM 辅助数据），确认 `L2A_Process --version` 可运行。
3. 命令示例：`L2A_Process --resolution 10 <L1C.SAFE目录>`，输出 `<L1C>.SAFE/S2A_MSIL2A_*.SAFE`。
4. 验证 L2A 输出中的 SCL、B02/B03/B04/B08/B11/B12 与 metadata，再按本示例脚本计算 NDVI。
5. **未在本机执行**：不写“大气校正前后对比”，只说明 L2A 已是地表反射率，本示例处理的是应用级预处理。

## 2. QGIS / GeoLibre 叠图预演清单

1. 在 QGIS 中加载 `outputs/ndvi_clear.tif` 与 `数据/03_遥感影像/s2_S2A_20230903_SCL.tif`（或按 SCL 类别导出的云/云影掩膜）。
2. 将 NDVI 设为伪彩色（如 RdYlGn，范围 -0.2–0.8），NoData 使用透明色，避免把 -9999 渲染成黑白块。
3. 叠加 SCL 云/云影图层（类别 3、8、9、10 高亮），对照 `outputs/ndvi_preview.png` 的三面板。
4. 对照 `outputs/scl_stats.csv` 检查云影与云分布是否符合图面；若界面不可用，用 `outputs/dem_resample_compare.png`、`outputs/ndvi_preview.png` 与终端统计作为独立验证。

## 3. 本机等价实现

- `python 示例/第一季/1-21/run.py`：完成 DN→反射率、NDVI、SCL 掩膜、统计、DEM 重采样、网格对齐与出图。
- `python 示例/第一季/1-21/preprocess_ndvi.py`：复现文案步骤 3 的核心输出。
- `gdalinfo -stats 示例/第一季/1-21/outputs/ndvi_clear.tif`：应显示有效像元 1,971,748、均值 0.4337、NoData=-9999。
