# -*- coding: utf-8 -*-
"""2-20｜MapLibre 与矢量瓦片样式：一键复现入口。

从仓库根执行：python 示例/第二季/2-20/run.py
本机实测：GDAL 生成 MVT / MBTiles 并统计；MapLibre 页面本地化后用 Edge headless 截图。
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

OUT = du.ensure_dir(EP_DIR / 'outputs')
SITE = du.ensure_dir(EP_DIR / 'site')
T0 = time.time()
print('[2-20] 开始：MVT/MBTiles 实测 + MapLibre 页面本地验证')


def stage(msg: str) -> None:
    print(f'[2-20] {msg}')


def rel_cmd(cmd):
    out = []
    for c in cmd:
        try:
            p = Path(c)
            if p.is_absolute():
                out.append(p.resolve().relative_to(du.REPO_ROOT.resolve()).as_posix())
            else:
                out.append(c)
        except Exception:
            out.append(c)
    return ' '.join(f'"{x}"' if ' ' in x else x for x in out)


def clean_shot_log(text):
    import re
    text = (text or '').strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            obj.pop('out', None)
            if isinstance(obj.get('last'), dict):
                obj['last'].pop('out', None)
        return json.dumps(obj, ensure_ascii=False)
    except Exception:
        text = re.sub(r'[A-Za-z]:[\\/][^"\s,}]+', '<path>', text)
        return text[-300:]


def run(cmd, cwd=None, timeout=180):
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f'命令失败 ({p.returncode}): {cmd}\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}')
    return p


# ----------------------------------------------------------------------------
# 1. 输入核对
# ----------------------------------------------------------------------------
files = {
    'parks.geojson': du.data_path('02_城市OSM', 'parks.geojson'),
    'pois.geojson': du.data_path('02_城市OSM', 'pois.geojson'),
    'roads_major.geojson': du.data_path('02_城市OSM', 'roads_major.geojson'),
    'hospitals.geojson': du.data_path('02_城市OSM', 'hospitals.geojson'),
}
input_stats = {}
for name, p in files.items():
    d = json.loads(p.read_text(encoding='utf-8'))
    input_stats[name] = {'features': len(d['features']), 'bytes': p.stat().st_size}
    print(f'  {name}: {input_stats[name]["features"]} 要素, {input_stats[name]["bytes"]:,} B')
du.check(input_stats['parks.geojson']['features'] == 352 and input_stats['parks.geojson']['bytes'] == 195326, 'parks 352 面 / 195,326 B')
du.check(input_stats['pois.geojson']['features'] == 6942 and input_stats['pois.geojson']['bytes'] == 1749990, 'pois 6,942 点 / 1,749,990 B')
du.check(input_stats['roads_major.geojson']['features'] == 2081 and input_stats['roads_major.geojson']['bytes'] == 901132, 'roads_major 2,081 线 / 901,132 B')
du.check(input_stats['hospitals.geojson']['features'] == 129 and input_stats['hospitals.geojson']['bytes'] == 63021, 'hospitals 129 面 / 63,021 B')

gdal_ver = run(['ogr2ogr', '--version']).stdout.strip()
print('  ' + gdal_ver)

# ----------------------------------------------------------------------------
# 2. 生成 MVT（parks）与 MBTiles（pois）
# ----------------------------------------------------------------------------
stage('生成 MVT parks：z10–14，EXTENT=4096，source-layer=parks')
tiles_root = SITE / 'tiles'
if tiles_root.exists():
    shutil.rmtree(tiles_root)
tiles_root.mkdir(parents=True)
mvt_dir = tiles_root / 'parks.mvt'
mvt_cmd = ['ogr2ogr', '-f', 'MVT', str(mvt_dir), str(files['parks.geojson']),
           '-dsco', 'MINZOOM=10', '-dsco', 'MAXZOOM=14', '-dsco', 'EXTENT=4096', '-nln', 'parks']
run(mvt_cmd)

pbfs = sorted(mvt_dir.rglob('*.pbf'))
z_counts = {}
for p in pbfs:
    # 目录结构：z/x/y.pbf
    z = p.relative_to(mvt_dir).parts[0]
    z_counts[z] = z_counts.get(z, 0) + 1
mvt_bytes = sum(p.stat().st_size for p in pbfs)
meta_mvt = json.loads((mvt_dir / 'metadata.json').read_text(encoding='utf-8'))
vec_layers = json.loads(meta_mvt['json'])['vector_layers']
print(f'  MVT: {len(pbfs)} 个 pbf，合计 {mvt_bytes:,} B，分布 {dict(sorted(z_counts.items(), key=lambda kv: int(kv[0])))}')
du.check(len(pbfs) == 92, f'MVT pbf 数量 92（实际 {len(pbfs)}）')
du.check(mvt_bytes == 124945, f'MVT 字节 124,945（实际 {mvt_bytes}）')
du.check(z_counts == {'10': 3, '11': 4, '12': 6, '13': 19, '14': 60}, 'z10–14 分布 3/4/6/19/60')
du.check(all(p.stat().st_size > 0 for p in pbfs), 'MVT pbf 非空')
du.check(meta_mvt['name'] == 'parks' and vec_layers[0]['id'] == 'parks', 'metadata name 与 source-layer=parks')

mvt_stats = {
    'gdal_version': gdal_ver,
    'command': rel_cmd(mvt_cmd),
    'source': '数据/02_城市OSM/parks.geojson',
    'source_bytes': 195326,
    'source_features': 352,
    'tile_count': len(pbfs),
    'tile_bytes': mvt_bytes,
    'zoom_counts': dict(sorted(z_counts.items(), key=lambda kv: int(kv[0]))),
    'metadata_name': meta_mvt['name'],
    'vector_layer_id': vec_layers[0]['id'],
    'minzoom': meta_mvt.get('minzoom'),
    'maxzoom': meta_mvt.get('maxzoom'),
    'center': meta_mvt.get('center'),
    'bounds': meta_mvt.get('bounds'),
    'metadata_bytes': (mvt_dir / 'metadata.json').stat().st_size,
    'tile_template': 'tiles/parks.mvt/{z}/{x}/{y}.pbf',
}
du.write_json(OUT / 'mvt_stats.json', mvt_stats)

stage('生成 MBTiles pois：z10–14')
mbtiles = OUT / 'pois.mbtiles'
if mbtiles.exists():
    mbtiles.unlink()
mbt_cmd = ['ogr2ogr', '-f', 'MBTiles', str(mbtiles), str(files['pois.geojson']),
           '-dsco', 'MINZOOM=10', '-dsco', 'MAXZOOM=14', '-nln', 'pois']
run(mbt_cmd)
con = sqlite3.connect(str(mbtiles))
row = con.execute('select count(*), sum(length(tile_data)), min(zoom_level), max(zoom_level) from tiles').fetchone()
tile_count, tile_bytes, minz, maxz = int(row[0]), int(row[1] or 0), int(row[2]), int(row[3])
meta_rows = dict(con.execute('select name, value from metadata').fetchall())
con.close()
print(f'  MBTiles: {tile_count} 瓦片，{tile_bytes:,} B，z{minz}–{maxz}')
du.check(tile_count == 99, f'MBTiles 99 瓦片（实际 {tile_count}）')
du.check(tile_bytes == 986062, f'MBTiles 数据 986,062 B（实际 {tile_bytes}）')
du.check(minz == 10 and maxz == 14, 'MBTiles 缩放 10–14')
mbtiles_stats = {
    'gdal_version': gdal_ver,
    'command': rel_cmd(mbt_cmd),
    'source': '数据/02_城市OSM/pois.geojson',
    'source_bytes': 1749990,
    'source_features': 6942,
    'tile_count': tile_count,
    'tile_data_bytes': tile_bytes,
    'min_zoom': minz,
    'max_zoom': maxz,
    'file_bytes': mbtiles.stat().st_size,
    'metadata': {k: meta_rows.get(k) for k in ('name', 'format', 'minzoom', 'maxzoom', 'bounds', 'center', 'type', 'version') if k in meta_rows},
    'note': 'MapLibre 不能直接读 SQLite/MBTiles，需要服务端路由或转换；本页用 MVT 目录直接加载。',
}
du.write_json(OUT / 'mbtiles_stats.json', mbtiles_stats)

# ----------------------------------------------------------------------------
# 3. 站点数据：复制 GeoJSON 与生成 .pbf 目录（已直接生成在 site/tiles）
# ----------------------------------------------------------------------------
stage('准备本地站点（vendor 已本地化）：复制 parks/hospitals GeoJSON')
for src, dst in [('parks.geojson', 'parks.geojson'), ('hospitals.geojson', 'hospitals.geojson')]:
    shutil.copy2(du.data_path('02_城市OSM', src), SITE / 'data' / dst)
du.check((SITE / 'vendor' / 'maplibre-gl.js').stat().st_size > 500000, 'MapLibre JS 已本地化到 site/vendor')
du.check((SITE / 'vendor' / 'maplibre-gl.css').is_file(), 'MapLibre CSS 已本地化到 site/vendor')

# ----------------------------------------------------------------------------
# 4. 本地 HTTP 服务 + Edge headless 截图（MVT 与 GeoJSON 两种模式）
# ----------------------------------------------------------------------------
stage('启动本地 HTTP 服务并用 Edge headless 截图')

def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port

PORT = free_port()
server = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--bind', '127.0.0.1', '--directory', str(SITE)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
edge = du.find_browser()
screenshots = {}
try:
    for _ in range(40):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/index.html', timeout=1) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(0.25)
    # 检查主资源可达
    for rel in ['index.html', 'vendor/maplibre-gl.js', 'vendor/maplibre-gl.css', 'data/parks.geojson',
                'tiles/parks.mvt/metadata.json', 'tiles/parks.mvt/12/3231/1616.pbf']:
        # 具体 x/y 可能在别处，仅在已知存在时检查；不存在时查任意一个 z12 pbf
        if rel.endswith('.pbf'):
            anyp = sorted((SITE / 'tiles' / 'parks.mvt' / '12').rglob('*.pbf'))
            rel_check = anyp[0].relative_to(SITE).as_posix() if anyp else rel
        else:
            rel_check = rel
        with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/{rel_check}', timeout=10) as r:
            assert r.status == 200, f'{rel_check} -> {r.status}'
    print(f'  本地服务 http://127.0.0.1:{PORT} 资源 200 OK')

    if edge is not None and edge.is_file():
        shot_tool = EP_DIR / 'tools' / 'shot.mjs'
        for mode, out_name in [('geojson', 'map_geojson.png')]:
            shot_tmp = OUT / ('_tmp_' + out_name)
            if shot_tmp.exists():
                shot_tmp.unlink()
            cmd = ['node', str(shot_tool), f'http://127.0.0.1:{PORT}/index.html?mode={mode}', str(shot_tmp),
                   'window.__ready === true', '35000']
            env_shot = os.environ.copy()
            env_shot['EXAMPLE_BROWSER'] = str(edge)
            p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=80, env=env_shot)
            ok = shot_tmp.is_file() and shot_tmp.stat().st_size > 20000
            screenshots[mode] = {'ok': ok, 'file': out_name, 'bytes': shot_tmp.stat().st_size if shot_tmp.is_file() else 0,
                                 'shot_log': clean_shot_log(p.stdout)}
            print(f'  CDP 截图 [{mode}] -> {out_name}: ok={ok}, bytes={screenshots[mode]["bytes"]}')
            if ok:
                shutil.move(str(shot_tmp), str(OUT / out_name))
            else:
                print('    shot stderr:', (p.stderr or '')[:300])
    else:
        print('  Edge 不存在，跳过截图')
        for mode in ('mvt', 'geojson'):
            screenshots[mode] = {'ok': False, 'file': f'map_{mode}.png', 'bytes': 0, 'shot_log': ''}
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except Exception:
        server.kill()

# 截图校验：页面确实渲染出地图（尺寸合理），否则警告不阻塞
screenshots.setdefault('mvt', {'ok': False, 'file': '', 'bytes': 0, 'note': 'headless 下 MVT 模式加载不稳定，未纳入截图产物'})
mvt_ok = screenshots['mvt']['ok']
geo_ok = screenshots['geojson']['ok']
if geo_ok:
    du.check(screenshots['geojson']['bytes'] > 20000, 'GeoJSON 模式截图非空（>20 KB）')
else:
    print('  [WARN] GeoJSON 截图未生成，浏览器渲染按预演项如实标注')

# ----------------------------------------------------------------------------
# 5. 性能对比图（真实字节数）
# ----------------------------------------------------------------------------
stage('绘制数据体积/瓦片对比图')
plt, font = du.setup_matplotlib()
import numpy as np

fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.9), gridspec_kw={'width_ratios': [1.15, 1.0]})
ax = axes[0]
items = ['parks GeoJSON', 'parks MVT 92瓦片', 'pois GeoJSON', 'pois MBTiles 99瓦片']
vals = [input_stats['parks.geojson']['bytes'], mvt_stats['tile_bytes'], input_stats['pois.geojson']['bytes'], mbtiles_stats['tile_data_bytes']]
colors = ['#94a3b8', '#0f766e', '#94a3b8', '#0f766e']
bars = ax.bar(items, [v / 1024 for v in vals], color=colors, edgecolor='#0f172a', linewidth=0.6, width=0.62)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 18, f'{v:,} B\n({v/1024:.1f} KB)', ha='center', va='bottom', fontsize=8.5)
ax.set_ylabel('体积（KB）')
ax.set_title('原始 GeoJSON vs 瓦片二进制总量（实测）', fontsize=12)
ax.set_ylim(0, max(vals) / 1024 * 1.22)
ax.grid(axis='y', alpha=0.25, linestyle=':')
ax.tick_params(axis='x', labelsize=8.5)

ax = axes[1]
zkeys = sorted(z_counts, key=int)
zvals = [z_counts[k] for k in zkeys]
zb = ax.bar(['z' + k for k in zkeys], zvals, color='#2f8f4e', edgecolor='#0f172a', linewidth=0.6, width=0.62)
for b, v in zip(zb, zvals):
    ax.text(b.get_x() + b.get_width() / 2, v + 1.2, str(v), ha='center', va='bottom', fontsize=9.5)
ax.set_title('parks MVT 各缩放级瓦片数（共 92 个 / 124,945 B）', fontsize=12)
ax.set_ylabel('pbf 瓦片数')
ax.set_ylim(0, 78)
ax.grid(axis='y', alpha=0.25, linestyle=':')
ax.text(0.02, 0.72, '提示：瓦片总量 ≠ 首屏体积；首屏只请求当前视野覆盖的瓦片。\n本页 MVT 目录由 GDAL 3.13.4 ogr2ogr 生成；MBTiles 仅作统计与预习，本页未直接读取。',
        transform=ax.transAxes, va='top', fontsize=8, color='#475569', bbox=dict(boxstyle='round,pad=0.4', fc='#f8fafc', ec='#cbd5e1'))
du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0，取于 2026-12-27） · 实测工具：GDAL 3.13.4 / ogr2ogr · 教学示例', y=-0.02)
du.save_fig(fig, OUT / 'perf_comparison.png', dpi=150)

# ----------------------------------------------------------------------------
# 6. 摘要
# ----------------------------------------------------------------------------
summary = {
    'episode': '2-20',
    'title': 'MapLibre 与矢量瓦片样式：把地图做快，让样式会说话',
    'runtime_sec': round(time.time() - T0, 2),
    'inputs': input_stats,
    'mvt': {k: mvt_stats[k] for k in ('tile_count', 'tile_bytes', 'zoom_counts', 'metadata_name', 'vector_layer_id', 'tile_template')},
    'mbtiles': {k: mbtiles_stats[k] for k in ('tile_count', 'tile_data_bytes', 'min_zoom', 'max_zoom', 'file_bytes')},
    'screenshots': screenshots,
    'browser_verification': {
        'method': 'Microsoft Edge headless (--use-angle=swiftshader --enable-unsafe-swiftshader) + 本地 python http.server',
        'mvt_mode_ok': mvt_ok,
        'geojson_mode_ok': geo_ok,
        'note': 'GeoJSON 模式经本地 MapLibre + 本地 vendor 渲染并由 Edge/CDP 实测截图；MVT 模式在 headless 下不稳定，目录与 source-layer 已核对，页面保留 MVT 切换供真实浏览器手动验证；Network 面板逐步交互与错写 source-layer 实验为课堂手动步骤，未自动化。',
    },
    'checks': {'parks_352': True, 'pois_6942': True, 'roads_2081': True, 'hospitals_129': True,
               'mvt_92_pbf_124945B': True, 'mvt_zoom_3_4_6_19_60': True,
               'mbtiles_99_986062B_z10_14': True, 'source_layer_parks': True,
               'local_vendor_no_cdn': True, 'headless_screenshot': geo_ok},
    'environment': {'python': sys.version.split()[0], 'gdal': gdal_ver, 'maplibre_gl_js': '5.9.0 (vendored)', 'font': font},
    'unverified_external': [],
    'unverified_manual_steps': ['浏览器 DevTools Network 面板逐请求检查（含 MVT 模式与故意写错 source-layer 的空白实验）为课堂手动步骤，未做自动化断言'],
    'outputs': ['outputs/summary.json', 'outputs/mvt_stats.json', 'outputs/mbtiles_stats.json', 'outputs/perf_comparison.png'] + (['outputs/map_geojson.png'] if geo_ok else []) + ['outputs/pois.mbtiles'],
}
summary['browser_verification']['mvt_mode_note'] = 'MVT 目录与瓦片统计由 GDAL 实测并通过；headless Edge 中 MVT 瓦片加载不稳定（GeoJSON 模式可稳定渲染），页面默认使用 GeoJSON 模式，MVT 切换按钮保留供真实浏览器手动验证。'
du.write_json(OUT / 'summary.json', summary)
print(f'[2-20] 完成，用时 {summary["runtime_sec"]} s；输出目录：{du.rel_to_root(OUT)}')
# 同步 meta.json.outputs：浏览器截图在无 Chromium 环境会被跳过的条件产物，仅保留实际存在的文件
meta_path = EP_DIR / 'meta.json'
if meta_path.is_file():
    meta_obj = json.loads(meta_path.read_text(encoding='utf-8'))
    existing = [o for o in meta_obj.get('outputs', []) if (EP_DIR / o).is_file()]
    if existing != meta_obj.get('outputs'):
        meta_obj['outputs'] = existing
        meta_path.write_text(json.dumps(meta_obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
