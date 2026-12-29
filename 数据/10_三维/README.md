# 10_三维 数据说明（用于 2-23 Cesium/3D Tiles/点云/BIM+GIS）

本目录提供三类小数据：3D Tiles 分层细节样例、glTF 模型、校园建筑 GeoJSON；配合 `数据/06_点云与无人机/lidar_plot.laz` 可做浏览器三维演示。

## 一、3D Tiles 分层 LOD 样例（CC0）

- **路径**：`3d_tiles_sample/`（`tileset.json`、`dragon_low.b3dm`、`dragon_medium.b3dm`、`dragon_high.b3dm`、`README.md`、`REPO_README.md`、`INSTRUCTIONS.md`、`screenshot/screenshot.gif`）。
- **来源**：CesiumGS/3d-tiles-samples 的 `1.0/TilesetWithDiscreteLOD`（https://github.com/CesiumGS/3d-tiles-samples），**CC0 1.0**。
- **内容**：Stanford Dragon 网格的 3 级离散 LOD，根节点低模 → 子节点中模 → 孙节点高模；用于讲清 3D Tiles 的 `geometricError`、屏幕空间误差（SSE）、替换细化与 b3dm 封装。
- **注意**：这是“三维对象样例”，不是校园实景；演示时不要声称是川大三维模型。

## 二、glTF 模型（Box / Duck）

- `gltf/Box.glb`（约 1.6KB）：Khronos glTF Sample Assets 的 Box 模型，**CC BY 4.0**（`Box_LICENSE.md` / `CC-BY-4.0.txt`）。
- `gltf/Duck.glb`（约 120KB）：Khronos glTF Sample Assets 的 Duck 模型，模型文件适用 **SCEA Shared Source License 1.0**（`Duck_LICENSE.md` / `SCEA.txt`）；仅作 glTF 加载教学，不用于商业再分发。
- 用于讲 glTF/glb 是 3D Tiles 的负载格式之一、BIM 模型导出 glTF 后在 Cesium 中作为 Entity/Model 加载的路径。本包没有真实 BIM 工程模型，讲稿应如实称“glTF 示例模型”，不要把 Box/Duck 称为 BIM 成果。

## 三、校园建筑（OSM，ODbL）

- **文件**：`campus_buildings.geojson`（图层 campus_buildings，**1,097 个 Polygon**，约 690KB，EPSG:4326，范围 104.0741–104.0959°E，30.6246–30.6462°N）。
- **来源**：OpenStreetMap Overpass API，四川大学望江校区及周边，2026-12-27 获取；© OpenStreetMap contributors，ODbL 1.0。查询与版权说明记录在 GeoJSON 元数据中，许可原文见同目录 `ODbL-1.0.txt`、`OSM_copyright.txt`。
- **字段**：`building`（建筑类型）、`name`（151 栋有名称）、`building:levels`（20 栋有记录，字符串）。**没有 height 字段**；Cesium 中可用 `building:levels × 3m` 估算高度，缺省时给 1–2 层默认值，并在屏幕上标明“高度为估算，仅教学示意”。
- **定位**：建筑为真实校园范围 OSM 数据，但三维体块是由二维面 + 估算高度在 Cesium 中挤出形成 `Cesium.PolygonGraphics`（extrudedHeight），**不是实景三维/倾斜摄影/BIM 模型**。

## 四、Cesium 最小演示思路（本机未安装 Cesium/浏览器自动化，需预演）

1. 本地起静态服务器（如 `python -m http.server 8000`），在 HTML 中加载 CesiumJS（`https://cesium.com/downloads/cesiumjs/releases/` 或 npm 安装）。若使用 Cesium ion 默认底图需 token；不想用 token 时可用 OpenStreetMap 影像/自然地球底图并注明。
2. `Cesium3DTileset.fromUrl('数据/10_三维/3d_tiles_sample/tileset.json')` 加载龙模型，调整相机与 `maximumScreenSpaceError`，观察 LOD 切换。
3. 用 `Cesium.GeoJsonDataSource.load('数据/10_三维/campus_buildings.geojson')` 加载建筑，把 `polygon.extrudedHeight` 设为 `levels * 3`，`height` 设为 0 或 DEM 近似值；飞到校园范围（约 104.085°E，30.635°N）。
4. `Cesium.Model.fromGltfAsync` 加载 `gltf/Box.glb` 或 `gltf/Duck.glb`，讲 glTF 与 BIM+GIS 的衔接。
5. 点云：`lidar_plot.laz` 需先转换为 3D Tiles（`pnts`）或 Cesium 可读格式；2-23 讲“点云入库→瓦片化→浏览器”，若课堂上不转换，可用 Potree/CloudCompare 展示作为替代，并标注该步需要额外工具。

## 五、许可与复现

- 3D Tiles 样例：CesiumGS，CC0 1.0（`3d_tiles_sample/README.md`）。
- glTF：Box CC BY 4.0；Duck SCEA 1.0（见 `gltf/` 内许可文件）。
- 校园建筑：OSM，ODbL 1.0；使用需署名 © OpenStreetMap contributors。
- 采集与元数据：`数据/_staging/edge_drone_lidar_3d_meta.json`。
