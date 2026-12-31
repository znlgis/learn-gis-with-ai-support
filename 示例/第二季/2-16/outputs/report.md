# 2-16 GeoServer 进阶与矢量瓦片 — 本机实测与预演报告

> 对应视频文案：[2-16 GeoServer 进阶与矢量瓦片](../../../../视频文案/第二季/2-16_GeoServer进阶与矢量瓦片权限SLD缓存MVT.md)
> 运行入口：python 示例/第二季/2-16/run.py ｜ 实测用时约 8.3 秒
> **状态声明**：数据核对、Shapefile 打包、MVT 导出与回读、SLD/Compose/脚本静态校验为**本机实测**；GeoServer 3.0.2 启动、REST 发布、WFS/WMS、权限、GWC 与 MVT 服务为**环境前提，未在本机实跑**（本机无 Docker/GeoServer，Java 为 OpenJDK 25）。

## 1. 数据核对（本机实测）

- earthquakes：**66,453** 条 Point，EPSG:4326；年份 2015:7,121、2016:7,423、2017:6,356、2018:7,484、2019:7,188、2020:6,493、2021:8,936、2022:7,765、2023:7,546、2024:141；震级 4.5–8.3、均值 4.804；最大深度 683.36 km、中位 14.29 km；reviewed 66,452、automatic 1；2024 年仅到抓取时点，不代表完整年。
- roads：**7,685** 条 LineString，EPSG:4326；投影到 EPSG:32648 总长 **1872.5 km**；带 name 2,842 条；highway 前五类 service 1,686、footway 1,348、residential 1,336、primary 605、unclassified 595。
- 成都周边 bbox（102.5–105.0°E，29.5–31.5°N）地震 **14** 条。

## 2. 本机 MVT 导出实测

- 命令：ogr2ogr -f MVT publish/mvt_roads 数据/02_城市OSM/chengdu_osm.gpkg roads -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads
- 输出：**83** 个文件（82 个 .pbf + metadata.json），共 1,144,285 字节；metadata 显示 vector_layers id=roads（目录名 mvt_roads）、minzoom=10、maxzoom=14、format=pbf、bounds=103.9757264,30.6069814,104.1399801,30.7550517。
- 最大瓦片 11/1615/840.pbf（102,922 字节）用 GDAL MVT 驱动回读成功：图层 roads、4,440 个要素、字段 highway/name 等。
- 补充：地震 bbox 子集导出 76 个文件（14 条）；未纳入文案要求的 83 个 roads 文件计数。
- 结论：本机可以证明“MVT 瓦片能生成并被解析”，**不能**据此声称“GeoServer 已发布 MVT 服务”。

## 3. GeoServer 预演配置与静态校验（未实跑）

- 编排：config/geoserver-compose.yaml（docker.osgeo.org/geoserver:3.0.2，127.0.0.1:8080，SKIP_DEMO_DATA=true，密码来自 GS_ADMIN_PASSWORD 环境变量，数据卷 ./gsdata）。
- 样式：config/quakes.sld（3 条规则，mag 分档）、config/roads.sld（3 条规则，highway 分档）；XML 解析通过。
- REST 请求体：workspace、style_quakes/style_roads、bind_quakes/bind_roads、gwc_seed_roads、gwc_truncate_roads 等 JSON 全部可解析。
- 脚本：scripts/publish_geoserver.ps1（发布全流程）、scripts/verify_permissions.ps1（匿名读 200/匿名写 401/403 等验证）；凭据只从环境变量读取；配置/脚本扫描未发现明文密码或个人路径。
- 角色矩阵与 20 条上线预检清单见 outputs/publish_security_checklist.md；outputs/geoserver_dryrun_validation.json 记录 executed_against_live_geoserver: false 与原因。
- 预演环境建议：在具备 Docker（或 Java 17/21）的机器上设置 GS_ADMIN_PASSWORD 后启动 compose，再依次运行两份脚本；不要在公网裸奔 8080，不要把密码写入仓库。

## 4. 边界与许可

- 所有 GeoServer/GWC/权限状态码均为“预期（未验证）”，除非在预演环境实际执行并保留响应证据。
- 数据署名：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT）。GeoServer 为开源软件（GPLv2），使用其发行镜像需遵守相应许可。
- 不含密码、密钥、个人路径；未向公网暴露端口；未下载大文件或安装重型依赖。

## 5. 自检

- 本机断言：earthquakes=66453、roads=7685、mvt_files=83、mvt zoom 10–14、道路长 1,872.5 km、bbox 地震 14、SLD XML 合法、无明文密码。
- 命令：python 示例/第二季/2-16/run.py；日志见 outputs/mvt_test_log.txt。
