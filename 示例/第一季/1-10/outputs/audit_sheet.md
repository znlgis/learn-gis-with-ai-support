# GeoLibre 改图审计单（1-10）

> 数据：`数据/02_城市OSM/{parks,pois,water,roads_major}.geojson`，© OpenStreetMap contributors，ODbL 1.0；教学演示，不作规划依据。
> 环境说明：本机未连接 GeoLibre 实时工作台（步骤 3/5/6 为预演，未实跑），改图前/后图为 Python 本地等价渲染，非工作台截图。

## 1. 自然语言指令原文

“把成都公园图层筛到面积 100 万平方米以上（保留面积字段），用暖橙色填充、深棕色描边，并加图例说明；不要删除或隐藏其他图层。”

## 2. AI 生成的 ops 摘要（草案，见 `ops/geolibre_ops_proposal.json`）

| 操作 | 图层 | 参数 |
|---|---|---|
| `layer.setFilter` | parks | `[">=", ["get", "area_m2"], 1000000]`（兜底：`to-number` 包装） |
| `layer.setStyle` | parks | 填充 `#f59e0b`、描边 `#92400e`、描边宽度 1.5、填充不透明度 0.75 |
| `legend.set` | 全局 | 标题“成都中心城区公园（area_m2 ≥ 1 km²）”，图例项颜色 `#f59e0b` |
| 明确不含 | — | 未包含 `layer.remove`、`layer.setVisibility` 等删除/隐藏操作 |

## 3. 修订号记录

- 基线 `baseRevision`：待 GeoLibre 连接后读取并回填（本机返回 `E_NOT_CONNECTED`，不编造修订号）。
- `apply` 后预期 `docRevision = baseRevision + 1`；以现场返回为准。
- 视图与高亮（步骤 6）不写入文档，`docRevision` 不变。

## 4. 本地复算与渲染验收

- 数据核对：parks 352 个（命名 135 个），字段 `area_m2` 在 GeoJSON 中为**字符串**，比较前必须 `float()` 或 `to-number`。
- 过滤结果：`>= 1,000,000 m²` 共 **2 个**——凤凰山公园（150.3 公顷）、百仁城市文化公园（112.6 公顷）；`>= 1000 m²` 为 346 个（阈值不可误写）。
- 本地复核：全部公园面积 13.445 km²，命名公园 9.93 km²；单位换算（m²→公顷 ÷10000）已写入图注。
- 渲染图已含：标题、图例（标题与过滤条件一致）、填充/描边颜色、OSM 署名与“Python 本地等价渲染”声明；要素数与图例逐项一致。

## 5. 发现/规避的风险

- **单位与类型**：`area_m2` 是平方米且 GeoJSON 里是字符串；若写成 `>= 1000` 会得到 346 个，若直接与数字比较会报 TypeError；表达式用 `to-number` 兜底。
- **越权/未说明修改**：ops 只含 setFilter/setStyle/legend.set，不夹带图层删除或隐藏；apply 必须带与 propose 相同的 baseRevision，旧修订号会返回 E_CONFLICT。
- **预览确认**：必须先 propose 看预览/渲染、由人确认后再 apply；不能把“AI 已改好”当作已保存。
- **视图≠保存**：`geolibre_view` 的 set/highlight/clear 不改文档；高亮不能当保存。
- **匹配口径**：宽窄巷子须 `name == 宽窄巷子` 精确匹配；模糊匹配会取到“美居酒店（宽窄巷子店）”，结果从 131/44 变成 123/35。
- **坐标与缓冲**：距离计算先转 EPSG:32648；在 4326 上直接 `buffer(500)` 是 500 度，结果离谱。

## 6. 作业验收对照

- [x] 自然语言指令原文；
- [x] ops 摘要与合规性（无删除/隐藏）；
- [x] 阈值与本地统计一致：2 个公园（凤凰山公园、百仁城市文化公园）；
- [x] 渲染图含 OSM 署名与图例；
- [ ] 在 GeoLibre 工作台读取真实 baseRevision、完成 propose → 人确认 → apply → render 并截图（环境前提，待预演）；
- [x] 本地复核：宽窄巷子 500 m 内 POI 131 个、餐饮类 44 个（restaurant 23 / cafe 12 / fast_food 7 / bar 2）。

## 7. 步骤 7 降级说明（无工作台/QGIS 时）

- QGIS GUI 本机不可用：用 `outputs/parks_local_verify.png` 作为 Python 复核图替代；
- 工作台不可用：用 `outputs/parks_before_after.png` 的本地前/后对比 + `outputs/geolibre_session_note.json` 记录 `E_NOT_CONNECTED`；
- 真实工作台预演步骤与 JSON 草案见 `ops/geolibre_ops_proposal.json` 与 `ops/geolibre_view_plan.json`。
