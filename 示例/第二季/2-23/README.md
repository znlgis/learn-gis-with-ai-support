# 2-23｜Cesium/3D Tiles/点云/BIM+GIS：浏览器里的三维 GIS

- 对应视频文案：[2-23_Cesium三维与点云BIM.md](../../../视频文案/第二季/2-23_Cesium三维与点云BIM.md)
- 演示入口：`python 示例/第二季/2-23/run.py`（仓库根执行，支持任意 cwd；本机实测约 4.8 s）
- 本机实测状态：已实跑通过；tileset/b3dm 头、校园建筑字段、两个 LiDAR DEM 统计与 PDAL 2.10 点云摘要/分类计数均本机实算。Cesium 页面为联网预演资产，**未做浏览器自动化实测**（Edge headless 两次尝试均超时，未生成截图），提供离线降级页。
- 外部预演项：Cesium 页面交互与浏览器加载（联网 CDN 前提）、点云→3D Tiles（pnts）转换/Potree/SMRF 重跑/无人机 ODM 正射/DSM（工具链前提），均未在本机执行。

## 这一集演示什么

本示例围绕“浏览器里的三维 GIS”拆成可核对的数据层与需预演的可视化层：① 用 Python `struct` 解析 3D Tiles 1.0 样例的 `tileset.json`（顶层 geometricError 500、root refine=REPLACE、三级 1/0.1/0 与 dragon_low/medium/high.b3dm）与三个 b3dm 的 28 字节头（magic、version、byteLength、featureTableJSON=20、其余表长 0）；② 核对校园建筑 `campus_buildings.geojson`（1,097 栋、151 个 name、20 个 building:levels 字符串、无 height、EPSG:4326、范围 104.0741–104.0959°E / 30.6246–30.6462°N），并按“levels×3 m，否则默认 1.5 层×3 m”做估算高度预渲染（4.5–120 m，全部标注为估算）；③ 用 GDAL 统计两个 LiDAR DEM（主 `lidar_dem.tif` 191×196、2 m、EPSG:3857、108.85–118.78 m、均值 114.04 m、有效 53.6%；SMRF 对照 190×196、105.23–118.97 m、均值 112.72 m、有效 67.9%），并用 PDAL 2.10 CLI 实跑点云摘要（782,682 点、LAS 1.4、点格式 7、含 RGB、Z 104.16–294.72 m）与 8 类分类计数；④ 生成 Cesium 页面（CDN 加载 CesiumJS 1.123.0，加载 dragon tileset、按 levels 挤出的校园建筑、Box.glb，固定显示“建筑高度为估算，仅教学示意”）与离线降级页；⑤ 输出许可矩阵与“三种三维”边界说明。

