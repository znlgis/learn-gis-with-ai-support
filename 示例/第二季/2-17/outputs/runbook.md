# 2-17 WebGIS 上线与运维 Runbook（本机实测 + 环境前提预演）

> 对应视频文案：[2-17 部署 WebGIS 与运维](../../../../视频文案/第二季/2-17_部署WebGIS与运维.md)
> 运行入口：python 示例/第二季/2-17/run.py ｜ 本机实测约 3.7 秒
> 状态：静态站、HTTP 响应、备份—删除—恢复、Edge 截图、配置静态审查为**本机实测**；Docker Compose、Nginx 容器、HTTPS/证书为**环境前提，未在本机实跑**。

## 1. 本机实测结果

| 项目 | 结果 |
|---|---|
| 站点数据 | parks.geojson 195,326 字节（352）、hospitals.geojson 63,021 字节（129）、roads_major.geojson 901,132 字节（2,081）；副本与源文件 SHA-256 一致 |
| python -m http.server | HEAD /data/parks.geojson -> 200，Content-Length=195326，Content-Type=application/octet-stream；GET 字节哈希与源文件一致 |
| local_server.py（nginx 等价） | /healthz -> 200 ok；/data/parks.geojson -> 200、195,326 字节、Cache-Control=public, max-age=300；缺失数据 -> 404；首页 / -> 200 |
| Edge 无头截图 | outputs/site_screenshot.png（200,036 字节，1440×900）；确认离线页面渲染出道路/公园/医院与图例、页脚署名 |
| 备份—删除—恢复 | 备份 ops/backup/site-20261231-040155.zip（217,120 字节，SHA-256 e9b1e733eea1d7f538255cfeb15b0a9de3adfc7cae3bc3b9cdfd2e780684d6ff）；删除演练副本 data/parks.geojson 后解压恢复，恢复文件 SHA-256 与源文件一致=True；恢复站点 HTTP 200、195,326 字节、哈希一致=True |
| 配置审查 | compose 仅绑定 127.0.0.1:8080:80、无 0.0.0.0、命中 /healthz、site 只读挂载；nginx 有精确 /healthz、/data/ 404 不回退、max-age=300；Caddyfile 与 HTTPS 清单就绪 |

## 2. 本机运行（无 Docker）

    # 方式 A：课程原始方式（静态文件服务，仅本机）
    python -m http.server 8080 --bind 127.0.0.1 --directory 示例/第二季/2-17/site
    # 方式 B：nginx 语义等价实现（/healthz、/data/ 缓存头、缺失 404）
    python 示例/第二季/2-17/ops/local_server.py --port 8080 --site 示例/第二季/2-17/site
    # 自检
    powershell -ExecutionPolicy Bypass -File 示例/第二季/2-17/ops/deploy_check.ps1
    # 一键复现全部实测与报告
    python 示例/第二季/2-17/run.py

注意：务必带 --bind 127.0.0.1，且不要把 http.server 直接暴露公网；不要用 file:// 直接打开 index.html（fetch 会被 CORS 拦截）。

## 3. 备份与恢复（本机实测）

1. 将演练副本 ops/drill/site 压缩为 ops/backup/site-时间戳.zip，并把 SHA-256 写入同名 .sha256。
2. 删除副本 data/parks.geojson，模拟误删。
3. 从 zip 解压到 ops/restore，比对 parks.geojson 与课程源文件 SHA-256（一致），并以恢复目录启动 HTTP 服务验证 200/195,326/哈希一致。
4. 正式站点 site/ 未受影响；演练结束清理 ops/drill 与 ops/restore，仅保留 zip 与 .sha256。
5. PowerShell 版本：ops/backup.ps1（流程一致，需在 Windows PowerShell 5.1+ 运行；Python 版本已在本机实跑）。

## 4. 预演环境：Docker Compose + Nginx（未在本机执行）

    # 需安装 Docker Desktop / Docker Compose v2（本机无 Docker，未执行）
    docker compose -f 示例/第二季/2-17/ops/compose.yaml config -q
    docker compose -f 示例/第二季/2-17/ops/compose.yaml up -d
    docker compose -f 示例/第二季/2-17/ops/compose.yaml ps
    curl.exe -sI http://127.0.0.1:8080/
    curl.exe -s http://127.0.0.1:8080/healthz
    curl.exe -sI http://127.0.0.1:8080/data/parks.geojson
    curl.exe -sI http://127.0.0.1:8080/data/not-exist.geojson
    docker compose -f 示例/第二季/2-17/ops/compose.yaml logs --tail 100 web

预期（未验证）：web 为 healthy；/ 返回 200；/healthz 返回 ok；/data/parks.geojson 200 且 Content-Length 195326；缺失数据 404 而非 200 HTML；published 端口仅 127.0.0.1:8080。
注意：compose 内卷路径为 ./site 与 ./nginx.conf，而配置位于 ops/ 目录；在预演环境启动前需按实际启动目录调整（例如从 ops/ 目录启动或改为 ../site、./nginx.conf）。本机未执行，故未验证挂载路径解析。

## 5. HTTPS 与告警（环境前提，未执行）

- 证书签发与 80→443 跳转需公网域名、DNS 与 80/443 安全组：见 ops/Caddyfile 与 ops/https_checklist.md。
- 四项验证：80 跳转 443、证书域名匹配未过期、HTTPS 200、到期前 14 天告警到人。
- 不把私钥、账户密钥、DNS Token 写入仓库或对话。

## 6. 监控与告警建议

- 健康检查：GET /healthz（200 ok，超时 2s，30s 间隔）；容器 healthcheck 已配置，另可在外部探针重复检查。
- 数据探针：HEAD /data/parks.geojson，期望 200 且 Content-Length=195326；每隔 5 分钟检查，偏差即告警。
- 证书到期：到期前 30/14/7 天分级告警；续期失败立即告警。
- 日志：Nginx/Caddy 访问日志按日轮转，保留 14–30 天；不在日志中记录敏感信息。
- 回滚：保留最近 N 份带 SHA-256 的备份 zip；发布前备份、发布后校验哈希；出现异常先恢复再排查。

## 7. 端口与暴露审查

- compose 仅发布 127.0.0.1:8080:80；未出现 0.0.0.0 或裸 8080:80；无数据库端口暴露。
- 公网部署应经反向代理（Caddy/Nginx）仅开 80/443，后端 8080 仍只绑回环。
- 本地 http.server 必须带 --bind 127.0.0.1；本机 local_server.py 拒绝非回环绑定。
