# -*- coding: utf-8 -*-
"""1-14｜DuckDB Spatial：不装 PostGIS 也能做空间 SQL

从仓库根运行：python 示例/第一季/1-14/run.py
读取课程真实数据（成都 OSM、USGS 地震目录），在本机 DuckDB Spatial 中复现文案 5 条 SQL、
GPKG / GeoParquet 导出边界与 2 张图；PostGIS 仅生成对照 SQL/Compose 配置，不在本机执行。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in EP_DIR.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

import duckdb  # noqa: E402
import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.ticker import FormatStrFormatter  # noqa: E402
from pyproj import Transformer  # noqa: E402
from shapely.geometry import Point  # noqa: E402

OUT = du.ensure_dir(EP_DIR / 'outputs')
TMP = du.ensure_dir(EP_DIR / '_tmp')
SQL_DIR = EP_DIR / 'sql'
CONFIG_DIR = EP_DIR / 'config'

OSM = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
PARKS_GEOJSON = du.data_path('02_城市OSM', 'parks.geojson')
EQ = du.data_path('11_地震事件', 'usgs_earthquakes_2015_2024_m45.gpkg')
REF = (104.051, 30.666)       # 宽窄巷子参考坐标
TIANFU = (104.066, 30.657)    # 天府广场（交叉验证）
SICHUAN_BOX = (102.5, 29.5, 105.5, 32.0)


def sql_path(p: Path) -> str:
    """DuckDB SQL 里的路径用正斜杠，避免 Windows 反斜杠转义。"""
    return str(p.resolve()).replace('\\', '/')


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-14 DuckDB Spatial ==')
    con = duckdb.connect()
    try:
        con.execute('LOAD spatial')
    except Exception:
        print('spatial 扩展未加载，尝试 INSTALL spatial（需联网）...')
        con.execute('INSTALL spatial')
        con.execute('LOAD spatial')
    con.execute('SET geometry_always_xy = true')

    # ---------- 步骤 1：扩展状态 ----------
    ext = con.execute(
        "SELECT extension_name, loaded, installed FROM duckdb_extensions() WHERE extension_name = 'spatial'"
    ).fetchall()
    ext_row = ext[0]
    point_txt = con.execute('SELECT ST_AsText(ST_Point(104.06, 30.67))').fetchone()[0]
    du.check(ext_row[1] is True and ext_row[2] is True, f"spatial 扩展 loaded/installed = {ext_row[1]}/{ext_row[2]}")
    du.check(point_txt == 'POINT (104.06 30.67)', f'ST_AsText(ST_Point) = {point_txt}')
    print('步骤1 扩展:', ext_row, '| ST_AsText:', point_txt)

    # ---------- 步骤 2：图层与地震数据 ----------
    osm_p = sql_path(OSM)
    eq_p = sql_path(EQ)
    layers = {}
    for layer in ['parks', 'hospitals', 'roads', 'pois', 'water', 'universities']:
        layers[layer] = int(con.execute(f"SELECT count(*) FROM ST_Read('{osm_p}', layer='{layer}')").fetchone()[0])
    du.check(layers == {'parks': 352, 'hospitals': 129, 'roads': 7685, 'pois': 6942, 'water': 160, 'universities': 37},
             f'OSM 六图层计数 = {layers}')
    year_rows = con.execute(
        f"SELECT year, count(*) FROM ST_Read('{eq_p}') GROUP BY year ORDER BY year"
    ).fetchall()
    years = {int(y): int(n) for y, n in year_rows}
    eq_total = int(con.execute(f"SELECT count(*) FROM ST_Read('{eq_p}')").fetchone()[0])
    time_min, time_max = con.execute(f"SELECT min(time_utc), max(time_utc) FROM ST_Read('{eq_p}')").fetchone()
    du.check(eq_total == 66453 and sum(years.values()) == eq_total, f'地震总数 {eq_total} = 分年之和 {sum(years.values())}')
    print('步骤2 图层:', layers)
    print('步骤2 地震分年:', years, '| 总数:', eq_total, '| 时间范围:', time_min, '~', time_max)

    # ---------- 步骤 3：SQL 1–2 公园统计与面积 Top3 ----------
    park_stat = con.execute(f"""
        SELECT count(*) AS n,
               count(*) FILTER (WHERE name IS NOT NULL AND name <> '') AS named,
               round(sum(CAST(area_m2 AS DOUBLE)) / 1e6, 3) AS km2
        FROM ST_Read('{osm_p}', layer='parks')
    """).fetchone()
    top3 = con.execute(f"""
        SELECT name, round(CAST(area_m2 AS DOUBLE) / 1e4, 1) AS ha
        FROM ST_Read('{osm_p}', layer='parks')
        ORDER BY CAST(area_m2 AS DOUBLE) DESC LIMIT 3
    """).fetchall()
    big_rows = con.execute(f"""
        SELECT name, round(CAST(area_m2 AS DOUBLE) / 1e6, 3) AS km2
        FROM ST_Read('{osm_p}', layer='parks')
        WHERE CAST(area_m2 AS DOUBLE) >= 1000000
        ORDER BY CAST(area_m2 AS DOUBLE) DESC
    """).fetchall()
    du.check(park_stat == (352, 135, 13.445), f'公园统计 = {park_stat}')
    du.check(top3[0] == ('凤凰山公园', 150.3) and top3[1] == ('百仁城市文化公园', 112.6) and top3[2] == ('成都露天音乐公园', 38.5),
             f'面积 Top3 = {top3}')
    du.check(len(big_rows) == 2 and {r[0] for r in big_rows} == {'凤凰山公园', '百仁城市文化公园'},
             f'≥1 km² 公园 = {big_rows}')
    print('步骤3 公园统计:', park_stat, '| Top3:', top3, '| ≥1km²:', big_rows)

    # ---------- 步骤 4：SQL 3–4 距离与 DWithin ----------
    pt_expr = f"ST_Transform(ST_SetCRS(ST_Point({REF[0]}, {REF[1]}), 'EPSG:4326'), 'EPSG:32648')"
    near_hosp = con.execute(f"""
        SELECT name, round(ST_Distance(ST_Transform(geom, 'EPSG:32648'), {pt_expr}), 1) AS d
        FROM ST_Read('{osm_p}', layer='hospitals') ORDER BY d LIMIT 3
    """).fetchall()
    near_parks = con.execute(f"""
        SELECT coalesce(name, '(未命名)') AS name,
               round(ST_Distance(ST_Transform(geom, 'EPSG:32648'), {pt_expr}), 1) AS d
        FROM ST_Read('{osm_p}', layer='parks') ORDER BY d LIMIT 3
    """).fetchall()
    within_1k = int(con.execute(f"""
        SELECT count(*) FROM ST_Read('{osm_p}', layer='parks')
        WHERE ST_DWithin(ST_Transform(geom, 'EPSG:32648'), {pt_expr}, 1000)
    """).fetchone()[0])
    du.check(near_hosp[0] == ('成都市妇女儿童中心医院实业街院区', 362.0), f'最近医院 = {near_hosp[0]}')
    du.check(within_1k == 7, f'宽窄巷子 1 km 内公园 = {within_1k}')
    pt_tf = f"ST_Transform(ST_SetCRS(ST_Point({TIANFU[0]}, {TIANFU[1]}), 'EPSG:4326'), 'EPSG:32648')"
    tf_within_1k = int(con.execute(f"""
        SELECT count(*) FROM ST_Read('{osm_p}', layer='parks')
        WHERE ST_DWithin(ST_Transform(geom, 'EPSG:32648'), {pt_tf}, 1000)
    """).fetchone()[0])
    tf_near_hosp = con.execute(f"""
        SELECT name, round(ST_Distance(ST_Transform(geom, 'EPSG:32648'), {pt_tf}), 1) AS d
        FROM ST_Read('{osm_p}', layer='hospitals') ORDER BY d LIMIT 1
    """).fetchone()
    print('步骤4 最近医院:', near_hosp)
    print('步骤4 最近公园:', near_parks, '| 1km 内公园:', within_1k)
    print('步骤4 交叉验证(天府广场): 1km 内公园', tf_within_1k, '| 最近医院', tf_near_hosp)

    # ---------- 步骤 5：SQL 5 地震统计与四川矩形 ----------
    zone_expr = ("ST_SetCRS(ST_GeomFromText('POLYGON((102.5 29.5, 105.5 29.5, 105.5 32.0, "
                 "102.5 32.0, 102.5 29.5))'), 'EPSG:4326')")
    quake_global = con.execute(f"""
        SELECT count(*) AS n, round(min(mag), 2) AS mmin, round(max(mag), 2) AS mmax,
               count(*) FILTER (WHERE mag >= 6) AS ge6,
               count(*) FILTER (WHERE depth_km < 70) AS shallow
        FROM ST_Read('{eq_p}')
    """).fetchone()
    sichuan_n = int(con.execute(f"""
        SELECT count(*) FROM ST_Read('{eq_p}')
        WHERE ST_Intersects(ST_SetCRS(geom, 'EPSG:4326'), {zone_expr})
    """).fetchone()[0])
    sichuan_top = con.execute(f"""
        SELECT place, mag, year, depth_km FROM ST_Read('{eq_p}')
        WHERE ST_Intersects(ST_SetCRS(geom, 'EPSG:4326'), {zone_expr})
        ORDER BY mag DESC LIMIT 3
    """).fetchall()
    global_top = con.execute(f"""
        SELECT place, mag, depth_km, year, time_utc FROM ST_Read('{eq_p}') ORDER BY mag DESC LIMIT 1
    """).fetchone()
    du.check(quake_global == (66453, 4.5, 8.3, 1237, 52398), f'全球地震统计 = {quake_global}')
    du.check(sichuan_n == 31, f'四川矩形内地震 = {sichuan_n}')
    du.check(global_top[1] == 8.3 and global_top[3] == 2015, f'全球最大地震 = {global_top}')
    print('步骤5 全球:', quake_global, '| 四川矩形:', sichuan_n)
    print('步骤5 四川 Top3:', sichuan_top, '| 全球最大:', global_top)

    # ---------- 步骤 6：导出 GPKG 与 GeoParquet ----------
    gpkg = OUT / 'parks_big.gpkg'
    if gpkg.exists():
        gpkg.unlink()
    con.execute(f"""
        COPY (SELECT name, CAST(area_m2 AS DOUBLE) AS area_m2, geom
              FROM ST_Read('{osm_p}', layer='parks')
              WHERE CAST(area_m2 AS DOUBLE) >= 1000000)
        TO '{sql_path(gpkg)}' WITH (FORMAT GDAL, DRIVER 'GPKG')
    """)
    gpkg_read = con.execute(f"SELECT count(*), string_agg(name, ', ' ORDER BY name) FROM ST_Read('{sql_path(gpkg)}')").fetchone()
    du.check(gpkg_read[0] == 2 and '凤凰山公园' in gpkg_read[1] and '百仁城市文化公园' in gpkg_read[1],
             f'GPKG 读回 = {gpkg_read}')

    geopp = OUT / 'parks.geoparquet'
    if geopp.exists():
        geopp.unlink()
    ogr2ogr = shutil.which('ogr2ogr')
    geoparquet_info = {'generated': False}
    if ogr2ogr:
        proc = subprocess.run(
            [ogr2ogr, '-f', 'Parquet', str(geopp), str(PARKS_GEOJSON), '-lco', 'GEOMETRY_ENCODING=WKB'],
            capture_output=True, text=True, encoding='utf-8', errors='replace'
        )
        if proc.returncode == 0 and geopp.exists():
            gp_count = int(con.execute(f"SELECT count(*) FROM read_parquet('{sql_path(geopp)}')").fetchone()[0])
            geoparquet_info = {
                'generated': True,
                'tool': 'ogr2ogr -f Parquet -lco GEOMETRY_ENCODING=WKB',
                'bytes': geopp.stat().st_size,
                'read_parquet_count': gp_count,
            }
            du.check(gp_count == 352, f'GeoParquet read_parquet 计数 = {gp_count}')
    else:
        geoparquet_info = {'generated': False, 'error': 'ogr2ogr 不在 PATH'}

    plain = TMP / 'parks_plain.parquet'
    if plain.exists():
        plain.unlink()
    con.execute(f"""
        COPY (SELECT name, CAST(area_m2 AS DOUBLE) AS area_m2
              FROM ST_Read('{osm_p}', layer='parks'))
        TO '{sql_path(plain)}' (FORMAT PARQUET)
    """)
    plain_err = None
    plain_err_raw = None
    try:
        con.execute(f"SELECT count(*) FROM ST_Read('{sql_path(plain)}')").fetchall()
    except Exception as exc:
        plain_err_raw = str(exc).splitlines()[0]
        plain_err = 'IO Error: Could not open GDAL dataset' if 'Could not open GDAL dataset' in plain_err_raw else plain_err_raw.split(':')[0]
    du.check(plain_err is not None and 'Could not open GDAL dataset' in plain_err,
             f'普通 Parquet 的 ST_Read 报错边界已复现: {plain_err[:80]}')
    if plain.exists():
        plain.unlink()
    print('步骤6 GPKG:', gpkg_read, '| GeoParquet:', geoparquet_info, '| 普通 Parquet ST_Read:', plain_err_raw)

    # ---------- 步骤 7：PostGIS 对照（仅生成/检查预演配置，不执行） ----------
    postgis_sql = SQL_DIR / 'postgis_equivalent.sql'
    compose = CONFIG_DIR / 'postgis_compose.yml'
    postgis_info = {
        'executed': False,
        'reason': '本机未安装 Docker 与 PostgreSQL/PostGIS 服务端；仅生成对照 SQL 与 Compose 配置，未实跑',
        'sql_file': 'sql/postgis_equivalent.sql',
        'compose_file': 'config/postgis_compose.yml',
        'sql_exists': postgis_sql.is_file(),
        'compose_exists': compose.is_file(),
        'docker_available': shutil.which('docker') is not None,
    }
    print('步骤7 PostGIS 预演配置:', postgis_info)

    # ---------- 图 1：宽窄巷子 1 km 公园与最近医院 ----------
    plt, font = du.setup_matplotlib()
    parks = gpd.read_file(OSM, layer='parks')
    hosps = gpd.read_file(OSM, layer='hospitals')
    ref_utm = Transformer.from_crs('EPSG:4326', 'EPSG:32648', always_xy=True)
    rx, ry = ref_utm.transform(*REF)
    ref_pt = gpd.GeoDataFrame({'name': ['宽窄巷子参考点']}, geometry=[Point(REF[0], REF[1])], crs='EPSG:4326')
    buf_utm = gpd.GeoSeries([Point(rx, ry)], crs='EPSG:32648').buffer(1000).to_crs('EPSG:4326')
    near_park_names = [r[0] for r in near_parks if r[0] != '(未命名)']
    park_near = parks[parks['name'].isin(near_park_names)]

    fig = plt.figure(figsize=(12.5, 5.6))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.55, 1.0], height_ratios=[1, 1], wspace=0.28, hspace=0.55)
    ax = fig.add_subplot(gs[:, 0])
    parks.plot(ax=ax, color='#bbf7d0', edgecolor='#15803d', linewidth=0.3, alpha=0.85, label=f'成都公园（{len(parks)} 个）')
    park_near.plot(ax=ax, color='#fb923c', edgecolor='#c2410c', linewidth=0.8, label='1 km 内公园')
    buf_utm.plot(ax=ax, facecolor='none', edgecolor='#dc2626', linestyle='--', linewidth=1.2, label='1 km 缓冲区（EPSG:32648）')
    hosps.plot(ax=ax, color='#2563eb', marker='+', markersize=18, linewidth=0.8, label=f'医院（{len(hosps)} 个）')
    ref_pt.plot(ax=ax, color='#dc2626', marker='*', markersize=180, zorder=5, label='宽窄巷子参考点')
    for _, row in park_near.iterrows():
        if row['name']:
            p = row.geometry.representative_point()
            ax.annotate(row['name'], (p.x, p.y), fontsize=7.5, color='#7c2d12', xytext=(3, 3),
                        textcoords='offset points')
    ax.set_xlim(REF[0] - 0.032, REF[0] + 0.032)
    ax.set_ylim(REF[1] - 0.024, REF[1] + 0.024)
    ax.set_title('宽窄巷子 1 km 内公园与最近医院（DuckDB Spatial 结果落图）', fontsize=12)
    ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
    ax.xaxis.set_major_formatter(FormatStrFormatter('%.3f'))
    ax.yaxis.set_major_formatter(FormatStrFormatter('%.3f'))
    ax.legend(loc='lower left', fontsize=7.5, framealpha=0.92)
    ax.grid(alpha=0.25, linestyle=':')

    ax1 = fig.add_subplot(gs[0, 1])
    names = [r[0] for r in top3][::-1]; ha = [r[1] for r in top3][::-1]
    bars = ax1.barh(names, ha, color=['#86efac', '#4ade80', '#16a34a'])
    ax1.set_title('面积 Top3 公园（ha）', fontsize=11)
    ax1.set_xlabel('面积（公顷）')
    for b, v in zip(bars, ha):
        ax1.text(v + 1.5, b.get_y() + b.get_height() / 2, f'{v:.1f}', va='center', fontsize=8.5)
    ax1.set_xlim(0, max(ha) * 1.22)

    ax2 = fig.add_subplot(gs[1, 1])
    hn = [r[0] for r in near_hosp][::-1]; hd = [r[1] for r in near_hosp][::-1]
    short = [n if len(n) <= 13 else n[:12] + '…' for n in hn]
    bars = ax2.barh(short, hd, color='#93c5fd')
    ax2.set_title('最近 3 家医院（m，UTM 48N 距离）', fontsize=11)
    ax2.set_xlabel('距离（米）')
    for b, v in zip(bars, hd):
        ax2.text(v + 8, b.get_y() + b.get_height() / 2, f'{v:.1f}', va='center', fontsize=8.5)
    ax2.set_xlim(0, max(hd) * 1.28)
    du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0）· 成都 OSM 六图层；参考点 (104.051, 30.666) · 距离在 EPSG:32648 下计算 · 本示例制图',
                       y=-0.01)
    du.save_fig(fig, OUT / 'parks_analysis.png')

    # ---------- 图 2：全球地震与四川矩形 / 分年计数 ----------
    eq_df = con.execute(f"SELECT lat, lon, depth_km, mag, year FROM ST_Read('{eq_p}')").fetchdf()
    fig = plt.figure(figsize=(12.8, 5.8))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.55, 1.0], wspace=0.42)
    ax = fig.add_subplot(gs[0, 0])
    sc = ax.scatter(eq_df['lon'], eq_df['lat'], c=eq_df['depth_km'], s=(eq_df['mag'] - 4.0) ** 2 * 0.8 + 0.6,
                    cmap='viridis_r', alpha=0.45, linewidths=0, vmin=0, vmax=300, rasterized=True)
    x0, y0, x1, y1 = SICHUAN_BOX
    ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color='#dc2626', linewidth=1.8, label='四川筛选矩形 102.5–105.5°E, 29.5–32.0°N')
    ax.scatter([104.066], [30.657], color='#f97316', marker='*', s=90, zorder=5, label='成都（参考）')
    ax.set_xlim(-180, 180); ax.set_ylim(-65, 80)
    ax.set_title(f'USGS 全球 M≥4.5 地震（2015–2024，n={eq_total:,}）', fontsize=12)
    ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
    ax.grid(alpha=0.25, linestyle=':')
    cb = fig.colorbar(sc, ax=ax, pad=0.015, fraction=0.035)
    cb.set_label('震源深度（km）', fontsize=9)
    ax.legend(loc='lower left', fontsize=8, framealpha=0.92)
    ax.text(0.99, 0.02, f'四川矩形内：{sichuan_n} 条\n最大：{global_top[0]} M{global_top[1]:.1f}', transform=ax.transAxes,
            ha='right', va='bottom', fontsize=8.5, bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor='#cbd5e1', alpha=0.92))

    axb = fig.add_subplot(gs[0, 1])
    yrs = list(years.keys()); cnt = [years[y] for y in yrs]
    colors = ['#f59e0b' if y == 2024 else '#60a5fa' for y in yrs]
    bars = axb.bar([str(y) for y in yrs], cnt, color=colors)
    for b, v in zip(bars, cnt):
        axb.text(b.get_x() + b.get_width() / 2, v + 110, f'{v:,}', ha='center', fontsize=7.2, rotation=90)
    axb.set_title('地震记录数按年（2024 年仅 141 条，抓取不完整）', fontsize=11)
    axb.set_xlabel('年份'); axb.set_ylabel('记录数')
    axb.set_ylim(0, max(cnt) * 1.22)
    axb.tick_params(axis='x', rotation=45, labelsize=8)
    axb.annotate('镜像抓取时点仅覆盖 2024 年初\n不可解读为“地震减少”', xy=(8, 141), xytext=(3.2, 5200),
                 fontsize=8.2, color='#b45309', arrowprops=dict(arrowstyle='->', color='#b45309'))
    du.add_figure_note(fig, '数据：USGS Earthquake Catalog（ANSS ComCat，公有领域；经 GitHub 镜像获取）· 2015-01-01–2024-12-31，M≥4.5，66,453 条 · 本示例制图',
                       y=-0.02)
    du.save_fig(fig, OUT / 'earthquakes_analysis.png')

    # ---------- 结果文本与 summary ----------
    results_md = [
        '# 1-14 DuckDB Spatial 实测结果',
        '',
        f'- DuckDB：{duckdb.__version__}；spatial 扩展 loaded={ext_row[1]} installed={ext_row[2]}；geometry_always_xy = true',
        f'- 参考点：宽窄巷子 ({REF[0]}, {REF[1]})；天府广场 ({TIANFU[0]}, {TIANFU[1]})；距离均先投影到 EPSG:32648（UTM 48N）',
        '',
        '## 步骤 2 图层与地震',
        '',
        '| 图层 | 要素数 |',
        '|---|---:|',
        *[f'| {k} | {v} |' for k, v in layers.items()],
        '',
        f'- 地震总数：{eq_total:,}；时间范围 {time_min} ~ {time_max}',
        '- 分年：' + '，'.join(f'{y}: {n:,}' for y, n in years.items()),
        '',
        '## 步骤 3 公园统计',
        '',
        f'- 公园 {park_stat[0]} 个；有名称 {park_stat[1]} 个；面积合计 {park_stat[2]} km²（按 area_m2 字符串 CAST 为 DOUBLE）',
        '- 面积 Top3：' + '；'.join(f'{n} {a} ha' for n, a in top3),
        f'- 面积 ≥ 1 km²：{len(big_rows)} 个 —— ' + '、'.join(f'{n}（{a} km²）' for n, a in big_rows),
        '',
        '## 步骤 4 距离与 DWithin',
        '',
        '- 最近 3 家医院（m）：' + '；'.join(f'{n} {d}' for n, d in near_hosp),
        '- 最近 3 个公园（m）：' + '；'.join(f'{n} {d}' for n, d in near_parks),
        f'- 宽窄巷子 1 km 内公园：{within_1k} 个（ST_DWithin，EPSG:32648 米制）',
        f'- 交叉验证：天府广场 1 km 内公园 {tf_within_1k} 个；最近医院 {tf_near_hosp[0]} {tf_near_hosp[1]} m',
        '',
        '## 步骤 5 地震空间筛选',
        '',
        f'- 全球：{quake_global[0]:,} 条，震级 {quake_global[1]}–{quake_global[2]}，≥6 级 {quake_global[3]:,} 条，深度 <70 km {quake_global[4]:,} 条',
        f'- 四川矩形（102.5–105.5°E, 29.5–32.0°N）：{sichuan_n} 条',
        '- 四川矩形 Top3：' + '；'.join(f'{p} M{m} ({y}, 深度 {d} km)' for p, m, y, d in sichuan_top),
        f'- 全球最大：{global_top[0]} M{global_top[1]}（{global_top[4]}，深度 {global_top[2]} km）',
        '',
        '## 步骤 6 导出与边界',
        '',
        f'- outputs/parks_big.gpkg：读回 {gpkg_read[0]} 条 —— {gpkg_read[1]}',
        f'- outputs/parks.geoparquet：{geoparquet_info}',
        f'- 普通 Parquet 边界：DuckDB COPY ... (FORMAT PARQUET) 后用 ST_Read 读回报错：{plain_err}；不能当 GeoParquet 交付。',
        '',
        '## 步骤 7 PostGIS 对照（环境前提，未在本机实跑）',
        '',
        '- 本机无 Docker / PostgreSQL 服务端；sql/postgis_equivalent.sql 与 config/postgis_compose.yml 仅作为目标环境预演配置。',
        '- 同题基准结果：parks 352、≥1 km² 公园 2 个、最近医院 362.0 m、1 km 内公园 7 个、四川矩形内 31 条。',
        '',
    ]
    du.write_text(OUT / 'results.md', '\n'.join(results_md))

    summary = {
        'episode': '1-14',
        'title': 'DuckDB Spatial：不装 PostGIS 也能做空间 SQL',
        'duckdb_version': duckdb.__version__,
        'spatial_extension': {'name': ext_row[0], 'loaded': bool(ext_row[1]), 'installed': bool(ext_row[2])},
        'geometry_always_xy': True,
        'reference_point': {'name': '宽窄巷子', 'lon': REF[0], 'lat': REF[1], 'projected_crs': 'EPSG:32648'},
        'osm_layers': layers,
        'earthquakes': {
            'total': eq_total,
            'by_year': {str(k): v for k, v in years.items()},
            'time_min_utc': time_min, 'time_max_utc': time_max,
            'mag_min': quake_global[1], 'mag_max': quake_global[2],
            'ge6': quake_global[3], 'shallow_lt70km': quake_global[4],
            'sichuan_rectangle': {'bbox': list(SICHUAN_BOX), 'count': sichuan_n, 'top3': [
                {'place': p, 'mag': float(m), 'year': int(y), 'depth_km': float(d)} for p, m, y, d in sichuan_top]},
            'global_max': {'place': global_top[0], 'mag': float(global_top[1]), 'depth_km': float(global_top[2]),
                           'year': int(global_top[3]), 'time_utc': global_top[4]},
            'caveat': '2024 年仅 141 条，为镜像抓取时点导致，不能解读为全年或趋势',
        },
        'parks': {
            'count': park_stat[0], 'named': park_stat[1], 'area_km2': park_stat[2],
            'top3': [{'name': n, 'ha': float(a)} for n, a in top3],
            'ge_1km2': [{'name': n, 'km2': float(a)} for n, a in big_rows],
        },
        'distance_utm48n': {
            'nearest_hospitals': [{'name': n, 'm': float(d)} for n, d in near_hosp],
            'nearest_parks': [{'name': n, 'm': float(d)} for n, d in near_parks],
            'parks_within_1km': within_1k,
            'tianfu_crosscheck': {'parks_within_1km': tf_within_1k,
                                  'nearest_hospital': {'name': tf_near_hosp[0], 'm': float(tf_near_hosp[1])}},
        },
        'exports': {
            'gpkg': {'file': 'outputs/parks_big.gpkg', 'readback_count': gpkg_read[0], 'names': gpkg_read[1]},
            'geoparquet': geoparquet_info,
            'plain_parquet_st_read_error': plain_err,
        },
        'postgis_demo': postgis_info,
        'figures': ['outputs/parks_analysis.png', 'outputs/earthquakes_analysis.png'],
        'outputs': ['outputs/summary.json', 'outputs/results.md', 'outputs/parks_analysis.png',
                    'outputs/earthquakes_analysis.png', 'outputs/parks_big.gpkg', 'outputs/parks.geoparquet'],
        'checks_passed': True,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    if TMP.exists():
        shutil.rmtree(TMP, ignore_errors=True)
    print(f'完成 1-14：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
