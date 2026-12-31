# 2-19 空间 API 契约

| 端点 | 参数（默认值 / 范围） | 200 响应要点 | 错误 |
|---|---|---|---|
| GET /healthz | 无 | status=ok；data.parks=352、hospitals=129、quake_cells=5432（真实读内存） | 数据缺失则启动/请求失败 |
| GET /parks | limit 1–100 默认 20；offset ≥0 默认 0；q 名称包含匹配（≤50 字符） | total、limit、offset、items[osm_id,name,area_m2,lon,lat] | 422（limit 越界等） |
| GET /parks/near | lon、lat 必需；radius_m (0,10000] 默认 1000；limit 1–20 默认 5 | center、radius_m、count、items[...,dist_m]（等距近似质心距离，按 dist_m 升序） | 422 |
| GET /earthquakes | west/south/east/north 默认 102.5/29.5/105.0/31.5；min_mag ≥0 默认 0；limit 1–200 默认 50 | bbox、min_mag、total、items[event_id,lon,lat,mag,depth_km,place,time_utc]（mag 降序） | 422 invalid bbox / 422 参数越界 |
| GET /parks/{osm_id} | osm_id 整数 | 单个公园精简字段 | 404 park not found |

说明：
- 端点 /parks/near 距离采用等距近似：经度 111320×cos(lat) m/度、纬度 110540 m/度；返回质心近似距离，不代表边界最近点或步行距离。
- 端点 /earthquakes 使用 1° 网格（floor(lon), floor(lat)）索引 + bbox 精确过滤；2024 年数据仅到镜像抓取时点。
- 缺失必填参数将由 FastAPI 返回 422；非法 bbox 由端点显式抛 422，detail=invalid bbox。
- 本集不包含认证；API Key、CORS、SQL 注入见 2-22。不写真实密钥、不实际公网部署。