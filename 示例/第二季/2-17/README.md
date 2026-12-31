# 2-17｜部署 WebGIS 与运维：Docker Compose、Nginx、HTTPS、监控

- 对应视频文案：[2-17 部署 WebGIS 与运维](../../../视频文案/第二季/2-17_部署WebGIS与运维.md)
- 演示入口：`python 示例/第二季/2-17/run.py`（从仓库根执行；支持任意 cwd）
- 本机实测状态：**本机部分实跑通过**（Python 3.12.16 + Edge headless，约 3.6 秒，退出码 0）：静态站构建、HTTP 探测、备份—删除—恢复、Edge 截图、配置静态审查
- 外部预演项（**环境前提，未在本机实跑**）：Docker Compose 运行（本机无 Docker）、Nginx 1.27 服务（本机未安装）、HTTPS 证书与 Caddy/Let's Encrypt（需公网域名与云服务器）

## 这一集演示什么

用一份纯离线的“成都公园与医院”静态站点，把 WebGIS 上线与运维的关键动作跑一遍：本机静态服务响应头与 Content-Length 实测（195,326 字节）、发布副本与源文件哈希核对、带时间戳 zip + SHA-256 的备份与删除后恢复演练、Edge 无头截图验证，以及 Nginx 语义等价本地服务（/healthz、/data/ 缺失 404、缓存头）。同时提供 Docker Compose、Nginx、Caddy HTTPS 配置与上线检查清单；Docker/Nginx/HTTPS 属环境前提，**未在本机实跑**。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物/验证 |
|---|---|---|
| 步骤 1：准备最小静态站并启动本机服务（本机实测） | site/index.html + style.css + app.js 纯离线 Canvas 站点（无 CDN）；复制 parks/hospitals/roads_major 三个 GeoJSON；分别用 `python -m http.server --bind 127.0.0.1` 与 nginx 等价 `ops/local_server.py` 启动 | parks.geojson 195,326 字节；HEAD 200、Content-Length 195,326；/healthz 200 ok；首页 200；`outputs/http_probe.json`、`outputs/local_server_log.txt`、`outputs/site_screenshot.png` |
| 步骤 2：校验内容与哈希，做备份—删除—恢复演练（本机实测） | 三份站点数据副本与源文件 SHA-256 一致；备份 zip 写入 SHA-256；在 ops/drill 副本删除 data/parks.geojson 后解压到 ops/restore；恢复站点重新起 HTTP 服务验证；正式 site/ 未删 | 备份 `ops/backup/site-20261231-040155.zip`（217,120 字节，SHA-256 e9b1e733…）；恢复哈希与源文件一致=True；恢复站点 200/195,326；`outputs/backup_restore_drill.json`、`ops/backup/site-20261231-040155.sha256` |
| 步骤 3：Compose 与 Nginx 配置审查（预演/环境前提） | compose 仅绑定 127.0.0.1:8080:80、nginx:1.27-alpine、site 只读、healthcheck 命中 /healthz；nginx 精确 /healthz、/data/ 缺失 404 不回退、max-age=300 | `outputs/config_review.json` 静态检查 10 项全过；`ops/compose.yaml`、`ops/nginx.conf`；未执行 docker compose / nginx -t |
| 步骤 4：HTTPS 与告警审查（预演/环境前提） | 提供 Caddyfile 草稿与四项 HTTPS/告警检查清单、监控与回滚建议 | `ops/Caddyfile`、`ops/https_checklist.md`、`outputs/runbook.md`；未签发证书、未验证 80→443 |
| 步骤 5（环境前提）：无 Docker/云服务器的替代路径 | 本机仅 127.0.0.1 回环服务完成步骤 1、2 实测；compose/nginx 做静态审查；`ops/local_server.py` 对齐 nginx 语义；`ops/deploy_check.ps1` 提供本机自检 | `outputs/runbook.md`、`outputs/report.md`、`outputs/summary.json`、`outputs/ai_audit.md` |

## 运行方式

```powershell
python 示例/第二季/2-17/run.py
```

- 依赖：Python 3.12、Chromium 系浏览器（可选，仅用于无头截图；自动查找 Edge/Chrome，也可用 `EXAMPLE_BROWSER` 指定；不在集目录保留缓存，使用系统临时目录并在 finally 清理）；不联网；约 4 秒。
- 手动起本机站点：`python 示例/第二季/2-17/ops/local_server.py --port 8080 --site 示例/第二季/2-17/site`（仅 127.0.0.1；也可用 `python -m http.server 8080 --bind 127.0.0.1 --directory 示例/第二季/2-17/site`）。
- 本机自检：`powershell -ExecutionPolicy Bypass -File 示例/第二季/2-17/ops/deploy_check.ps1`；备份脚本：`ops/backup.ps1`（Python 等价流程已由 run.py 实跑）。
- 切勿用 `file://` 直接打开 index.html（fetch 会被 CORS 拦截）；不要把 http.server 暴露公网。

## 实测结果

