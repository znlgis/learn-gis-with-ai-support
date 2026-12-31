# 1-03 公园练习数据质检报告（由 run.py 实测生成）

## 1. 数据与结构

- `parks_dirty.geojson`：22 条，EPSG:4326，字段 9 个（park_id、osm_type、osm_id、name、leisure、access、opening_hours、area_m2、geometry）。
- `parks_clean.geojson`：21 条，字段相同，全部有效。
- `chengdu_osm.gpkg` 的 `parks`：352 条原始 OSM 公园面，不是本练习数据。

## 2. 五步法逐项检查

| 步骤 | 检查 | 实测 |
|---|---|---|
| 1 | 结构/字段/要素数 | dirty 22、clean 21、原始 parks 352；字段一致 |
| 2 | 几何有效性 | valid 19、invalid 3（P01/P02/P03） |
| 2 | 属性问题 | P04 缺 name、P05 负面积 -999、P22 与 P06 重复 osm_id |
| 3 | 修复/重算/复验 | make_valid + 提取面 + 补名 + 去重；修复副本 21 条，无效 0，缺名 0，重复 0 |
| 4 | 一步自检 | dirty：22 3 1 1；repaired：21 0 0 0 |
| 5 | QGIS 目视复核 | 环境前提，未在本机实跑（见 qgis/qc_visual_check.md） |

## 3. 六个问题定位

| park_id | 名称 | 缺陷 | 实测证据 | 处置 |
|---|---|---|---|---|
| P01 | 凤凰山公园 | self_intersection_bowtie | explain_validity 报 Self-intersection（蝴蝶结自交） | make_valid → MultiPolygon（305.6 ha，约为 clean 参考 150.3 ha 的两倍）；字段不可直接沿用，旗标复核 |
| P02 | 百仁城市文化公园 | hole_outside_shell | explain_validity 报 Hole lies outside shell（孔洞落在壳外约 110 km） | make_valid → MultiPolygon（壳 112.5 + 远距孔洞独立成面 67.2 = 179.8 ha）；旗标复核，不直接改字段 |
| P03 | 成都露天音乐公园 | duplicate_vertex_spike | explain_validity 报 Ring Self-intersection（重复顶点/尖刺） | make_valid → GeometryCollection；提取面部件 → Polygon，重算 38.37 ha（字段 38.48 ha，-0.3%） |
| P04 | （空） | missing_name | name 为空（osm_id=837167065） | 用 parks_clean 同 osm_id 参考补 name=天府艺术公园 |
| P05 | 沙河东篱翠湖公园 | negative_area | area_m2=-999.0 哨兵负值 | 按 EPSG:32648 重算面积 285109.4 m² 并替换哨兵值 |
| P22 | 塔子山公园 | duplicate_osm_id | osm_id=299412561 与 P06 重复 | 删除重复记录 P22，保留 P06 |

## 4. 三个坏几何修复前后面积对比（EPSG:32648 重算）

| park_id | 字段面积(ha) | 修复后(ha) | buffer(0)对照(ha) | 差值(ha) | 差值% | 修复后类型 |
|---|---:|---:|---:|---:|---:|---|
| P01 | 150.3 | 305.57 | 152.79 | 155.27 | 103.3 | MultiPolygon |
| P02 | 112.55 | 179.77 | 112.55 | 67.22 | 59.7 | MultiPolygon |
| P03 | 38.48 | 38.37 | 38.37 | -0.11 | -0.3 | Polygon |

- `parks_clean.geojson` 在 EPSG:32648 下重算面积合计 638.34 公顷；P05 几何重算 285109.4 m²（28.51 ha）。
- **P01、P02 修复后面积与 area_m2 字段差异显著（+103.3%、+59.7%），且与 clean 参考几何（150.30 / 112.55 ha）也不同。** P01 的 make_valid 把蝴蝶结两叶都保留（305.6 ha，约为 clean 业务口径 150.3 ha 的两倍）；P02 把壳外约 110 km 的孔洞变成独立多边形（壳 112.5 + 孔洞 67.2 = 179.8 ha）。make_valid 只做拓扑修复，不包含“公园范围”的业务取舍，因此修复副本保留原始 area_m2 并加 area_review_required=true，不直接写回字段交付，需业务复核后再定稿。
- P03 的 make_valid 结果是 GeometryCollection（含尖刺线部件），已提取面部件为 Polygon，重算 38.37 ha，与字段 38.48 ha 相差 -0.3%，可复核后写回。
- buffer(0) 与 make_valid 结果不同（P01 152.8 vs 305.6 ha；P02 112.6 vs 179.8 ha），不可混用。

## 5. 复验与交付前终检

- 修复副本：21 条，无效几何 0，缺 name 0，重复 osm_id 0，负/零面积 0。
- 需面积复核要素：P01, P02, P03。
- 终检四步：另存新文件 → 复查要素数/CRS/字段 → 重跑三项统计 → 报告记录复验时间、复验人、复验命令。
- answer_key.csv 仅作自查对照，不随练习包公开；本脚本只读取并核对 6 个问题，不把答案表复制进交付数据。

## 6. 复现命令

````powershell
python 示例/第一季/1-03/run.py
````

单独一步自检：

````powershell
python -c "import geopandas as gpd; d=gpd.read_file('数据/02_城市OSM/qc_exercise/parks_dirty.geojson'); print(len(d), int((`d.geometry.is_valid).sum()), int(d['name'].isna().sum()), int(d['osm_id'].duplicated().sum()))"
````

预期输出：22 3 1 1。