**关键结论**：dragon 是 Stanford Dragon 样例不是校园；校园建筑只有 20 栋有层数字段、0 栋有 height，页面高度是估算；LiDAR 与无人机数据都在美国（马里兰/明尼苏达），不是成都；Cesium 页面依赖联网 CDN，本机未做浏览器自动化实测；本集不把样例、估算与实测混为一谈。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：读取 tileset.json 与 b3dm 头（已实测） | 解析 tileset 顶层/根/子/孙 geometricError 与 content.uri、refine；`struct.unpack('<4sIIIIII')` 读 3 个 b3dm 头并与文件大小对照 | `tileset_b3dm_check.csv`；顶层 500、root refine=REPLACE、三级 1/0.1/0；b3dm 44,960 / 269,432 / 4,475,008 字节，magic=b3dm、v1、FTJSON=20、其余表长 0 |
| 步骤 2：核对校园建筑字段（已实测） | 读 GeoJSON 统计要素/name/levels/height、几何类型、经纬度范围；按层数估算高度并预渲染 | `campus_buildings_summary.json`、`campus_3d_preview.png`；1,097 / 151 / 20 / 无 height；Polygon；104.0741–104.0959°E / 30.6246–30.6462°N；估算高度 4.5–120 m |
| 步骤 3：核对两个 DEM 与 LiDAR 点云（DEM 已实测，点云摘要需 PDAL） | GDAL 读两版 DEM 尺寸/类型/CRS/NoData/高程/有效比例；PDAL 2.10 CLI 实跑 `info --summary` 与 `translate` 分类列计数（临时 CSV 用后即删） | `lidar_dem_stats.csv`、`lidar_pointcloud_summary.json`、`lidar_dem_compare.png`、`lidar_and_tiles_chart.png`；782,682 点、LAS 1.4 fmt 7 RGB、Z 104.16–294.72 m；分类 427,369/147,800/46,130/1,248/156,925/647/2,250/313 |
| 步骤 4：Cesium 页面（需预演/环境前提） | `site/index.html`：CDN 加载 Cesium 1.123.0、`baseLayer:false`、关闭默认控件、深色背景；`Cesium3DTileset.fromUrl`、`GeoJsonDataSource.load` + `getValue()` 读 `building:levels` 估算挤出、`Model.fromGltfAsync(Box.glb)`、相机 flyTo(104.085, 30.635, 1800)；CDN 失败显示离线降级视图 | `site/index.html`、`site/offline_preview.html`；**未在本机做浏览器自动化实测/未生成截图**，如实标注为环境前提 |
| 步骤 5：点云上浏览器与点云→DEM 的边界（预演/环境前提） | 不现场做 pnts 转换；展示 LiDAR 点云摘要与两个 DEM 对照，输出三种三维边界与许可矩阵，说明 LAZ→3D Tiles 点云/Potree/先做 DEM-DSM-体素化三条路线 | `three_3d_boundaries.md`、`license_matrix.csv`、`lidar_dem_compare.png`；明确“未做 pnts 转换、未用 ODM 生成正射/DSM” |

## 运行方式

依赖 Python 3.12、numpy、GDAL(osgeo)、geopandas、PDAL 2.10 CLI、matplotlib 与中文字体；无需联网即可完成全部核对与出图。命令：`python 示例/第二季/2-23/run.py`，本机约 4.8 s。固定无随机过程，结果可复现；临时分类 CSV 在系统临时目录创建并自动删除，不写 `_tmp/`。Cesium 页面查看方式：在仓库根执行 `python -m http.server 8000`，访问 `http://127.0.0.1:8000/示例/第二季/2-23/site/index.html`（需联网加载 CDN；离线/无 WebGL 时可打开 `site/offline_preview.html` 查看预渲染图与摘要）。

## 实测结果（真实运行）

- 3D Tiles：asset.version=1.0；顶层 geometricError=500；root geometricError=1、refine=REPLACE、带 ECEF transform；child 0.1；grandchild 0；uri 依次 dragon_low/medium/high.b3dm。
- b3dm 头：magic=b3dm、version=1、byteLength 与文件大小一致（44,960 / 269,432 / 4,475,008 字节）、featureTableJSONByteLength=20、featureTableBinary/batchTableJSON/batchTableBinary 均 0。
- 校园建筑：1,097 栋、Polygon、EPSG:4326，范围 [104.0741, 30.6246, 104.0959, 30.6462]；151 个 name、20 个 building:levels（字符串，样例 ['16','40','29','29',...]）、0 个 height；文件 689,955 字节；估算高度最小 4.5 m、中位 4.5 m、最大 120.0 m（有 levels 的 20 栋按层数×3 m，其余按 1.5 层×3 m）。
- LiDAR DEM（GDAL 实测）：`lidar_dem.tif` 191×196、Float64、2 m、EPSG:3857、NoData -9999、146,024 字节、108.85–118.78 m、均值 114.04 m、有效 53.6%（20,053 像元）；`lidar_dem_smrf.tif` 190×196、181,610 字节、105.23–118.97 m、均值 112.72 m、有效 67.9%（25,280 像元）。
- 两版 DEM 差值：本脚本按**同下标重叠像元**（19,978 个）计算，主−SMRF 最小 -1.29 m、最大 3.37 m、均值 0.17 m、平均绝对差 0.23 m。**与文案“最低约 3.62 m、均值约 1.32 m”的差异**来自两版 DEM 原点不同（x 差约 1.55 m、y 差约 1.77 m，需按坐标对齐/重采样后再作差）以及是否取绝对差/符号方向；本脚本在 `summary.json` 与图中明确标注“同下标口径，仅作量级对照”，不宣称与文案口径相同。两版 DEM 无真值，不能判谁更准，主 DEM 建议用 class 2 地面点版本，SMRF 仅作对照。
- LiDAR 点云（PDAL 2.10.0 CLI 实跑）：782,682 点、LAS 1.4、点格式 7、含 RGB、Z 104.16–294.72 m；分类计数 1 未分类 427,369、2 地面 147,800、7 低点/噪点 46,130、8 模型键点 1,248、9 水体 156,925、10 铁路 647、13 路面 2,250、18 建筑 313；`lidar_plot_raw.laz` 点格式 1、无 RGB、分类清零。
- Cesium 页面：`site/index.html` 使用 jsDelivr Cesium 1.123.0（CDN 本机 HEAD 请求 200），无 ion token；本机用 Edge headless 两次尝试截图（`--headless=new --enable-unsafe-swiftshader --virtual-time-budget=8000/18000`）均在 35 s 内未退出且无截图产出，**未完成浏览器自动化验证**，因此不列入实测产物，也不声称“控制台无报错/资源 200”已在浏览器中验证；离线降级页 `site/offline_preview.html` 可在无网环境查看数据摘要与三张预渲染图。

