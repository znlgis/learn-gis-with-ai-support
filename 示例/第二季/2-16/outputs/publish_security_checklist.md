# 2-16 发布与安全检查清单（publish_security_checklist.md）

> 状态说明：**【本机已实测】** 仅限数据核对、Shapefile 打包、MVT 导出/回读与配置静态校验；**【环境前提，未在本机实跑】** 为 GeoServer 3.0.2、GWC 与权限相关操作。本机无 Docker/GeoServer，Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21），未伪造任何 200/403 响应。

## 1. 本机已实测证据

| 项目 | 实测结果 | 产物 |
|---|---|---|
| earthquakes 图层 | 66,453 条 Point，EPSG:4326，字段含 mag/time_utc，mag 4.5–8.3、均值 4.804，深度最大 683.36 km | outputs/data_check.json |
| roads 图层 | 7,685 条 LineString，EPSG:4326，投影到 EPSG:32648 总长 1872.5 km，带 name 2,842 条 | outputs/data_check.json |
| 成都周边地震 bbox | 102.5–105.0°E / 29.5–31.5°N 内 14 条（M4.5+） | outputs/data_check.json |
| MVT 导出 | ogr2ogr -f MVT ... roads -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads → **83** 个文件（82 个 .pbf + metadata.json），1,144,285 字节 | publish/mvt_roads/、outputs/mvt_test_log.txt |
| 最大瓦片回读 | 11/1615/840.pbf（102,922 字节）→ 图层 roads、4,440 要素、字段 highway/name 等 | outputs/mvt_test_log.txt |
| 地震子集 MVT（补充） | 导出 76 个文件（bbox 内 14 条） | publish/mvt_quakes_bbox/ |
| 发布包 | roads.zip（741,957 字节，含 shp/shx/dbf/prj/cpg，UTF-8 属性） | publish/roads.zip |
| SLD 静态校验 | quakes.sld（3 条规则，引用字段 ['mag']）、roads.sld（3 条规则，引用 highway）XML 合法 | config/quakes.sld、config/roads.sld |
| Compose/脚本检查 | 端口仅绑定 127.0.0.1:8080；密码只从环境变量读取；无明文密码/个人绝对路径；REST 请求体 JSON 合法 | config/geoserver-compose.yaml、config/rest/*.json、scripts/*.ps1 |

## 2. 环境前提：GeoServer 3.0.2 预演（未在本机实跑）

| 步骤 | 目标 | 命令/配置 | 预期（未验证） |
|---|---|---|---|
| 启动 | 启动 GeoServer 3.0.2 容器 | docker compose -f 示例/第二季/2-16/config/geoserver-compose.yaml up -d（需设置 GS_ADMIN_PASSWORD 环境变量） | 容器健康，GET /rest/about/version.json 200 |
| 发布 roads | 建 workspace gis2 并上传 roads.zip | pwsh -File 示例/第二季/2-16/scripts/publish_geoserver.ps1 | workspace 201/409，上传 201；回读 layers/gis2:roads.json |
| 发布 earthquakes | 上传 earthquakes.zip（脚本按需临时生成） | 同上 | 回读 layers/gis2:earthquakes.json |
| 绑定样式 | 上传 quakes.sld/roads.sld 并绑定 | 同上 | PUT 200/201；GetMap 200 且 PNG 非空 |
| 权限 | Data Access Rules：gis2.roads.r=*、gis2.roads.w=ROLE_ADMIN 等 | pwsh -File 示例/第二季/2-16/scripts/verify_permissions.ps1（需设置 GS_PASS、GS_VIEWER_USER/PASS） | 匿名 WFS 读 200、匿名 WFS-T 写 401/403、admin 写允许 |
| GWC seed | 小范围预热 roads zoom 10–12 | config/rest/gwc_seed_roads.json | 200/202；瓦片入库 |
| MVT 服务 | WMTS/REST 取 MVT | GET /gwc/service/wmts?...&FORMAT=application/vnd.mapbox-vector-tile | 200，Content-Type 为 MVT |
| 改样式后清缓存 | truncate 再请求 | config/rest/gwc_truncate_roads.json | 新样式生效；仅清浏览器缓存无效 |

## 3. URL 清单（部署后基址 + 路径）

- 图层：gis2:roads（LineString，EPSG:4326，字段 highway/name/oneway/lanes/maxspeed/surface/bridge/tunnel）、gis2:earthquakes（Point，EPSG:4326，字段 event_id/time_utc/year/lat/lon/depth_km/mag/mag_type/place/status/net）。
- WFS：/gis2/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=gis2:roads&outputFormat=application/json&count=5
- WMS GetMap：/gis2/wms?service=WMS&version=1.1.1&request=GetMap&layers=gis2:roads&bbox=103.95,30.58,104.17,30.76&width=800&height=600&srs=EPSG:4326&format=image/png
- WMTS MVT：/gwc/service/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=gis2:roads&STYLE=&TILEMATRIXSET=EPSG:900913&TILEMATRIX=EPSG:900913:12&TILEROW=1679&TILECOL=3231&FORMAT=application/vnd.mapbox-vector-tile
- GWC seed：/gwc/rest/seed/gis2:roads.json；truncate：/gwc/rest/seed/gis2:roads.json（type=truncate）
- 完整配置见 config/layers.json。

## 4. 角色矩阵

| 角色 | 读 WMS/WFS | WFS-T 写 | REST 管理 | GWC seed/truncate |
|---|---|---|---|---|
| 匿名 anonymous | 允许（r=*） | 拒绝 401/403 | 拒绝 | 拒绝 |
| viewer | 允许 | 拒绝 403 | 拒绝 | 拒绝 |
| admin | 允许 | 允许 | 允许 | 允许 |

## 5. 缓存策略

1. 上线前仅对目标 bbox（103.95–104.17°E，30.58–30.76°N）与 zoom 10–12 做 seed，避免大范围高 zoom 撑爆磁盘。
2. 改 SLD 后先 truncate 对应图层缓存，再用不同 styles= 参数或 WMTS GetTile 验证；只清浏览器缓存不够。
3. 种子请求 bounds 与图层 native CRS 一致（EPSG:4326），瓦片矩阵集用 EPSG:900913。

## 6. 上线前 20 条预检清单（环境前提项需在预演环境验证）

1. docker --version / docker compose version 可用；docker run --rm hello-world 成功。
2. Java 17/21 可用（本机 Java 25 不兼容 GeoServer 3.0.2 bin 包）。
3. GET /rest/about/version.json 返回 GeoServer 3.0.2，且凭据来自环境变量。
4. 默认密码 admin/geoserver 未保留在生产；密码为强随机值且不入库。
5. 8080 仅绑定 127.0.0.1 或经反向代理与鉴权，不对公网裸奔。
6. workspace gis2 创建成功（201）或已存在（409 可接受）。
7. roads.zip 上传 201，回读 layers/gis2:roads.json 中 name/CRS 正确。
8. earthquakes.zip 上传 201，回读 layers/gis2:earthquakes.json 正确。
9. 图层名为 roads / earthquakes，字段名 mag（不是 magnitude）、highway 正确。
10. SLD 上传 200/201，GetMap 200 且 PNG 非空、样式与图例一致。
11. WFS GetFeature count=5 返回 5 条 FeatureCollection。
12. 匿名 WFS 读 200；匿名 WFS-T 写 401/403。
13. viewer 写 403；admin 写按配置成功。
14. Data Access Rules 覆盖两图层的读/写角色。
15. GWC seed 小范围请求返回 200/202，磁盘增长可控。
16. WMTS MVT 请求返回 200 且 Content-Type 为 application/vnd.mapbox-vector-tile。
17. 缓存命中响应头合理；改样式后 truncate 生效。
18. 日志无密码、无个人绝对路径；错误日志可定位。
19. 服务重启后数据卷 ./gsdata 仍保留 workspace/样式配置。
20. 数据署名（OSM/ODbL、USGS 公有领域）与许可在发布页/文档中可见。

## 7. 常见错误

- 要求字段 magnitude（实际是 mag）；把文件名当图层名（应为 earthquakes）。
- 在 EPSG:4326 上直接量算道路长度（须投影到 EPSG:32648）；把 2024 年 141 条当完整年份。
- MVT 输出到已有非空目录导致混入旧瓦片；忘记 -lco NAME=roads。
- 把 MVT 当图片双击打开；把本机 MVT 导出说成“GeoServer MVT 已发布”。
- 上传 SLD 用 text/plain 导致解析失败；绑定样式漏 workspace；SLD 命名空间/标签写错。
- 只清浏览器缓存不清 GWC；seed 大范围高 zoom 撑爆磁盘。
