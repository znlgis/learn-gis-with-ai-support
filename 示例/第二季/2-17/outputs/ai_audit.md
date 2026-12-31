# 2-17 AI_AUDIT

## 本机实测（可复核）
- 数据副本哈希：parks/hospitals/roads_major 三份 GeoJSON 与课程源文件 SHA-256 一致；parks.geojson=195,326 字节。
- 服务：python -m http.server 与 local_server.py 仅绑定 127.0.0.1；HEAD /data/parks.geojson 返回 200、Content-Length 195,326；缺失数据 404；/healthz 返回 200 ok。
- 备份恢复：ops/backup/site-20261231-040155.zip 的 SHA-256 记录在 .sha256；删除演练副本后用 zip 恢复，parks.geojson 哈希与源文件一致，恢复站点 HTTP 200/195,326。
- 截图：Edge headless 1440×900 实测 outputs/site_screenshot.png；无外部 CDN，断开网络仍可渲染。
- 配置静态审查：compose 仅 127.0.0.1:8080:80；nginx /data/ 缺失 404 不回退；无 0.0.0.0、无明文密码/私钥/个人绝对路径。

## 未验证（环境前提）
- Docker Compose（本机无 Docker）：未执行 docker compose config/up/ps/logs。
- Nginx 1.27（本机未安装）：未执行 nginx -t 或真实反向代理/缓存头/404 行为验证。
- HTTPS/Let's Encrypt/Caddy、公网 DNS、证书续期与 14 天前告警：需公网域名与云服务器，未执行。
- compose 挂载路径需按启动目录核对（文中有提示）；本机未实测容器内挂载。

## 典型 AI 错误与纠正（至少一条被纠正）
1. **把 compose 端口写成 8080:80**：会绑定所有网卡，暴露到局域网/公网；已改为 127.0.0.1:8080:80 并加入静态检查。
2. **用 file:// 直接打开 index.html**：浏览器 fetch 本地 GeoJSON 会被 CORS 拦截；文档明确要求通过本地 HTTP 服务访问。
3. **把 /data/ 缺失也回退 index.html**：会返回 200 HTML 误导调用方；nginx 与 local_server.py 都让 /data/ 缺失返回 404。
4. **备份包多包一层 site 目录**：Compress-Archive 路径少了通配符会多套一层；脚本明确用站点根内容或按站点根遍历写入。
5. **把未执行的 docker compose/nginx 写成已验证**：报告、summary 与 meta.unverified_external 均明确标注环境前提与未实跑项。
6. **删除演练误删正式站点**：演练仅在 ops/drill/site 副本执行，site/ 本体不动。