## 产物清单

| 文件 | 说明 |
|---|---|
| `outputs/summary.json` | tileset/b3dm、校园、DEM、点云、许可、Cesium 配置与检查项 |
| `outputs/tileset_b3dm_check.csv` | tileset 三级节点与 3 个 b3dm 头字段核对表 |
| `outputs/campus_buildings_summary.json` | 校园建筑字段统计、范围、层数样例与估算高度规则 |
| `outputs/lidar_dem_stats.csv` | 两个 LiDAR DEM 的尺寸、类型、CRS、NoData、高程统计与有效比例 |
| `outputs/lidar_pointcloud_summary.json` | PDAL 点云摘要、分类计数与 raw 版对照 |
| `outputs/license_matrix.csv` | 7 类资产来源/许可/边界矩阵（CC0、CC BY 4.0、SCEA 1.0、ODbL 1.0、公有领域、BSD-2-Clause） |
| `outputs/three_3d_boundaries.md` | “三种三维”（实景观测/人工估算/样例资产）边界说明，可直接用于作业 |
| `outputs/campus_3d_preview.png` | 校园建筑足迹与估算高度预渲染 + 高度分布直方图（matplotlib，非 Cesium） |
| `outputs/lidar_dem_compare.png` | 主 DEM、SMRF 对照 DEM 与同下标差值分布三联图 |
| `outputs/lidar_and_tiles_chart.png` | 点云 8 类计数柱状图 + 三个 b3dm 大小与 geometricError 对照 |
| `site/index.html` | Cesium 1.123.0 交互页面（CDN 联网前提；加载 dragon tileset、校园估算体块、Box.glb；固定标注高度估算；CDN 失败降级） |
| `site/offline_preview.html` | 离线降级预览页（数据摘要 + 三张预渲染图，不依赖 CDN） |

## 数据、许可与边界

