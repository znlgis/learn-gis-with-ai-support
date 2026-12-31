# -*- coding: utf-8 -*-
"""1-03 Shapefile 又坏了？矢量数据质检 5 步法｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-03/run.py

本机实测步骤 1–4；步骤 5（QGIS 目视复核）为环境前提下选做，
仅提供 qgis/qc_visual_check.md 预演说明，不声称已在 QGIS 实跑。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon
from shapely.validation import explain_validity

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')
DATA = REPO_ROOT / '数据/02_城市OSM/qc_exercise'
TO_UTM = 32648
BT = chr(96)


def utm_area_m2(geom) -> float:
    return float(gpd.GeoSeries([geom], crs=4326).to_crs(TO_UTM).iloc[0].area)


def polygonal_only(geom):
    """把 make_valid 后的 GeometryCollection 中的面部件提取为 Polygon/MultiPolygon。"""
    if geom is None:
        return None
    if geom.geom_type in ('Polygon', 'MultiPolygon'):
        return geom
    if geom.geom_type == 'GeometryCollection':
        polys = []
        for g in geom.geoms:
            if g.geom_type == 'Polygon':
                polys.append(g)
            elif g.geom_type == 'MultiPolygon':
                polys.extend(list(g.geoms))
        if not polys:
            return None
        return polys[0] if len(polys) == 1 else MultiPolygon(polys)
    return geom


def md(s: str) -> str:
    return s.replace('~', BT)


def main() -> int:
    print('=' * 72)
    print('1-03 矢量数据质检 5 步法｜22 条脏数据 → 6 个问题 → 修复复验')
    print('=' * 72)

    dirty_path = DATA / 'parks_dirty.geojson'
    clean_path = DATA / 'parks_clean.geojson'
    key_path = DATA / 'answer_key.csv'
    gpk_path = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'

    # ---------- 步骤 1：查看脏数据与干净数据的结构 ----------
    print('[步骤 1] 查看脏数据与干净数据的结构 ...')
    dirty = gpd.read_file(dirty_path)
    clean = gpd.read_file(clean_path)
    parks_osm = gpd.read_file(gpk_path, layer='parks')
    structure = {
        'parks_dirty': {
            'file': '数据/02_城市OSM/qc_exercise/parks_dirty.geojson',
            'feature_count': int(len(dirty)),
            'crs': 'EPSG:4326',
            'columns': list(dirty.columns),
            'geometry_types': sorted(dirty.geometry.geom_type.unique().tolist()),
            'bounds': [round(float(v), 6) for v in dirty.total_bounds],
        },
        'parks_clean': {
            'file': '数据/02_城市OSM/qc_exercise/parks_clean.geojson',
            'feature_count': int(len(clean)),
            'crs': 'EPSG:4326',
            'columns': list(clean.columns),
            'geometry_types': sorted(clean.geometry.geom_type.unique().tolist()),
            'bounds': [round(float(v), 6) for v in clean.total_bounds],
        },
        'chengdu_osm_parks': {
            'file': '数据/02_城市OSM/chengdu_osm.gpkg',
            'layer': 'parks',
            'feature_count': int(len(parks_osm)),
            'crs': 'EPSG:4326',
            'note': '原始 OSM 公园面，不是练习数据',
        },
        'schema_same': list(dirty.columns) == list(clean.columns),
    }
    du.write_json(OUT / 'qc_structure.json', structure)
    du.check(len(dirty) == 22 and len(clean) == 21, 'parks_dirty 22 条、parks_clean 21 条')
    du.check(structure['schema_same'],
             'dirty 与 clean 字段完全一致（park_id, osm_type, osm_id, name, leisure, access, opening_hours, area_m2, geometry）')
    du.check(len(parks_osm) == 352, 'chengdu_osm.gpkg parks 352 条（原始 OSM，不是练习数据）')
    du.check(tuple(round(float(v), 5) for v in dirty.total_bounds) == (103.98095, 30.59885, 104.12673, 30.75284),
             'parks_dirty 坐标范围约 103.98095–104.12673°E、30.59885–30.75284°N')
    print(f"  dirty=22 clean=21 osm_parks=352；字段一致={structure['schema_same']}")

    # ---------- 步骤 2：几何有效性与问题清单（核心脚本） ----------
    print('[步骤 2] 几何有效性与问题清单 ...')
    d = dirty.copy()
    d['valid'] = d.geometry.is_valid
    d['why'] = d.geometry.apply(lambda g: explain_validity(g) if g is not None else 'NULL')
    d['field_area_ha'] = d['area_m2'].astype(float) / 10000.0
    d['geom_area_utm_ha'] = [round(utm_area_m2(g) / 10000.0, 3) if g is not None else np.nan for g in d.geometry]

    total = len(d)
    valid_n = int(d['valid'].sum())
    invalid_n = int((~d['valid']).sum())
    du.check(total == 22 and valid_n == 19 and invalid_n == 3, 'total=22, valid=19, invalid=3')
    invalid_rows = d.loc[~d['valid'], ['park_id', 'name', 'why']]
    print(invalid_rows.to_string(index=False))

    missing_name = d.loc[d['name'].isna(), ['park_id', 'osm_id', 'area_m2']]
    negative_area = d.loc[d['area_m2'] < 0, ['park_id', 'name', 'area_m2']]
    dup_osm = d.loc[d['osm_id'].duplicated(keep=False), ['park_id', 'osm_id', 'name']]
    du.check(missing_name['park_id'].tolist() == ['P04'], '缺 name 仅 P04（osm_id 837167065）')
    du.check(negative_area['park_id'].tolist() == ['P05'], '负面积仅 P05（area_m2=-999.0 哨兵值）')
    du.check(sorted(dup_osm['park_id'].tolist()) == ['P06', 'P22'], '重复 osm_id 为 P06 与 P22（299412561）')

    answer_key = pd.read_csv(key_path, dtype={'park_id': str})
    key_map = answer_key.set_index('park_id')
    issue_specs = [
        ('P01', 'geometry', 'self_intersection_bowtie',
         'explain_validity 报 Self-intersection（蝴蝶结自交）',
         'make_valid → MultiPolygon（305.6 ha，约为 clean 参考 150.3 ha 的两倍）；字段不可直接沿用，旗标复核'),
        ('P02', 'geometry', 'hole_outside_shell',
         'explain_validity 报 Hole lies outside shell（孔洞落在壳外约 110 km）',
         'make_valid → MultiPolygon（壳 112.5 + 远距孔洞独立成面 67.2 = 179.8 ha）；旗标复核，不直接改字段'),
        ('P03', 'geometry', 'duplicate_vertex_spike',
         'explain_validity 报 Ring Self-intersection（重复顶点/尖刺）',
         'make_valid → GeometryCollection；提取面部件 → Polygon，重算 38.37 ha（字段 38.48 ha，-0.3%）'),
        ('P04', 'attribute', 'missing_name', 'name 为空（osm_id=837167065）',
         '用 parks_clean 同 osm_id 参考补 name=天府艺术公园'),
        ('P05', 'attribute', 'negative_area', 'area_m2=-999.0 哨兵负值',
         '按 EPSG:32648 重算面积 285109.4 m² 并替换哨兵值'),
        ('P22', 'attribute', 'duplicate_osm_id', 'osm_id=299412561 与 P06 重复',
         '删除重复记录 P22，保留 P06'),
    ]
    issues = []
    for pid, kind, defect, evidence, handling in issue_specs:
        row = d.loc[d['park_id'] == pid].iloc[0]
        key_row = key_map.loc[pid]
        valid_measured = bool(row['valid'])
        expected_valid = bool(str(key_row['is_valid']).strip().lower() in ('true', '1', 'yes'))
        expected_defect = str(key_row['injected_defect'])
        issues.append({
            'park_id': pid,
            'name': '' if pd.isna(row['name']) else row['name'],
            'osm_id': int(row['osm_id']),
            'issue_kind': kind,
            'injected_defect_answer_key': expected_defect,
            'measured_evidence': evidence,
            'is_valid_answer_key': expected_valid,
            'is_valid_measured': valid_measured,
            'match_answer_key': bool((expected_defect == defect) and (expected_valid == valid_measured)),
            'handling_in_repaired_file': handling,
        })
    issues_df = pd.DataFrame(issues)
    issues_df.to_csv(OUT / 'qc_issues.csv', index=False, encoding='utf-8-sig')
    du.check(bool(issues_df['match_answer_key'].all()), '6 个问题全部与 answer_key.csv 的 injected_defect / is_valid 一致')
    issues_df[['park_id', 'injected_defect_answer_key', 'is_valid_answer_key', 'is_valid_measured', 'match_answer_key']].to_csv(
        OUT / 'answer_key_check.csv', index=False, encoding='utf-8-sig')
    print('  6 个问题均与 answer_key.csv 匹配：P01/P02/P03/P04/P05/P22')

    d_out = d[['park_id', 'name', 'osm_id', 'area_m2', 'field_area_ha', 'geom_area_utm_ha', 'valid', 'why']].copy()
    d_out['injected_defect'] = d_out['park_id'].map(key_map['injected_defect'])
    d_out.to_csv(OUT / 'qc_geometry_report.csv', index=False, encoding='utf-8-sig')

    # ---------- 步骤 3：修复、重算与复验 ----------
    print('[步骤 3] 修复（make_valid + 去重 + 补名 + 重算）与复验 ...')
    repair_rows = []
    for pid in ['P01', 'P02', 'P03']:
        r = d.loc[d['park_id'] == pid].iloc[0]
        mv = make_valid(r.geometry)
        poly = polygonal_only(mv)
        buffer0 = r.geometry.buffer(0)
        field_ha = float(r['area_m2']) / 10000
        fixed_ha = utm_area_m2(poly) / 10000
        buffer0_ha = utm_area_m2(buffer0) / 10000
        before_ha = float(r['geom_area_utm_ha'])
        diff_ha = fixed_ha - field_ha
        repair_rows.append({
            'park_id': pid,
            'name': r['name'],
            'injected_defect': str(key_map.loc[pid, 'injected_defect']),
            'reason': explain_validity(r.geometry),
            'geom_type_raw_make_valid': mv.geom_type,
            'geom_type_after_extract': poly.geom_type,
            'valid_after': bool(poly.is_valid),
            'field_area_ha': round(field_ha, 2),
            'invalid_geom_area_ha': round(before_ha, 2),
            'fixed_area_ha': round(fixed_ha, 2),
            'buffer0_area_ha': round(buffer0_ha, 2),
            'diff_fixed_minus_field_ha': round(diff_ha, 2),
            'diff_pct': round(diff_ha / field_ha * 100, 1),
            'field_consistent': bool(abs(diff_ha) <= max(0.05 * field_ha, 0.05)),
            'handling': ('旗标 area_review_required：修复后面积与字段差异显著，不直接写回字段，交付前需业务复核'
                         if abs(diff_ha) > max(0.05 * field_ha, 0.05) else
                         '重算面部件面积并记录微差（<1%），可复核后写回'),
        })
    repair_df = pd.DataFrame(repair_rows)
    repair_df.to_csv(OUT / 'repair_area_comparison.csv', index=False, encoding='utf-8-sig')
    p01 = repair_df.loc[repair_df['park_id'] == 'P01'].iloc[0]
    p02 = repair_df.loc[repair_df['park_id'] == 'P02'].iloc[0]
    p03 = repair_df.loc[repair_df['park_id'] == 'P03'].iloc[0]
    du.check(round(p01['fixed_area_ha'], 1) == 305.6 and round(p02['fixed_area_ha'], 1) == 179.8 and round(p03['fixed_area_ha'], 1) == 38.4,
             '3 个坏几何修复后面积约 P01 305.6 / P02 179.8 / P03 38.4 公顷')
    du.check(p01['geom_type_raw_make_valid'] == 'MultiPolygon' and p02['geom_type_raw_make_valid'] == 'MultiPolygon'
             and p03['geom_type_raw_make_valid'] == 'GeometryCollection' and p03['geom_type_after_extract'] == 'Polygon',
             '修复后类型：P01/P02 MultiPolygon；P03 make_valid 为 GeometryCollection，提取面部件后为 Polygon')
    du.check((p01['fixed_area_ha'] - p01['field_area_ha']) > 100 and (p02['fixed_area_ha'] - p02['field_area_ha']) > 50,
             'P01/P02 修复面积与字段显著不一致（不可直接改字段交付）')
    print(repair_df[['park_id', 'field_area_ha', 'fixed_area_ha', 'buffer0_area_ha', 'diff_pct', 'geom_type_after_extract']].to_string(index=False))

    # 构造修复后的交付副本（另存，不改原始文件）
    repaired = dirty.copy()
    repaired['geom_valid_before'] = repaired.geometry.is_valid
    repaired['geom_type_before'] = repaired.geometry.geom_type
    repaired['qc_action'] = 'unchanged'
    repaired['area_review_required'] = False
    repaired['area_m2_field_original'] = repaired['area_m2'].astype(float)

    for pid in ['P01', 'P02', 'P03']:
        idx = repaired.index[repaired['park_id'] == pid][0]
        mv = polygonal_only(make_valid(repaired.at[idx, 'geometry']))
        repaired.at[idx, 'geometry'] = mv
        repaired.at[idx, 'qc_action'] = ('geometry_repaired_by_make_valid; area_review_required' if pid in ('P01', 'P02')
                                          else 'geometry_repaired_by_make_valid; polygonal_part_extracted')
        repaired.at[idx, 'area_review_required'] = pid in ('P01', 'P02')

    clean_name = clean.set_index('osm_id')['name'].to_dict()
    idx4 = repaired.index[repaired['park_id'] == 'P04'][0]
    repaired.at[idx4, 'name'] = clean_name.get(int(repaired.at[idx4, 'osm_id']))
    repaired.at[idx4, 'qc_action'] = 'name_filled_from_clean_reference'

    idx5 = repaired.index[repaired['park_id'] == 'P05'][0]
    repaired.at[idx5, 'area_m2'] = round(utm_area_m2(repaired.at[idx5, 'geometry']), 1)
    repaired.at[idx5, 'qc_action'] = 'sentinel_negative_area_replaced_by_recomputed_area'

    repaired = repaired.loc[repaired['park_id'] != 'P22'].copy().reset_index(drop=True)
    repaired['area_m2_recomputed'] = [round(utm_area_m2(g), 1) for g in repaired.geometry]
    repaired['area_ha_recomputed'] = (repaired['area_m2_recomputed'] / 10000).round(3)
    repaired['area_diff_pct_field_vs_recomputed'] = (
        (repaired['area_m2_recomputed'] - repaired['area_m2_field_original']) / repaired['area_m2_field_original'] * 100
    ).round(2)
    repaired['area_review_required'] = repaired['area_review_required'].astype(bool)
    idx3 = repaired.index[repaired['park_id'] == 'P03'][0]
    repaired.at[idx3, 'area_review_required'] = True
    repaired['qc_action'] = repaired['qc_action'].fillna('unchanged')
    repaired.to_file(OUT / 'parks_repaired.geojson', driver='GeoJSON', encoding='utf-8')

    reverify = {
        'total_features': int(len(repaired)),
        'invalid_geometries': int((~repaired.geometry.is_valid).sum()),
        'missing_name': int(repaired['name'].isna().sum()),
        'duplicate_osm_id_extra_rows': int(repaired['osm_id'].duplicated().sum()),
        'negative_or_missing_area': int((repaired['area_m2'] <= 0).sum()),
        'crs': 'EPSG:4326',
        'area_review_required_ids': repaired.loc[repaired['area_review_required'], 'park_id'].tolist(),
        'clean_reference_total_ha': round(float(gpd.GeoSeries(clean.geometry, crs=4326).to_crs(TO_UTM).area.sum() / 10000), 2),
        'repaired_total_recomputed_ha': round(float(repaired['area_ha_recomputed'].sum()), 2),
        'p05_area_m2': float(repaired.loc[repaired['park_id'] == 'P05', 'area_m2'].iloc[0]),
        'p04_name': str(repaired.loc[repaired['park_id'] == 'P04', 'name'].iloc[0]),
        'duplicate_removed': 'P22（与 P06 同为 osm_id=299412561）',
    }
    du.write_json(OUT / 'qc_reverify.json', reverify)
    du.check(reverify['total_features'] == 21 and reverify['invalid_geometries'] == 0
             and reverify['missing_name'] == 0 and reverify['duplicate_osm_id_extra_rows'] == 0,
             '修复副本复验：21 条、无效几何 0、缺 name 0、重复 osm_id 0')
    du.check(reverify['clean_reference_total_ha'] == 638.34, 'parks_clean 在 EPSG:32648 下重算面积合计 638.34 公顷')
    du.check(abs(reverify['p05_area_m2'] - 285109.4) < 1.0 and reverify['p04_name'] == '天府艺术公园',
             'P05 重算面积 285109.4 m²；P04 补名 天府艺术公园')
    print(f"  修复副本：21 条，无效 0，缺名 0，重复 0；P05={reverify['p05_area_m2']} m²；"
          f"clean 参考合计 {reverify['clean_reference_total_ha']} ha；修复重算合计 {reverify['repaired_total_recomputed_ha']} ha")

    # ---------- 步骤 4：一步自检与交付前终检 ----------
    print('[步骤 4] 一步自检与交付前终检 ...')
    step4 = {
        'one_liner': {
            'command': "python -c \"import geopandas as gpd; d=gpd.read_file('数据/02_城市OSM/qc_exercise/parks_dirty.geojson'); print(len(d), int((~d.geometry.is_valid).sum()), int(d['name'].isna().sum()), int(d['osm_id'].duplicated().sum()))\"",
            'expected_stdout': '22 3 1 1',
            'measured': {
                'total': total,
                'invalid': invalid_n,
                'missing_name': int(d['name'].isna().sum()),
                'duplicate_osm_id': int(d['osm_id'].duplicated().sum()),
            },
        },
        'repaired_one_liner_expected': '21 0 0 0',
        'repaired_measured': {
            'total': int(len(repaired)),
            'invalid': int((~repaired.geometry.is_valid).sum()),
            'missing_name': int(repaired['name'].isna().sum()),
            'duplicate_osm_id': int(repaired['osm_id'].duplicated().sum()),
        },
        'final_checks': [
            '另存新文件 outputs/parks_repaired.geojson，未改写课程原始数据',
            '复验 CRS=EPSG:4326、要素数 21、字段包含原始 9 列 + 审计列',
            '复跑有效性 / 空值 / 重复三项统计均为 0',
            '报告写明复验时间、复验人（运行脚本者）、复验命令',
            'answer_key.csv 仅作自查对照，不随练习包公开',
        ],
        'delivery_fields': list(repaired.columns),
    }
    du.write_json(OUT / 'final_check.json', step4)
    du.check(step4['one_liner']['measured'] == {'total': 22, 'invalid': 3, 'missing_name': 1, 'duplicate_osm_id': 1},
             '一步自检输出 22 3 1 1')
    print('  一步自检：22 3 1 1 → 修复后：21 0 0 0')

    # ---------- 绘图：3 个坏几何 + 面积对比 ----------
    print('[绘图] 生成 qc_defects.png ...')
    plt, font = du.setup_matplotlib()
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    import matplotlib.ticker as mticker

    fig = plt.figure(figsize=(12.6, 9.6))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.15, 1.0], hspace=0.38, wspace=0.28)
    panels = [('P01', 'P01 凤凰山公园：蝴蝶结自交', (0, 0)), ('P02', 'P02 百仁城市文化公园：孔洞在壳外', (0, 1)),
              ('P03', 'P03 成都露天音乐公园：重复顶点尖刺', (0, 2))]
    for pid, title, (r, c) in panels:
        ax = fig.add_subplot(gs[r, c])
        row = d.loc[d['park_id'] == pid].iloc[0]
        raw = row.geometry
        poly = polygonal_only(make_valid(raw))
        shell_poly = gpd.GeoSeries([poly], crs=4326).to_crs(TO_UTM).iloc[0]
        polys = [shell_poly] if shell_poly.geom_type == 'Polygon' else list(shell_poly.geoms)
        if pid == 'P02':
            # 主图只看壳附近；远距孔洞单独用全景 inset 展示
            shell_only = Polygon(raw.exterior.coords)
            shell_utm = gpd.GeoSeries([shell_only], crs=4326).to_crs(TO_UTM).iloc[0]
            sx, sy = shell_utm.exterior.xy
            ax.fill(np.array(sx) / 1000, np.array(sy) / 1000, color='#86efac', alpha=0.55, zorder=1)
            ax.plot(np.array(sx) / 1000, np.array(sy) / 1000, color='#15803d', lw=1.5, zorder=3)
            rx, ry = shell_utm.exterior.xy
            ax.plot(np.array(rx) / 1000, np.array(ry) / 1000, color='#dc2626', lw=1.2, ls='--', zorder=4)
            ax.set_xlim(min(sx) / 1000 - 0.25, max(sx) / 1000 + 0.25)
            ax.set_ylim(min(sy) / 1000 - 0.25, max(sy) / 1000 + 0.25)
            ax.set_title(title, fontsize=10.5)
            # 全景 inset
            ins = ax.inset_axes([0.58, 0.60, 0.38, 0.34])
            all_raw = gpd.GeoSeries([raw], crs=4326).to_crs(TO_UTM).iloc[0]
            bx0, by0, bx1, by1 = all_raw.bounds
            ins.plot([ (bx0 - bx0) / 1000, (bx1 - bx0) / 1000 ], [0, 0], alpha=0)
            ins.set_xlim((bx0 - 1500) / 1000, (bx1 + 1500) / 1000)
            ins.set_ylim((by0 - 1500) / 1000, (by1 + 1500) / 1000)
            ins.add_patch(plt.Polygon(np.c_[sx, sy] / 1000, closed=True, facecolor='#16a34a', edgecolor='#15803d', lw=0.8))
            hole_ring = raw.interiors[0]
            hole_poly = Polygon(hole_ring.coords)
            hole_utm = gpd.GeoSeries([hole_poly], crs=4326).to_crs(TO_UTM).iloc[0]
            hx, hy = hole_utm.exterior.xy
            ins.plot(np.array(hx) / 1000, np.array(hy) / 1000, color='#dc2626', lw=1.2, ls='--')
            ins.set_facecolor('#fff7ed')
            ins.tick_params(labelsize=5.2, pad=1)
            ins.set_title('全貌：壳与壳外孔洞', fontsize=6.4, pad=2)
            ins.text(0.02, 0.04, '相距约 110 km', transform=ins.transAxes, fontsize=5.8, color='#991b1b')
            ax.set_ylim(min(sy) / 1000 - 0.25, max(sy) / 1000 + 0.25)
            ax.text(0.02, 0.96, '主图放大壳体范围；\n孔洞位于约 (104.985°E, 31.694°N)', transform=ax.transAxes,
                    va='top', fontsize=6.8, color='#991b1b')
            ax.set_xlabel('UTM 48N 东向（km）', fontsize=8.5)
            ax.set_ylabel('UTM 48N 北向（km）', fontsize=8.5)
            ax.tick_params(labelsize=7.5)
            ax.grid(alpha=0.25, ls=':')
            ax.legend(handles=[Patch(facecolor='#86efac', edgecolor='#15803d', label='修复后（make_valid）'),
                               Line2D([0], [0], color='#dc2626', ls='--', lw=1.4, label='原始无效几何边界')],
                      fontsize=6.8, loc='lower right', framealpha=0.95)
            continue
        for pg in polys:
            xs, ys = pg.exterior.xy
            ax.fill(np.array(xs) / 1000, np.array(ys) / 1000, color='#86efac', alpha=0.55, zorder=1)
            ax.plot(np.array(xs) / 1000, np.array(ys) / 1000, color='#15803d', lw=1.5, zorder=3)
            for hole in pg.interiors:
                hx, hy = hole.xy
                ax.plot(np.array(hx) / 1000, np.array(hy) / 1000, color='#15803d', lw=1.0, zorder=3)
        if raw.geom_type == 'Polygon':
            rings = [raw.exterior] + list(raw.interiors)
        else:
            rings = []
            for g in raw.geoms:
                rings.append(g.exterior)
                rings.extend(list(g.interiors))
        for ring in rings:
            rg = gpd.GeoSeries([Polygon(ring.coords)], crs=4326).to_crs(TO_UTM).iloc[0]
            xs, ys = rg.exterior.xy
            ax.plot(np.array(xs) / 1000, np.array(ys) / 1000, color='#dc2626', lw=1.3, ls='--', zorder=2)
        if pid == 'P03':
            ax.annotate('重复顶点/尖刺\n（make_valid 后只保留面部件）', xy=(0.52, 0.24), xycoords='axes fraction',
                        fontsize=7.4, color='#991b1b')
        ax.set_aspect('equal')
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel('UTM 48N 东向（km）', fontsize=8.5)
        ax.set_ylabel('UTM 48N 北向（km）', fontsize=8.5)
        ax.tick_params(labelsize=7.5)
        ax.xaxis.set_major_formatter(mticker.FormatStrFormatter('%.1f'))
        ax.yaxis.set_major_formatter(mticker.FormatStrFormatter('%.1f'))
        ax.grid(alpha=0.25, ls=':')
        ax.legend(handles=[Patch(facecolor='#86efac', edgecolor='#15803d', label='修复后（make_valid）'),
                           Line2D([0], [0], color='#dc2626', ls='--', lw=1.4, label='原始无效几何边界')],
                  fontsize=7.0, loc='lower right', framealpha=0.92)

    axb = fig.add_subplot(gs[1, 0:2])
    x = np.arange(3)
    w = 0.26
    field_vals = repair_df['field_area_ha'].astype(float).tolist()
    fixed_vals = repair_df['fixed_area_ha'].astype(float).tolist()
    buf_vals = repair_df['buffer0_area_ha'].astype(float).tolist()
    b1 = axb.bar(x - w, field_vals, w, color='#94a3b8', label='area_m2 字段值（公顷）')
    b2 = axb.bar(x, fixed_vals, w, color='#16a34a', label='make_valid 修复后重算（公顷）')
    b3 = axb.bar(x + w, buf_vals, w, color='#f59e0b', label='buffer(0) 对照（公顷）')
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            axb.text(bar.get_x() + bar.get_width() / 2, h + 3, f'{h:.1f}', ha='center', va='bottom', fontsize=7.6)
    axb.set_xticks(x)
    axb.set_xticklabels(['P01 凤凰山公园', 'P02 百仁城市文化公园', 'P03 成都露天音乐公园'], fontsize=9)
    axb.set_ylabel('面积（公顷，EPSG:32648 重算）')
    axb.set_title('3 个坏几何：字段面积 vs make_valid 修复后 vs buffer(0) 对照', fontsize=11)
    axb.legend(fontsize=8, loc='upper left')
    axb.grid(axis='y', alpha=0.25, ls=':')
    axb.set_ylim(0, 360)

    axt = fig.add_subplot(gs[1, 2]); axt.axis('off')
    summary_text = (
        '质检 5 步法 · 本机实测\n\n'
        '① 结构：dirty 22 条 / clean 21 条，字段一致\n'
        '② 有效性：valid 19，invalid 3\n'
        '    P01 Self-intersection（蝴蝶结）\n'
        '    P02 Hole lies outside shell\n'
        '    P03 Ring Self-intersection（尖刺）\n'
        '    P04 缺 name；P05 area_m2=-999；\n'
        '    P22 与 P06 重复 osm_id\n'
        '③ 修复：make_valid + 去重 + 补名 + 重算\n'
        '    P01 150.3 → 305.6 ha（+103.3%）\n'
        '    P02 112.6 → 179.8 ha（+59.7%）\n'
        '    P03 38.5 → 38.4 ha（-0.3%）\n'
        '    → P01/P02 面积与字段显著不一致，\n'
        '       旗标复核，不直接改字段交付\n'
        '④ 复验：21 条，无效 0，缺名 0，重复 0\n'
        '    一步自检：22 3 1 1'
    )
    axt.text(0.0, 0.93, summary_text, va='top', ha='left', fontsize=8.2, family=font,
             bbox=dict(boxstyle='round,pad=0.55', facecolor='#f8fafc', edgecolor='#cbd5e1'))
    fig.suptitle('1-03 矢量数据质检：3 个坏几何的修复与面积复核', fontsize=14, fontweight='bold')
    fig.subplots_adjust(top=0.92, bottom=0.09, left=0.06, right=0.98)
    du.add_figure_note(fig, '数据：课程数据包 02_城市OSM/qc_exercise（由成都 OSM 公园派生，© OpenStreetMap contributors，ODbL 1.0；缺陷为教学注入）。'
                            '面积在 EPSG:32648 下按几何重算；仅教学演示。', y=0.008, fontsize=7.8)
    du.save_fig(fig, OUT / 'qc_defects.png', dpi=150)

    # ---------- 质检报告（作业支撑） ----------
    report = [
        '# 1-03 公园练习数据质检报告（由 run.py 实测生成）',
        '',
        '## 1. 数据与结构',
        '',
        '- ~parks_dirty.geojson~：22 条，EPSG:4326，字段 9 个（park_id、osm_type、osm_id、name、leisure、access、opening_hours、area_m2、geometry）。',
        '- ~parks_clean.geojson~：21 条，字段相同，全部有效。',
        '- ~chengdu_osm.gpkg~ 的 ~parks~：352 条原始 OSM 公园面，不是本练习数据。',
        '',
        '## 2. 五步法逐项检查',
        '',
        '| 步骤 | 检查 | 实测 |',
        '|---|---|---|',
        '| 1 | 结构/字段/要素数 | dirty 22、clean 21、原始 parks 352；字段一致 |',
        '| 2 | 几何有效性 | valid 19、invalid 3（P01/P02/P03） |',
        '| 2 | 属性问题 | P04 缺 name、P05 负面积 -999、P22 与 P06 重复 osm_id |',
        '| 3 | 修复/重算/复验 | make_valid + 提取面 + 补名 + 去重；修复副本 21 条，无效 0，缺名 0，重复 0 |',
        '| 4 | 一步自检 | dirty：22 3 1 1；repaired：21 0 0 0 |',
        '| 5 | QGIS 目视复核 | 环境前提，未在本机实跑（见 qgis/qc_visual_check.md） |',
        '',
        '## 3. 六个问题定位',
        '',
        '| park_id | 名称 | 缺陷 | 实测证据 | 处置 |',
        '|---|---|---|---|---|',
    ]
    for it in issues:
        report.append(f"| {it['park_id']} | {it['name'] or '（空）'} | {it['injected_defect_answer_key']} | {it['measured_evidence']} | {it['handling_in_repaired_file']} |")
    report += [
        '',
        '## 4. 三个坏几何修复前后面积对比（EPSG:32648 重算）',
        '',
        '| park_id | 字段面积(ha) | 修复后(ha) | buffer(0)对照(ha) | 差值(ha) | 差值% | 修复后类型 |',
        '|---|---:|---:|---:|---:|---:|---|',
    ]
    for _, rr in repair_df.iterrows():
        report.append(f"| {rr['park_id']} | {rr['field_area_ha']} | {rr['fixed_area_ha']} | {rr['buffer0_area_ha']} | {rr['diff_fixed_minus_field_ha']} | {rr['diff_pct']} | {rr['geom_type_after_extract']} |")
    report += [
        '',
        '- ~parks_clean.geojson~ 在 EPSG:32648 下重算面积合计 638.34 公顷；P05 几何重算 285109.4 m²（28.51 ha）。',
        '- **P01、P02 修复后面积与 area_m2 字段差异显著（+103.3%、+59.7%），且与 clean 参考几何（150.30 / 112.55 ha）也不同。** P01 的 make_valid 把蝴蝶结两叶都保留（305.6 ha，约为 clean 业务口径 150.3 ha 的两倍）；P02 把壳外约 110 km 的孔洞变成独立多边形（壳 112.5 + 孔洞 67.2 = 179.8 ha）。make_valid 只做拓扑修复，不包含“公园范围”的业务取舍，因此修复副本保留原始 area_m2 并加 area_review_required=true，不直接写回字段交付，需业务复核后再定稿。',
        '- P03 的 make_valid 结果是 GeometryCollection（含尖刺线部件），已提取面部件为 Polygon，重算 38.37 ha，与字段 38.48 ha 相差 -0.3%，可复核后写回。',
        '- buffer(0) 与 make_valid 结果不同（P01 152.8 vs 305.6 ha；P02 112.6 vs 179.8 ha），不可混用。',
        '',
        '## 5. 复验与交付前终检',
        '',
        f"- 修复副本：{reverify['total_features']} 条，无效几何 {reverify['invalid_geometries']}，缺 name {reverify['missing_name']}，重复 osm_id {reverify['duplicate_osm_id_extra_rows']}，负/零面积 {reverify['negative_or_missing_area']}。",
        f"- 需面积复核要素：{', '.join(reverify['area_review_required_ids'])}。",
        '- 终检四步：另存新文件 → 复查要素数/CRS/字段 → 重跑三项统计 → 报告记录复验时间、复验人、复验命令。',
        '- answer_key.csv 仅作自查对照，不随练习包公开；本脚本只读取并核对 6 个问题，不把答案表复制进交付数据。',
        '',
        '## 6. 复现命令',
        '',
        '~~~~powershell',
        'python 示例/第一季/1-03/run.py',
        '~~~~',
        '',
        '单独一步自检：',
        '',
        '~~~~powershell',
        "python -c \"import geopandas as gpd; d=gpd.read_file('数据/02_城市OSM/qc_exercise/parks_dirty.geojson'); print(len(d), int((~d.geometry.is_valid).sum()), int(d['name'].isna().sum()), int(d['osm_id'].duplicated().sum()))\"",
        '~~~~',
        '',
        '预期输出：22 3 1 1。',
    ]
    du.write_text(OUT / 'qc_report.md', md('\n'.join(report)) + '\n')

    # ---------- summary.json ----------
    summary = {
        'episode': '1-03',
        'title': 'Shapefile 又坏了？矢量数据质检 5 步法',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：查看脏数据与干净数据的结构',
            '步骤 2：几何有效性与问题清单（核心脚本）',
            '步骤 3：修复、重算与复验',
            '步骤 4：一步自检与交付前终检',
        ],
        'steps_environment_only': [
            '步骤 5（选做，环境前提）：在 QGIS 里目视复核（环境前提，未在本机实跑；提供 qgis/qc_visual_check.md）',
        ],
        'structure': {'dirty_features': 22, 'clean_features': 21, 'osm_parks_features': 352, 'schema_same': True},
        'validity': {
            'total': 22, 'valid': 19, 'invalid': 3,
            'invalid_reasons': {row['park_id']: row['why'] for _, row in d.loc[~d['valid']].iterrows()},
            'issue_park_ids': ['P01', 'P02', 'P03', 'P04', 'P05', 'P22'],
            'answer_key_all_matched': True,
        },
        'repair_area_comparison': repair_rows,
        'reverify': reverify,
        'one_liner_self_check': step4['one_liner']['measured'],
        'repair_policy': {
            'P01': 'make_valid 后面积 305.6 ha 与字段 150.3 ha 差异显著 → 保留原字段并旗标 area_review_required，不直接改字段交付',
            'P02': 'make_valid 后面积 179.8 ha 与字段 112.6 ha 差异显著 → 保留原字段并旗标 area_review_required，不直接改字段交付',
            'P03': 'GeometryCollection 提取面部件为 Polygon，重算 38.4 ha，与字段 38.5 ha 差 -0.3% → 记录微差并复核',
            'P04': '用 parks_clean 同 osm_id 参考补 name=天府艺术公园',
            'P05': 'area_m2 哨兵 -999 替换为 EPSG:32648 重算 285109.4 m²',
            'P22': '与 P06 重复 osm_id=299412561，删除重复行保留 P06',
        },
        'files': [],
    }
    for name in ['qc_structure.json', 'qc_geometry_report.csv', 'qc_issues.csv', 'answer_key_check.csv',
                 'repair_area_comparison.csv', 'qc_reverify.json', 'final_check.json', 'parks_repaired.geojson',
                 'qc_defects.png', 'qc_report.md']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    print('[完成] 1-03 质检结果与产物已写入 outputs/summary.json')
    return 0


if __name__ == '__main__':
    sys.exit(main())
