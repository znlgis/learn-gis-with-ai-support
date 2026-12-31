# AI 审计（2-20 MapLibre 与矢量瓦片样式）

任务：把成都公园切成 MVT、POI 打成 MBTiles，并做 MapLibre 最小页面（三档面积样式）。

## AI 参与环节
- 页面骨架、样式表达式与验收口径草案；MVT/MBTiles 命令参数。

## AI 典型错误（对照文案，未直接采用）
- 声称“10 万个点一次性 GeoJSON addSource 浏览器没问题”，并附需要 token 的商业样式；
- 把 `source-layer` 写成 `parks-fill` 或忘记设置，地图空白却以为瓦片坏了；
- 把瓦片总量当成首屏体积；用 `file://` 直接打开页面导致 fetch/瓦片失败。

## 我做的验证（真实运行）
- `ogr2ogr -f MVT`：实测 92 个 .pbf、124,945 B，z10–14 分布 3/4/6/19/60；metadata name 与
  vector_layers[0].id 均为 parks。
- `ogr2ogr -f MBTiles`：SQLite `select count(*), sum(length(tile_data)), min(zoom_level), max(zoom_level) from tiles`
  → (99, 986,062, 10, 14)。
- 页面：本地 `python -m http.server` 下全部静态资源与 pbf 返回 200；Edge headless（SwiftShader WebGL）+
  CDP 截图验证 GeoJSON 模式渲染并写出 `outputs/map_geojson.png`。
- 发现并修正：相对路径/模板 URL 在 MapLibre 5.9 的构造 Request 中会报 “Failed to parse URL”，改用
  `new URL(..., location.href).href`；headless 下数据源加载约需 10 秒，原先 5 秒截图得到空白，改为等待
  `window.__ready`（idle + loaded）后再截。
- 未通过项如实记录：MVT 模式在 headless 下未稳定渲染（pbf 可取但公园未绘出），页面默认 GeoJSON，
  MVT 切换按钮保留供真实浏览器手动验证；没有把它写成已通过。

## 与文案的差异
- 文案环境说明把浏览器渲染整体列为预演；本机用 Edge headless 额外完成了 GeoJSON 模式实截，
  但 Network 面板逐请求与 source-layer 错误实验仍为手动步骤。数字 92/124,945 B 与 99/986,062 B 与文案一致。

## 下次如何避免
- 切瓦片后先核对 metadata 的图层名、瓦片 URL 模板与实际文件；浏览器验收必须看 Network 与截图，
  空地图先查 source-layer、URL 与加载等待，再查数据；不要把“命令跑完”当成“页面可用”。
