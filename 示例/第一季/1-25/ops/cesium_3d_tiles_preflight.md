# 1-25 外部预演：CesiumJS 3D Tiles 浏览器加载（及 PDAL/ogrinfo 命令）

> 状态：**环境前提，未在本机实跑**。本机没有启动 CesiumJS 浏览器页面，也未做 3D Tiles 加载/点云转 3D Tiles；本机已实跑 `pdal info --summary`、`lidar_dem.tif` 与 GeoJSON 字段核对，并生成 `outputs/3d_data_audit.json`、`outputs/lidar_3d_audit.png` 作为等价验证。CesiumJS 加载属于第二季 2-23 内容扩展，本集只核对数据元信息。

## 1. CesiumJS 加载 Dragon 3D Tiles 样例预演清单

1. 在可联网浏览器打开 CesiumJS 官方 Sandcastle（或本地 Cesium 工程），确认网络可加载 Cesium CDN；该步骤需联网且未在本机验证。
2. 用本地静态服务器（例如 `python -m http.server 8000`，从仓库根目录启动）托管 `数据/10_三维/3d_tiles_sample/`，确保 `tileset.json` 与 `dragon_low/medium/high.b3dm` 同目录可访问。
3. 在 Cesium Viewer 中调用：
   ```js
   const tileset = await Cesium.Cesium3DTileset.fromUrl('http://localhost:8000/数据/10_三维/3d_tiles_sample/tileset.json');
   viewer.scene.primitives.add(tileset);
   viewer.zoomTo(tileset);
   ```
4. 预期：可见 Stanford Dragon 三级 LOD 模型；放大查看 high 级别细节，缩小切换 low/medium。
5. 注意：该样例是 CesiumGS 的 Dragon 演示资产（CC0 1.0），**不是校园实景或成都数据**；不能作为校园三维交付展示。
6. 若离线/无 Cesium 环境：以 `outputs/3d_data_audit.json` 的 tileset 元数据（asset 1.0、root children 1、3 个 b3dm）与 `outputs/lidar_3d_audit.png` 替代，不声称完成浏览器加载。

## 2. 校园建筑“估算层高挤出”的边界（未实跑三维构建）

- `campus_buildings.geojson` 1,097 个 Polygon，**无 height 字段**；仅 20 栋有 `building:levels`（29 层 8 栋、7 层 4 栋、5 层 2 栋、10 层 2 栋、16/40/4/6 层各 1 栋）。
- 若需三维校园：只能称“OSM 二维建筑 + 估算层高挤出”，层高默认 3 m 属假设值，不可称为实测高度或 BIM。
- 本机未运行 CesiumJS 或校园三维构建；本集不声称已生成本地三维校园场景。

## 3. 本机已实跑的 PDAL / 三维数据核对命令

- `pdal info --summary 数据/06_点云与无人机/lidar_plot.laz` → 782,682 点、EPSG:3857、Z 104.16–294.72 m（PDAL 2.10.0，本机实跑）。
- `ogrinfo -so 数据/10_三维/campus_buildings.geojson campus_buildings` → 1,097 Polygon、EPSG:4326、字段含 building/name/building:levels 等、无 height（本机核对）。
- `outputs/3d_data_audit.json` 记录 PDAL summary、lidar_dem 统计、campus 字段与层数分布、glTF 文件大小、tileset 结构，便于复核。

## 4. 降级路径

- 没有 Cesium/浏览器条件时：直接使用本集 PNG（`outputs/multi_source_scatter.png`、`outputs/multi_source_maps.png`、`outputs/quartile_thermal_bars.png`、`outputs/lidar_3d_audit.png`）、`outputs/3d_data_audit.json` 与 `outputs/season_review.md` 完成复盘与评审，不把未执行的浏览器加载写成已通过。
