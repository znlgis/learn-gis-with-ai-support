# 1-20 步骤 8 外部预演：QGIS / GeoLibre 波段合成

> 状态：**环境前提，未在本机实跑**。本机以 GDAL/Python 生成的真/假彩色 GeoTIFF 与 `outputs/band_combo_preview.png` 作为等价验证；界面操作需在装有 QGIS 或已连接 GeoLibre 工作台的机器上预演并准备备用截图。

## QGIS 预演清单

1. 打开 QGIS，图层 → 添加图层 → 添加栅格图层，选择 `数据/03_遥感影像/s2_l2a_20230903_stack.tif`。
2. 图层属性 → 符号化 → 渲染类型选“多波段彩色”。
3. 真彩色：红=B04_red（Band 3）、绿=B03_green（Band 2）、蓝=B02_blue（Band 1）；对比度增强选“最小/最大值”或“累计计数裁剪 2%–98%”。
4. 标准假彩色：红=B08_nir（Band 4）、绿=B04_red（Band 3）、蓝=B03_green（Band 2）。
5. 目视检查：假彩色中植被应呈红色、水体偏暗蓝黑、建成区灰青；与 `outputs/band_combo_preview.png` 及 `outputs/false_color.tif` 的位置、色调对照。
6. 注意：QGIS 界面里的 Band 编号与 `gdal_translate -b` 的堆栈内部序号相同；不要与单波段文件名（B02/B03/B04/B08）混淆。

## GeoLibre 预演清单

1. 在已连接的 GeoLibre 工作台打开/添加 `s2_l2a_20230903_stack.tif`（或等待根代理确认工作台连接后再演练）。
2. 图层样式使用多波段 RGB：真彩色（3,2,1）、假彩色（4,3,2），拉伸方式选 2%–98% 线性拉伸。
3. 截图保存到本集 `outputs/`（仅当实际执行界面操作后）；未执行前以命令行产物为准，不声称为本机实测。

## 降级/备用方案

- 界面不可用：直接使用 `outputs/band_combo_preview.png`、`outputs/true_color.tif`、`outputs/false_color.tif` 进行讲解与对照。
- 复现命令：
  - `gdal_translate -b 3 -b 2 -b 1 -ot Byte -scale 数据/03_遥感影像/s2_l2a_20230903_stack.tif true_color.tif`
  - `gdal_translate -b 4 -b 3 -b 2 -ot Byte -scale 数据/03_遥感影像/s2_l2a_20230903_stack.tif false_color.tif`