- 3D Tiles：`数据/10_三维/3d_tiles_sample/`（tileset.json + 三个 b3dm + README）来自 CesiumGS/3d-tiles-samples（1.0/TilesetWithDiscreteLOD），**CC0 1.0**；Stanford Dragon 样例，**非校园**，`geometricError=0` 不是“没有误差”而是最细层阈值。
- glTF：`Box.glb`（1,664 字节）Khronos 样例 **CC BY 4.0**；`Duck.glb`（120,484 字节）**SCEA Shared Source License 1.0**，仅作加载教学、不用于商业再分发；二者都不是 BIM 成果。
- 校园建筑：`campus_buildings.geojson`（689,955 字节）© OpenStreetMap contributors，**ODbL 1.0**，2026-12-27 取数；川大望江校区及周边 1,097 栋；仅 20 栋有层数、0 栋有 height，页面与图固定标注“高度为估算，仅教学示意”，不可用于工程/规划/消防/日照计算。
- LiDAR：`lidar_plot.laz` / `lidar_plot_raw.laz` / `lidar_dem.tif` / `lidar_dem_smrf.tif` 来自 USGS 3DEP `MD_PotomacP2_TB_2021`，**公有领域**；美国马里兰 Poolesville 附近，**非成都**；EPSG:3857 非等距，量距离/面积/坡度需重投影到当地 UTM（约 EPSG:32618）；class 9 水体/7 低点噪点不能当地面；SMRF 版仅对照。
- 无人机：`images/DJI_0018–0035.JPG` 18 张（Brighton Beach，明尼苏达 Duluth 附近），原仓库 **BSD-2-Clause**（Copyright (c) 2017, Piero Toffanin），**图片本身未单列许可**，不声称 CC0/公有领域，商业再分发需联系原作者；无 GCP/RTK，本集未生成正射/DSM。
- Cesium 页面无 ion token、无真实密钥、无个人绝对路径；所有样例/数据均非成都实测三维。

## 外部环境与预演说明

- **Cesium 页面交互与浏览器加载**：需联网从 jsDelivr 加载 CesiumJS 1.123.0（本机仅验证 CDN HEAD 200），并从仓库根用 HTTP 服务打开（勿用 `file://`）；本机 **Edge headless 截图未成功**（两次 35 s 超时无产出），因此步骤 4 属**环境前提、未在本机实跑**，不声称已在浏览器中验证资源 200/控制台无报错。降级路径：`site/offline_preview.html` 直接展示预渲染图与数据摘要；联网后在浏览器打开 `site/index.html` 可按 README 的验证清单检查 Network 面板与 console。
- **点云→3D Tiles（pnts）转换、Potree、SMRF 重跑与无人机 ODM 正射/DSM**：本机未安装 Entwine/Potree 转换器、ODM，也未重跑 SMRF，属**环境前提、未在本机执行**；本示例只展示 LAZ 摘要与两版现成 DEM，不声称做过 pnts 转换或生成正射/DSM。三条路线（LAZ→3D Tiles 点云、Potree、先做 DEM/DSM/体素化）已在 `three_3d_boundaries.md` 说明。
- 若在浏览器预演：`python -m http.server 8000` 后访问页面；检查 `tileset.json`、三个 b3dm、`campus_buildings.geojson`、`Box.glb` 返回 200；拉近看 dragon LOD 从 low→medium→high；临时把层数改固定 3 层再改回观察体块变化；截图留存。以上均需联网环境，本机未完成。

## 作业与自检

- 支撑作业《三维校园与点云演示包》：① Cesium 页面代码 `site/index.html`（含说明、估算高度标注与离线降级）；② 数据核对记录：`tileset_b3dm_check.csv`、`campus_buildings_summary.json`、`lidar_dem_stats.csv`、`lidar_pointcloud_summary.json`；③ 许可署名表：`license_matrix.csv`（CC0 / CC BY 4.0 / SCEA 1.0 / ODbL / 公有领域 / BSD-2-Clause 且图片未单列许可）；④ “三种三维”边界说明：`three_3d_boundaries.md`；⑤ `AI_AUDIT.md` 可据上述口径与未实跑项撰写。
- 自检：`python 示例/第二季/2-23/run.py` 应打印 `[CHECK] PASS`（tileset 1/0.1/0、b3dm 44,960/269,432/4,475,008 与 FTJSON=20、校园 1,097/151/20/False、DEM 191×196 与 114.04/112.72、点云 782,682 与 8 类计数、LAS 1.4 fmt 7 RGB、raw fmt 1 无 RGB）并生成 `outputs/summary.json`。
- 文案自检命令：`gdalinfo -stats 数据/06_点云与无人机/lidar_dem.tif`；`pdal info --summary 数据/06_点云与无人机/lidar_plot.laz`；统计 `campus_buildings.geojson` 要素数应为 1097。
