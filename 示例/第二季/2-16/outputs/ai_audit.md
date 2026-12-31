# 2-16 AI_AUDIT

## 已核对（本机实跑）
- 数据事实：earthquakes 66,453 条、roads 7,685 条、字段 mag/highway/name、CRS EPSG:4326、道路投影长 1872.5 km；年份分布与 2024 年 141 条不完整均核对。
- MVT：ogr2ogr 导出 83 个文件（含 metadata.json），minzoom=10/maxzoom=14；最大瓦片回读为 roads 图层 4,440 要素，字段含 highway/name。
- 配置：quakes.sld 引用 mag（不是 magnitude）；roads.sld 引用 highway；compose 仅绑定 127.0.0.1:8080、不写死默认密码；扫描脚本/配置未见明文密码或个人绝对路径。

## 未验证（环境前提，未实跑）
- GeoServer 3.0.2 启动、REST 建 workspace/上传 Shapefile zip、样式上传与绑定、WFS/WMS 200、匿名 WFS-T 401/403、viewer 403、GWC seed/truncate、WMTS MVT 200 与 Content-Type、GeoWebCache 缓存行为。
- 本机无 Docker/GeoServer，Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21）；未尝试启动服务或伪造响应。脚本 publish_geoserver.ps1 / verify_permissions.ps1 未在真实 GeoServer 上执行，只做了括号配对与配置静态校验。

## 典型 AI 错误与纠正
1. 把字段写成 magnitude（实际 mag）→ SLD 与文档统一 mag，并由 XML 静态校验。
2. 把 MVT 导出说成“GeoServer MVT 已发布”→ 报告明确区分本机导出与预演服务。
3. 路径含绝对路径/密码 → 全部改相对路径，密码只读环境变量；compose 用环境变量占位。
4. 在 EPSG:4326 上量长度得近 0 km → 投影到 EPSG:32648 后得 1,872.5 km。
5. 把 2024 年当完整年份 → 图中高亮“2024 仅 141 条，不代表完整年”。
