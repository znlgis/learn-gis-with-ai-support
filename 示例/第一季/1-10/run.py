# -*- coding: utf-8 -*-
"""1-10 示例：GeoLibre 改图审计（本地等价复算 + 可审查 ops + 预演说明）。

GeoLibre 实时工作台本机未连接（geolibre_status 返回 E_NOT_CONNECTED），因此：
- 步骤 1、2、4、6b 在本机用真实 OSM 数据复算；
- 步骤 3、5、6 的准备材料（MapLibre 过滤表达式、样式、图例、ops 草案、修订号记录）
  以可审查 JSON 落盘并明确标注“未在 GeoLibre 实跑”；
- 步骤 7 用 Python 出“改图前/改图后/本地复核”三张图，替代 QGIS。
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd
from shapely.geometry import box
from shapely.ops import unary_union

np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
OPS = du.ensure_dir(EP_DIR / 'ops')
DATA = REPO_ROOT / '数据'
OSM_DIR = DATA / '02_城市OSM'


def log(msg: str) -> None:
    print(f'[1-10] {msg}', flush=True)


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：核对 OSM 数据与阈值 =================
    parks = gpd.read_file(OSM_DIR / 'parks.geojson')
    pois = gpd.read_file(OSM_DIR / 'pois.geojson')
    water = gpd.read_file(OSM_DIR / 'water.geojson')
    roads = gpd.read_file(OSM_DIR / 'roads_major.geojson')
    gpkg_parks = gpd.read_file(OSM_DIR / 'chengdu_osm.gpkg', layer='parks')
    du.check(len(parks) == 352 and len(pois) == 6942 and len(water) == 160 and len(roads) == 2081, '图层要素数 352/6942/160/2081')
    du.check(str(parks.crs) == 'EPSG:4326' and str(pois.crs) == 'EPSG:4326', 'parks/pois 均为 EPSG:4326')
    named_parks = int((parks['name'].fillna('').str.len() > 0).sum())
    du.check(named_parks == 135, '命名公园 135 个')
    du.check(len(gpkg_parks) == 352 and pd.api.types.is_numeric_dtype(gpkg_parks['area_m2']), 'GPKG 对照：352 个公园，area_m2 为数值类型')
    raw = json.loads((OSM_DIR / 'parks.geojson').read_text(encoding='utf-8'))
    area_types = sorted({type(f['properties'].get('area_m2')).__name__ for f in raw['features'] if f['properties'].get('area_m2') is not None})
    du.check(area_types == ['str'], f'GeoJSON 的 area_m2 为字符串类型 {area_types}')
    log(f'parks={len(parks)}（命名 {named_parks}） pois={len(pois)} water={len(water)} roads_major={len(roads)}')

    # ================= 步骤 2：本地核对过滤结果 =================
    areas = parks['area_m2'].astype(float)
    big_mask = areas >= 1_000_000
    big = parks.loc[big_mask, ['name', 'leisure', 'area_m2', 'geometry']].copy()
    big_names = list(big['name'])
    du.check(len(big) == 2 and set(big_names) == {'凤凰山公园', '百仁城市文化公园'}, f'>= 1,000,000 m² 恰为 2 个: {big_names}')
    loose = int((areas >= 1000).sum())
    du.check(loose == 346, '>= 1000 m² 有 346 个')
    total_km2 = float(areas.sum() / 1e6)
    named_km2 = float(areas[parks['name'].fillna('').str.len() > 0].sum() / 1e6)
    du.check(abs(total_km2 - 13.445) < 0.005 and abs(named_km2 - 9.93) < 0.01, f'面积合计 {total_km2:.3f} km² / 命名 {named_km2:.2f} km²')
    big_ha = {r['name']: round(float(r['area_m2']) / 1e4, 1) for _, r in big.iterrows()}
    du.check(big_ha['凤凰山公园'] == 150.3 and big_ha['百仁城市文化公园'] == 112.6, f'两大公园面积（公顷）: {big_ha}')
    log(f'>=1,000,000 m²: {big_names}；>=1000 m²: {loose}；全部面积 {total_km2:.3f} km²')

    # 写出过滤后的 2 个公园（用于审计留痕与小体积 Web 示例）
    big_wgs = big.to_crs(4326)
    big_wgs.to_file(OUT / 'parks_area_ge_1km2.geojson', driver='GeoJSON')
    big_attrs = [{'name': r['name'], 'area_m2': float(r['area_m2']), 'area_ha': round(float(r['area_m2']) / 1e4, 1), 'leisure': r['leisure']} for _, r in big.iterrows()]
    du.write_json(OUT / 'parks_filtered_attrs.json', {'threshold_m2': 1000000, 'count': len(big_attrs), 'features': big_attrs})

    # ================= 步骤 3：GeoLibre 实时工作台（未连接，不伪造） =================
    session_note = {
        'attempted_tool': 'geolibre_status',
        'connected': False,
        'code': 'E_NOT_CONNECTED',
        'message': 'No GeoLibre workbench is connected to this session. Open the GeoLibre workbench tab first.',
        'when': 'screenshot/authoring session on 2026-12-30 (not executed inside run.py)',
        'consequence': '步骤 3、5、6 未在 GeoLibre 实时工作台实跑；run.py 以本机渲染与 ops 草案展示预期结果，不声称 connected=true。',
    }
    du.write_json(OUT / 'geolibre_session_note.json', session_note)

    # ================= 步骤 4：合规样式、过滤表达式与图例 =================
    style = {'fill': '#f59e0b', 'stroke': '#92400e', 'stroke_width': 1.5, 'fill_opacity': 0.75}
    filter_expr = ['>=', ['get', 'area_m2'], 1000000]
    filter_expr_safe = ['>=', ['to-number', ['get', 'area_m2']], 1000000]
    legend_title = '成都中心城区公园（area_m2 ≥ 1 km²）'
    legend = {'title': legend_title, 'items': [{'label': 'area_m2 ≥ 1 km²（2 个）', 'color': '#f59e0b', 'shape': 'polygon'}]}
    ops_proposal = {
        'label': '筛选面积 ≥ 1 km² 的成都公园并按暖色样式展示',
        'baseRevision': None,
        'baseRevision_note': '需在 GeoLibre 工作台连接后读取 geolibre_status.docRevision 回填；本机未连接，不能编造修订号。',
        'expected_after': {'revision_delta': 1, 'visible_feature_count': 2},
        'ops': [
            {'type': 'layer.setFilter', 'layerId': 'parks', 'expression': filter_expr, 'fallback_expression': filter_expr_safe, 'note': 'GeoJSON 中 area_m2 为字符串；若 MapLibre 不做隐式数值转换，用 to-number 版本。'}, 
            {'type': 'layer.setStyle', 'layerId': 'parks', 'style': {'fillColor': '#f59e0b', 'strokeColor': '#92400e', 'strokeWidth': 1.5, 'fillOpacity': 0.75}},
            {'type': 'legend.set', 'legend': {'title': legend_title, 'items': [{'label': '面积 ≥ 1 km² 的公园', 'color': '#f59e0b'}]}},
        ],
        'explicitly_not_included': ['layer.remove', 'layer.setVisibility（不对未说明图层做隐藏）'],
        'verification_plan': ['apply 后 docRevision = baseRevision + 1', '渲染中只出现 2 个公园：凤凰山公园、百仁城市文化公园', '图例标题、颜色与填充一致', '渲染图包含 © OpenStreetMap contributors (ODbL 1.0) 署名'],
    }
    du.write_json(OPS / 'geolibre_ops_proposal.json', ops_proposal)
    du.write_json(OPS / 'geolibre_view_plan.json', {
        'note': '步骤 6：只改视图/高亮，不改文档，docRevision 应保持不变；本机未连接工作台，未实跑。',
        'center': [104.066, 30.657], 'zoom': 11.5,
        'highlight': {'layerId': 'pois', 'feature_filter': {'name': '宽窄巷子'}},
        'cleanup': 'clear highlight',
    })

    # ================= 步骤 5（本地等价渲染）= 改图前 / 改图后 =================
    roads2 = roads.to_crs(32648); water2 = water.to_crs(32648)
    parks2 = parks.to_crs(32648)
    big2 = parks2.loc[big_mask]
    minx, miny, maxx, maxy = parks2.total_bounds
    pad = 3000
    clip_box = box(minx - pad, miny - pad, maxx + pad, maxy + pad)

    def base_map(ax):
        roads2.plot(ax=ax, color='#cbd5e1', linewidth=0.35, alpha=0.8, zorder=1)
        water2.plot(ax=ax, color='#bfdbfe', edgecolor='#93c5fd', linewidth=0.2, alpha=0.8, zorder=2)
        ax.set_xlim(clip_box.bounds[0], clip_box.bounds[2]); ax.set_ylim(clip_box.bounds[1], clip_box.bounds[3])
        ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
        ax.set_aspect('equal')

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 7.6))
    ax = axes[0]
    base_map(ax)
    parks2.plot(ax=ax, color='#94a3b8', edgecolor='#475569', linewidth=0.3, alpha=0.85, zorder=3, label=f'全部公园（{len(parks2)} 个）')
    ax.set_title('改图前：352 个公园全部显示（默认灰色）')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92)
    ax = axes[1]
    base_map(ax)
    parks2.plot(ax=ax, color='#e2e8f0', edgecolor='#cbd5e1', linewidth=0.2, alpha=0.6, zorder=3)
    big2.plot(ax=ax, color='#f59e0b', edgecolor='#92400e', linewidth=1.5, alpha=0.85, zorder=4, label='面积 ≥ 1 km² 的公园（2 个）')
    for _, r in big2.iterrows():
        c = r.geometry.centroid
        ax.annotate(f'{r["name"]}\n{float(r["area_m2"])/1e4:.1f} 公顷', xy=(c.x, c.y), xytext=(10, 14), textcoords='offset points',
                    fontsize=8, color='#7c2d12', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', alpha=0.85, edgecolor='#92400e'),
                    arrowprops=dict(arrowstyle='-', color='#92400e', linewidth=0.8))
    ax.set_title('改图后（本地等价渲染）：仅显示 area_m2 ≥ 1,000,000 的 2 个公园')
    leg = ax.legend(loc='lower left', fontsize=8, framealpha=0.92, title=legend_title, title_fontsize=8)
    du.add_figure_note(fig, '数据 © OpenStreetMap contributors（ODbL 1.0）｜本图为本机 Python 等价渲染，非 GeoLibre 实时工作台截图（本机未连接，E_NOT_CONNECTED）。', y=-0.01)
    du.save_fig(fig, OUT / 'parks_before_after.png')

    # ================= 步骤 6b：本地复核宽窄巷子 500 m 内 POI =================
    wz_rows = pois[pois['name'] == '宽窄巷子']
    du.check(len(wz_rows) == 1 and wz_rows.iloc[0]['tourism'] == 'attraction', '宽窄巷子精确匹配 1 个 attraction 点')
    gp = pois.to_crs(32648)
    wz = gp.loc[wz_rows.index[0]]
    d = gp.geometry.distance(wz.geometry)
    sel_idx = d[d <= 500].index
    sel = pois.loc[sel_idx].copy()
    food_cats = ['restaurant', 'cafe', 'fast_food', 'bar']
    food_sel = sel[sel['amenity'].isin(food_cats)]
    food_vc = {k: int(v) for k, v in food_sel['amenity'].value_counts().to_dict().items()}
    du.check(len(sel) == 131, f'宽窄巷子 500 m 内 POI = 131（实际 {len(sel)}）')
    du.check(len(food_sel) == 44 and food_vc == {'restaurant': 23, 'cafe': 12, 'fast_food': 7, 'bar': 2}, f'餐饮类 44 个: {food_vc}')
    wz_lon, wz_lat = float(wz_rows.geometry.iloc[0].x), float(wz_rows.geometry.iloc[0].y)
    du.check(abs(wz_lon - 104.051) < 0.001 and abs(wz_lat - 30.666) < 0.001, f'宽窄巷子坐标约 (104.051, 30.666): ({wz_lon:.4f}, {wz_lat:.4f})')
    # 错误口径：模糊匹配取到第一个酒店点
    fuzzy = pois[pois['name'].fillna('').str.contains('宽窄巷子')]
    fuzzy_first = fuzzy.iloc[0]
    fuzzy_pt = gp.loc[fuzzy_first.name]
    fuzzy_cnt = int((gp.geometry.distance(fuzzy_pt.geometry) <= 500).sum())
    log(f'500 m 内 POI={len(sel)}，餐饮类={len(food_sel)} {food_vc}；模糊匹配首点={fuzzy_first["name"]} 得 {fuzzy_cnt}（错误口径）')
    du.check(fuzzy_cnt == 123, '模糊匹配反例：123 个（取到酒店点）')

    # 图：宽窄巷子 500 m 高亮查看（步骤 6 本地等价）
    sel2 = sel.to_crs(32648)
    food2 = food_sel.to_crs(32648)
    other2 = sel2[~sel2.index.isin(food_sel.index)]
    food_colors = {'restaurant': '#f59e0b', 'cafe': '#92400e', 'fast_food': '#f97316', 'bar': '#7c3aed'}
    center = wz.geometry
    r = 620
    fig, ax = plt.subplots(figsize=(8.8, 7.6))
    roads2.plot(ax=ax, color='#cbd5e1', linewidth=0.7, alpha=0.9, zorder=1)
    gpd.GeoSeries([center.buffer(500)], crs=32648).plot(ax=ax, color='#fef3c7', edgecolor='#b45309', linewidth=1.4, linestyle='--', alpha=0.55, zorder=2, label='500 m 缓冲（EPSG:32648）')
    other2.plot(ax=ax, color='#64748b', markersize=16, alpha=0.7, zorder=4, label=f'其他 POI（{len(other2)}）')
    for cat, col in food_colors.items():
        sub = food2[food2['amenity'] == cat]
        if len(sub):
            sub.plot(ax=ax, color=col, edgecolor='white', linewidth=0.6, markersize=34, zorder=5, label=f'{cat}（{len(sub)}）')
    gpd.GeoSeries([center], crs=32648).plot(ax=ax, color='#dc2626', marker='*', markersize=220, edgecolor='white', linewidth=0.8, zorder=6, label='宽窄巷子（attraction，精确匹配）')
    ax.set_xlim(center.x - r, center.x + r); ax.set_ylim(center.y - r, center.y + r); ax.set_aspect('equal')
    ax.set_title('宽窄巷子 500 m 内 POI 本地复核（131 个；餐饮类 44 个）')
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=7.8, framealpha=0.93, ncol=2)
    ax.text(0.99, 0.985, f'餐饮类 = restaurant 23 / cafe 12 / fast_food 7 / bar 2\n宽窄巷子 POI ({wz_lon:.3f}, {wz_lat:.3f})；数据 © OpenStreetMap contributors (ODbL 1.0)',
            transform=ax.transAxes, ha='right', va='top', fontsize=7.5, color='#334155', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.88, edgecolor='#cbd5e1'))
    du.add_figure_note(fig, '本机实测口径：name == "宽窄巷子" 精确匹配后以 EPSG:32648 计算距离；模糊匹配会取到酒店点（123 个）属错误口径。', y=-0.015)
    du.save_fig(fig, OUT / 'kuanzhai_500m_poi.png')

    # ================= 步骤 7：降级方案（Python 复核） =================
    # 三张图已覆盖：改图前/改图后（parks_before_after.png）与本地复核（kuanzhai_500m_poi.png、parks_local_verify.png）
    fig, ax = plt.subplots(figsize=(8.6, 7.4))
    roads2.clip(clip_box).plot(ax=ax, color='#e2e8f0', linewidth=0.35, zorder=1)
    water2.clip(clip_box).plot(ax=ax, color='#dbeafe', edgecolor='#bfdbfe', linewidth=0.2, zorder=2)
    parks2.plot(ax=ax, color='#cbd5e1', edgecolor='#94a3b8', linewidth=0.2, zorder=3)
    big2.plot(ax=ax, color='#f59e0b', edgecolor='#92400e', linewidth=1.6, alpha=0.9, zorder=4, label=f'Python 过滤：area_m2 ≥ 1,000,000（{len(big2)} 个）')
    ax.set_xlim(clip_box.bounds[0], clip_box.bounds[2]); ax.set_ylim(clip_box.bounds[1], clip_box.bounds[3]); ax.set_aspect('equal')
    ax.set_title('本地复核图（Python 等价 QGIS 降级方案）：筛选结果与图例')
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92, title='成都中心城区公园（area_m2 ≥ 1 km²）', title_fontsize=8)
    ax.text(0.99, 0.01, f'筛选结果：{"、".join(big_names)}（150.3 / 112.6 公顷）\n数据 © OpenStreetMap contributors（ODbL 1.0）｜支路底图仅作上下文，不作量测依据',
            transform=ax.transAxes, ha='right', va='bottom', fontsize=7.5, color='#334155', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.85, edgecolor='none'))
    du.add_figure_note(fig, '本图由 Python/geopandas 渲染，替代 QGIS GUI 复核；QGIS 与 GeoLibre 均未在本机实际运行。', y=-0.015)
    du.save_fig(fig, OUT / 'parks_local_verify.png')

    # ================= 审计单 =================
    # ================= 审计单 =================
    big_join = '、'.join(f'{a["name"]}（{a["area_ha"]} 公顷）' for a in big_attrs)
    audit = [
        '# GeoLibre 改图审计单（1-10）',
        '',
        '> 数据：`数据/02_城市OSM/{parks,pois,water,roads_major}.geojson`，© OpenStreetMap contributors，ODbL 1.0；教学演示，不作规划依据。',
        '> 环境说明：本机未连接 GeoLibre 实时工作台（步骤 3/5/6 为预演，未实跑），改图前/后图为 Python 本地等价渲染，非工作台截图。',
        '',
        '## 1. 自然语言指令原文',
        '',
        '“把成都公园图层筛到面积 100 万平方米以上（保留面积字段），用暖橙色填充、深棕色描边，并加图例说明；不要删除或隐藏其他图层。”',
        '',
        '## 2. AI 生成的 ops 摘要（草案，见 `ops/geolibre_ops_proposal.json`）',
        '',
        '| 操作 | 图层 | 参数 |',
        '|---|---|---|',
        '| `layer.setFilter` | parks | `[\">=\", [\"get\", \"area_m2\"], 1000000]`（兜底：`to-number` 包装） |',
        '| `layer.setStyle` | parks | 填充 `#f59e0b`、描边 `#92400e`、描边宽度 1.5、填充不透明度 0.75 |',
        '| `legend.set` | 全局 | 标题“成都中心城区公园（area_m2 ≥ 1 km²）”，图例项颜色 `#f59e0b` |',
        '| 明确不含 | — | 未包含 `layer.remove`、`layer.setVisibility` 等删除/隐藏操作 |',
        '',
        '## 3. 修订号记录',
        '',
        '- 基线 `baseRevision`：待 GeoLibre 连接后读取并回填（本机返回 `E_NOT_CONNECTED`，不编造修订号）。',
        '- `apply` 后预期 `docRevision = baseRevision + 1`；以现场返回为准。',
        '- 视图与高亮（步骤 6）不写入文档，`docRevision` 不变。',
        '',
        '## 4. 本地复算与渲染验收',
        '',
        f'- 数据核对：parks {len(parks)} 个（命名 {named_parks} 个），字段 `area_m2` 在 GeoJSON 中为**字符串**，比较前必须 `float()` 或 `to-number`。',
        f'- 过滤结果：`>= 1,000,000 m²` 共 **{len(big)} 个**——{big_join}；`>= 1000 m²` 为 346 个（阈值不可误写）。',
        f'- 本地复核：全部公园面积 {total_km2:.3f} km²，命名公园 {named_km2:.2f} km²；单位换算（m²→公顷 ÷10000）已写入图注。',
        '- 渲染图已含：标题、图例（标题与过滤条件一致）、填充/描边颜色、OSM 署名与“Python 本地等价渲染”声明；要素数与图例逐项一致。',
        '',
        '## 5. 发现/规避的风险',
        '',
        '- **单位与类型**：`area_m2` 是平方米且 GeoJSON 里是字符串；若写成 `>= 1000` 会得到 346 个，若直接与数字比较会报 TypeError；表达式用 `to-number` 兜底。',
        '- **越权/未说明修改**：ops 只含 setFilter/setStyle/legend.set，不夹带图层删除或隐藏；apply 必须带与 propose 相同的 baseRevision，旧修订号会返回 E_CONFLICT。',
        '- **预览确认**：必须先 propose 看预览/渲染、由人确认后再 apply；不能把“AI 已改好”当作已保存。',
        '- **视图≠保存**：`geolibre_view` 的 set/highlight/clear 不改文档；高亮不能当保存。',
        '- **匹配口径**：宽窄巷子须 `name == 宽窄巷子` 精确匹配；模糊匹配会取到“美居酒店（宽窄巷子店）”，结果从 131/44 变成 123/35。',
        '- **坐标与缓冲**：距离计算先转 EPSG:32648；在 4326 上直接 `buffer(500)` 是 500 度，结果离谱。',
        '',
        '## 6. 作业验收对照',
        '',
        '- [x] 自然语言指令原文；',
        '- [x] ops 摘要与合规性（无删除/隐藏）；',
        '- [x] 阈值与本地统计一致：2 个公园（凤凰山公园、百仁城市文化公园）；',
        '- [x] 渲染图含 OSM 署名与图例；',
        '- [ ] 在 GeoLibre 工作台读取真实 baseRevision、完成 propose → 人确认 → apply → render 并截图（环境前提，待预演）；',
        '- [x] 本地复核：宽窄巷子 500 m 内 POI 131 个、餐饮类 44 个（restaurant 23 / cafe 12 / fast_food 7 / bar 2）。',
        '',
        '## 7. 步骤 7 降级说明（无工作台/QGIS 时）',
        '',
        '- QGIS GUI 本机不可用：用 `outputs/parks_local_verify.png` 作为 Python 复核图替代；',
        '- 工作台不可用：用 `outputs/parks_before_after.png` 的本地前/后对比 + `outputs/geolibre_session_note.json` 记录 `E_NOT_CONNECTED`；',
        '- 真实工作台预演步骤与 JSON 草案见 `ops/geolibre_ops_proposal.json` 与 `ops/geolibre_view_plan.json`。',
        '',
    ]
    du.write_text(OUT / 'audit_sheet.md', '\n'.join(audit))

    summary = {
        'episode': '1-10',
        'title': 'AI 直接改地图？GeoLibre 实时工作台：让每一次修改都可预览、可回滚、可审计',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'data_check': {'parks': len(parks), 'named_parks': named_parks, 'pois': len(pois), 'water': len(water), 'roads_major': len(roads), 'area_m2_geojson_type': area_types, 'gpkg_area_m2_numeric': True},
        'filter': {'threshold_m2': 1000000, 'count': len(big), 'names': big_names, 'areas_m2': [float(x['area_m2']) for _, x in big.iterrows()], 'areas_ha': big_ha, 'count_ge_1000m2': loose, 'total_area_km2': round(total_km2, 3), 'named_area_km2': round(named_km2, 2)},
        'style': style,
        'filter_expression': filter_expr,
        'filter_expression_fallback': filter_expr_safe,
        'legend_title': legend_title,
        'geolibre': {'connected': False, 'code': 'E_NOT_CONNECTED', 'baseRevision': None, 'afterRevision': None, 'steps_executed_in_workbench': [], 'note': '步骤 3/5/6 为预演，未在本机 GeoLibre 实跑；不伪造修订号与截图。'},
        'kuanzhai_500m': {'center_lon': round(wz_lon, 6), 'center_lat': round(wz_lat, 6), 'pois_within_500m': int(len(sel)), 'food_count': int(len(food_sel)), 'food_by_amenity': food_vc, 'fuzzy_wrong_match': {'name': str(fuzzy_first['name']), 'pois_within_500m': fuzzy_cnt}},
        'outputs_note': {'parks_before_after.png': '改图前/改图后（本地等价渲染）', 'parks_local_verify.png': '步骤 7 Python 降级复核图', 'kuanzhai_500m_poi.png': '步骤 6b 本地复核 + 高亮查看等价'}, 
        'checks_passed': 14,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s；输出目录 {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())