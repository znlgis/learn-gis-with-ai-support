# 2-23 “三种三维”边界说明（可直接用于作业）

| 类型 | 本集对象 | 数据性质 | 能说什么 | 不能说什么 |
|---|---|---|---|---|
| ① 实景观测/实测点云 | `lidar_plot.laz`（USGS 3DEP，马里兰，782,682 点，LAS 1.4 点格式 7 含 RGB，Z 104.16–294.72 m）及其派生 `lidar_dem.tif`（主，class 2 地面点，108.85–118.78 m）与 `lidar_dem_smrf.tif`（SMRF 重分类对照，105.23–118.97 m） | 真实机载 LiDAR 观测点云 + 派生栅格；**美国马里兰，非成都**；两版 DEM 无真值，主 DEM 建议为 class 2 地面点版本，SMRF 仅作对照 | 可讲点云分类、地面点→DEM 流程、两版 DEM 的差异量级（同下标均值差约 1.32 m 量级）、EPSG:3857 非等距需重投影 | 不能宣称 SMRF 更准（无真值）；不能把 3857 当等距坐标量距离/面积/坡度；不能把 class 9 水体/7 低点噪点当地面；不能外推到成都 |
| ② 人工估算/示意 | `campus_buildings.geojson` 的挤出体块（1,097 栋，151 个 name、20 个 building:levels、**无 height 字段**；按 levels×3 m 或默认 1.5 层×3 m 估算，估算高度 4.5–120 m） | OSM 建筑轮廓（真实平面位置，川大望江校区及周边，EPSG:4326） + 人为高度假设；页面与预渲染图固定标注“建筑高度为估算，仅教学示意” | 可讲 GeoJSON 属性读取（`getValue()`）、按层数估算挤出、体块对比、标注不确定性的方法 | 不能当真实建筑高度/BIM/日照/消防/规划依据；不能把估算高度用于工程计算；不能把校园建筑与 dragon 样例混为同一模型 |
| ③ 样例/教学资产 | `dragon_low/medium/high.b3dm`（3D Tiles 1.0 离散 LOD，CC0，Stanford Dragon，**非校园**）；`Box.glb`（CC BY 4.0）与 `Duck.glb`（SCEA 1.0）仅作 glTF 加载样例；`images/DJI_0018–0035.JPG` 18 张 Brighton Beach 无人机影像（无 GCP/RTK，未生成正射/DSM） | 公开教学样例/素材，不是本项目的三维成果；无人机图片本身未单列许可 | 可讲 3D Tiles 三级 geometricError（1/0.1/0）与 b3dm 头、glTF 加载、无人机影像清单与“需 GCP/RTK + ODM 才能生成正射/DSM”的边界 | 不能把 dragon 当校园模型；不能把 Box/Duck 当 BIM 成果；不能声称已用 ODM 生成正射/DSM；不能声称无人机影像可商用 |

**关键边界**：
- 本集所有统计数字均由本机 GDAL/OGR/Python/PDAL 实测（b3dm 头用 Python struct 解析；点云摘要与分类计数用 PDAL 2.10.0 CLI 实跑）。
- Cesium 页面（`site/index.html`）需联网加载 jsDelivr 上的 CesiumJS 1.123.0，并从仓库根用 HTTP 服务打开（`python -m http.server 8000`，勿用 `file://`）；本机未做浏览器自动化实测，页面提供 CDN 失败时的离线降级视图。
- 点云上浏览器（pnts/glTF 点云切瓦片、Potree）与 SMRF 重跑未在本机执行；无人机 18 张影像未生成正射/DSM；ODM、Entwine/Potree 转换器属环境前提。
- 无 Cesium ion token、无真实密钥；数据与样例均非成都实测三维；公开使用须保留 CC0 / CC BY 4.0 / SCEA 1.0 / ODbL / 公有领域 / BSD-2-Clause 署名，并注明图片未单列许可。
