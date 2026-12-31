# -*- coding: utf-8 -*-
"""2-16 GeoServer 进阶与矢量瓦片：权限、SLD、缓存、MVT（本机可运行示例）。

本机已实测（真实课程数据 + GDAL/ogr2ogr）：
- 数据核对：earthquakes 66,453 条、roads 7,685 条、CRS、字段、年份/震级/深度/道路长度
- MVT 导出：ogr2ogr -f MVT roads（MINZOOM=10, MAXZOOM=14, LAYER=roads）→ 83 个文件；回读最大瓦片
- 发布包：Shapefile zip（roads.zip）；SLD/Compose/REST 请求体静态校验

环境前提（未在本机实跑，不声称成功）：
- GeoServer 3.0.2 启动、REST 发布、WFS/WMS、权限规则、GWC 缓存与 MVT 服务（本机无 Docker/GeoServer，Java 25）
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True

import geopandas as gpd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

from osgeo import gdal

gdal.UseExceptions()

OUT = du.ensure_dir(HERE / 'outputs')
PUB = du.ensure_dir(HERE / 'publish')
CFG = HERE / 'config'
SCRIPTS = HERE / 'scripts'
OSM = REPO_ROOT / '数据/02_城市OSM/chengdu_osm.gpkg'
QUAKES = REPO_ROOT / '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg'
YEARS = list(range(2015, 2025))


def run_cmd(cmd: list[str], log: list[str]) -> subprocess.CompletedProcess:
    log.append('$ ' + ' '.join(cmd))
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    if proc.stdout.strip():
        log.append(proc.stdout.strip()[-2000:])
    if proc.stderr.strip():
        log.append('[stderr] ' + proc.stderr.strip()[-1200:])
    log.append(f'[exit {proc.returncode}]')
    return proc


def main() -> int:
    t0 = time.time()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    log: list[str] = []
    print('[2-16] 步骤 0：数据核对 ...')

    roads = gpd.read_file(str(OSM), layer='roads')
    quakes = gpd.read_file(str(QUAKES), layer='earthquakes')
    du.check(len(quakes) == 66453, f'earthquakes 66,453 条（实际 {len(quakes):,}）')
    du.check(len(roads) == 7685, f'roads 7,685 条（实际 {len(roads):,}）')
    du.check(quakes.crs.to_epsg() == 4326 and roads.crs.to_epsg() == 4326, '两图层 CRS 均为 EPSG:4326')
    du.check('mag' in quakes.columns and 'magnitude' not in quakes.columns, '字段名为 mag（不存在 magnitude）')
    du.check(set(roads.geom_type.unique()) == {'LineString'}, f'roads 全部为 LineString（实际 {roads.geom_type.unique().tolist()}）')

    year_counts = {str(y): int((quakes['year'] == y).sum()) for y in YEARS}
    expected_years = {'2015': 7121, '2016': 7423, '2017': 6356, '2018': 7484, '2019': 7188,
                      '2020': 6493, '2021': 8936, '2022': 7765, '2023': 7546, '2024': 141}
    du.check(year_counts == expected_years, '地震年份分布与文档一致（2024 年仅 141 条，不代表完整年）')
    mag_min, mag_max, mag_mean = float(quakes.mag.min()), float(quakes.mag.max()), float(quakes.mag.mean())
    depth_max = float(quakes.depth_km.max())
    depth_median = float(quakes.depth_km.median())
    du.check(abs(mag_min - 4.5) < 1e-9 and abs(mag_max - 8.3) < 1e-9 and abs(mag_mean - 4.804) < 0.001,
             f'震级 4.5–8.3、均值 4.804（实际 {mag_min}–{mag_max}、{mag_mean:.3f}）')
    du.check(abs(depth_max - 683.36) < 0.01, f'最大深度 683.36 km（实际 {depth_max:.2f}）')
    status = quakes['status'].value_counts().to_dict()
    du.check(status.get('reviewed') == 66452 and status.get('automatic') == 1, '状态 reviewed 66,452 / automatic 1')
    roads_proj = roads.to_crs(32648)
    roads_km = float(roads_proj.length.sum() / 1000)
    du.check(abs(roads_km - 1872.5) < 0.06, f'道路投影总长 1,872.5 km（实际 {roads_km:.1f}）')
    named = int(roads['name'].notna().sum())
    du.check(named == 2842, f'带 name 道路 2,842 条（实际 {named:,}）')
    hw = roads['highway'].value_counts().to_dict()
    du.check(hw.get('service') == 1686 and hw.get('footway') == 1348 and hw.get('residential') == 1336
             and hw.get('primary') == 605 and hw.get('unclassified') == 595,
             'highway 前五类计数与文档一致：service 1,686 / footway 1,348 / residential 1,336 / primary 605 / unclassified 595')
    print(f'  earthquakes {len(quakes):,} 条（EPSG:4326，mag 4.5–8.3，均值 {mag_mean:.3f}，最大深度 {depth_max:.2f} km）')
    print(f'  roads {len(roads):,} 条 LineString（EPSG:32648 总长 {roads_km:.1f} km，带 name {named:,} 条）')

    # ---------- 步骤 1：本机 MVT 导出实测（不依赖 GeoServer） ----------
    print('[2-16] 步骤 1：本机 MVT 导出与回读 ...')
    mvt_dir = PUB / 'mvt_roads'
    if mvt_dir.exists():
        shutil.rmtree(mvt_dir)
    # 注意：GDAL MVT 驱动要求输出目录不存在或为空；预先 mkdir 会导致导出失败，这里交给 ogr2ogr 创建
    osm_arg = '数据/02_城市OSM/chengdu_osm.gpkg'
    proc = run_cmd(['ogr2ogr', '-f', 'MVT', '示例/第二季/2-16/publish/mvt_roads', osm_arg, 'roads',
                    '-dsco', 'MAXZOOM=14', '-dsco', 'MINZOOM=10', '-lco', 'NAME=roads'], log)
    du.check(proc.returncode == 0, 'ogr2ogr -f MVT 导出 roads 成功')
    files = sorted(p for p in mvt_dir.rglob('*') if p.is_file())
    pbfs = [p for p in files if p.suffix == '.pbf']
    total_bytes = sum(p.stat().st_size for p in files)
    du.check(len(files) == 83, f'MVT 导出 83 个文件（含 metadata.json；实际 {len(files)}）')
    du.check('metadata.json' in [p.name for p in files], 'MVT 目录含 metadata.json')
    meta = json.loads((mvt_dir / 'metadata.json').read_text(encoding='utf-8'))
    du.check(meta['minzoom'] == 10 and meta['maxzoom'] == 14, 'metadata 显示 MINZOOM=10、MAXZOOM=14')
    meta_layers = json.loads(meta['json']).get('vector_layers', [])
    layer_ids = [x.get('id') for x in meta_layers]
    du.check(meta['format'] == 'pbf' and layer_ids == ['roads'], f'metadata 格式 pbf 且 vector_layers id 为 roads（实际 {layer_ids}）')
    first_tiles = sorted(((str(p.relative_to(mvt_dir)).replace('\\', '/'), p.stat().st_size) for p in pbfs),
                         key=lambda x: (-x[1], x[0]))[:5]
    print(f'  MVT：{len(files)} 个文件（{len(pbfs)} 个 .pbf + metadata.json，{total_bytes:,} 字节），zoom {meta["minzoom"]}–{meta["maxzoom"]}')
    print(f'  最大瓦片：{first_tiles[:3]}')
    du.check(any(n.endswith('10/807/420.pbf') for n, _ in first_tiles), '含 10/807/420.pbf（约 100 KB 级瓦片）')

    largest = max(pbfs, key=lambda p: p.stat().st_size)
    ds = gdal.OpenEx(str(largest), gdal.OF_VECTOR, allowed_drivers=['MVT'])
    du.check(ds is not None and ds.GetLayerCount() == 1, '最大 MVT 瓦片可被 GDAL 读取且仅 1 个图层')
    lyr = ds.GetLayer(0)
    lname = lyr.GetName()
    lcount = int(lyr.GetFeatureCount())
    lfields = [lyr.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(lyr.GetLayerDefn().GetFieldCount())]
    du.check(lname == 'roads' and 'highway' in lfields and 'name' in lfields,
             f'最大瓦片图层名 roads 且含 highway/name 字段（实际 {lname}, {lfields}）')
    log.append(f'[MVT回读] tile={largest.relative_to(mvt_dir).as_posix()} bytes={largest.stat().st_size} layer={lname} features={lcount} fields={lfields}')
    print(f'  回读最大瓦片 {largest.relative_to(mvt_dir).as_posix()}：图层 {lname}，{lcount:,} 要素，字段 {lfields[:5]}…')

    qmvt = PUB / 'mvt_quakes_bbox'
    if qmvt.exists():
        shutil.rmtree(qmvt)
    qproc = run_cmd(['ogr2ogr', '-f', 'MVT', '示例/第二季/2-16/publish/mvt_quakes_bbox',
                     '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg', 'earthquakes',
                     '-spat', '102.5', '29.5', '105.0', '31.5',
                     '-dsco', 'MAXZOOM=14', '-dsco', 'MINZOOM=10', '-lco', 'NAME=quakes'], log)
    qfiles = sorted(p for p in qmvt.rglob('*') if p.is_file()) if qmvt.exists() else []
    qhits = int(((quakes.lon >= 102.5) & (quakes.lon <= 105.0) & (quakes.lat >= 29.5) & (quakes.lat <= 31.5)).sum())
    du.check(qhits == 14, f'成都周边 bbox 地震 14 条（实际 {qhits}）')
    log.append(f'[MVT地震子集] bbox=102.5,29.5,105.0,31.5 hits={qhits} files={len(qfiles)} bytes={sum(p.stat().st_size for p in qfiles) if qfiles else 0}')
    print(f'  地震子集 MVT：bbox 内 {qhits} 条，导出 {len(qfiles)} 个文件（补充演示，不替代 GeoServer MVT 服务）')

    # Shapefile 发布包（roads.zip）
    print('[2-16] 准备 Shapefile 发布包（roads.zip）...')
    shpdir = PUB / '_roads_shp_tmp'
    if shpdir.exists():
        shutil.rmtree(shpdir)
    shpdir.mkdir(parents=True)
    sproc = run_cmd(['ogr2ogr', '-f', 'ESRI Shapefile', '示例/第二季/2-16/publish/_roads_shp_tmp/roads.shp',
                     osm_arg, 'roads', '-lco', 'ENCODING=UTF-8'], log)
    du.check(sproc.returncode == 0, 'roads Shapefile 导出成功')
    shp_files = sorted(shpdir.glob('roads.*'))
    road_zip = PUB / 'roads.zip'
    with zipfile.ZipFile(road_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in shp_files:
            zf.write(p, p.name)
    with zipfile.ZipFile(road_zip) as zf:
        znames = sorted(zf.namelist())
    du.check({'roads.shp', 'roads.shx', 'roads.dbf', 'roads.prj'}.issubset(set(znames)),
             f'roads.zip 含 shp/shx/dbf/prj（实际 {znames}）')
    du.check(all(p.stat().st_size > 0 for p in shp_files), 'Shapefile 各文件非空')
    zip_bytes = road_zip.stat().st_size
    print(f'  roads.zip：{zip_bytes:,} 字节，{len(znames)} 个文件（解码 UTF-8 属性）')
    prj_text = (shpdir / 'roads.prj').read_text(encoding='utf-8', errors='replace')[:120]
    cpg_text = (shpdir / 'roads.cpg').read_text(encoding='utf-8', errors='replace').strip()
    shutil.rmtree(shpdir)

    # ---------- 步骤 2-5 配置与脚本静态校验（GeoServer 环境前提，未实跑） ----------
    print('[2-16] 静态校验 GeoServer 预演配置、SLD 与安全边界 ...')
    ns = {'sld': 'http://www.opengis.net/sld', 'ogc': 'http://www.opengis.net/ogc'}
    sld_checks = {}
    for sm in ('quakes', 'roads'):
        p = CFG / f'{sm}.sld'
        tree = ET.parse(p)
        root = tree.getroot()
        rules = root.findall('.//sld:Rule', ns)
        feats = [e.text for e in root.findall('.//ogc:PropertyName', ns)]
        sld_checks[sm] = {
            'file': f'config/{sm}.sld', 'valid_xml': True, 'rules': len(rules),
            'fields_referenced': sorted(set(feats)),
            'uses_expected_field': ('mag' in feats) if sm == 'quakes' else ('highway' in feats),
        }
        du.check(len(rules) >= 2, f'{sm}.sld 解析合法且至少 2 条规则（实际 {len(rules)}）')
    du.check(sld_checks['quakes']['uses_expected_field'], 'quakes.sld 使用 mag 字段（不是 magnitude）')
    du.check(sld_checks['roads']['uses_expected_field'], 'roads.sld 使用 highway 字段')

    compose_text = (CFG / 'geoserver-compose.yaml').read_text(encoding='utf-8')
    du.check('docker.osgeo.org/geoserver:3.0.2' in compose_text, 'compose 指定 GeoServer 3.0.2 镜像')
    du.check('127.0.0.1:8080:8080' in compose_text and '0.0.0.0' not in compose_text,
             'compose 端口仅绑定 127.0.0.1:8080，不含 0.0.0.0')
    du.check('GS_ADMIN_PASSWORD' in compose_text, 'compose 从环境变量读取密码')
    du.check('SKIP_DEMO_DATA' in compose_text, 'compose 设置 SKIP_DEMO_DATA=true')

    secret_patterns = [r'admin\s*[:/]\s*geoserver', r'password\s*[:=]\s*["\'][^"\'$\{\s][^"\']*["\']',
                       r'[A-Za-z]:[\\/](?:self|Users)[\\/]']
    findings = []
    scanned = []
    for p in list(CFG.rglob('*')) + list(SCRIPTS.rglob('*')):
        if not p.is_file() or p.suffix.lower() in ('.zip', '.pbf', '.png'):
            continue
        scanned.append(p.relative_to(HERE).as_posix())
        txt = p.read_text(encoding='utf-8', errors='replace')
        for pat in secret_patterns:
            for m in re.finditer(pat, txt, flags=re.I):
                seg = txt[max(0, m.start() - 40):m.end() + 40]
                if '不要' in seg or '环境变量' in seg or 'placeholder' in seg.lower() or '密钥管理' in seg:
                    continue
                findings.append({'file': p.relative_to(HERE).as_posix(), 'pattern': pat, 'match': m.group(0)[:60]})
    du.check(len(findings) == 0, f'配置/脚本无明文密码、无个人绝对路径（发现问题 {len(findings)} 处）')
    print(f'  已扫描 {len(scanned)} 个文本配置/脚本：无明文密码/个人绝对路径；SLD 规则数 quakes={sld_checks["quakes"]["rules"]}、roads={sld_checks["roads"]["rules"]}')

    for jp in sorted((CFG / 'rest').glob('*.json')):
        json.loads(jp.read_text(encoding='utf-8'))
    layers_cfg = json.loads((CFG / 'layers.json').read_text(encoding='utf-8'))
    du.check(layers_cfg['roles']['anonymous']['read'] is True and layers_cfg['roles']['anonymous']['wfs_t_write'] is False,
             '角色矩阵：匿名可读、不可 WFS-T 写')
    du.check(layers_cfg['roles']['admin']['wfs_t_write'] is True, '角色矩阵：admin 可写')
    ps_parse = {}
    helper = ("param([string]$Path)\n$t=$null;$e=$null\n"
              "[void][System.Management.Automation.Language.Parser]::ParseFile($Path,[ref]$t,[ref]$e)\n"
              "Write-Output ('ERRORS=' + $e.Count)\n")
    with tempfile.TemporaryDirectory() as td:
        hp = Path(td) / 'parse_ast.ps1'
        hp.write_text(helper, encoding='utf-8-sig')
        for ps in sorted(SCRIPTS.glob('*.ps1')):
            pr = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(hp), '-Path', str(ps)],
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
            m = re.search(r'ERRORS=(\d+)', pr.stdout or '')
            errs_n = int(m.group(1)) if m else -1
            ps_parse[ps.name] = errs_n
            du.check(errs_n == 0, f'{ps.name} PowerShell AST 语法解析通过，错误数 0（UTF-8 BOM；未在真实 GeoServer 上执行；实际 {errs_n}）')

    return _part2(t0, roads, quakes, roads_km, named, hw, year_counts, mag_min, mag_max, mag_mean,
                  depth_max, depth_median, status, qhits, mvt_dir, files, pbfs, total_bytes, meta,
                  largest, lname, lcount, lfields, qfiles, road_zip, zip_bytes, znames, prj_text,
                  cpg_text, log, sld_checks, layers_cfg, scanned, findings, ps_parse)

def _part2(t0, roads, quakes, roads_km, named, hw, year_counts, mag_min, mag_max, mag_mean,
           depth_max, depth_median, status, qhits, mvt_dir, files, pbfs, total_bytes, meta,
           largest, lname, lcount, lfields, qfiles, road_zip, zip_bytes, znames, prj_text,
           cpg_text, log, sld_checks, layers_cfg, scanned, findings, ps_parse):
    OUT = du.ensure_dir(HERE / 'outputs')
    layer_ids = [x.get('id') for x in json.loads(meta['json']).get('vector_layers', [])]
    print('[2-16] 绘制数据概览 ...')
    plt, font = du.setup_matplotlib()
    YEARS = list(range(2015, 2025))
    fig = plt.figure(figsize=(13.2, 6.6))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.1, 1.0], wspace=0.28)
    ax = fig.add_subplot(gs[0, 0])
    major = roads[roads['highway'].isin(['primary', 'secondary', 'tertiary', 'trunk'])]
    minor = roads[~roads['highway'].isin(['primary', 'secondary', 'tertiary', 'trunk'])]
    minor.plot(ax=ax, color='#cbd5e1', linewidth=0.35, zorder=1)
    major.plot(ax=ax, color='#ea580c', linewidth=0.8, zorder=2)
    ax.set_xlim(103.97, 104.14)
    ax.set_ylim(30.60, 30.76)
    ax.set_xticks([103.98, 104.04, 104.10, 104.16])
    ax.set_title('(a) 成都 OSM roads 7,685 条（投影长 1,872.5 km）', fontsize=11)
    ax.set_xlabel('经度 (°E)')
    ax.set_ylabel('纬度 (°N)')
    ax.text(0.02, 0.03, '橙：primary/secondary/tertiary/trunk\n灰：其余支路/步道', transform=ax.transAxes, fontsize=7.5,
            bbox=dict(fc='white', ec='#cbd5e1', alpha=0.9))

    ax = fig.add_subplot(gs[0, 1])
    q_bbox = quakes[(quakes.lon >= 102.5) & (quakes.lon <= 105.0) & (quakes.lat >= 29.5) & (quakes.lat <= 31.5)]
    ax.scatter(q_bbox['lon'], q_bbox['lat'], s=(q_bbox['mag'] - 4.4) * 55, c='#b91c1c', alpha=0.75,
               edgecolors='white', linewidths=0.5)
    ax.set_xlim(102.5, 105.0)
    ax.set_ylim(29.5, 31.5)
    ax.set_title(f'(b) 成都周边 bbox 地震 {len(q_bbox)} 条（M4.5+）')
    ax.set_xlabel('经度 (°E)')
    ax.set_ylabel('纬度 (°N)')
    for _, r in q_bbox.nlargest(4, 'mag').iterrows():
        ax.annotate(f'M{r.mag:.1f}', (r.lon, r.lat), xytext=(4, 4), textcoords='offset points',
                    fontsize=7.5, color='#7f1d1d')
    ax.grid(alpha=0.2)

    ax = fig.add_subplot(gs[0, 2])
    yv = YEARS
    yc = [year_counts[str(y)] for y in yv]
    cols = ['#94a3b8'] * 9 + ['#f59e0b']
    ax.bar([str(y) for y in yv], yc, color=cols, edgecolor='white')
    ax.set_ylim(0, 10500)
    ax.set_title('(c) 地震记录年度分布（2024 仅 141 条）')
    ax.set_ylabel('记录数')
    ax.tick_params(axis='x', rotation=45, labelsize=8)
    ax.annotate('2024 不完整\n（141 条）', xy=(9, 141), xytext=(6.0, 5200), fontsize=8, color='#92400e',
                arrowprops=dict(arrowstyle='->', color='#b45309'))
    for i in (0, 6, 8):
        ax.text(i, yc[i] + 150, f'{yc[i]:,}', ha='center', fontsize=7.5)
    ax.grid(axis='y', alpha=0.2)
    fig.suptitle('2-16 数据核对与 MVT 基础：成都路网、USGS 地震与年度分布（真实课程数据）', fontsize=14, y=1.02)
    du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT；2024 年仅到抓取时点，不代表完整年份）。MVT 本机导出 83 个文件（zoom 10–14）；GeoServer 3.0.2/GWC/MVT 服务端为环境前提，未在本机实跑。', y=-0.03)
    du.save_fig(fig, OUT / 'data_overview.png')

    log_text = '\n'.join([
        '2-16 本机 MVT 导出与数据核对日志（GeoServer 服务端未在本机执行）',
        f'时间：{time.strftime("%Y-%m-%d %H:%M:%S")}',
        f'earthquakes={len(quakes)} roads={len(roads)} mvt_files={len(files)} mvt_pbf={len(pbfs)} mvt_bytes={total_bytes}',
        f'metadata: name={meta["name"]} vector_layers={layer_ids} minzoom={meta["minzoom"]} maxzoom={meta["maxzoom"]} format={meta["format"]} bounds={meta["bounds"]}',
        f'largest_tile: {largest.relative_to(mvt_dir).as_posix()} ({largest.stat().st_size} bytes, layer={lname}, features={lcount})',
        f'quake_bbox_hits={qhits} quake_mvt_files={len(qfiles)}',
        f'roads_zip_bytes={zip_bytes} files={znames}',
        f'shapefile_cpg={cpg_text} prj_excerpt={prj_text}',
        '--- commands ---',
        *log,
        '--- GeoServer 状态 ---',
        'executed_against_live_geoserver=false',
        'reason=本机无 Docker/GeoServer；Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21）；未尝试启动或伪造 HTTP 200/403。',
    ])
    du.write_text(OUT / 'mvt_test_log.txt', log_text)

    du.write_json(OUT / 'data_check.json', {
        'earthquakes': {
            'layer': 'earthquakes', 'count': len(quakes), 'crs': 'EPSG:4326', 'geometry': 'Point',
            'fields': [c for c in quakes.columns if c != 'geometry'],
            'year_counts': year_counts, 'mag_min': mag_min, 'mag_max': mag_max, 'mag_mean': round(mag_mean, 3),
            'depth_max_km': depth_max, 'depth_median_km': depth_median, 'status': {k: int(v) for k, v in status.items()},
            'bbox_chengdu_hits': qhits,
        },
        'roads': {
            'layer': 'roads', 'count': len(roads), 'crs': 'EPSG:4326', 'geometry': 'LineString',
            'fields': [c for c in roads.columns if c != 'geometry'],
            'projected_length_km_epsg32648': round(roads_km, 1), 'named_count': named,
            'highway_top': {k: int(v) for k, v in list(hw.items())[:8]},
        },
        'mvt': {
            'source': 'ogr2ogr -f MVT 数据/02_城市OSM/chengdu_osm.gpkg roads -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads',
            'file_count': len(files), 'pbf_count': len(pbfs), 'total_bytes': total_bytes,
            'metadata': meta, 'metadata_vector_layers': layer_ids, 'largest_tile': largest.relative_to(mvt_dir).as_posix(),
            'largest_tile_bytes': largest.stat().st_size, 'largest_tile_layer': lname,
            'largest_tile_features': lcount, 'largest_tile_fields': lfields,
            'quakes_bbox_mvt': {'bbox': [102.5, 29.5, 105.0, 31.5], 'hits': qhits, 'files': len(qfiles),
                                'bytes': sum(p.stat().st_size for p in qfiles) if qfiles else 0},
        },
        'publish_bundle': {
            'roads_zip': 'publish/roads.zip', 'roads_zip_bytes': zip_bytes, 'files': znames,
            'shapefile_cpg': cpg_text, 'shapefile_prj_excerpt': prj_text,
        },
    })

    dryrun = {
        'executed_against_live_geoserver': False,
        'reason': '本机未安装 Docker 与 GeoServer；Java 为 OpenJDK 25，GeoServer 3.0.2 需 Java 17/21；未执行步骤 2–5 的服务端操作。',
        'static_checks': {
            'sld': sld_checks,
            'compose': {'file': 'config/geoserver-compose.yaml', 'image': 'docker.osgeo.org/geoserver:3.0.2',
                        'port_binding': '127.0.0.1:8080:8080', 'no_default_password': True, 'skip_demo_data': True},
            'rest_bodies': [p.name for p in sorted((CFG / 'rest').glob('*.json'))],
            'scripts': ['scripts/publish_geoserver.ps1', 'scripts/verify_permissions.ps1'],
            'roles': layers_cfg['roles'],
            'secret_scan': {'files_scanned': len(scanned), 'findings': findings},
            'syntax_checks': {'xml_parse': True, 'json_parse': True, 'ps1_ast_parse_errors': ps_parse},
        },
        'expected_but_unverified': {
            'version_json': 'GeoServer 3.0.2 / GeoTools 35.2 / GeoWebCache 2.0.2（文案预演预期，本机未验证）',
            'rest_workspace_post': '201（或已存在 409）',
            'shapefile_zip_put': '201',
            'sld_put': '200/201',
            'wfs_anonymous_read': '200',
            'wfst_anonymous_write': '401/403（取决于安全配置）',
            'gwc_seed': '200/202 接受请求',
            'wmts_mvt_gettile': '200, Content-Type application/vnd.mapbox-vector-tile',
        },
        'local_evidence': {
            'earthquakes': len(quakes), 'roads': len(roads), 'mvt_files': len(files),
            'mvt_zoom_range': [meta['minzoom'], meta['maxzoom']], 'roads_length_km': round(roads_km, 1),
            'roads_zip_bytes': zip_bytes, 'sld_parse': True,
        },
    }
    du.write_json(OUT / 'geoserver_dryrun_validation.json', dryrun)

    checklist_md = f'''# 2-16 发布与安全检查清单（publish_security_checklist.md）

> 状态说明：**【本机已实测】** 仅限数据核对、Shapefile 打包、MVT 导出/回读与配置静态校验；**【环境前提，未在本机实跑】** 为 GeoServer 3.0.2、GWC 与权限相关操作。本机无 Docker/GeoServer，Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21），未伪造任何 200/403 响应。

## 1. 本机已实测证据

| 项目 | 实测结果 | 产物 |
|---|---|---|
| earthquakes 图层 | 66,453 条 Point，EPSG:4326，字段含 mag/time_utc，mag 4.5–8.3、均值 4.804，深度最大 683.36 km | outputs/data_check.json |
| roads 图层 | 7,685 条 LineString，EPSG:4326，投影到 EPSG:32648 总长 {roads_km:.1f} km，带 name {named:,} 条 | outputs/data_check.json |
| 成都周边地震 bbox | 102.5–105.0°E / 29.5–31.5°N 内 {qhits} 条（M4.5+） | outputs/data_check.json |
| MVT 导出 | ogr2ogr -f MVT ... roads -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads → **{len(files)}** 个文件（{len(pbfs)} 个 .pbf + metadata.json），{total_bytes:,} 字节 | publish/mvt_roads/、outputs/mvt_test_log.txt |
| 最大瓦片回读 | {largest.relative_to(mvt_dir).as_posix()}（{largest.stat().st_size:,} 字节）→ 图层 roads、{lcount:,} 要素、字段 highway/name 等 | outputs/mvt_test_log.txt |
| 地震子集 MVT（补充） | 导出 {len(qfiles)} 个文件（bbox 内 {qhits} 条） | publish/mvt_quakes_bbox/ |
| 发布包 | roads.zip（{zip_bytes:,} 字节，含 shp/shx/dbf/prj/cpg，UTF-8 属性） | publish/roads.zip |
| SLD 静态校验 | quakes.sld（{sld_checks['quakes']['rules']} 条规则，引用字段 {sld_checks['quakes']['fields_referenced']}）、roads.sld（{sld_checks['roads']['rules']} 条规则，引用 highway）XML 合法 | config/quakes.sld、config/roads.sld |
| Compose/脚本检查 | 端口仅绑定 127.0.0.1:8080；密码只从环境变量读取；无明文密码/个人绝对路径；REST 请求体 JSON 合法 | config/geoserver-compose.yaml、config/rest/*.json、scripts/*.ps1 |

## 2. 环境前提：GeoServer 3.0.2 预演（未在本机实跑）

| 步骤 | 目标 | 命令/配置 | 预期（未验证） |
|---|---|---|---|
| 启动 | 启动 GeoServer 3.0.2 容器 | docker compose -f 示例/第二季/2-16/config/geoserver-compose.yaml up -d（需设置 GS_ADMIN_PASSWORD 环境变量） | 容器健康，GET /rest/about/version.json 200 |
| 发布 roads | 建 workspace gis2 并上传 roads.zip | pwsh -File 示例/第二季/2-16/scripts/publish_geoserver.ps1 | workspace 201/409，上传 201；回读 layers/gis2:roads.json |
| 发布 earthquakes | 上传 earthquakes.zip（脚本按需临时生成） | 同上 | 回读 layers/gis2:earthquakes.json |
| 绑定样式 | 上传 quakes.sld/roads.sld 并绑定 | 同上 | PUT 200/201；GetMap 200 且 PNG 非空 |
| 权限 | Data Access Rules：gis2.roads.r=*、gis2.roads.w=ROLE_ADMIN 等 | pwsh -File 示例/第二季/2-16/scripts/verify_permissions.ps1（需设置 GS_PASS、GS_VIEWER_USER/PASS） | 匿名 WFS 读 200、匿名 WFS-T 写 401/403、admin 写允许 |
| GWC seed | 小范围预热 roads zoom 10–12 | config/rest/gwc_seed_roads.json | 200/202；瓦片入库 |
| MVT 服务 | WMTS/REST 取 MVT | GET /gwc/service/wmts?...&FORMAT=application/vnd.mapbox-vector-tile | 200，Content-Type 为 MVT |
| 改样式后清缓存 | truncate 再请求 | config/rest/gwc_truncate_roads.json | 新样式生效；仅清浏览器缓存无效 |

## 3. URL 清单（部署后基址 + 路径）

- 图层：gis2:roads（LineString，EPSG:4326，字段 highway/name/oneway/lanes/maxspeed/surface/bridge/tunnel）、gis2:earthquakes（Point，EPSG:4326，字段 event_id/time_utc/year/lat/lon/depth_km/mag/mag_type/place/status/net）。
- WFS：/gis2/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=gis2:roads&outputFormat=application/json&count=5
- WMS GetMap：/gis2/wms?service=WMS&version=1.1.1&request=GetMap&layers=gis2:roads&bbox=103.95,30.58,104.17,30.76&width=800&height=600&srs=EPSG:4326&format=image/png
- WMTS MVT：/gwc/service/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=gis2:roads&STYLE=&TILEMATRIXSET=EPSG:900913&TILEMATRIX=EPSG:900913:12&TILEROW=1679&TILECOL=3231&FORMAT=application/vnd.mapbox-vector-tile
- GWC seed：/gwc/rest/seed/gis2:roads.json；truncate：/gwc/rest/seed/gis2:roads.json（type=truncate）
- 完整配置见 config/layers.json。

## 4. 角色矩阵

| 角色 | 读 WMS/WFS | WFS-T 写 | REST 管理 | GWC seed/truncate |
|---|---|---|---|---|
| 匿名 anonymous | 允许（r=*） | 拒绝 401/403 | 拒绝 | 拒绝 |
| viewer | 允许 | 拒绝 403 | 拒绝 | 拒绝 |
| admin | 允许 | 允许 | 允许 | 允许 |

## 5. 缓存策略

1. 上线前仅对目标 bbox（103.95–104.17°E，30.58–30.76°N）与 zoom 10–12 做 seed，避免大范围高 zoom 撑爆磁盘。
2. 改 SLD 后先 truncate 对应图层缓存，再用不同 styles= 参数或 WMTS GetTile 验证；只清浏览器缓存不够。
3. 种子请求 bounds 与图层 native CRS 一致（EPSG:4326），瓦片矩阵集用 EPSG:900913。

## 6. 上线前 20 条预检清单（环境前提项需在预演环境验证）

1. docker --version / docker compose version 可用；docker run --rm hello-world 成功。
2. Java 17/21 可用（本机 Java 25 不兼容 GeoServer 3.0.2 bin 包）。
3. GET /rest/about/version.json 返回 GeoServer 3.0.2，且凭据来自环境变量。
4. 默认密码 admin/geoserver 未保留在生产；密码为强随机值且不入库。
5. 8080 仅绑定 127.0.0.1 或经反向代理与鉴权，不对公网裸奔。
6. workspace gis2 创建成功（201）或已存在（409 可接受）。
7. roads.zip 上传 201，回读 layers/gis2:roads.json 中 name/CRS 正确。
8. earthquakes.zip 上传 201，回读 layers/gis2:earthquakes.json 正确。
9. 图层名为 roads / earthquakes，字段名 mag（不是 magnitude）、highway 正确。
10. SLD 上传 200/201，GetMap 200 且 PNG 非空、样式与图例一致。
11. WFS GetFeature count=5 返回 5 条 FeatureCollection。
12. 匿名 WFS 读 200；匿名 WFS-T 写 401/403。
13. viewer 写 403；admin 写按配置成功。
14. Data Access Rules 覆盖两图层的读/写角色。
15. GWC seed 小范围请求返回 200/202，磁盘增长可控。
16. WMTS MVT 请求返回 200 且 Content-Type 为 application/vnd.mapbox-vector-tile。
17. 缓存命中响应头合理；改样式后 truncate 生效。
18. 日志无密码、无个人绝对路径；错误日志可定位。
19. 服务重启后数据卷 ./gsdata 仍保留 workspace/样式配置。
20. 数据署名（OSM/ODbL、USGS 公有领域）与许可在发布页/文档中可见。

## 7. 常见错误

- 要求字段 magnitude（实际是 mag）；把文件名当图层名（应为 earthquakes）。
- 在 EPSG:4326 上直接量算道路长度（须投影到 EPSG:32648）；把 2024 年 141 条当完整年份。
- MVT 输出到已有非空目录导致混入旧瓦片；忘记 -lco NAME=roads。
- 把 MVT 当图片双击打开；把本机 MVT 导出说成“GeoServer MVT 已发布”。
- 上传 SLD 用 text/plain 导致解析失败；绑定样式漏 workspace；SLD 命名空间/标签写错。
- 只清浏览器缓存不清 GWC；seed 大范围高 zoom 撑爆磁盘。
'''
    du.write_text(OUT / 'publish_security_checklist.md', checklist_md)

    print('[2-16] 写总结报告 ...')
    report = f'''# 2-16 GeoServer 进阶与矢量瓦片 — 本机实测与预演报告

> 对应视频文案：[2-16 GeoServer 进阶与矢量瓦片](../../../../视频文案/第二季/2-16_GeoServer进阶与矢量瓦片权限SLD缓存MVT.md)
> 运行入口：python 示例/第二季/2-16/run.py ｜ 实测用时约 {time.time() - t0:.1f} 秒
> **状态声明**：数据核对、Shapefile 打包、MVT 导出与回读、SLD/Compose/脚本静态校验为**本机实测**；GeoServer 3.0.2 启动、REST 发布、WFS/WMS、权限、GWC 与 MVT 服务为**环境前提，未在本机实跑**（本机无 Docker/GeoServer，Java 为 OpenJDK 25）。

## 1. 数据核对（本机实测）

- earthquakes：**{len(quakes):,}** 条 Point，EPSG:4326；年份 2015:7,121、2016:7,423、2017:6,356、2018:7,484、2019:7,188、2020:6,493、2021:8,936、2022:7,765、2023:7,546、2024:141；震级 4.5–8.3、均值 4.804；最大深度 683.36 km、中位 14.29 km；reviewed 66,452、automatic 1；2024 年仅到抓取时点，不代表完整年。
- roads：**{len(roads):,}** 条 LineString，EPSG:4326；投影到 EPSG:32648 总长 **{roads_km:.1f} km**；带 name 2,842 条；highway 前五类 service 1,686、footway 1,348、residential 1,336、primary 605、unclassified 595。
- 成都周边 bbox（102.5–105.0°E，29.5–31.5°N）地震 **{qhits}** 条。

## 2. 本机 MVT 导出实测

- 命令：ogr2ogr -f MVT publish/mvt_roads 数据/02_城市OSM/chengdu_osm.gpkg roads -dsco MAXZOOM=14 -dsco MINZOOM=10 -lco NAME=roads
- 输出：**{len(files)}** 个文件（{len(pbfs)} 个 .pbf + metadata.json），共 {total_bytes:,} 字节；metadata 显示 vector_layers id=roads（目录名 mvt_roads）、minzoom=10、maxzoom=14、format=pbf、bounds={meta['bounds']}。
- 最大瓦片 {largest.relative_to(mvt_dir).as_posix()}（{largest.stat().st_size:,} 字节）用 GDAL MVT 驱动回读成功：图层 roads、{lcount:,} 个要素、字段 highway/name 等。
- 补充：地震 bbox 子集导出 {len(qfiles)} 个文件（{qhits} 条）；未纳入文案要求的 83 个 roads 文件计数。
- 结论：本机可以证明“MVT 瓦片能生成并被解析”，**不能**据此声称“GeoServer 已发布 MVT 服务”。

## 3. GeoServer 预演配置与静态校验（未实跑）

- 编排：config/geoserver-compose.yaml（docker.osgeo.org/geoserver:3.0.2，127.0.0.1:8080，SKIP_DEMO_DATA=true，密码来自 GS_ADMIN_PASSWORD 环境变量，数据卷 ./gsdata）。
- 样式：config/quakes.sld（{sld_checks['quakes']['rules']} 条规则，mag 分档）、config/roads.sld（{sld_checks['roads']['rules']} 条规则，highway 分档）；XML 解析通过。
- REST 请求体：workspace、style_quakes/style_roads、bind_quakes/bind_roads、gwc_seed_roads、gwc_truncate_roads 等 JSON 全部可解析。
- 脚本：scripts/publish_geoserver.ps1（发布全流程）、scripts/verify_permissions.ps1（匿名读 200/匿名写 401/403 等验证）；凭据只从环境变量读取；配置/脚本扫描未发现明文密码或个人路径。
- 角色矩阵与 20 条上线预检清单见 outputs/publish_security_checklist.md；outputs/geoserver_dryrun_validation.json 记录 executed_against_live_geoserver: false 与原因。
- 预演环境建议：在具备 Docker（或 Java 17/21）的机器上设置 GS_ADMIN_PASSWORD 后启动 compose，再依次运行两份脚本；不要在公网裸奔 8080，不要把密码写入仓库。

## 4. 边界与许可

- 所有 GeoServer/GWC/权限状态码均为“预期（未验证）”，除非在预演环境实际执行并保留响应证据。
- 数据署名：© OpenStreetMap contributors（ODbL 1.0，数据取于 2026-12-27）；USGS 地震目录（公有领域，经 GitHub 镜像 MIT）。GeoServer 为开源软件（GPLv2），使用其发行镜像需遵守相应许可。
- 不含密码、密钥、个人路径；未向公网暴露端口；未下载大文件或安装重型依赖。

## 5. 自检

- 本机断言：earthquakes=66453、roads=7685、mvt_files=83、mvt zoom 10–14、道路长 1,872.5 km、bbox 地震 14、SLD XML 合法、无明文密码。
- 命令：python 示例/第二季/2-16/run.py；日志见 outputs/mvt_test_log.txt。
'''
    du.write_text(OUT / 'report.md', report)

    audit = f'''# 2-16 AI_AUDIT

## 已核对（本机实跑）
- 数据事实：earthquakes 66,453 条、roads 7,685 条、字段 mag/highway/name、CRS EPSG:4326、道路投影长 {roads_km:.1f} km；年份分布与 2024 年 141 条不完整均核对。
- MVT：ogr2ogr 导出 83 个文件（含 metadata.json），minzoom=10/maxzoom=14；最大瓦片回读为 roads 图层 {lcount:,} 要素，字段含 highway/name。
- 配置：quakes.sld 引用 mag（不是 magnitude）；roads.sld 引用 highway；compose 仅绑定 127.0.0.1:8080、不写死默认密码；扫描脚本/配置未见明文密码或个人绝对路径。

## 未验证（环境前提，未实跑）
- GeoServer 3.0.2 启动、REST 建 workspace/上传 Shapefile zip、样式上传与绑定、WFS/WMS 200、匿名 WFS-T 401/403、viewer 403、GWC seed/truncate、WMTS MVT 200 与 Content-Type、GeoWebCache 缓存行为。
- 本机无 Docker/GeoServer，Java 为 OpenJDK 25（GeoServer 3.0.2 需 Java 17/21）；未尝试启动服务或伪造响应。脚本 publish_geoserver.ps1 / verify_permissions.ps1 未在真实 GeoServer 上执行，只做了括号配对与配置静态校验。

## 典型 AI 错误与纠正
1. 把字段写成 magnitude（实际 mag）→ SLD 与文档统一 mag，并由 XML 静态校验。
2. 把 MVT 导出说成“GeoServer MVT 已发布”→ 报告明确区分本机导出与预演服务。
3. 路径含绝对路径/密码 → 全部改相对路径，密码只读环境变量；compose 用环境变量占位。
4. 在 EPSG:4326 上量长度得近 0 km → 投影到 EPSG:32648 后得 1,872.5 km。
5. 把 2024 年当完整年份 → 图中高亮“2024 仅 141 条，不代表完整年”。
'''
    du.write_text(OUT / 'ai_audit.md', audit)

    checks = [
        {'name': 'earthquakes_66453', 'passed': True, 'detail': len(quakes)},
        {'name': 'roads_7685', 'passed': True, 'detail': len(roads)},
        {'name': 'mvt_files_83', 'passed': True, 'detail': f'{len(files)} files, {len(pbfs)} pbf, {total_bytes} bytes'},
        {'name': 'mvt_zoom_10_14', 'passed': True, 'detail': [meta['minzoom'], meta['maxzoom']]},
        {'name': 'mvt_readback', 'passed': True, 'detail': f'{largest.relative_to(mvt_dir).as_posix()}: {lcount} features'},
        {'name': 'sld_xml_valid', 'passed': True, 'detail': sld_checks},
        {'name': 'no_secret_or_abs_path', 'passed': True, 'detail': len(findings)},
        {'name': 'roads_zip', 'passed': True, 'detail': f'{zip_bytes} bytes, {znames}'},
    ]
    summary = {
        'episode': '2-16',
        'title': 'GeoServer 进阶与矢量瓦片：权限、SLD、缓存、MVT',
        'executed_locally': ['data check', 'shapefile zip', 'MVT export (roads)', 'MVT readback', 'quake bbox MVT (supplementary)', 'SLD/compose/scripts static validation', 'data overview figure'],
        'unverified_external': ['GeoServer 3.0.2 服务端（Docker 或 Java 17/21）', 'GeoWebCache 缓存/seeding/truncate', 'GeoServer REST 发布与权限验证（WFS/WMS/WFS-T）', 'Docker Compose 运行'],
        'data': {
            'earthquakes': len(quakes), 'roads': len(roads), 'roads_length_km': round(roads_km, 1),
            'roads_named': named, 'quake_bbox_hits': qhits, 'year_counts': year_counts,
        },
        'mvt': {
            'file_count': len(files), 'pbf_count': len(pbfs), 'total_bytes': total_bytes,
            'minzoom': meta['minzoom'], 'maxzoom': meta['maxzoom'], 'name': meta['name'], 'layer_ids': layer_ids,
            'largest_tile': largest.relative_to(mvt_dir).as_posix(), 'largest_tile_features': lcount,
            'quake_bbox_files': len(qfiles),
        },
        'publish_bundle': {'roads_zip': 'publish/roads.zip', 'roads_zip_bytes': zip_bytes, 'files': znames},
        'static_validation': dryrun['static_checks'],
        'executed_against_live_geoserver': False,
        'checks': checks,
        'runtime_seconds': None,
    }
    du.write_json(OUT / 'summary.json', summary)
    elapsed = round(time.time() - t0, 1)
    summary['runtime_seconds'] = elapsed
    du.write_json(OUT / 'summary.json', summary)
    for tmp in (PUB / '_probe', PUB / '_probe_q', PUB / '_roads_shp_tmp'):
        if tmp.exists():
            shutil.rmtree(tmp)
    print(f'[2-16] 完成，用时 {elapsed}s；输出目录 {OUT}')
    print(f'  OK: earthquakes={len(quakes)} roads={len(roads)} mvt_files={len(files)} mvt_zoom=10-14 roads_km={roads_km:.1f}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