- **站点数据**：parks.geojson 195,326 字节（352 个公园）、hospitals.geojson 63,021 字节（129 家医院）、roads_major.geojson 901,132 字节（2,081 条主要道路）；三份副本与 `数据/02_城市OSM/` 源文件 SHA-256 一致。
- **python -m http.server**：HEAD /data/parks.geojson -> 200，Content-Length 195,326，Content-Type 为实际响应头记录值；GET 字节 SHA-256 与源文件一致。
- **local_server.py（nginx 等价）**：/healthz -> 200 ok；/data/parks.geojson -> 200、195,326 字节、Cache-Control `public, max-age=300`、Content-Type `application/geo+json`；/data/not-exist.geojson -> 404（不回退 index.html）；/ -> 200。
- **Edge 无头截图**：`site_screenshot.png` 1440×900（约 195 KB），显示页头统计“道路 2081 · 公园 352 · 医院 129”、图层开关、Canvas 地图（橙色主干道、绿色公园、红色医院）、图例与页脚 OSM 署名；离线无外部 CDN。
- **备份—删除—恢复**：备份 zip 217,120 字节，SHA-256 `e9b1e733eea1d7f538255cfeb15b0a9de3adfc7cae3bc3b9cdfd2e780684d6ff`；删除演练副本 data/parks.geojson 后从 zip 恢复，恢复文件与源文件 SHA-256 一致；恢复站点 HTTP 200、195,326 字节、字节哈希一致。
- **配置静态检查**：10 项全过（镜像 nginx:1.27-alpine、仅 127.0.0.1:8080:80、无 0.0.0.0、healthcheck /healthz、site 只读、nginx /healthz 精确匹配、/data/ 缓存头、缺失 404 不回退、隐藏文件拒绝、Caddy 草稿与 HTTPS 清单存在）；配置/脚本/站点未发现个人绝对路径或私钥。
- **未验证**：Docker Compose 未执行（本机无 Docker）；Nginx 1.27 未安装、未执行 nginx -t；HTTPS/证书/域名未执行；compose 中卷路径 `./site` 与配置在 ops/ 下的启动目录关系需在预演环境核对（runbook 已注明）。

## 产物清单

- `outputs/summary.json`：本机实测结果、外网未验证项、检查项与耗时。
- `outputs/http_probe.json`：两种本机 HTTP 服务的状态码、响应头、Content-Length 与字节哈希。
- `outputs/backup_restore_drill.json`：备份 zip、SHA-256、删除/恢复哈希与恢复站点 HTTP 验证。
- `outputs/config_review.json`：compose/nginx/Caddy 静态审查与未执行说明。
- `outputs/local_server_log.txt`：本机服务探测摘要日志。
- `outputs/runbook.md`：上线与运维 Runbook（本机运行、备份恢复、预演 compose/nginx、HTTPS、监控告警、端口审查）。
- `outputs/report.md`：完整实测报告（与预演项明确区分）。
- `outputs/ai_audit.md`：AI 审计与典型错误纠正。
- `outputs/site_screenshot.png`：Edge headless 1440×900 站点截图。
- 站点：`site/index.html`、`site/app.js`、`site/style.css`、`site/data/parks.geojson`、`site/data/hospitals.geojson`、`site/data/roads_major.geojson`。
- 运维配置与脚本：`ops/compose.yaml`、`ops/nginx.conf`、`ops/Caddyfile`、`ops/https_checklist.md`、`ops/local_server.py`、`ops/backup.ps1`、`ops/deploy_check.ps1`。
- 备份证据：`ops/backup/site-20261231-040155.zip`、`ops/backup/site-20261231-040155.sha256`（每次重跑按时间戳新生成并清理旧备份；该文件不列入 meta.outputs；run.py 重跑时会按新时间戳同步更新本 README 与 outputs/backup_restore_drill.json）。

## 数据、许可与边界

- 使用数据：`数据/02_城市OSM/parks.geojson`、`hospitals.geojson`、`roads_major.geojson`（复制到 site/data 作为站点静态资源）。
- 许可与署名：© OpenStreetMap contributors，ODbL 1.0，数据取于 2026-12-27（见 `数据/许可/OSM_ODbL_notice.txt`）；页面与页脚保留署名，公开截图/录屏不得去除。
- 边界：站点仅用于教学演示，不作导航、规划或测量依据；地图使用等距圆柱近似投影（纬度余弦校正），公园/医院面以质心或简化边界展示；站点未做真实公网部署；未包含任何真实密码、密钥、证书私钥或个人路径；大文件（pois.geojson、地震 GPKG 等）未放入站点。

## 外部环境与预演说明

- **Docker Compose 运行（本机无 Docker，未在本机实跑）**：`ops/compose.yaml` 仅做静态审查；预演命令见 `outputs/runbook.md` 第 4 节。
- **Nginx 1.27 服务（本机未安装，未在本机实跑）**：`ops/nginx.conf` 仅做静态检查；本机用 `ops/local_server.py` 实现等价语义并在 127.0.0.1 上实测（/healthz、/data/ 404、缓存头）。
- **HTTPS 证书与 Caddy/Let's Encrypt（需公网域名与云服务器，未在本机实跑）**：`ops/Caddyfile` 与 `ops/https_checklist.md` 提供配置草稿与四项验证步骤；未签发/验证任何真实证书。
- 降级路径：无 Docker/公网环境时，用本机回环服务 + 备份恢复演练 + Edge 截图 + 配置静态审查完成核心实操，不把未执行项写成已验证。

## 作业与自检

- 作业《WebGIS 上线与运维包》要求的 site（页面 + 三个 GeoJSON + 许可声明）、带时间戳压缩与 SHA-256 的备份脚本、一次删除后恢复演练记录、compose.yaml、nginx.conf、健康检查与端口审查记录、AI_AUDIT 均已提供；PowerShell 版 backup.ps1 与 Python 等价实跑结果分别见 `ops/backup.ps1` 与 `outputs/backup_restore_drill.json`。
- 自检命令：`python 示例/第二季/2-17/run.py`，末尾应打印 `OK: parks=195326 bytes, HTTP 200/195326, backup SHA256 ..., restore hash_match=True`；脚本断言 200/195,326、缺失 404、/healthz 200、哈希一致与配置检查；发现 Chromium 系浏览器时额外断言截图非空（未找到浏览器则跳过截图并在 summary 中标注）。
- 结构校验：`python 示例/verify_examples.py --ep 2-17`。
