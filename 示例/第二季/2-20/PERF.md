# 2-20 性能记录（PERF.md）

本机实测环境：Python 3.12.16 / GDAL 3.13.4 / Microsoft Edge headless（SwiftShader）/ Node 26.15.1。
全部数字来自 `python 示例/第二季/2-20/run.py` 的实际运行；换 GDAL 版本或参数，瓦片数与字节数可能变化。

## 1. 输入与生成结果

| 数据 | 原始 GeoJSON | 瓦片方案 | 瓦片数量 | 瓦片二进制总量 | 备注 |
|---|---|---|---|---|---|
| parks（352 面） | 195,326 B | MVT 目录 z10–14，EXTENT=4096，nln=parks | 92 个 .pbf | 124,945 B | z10:3 / z11:4 / z12:6 / z13:19 / z14:60；另有 metadata.json 11,732 B |
| pois（6,942 点） | 1,749,990 B | MBTiles z10–14，nln=pois | 99 个瓦片 | 986,062 B | MBTiles 文件本体 1,060,864 B；MapLibre 不直接读 SQLite |
| roads_major（2,081 线） | 901,132 B | 未切瓦片 | — | — | 小数据可直接 GeoJSON |
| hospitals（129 面） | 63,021 B | 未切瓦片 | — | — | 首屏按需加载/切换 |

## 2. 首屏口径（不要混淆瓦片总量）

- MVT 瓦片总量 124,945 B ≠ 首屏体积：首屏只请求当前视野覆盖的 z 级瓦片。初始 zoom=12.2 时，成都视野通常命中 z12 的 4–6 个 pbf（单个约 0.3–5.8 KB，见 `site/tiles/parks.mvt/12/`）。
- 若全量首屏加载：parks 195 KB + pois 1,750 KB + hospitals 63 KB + roads_major 901 KB ≈ 2.9 MB JSON 解析；本页默认只加载 parks（GeoJSON）+ hospitals 按需切换，pois 不进入首屏。
- 66,453 个地震点（GPKG 14,086,144 B）不一次性拉到前端；按 2-19 的 `/earthquakes` 默认 bbox 仅 14 条，配合 1° 网格索引或按视野 API + 聚合/抽稀。

## 3. 验收口径

1. Network 面板：加载 `index.html` 后应看到 `data/parks.geojson`（GeoJSON 模式）或 `tiles/parks.mvt/{z}/{x}/{y}.pbf`（MVT 模式）请求，全部 200；本机已实测所有静态资源与 pbf 通过 HTTP 200。
2. 样式：公园按 `area_m2` 三档着色（<10,000 / 10,000–1,000,000 / ≥1,000,000 m²），`source-layer` 必须为 `parks`（与 `metadata.json` 的 vector_layers[0].id 一致）。
3. 渲染：Edge headless + CDP 实测 GeoJSON 模式渲染成功并截图（`outputs/map_geojson.png`）；MVT 模式在 headless 下未稳定完成（页面可打开、静态资源 200、`source-layer` 已核对），需真实浏览器手动确认，不写成已通过。
4. 无密钥、无绝对路径：页面只用本地 `vendor/`、本地数据与本地瓦片，无 token、无 http 外链资源。
