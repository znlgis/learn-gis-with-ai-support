# 2-22 安全清单（PostGIS 空间 API）

| 检查项 | 状态 | 说明 |
|---|---|---|
| SQL 全部参数化（`?` / `%s` / `$1`） | 本机代码已满足 | 表名/排序字段使用内部白名单，不接受用户输入 |
| 无字符串拼接 SQL | 本机 run.py 仅注入对照故意保留 bad_search 用于教学，其余均参数化 | 注入对照函数在输出中标注 vulnerable |
| 无硬编码密钥/Token | 本机示例使用明确的 demo 占位 token（非真实密钥），生产从环境变量读取 | `.env` 不提交，`.env.example` 无真实值 |
| Bearer 鉴权 | 本机 TestClient 实测：无 token 401、错 token 401、只读 200、管理端点 403 | 见 api_test_results.csv |
| CORS 白名单 | 本机实测：允许来源有 allow-origin 头，非白名单来源无 | 未使用通配符来源与 credentials 组合 |
| 输入校验 | 本机实测：lon/lat 范围、radius/limit 上限、bbox 合法性 → 422 | FastAPI Query 校验 |
| 错误响应不泄露堆栈 | 本机 FastAPI 默认 detail；Node 示例统一 `internal_error` | 生产需关闭 debug、记录日志到服务端 |
| LIKE 通配符处理 | 本机 safe_search 使用 ESCAPE 转义 `%`/`_` | 避免用户输入 `%` 查全表 |
| 限流 | Node 示例 `express-rate-limit` 60 次/分钟/IP，429 + Retry-After | 本机未安装 Node，未实跑 |
| 安全头 | Node 示例 `helmet`；本机 FastAPI 可加 TrustedHost/Security 中间件 | 本机未加额外头 |
| 数据库端口不公网暴露 | docker-compose 绑定 `127.0.0.1:5432` | 本机未启动 Docker，配置已审查 |
| 最小权限数据库账号 | 预演要求创建只读角色，禁止 postgres 超级用户 | 未在本机实跑 |
| 日志与响应分离 | Node 示例 console.error(err) 仅服务端日志 | 本机 FastAPI 默认无堆栈返回 |
