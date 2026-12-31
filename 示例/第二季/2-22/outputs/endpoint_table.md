# 2-22 端点表（本机实现为 sqlite 内存库；PostGIS 版 SQL 见 postgis_queries.sql）

| 端点 | 方法 | 参数与范围 | 认证 | 响应字段 | 错误码 |
|---|---|---|---|---|---|
| `/health` | GET | 无 | 无 | status, db | 200 |
| `/parks/near` | GET | lon∈[102.9,104.6]、lat∈[30.4,31.1]、radius_m∈(0,10000] 默认 1000、limit∈[1,20] 默认 5 | Bearer（reader/admin） | count, items[{osm_id,name,x_utm48n,y_utm48n,dist_m}], crs_note | 401 缺/错 token；422 参数越界 |
| `/hospitals/near` | GET | lon/lat 同上、radius_m∈(0,10000] 默认 3000、limit∈[1,50] 默认 10、emergency_only bool 默认 false | Bearer（reader/admin） | count, items[{osm_id,name,x_utm48n,y_utm48n,dist_m}] | 401；422 |
| `/earthquakes` | GET | west/east∈[-180,180]、south/north∈[-90,90]（west≤east、south≤north）、min_mag∈[0,10] 默认 4.5、limit∈[1,100] 默认 20 | Bearer（reader/admin） | count, items[{event_id,time_utc,lon,lat,mag,depth_km,place}] | 401；422 越界/非法 bbox |
| `/admin/stats` | GET | 无 | Bearer（仅 admin） | parks, hospitals, earthquakes, note | 401；403 只读 token |
| `OPTIONS /parks/near` | OPTIONS | Origin 头 | 无 | CORS 预检响应头 | 白名单来源 200 且含 allow-origin；非白名单无该头 |
