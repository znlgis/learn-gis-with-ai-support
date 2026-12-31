# -*- coding: utf-8 -*-
"""1-05 地图不是越花越好：专题制图与误导地图｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-05/run.py

本机实测步骤 1–4（Python/geopandas/matplotlib 出图）；
步骤 5（GeoLibre / QGIS 交互出图）为环境前提下选做，提供 config/qgis_styling.md。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from matplotlib.patches import Patch, Rectangle
from matplotlib.lines import Line2D

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')
GPKG = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
ROADS_MAJOR = REPO_ROOT / '数据/02_城市OSM/roads_major.geojson'
TO_UTM = 32648
SNAPSHOT = '2026-12-27 OSM 快照'


def classify_counts(ha: pd.Series, breaks: list[float]) -> list[int]:
    a = ha.to_numpy()
    return [int(((a >= breaks[i]) & (a < breaks[i + 1])).sum()) for i in range(len(breaks) - 1)]


def class_labels(breaks: list[float]) -> list[str]:
    labs = []
    for i in range(len(breaks) - 1):
        lo, hi = breaks[i], breaks[i + 1]
        if i == 0:
            labs.append(f'{lo:.2f}–{hi:.2f} ha')
        else:
            labs.append(f'{lo:.2f}–{hi:.2f} ha')
    return labs


def add_map_frame(ax, gdf_utm, roads_utm, title, subtitle, font, lut, labels, legend_title, scale_km=10):
    xmin, ymin, xmax, ymax = gdf_utm.total_bounds
    pad_x = (xmax - xmin) * 0.04
    pad_y = (ymax - ymin) * 0.05
    xmin, xmax = xmin - pad_x, xmax + pad_x
    ymin, ymax = ymin - pad_y, ymax + pad_y
    # 道路底图
    if roads_utm is not None and len(roads_utm):
        roads_utm.plot(ax=ax, color='#cbd5e1', linewidth=0.35, zorder=1)
    # 分级公园
    for level, color in lut.items():
        sub = gdf_utm[gdf_utm['class_idx'] == level]
        if len(sub):
            sub.plot(ax=ax, color=color, edgecolor='#334155', linewidth=0.25, zorder=3)
    ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax)
    ax.set_aspect('equal')
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(True); sp.set_color('#94a3b8'); sp.set_linewidth(0.8)
    ax.set_title(title, fontsize=12, fontweight='bold', pad=24)
    ax.text(0.0, 1.018, subtitle, transform=ax.transAxes, fontsize=8.0, color='#475569', va='bottom')
    ax.set_xlabel(''); ax.set_ylabel('')
    # 指北针
    ax.annotate('N', xy=(0.965, 0.94), xytext=(0.965, 0.84), xycoords='axes fraction',
                arrowprops=dict(arrowstyle='-|>', color='#111827', lw=1.6, mutation_scale=13),
                ha='center', va='center', fontsize=10, fontweight='bold', color='#111827', zorder=10)
    # 比例尺（10 km）
    x0 = xmin + (xmax - xmin) * 0.06
    y0 = ymin + (ymax - ymin) * 0.06
    bar = scale_km * 1000.0
    # 用 0.5 段交替更易读
    ax.add_patch(Rectangle((x0, y0), bar / 2, (ymax - ymin) * 0.012, facecolor='#111827', edgecolor='#111827', lw=0.6, zorder=10))
    ax.add_patch(Rectangle((x0 + bar / 2, y0), bar / 2, (ymax - ymin) * 0.012, facecolor='white', edgecolor='#111827', lw=0.6, zorder=10))
    ax.text(x0, y0 + (ymax - ymin) * 0.022, '0', fontsize=7, ha='center', va='bottom', zorder=10)
    ax.text(x0 + bar / 2, y0 + (ymax - ymin) * 0.022, f'{scale_km/2:.0f}', fontsize=7, ha='center', va='bottom', zorder=10)
    ax.text(x0 + bar, y0 + (ymax - ymin) * 0.022, f'{scale_km} km', fontsize=7, ha='center', va='bottom', zorder=10)
    # 图例
    handles = [Patch(facecolor=lut[i], edgecolor='#334155', lw=0.3, label=labels[i]) for i in range(len(labels))]
    leg = ax.legend(handles=handles, title=legend_title, loc='lower right', fontsize=7.6, title_fontsize=8.2,
                    framealpha=0.94, edgecolor='#cbd5e1')
    leg.get_frame().set_linewidth(0.6)
    return ax


def main() -> int:
    print('=' * 72)
    print('1-05 专题制图｜135 个命名公园：面积重算 + 三种分级 + 三张地图 + 误导自查')
    print('=' * 72)
    plt, font = du.setup_matplotlib()

    # ---------- 步骤 1：核对公园图层与命名口径 ----------
    print('[步骤 1] 核对公园图层与命名口径 ...')
    parks = gpd.read_file(GPKG, layer='parks')
    named = parks[parks['name'].notna()].copy()
    unnamed_n = int(parks['name'].isna().sum())
    naming = {
        'total_features': int(len(parks)),
        'named_features': int(len(named)),
        'unnamed_features': unnamed_n,
        'crs': 'EPSG:4326',
        'area_field_ha_max': round(float(named['area_m2'].astype(float).max()) / 10000, 1),
        'area_field_ha_second': round(float(named['area_m2'].astype(float).nlargest(2).iloc[1]) / 10000, 1),
        'note': '352 是成都 OSM 片区内 parks 图层全部面（含 217 个无 name 面），不是成都市官方公园总数；本集专题图只用其中 135 个有 name 的面。',
    }
    du.write_json(OUT / 'parks_naming_audit.json', naming)
    du.check(len(parks) == 352 and len(named) == 135 and unnamed_n == 217,
             '总面数 352，有 name 135，无 name 217')
    du.check(naming['area_field_ha_max'] == 150.3 and naming['area_field_ha_second'] == 112.6,
             '字段面积最大约 150.3 ha、第二大 112.6 ha')
    print(f"  total=352, named=135, unnamed=217；字段最大 {naming['area_field_ha_max']} ha")

    # ---------- 步骤 2：投影到 EPSG:32648 并重算面积 ----------
    print('[步骤 2] 投影到 EPSG:32648 并按几何重算面积 ...')
    named_utm = named.to_crs(TO_UTM).copy()
    named_utm['ha'] = named_utm.geometry.area / 10000.0
    named_utm['area_m2_field'] = named_utm['area_m2'].astype(float)
    ha = named_utm['ha']
    q = ha.quantile([0, 0.25, 0.5, 0.75, 1.0]).tolist()
    area_stats = {
        'n': int(len(named_utm)),
        'total_ha': round(float(ha.sum()), 1),
        'mean_ha': round(float(ha.mean()), 2),
        'median_ha': round(float(ha.median()), 2),
        'max_ha': round(float(ha.max()), 1),
        'min_ha': round(float(ha.min()), 2),
        'quantile_breaks_raw': [round(float(x), 4) for x in q],
        'quantile_breaks_display': [round(float(x), 2) for x in q],
        'top1': named_utm.loc[ha.idxmax(), 'name'],
        'top2': named_utm.loc[ha.nlargest(2).index[1], 'name'],
        'top2_share_pct': round(float(ha.nlargest(2).sum() / ha.sum() * 100), 1),
        'max_abs_diff_field_vs_geom_ha': round(float((named_utm['area_m2_field'] / 10000 - ha).abs().max()), 6),
        'note': '面积在 EPSG:32648 下按几何重算；与 area_m2 字段相差均值约 2.6e-6 ha，属浮点/取整误差。',
    }
    du.check(area_stats['total_ha'] == 993.0 and area_stats['mean_ha'] == 7.36 and area_stats['median_ha'] == 2.98
             and area_stats['max_ha'] == 150.3 and area_stats['min_ha'] == 0.12,
             'n=135, total=993.0, mean=7.36, median=2.98, max=150.3, min=0.12 ha')
    du.check(area_stats['top2_share_pct'] == 26.5, '前两名（凤凰山公园 150.3 ha、百仁城市文化公园 112.6 ha）占命名公园总面积 26.5%')
    du.check([round(x, 2) for x in q] == [0.12, 0.54, 2.98, 7.54, 150.3],
             '分位数断点显示值 [0.12, 0.54, 2.98, 7.54, 150.3]')
    print(f"  n=135 total={area_stats['total_ha']} mean={area_stats['mean_ha']} median={area_stats['median_ha']} "
          f"max={area_stats['max_ha']} min={area_stats['min_ha']} top2_share={area_stats['top2_share_pct']}%")

    # ---------- 步骤 3：三种分级数量核对 ----------
    print('[步骤 3] 三种分级数量核对 ...')
    eq_breaks = [0.0, 37.58, 75.15, 112.73, 150.31]
    qb = [q[0] - 1e-9, q[1], q[2], q[3], q[4] + 1e-9]
    custom_breaks = [0.0, 1.0, 5.0, 15.0, 50.0, 160.0]
    eq_counts = classify_counts(ha, eq_breaks)
    q_counts = classify_counts(ha, qb)
    custom_counts = classify_counts(ha, custom_breaks)
    du.check(eq_counts == [132, 1, 1, 1], f'等间隔 0–37.58–75.15–112.73–150.31 -> 132/1/1/1（实测 {eq_counts}）')
    du.check(q_counts == [34, 33, 34, 34], f'分位数精确断点 -> 34/33/34/34（实测 {q_counts}）')
    du.check(custom_counts == [41, 45, 36, 11, 2], f'自定义 0/1/5/15/50/160 -> 41/45/36/11/2（实测 {custom_counts}）')
    print(f"  equal={eq_counts} quantile={q_counts} custom={custom_counts}")

    # 给每个要素写分级标签并输出面积表
    named_utm['class_equal'] = pd.cut(ha, bins=eq_breaks, right=False, labels=['0–37.58', '37.58–75.15', '75.15–112.73', '112.73–150.31'])
    named_utm['class_quantile'] = pd.cut(ha, bins=qb, right=False, labels=['Q1 最小25%', 'Q2', 'Q3', 'Q4 最大25%'])
    named_utm['class_custom'] = pd.cut(ha, bins=custom_breaks, right=False, labels=['<1 ha', '1–5 ha', '5–15 ha', '15–50 ha', '≥50 ha'])
    area_table = named_utm[['name', 'osm_id', 'area_m2_field', 'ha', 'class_equal', 'class_quantile', 'class_custom']].copy()
    area_table['area_m2_field'] = area_table['area_m2_field'].round(1)
    area_table['ha'] = area_table['ha'].round(3)
    area_table = area_table.sort_values('ha', ascending=False)
    area_table.to_csv(OUT / 'parks_named_area.csv', index=False, encoding='utf-8-sig')

    class_rows = []
    for method, breaks, counts in [('equal_interval', eq_breaks, eq_counts), ('quantile', [round(float(x), 4) for x in q], q_counts),
                                   ('custom', custom_breaks, custom_counts)]:
        for i, cnt in enumerate(counts):
            class_rows.append({
                'method': method,
                'class_index': i + 1,
                'lower_ha': round(float(breaks[i]), 4),
                'upper_ha': round(float(breaks[i + 1]), 4),
                'upper_inclusive': method != 'custom',
                'count': cnt,
                'pct_of_named': round(cnt / 135 * 100, 1),
            })
    pd.DataFrame(class_rows).to_csv(OUT / 'classification_counts.csv', index=False, encoding='utf-8-sig')
    du.check(sum(eq_counts) == sum(q_counts) == sum(custom_counts) == 135, '三种分级各类数量之和均为 135')

    # ---------- 步骤 4：出图与图面要素 ----------
    print('[步骤 4] 绘制三张专题图 + 分级对比图 + 面积分布图 ...')
    roads = gpd.read_file(ROADS_MAJOR).to_crs(TO_UTM)
    # 为节省绘制与体积，仅保留研究区周边道路（实际都在附近）
    minx, miny, maxx, maxy = named_utm.total_bounds
    roads_clip = roads.cx[minx - 3000:maxx + 3000, miny - 3000:maxy + 3000]

    palettes = {
        'equal_interval': ['#f7fbff', '#c6dbef', '#6baed6', '#08306b'],  # 顺序蓝，浅→深
        'quantile': ['#fff7bc', '#fec44f', '#d95f0e', '#7f2704'],         # 顺序橙棕
        'custom': ['#f7fcb9', '#addd8e', '#78c679', '#31a354', '#006837'],  # 顺序绿
    }
    maps = [
        ('equal_interval', 'equal_interval', '等间隔分级（Equal Interval）', '等间隔 0–37.58–75.15–112.73–150.31 ha → 132 / 1 / 1 / 1',
         eq_breaks, eq_counts, 'parks_equal_interval.png', '面积分级（公顷；右开区间）'),
        ('quantile', 'quantile', '分位数分级（Quantile）', '四分位断点 0.12 / 0.54 / 2.98 / 7.54 / 150.30 ha → 34 / 33 / 34 / 34',
         [round(float(x), 4) for x in q], q_counts, 'parks_quantile.png', '面积分级（公顷；四分位，右开）'),
        ('custom', 'custom', '自定义分级（Custom）', '断点 0 / 1 / 5 / 15 / 50 / 160 ha → 41 / 45 / 36 / 11 / 2',
         custom_breaks, custom_counts, 'parks_custom.png', '面积分级（公顷；右开区间）'),
    ]
    map_files = []
    for method, col, title, subtitle, breaks, counts, fname, leg_title in maps:
        gdf_plot = named_utm.copy()
        labels = class_labels(breaks)
        gdf_plot['class_idx'] = np.searchsorted(breaks[1:-1], gdf_plot['ha'].to_numpy(), side='right')
        lut = {i: palettes[method][i] for i in range(len(labels))}
        fig, ax = plt.subplots(figsize=(7.6, 8.4))
        add_map_frame(ax, gdf_plot, roads_clip, title, subtitle, font, lut, labels, leg_title)
        fig.text(0.012, 0.012,
                 f'1-05 专题制图示例｜{title}：{SNAPSHOT} 成都 OSM parks 中 135 个有 name 的面（不含 217 个未命名面，非全市公园总数）；'
                 '面积为 EPSG:32648 重算。\n数据：© OpenStreetMap contributors（ODbL 1.0）；道路底图 roads_major（2081 条中研究区范围）。仅教学演示。',
                 fontsize=7.2, color='#475569', va='bottom')
        fig.subplots_adjust(left=0.03, right=0.97, top=0.865, bottom=0.095)
        fig.suptitle('成都 OSM 公园面积专题图（135 个命名面）', fontsize=14, fontweight='bold', y=0.985)
        fig.savefig(OUT / fname, dpi=130, bbox_inches='tight', facecolor='white')
        plt.close(fig)
        map_files.append(fname)

    # 分级对比图：三方法各类数量（条形） + 分级断点说明
    fig2, axes2 = plt.subplots(1, 3, figsize=(12.8, 4.4), gridspec_kw={'width_ratios': [1, 1, 1.25]})
    methods_info = [
        ('等间隔', eq_breaks, eq_counts, palettes['equal_interval']),
        ('分位数', [round(float(x), 4) for x in q], q_counts, palettes['quantile']),
        ('自定义', custom_breaks, custom_counts, palettes['custom']),
    ]
    for ax, (mname, br, cnts, pal) in zip(axes2[:2], methods_info[:2] + [methods_info[2]] if False else methods_info):
        pass
    # 简单逐列画
    for ax, (mname, br, cnts, pal) in zip([axes2[0], axes2[1]], [methods_info[0], methods_info[1]]):
        idx = np.arange(len(cnts))
        colors = [pal[min(i, len(pal) - 1)] for i in idx]
        bars = ax.bar(idx, cnts, color=colors, edgecolor='#334155', lw=0.6)
        for bar, c in zip(bars, cnts):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2, str(c), ha='center', va='bottom', fontsize=8.5)
        ax.set_xticks(idx)
        ax.set_xticklabels([f'第{i+1}类' for i in idx], fontsize=8)
        ax.set_ylim(0, 150)
        ax.set_ylabel('公园数量（个）')
        ax.set_title(f'{mname}分级：' + '/'.join(map(str, cnts)), fontsize=10.5)
        ax.grid(axis='y', alpha=0.25, ls=':')
    # 第三列：自定义分级（5 类）作为数量均衡的推荐方案
    ax = axes2[2]
    mname, br, cnts, pal = methods_info[2]
    idx = np.arange(len(cnts))
    bars = ax.bar(idx, cnts, color=[pal[i] for i in idx], edgecolor='#334155', lw=0.6)
    for bar, c in zip(bars, cnts):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2, str(c), ha='center', va='bottom', fontsize=8.5)
    ax.set_xticks(idx)
    ax.set_xticklabels(['<1', '1–5', '5–15', '15–50', '≥50'], fontsize=8)
    ax.set_ylim(0, 150); ax.set_ylabel('公园数量（个）')
    ax.set_title('自定义分级（推荐）：' + '/'.join(map(str, cnts)), fontsize=10.5)
    ax.grid(axis='y', alpha=0.25, ls=':')
    fig2.suptitle('1-05 三种分级方法数量对比：等间隔被极端值主导，分位数/自定义更均衡', fontsize=12.5, fontweight='bold')
    fig2.tight_layout(rect=(0, 0.04, 1, 0.93))
    du.add_figure_note(fig2, '数据：成都 OSM parks（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照），135 个有 name 面，EPSG:32648 重算面积。仅教学演示。',
                       y=0.006, fontsize=7.6)
    du.save_fig(fig2, OUT / 'classification_comparison.png', dpi=140)

    # 面积分布图：直方图 + 三个最大公园 + 分位标记
    fig3, ax3 = plt.subplots(figsize=(9.6, 4.8))
    bins = np.arange(0, 160, 5)
    ax3.hist(ha, bins=bins, color='#60a5fa', edgecolor='white', lw=0.6)
    ax3.set_yscale('log')
    ax3.set_xlabel('公园面积（公顷，EPSG:32648 重算）'); ax3.set_ylabel('公园数量（对数刻度）')
    ax3.set_title('135 个命名公园面积分布高度右偏：中位数 2.98 ha，最大 150.3 ha', fontsize=11.5)
    ax3.grid(axis='y', alpha=0.25, ls=':')
    for val, lab, color, yfrac in [(2.98, '中位数 2.98 ha', '#1d4ed8', 0.78), (7.54, 'Q3 7.54 ha', '#0f766e', 0.58),
                                   (37.58, '等间隔第 1 断点 37.58 ha', '#b45309', 0.68)]:
        ax3.axvline(val, color=color, ls='--', lw=1.1)
        ax3.text(val + 2.0, ax3.get_ylim()[1] * yfrac, lab, rotation=0, fontsize=7.5, color=color)
    top = named_utm.nlargest(3, 'ha')
    for _, r in top.iterrows():
        ax3.annotate(f"{r['name']}\n{r['ha']:.1f} ha", xy=(r['ha'], 1), xytext=(r['ha'] - 30 if r['ha'] > 100 else r['ha'] + 2, 12),
                     fontsize=7.4, color='#111827', arrowprops=dict(arrowstyle='->', color='#475569', lw=0.8))
    ax3.text(0.98, 0.96, '前两名（150.3 + 112.6 ha）占命名公园总面积 26.5%\n→ 等间隔分级下 132 个公园挤在第一类', transform=ax3.transAxes,
             ha='right', va='top', fontsize=8, color='#374151', bbox=dict(boxstyle='round,pad=0.35', facecolor='#f8fafc', edgecolor='#cbd5e1'))
    fig3.tight_layout(rect=(0, 0.04, 1, 1))
    du.add_figure_note(fig3, '数据：成都 OSM parks 中 135 个有 name 面（© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照）；面积 EPSG:32648 重算。仅教学演示。',
                       y=0.006, fontsize=7.6)
    du.save_fig(fig3, OUT / 'area_distribution.png', dpi=140)

    # ---------- 制图说明与 5 条自我批评（作业支撑） ----------
    notes = f'''# 1-05 制图说明与自我批评（由 run.py 实测生成）

## 1. 图注与口径

- 主题：成都 OSM 公园面积专题图（三种分级对照）。
- 对象：{SNAPSHOT} 成都 OSM par~parks~ 图层中 135 个有 name 的面；另有 217 个无 name 面未入图，非成都市官方公园总数。
- 投影与面积：EPSG:32648（WGS 84 / UTM 48N）下按几何重算；面积合计 993.0 ha，均值 7.36 ha，中位 2.98 ha，最大 150.3 ha（凤凰山公园），第二 112.6 ha（百仁城市文化公园），最小 0.12 ha。
- 分级断点与数量：
  - 等间隔 [0, 37.58, 75.15, 112.73, 150.31] ha（右开，最大 150.301 落入最后一类）→ 132 / 1 / 1 / 1；
  - 分位数精确断点 [0.1175, 0.5447, 2.9775, 7.5379, 150.301] ha → 34 / 33 / 34 / 34；
  - 自定义 [0, 1, 5, 15, 50, 160] ha → 41 / 45 / 36 / 11 / 2。
- 图面要素：标题、口径副标题、分级图例（单位 ha）、10 km 比例尺、指北针、道路底图、数据来源与日期、制作边界（EPSG:32648）。
- 数据：© OpenStreetMap contributors，ODbL 1.0；道路底图 roads_major。

## 2. 五条自我批评（覆盖分级、色带、口径、坐标/面积、读者误读）

1. **分级（等间隔误导）**：等间隔把 150.3 ha 的极端值线性摊到 0–150.31，132 个公园（97.8%）全落在第一类，图上几乎同色、只剩两三个深色点。读者会以为“成都公园大小差不多”，且真实的分级差异被掩盖；改用自定义 0/1/5/15/50/160 ha 或分位数才能看出层级。等间隔图保留作为反例，不应作为主图。
2. **色带**：早期容易用彩虹色或红绿对比，色盲读者无法区分、且颜色顺序不直观。本示例统一改用单色顺序色带（蓝/橙棕/绿，浅→深），同一张图内的深浅直接对应面积大小；不同图之间不交叉比较颜色。
3. **口径（352 vs 135）**：原始 parks 有 352 个面，其中 217 个没有 name。如果直接把 352 个都画进“成都公园专题图”并在标题写“成都公园”，会把未命名绿地/边界碎片混入统计，误导读者以为这就是全市公园。本示例明确标题和副标题写“135 个有 name 面（不含 217 个未命名面）”，不把 993.0 ha 当全市公园面积。
4. **坐标与面积**：若在 EPSG:4326 上直接算 geometry.area，得到的是平方度（数值约 1e-8 量级），既不能分级也不能与公顷混用；必须投影到 EPSG:32648 再算。另需注意 GeoJSON 的 area_m2 可能是字符串，需先转 float，并以几何重算核对（最大差仅 5e-6 ha）。
5. **读者误读（底图与视觉层级）**：道路用浅灰细线、公园用顺序色，避免底图盖过主题；但公园面密集处小公园仍可能被相邻大面遮挡，且 10 km 比例尺在全图视角下只能粗略判断。图中不写“最大公园=最重要公园”，面积只是单一维度，不能代表服务人口或游憩价值。若给没看数据的同学看等间隔图，很容易回答“绝大多数公园都差不多大”，这正是要警惕的误导。

## 3. 修改前后建议（作业支撑）

- 修改前：等间隔分级 + 图例只写“高/中/低”无单位、标题“成都公园分布图”不写 135 口径、道路底图过粗。
- 修改后：自定义/分位数分级（断点与数量写进副标题和图例，单位 ha）、标题/副标题明确 135 个命名面与非全市口径、道路浅灰、加比例尺/指北针/来源/投影说明。
- 图中 `parks_equal_interval.png` 可作“修改前”反例，`parks_custom.png` 可作“修改后”主图；`classification_comparison.png` 展示三种方法数量差异。

## 4. 不使用的数据说明

- Columbus（49 街区）标签 EPSG:4326 但数值为局部平面坐标，其 area_km2 等派生列无真实物理意义，不能作位置图或面积依据。本集不使用 Columbus 出图。
'''
    notes = notes.replace('~', chr(96))
    du.write_text(OUT / 'map_notes.md', notes)

    # ---------- summary.json ----------
    summary = {
        'episode': '1-05',
        'title': '地图不是越花越好：专题制图与误导地图',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：核对公园图层与命名口径',
            '步骤 2：投影到 EPSG:32648 并重算面积',
            '步骤 3：三种分级数量核对',
            '步骤 4：出图与图面要素',
        ],
        'steps_environment_only': [
            '步骤 5（可选，需环境）：GeoLibre 或 QGIS 交互出图（环境前提，未在本机实跑；提供 config/qgis_styling.md）',
        ],
        'naming': naming,
        'area_stats': area_stats,
        'classification': {
            'equal_interval': {'breaks': eq_breaks, 'counts': eq_counts, 'sum': sum(eq_counts)},
            'quantile': {'breaks': [round(float(x), 4) for x in q], 'counts': q_counts, 'sum': sum(q_counts)},
            'custom': {'breaks': custom_breaks, 'counts': custom_counts, 'sum': sum(custom_counts)},
        },
        'maps': [{'file': f'outputs/{f}', 'method': m[0]} for f, m in zip(map_files, maps)],
        'columbus_note': 'Columbus 不能作位置图；area_km2 不可当真实面积使用（本集未用于出图）。',
        'files': [],
    }
    for name in ['parks_naming_audit.json', 'parks_named_area.csv', 'classification_counts.csv',
                 'parks_equal_interval.png', 'parks_quantile.png', 'parks_custom.png',
                 'classification_comparison.png', 'area_distribution.png', 'map_notes.md']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    total_mb = sum(f['bytes'] for f in summary['files']) / 1048576
    print(f'[完成] 1-05 全部步骤通过；outputs 合计约 {total_mb:.2f} MB，三张专题图 + 对比图 + 分布图已生成')
    return 0


if __name__ == '__main__':
    sys.exit(main())
