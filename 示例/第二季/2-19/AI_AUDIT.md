# AI 审计（2-19 API、测试与 Docker）

任务：把成都 OSM 公园/医院与 USGS 地震数据包成 FastAPI 空间 API，配 6 个测试，并给出 Docker 启动草案。

## AI 参与环节
- 端点结构、参数校验与错误码草案；pytest 用例草稿；Dockerfile/compose 草案。

## AI 输出摘要（还原典型“全绿但没用”版本，未采用）
- 只断言 `status_code == 200`、`isinstance(body, dict)`、`len(items) > 0`；
- 不测中文查询、不测精确数字、不测 422，也没有 limit 上限用例；
- 顺手声称“已部署公网、无需鉴权”。

## 我做的验证（真实运行）
1. 数据核对：GPKG 读取 parks=352（命名 135）、hospitals=129（emergency=yes 16）、
   earthquakes=66,453、非空 1° 网格=5,432，全部由 `示例/第二季/2-19/run.py` 实测。
2. 端点实测（TestClient）：`/healthz` 200 且 352/129/5432；`/parks?limit=2` total=352、
   第二条人民公园 114,196.3 m²；`q=凤凰山` 1 条 1,503,010.4 m²；
   `/parks/near` 天府广场 1 km count=10，最近 496.4 m（osm_id 993208574，无名称）；
   `/earthquakes` 默认 bbox 14 条、首条 5.8 级/12.0 km/2022-06-01T09:00:08Z；主城 bbox 0 条；
   非法 bbox、limit=0、limit=101、radius_m=999999 均 422，未知 osm_id 404。
3. 测试固化：`tests/test_api.py` 六个用例，`python -m pytest tests/test_api.py -q` 实测 6 passed。
4. 注入 bug：默认 bbox 改 (0,0,0,0) → 挂 `test_earthquakes_default_bbox`；
   limit 上限改 100000 → 挂 `test_invalid_bbox_and_limits`；
   删除 min_mag 过滤 → 挂 `test_earthquakes_default_bbox`；
   三个同时注入 → 6 个中挂 2 个（见 `outputs/bug_injection.json`）。
5. 安全/边界：仓库内无真实密钥、无绝对路径；测试不连公网；uvicorn+curl 与 Docker 未实跑，
   在 README 与 summary 中标为“环境前提，未在本机实跑”。

## 与文案的差异
- 最近公园距离本机等距近似为 496.3907 m（四舍五入 496.4 m），视频文案写作 496.3 m；
  不硬改结果，已在 README 与 summary 中说明口径。
- 文案环境说明称“pytest 本机未安装”；本示例编写环境已可导入 pytest 9.2.0，
  因此 6 个用例由 pytest 实跑通过（仍保留 unittest 风格兼容写法，仅用普通 assert）。

## 下次如何避免
- 每个端点必须写“正向精确值 + 边界 + 非法输入”；断言具体数字；每条测试都应能被一个
  明确的 bug 弄红；未运行的外部步骤绝不写成已通过。
