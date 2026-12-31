# 1-22 步骤 7 外部预演：QGIS / GeoLibre 三指数出图

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 计算结果与 `outputs/indices_preview.png` 作为等价验证，不声称在 QGIS 栅格计算器或 GeoLibre 界面完成实测。

## QGIS 预演清单

1. 将三指数输出为 1640×1290 Float32 GeoTIFF（NoData=-9999）；本示例为控制体积未落盘全栅格，可按 README 中的公式用 GDAL/NumPy 现场生成。
2. 添加栅格图层，符号化使用单波段伪彩色：NDVI 建议 RdYlGn（-0.2–0.8），NDWI 建议 BrBG 或蓝-红发散（-0.85–0.5），NDBI 建议 RdBu（-0.6–0.6）。
3. 渲染属性中把 NoData 设为透明；**不要用默认拉伸把 -9999 显示成黑/白块**。
4. 叠加 SCL 水体（类别 6）轮廓或栅格，检查 NDWI>0 与 SCL 水体不一致区域（NDWI>0 共 24,564，仅 870 落在 SCL 水体）。
5. 与 `outputs/indices_preview.png` 对照色调、空间格局与统计标注。

## GeoLibre 预演清单

1. 在已连接的工作台添加三指数栅格（或导出为 COG）与 SCL 水体图层。
2. 为 NDVI/NDWI/NDBI 分别配置灰度或发散色带，明确 NoData 透明；叠加 SCL 水体轮廓目视核查。
3. 若工作台未连接，使用本地预览图与统计表替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-22/run.py`：重采样 B11、计算三指数、clear 统计、五种排错实验、SCL/WorldCover 交叉检查、出图。
- `python 示例/第一季/1-22/indices.py`：复现文案步骤 4 的核心输出与 UInt16 溢出实验。
- 自检：`python 示例/verify_examples.py --ep 1-22`。
