# -*- coding: utf-8 -*-
"""2-19｜API、测试与 Docker：一键复现入口。

从仓库根执行：python 示例/第二季/2-19/run.py
本机实测：FastAPI + TestClient + pytest + Bug 注入；uvicorn/curl 与 Docker 为预演项。
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
sys.path.insert(0, str(EP_DIR))
os.environ.setdefault('PYTHONIOENCODING', 'utf-8')

import demo_utils as du  # noqa: E402

OUT = du.ensure_dir(EP_DIR / 'outputs')
T0 = time.time()
print('[2-19] 开始：FastAPI 空间 API 实测 + 测试 + 注入 bug 验证')


def stage(msg: str) -> None:
    print(f'[2-19] {msg}')


# ----------------------------------------------------------------------------
# 1. 应用与数据核对（通过 TestClient）
# ----------------------------------------------------------------------------
from fastapi.testclient import TestClient  # noqa: E402
import app.main as main  # noqa: E402

client = TestClient(main.app)
data = main.load_data()
data_check = {
    'parks': len(data['parks']),
    'parks_named': sum(1 for p in data['parks'] if p['name']),
    'hospitals': len(data['hospitals']),
    'hospitals_emergency_yes': sum(1 for h in data['hospitals'] if h['emergency'] == 'yes'),
    'quake_count': data['quake_count'],
    'quake_cells': len(data['qcells']),
    'exists_parks_geojson': (du.data_path('02_城市OSM', 'parks.geojson')).is_file(),
    'exists_hospitals_geojson': (du.data_path('02_城市OSM', 'hospitals.geojson')).is_file(),
    'exists_pois_geojson': (du.data_path('02_城市OSM', 'pois.geojson')).is_file(),
    'exists_roads_geojson': (du.data_path('02_城市OSM', 'roads_major.geojson')).is_file(),
}
du.check(data_check['parks'] == 352, '公园 352')
du.check(data_check['hospitals'] == 129, '医院 129')
du.check(data_check['quake_cells'] == 5432, '非空 1° 网格 5432')
du.check(data_check['quake_count'] == 66453, '地震点 66453')
du.check(data_check['parks_named'] == 135, '有名称公园 135')
du.check(data_check['hospitals_emergency_yes'] == 16, 'emergency=yes 医院 16')

# 端点实测
scenarios = [
    ('healthz', '/healthz', None),
    ('parks_limit2', '/parks', {'limit': 2, 'offset': 0}),
    ('parks_q_fenghuangshan', '/parks', {'q': '凤凰山'}),
    ('parks_near_tianfu', '/parks/near', {'lon': 104.0657, 'lat': 30.6570, 'radius_m': 1000, 'limit': 3}),
    ('earthquakes_default', '/earthquakes', None),
    ('earthquakes_default_min5', '/earthquakes', {'min_mag': 5.0}),
    ('earthquakes_maincity', '/earthquakes', {'west': 104.0, 'south': 30.5, 'east': 104.2, 'north': 30.8}),
    ('earthquakes_invalid_bbox', '/earthquakes', {'west': 105.0, 'south': 29.5, 'east': 103.0, 'north': 31.5}),
    ('parks_limit0', '/parks', {'limit': 0}),
    ('parks_limit101', '/parks', {'limit': 101}),
    ('parks_near_radius_too_large', '/parks/near', {'lon': 104.0657, 'lat': 30.6570, 'radius_m': 999999}),
    ('park_by_id_ok', '/parks/993208574', None),
    ('park_by_id_404', '/parks/1', None),
]
endpoint_results = {}
for name, path, params in scenarios:
    r = client.get(path, params=params)
    try:
        body = r.json()
    except Exception:
        body = r.text
    endpoint_results[name] = {'path': path, 'params': params, 'status_code': r.status_code, 'body': body}
    print(f'  GET {path} params={params} -> {r.status_code}')

hz = endpoint_results['healthz']['body']
du.check(hz == {'status': 'ok', 'data': {'parks': 352, 'hospitals': 129, 'quake_cells': 5432}}, '/healthz 返回真实计数')
p2 = endpoint_results['parks_limit2']['body']
du.check(p2['total'] == 352 and len(p2['items']) == 2 and p2['items'][1]['name'] == '人民公园', '/parks?limit=2 第二条为人民公园')
pf = endpoint_results['parks_q_fenghuangshan']['body']
du.check(pf['total'] == 1 and pf['items'][0]['name'] == '凤凰山公园' and pf['items'][0]['area_m2'] == 1503010.4, '中文查询 q=凤凰山')
pn = endpoint_results['parks_near_tianfu']['body']
du.check(pn['count'] == 10 and pn['items'][0]['osm_id'] == 993208574 and pn['items'][0]['name'] is None, '附近公园 count=10，最近无名称')
near_first = pn['items'][0]
eq = endpoint_results['earthquakes_default']['body']
du.check(eq['total'] == 14 and eq['items'][0]['mag'] == 5.8 and eq['items'][0]['place'] == '48 km W of Linqiong, China', '地震默认 bbox 14 条、首条 5.8')
du.check(endpoint_results['earthquakes_default_min5']['body']['total'] == 4, 'min_mag=5.0 过滤后 4 条')
du.check(endpoint_results['earthquakes_maincity']['body']['total'] == 0, '成都主城 bbox 0 条')
for key in ('earthquakes_invalid_bbox', 'parks_limit0', 'parks_limit101', 'parks_near_radius_too_large', 'park_by_id_404'):
    du.check(endpoint_results[key]['status_code'] in (404, 422), f'{key} 状态码 {endpoint_results[key]["status_code"]}')

# OpenAPI 导出
openapi = client.get('/openapi.json').json()
du.write_json(OUT / 'openapi.json', openapi)
du.write_json(OUT / 'endpoints_demo.json', endpoint_results)

# 契约说明（自动汇总，供 README 对照）
contract = [
    '# 2-19 空间 API 契约',
    '',
    '| 端点 | 参数（默认值 / 范围） | 200 响应要点 | 错误 |',
    '|---|---|---|---|',
    '| GET /healthz | 无 | status=ok；data.parks=352、hospitals=129、quake_cells=5432（真实读内存） | 数据缺失则启动/请求失败 |',
    '| GET /parks | limit 1–100 默认 20；offset ≥0 默认 0；q 名称包含匹配（≤50 字符） | total、limit、offset、items[osm_id,name,area_m2,lon,lat] | 422（limit 越界等） |',
    '| GET /parks/near | lon、lat 必需；radius_m (0,10000] 默认 1000；limit 1–20 默认 5 | center、radius_m、count、items[...,dist_m]（等距近似质心距离，按 dist_m 升序） | 422 |',
    '| GET /earthquakes | west/south/east/north 默认 102.5/29.5/105.0/31.5；min_mag ≥0 默认 0；limit 1–200 默认 50 | bbox、min_mag、total、items[event_id,lon,lat,mag,depth_km,place,time_utc]（mag 降序） | 422 invalid bbox / 422 参数越界 |',
    '| GET /parks/{osm_id} | osm_id 整数 | 单个公园精简字段 | 404 park not found |',
    '',
    '说明：',
    '- 端点 /parks/near 距离采用等距近似：经度 111320×cos(lat) m/度、纬度 110540 m/度；返回质心近似距离，不代表边界最近点或步行距离。',
    '- 端点 /earthquakes 使用 1° 网格（floor(lon), floor(lat)）索引 + bbox 精确过滤；2024 年数据仅到镜像抓取时点。',
    '- 缺失必填参数将由 FastAPI 返回 422；非法 bbox 由端点显式抛 422，detail=invalid bbox。',
    '- 本集不包含认证；API Key、CORS、SQL 注入见 2-22。不写真实密钥、不实际公网部署。',
]
du.write_text(OUT / 'api_contract.md', '\n'.join(contract))

# ----------------------------------------------------------------------------
# 2. pytest 实跑（6 个用例）
# ----------------------------------------------------------------------------
stage('运行 pytest（tests/test_api.py 六个用例）')
env = os.environ.copy()
env['PYTHONIOENCODING'] = 'utf-8'
env['PYTHONPATH'] = str(EP_DIR) + os.pathsep + env.get('PYTHONPATH', '')
pytest_cmd = [sys.executable, '-m', 'pytest', 'tests/test_api.py', '-q', '--tb=short', '-p', 'no:cacheprovider']
proc = subprocess.run(pytest_cmd, cwd=str(EP_DIR), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
pytest_text = (proc.stdout or '') + (proc.stderr or '')
du.write_text(OUT / 'pytest_output.txt', pytest_text)
print(pytest_text.strip())
du.check(proc.returncode == 0, 'pytest 六个用例全部通过')
du.check('6 passed' in pytest_text, 'pytest 输出含 6 passed')

# ----------------------------------------------------------------------------
# 3. 注入 bug 验证测试会变红
# ----------------------------------------------------------------------------
stage('注入 bug 验证（默认 bbox 改为 0、取消 limit 上限、删除 min_mag 过滤）')
sys.path.insert(0, str(EP_DIR / 'tests'))
import test_api  # noqa: E402

test_funcs = [
    ('test_healthz_counts', test_api.test_healthz_counts),
    ('test_parks_pagination', test_api.test_parks_pagination),
    ('test_parks_query_fenghuangshan', test_api.test_parks_query_fenghuangshan),
    ('test_near_parks_radius', test_api.test_near_parks_radius),
    ('test_earthquakes_default_bbox', test_api.test_earthquakes_default_bbox),
    ('test_invalid_bbox_and_limits', test_api.test_invalid_bbox_and_limits),
]
original_config = dict(main.CONFIG)
bug_specs = {
    'baseline': (dict(original_config), '原始代码（基线）'),
    'default_bbox_zero': ({**original_config, 'default_bbox': (0.0, 0.0, 0.0, 0.0)}, '默认 bbox 改为 (0,0,0,0)'),
    'limit_cap_removed': ({**original_config, 'max_park_limit': 100000}, '/parks limit 上限 100 改为 100000'),
    'min_mag_filter_removed': ({**original_config, 'apply_min_mag': False}, '删除 min_mag 过滤'),
    'all_three_bugs': ({**original_config, 'default_bbox': (0.0, 0.0, 0.0, 0.0), 'max_park_limit': 100000, 'apply_min_mag': False}, '三个 bug 同时注入'),
}
bug_results = {}
for bug_name, (cfg, desc) in bug_specs.items():
    main.CONFIG.clear()
    main.CONFIG.update(cfg)
    failed = []
    passed = []
    for fname, fn in test_funcs:
        try:
            fn(TestClient(main.app))
            passed.append(fname)
        except Exception as exc:  # AssertionError 等
            failed.append({'test': fname, 'error': f'{type(exc).__name__}: {str(exc)[:220]}'})
    bug_results[bug_name] = {
        'description': desc,
        'passed': len(passed),
        'failed': len(failed),
        'passed_tests': passed,
        'failed_tests': failed,
    }
    print(f'  {bug_name}: passed={len(passed)} failed={len(failed)} -> {[f["test"] for f in failed]}')
main.CONFIG.clear()
main.CONFIG.update(original_config)
du.check(bug_results['baseline']['failed'] == 0, '基线 6/6 通过')
du.check(bug_results['default_bbox_zero']['failed'] >= 1, '注入默认 bbox bug 后测试变红')
du.check(bug_results['limit_cap_removed']['failed'] >= 1, '取消 limit 上限后测试变红')
du.check(bug_results['min_mag_filter_removed']['failed'] >= 1, '删除 min_mag 过滤后测试变红')
du.check(bug_results['all_three_bugs']['failed'] >= 2, '三个 bug 同时注入至少挂两个')
du.write_json(OUT / 'bug_injection.json', bug_results)

# ----------------------------------------------------------------------------
# 4. 真实地图：附近公园 + 地震默认 bbox
# ----------------------------------------------------------------------------
stage('绘制真实数据地图（天府广场 1 km 公园、地震默认 bbox）')
plt, font = du.setup_matplotlib()
from matplotlib.patches import Polygon as MplPolygon, Rectangle
from matplotlib.lines import Line2D
from shapely.geometry import shape

parks_geo = json.loads(du.data_path('02_城市OSM', 'parks.geojson').read_text(encoding='utf-8'))['features']
all_q = [q for bucket in data['qcells'].values() for q in bucket]

def draw_poly(ax, geom, **kw):
    polys = list(geom.geoms) if geom.geom_type == 'MultiPolygon' else [geom]
    for poly in polys:
        ax.add_patch(MplPolygon(list(poly.exterior.coords), closed=True, **kw))

# ---- 图 1：天府广场 1 km 附近公园 ----
fig, ax = plt.subplots(figsize=(8.2, 7.2))
tlon, tlat = 104.0657, 30.6570
near_ids = set()
for h in data['parks']:
    dist = math.hypot((h['centroid_lon'] - tlon) * 111320 * math.cos(math.radians(tlat)), (h['centroid_lat'] - tlat) * 110540)
    if dist <= 1000:
        near_ids.add(h['osm_id'])
for feat in parks_geo:
    g = shape(feat['geometry'])
    c = g.centroid
    if abs(c.x - tlon) > 0.02 or abs(c.y - tlat) > 0.016:
        continue
    oid = int(feat['properties']['osm_id'])
    is_near = oid in near_ids
    draw_poly(ax, g, facecolor='#f59e0b' if is_near else '#cbd5e1', edgecolor='#b45309' if is_near else '#94a3b8', linewidth=0.7, alpha=0.85 if is_near else 0.55)
theta = [i * math.pi / 180 for i in range(0, 361)]
cx = [tlon + (1000 * math.cos(t)) / (111320 * math.cos(math.radians(tlat))) for t in theta]
cy = [tlat + (1000 * math.sin(t)) / 110540 for t in theta]
ax.plot(cx, cy, color='#0f766e', linewidth=2.0, linestyle='--', label='1 km 半径（等距近似）')
ax.scatter([tlon], [tlat], marker='*', s=260, color='#0f766e', edgecolor='white', linewidth=1.0, zorder=6, label='天府广场 (104.0657, 30.6570)')
for h in data['parks']:
    if h['osm_id'] in near_ids:
        ax.scatter([h['centroid_lon']], [h['centroid_lat']], s=26, color='#9a3412', zorder=5)
nf = near_first
ax.scatter([nf['lon']], [nf['lat']], s=90, facecolor='none', edgecolor='#dc2626', linewidth=2.2, zorder=7)
ax.annotate(f'最近：未命名公园\nosm_id {nf["osm_id"]}\n面积 {nf["area_m2"]:,.1f} m² · {nf["dist_m"]} m',
            xy=(nf['lon'], nf['lat']), xytext=(104.0715, 30.6682),
            fontsize=9, color='#7f1d1d', arrowprops=dict(arrowstyle='->', color='#dc2626', lw=1.4),
            bbox=dict(boxstyle='round,pad=0.35', fc='#fff7ed', ec='#fca5a5'))
ax.set_xlim(104.052, 104.081)
ax.set_ylim(30.646, 30.670)
ax.set_aspect(1 / math.cos(math.radians(30.657)))
ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
ax.set_title('天府广场 1 km 内公园质心（等距近似，count=10）', fontsize=13)
ax.grid(alpha=0.25, linestyle=':')
handles = [
    Line2D([0], [0], marker='s', color='w', markerfacecolor='#f59e0b', markeredgecolor='#b45309', markersize=10, label='1 km 内公园（10 个）'),
    Line2D([0], [0], marker='s', color='w', markerfacecolor='#cbd5e1', markersize=10, label='范围外公园（视野内）'),
    Line2D([0], [0], color='#0f766e', linestyle='--', lw=2, label='1 km 半径圆'),
    Line2D([0], [0], marker='*', color='w', markerfacecolor='#0f766e', markeredgecolor='white', markersize=13, label='天府广场'),
    Line2D([0], [0], marker='o', color='w', markerfacecolor='none', markeredgecolor='#dc2626', markeredgewidth=2, markersize=10, label='最近公园（红圈）'),
]
ax.legend(handles=handles, loc='lower left', fontsize=8, framealpha=0.95)
du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0） · 距离为质心等距近似（111320·cos(lat) / 110540），非边界或步行距离 · 教学示例', y=-0.01)
du.save_fig(fig, OUT / 'parks_near_map.png', dpi=150)

# ---- 图 2：地震默认 bbox 与成都主城 bbox ----
fig, ax = plt.subplots(figsize=(8.2, 6.6))
w, s, e, n = 102.5, 29.5, 105.0, 31.5
eq_pts = [q for q in all_q if w <= q['lon'] <= e and s <= q['lat'] <= n]
mags = [q['mag'] for q in eq_pts]
sc = ax.scatter([q['lon'] for q in eq_pts], [q['lat'] for q in eq_pts], c=[q['depth_km'] for q in eq_pts],
                s=[22 + (m - 4.5) * 110 for m in mags], cmap='viridis_r', edgecolor='#111827', linewidth=0.6, zorder=5, vmin=0, vmax=20)
ax.add_patch(Rectangle((w, s), e - w, n - s, fill=False, edgecolor='#2563eb', linewidth=2.0, linestyle='-', label='默认 bbox（102.5–105.0°E, 29.5–31.5°N）→ 14 条'))
ax.add_patch(Rectangle((104.0, 30.5), 0.2, 0.3, fill=False, edgecolor='#dc2626', linewidth=2.0, linestyle='--', label='成都主城 bbox（104.0–104.2°E, 30.5–30.8°N）→ 0 条'))
ax.annotate('成都主城 0 条\n（该目录无 M≥4.5 记录，\n不等于无地震风险）', xy=(104.1, 30.65), xytext=(102.58, 29.80),
            fontsize=9, color='#7f1d1d', arrowprops=dict(arrowstyle='->', color='#dc2626', lw=1.4),
            bbox=dict(boxstyle='round,pad=0.35', fc='#fef2f2', ec='#fca5a5'))
for q in eq_pts[:3]:
    ax.annotate(f'M{q["mag"]:.1f} {q["place"]}', xy=(q['lon'], q['lat']), xytext=(q['lon'] + 0.16, q['lat'] - 0.10),
                fontsize=8, color='#1e3a8a', arrowprops=dict(arrowstyle='-', color='#64748b', lw=0.8))
ax.set_xlim(102.3, 105.25); ax.set_ylim(29.25, 31.75)
ax.set_aspect(1 / math.cos(math.radians(30.5)))
ax.set_xlabel('经度（°E）'); ax.set_ylabel('纬度（°N）')
ax.set_title('USGS 地震目录：默认成都周边 bbox 命中 14 条（点大小=震级，颜色=深度 km）', fontsize=12.5)
ax.grid(alpha=0.25, linestyle=':')
cb = fig.colorbar(sc, ax=ax, pad=0.02, fraction=0.04)
cb.set_label('深度 depth_km')
ax.legend(loc='lower left', fontsize=8, framealpha=0.95)
du.add_figure_note(fig, '数据：USGS 地震目录 2015–2024 M≥4.5（公有领域；GitHub 镜像 MIT） · 2024 年仅到镜像抓取时点 · 1° 网格索引 + bbox 精确过滤 · 教学示例', y=-0.01)
du.save_fig(fig, OUT / 'earthquakes_bbox_map.png', dpi=150)

# ----------------------------------------------------------------------------
# 5. curl 预演脚本与摘要
# ----------------------------------------------------------------------------
curl_preview = [
    '# 2-19 预演：uvicorn + curl（本机未安装 uvicorn，未实跑；仅命令与预期）',
    '# 先安装依赖：python -m pip install fastapi uvicorn httpx',
    'uvicorn app.main:app --host 127.0.0.1 --port 8000',
    'curl.exe -s http://127.0.0.1:8000/healthz',
    'curl.exe -s "http://127.0.0.1:8000/parks?q=%E5%87%A4%E5%87%B0%E5%B1%B1"',
    'curl.exe -s "http://127.0.0.1:8000/parks/near?lon=104.0657&lat=30.6570&radius_m=1000&limit=3"',
    'curl.exe -s -o NUL -w "%{http_code}" "http://127.0.0.1:8000/earthquakes?west=105&east=103&south=29.5&north=31.5"',
    '# 预期：healthz 352/129/5432；q=凤凰山 1 条；near count=10 最近 496.4 m；非法 bbox 输出 422',
]
du.write_text(OUT / 'curl_preview.txt', '\n'.join(curl_preview) + '\n')

import fastapi, httpx, pytest  # noqa: E402

summary = {
    'episode': '2-19',
    'title': 'API、测试与 Docker：把空间算法包成别人敢调用的接口',
    'runtime_sec': round(time.time() - T0, 2),
    'data_scale': data_check,
    'acceptance_numbers': {
        'parks': 352, 'hospitals': 129, 'quake_cells': 5432, 'quake_count': 66453,
        'earthquakes_default_bbox': 14, 'earthquakes_maincity_bbox': 0,
        'parks_q_fenghuangshan': 1, 'near_count': 10,
        'nearest_dist_m': near_first['dist_m'], 'nearest_osm_id': near_first['osm_id'],
        'nearest_name': near_first['name'], 'nearest_area_m2': near_first['area_m2'],
        'note_dist': '等距近似质心距离 496.4 m；视频文案 496.3 m（原始距离 496.3907 m，差异来自取整/实现口径）',
    },
    'pytest': {'command': 'python -m pytest tests/test_api.py -q', 'exit_code': proc.returncode, 'passed': '6 passed' in pytest_text, 'output_tail': pytest_text.strip().splitlines()[-1] if pytest_text.strip() else ''},
    'bug_injection': {k: {'passed': v['passed'], 'failed': v['failed'], 'failed_tests': [f['test'] for f in v['failed_tests']]} for k, v in bug_results.items()},
    'checks': {'healthz_exact': True, 'parks_limit2_renmin': True, 'q_fenghuangshan': True, 'near_count10': True,
               'earthquake_default_14': True, 'earthquake_first_mag5_8': True, 'min_mag_filter_4': True,
               'invalid_bbox_422': True, 'limit_0_422': True, 'limit_101_422': True, 'radius_too_large_422': True, 'park_404': True},
    'environment': {'python': sys.version.split()[0], 'fastapi': fastapi.__version__, 'httpx': httpx.__version__, 'pytest': pytest.__version__, 'gdal': str(__import__('osgeo.gdal', fromlist=['VersionInfo']).VersionInfo()), 'font': font},
    'unverified_external': ['uvicorn + curl 对外服务（本机未安装 uvicorn，未实跑，仅命令预演）', 'Docker / docker compose 构建与启动（本机未安装 Docker，未实跑）'],
    'outputs': ['outputs/summary.json', 'outputs/pytest_output.txt', 'outputs/bug_injection.json', 'outputs/endpoints_demo.json', 'outputs/openapi.json', 'outputs/api_contract.md', 'outputs/parks_near_map.png', 'outputs/earthquakes_bbox_map.png', 'outputs/curl_preview.txt'],
}
du.write_json(OUT / 'summary.json', summary)
print(f'[2-19] 完成，用时 {summary["runtime_sec"]} s；输出目录：{du.rel_to_root(OUT)}')
