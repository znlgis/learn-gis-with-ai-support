# 2-17 部署 WebGIS 与运维 — 实测报告

> 对应视频文案：[2-17 部署 WebGIS 与运维](../../../../视频文案/第二季/2-17_部署WebGIS与运维.md)
> 运行入口：python 示例/第二季/2-17/run.py ｜ 本机实测用时约 3.7 秒
> **状态声明**：静态站、HTTP 探测、备份—删除—恢复、Edge 截图与配置静态审查为**本机实测**；Docker Compose、Nginx、Let's Encrypt/Caddy HTTPS 为**环境前提，未在本机实跑**（本机无 Docker、Nginx 与公网域名）。

## 1. 站点与数据

- site/index.html + style.css + app.js：纯离线 Canvas 渲染，无 CDN、无外部字体/JS；侧栏图层开关、点击弹窗（公园/医院属性）、滚轮缩放/拖拽、重置视图。
- 数据副本：parks.geojson 195,326 字节（352 个公园面）、hospitals.geojson 63,021 字节（129 家医院面）、roads_major.geojson 901,132 字节（2,081 条主要道路）；三份副本与 数据/02_城市OSM/ 源文件 SHA-256 逐一一致。
- 页面与页脚保留 © OpenStreetMap contributors，ODbL 1.0，数据取于 2026-12-27，并链接许可说明。

## 2. 本机 HTTP 实测

- python -m http.server（--bind 127.0.0.1）：HEAD /data/parks.geojson -> 200，Content-Length 195326，Content-Type application/octet-stream；GET 返回字节 SHA-256 与源文件一致（文案实测 Content-Length 195,326）。
- local_server.py（nginx.conf 的本地等价实现）：/healthz -> 200 ok；/data/parks.geojson -> 200、195,326 字节、Cache-Control: public, max-age=300、Content-Type application/geo+json；/data/not-exist.geojson -> 404（不回退 index.html）；/ -> 200。
- 所有服务仅监听 127.0.0.1 临时端口，测试后终止进程；未暴露公网。

## 3. 截图验证

- 用 Edge headless（--headless=new --disable-gpu --no-sandbox，1440×900，虚拟时间 7 秒）截图 outputs/site_screenshot.png（200,036 字节）。
- 截图显示：页头统计“道路 2081 · 公园 352 · 医院 129 · 离线本地数据”，左侧三个图层开关与说明，Canvas 地图上橙色主要道路、绿色公园、红色医院，图例与页脚 OSM 署名完整；页面未依赖任何外网资源。

## 4. 备份—删除—恢复演练

- 演练对象：ops/drill/site（site 的副本）；正式 site/ 未被删除。
- 备份：ops/backup/site-20261231-040155.zip（217,120 字节），SHA-256 e9b1e733eea1d7f538255cfeb15b0a9de3adfc7cae3bc3b9cdfd2e780684d6ff，写入 site-20261231-040155.sha256。
- 删除副本 data/parks.geojson 后，从 zip 解压到 ops/restore；恢复文件 SHA-256 与源文件一致（True）。
- 以恢复目录启动 HTTP 服务：HEAD /data/parks.geojson -> 200，Content-Length 195326，GET 字节哈希一致（True）。
- 演练结束清理 drill 与 restore 目录，保留备份 zip 与 .sha256 作为证据。

## 5. 配置审查（Docker/Nginx/HTTPS 未实跑）

- ops/compose.yaml：nginx:1.27-alpine，ports 仅 127.0.0.1:8080:80，卷挂载 site 只读与 nginx.conf，healthcheck 命中 /healthz，restart unless-stopped。
- ops/nginx.conf：精确 location = /healthz 返回 ok；/data/ 设置 Cache-Control max-age=300，try_files $uri =404（缺失 404 不回退）；静态资源短缓存；SPA 首页兜底；拒绝隐藏文件。
- ops/Caddyfile 与 ops/https_checklist.md：HTTPS 自动证书与四项验证清单（80→443、证书域名/有效期、HTTPS 200、14 天前告警）。
- 本机无 Docker/Nginx，未执行 docker compose config/up 或 nginx -t；预演环境路径与命令见 outputs/runbook.md。

## 6. 边界与许可

- 数据：© OpenStreetMap contributors，ODbL 1.0，数据取于 2026-12-27；仅用于教学演示，不用于导航/规划；公开截图/录屏须保留 OSM 署名与许可说明。
- 站点展示使用等距圆柱近似投影（纬度余弦校正），仅供浏览，不作测量；公园/医院为面要素，地图点击/标注以质心近似。
- 未在真实公网、真实域名或云服务器上部署；未执行 HTTPS/证书签发；未使用真实密码/密钥；不把“未执行”写成“已验证”。
