# 2-17 HTTPS 与告警审查清单（环境前提，未在本机实跑）

> 本机无公网域名、无云服务器、无 Docker/Nginx/Caddy，且 Let's Encrypt 签发需真实 DNS 与公网 80/443。以下四项须在预演环境逐条验证并截图（隐去私钥与敏感信息），本示例只完成配置草稿与检查表。

- [ ] ① 80 能跳转 443：`curl.exe -sI http://gis.example.com/` 返回 301/308，Location 指向 https。
- [ ] ② 证书域名匹配且未过期：`curl.exe -sI https://gis.example.com/` 握手成功；浏览器/openssl 查看 SAN 含目标域名、NotAfter 未过期。
- [ ] ③ `curl.exe -sI https://gis.example.com/` 返回 200；`/data/parks.geojson` 返回 200 且 Content-Length 195,326；缺失数据返回 404。
- [ ] ④ 证书到期前 14 天有告警通知到人（邮件/IM/监控），并做过一次续期演练；Caddy 自动续期或 Certbot timer 状态已检查。
- [ ] ⑤ 私钥、账户密钥、DNS API Token 不入库、不进截图、不发聊天；Caddyfile 中仅保留域名占位。

参考配置：`ops/Caddyfile`（自动 HTTPS 与反代/静态服务草稿）；如用 Nginx + Certbot，则由 Certbot 修改 443 server 块并配置 80→443 跳转。
