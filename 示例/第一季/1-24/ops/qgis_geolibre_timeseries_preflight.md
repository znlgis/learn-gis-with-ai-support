# 1-24 步骤 5 外部预演：QGIS 时间管理器 / GeoLibre 时序图层

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 统计与三张图（`outputs/ndvi_timeseries.png`、`outputs/ndvi_change_trend.png`、`outputs/ndvi_delta_hist.png`）为等价验证，不声称在 QGIS 时间管理器或 GeoLibre 中完成界面实测。

## QGIS 时间管理器预演清单

1. 加载 `数据/03_遥感影像/ndvi_2019_2023_stack.tif`（5 波段 Float32，NoData=-9999），或五个单年文件 `数据/03_遥感影像/ndvi_2019_103.92.tif` … `ndvi_2023_103.92.tif`。
2. 若用堆栈：图层属性 → 波段渲染，按 Band1–5 逐期检查；更推荐用“时间管理器”把五个单年栅格作为时间序列栅格图层（Start/End 字段设为 2019-01-01 … 2023-12-31）。
3. 设置统一色带（如 RdYlGn，范围 -0.2–0.8，NoData 透明）与相同拉伸，避免随年份自动拉伸造成视觉伪变化。
4. 按年份播放（间隔 1–1.5 秒），重点对比 2022-07-08 与 2023-09-03 的差异，并同时对照 `outputs/ndvi_timeseries.png` 的年度均值曲线。
5. 注意：单景年度 NDVI 受物候/残余云影响；时间管理器动画不是变化检测结论，讲解时需口头标注限制。

## GeoLibre 时序图层预演清单

1. 在已连接的工作台依次添加五个单年 NDVI 栅格（或 5 波段堆栈按年切换），配置统一点色带与 NoData 透明。
2. 按 2019→2023 依次切换/播放，对照 `outputs/ndvi_change_trend.png` 的差值图与 OLS 趋势图。
3. 若工作台未连接，使用本地三张图与 `outputs/summary.json` 数字替代，并在录屏中说明“界面未在本机实测”。

## 本机等价实现

- `python 示例/第一季/1-24/run.py`：逐年统计、三组差值、共同有效对照、OLS 趋势、中值、WorldCover 分层、三张图与报告。
- `python 示例/第一季/1-24/ndvi_ts.py`：复现文案步骤 2–4 的核心输出（约 5 秒）。
