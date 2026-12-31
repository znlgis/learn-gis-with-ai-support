# -*- coding: utf-8 -*-
"""1-01｜GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线

复现视频文案“演示步骤”1–5（步骤 5 GeoLibre 为环境前提，本机未连接，改用本地静态图降级）
与“作业与验收”：8 题开篇自测、8 周学习计划、parks 要素数与有名称数量截图。

运行（仓库根目录）：
    python 示例/第一季/1-01/run.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

OUT = du.ensure_dir(HERE / 'outputs')
plt, FONT = du.setup_matplotlib()
from matplotlib.patches import Patch, FancyBboxPatch  # noqa: E402


def run_version(cmd: list[str]) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
        text = (p.stdout or p.stderr or '').strip()
        return text.splitlines()[0] if text else ''
    except Exception as exc:
        return f'UNAVAILABLE: {exc}'


def summarize_layers(path: Path, dataset: str) -> tuple[list[dict], dict[str, gpd.GeoDataFrame]]:
    import pyogrio

    layers = [row[0] for row in pyogrio.list_layers(path)]
    rows: list[dict] = []
    frames: dict[str, gpd.GeoDataFrame] = {}
    for layer in layers:
        g = gpd.read_file(path, layer=layer)
        frames[layer] = g
        geom_types = sorted({str(x) for x in g.geometry.geom_type.dropna().unique()})
        bounds = [round(float(v), 6) for v in g.total_bounds]
        rows.append({
            'dataset': dataset,
            'layer': layer,
            'geometry_type': '/'.join(geom_types),
            'features': int(len(g)),
            'crs': str(g.crs),
            'fields': ', '.join(map(str, g.columns.drop('geometry'))),
            'minx': bounds[0], 'miny': bounds[1], 'maxx': bounds[2], 'maxy': bounds[3],
        })
    return rows, frames


def make_overview_map(ne: dict[str, gpd.GeoDataFrame], osm: dict[str, gpd.GeoDataFrame], parks: gpd.GeoDataFrame) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 6.4), gridspec_kw={'width_ratios': [1.05, 1.0]})
    ax = axes[0]
    ne['land'].plot(ax=ax, color='#e2e8f0', edgecolor='#94a3b8', linewidth=0.35)
    if len(ne['lakes']):
        ne['lakes'].plot(ax=ax, color='#93c5fd', edgecolor='#60a5fa', linewidth=0.25)
    if len(ne['rivers']):
        ne['rivers'].plot(ax=ax, color='#60a5fa', linewidth=0.4, alpha=0.75)
    ne['places'].plot(ax=ax, color='#475569', markersize=3, alpha=0.55)
    cd = ne['places'][ne['places']['name'].astype(str).str.lower() == 'chengdu']
    if len(cd):
        ax.scatter(cd.geometry.x, cd.geometry.y, s=55, color='#dc2626', zorder=5, edgecolor='white', linewidth=0.8)
        ax.annotate('Chengdu', xy=(float(cd.geometry.x.iloc[0]), float(cd.geometry.y.iloc[0])),
                    xytext=(8, 8), textcoords='offset points', fontsize=9, color='#991b1b', fontweight='bold')
    ax.set_title('Natural Earth 110m：land / places / rivers / lakes', loc='left', fontweight='bold')
    ax.set_xlabel('经度 (°)')
    ax.set_ylabel('纬度 (°)')
    ax.set_xlim(-180, 180)
    ax.set_ylim(-60, 85)
    ax.grid(True, linestyle=':', linewidth=0.4, color='#cbd5e1', alpha=0.8)
    ax.text(0.01, 0.98, '4 图层 · EPSG:4326 · 公有领域（仅作教学示意，不作国界表达）',
            transform=ax.transAxes, va='top', fontsize=8.5, color='#334155',
            bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor='#cbd5e1', alpha=0.9))

    ax2 = axes[1]
    roads = osm['roads_major']
    named = parks[parks['name'].notna() & (parks['name'].astype(str).str.strip() != '')]
    unnamed = parks.drop(named.index)
    roads.plot(ax=ax2, color='#cbd5e1', linewidth=0.55, alpha=0.9)
    if len(unnamed):
        unnamed.plot(ax=ax2, color='#fde68a', edgecolor='#d97706', linewidth=0.35, alpha=0.85)
    if len(named):
        named.plot(ax=ax2, color='#f59e0b', edgecolor='#92400e', linewidth=0.55, alpha=0.95)
    ax2.set_title('成都 OSM 快照：parks 352 面（135 个有名称）与主要道路', loc='left', fontweight='bold')
    ax2.set_xlabel('经度 (°)')
    ax2.set_ylabel('纬度 (°)')
    ax2.grid(True, linestyle=':', linewidth=0.4, color='#e2e8f0')
    ax2.legend(handles=[
        Patch(facecolor='#f59e0b', edgecolor='#92400e', label=f'有名称公园 ({len(named)})'),
        Patch(facecolor='#fde68a', edgecolor='#d97706', label=f'未命名公园 ({len(unnamed)})'),
        plt.Line2D([0], [0], color='#cbd5e1', lw=2, label=f'主要道路 ({len(roads):,})'),
    ], loc='lower left', fontsize=8, frameon=True, framealpha=0.92)
    ax2.text(0.99, 0.98, 'EPSG:4326 · 2026-12-27 快照', transform=ax2.transAxes, ha='right', va='top',
             fontsize=8.5, color='#334155', bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor='#cbd5e1', alpha=0.9))
    fig.suptitle('1-01｜两张真实数据，一条 GIS 学习路线', fontsize=15, fontweight='bold', x=0.01, ha='left')
    du.add_figure_note(fig, '数据：Natural Earth 110m（公有领域）；© OpenStreetMap contributors（ODbL 1.0，2026-12-27 快照）。仅作教学演示，不构成规划/测绘依据。', y=-0.01)
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    return du.save_fig(fig, OUT / 'overview_map.png')


def make_parks_count_card(stats: dict) -> Path:
    fig, ax = plt.subplots(figsize=(12.2, 6.0))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis('off')
    ax.add_patch(FancyBboxPatch((0.025, 0.06), 0.95, 0.88, boxstyle='round,pad=0.012,rounding_size=0.022',
                                facecolor='#0f172a', edgecolor='#1e293b', linewidth=1.5))
    ax.text(0.06, 0.86, '1-01 作业截图卡｜成都 OSM 快照 · parks 图层', color='#93c5fd', fontsize=13, fontweight='bold')
    ax.text(0.06, 0.73, 'Feature Count: 352', color='#f8fafc', fontsize=24, fontweight='bold', family='Consolas')
    ax.text(0.06, 0.63, 'features = 352   ·   crs = EPSG:4326   ·   named = 135', color='#cbd5e1', fontsize=12.5, family='Consolas')
    ax.plot([0.06, 0.94], [0.57, 0.57], color='#334155', linewidth=1.0)
    ax.text(0.30, 0.42, '352', color='#fbbf24', fontsize=56, fontweight='bold', ha='center', va='center')
    ax.text(0.30, 0.30, 'parks 图层面要素数', color='#e2e8f0', fontsize=11.5, ha='center')
    ax.text(0.70, 0.42, '135', color='#34d399', fontsize=56, fontweight='bold', ha='center', va='center')
    ax.text(0.70, 0.30, '其中有名称（name 非空）', color='#e2e8f0', fontsize=11.5, ha='center')
    ax.plot([0.50, 0.50], [0.24, 0.52], color='#334155', linewidth=0.8, linestyle=':')
    ax.plot([0.06, 0.94], [0.22, 0.22], color='#334155', linewidth=1.0)
    ax.text(0.06, 0.16,
            f'面积口径：全部 352 面合计 {stats["area_all_ha"]:.2f} 公顷；135 个命名面合计 {stats["area_named_ha"]:.2f} 公顷；'
            f'最大 {stats["max_area_name"]}（{stats["max_area_ha"]:.2f} 公顷）',
            color='#e2e8f0', fontsize=10.2)
    ax.text(0.06, 0.095,
            '口径说明：352 是 2026-12-27 成都 OSM 快照中 parks 图层的面要素数，不等于成都市公园总数，也不等于官方公园名录。',
            color='#fca5a5', fontsize=10.2, fontweight='bold')
    ax.text(0.06, 0.035,
            '数据：© OpenStreetMap contributors（ODbL 1.0）｜ 仅用于教学演示，不构成规划/测绘依据',
            color='#94a3b8', fontsize=8.8)
    return du.save_fig(fig, OUT / 'parks_count.png', dpi=160)


def wrap_cn(text: str, width: int) -> str:
    lines = []
    while len(text) > width:
        lines.append(text[:width])
        text = text[width:]
    lines.append(text)
    return '\n'.join(lines)


def make_learning_map(plan: list[dict]) -> Path:
    fig, ax = plt.subplots(figsize=(16.0, 7.8))
    ax.set_xlim(0, 4)
    ax.set_ylim(0, 2)
    ax.axis('off')
    colors = ['#0ea5e9', '#14b8a6', '#22c55e', '#eab308', '#f97316', '#ef4444', '#a855f7', '#6366f1']
    for i, row in enumerate(plan):
        col, r = i % 4, 1 - i // 4
        x0, y0 = col * 1.0 + 0.025, r * 1.0 + 0.045
        w, h = 0.95, 0.90
        ax.add_patch(FancyBboxPatch((x0, y0), w, h, boxstyle='round,pad=0.008,rounding_size=0.035',
                                    facecolor='#0f172a', edgecolor=colors[i], linewidth=2.0))
        ax.text(x0 + 0.045, y0 + h - 0.075, f'第 {row["week"]} 周  ·  {row["hours"]} 小时', color=colors[i], fontsize=9.2, fontweight='bold')
        ax.text(x0 + 0.045, y0 + h - 0.20, row['module'], color='#f8fafc', fontsize=12.5, fontweight='bold')
        ax.text(x0 + 0.045, y0 + h - 0.29, wrap_cn('学：' + row['learn'], 25), color='#cbd5e1', fontsize=8.2, va='top', linespacing=1.45)
        ax.text(x0 + 0.045, y0 + 0.13, wrap_cn('交付：' + row['deliverable'], 23), color='#fde68a', fontsize=8.8, fontweight='bold', va='bottom', linespacing=1.35)
    fig.suptitle('1-01｜8 周 GIS 学习地图：每学一个模块，留下一个能拿给别人看的作品', fontsize=15, fontweight='bold', x=0.015, ha='left')
    du.add_figure_note(fig, '课程路线参考：第一季 1-01～1-25、第二季 2-01～2-25；计划为教学建议，可按个人基础调整投入时间。', y=-0.01)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return du.save_fig(fig, OUT / 'learning_map.png')


def main() -> int:
    print('[1/6] 步骤 1：确认环境')
    env = {
        'gdal': run_version(['gdalinfo', '--version']),
        'ogr': run_version(['ogrinfo', '--version']),
        'python': sys.version.split()[0],
        'geopandas': gpd.__version__,
        'pandas': pd.__version__,
    }
    print(json.dumps(env, ensure_ascii=False))

    print('[2/6] 步骤 2–3：读取 Natural Earth 与成都 OSM 图层')
    ne_path = du.data_path('01_全球底图', 'natural_earth_110m.gpkg')
    osm_path = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
    ne_rows, ne = summarize_layers(ne_path, 'natural_earth_110m.gpkg')
    osm_rows, osm = summarize_layers(osm_path, 'chengdu_osm.gpkg')
    # 主要道路独立存于 GeoJSON（2,081 条），用于右图底图；不改变六图层核对口径
    osm['roads_major'] = gpd.read_file(du.data_path('02_城市OSM', 'roads_major.geojson'))
    du.check(len(osm['roads_major']) == 2081, '主要道路 roads_major = 2,081 条')
    ne_counts = {r['layer']: r['features'] for r in ne_rows}
    osm_counts = {r['layer']: r['features'] for r in osm_rows}
    print('Natural Earth:', ne_counts)
    print('Chengdu OSM:', osm_counts)
    du.check(ne_counts == {'land': 127, 'places': 243, 'rivers': 13, 'lakes': 24}, 'Natural Earth 四图层要素数 = 127/243/13/24')
    du.check(osm_counts == {'roads': 7685, 'parks': 352, 'pois': 6942, 'water': 160, 'hospitals': 129, 'universities': 37},
             '成都 OSM 六图层要素数 = 7685/352/6942/160/129/37')
    du.check(all(r['crs'] == 'EPSG:4326' for r in ne_rows + osm_rows), '全部图层 CRS 为 EPSG:4326')

    print('[3/6] 步骤 4：核对“352 不等于成都公园总数”')
    parks = osm['parks']
    parks['area_m2_num'] = pd.to_numeric(parks['area_m2'], errors='coerce')
    named_mask = parks['name'].notna() & (parks['name'].astype(str).str.strip() != '')
    named = parks[named_mask]
    max_row = parks.loc[parks['area_m2_num'].idxmax()]
    stats = {
        'features': int(len(parks)),
        'crs': str(parks.crs),
        'named': int(named_mask.sum()),
        'unnamed': int((~named_mask).sum()),
        'area_all_ha': float(parks['area_m2_num'].sum() / 10000.0),
        'area_named_ha': float(named['area_m2_num'].sum() / 10000.0),
        'max_area_m2': float(max_row['area_m2_num']),
        'max_area_ha': float(max_row['area_m2_num'] / 10000.0),
        'max_area_name': str(max_row['name']),
        'bounds': [round(float(v), 6) for v in parks.total_bounds],
    }
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    du.check(stats['features'] == 352 and stats['named'] == 135, 'parks 共 352 个面，其中 135 个有名称')
    du.check(abs(stats['area_all_ha'] - 1344.49) < 0.05, '全部 parks 面积合计约 1,344.49 公顷')
    du.check(abs(stats['area_named_ha'] - 993.03) < 0.05, '命名 parks 面积合计约 993.03 公顷')
    du.check(abs(stats['max_area_m2'] - 1503010.4) < 2.0, '最大公园面积约 1,503,010.4 m²（凤凰山公园）')

    print('[4/6] 步骤 5（降级）：生成真实数据总览图与作业截图卡')
    map_path = make_overview_map(ne, osm, parks)
    card_path = make_parks_count_card(stats)

    print('[5/6] 作业：8 题自测 + 8 周学习计划')
    plan = [
        {'week': 1, 'module': '空间数据基础', 'learn': '矢量/栅格、坐标系、专题制图（1-01～1-05）', 'deliverable': '成都公园专题图 + 数据体检表', 'hours': 8},
        {'week': 2, 'module': '数据获取与质量', 'learn': 'OSM/遥感/DEM/点云/控制点与质检（1-03、1-13、1-16～1-19）', 'deliverable': '矢量质检报告 + 数据交付包', 'hours': 10},
        {'week': 3, 'module': '空间分析', 'learn': '缓冲、叠置、空间连接、PostGIS/DuckDB（1-06、1-07、1-14）', 'deliverable': '公园 1 km 可达性分析 + 5 条空间 SQL', 'hours': 10},
        {'week': 4, 'module': '遥感分析', 'learn': 'NDVI、三指数、分类与时序变化（1-04、1-20～1-24）', 'deliverable': '成都 NDVI 图 + 分类精度报告', 'hours': 10},
        {'week': 5, 'module': '统计与建模', 'learn': '空间自相关、回归、ML 与空间交叉验证（1-09、2-06～2-12）', 'deliverable': '空间自相关报告 + 随机/空间 CV 对比', 'hours': 10},
        {'week': 6, 'module': '工程与交付', 'learn': '数据工程、COG/STAC、可重跑流水线（1-13、1-15、2-01）', 'deliverable': '可重跑 pipeline + COG/STAC item', 'hours': 8},
        {'week': 7, 'module': 'WebGIS 与服务', 'learn': 'GeoServer、MapLibre、空间 API 与运维（1-11、1-12、2-16～2-22）', 'deliverable': '最小 WebGIS + 空间 API 测试', 'hours': 10},
        {'week': 8, 'module': '三维与行业项目', 'learn': 'LiDAR/无人机/3D Tiles、行业案例、作品集（2-23～2-25）', 'deliverable': '3D demo + 行业小报告 + 作品集', 'hours': 10},
    ]
    learning_png = make_learning_map(plan)

    quiz = [
        ('GIS 的全称是什么？', 'Geographic Information System（地理信息系统）：处理带位置数据的完整工作流，而不只是“做地图的软件”。'),
        ('经纬度的单位是什么？', '度（°），是角度单位，不是米；经度约 -180°～180°，纬度约 -90°～90°。米制距离/缓冲需投影到合适的米制 CRS 或用测地线计算。'),
        ('矢量和栅格有什么区别？', '矢量用点/线/面坐标表达离散对象（道路、公园、医院），属性存字段；栅格用规则像元网格表达连续场（高程、影像、NDVI）。'),
        ('EPSG:4326 是什么？', 'WGS 84 地理坐标系，单位是度（经纬度），不是米制投影坐标系；不能直接在它上面做 1000 米缓冲。'),
        ('图层和要素有什么区别？', '图层是一类同主题空间数据的集合（如 parks 图层）；要素是图层中的一条记录（如一个公园面）。352 是要素数，不是公园名称数。'),
        ('拿到数据先看什么？', '先看来源与许可、CRS/坐标范围、字段与类型、要素数与完整性/几何质量、采集时间与口径；再决定能不能用、怎么用。'),
        ('AI 给的结果要不要验证？', '要。AI 可以写命令、解释报错、搭脚手架，但口径、数字和结论必须回到原始数据、独立命令或计算复核，并由人负责。'),
        ('你希望 8 周后做出什么作品？', '示例目标：完成一份可复现的《成都公园 1 km 可达性分析》，含地图、指标表、口径说明、脚本与 AI 审计；可替换成自己的选题。'),
    ]
    self_test_md = [
        '# 1-01 开篇自测与 8 周学习计划',
        '',
        '> 本文件由 `示例/第一季/1-01/run.py` 生成，对应视频文案“作业与验收”。可直接作为 `homework/1-01/开篇自测与学习计划.md` 的答题底稿。',
        '',
        '## 一、开篇自测 8 题（含参考答案）',
        '',
        '| 题号 | 题目 | 参考答案 |',
        '|---|---|---|',
    ]
    for i, (q, a) in enumerate(quiz, 1):
        self_test_md.append(f'| {i} | {q} | {a} |')
    self_test_md += [
        '',
        '## 二、8 周学习计划',
        '',
        '| 周次 | 模块 | 学什么 | 可验收产物 | 预计投入 |',
        '|---|---|---|---|---:|',
    ]
    for row in plan:
        self_test_md.append(f'| 第 {row["week"]} 周 | {row["module"]} | {row["learn"]} | {row["deliverable"]} | {row["hours"]} 小时 |')
    total_hours = sum(r['hours'] for r in plan)
    self_test_md += [
        '',
        f'- 合计预计投入：**{total_hours} 小时**（约 8 周 × 每周 8–10 小时，可按基础调整）。',
        '- 学习方式：作品驱动；每周产物都放到自己的仓库/作业目录，保留数据来源、许可与复现命令。',
        '',
        '## 三、口径说明（截图旁的一句话）',
        '',
        f'> 在 2026-12-27 的成都 OpenStreetMap 快照里，`parks` 图层共有 {stats["features"]} 个面要素，其中 {stats["named"]} 个有名称；这不等于成都市公园总数，也不等于官方公园名录口径。',
        '',
        f'- 面积口径（按字段 `area_m2`）：全部 352 面合计约 {stats["area_all_ha"]:.2f} 公顷；135 个命名面合计约 {stats["area_named_ha"]:.2f} 公顷；最大面为{stats["max_area_name"]}（约 {stats["max_area_ha"]:.2f} 公顷）。',
        '- 口径三要素：数据来源（2026-12-27 成都 OSM 快照）、筛选条件（`parks` 图层、是否 `name` 非空）、统计时间（快照日期）。',
        '',
        '## 四、加餐：把“奶茶店选址”翻译成 GIS 四栏任务',
        '',
        '| 问题 | 数据 | 操作 | 验证 |',
        '|---|---|---|---|',
        '| 在成都某商圈 500 m 内，哪里适合开一家奶茶店？ | 候选铺位/道路、现有奶茶店 POI、学校/商场/地铁站 POI、人口或客流（若有）、行政区边界 | 投影到 EPSG:32648 → 候选点缓冲 500 m → 统计覆盖的奶茶店/学校/地铁站数量与竞争密度 → 打分排序 | 换 300 m/800 m 看排序是否稳定；检查 POI 缺失与重复；地图抽查前 5 个候选点；写清数据日期与口径 |',
        '',
        '## 五、自检命令与验收对照',
        '',
        '```powershell',
        'ogrinfo -ro -so 数据\\02_城市OSM\\chengdu_osm.gpkg parks | Select-String "Feature Count"',
        'python -c "import geopandas as gpd; g=gpd.read_file(\'数据/02_城市OSM/chengdu_osm.gpkg\', layer=\'parks\'); print(\'features=\', len(g), \'crs=\', g.crs, \'named=\', int(g[\'name\'].notna().sum()))"',
        '```',
        '',
        '- 期望：`Feature Count: 352`；`features= 352 crs= EPSG:4326 named= 135`。',
        '- 作业提交物：`homework/1-01/开篇自测与学习计划.md` + `homework/1-01/parks_count.png`（可复制本示例 `outputs/parks_count.png` 作为截图卡底稿，或运行本集命令后自行截终端）。',
        '- 验收清单：8 题全部作答；计划恰好 8 周且每周有可验收产物与预计投入；截图能看清 352 或 135；能用一句话说明 352 的口径与限制。',
        '',
        '> 数据许可：© OpenStreetMap contributors（ODbL 1.0）；Natural Earth（公有领域）。仅用于教学演示。',
        '',
    ]
    plan_path = du.write_text(OUT / 'self_test_and_plan.md', '\n'.join(self_test_md))

    print('[6/6] 写出汇总与元数据')
    layer_rows = ne_rows + osm_rows
    layer_csv = du.write_csv(OUT / 'layer_summary.csv', layer_rows)
    parks_rows = []
    for idx, r in parks.iterrows():
        parks_rows.append({
            'osm_id': r.get('osm_id', ''), 'name': r.get('name', ''), 'leisure': r.get('leisure', ''),
            'area_m2': round(float(r['area_m2_num']), 2), 'named': bool(named_mask.loc[idx]),
        })
    parks_csv = du.write_csv(OUT / 'parks_stats.csv', parks_rows)

    summary = {
        'episode': '1-01',
        'title': 'GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线',
        'environment': env,
        'natural_earth': {'path': '数据/01_全球底图/natural_earth_110m.gpkg', 'crs': 'EPSG:4326', 'layers': ne_counts},
        'chengdu_osm': {'path': '数据/02_城市OSM/chengdu_osm.gpkg', 'crs': 'EPSG:4326', 'layers': osm_counts},
        'parks_audit': stats,
        'learning_plan': {'weeks': len(plan), 'total_hours': total_hours, 'modules': [p['module'] for p in plan]},
        'self_test_questions': len(quiz),
        'checks': {
            'natural_earth_counts': True,
            'osm_counts': True,
            'all_epsg4326': True,
            'parks_352_named_135': True,
            'area_all_ha': round(stats['area_all_ha'], 2),
            'area_named_ha': round(stats['area_named_ha'], 2),
            'max_park': f'{stats["max_area_name"]} {stats["max_area_ha"]:.2f} ha',
        },
        'external_notes': {
            'GeoLibre': '本机 E_NOT_CONNECTED（未连接工作台），步骤 5 以本地真实数据静态图 overview_map.png 降级；实时工作台需按环境前提预演。',
        },
        'outputs': ['outputs/summary.json', 'outputs/overview_map.png', 'outputs/parks_count.png', 'outputs/learning_map.png',
                    'outputs/layer_summary.csv', 'outputs/parks_stats.csv', 'outputs/self_test_and_plan.md'],
    }
    summary_path = du.write_json(OUT / 'summary.json', summary)

    meta = {
        'episode': '1-01',
        'season': '第一季',
        'title': 'GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线',
        'summary': '用 ogrinfo/Python 核对 Natural Earth 四图层与成都 OSM 六图层，讲清 352 个公园面 ≠ 全市公园总数，并产出 8 周学习地图、8 题自测与作业截图卡。',
        'kind': ['data-audit', 'map', 'report'],
        'entry': 'run.py',
        'run_command': 'python 示例/第一季/1-01/run.py',
        'outputs': summary['outputs'],
        'data_used': [
            '数据/01_全球底图/natural_earth_110m.gpkg',
            '数据/02_城市OSM/chengdu_osm.gpkg',
            '数据/02_城市OSM/parks.geojson',
            '数据/02_城市OSM/roads_major.geojson',
        ],
        'license': [
            '© OpenStreetMap contributors（ODbL 1.0，2026-12-27 快照）',
            'Natural Earth 110m（公有领域）',
        ],
        'prerequisites': ['Python 3.12', 'GDAL 3.13+（ogrinfo/gdalinfo）', 'geopandas 1.2+', 'matplotlib 3.11+'],
        'unverified_external': ['GeoLibre 实时工作台（本机未连接，步骤 5 已用本地静态图降级；需预演）'],
        'steps_covered': [
            '步骤 1：确认环境',
            '步骤 2：列出 Natural Earth 图层与要素数',
            '步骤 3：读取成都 OSM 并核对 6 个图层',
            '步骤 4：用 Python 核对“352 不等于成都公园总数”',
            '步骤 5（环境前提，需预演）：GeoLibre 实时地图（降级为本地静态图）',
        ],
        'verified': True,
    }
    du.write_json(HERE / 'meta.json', meta)
    print(f'DONE 1-01: outputs={len(summary["outputs"])} files, map={map_path.name}, card={card_path.name}, plan={plan_path.name}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
