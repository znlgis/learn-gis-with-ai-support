# -*- coding: utf-8 -*-
"""1-02 坐标系与投影｜可复现示例。

从仓库根运行：
    python 示例/第一季/1-02/run.py

本机实测步骤 1–5；步骤 6（QGIS 叠加目视）为环境前提下选做，
本脚本不调用 QGIS，只生成可在 QGIS 中对照的转换核对表与说明。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
from pyproj import CRS, Geod, Transformer
from shapely.geometry import Point

# ---------- 路径与公共工具 ----------
REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

EP_DIR = Path(__file__).resolve().parent
OUT = du.ensure_dir(EP_DIR / 'outputs')

CRS_DATASETS = [
    '数据/01_全球底图/natural_earth_110m.gpkg',
    '数据/02_城市OSM/chengdu_osm.gpkg',
    '数据/07_测量控制点/control_points.gpkg',
    '数据/09_社会经济统计/columbus_neighborhoods.gpkg',
]


def epsg_of(crs) -> str:
    if crs is None:
        return 'None'
    code = CRS.from_user_input(crs).to_epsg()
    return f'EPSG:{code}' if code else str(crs)


def layer_audit(path: Path, layer: str, gdf: gpd.GeoDataFrame) -> dict:
    bounds = [round(float(v), 6) for v in gdf.total_bounds]
    xmin, ymin, xmax, ymax = bounds
    in_degree_range = (-180 <= xmin <= 180 and -90 <= ymin <= 90 and -180 <= xmax <= 180 and -90 <= ymax <= 90)
    epsg = epsg_of(gdf.crs)
    label_4326 = epsg == 'EPSG:4326'
    # 课程已知：Columbus 源文件 .prj 标 WGS84，但数值是 GeoDa 局部平面坐标（约 5.9–14.7），
    # 若当经纬度会落在西非几内亚湾，与俄亥俄州哥伦布市不符。因此按“标签 4326 但数值为局部坐标”审计。
    known_local_plane = layer == 'columbus' or layer.startswith('columbus')
    is_lonlat = bool(in_degree_range and not known_local_plane)
    if label_4326 and not is_lonlat:
        unit = '度（标签），数值为局部平面坐标（约 5.9–14.7）'
        metric_buffer = '否：标签 EPSG:4326 但数值是局部坐标，不可当作经纬度，也不得直接做米制缓冲或位置图'
        verdict = '坐标标签与数值范围矛盾——局部教学坐标，仅作统计；不作位置图'
    elif label_4326:
        unit = '度（经纬度）'
        metric_buffer = '否：需先投影到米制 CRS（如 EPSG:32648 / 26918）'
        verdict = '经纬度地理坐标，可读可转换；面积/距离/缓冲前必须投影'
    else:
        unit = '米'
        metric_buffer = '是（米制投影，适合本带内面积/缓冲；跨带慎用）'
        verdict = '米制投影坐标'
    return {
        'file': '数据/' + path.relative_to(REPO_ROOT / '数据').as_posix(),
        'layer': layer,
        'feature_count': int(len(gdf)),
        'crs_label': epsg,
        'crs_name': CRS.from_user_input(gdf.crs).name if gdf.crs is not None else '',
        'bounds_minx': xmin,
        'bounds_miny': ymin,
        'bounds_maxx': xmax,
        'bounds_maxy': ymax,
        'unit': unit,
        'looks_lonlat': '是' if is_lonlat else '否',
        'can_metric_buffer_directly': metric_buffer,
        'verdict': verdict,
    }


def main() -> int:
    print('=' * 72)
    print('1-02 坐标系与投影｜CRS 体检 + NGS 坐标复算 + 成都转换 + 0.01° 实测')
    print('=' * 72)

    # ---------- 步骤 1：四份数据（含各图层）的 CRS 与坐标范围 ----------
    print('[步骤 1] 读取四份数据的 CRS 与坐标范围 ...')
    audit_rows = []
    for rel in CRS_DATASETS:
        p = REPO_ROOT / rel
        layers = pyogrio.list_layers(p)
        for layer, _geom in layers:
            g = gpd.read_file(p, layer=layer)
            audit_rows.append(layer_audit(p, layer, g))
    audit = pd.DataFrame(audit_rows)
    audit.to_csv(OUT / 'crs_audit.csv', index=False, encoding='utf-8-sig')
    expected = {
        ('01_全球底图/natural_earth_110m.gpkg', 'land'): 127,
        ('02_城市OSM/chengdu_osm.gpkg', 'roads'): 7685,
        ('02_城市OSM/chengdu_osm.gpkg', 'parks'): 352,
        ('07_测量控制点/control_points.gpkg', 'control_points'): 681,
        ('09_社会经济统计/columbus_neighborhoods.gpkg', 'columbus'): 49,
    }
    for row in audit_rows:
        key = ('/'.join(row['file'].split('/')[1:]), row['layer'])
        if key in expected:
            du.check(row['feature_count'] == expected[key],
                     f"{key[1]} 要素数 = {expected[key]}（实测 {row['feature_count']}）")
    col = next(r for r in audit_rows if r['layer'] == 'columbus')
    du.check(col['looks_lonlat'] == '否', 'Columbus 标签 EPSG:4326 但数值为局部坐标 (约 5.9–14.7)')
    print(f"  CRS 体检表：{len(audit_rows)} 个图层 → outputs/crs_audit.csv")

    # ---------- 步骤 2：核对 NGS 控制点的属性与基准 ----------
    print('[步骤 2] 核对 NGS 控制点属性与基准 ...')
    cp = gpd.read_file(REPO_ROOT / '数据/07_测量控制点/control_points.gpkg', layer='control_points')
    vcount = cp['vertical_datum'].value_counts(dropna=False)
    ngs_attr = {
        'feature_count': int(len(cp)),
        'crs': epsg_of(cp.crs),
        'horizontal_datum': {str(k): int(v) for k, v in cp['horizontal_datum'].value_counts().items()},
        'vertical_datum': {('缺失' if pd.isna(k) else str(k)): int(v) for k, v in vcount.items()},
        'county': {str(k): int(v) for k, v in cp['county'].value_counts().items()},
        'easting_range': [round(float(cp['easting'].min()), 3), round(float(cp['easting'].max()), 3)],
        'northing_range': [round(float(cp['northing'].min()), 3), round(float(cp['northing'].max()), 3)],
        'lon_range': [round(float(cp['lon'].min()), 6), round(float(cp['lon'].max()), 6)],
        'lat_range': [round(float(cp['lat'].min()), 6), round(float(cp['lat'].max()), 6)],
        'elev_m_nonnull': int(cp['elev_m'].notna().sum()),
        'elev_m_min': round(float(cp['elev_m'].min()), 3),
        'elev_m_max': round(float(cp['elev_m'].max()), 3),
        'ellipsoid_height_m_nonnull': int(cp['ellipsoid_height_m'].notna().sum()),
        'first_record': {k: (float(v) if isinstance(v, (np.floating, float)) else v)
                         for k, v in cp.iloc[0][['id', 'lat', 'lon', 'easting', 'northing', 'elev_m',
                                                 'horizontal_datum', 'vertical_datum']].to_dict().items()},
        'second_record': {k: (float(v) if isinstance(v, (np.floating, float)) else v)
                          for k, v in cp.iloc[1][['id', 'lat', 'lon', 'easting', 'northing']].to_dict().items()},
    }
    du.write_json(OUT / 'ngs_attributes.json', ngs_attr)
    du.check(len(cp) == 681 and ngs_attr['horizontal_datum'] == {'NAD 83': 681}, 'NGS 681 点，水平基准全部 NAD 83')
    du.check(ngs_attr['vertical_datum'].get('NAVD 88') == 648 and ngs_attr['vertical_datum'].get('缺失') == 33,
             '垂直基准 NAVD 88 有 648 个，缺失 33 个')
    du.check(ngs_attr['elev_m_nonnull'] == 648 and ngs_attr['ellipsoid_height_m_nonnull'] == 34,
             'elev_m 非空 648 个（含负值），ellipsoid_height_m 非空 34 个')
    du.check(abs(ngs_attr['first_record']['easting'] - 323377.741) < 1e-6,
             '首行 AH7372 easting=323377.741 与文案一致')
    print(f"  NAD 83 × {len(cp)}；NAVD 88 648 / 缺失 33；首行 {ngs_attr['first_record']['id']} "
          f"({ngs_attr['first_record']['easting']}, {ngs_attr['first_record']['northing']})")

    # ---------- 步骤 3：pyproj 复现 NGS easting/northing ----------
    print('[步骤 3] 用 pyproj 复现 NGS 的 easting/northing（EPSG:26918）...')
    t26918 = Transformer.from_crs('EPSG:4326', 'EPSG:26918', always_xy=True)
    e_proj, n_proj = t26918.transform(cp['lon'].to_numpy(), cp['lat'].to_numpy())
    check = pd.DataFrame({
        'id': cp['id'],
        'lat': cp['lat'],
        'lon': cp['lon'],
        'easting_source': cp['easting'],
        'northing_source': cp['northing'],
        'easting_pyproj': np.round(e_proj, 3),
        'northing_pyproj': np.round(n_proj, 3),
        'abs_diff_easting_m': np.abs(e_proj - cp['easting'].to_numpy()),
        'abs_diff_northing_m': np.abs(n_proj - cp['northing'].to_numpy()),
    })
    check.to_csv(OUT / 'ngs_easting_northing_check.csv', index=False, encoding='utf-8-sig')
    max_de = float(check['abs_diff_easting_m'].max())
    max_dn = float(check['abs_diff_northing_m'].max())
    du.check(max_de < 0.001 and max_dn < 0.001,
             f'NGS 681 点东/北坐标复现最大绝对差 < 1 mm（实测 {max_de*1000:.3f} mm / {max_dn*1000:.3f} mm，纯舍入）')
    row2 = check.iloc[1]
    print(f"  第 2 点 {row2['id']} -> ({row2['easting_pyproj']:.3f}, {row2['northing_pyproj']:.3f})；"
          f"全表最大残差 ({max_de*1000:.3f} mm, {max_dn*1000:.3f} mm)")

    # ---------- 步骤 4：成都中心点转换与错误示范 ----------
    print('[步骤 4] 成都中心点转换与错误示范 ...')
    chengdu = (104.0668, 30.5728)
    transforms = [
        ('EPSG:32648', 'WGS 84 / UTM zone 48N（成都正确带）', 32648),
        ('EPSG:3857', 'WGS 84 / Web Mercator（展示用，非面积/距离统计）', 3857),
        ('EPSG:26918', 'NAD83 / UTM zone 18N（错误示范：北美带）', 26918),
    ]
    rows = []
    for label, note, code in transforms:
        t = Transformer.from_crs('EPSG:4326', code, always_xy=True)
        x, y = t.transform(*chengdu)
        back = Transformer.from_crs(code, 'EPSG:4326', always_xy=True).transform(x, y)
        rows.append({
            'target_crs': label,
            'note': note,
            'x': round(float(x), 2),
            'y': round(float(y), 2),
            'back_lon': round(float(back[0]), 6),
            'back_lat': round(float(back[1]), 6),
            'roundtrip_ok': bool(abs(back[0] - chengdu[0]) < 1e-6 and abs(back[1] - chengdu[1]) < 1e-6),
        })
    tdf = pd.DataFrame(rows)
    tdf.to_csv(OUT / 'chengdu_transforms.csv', index=False, encoding='utf-8-sig')
    r32648, r3857, r26918 = tdf.iloc[0], tdf.iloc[1], tdf.iloc[2]
    du.check(abs(r32648['x'] - 410514.47) < 0.02 and abs(r32648['y'] - 3382629.69) < 0.02,
             '成都中心点 EPSG:32648 -> (410514.47, 3382629.69)')
    du.check(abs(r3857['x'] - 11584663.18) < 0.05 and abs(r3857['y'] - 3577392.49) < 0.05,
             '成都中心点 EPSG:3857 -> (11584663.18, 3577392.49)')
    du.check(abs(r26918['x'] - 589485.53) < 0.05 and abs(r26918['y'] - 16613300.19) < 0.05,
             '错误示范 EPSG:26918 -> (589485.53, 16613300.19)')
    du.check(bool(tdf['roundtrip_ok'].all()),
             '三组坐标转回 EPSG:4326 都回到原点——不能只靠“能转回去”判断投影用对')
    print('  32648: ({x}, {y}) | 3857: ({x2}, {y2}) | 错用 26918: ({x3}, {y3})'.format(
        x=r32648['x'], y=r32648['y'], x2=r3857['x'], y2=r3857['y'], x3=r26918['x'], y3=r26918['y']))

    # ---------- 步骤 5：量一量 0.01 度到底多大 ----------
    print('[步骤 5] 量一量 0.01 度到底多大（WGS84 椭球测地线）...')
    geod = Geod(ellps='WGS84')
    c = (104.0, 30.67)
    sq = Point(*c).buffer(0.01)
    xmin, ymin, xmax, ymax = sq.bounds
    east_m = geod.inv(c[0], c[1], xmax, c[1])[2]
    north_m = geod.inv(c[0], c[1], c[0], ymax)[2]
    area_km2 = abs(geod.polygon_area_perimeter(*sq.exterior.xy)[0]) / 1e6
    lon_1km = geod.inv(c[0], c[1], c[0] + 1, c[1])[2]
    lat_1km = geod.inv(c[0], c[1], c[0], c[1] + 1)[2]
    measure = {
        'center_lon': c[0], 'center_lat': c[1],
        'buffer_deg': 0.01,
        'bounds': [round(float(v), 4) for v in (xmin, ymin, xmax, ymax)],
        'east_km': round(east_m / 1000, 3),
        'north_km': round(north_m / 1000, 3),
        'square_area_km2': round(area_km2, 3),
        'deg_lon_per_km': round(1000 / lon_1km, 6),
        'deg_lat_per_km': round(1000 / lat_1km, 6),
        'note': '在 30.67°N，0.01° 经度约 0.958 km，0.01° 纬度约 1.109 km；0.01° 不是 1 km，也不是正圆。',
    }
    du.write_json(OUT / 'coordinate_measurements.json', measure)
    du.check(measure['east_km'] == 0.958 and measure['north_km'] == 1.109,
             '0.01° 在成都约东西 0.958 km、南北 1.109 km（与文案一致）')
    du.check(abs(measure['square_area_km2'] - 3.332) < 0.01, '0.01° 方形测地面积约 3.332 km²')
    print(f"  east_km={measure['east_km']} north_km={measure['north_km']} "
          f"square_area_km2={measure['square_area_km2']}")

    # ---------- 绘图：0.01° 陷阱 + NGS 复算残差 ----------
    print('[绘图] 生成 crs_projection_overview.png ...')
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.4), gridspec_kw={'width_ratios': [1.15, 1.0]})

    # 左图：把 0.01° 方形与真 1 km 圆变换到以中心为原点的 UTM 48N 局部坐标里比较
    t32648 = Transformer.from_crs('EPSG:4326', 'EPSG:32648', always_xy=True)
    cx, cy = t32648.transform(*c)
    circle = Point(0, 0).buffer(1000.0, quad_segs=64)
    sq_utm = gpd.GeoSeries([sq], crs=4326).to_crs(32648).iloc[0]
    sq_x = np.array(sq_utm.exterior.xy[0]) - cx
    sq_y = np.array(sq_utm.exterior.xy[1]) - cy
    ax = axes[0]
    ax.fill(sq_x / 1000, sq_y / 1000, color='#fde68a', alpha=0.75, edgecolor='#b45309', lw=1.6,
            label='在 EPSG:4326 上 buffer(0.01°)')
    ax.plot(np.array(circle.exterior.xy[0]) / 1000, np.array(circle.exterior.xy[1]) / 1000,
            color='#1d4ed8', lw=2.0, ls='--', label='真 1 km 圆（EPSG:32648，以中心为原点）')
    ax.plot([0], [0], marker='+', color='#111827', ms=11, mew=1.8)
    ax.annotate('', xy=(east_m / 1000, 0), xytext=(0, 0), arrowprops=dict(arrowstyle='<->', color='#b45309', lw=1.2))
    ax.text(east_m / 2000, -0.11, f'0.01° 经度 ≈ {east_m/1000:.3f} km', ha='center', va='top', fontsize=9, color='#92400e')
    ax.annotate('', xy=(0, north_m / 1000), xytext=(0, 0), arrowprops=dict(arrowstyle='<->', color='#b45309', lw=1.2))
    ax.text(0.06, north_m / 2000, f'0.01° 纬度\n≈ {north_m/1000:.3f} km', ha='left', va='center', fontsize=9, color='#92400e')
    ax.set_xlim(-1.35, 1.35); ax.set_ylim(-1.35, 1.35); ax.set_aspect('equal')
    ax.set_xlabel('东向偏移（km，相对成都 104.0°E, 30.67°N）'); ax.set_ylabel('北向偏移（km）')
    ax.set_title('在成都，0.01° 不是 1 km，更不是正圆', fontsize=12)
    ax.grid(alpha=0.25, ls=':')
    ax.legend(loc='lower right', fontsize=8, framealpha=0.92)
    ax.text(0.02, 0.97, f'{c[0]}°E, {c[1]}°N', transform=ax.transAxes, va='top', fontsize=8.5, color='#374151')

    # 右图：NGS 681 点复算残差（mm）分布
    de_mm = np.abs(check['abs_diff_easting_m'].to_numpy()) * 1000
    dn_mm = np.abs(check['abs_diff_northing_m'].to_numpy()) * 1000
    ax2 = axes[1]
    ax2.hist(np.sqrt(de_mm ** 2 + dn_mm ** 2), bins=30, color='#0f766e', alpha=0.82, edgecolor='white', lw=0.6)
    ax2.axvline(max(de_mm.max(), dn_mm.max()), color='#b91c1c', ls='--', lw=1.5,
                label=f'单轴最大残差 {max(de_mm.max(), dn_mm.max()):.3f} mm')
    ax2.set_xlabel('复算坐标与 NGS 表值的平面偏差（mm）'); ax2.set_ylabel('控制点数')
    ax2.set_title('pyproj 复现 NGS easting/northing：681 点亚毫米级', fontsize=12)
    ax2.grid(axis='y', alpha=0.25, ls=':')
    ax2.legend(fontsize=8.5, loc='upper right')
    ax2.text(0.02, 0.96, f'水平基准：NAD 83；投影：EPSG:26918\n最大东向差 {max_de*1000:.3f} mm，北向差 {max_dn*1000:.3f} mm',
             transform=ax2.transAxes, va='top', fontsize=8.5, color='#374151')
    fig.suptitle('1-02 坐标系与投影：0.01° 尺度陷阱 与 控制点坐标复算', fontsize=14, fontweight='bold')
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    du.add_figure_note(fig, '数据：课程数据包 07_测量控制点（NOAA/NGS，CC0 1.0）与坐标换算；投影：EPSG:4326 / 26918 / 32648。'
                            '仅教学演示，不作测量依据。', y=0.005, fontsize=7.8)
    du.save_fig(fig, OUT / 'crs_projection_overview.png', dpi=150)

    # ---------- 坐标体检表（作业支撑） ----------
    checklist_lines = [
        '# 1-02 坐标体检表（作业参考样例）',
        '',
        '> 本表由 run.py 根据课程数据实时生成，可直接对照作业要求“至少 3 份数据，列文件名、图层、CRS、坐标范围、单位、是否可做米制缓冲”。',
        '',
        '| 文件 | 图层 | 要素数 | CRS 标签 | 坐标范围 (minx, miny, maxx, maxy) | 单位 | 能否直接做米制缓冲 | 结论 |',
        '|---|---|---:|---|---|---|---|---|',
    ]
    for row in audit_rows:
        if row['file'].endswith('columbus_neighborhoods.gpkg') or row['layer'] in (
                'land', 'places', 'rivers', 'lakes', 'parks', 'hospitals', 'roads', 'pois', 'control_points'):
            b = f"({row['bounds_minx']}, {row['bounds_miny']}, {row['bounds_maxx']}, {row['bounds_maxy']})"
            checklist_lines.append(
                f"| {row['file']} | {row['layer']} | {row['feature_count']} | {row['crs_label']} | {b} | {row['unit']} | {row['can_metric_buffer_directly']} | {row['verdict']} |"
            )
    checklist_lines += [
        '',
        '## 三道投影选择题（参考要点）',
        '',
        '1. **UTM 带号**：成都 104.07°E 位于 UTM 48N（(104.07+180)/6 = 47.3 → 48），对应 WGS 84 / UTM zone 48N → EPSG:32648；北美华盛顿特区约 -77.04°W 位于 UTM 18N，EPSG:26918（NAD83）或 32618（WGS84），本课程 NGS 表值用 26918。',
        '2. **EPSG:4326 与 EPSG:3857**：4326 是经纬度（度），3857 是 Web Mercator（米，展示切片用，高纬面积/距离明显放大）。面积、缓冲、距离统计应在局部米制投影（如 32648）上做，3857 仅用于网页底图显示。',
        '3. **NAD83 与 CGCS2000**：两者都是现代地心基准，在厘米级工程上不能直接混用；NAD83 对齐北美板块（NAD83(2011)），CGCS2000 对齐欧亚板块，中国境内不能拿 NAD83 控制点当本地控制点。本课程 NGS 点是华盛顿特区 NAD83/NAVD88，只作已知点验算。',
        '',
        '## 实测自检',
        '',
        f"- 成都中心点 (104.0668, 30.5728) → EPSG:32648 = ({r32648['x']}, {r32648['y']})；EPSG:3857 = ({r3857['x']}, {r3857['y']})。",
        f"- NGS 681 点复现最大绝对差：东向 {max_de*1000:.3f} mm，北向 {max_dn*1000:.3f} mm（仅为源表 3 位小数舍入）。",
        f"- 0.01° 在成都：东西 {measure['east_km']} km、南北 {measure['north_km']} km；1 km 经度差约 {measure['deg_lon_per_km']}°，1 km 纬度差约 {measure['deg_lat_per_km']}°。",
        '',
        '## 步骤 6（选做）QGIS 叠加预演',
        '',
        'QGIS GUI 在本机未安装/未在 PATH 中，本示例未实跑该步（环境前提）。预演步骤见 qgis/overlay_check.md；本脚本的 crs_audit.csv、chengdu_transforms.csv 可直接作为 QGIS 中图层坐标系与重投影对照的靶值。',
    ]
    du.write_text(OUT / 'coordinate_checklist.md', '\n'.join(checklist_lines) + '\n')

    # ---------- summary.json ----------
    summary = {
        'episode': '1-02',
        'title': '为什么你的地图会歪？10 分钟讲透坐标系和投影',
        'status': 'ok',
        'steps_verified_locally': [
            '步骤 1：读取四份数据的 CRS 与坐标范围',
            '步骤 2：核对 NGS 控制点的属性与基准',
            '步骤 3：用 pyproj 复现 NGS 的 easting/northing',
            '步骤 4：成都中心点转换与“错误示范”',
            '步骤 5：量一量 0.01 度到底多大',
        ],
        'steps_environment_only': [
            '步骤 6（选做）：QGIS 叠加目视复核（环境前提，未在本机实跑；提供 qgis/overlay_check.md 预演说明）',
        ],
        'audit_layer_count': len(audit_rows),
        'columbus_note': {
            'crs_label': col['crs_label'],
            'bounds': [col['bounds_minx'], col['bounds_miny'], col['bounds_maxx'], col['bounds_maxy']],
            'conclusion': 'Columbus 标签 EPSG:4326 但数值为局部平面坐标；不得作位置图，不得据此计算真实面积/距离。',
        },
        'ngs_control_points': {
            'count': int(len(cp)),
            'horizontal_datum': ngs_attr['horizontal_datum'],
            'vertical_datum': ngs_attr['vertical_datum'],
            'elev_m_nonnull': ngs_attr['elev_m_nonnull'],
            'elev_m_min': ngs_attr['elev_m_min'],
            'elev_m_max': ngs_attr['elev_m_max'],
            'ellipsoid_height_m_nonnull': ngs_attr['ellipsoid_height_m_nonnull'],
            'first_row': {'id': 'AH7372', 'easting': 323377.741, 'northing': 4306851.99},
            'second_row_pyproj': {'id': str(row2['id']), 'easting': float(row2['easting_pyproj']), 'northing': float(row2['northing_pyproj'])},
            'max_abs_diff_easting_m': round(max_de, 6),
            'max_abs_diff_northing_m': round(max_dn, 6),
            'rounding_note': '最大残差约 0.0005 m，来自 NGS 表值三位小数舍入，属毫米级/亚毫米级一致。',
        },
        'chengdu_center_transforms': rows,
        'buffer_001deg': measure,
        'files': [],
    }
    for name in ['crs_audit.csv', 'ngs_attributes.json', 'ngs_easting_northing_check.csv', 'chengdu_transforms.csv',
                 'coordinate_measurements.json', 'coordinate_checklist.md', 'crs_projection_overview.png']:
        p = OUT / name
        summary['files'].append({'path': f'outputs/{name}', 'bytes': p.stat().st_size})
    du.write_json(OUT / 'summary.json', summary)
    print('[完成] 关键数字与产物已写入 outputs/summary.json')
    print(f"  summary: layers={len(audit_rows)}, NGS={len(cp)}, max_diff_mm=({max_de*1000:.3f}, {max_dn*1000:.3f}), "
          f"0.01deg=({measure['east_km']} km E, {measure['north_km']} km N)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
