# 2-21 交互记录（INTERACTION.md）

## 1. 实测数字（Python / Node）
- 数据：parks 352（命名 135，≥10 万 m² 26，面积中位 9459.5 m²，最大 1,503,010.4 m²）；pois 6942；hospitals 129；roads_major 2,081。
- 1 km 内 POI（haversine）：天府广场 341、春熙路 414；春熙路 1 km 内 restaurant 74、cafe 43、hotel 25。
- POI 到最近公园质心：中位 389.7 m，≤500 m 4683 个，≤1000 m 6858 个（文案为 390.5 / 4,665 / 6,844，差异见 README）。
- POI 类型：restaurant 996、cafe 385、hotel 219、museum 14、attraction 40、artwork 50；amenity 空 2546、shop 空 4789。
- API 联动口径（本地 server.py 实测同 2-19）：/parks/near count 10、最近 496.4 m（osm_id 993208574，无名）；/earthquakes 默认 bbox 14 条、主城 bbox 0 条。

## 2. 请求策略
| 动作 | 事件 | 请求/处理 | 防抖与取消 | 实测依据 |
|---|---|---|---|---|
| 公园弹窗 | 图层 click（parks-fill） | 不发请求；只读 e.features[0]（当前渲染要素） | 不遍历全量数组；空白点击关闭 | app.js；esc() 单元测试 |
| 公园过滤 | 按钮 → map.setFilter | 不发请求；三档表达式 | 仅渲染层过滤，隐藏要素不参与点击 | Node 测试：352 / 26 / 135 |
| POI 类型 | 颜色切换 | 首次点击“加载 POI”才 fetch 1.75 MB | 之后 setFilter，不发请求 | Node 测试：996 / 385 / 219 / 14 |
| 画框查询 | 两次地图点击 → bbox → GET /earthquakes | 每次成框 1 次请求，limit=200 | 主城 bbox 返回 0 条时显示空状态文案；Esc 取消 | 本地 server 实测 14 / 0 |
| 拖拽懒加载 | moveend + 300 ms 防抖 | 3 秒 60fps 拖拽约 180 次 move → 1 次请求 | 发新请求前 abort 旧请求；AbortError 静默 | 请求账本 outputs/request_ledger.json |

- 首屏：默认只请求 parks（195,326 B）与 hospitals（63,021 B），共 258,347 B；POI（1,749,990 B）在点击“加载 POI”后请求；道路 901,132 B 未加载。全量首屏若含 POI+道路+医院+公园约 2.77 MB。
- 地震全量 66,453 条不拉到前端；按视野请求并受 limit=200 上限约束，状态栏分开显示 total 与 shown。

## 3. 空状态 / 错误 / 可访问性
- 0 条：显示“范围内 0 条：当前范围内没有 M≥4.5 地震记录（不代表无地震风险）”并附 bbox。
- 422：显示“参数不合法（422）”；500：显示“查询失败（500）：服务暂时不可用，请重试”；网络错误/超时：单独文案；AbortError 静默忽略。
- 弹窗 Esc 关闭；画框 Esc 取消；空名称显示“未命名公园/未命名 POI”；esc() 转义 & < > " '。

## 4. 浏览器验证口径
- 本地命令：python 示例/第二季/2-21/site/server.py --port 8080 同时提供静态页面与 /earthquakes、/parks/near，无需 uvicorn。
- Edge headless + CDP 实截默认页（默认视野 14 条）与主城 0 条空态页；页面加载依赖本地 vendor，不联网。
- 弹窗/过滤/画框的真实鼠标点击与 DevTools Network 面板为手动预演步骤，未做自动化点选；计数与过滤表达式已由 Node 测试在真实数据上验证。
