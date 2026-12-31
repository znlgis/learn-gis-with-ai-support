# 1-18 Brighton Beach 18 张样例航测任务书与复现计划

## 1. 测区与数据

- 数据：Brighton Beach 公开样例 18 张连续子集（DJI_0018.JPG–DJI_0035.JPG，1600×900，约 10.26 MB）；位置约 46.8423–46.8430°N、-91.9946–-91.9935°E（美国明尼苏达 Duluth 附近）
- 许可：原仓库 pierotofy/drone_dataset_brighton_beach 为 BSD-2-Clause（Piero Toffanin 2017）；图片未单列许可，仅课程教学使用，商业再分发前联系原作者
- 目标（教学）：练习航测任务书、清单质检、ODM 最小命令预演与失败判断；不承诺形成可交付正射/DSM/点云

## 2. 航线参数（实测 vs 假设）

| 项目 | 数值 | 类型 | 依据 |
|---|---|---|---|
| 照片数 | 18 张（原仓库 77 张的连续子集） | 实测 | image_inventory.csv 与 images/ 计数 |
| 影像尺寸 | 1600×900 | 实测 | 清单与 EXIF |
| 相机高度读数 | 198.31–198.71 m（波动 0.4 m） | 实测（EXIF 相机高度，不是相对航高） | 清单 alt_m / EXIF |
| 相邻像主点间距 | 均值 15.03 m，最小 13.43 m，最大 25.86 m，总路径 255.6 m | 实测（球面近似，米级误差） | 由清单 GPS 计算 |
| 较大间距段 | 25.86 m、25.42 m（其余约 13.4–14.1 m） | 实测 | 见 outputs/flight_geometry.png |
| FOV=80°、H=198.55 m 下的覆盖宽度/重叠 | W=333.2 m；重叠 95.5%/92.2%/96.0% | 假设示例 | 无相机内参/地面高程，仅公式演示 |
| GSD / 相对航高 | 不报数值 | 不可计算 | 缺相机内参、像元尺寸与地面高程 |

## 3. GCP 布设示意（建议；本数据无 GCP）

- 本数据包内 GCP 文件数为 0，照片画面无靶标；以下仅为真实项目建议：
- 在航带四角与中心布设 5 个以上清晰地面控制点（十字靶标或油漆标记），用 RTK/全站仪测 CGCS2000 坐标与高程；
- 四周 GCP 包围测区、中心 1 个检核点；像片重叠区与航带两端优先；
- 点位尽量位于硬化地面/道路交叉口，避开树荫、车辆与水面反光；记录点号、坐标、高程、拍摄时间与照片编号；
- 外业同时记录相机型号、焦距/像元尺寸、航高设计值与实际航高、重叠度设计值；
- 本集图件 outputs/flight_geometry.png 右下角给出“建议 GCP 位置”示意（空心三角），仅作布设教学，不是本数据实测。

## 4. ODM 最小命令（环境前提，需预演，未在本机实测）

    docker --version
    $src = (Resolve-Path 数据/06_点云与无人机).Path
    docker run --rm -v "${src}:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4

- 目录前提：--project-path 指向项目根 /datasets，位置参数 brighton 是数据集名；容器内 /datasets/brighton/images/ 即本地 数据/06_点云与无人机/images/。
- 本机预检：Docker 可用 = False；**未运行 ODM**，数据目录无任何 odm_* 产物。
- 若成功预计生成：odm_orthophoto/odm_orthophoto.tif、odm_dem/dsm.tif、odm_dem/dtm.tif、odm_georeferencing/odm_georeferenced_model.laz、odm_texturing/odm_textured_model_geo.obj。
- 验证（若已运行）：gdalinfo -stats 检查尺寸、CRS、NoData、值域；对比正射范围是否覆盖照片 GPS 包络（46.8423–46.8430°N、−91.9946~−91.9935°W）。

## 5. 失败判断与降级路径（需预演）

- 若 ODM 失败：先读日志记录关键信息（照片数量不足、匹配失败、内存不足等）；判断属于“样本太少/覆盖不足、弱纹理、运动模糊或过曝、无 GCP/RTK”哪一类。
- 降级顺序：① 先核对照片覆盖与重叠；② 降低 --pc-quality、--feature-quality 保证跑通；③ 不建议一上来提高参数或把输出分辨率调到 1。
- 替代展示：本机无 ODM 时，用 USGS 3DEP lidar_plot.laz 的 PDAL 读取与 DEM 对照展示“点云到高程栅格”链路，或用 3D Tiles 样例展示三维瓦片；必须说明二者都不是本次无人机重建的结果。
- 环境前提：ODM/WebODM 与 Docker、QGIS 查看正射/DSM、商业空三软件均未在本机运行；录制前须在装有 Docker 的环境预演，或明确说明本集为流程讲解 + 预演方案。

## 6. 验收自查

- 全文不出现“已生成正射/DSM”的表述；ODM 命令目录结构正确；不承诺厘米级精度；18 张、1600×900、高度 198.31–198.71 m、间距 13.43–25.86 m（均值 15.03、总路径 255.6 m）、BSD-2-Clause 与图片未单列许可均已写明。
