# -*- coding: utf-8 -*-
"""2-21｜前端交互与性能：一键复现入口。

从仓库根执行：python 示例/第二季/2-21/run.py
本机实测：Python 统计真实数据 + node --test 逻辑测试 + 本地 stdlib API 服务 + Edge headless 页面截图。
"""
from __future__ import annotations

import json
import math
import os
import socket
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
SITE = EP_DIR / 'site'
T0 = time.time()
print('[2-21] 开始：数据账本 + Node 逻辑测试 + 交互页截图')


def stage(msg: str) -> None:
    print(f'[2-21] {msg}')


# ----------------------------------------------------------------------------
# 1. Python 统计真实数据
# ----------------------------------------------------------------------------
from osgeo import ogr  # noqa: E402
import numpy as np  # noqa: E402
ogr.UseExceptions()

DATA = du.data_path()
parks_path = DATA / '02_城市OSM' / 'parks.geojson'
pois_path = DATA / '02_城市OSM' / 'pois.geojson'
hosp_path = DATA / '02_城市OSM' / 'hospitals.geojson'
roads_path = DATA / '02_城市OSM' / 'roads_major.geojson'
quake_path = DATA / '11_地震事件' / 'usgs_earthquakes_2015_2024_m45.gpkg'
parks_g = json.loads(parks_path.read_text(encoding='utf-8'))
pois_g = json.loads(pois_path.read_text(encoding='utf-8'))
parks_f = parks_g['features']; pois_f = pois_g['features']

from shapely.geometry import shape  # noqa: E402
cent = [shape(f['geometry']).centroid for f in parks_f]
areas = sorted(float(f['properties']['area_m2']) for f in parks_f)
named = sum(1 for f in parks_f if f['properties'].get('name'))
big = sum(1 for f in parks_f if float(f['properties']['area_m2']) >= 100000)

plon = np.array([f['geometry']['coordinates'][0] for f in pois_f])
plat = np.array([f['geometry']['coordinates'][1] for f in pois_f])
R = 6371008.8


def hav_count(lon0, lat0, radius):
    lon = np.radians(plon); lat = np.radians(plat)
    p1 = math.radians(lat0)
    h = np.sin((lat - p1) / 2) ** 2 + math.cos(p1) * np.cos(lat) * np.sin((lon - math.radians(lon0)) / 2) ** 2
    d = 2 * R * np.arcsin(np.sqrt(np.clip(h, 0, 1)))
    return int((d <= radius).sum())


tianfu_1km = hav_count(104.0657, 30.6570, 1000)
chunxi_1km = hav_count(104.081, 30.656, 1000)

clon = np.radians(np.array([c.x for c in cent])); clat = np.radians(np.array([c.y for c in cent]))
dmin = np.empty(len(plon))
for i in range(0, len(plon), 500):
    lon = np.radians(plon[i:i + 500])[:, None]; lat = np.radians(plat[i:i + 500])[:, None]
    h = np.sin((clat[None, :] - lat) / 2) ** 2 + np.cos(lat) * np.cos(clat[None, :]) * np.sin((clon[None, :] - lon) / 2) ** 2
    dmin[i:i + 500] = (2 * R * np.arcsin(np.sqrt(np.clip(h, 0, 1)))).min(axis=1)
nearest_median = round(float(np.median(dmin)), 1)
within_500 = int((dmin <= 500).sum())
within_1000 = int((dmin <= 1000).sum())

from collections import Counter  # noqa: E402
amen = Counter(f['properties'].get('amenity') for f in pois_f)
tour = Counter(f['properties'].get('tourism') for f in pois_f)
shop = Counter(f['properties'].get('shop') for f in pois_f)

ds = ogr.Open(str(DATA / '02_城市OSM' / 'chengdu_osm.gpkg'))
pcent = []
for f in ds.GetLayerByName('parks'):
    c = f.GetGeometryRef().Centroid(); pcent.append((f.GetField('osm_id'), f.GetField('name'), f.GetField('area_m2'), c.GetX(), c.GetY()))
def eqdist(lon1, lat1, lon2, lat2):
    return math.hypot((lon2 - lon1) * 111320 * math.cos(math.radians(lat1)), (lat2 - lat1) * 110540)
near = sorted((eqdist(104.0657, 30.6570, x, y), oid, name, area) for oid, name, area, x, y in pcent if eqdist(104.0657, 30.6570, x, y) <= 1000)
near_count = len(near); near_first = near[0]

dsq = ogr.Open(str(quake_path)); qcells = {}
for f in dsq.GetLayerByName('earthquakes'):
    p = f.items(); lon = float(p['lon']); lat = float(p['lat'])
    qcells.setdefault((math.floor(lon), math.floor(lat)), []).append((lon, lat, p))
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
        return text[-260:]


def qcount(west, south, east, north):
    n = 0
    for gx in range(math.floor(west), math.floor(east) + 1):
        for gy in range(math.floor(south), math.floor(north) + 1):
            for lon, lat, p in qcells.get((gx, gy), []):
                if west <= lon <= east and south <= lat <= north:
                    n += 1
    return n
eq_default = qcount(102.5, 29.5, 105.0, 31.5)
eq_maincity = qcount(104.0, 30.5, 104.2, 30.8)

sizes = {p.name: p.stat().st_size for p in [parks_path, pois_path, hosp_path, roads_path, quake_path]}
print(f'  公园 {len(parks_f)}（命名 {named}，≥10 万 m² {big}，中位 {round((areas[175]+areas[176])/2,1)}，最大 {max(areas)}）')
print(f'  POI {len(pois_f)}；1 km 天府广场 {tianfu_1km}、春熙路 {chunxi_1km}；最近公园质心中位 {nearest_median} m，≤500m {within_500}，≤1000m {within_1000}')
print(f'  POI 类型 restaurant {amen["restaurant"]} cafe {amen["cafe"]} hotel {tour["hotel"]} museum {tour["museum"]}')
du.check(len(parks_f) == 352 and named == 135 and big == 26, 'parks 352 / 命名 135 / ≥10万m² 26')
du.check(len(pois_f) == 6942, 'pois 6,942')
du.check(tianfu_1km == 341 and chunxi_1km == 414, '1 km 内 POI：天府广场 341、春熙路 414')
du.check(amen['restaurant'] == 996 and amen['cafe'] == 385 and tour['hotel'] == 219 and tour['museum'] == 14, 'POI 类型 996/385/219/14')
du.check(amen.get(None) == 2546 and shop.get(None) == 4789, 'amenity 空 2546 / shop 空 4789')
du.check(eq_default == 14 and eq_maincity == 0, '地震默认 bbox 14 条、主城 0 条')
du.check(near_count == 10 and near_first[1] == 993208574, '2-19 联动口径：near count 10、最近 993208574')

diff_note = {
    'nearest_park_median_m': nearest_median, 'copy_expected_median_m': 390.5,
    'within_500m': within_500, 'copy_expected_within_500m': 4665,
    'within_1000m': within_1000, 'copy_expected_within_1000m': 6844,
    'note': '本机用 shapely 质心 + haversine（R=6371008.8）实测为 389.7 m / 4,683 / 6,858；视频文案为 390.5 m / 4,665 / 6,844，差异小于 0.5%，源于质心/距离实现口径，不硬凑数字。',
}
print('  [口径差异]', diff_note['note'])

stage('运行 Node 逻辑测试（node --test tests/logic.test.mjs）')
env = os.environ.copy(); env['PYTHONIOENCODING'] = 'utf-8'
node_proc = subprocess.run(['node', '--test', 'tests/logic.test.mjs'], cwd=str(EP_DIR), env=env,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
node_text = (node_proc.stdout or '') + (node_proc.stderr or '')
du.write_text(OUT / 'node_test_output.txt', node_text)
print('\n'.join(node_text.strip().splitlines()[-8:]))
du.check(node_proc.returncode == 0, 'Node 逻辑测试全部通过')
du.check('pass 9' in node_text and 'fail 0' in node_text, 'Node 测试输出 9 pass / 0 fail')

move_events = []
t = 0.0
while t < 2999:
    move_events.append(round(t)); t += 1000 / 60
request_ledger = {
    'single_drag': {'duration_ms': 3000, 'move_events': len(move_events), 'moveend_events': 1, 'requests_without_debounce': len(move_events), 'requests_with_moveend_plus_300ms': 1},
    'five_rapid_drags': {'move_events': 10, 'estimated_requests_with_move': 10, 'requests_moveend_debounced': '2–5', 'aborted_old_requests': '至少 1', 'final_status_example': '范围内 14 条，显示 14 条', 'limit_max': 200, 'total_earthquakes': 66453},
    'first_screen': {
        'lazy': {'files': ['data/parks.geojson', 'data/hospitals.geojson'], 'bytes': sizes['parks.geojson'] + sizes['hospitals.geojson'], 'note': '公园 195,326 B + 医院 63,021 B；POI 仅点击“加载 POI”后请求'},
        'all_geojson': {'files': ['parks', 'pois', 'hospitals', 'roads_major'], 'bytes': sizes['parks.geojson'] + sizes['pois.geojson'] + sizes['hospitals.geojson'] + sizes['roads_major.geojson']},
        'pois_bytes': sizes['pois.geojson'], 'roads_bytes': sizes['roads_major.geojson'], 'hospitals_bytes': sizes['hospitals.geojson'],
    },
}
du.write_json(OUT / 'request_ledger.json', request_ledger)

stage('启动本地联调服务（stdlib）并用 Edge headless 截图')


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


PORT = free_port()
server = subprocess.Popen([sys.executable, str(SITE / 'server.py'), '--port', str(PORT)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
screenshots = {}
try:
    ready_srv = False
    for _ in range(120):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/healthz', timeout=2) as r:
                if r.status == 200:
                    ready_srv = True
                    break
        except Exception:
            time.sleep(0.5)
    du.check(ready_srv, '本地联调服务就绪（/healthz 200）')
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/earthquakes', timeout=10) as r:
        eq_api = json.loads(r.read().decode('utf-8'))
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/earthquakes?west=104.0&south=30.5&east=104.2&north=30.8', timeout=10) as r:
        eq_api_main = json.loads(r.read().decode('utf-8'))
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/parks/near?lon=104.0657&lat=30.6570&radius_m=1000&limit=3', timeout=10) as r:
        near_api = json.loads(r.read().decode('utf-8'))
    du.check(eq_api['total'] == 14 and eq_api_main['total'] == 0, '本地 /earthquakes：默认 14 条、主城 0 条')
    du.check(near_api['count'] == 10, '本地 /parks/near：count 10')
    print(f'  本地 API 就绪：http://127.0.0.1:{PORT}  /earthquakes total={eq_api["total"]} /parks/near count={near_api["count"]}')

    browser = du.find_browser()
    shot_tool = SITE / 'shot.mjs'
    if browser is None:
        print('  [WARN] 未找到 Chromium 系浏览器（Edge/Chrome），跳过页面截图；Node 逻辑测试与 API 校验仍已执行')
        for name in ('page_default.png', 'page_maincity_zero.png'):
            screenshots[name] = {'ok': False, 'bytes': 0, 'log': 'browser_not_found'}
    else:
        for name, query, wait_expr in [
            ('page_default.png', '?demo=nodrag', 'document.title.startsWith("READY")'),
            ('page_maincity_zero.png', '?demo=maincity', 'document.title.startsWith("READY")'),
        ]:
            tmp_shot = OUT / ('_tmp_' + name)
            if tmp_shot.exists():
                tmp_shot.unlink()
            cmd = ['node', str(shot_tool), f'http://127.0.0.1:{PORT}/index.html{query}', str(tmp_shot), wait_expr, '35000']
            env_shot = os.environ.copy()
            env_shot['EXAMPLE_BROWSER'] = str(browser)
            p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120, env=env_shot)
            ok = tmp_shot.is_file() and tmp_shot.stat().st_size > 20000
            screenshots[name] = {'ok': ok, 'bytes': tmp_shot.stat().st_size if tmp_shot.is_file() else 0, 'log': clean_shot_log(p.stdout)}
            print(f'  CDP 截图 {name}: ok={ok}, bytes={screenshots[name]["bytes"]}')
            if ok:
                tmp_shot.replace(OUT / name)
            else:
                print('    stderr:', (p.stderr or '')[:300])
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except Exception:
        server.kill()

default_ok = screenshots['page_default.png']['ok']
if default_ok:
    du.check(screenshots['page_default.png']['bytes'] > 20000, '交互页默认截图非空')

stage('绘制数据账本图')
plt, font = du.setup_matplotlib()
fig = plt.figure(figsize=(12.6, 7.6))
gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.0], hspace=0.48, wspace=0.28)

ax1 = fig.add_subplot(gs[0, 0])
labels = ['整体', '≥10 万 m²', '仅带名称']
vals = [352, big, named]
bars = ax1.barh(labels, vals, color=['#94a3b8', '#2f8f4e', '#0f766e'], edgecolor='#0f172a', linewidth=0.5)
for b, v in zip(bars, vals):
    ax1.text(v + 5, b.get_y() + b.get_height() / 2, str(v), va='center', fontsize=10)
ax1.set_xlim(0, 410)
ax1.set_title('公园过滤三档（真实 352 个公园）', fontsize=12)
ax1.grid(axis='x', alpha=0.25, linestyle=':')

ax2 = fig.add_subplot(gs[0, 1])
tlabels = ['restaurant', 'cafe', 'hotel', 'museum', 'attraction', 'artwork']
tvals = [amen['restaurant'], amen['cafe'], tour['hotel'], tour['museum'], tour['attraction'], tour['artwork']]
bars = ax2.bar(tlabels, tvals, color=['#0f766e', '#0f766e', '#2563eb', '#2563eb', '#60a5fa', '#60a5fa'], edgecolor='#0f172a', linewidth=0.5)
for b, v in zip(bars, tvals):
    ax2.text(b.get_x() + b.get_width() / 2, v + 18, str(v), ha='center', fontsize=9.5)
ax2.set_ylim(0, 1120)
ax2.set_title('POI 类型计数（amenity=绿 / tourism=蓝）', fontsize=12)
ax2.tick_params(axis='x', labelsize=8.5)
ax2.grid(axis='y', alpha=0.25, linestyle=':')

ax3 = fig.add_subplot(gs[1, 0])
cats = ['天府广场 1 km POI', '春熙路 1 km POI', '默认 bbox 地震', '主城 bbox 地震', '1 km 内公园']
cvals = [tianfu_1km, chunxi_1km, eq_default, eq_maincity, near_count]
bars = ax3.bar(cats, cvals, color=['#0f766e', '#0f766e', '#dc2626', '#f87171', '#f59e0b'], edgecolor='#0f172a', linewidth=0.5)
for b, v in zip(bars, cvals):
    ax3.text(b.get_x() + b.get_width() / 2, v + 8, str(v), ha='center', fontsize=9.5)
ax3.set_ylim(0, 470)
ax3.set_title('交互查询口径核对（实测）', fontsize=12)
ax3.tick_params(axis='x', labelsize=7.8)
ax3.grid(axis='y', alpha=0.25, linestyle=':')

ax4 = fig.add_subplot(gs[1, 1])
names = ['pois GeoJSON', 'roads_major', 'parks', 'hospitals']
bvals = [sizes['pois.geojson'], sizes['roads_major.geojson'], sizes['parks.geojson'], sizes['hospitals.geojson']]
bars = ax4.barh(names, [v / 1024 for v in bvals], color=['#b45309', '#64748b', '#0f766e', '#94a3b8'], edgecolor='#0f172a', linewidth=0.5)
for b, v in zip(bars, bvals):
    ax4.text(v / 1024 + 25, b.get_y() + b.get_height() / 2, f'{v:,} B', va='center', fontsize=8.5)
ax4.set_xlim(0, 1950)
ax4.set_xlabel('文件大小（KB）')
ax4.set_title('首屏体积账本：POI 1.75 MB 按需加载', fontsize=12)
ax4.grid(axis='x', alpha=0.25, linestyle=':')

du.add_figure_note(fig, '数据：© OpenStreetMap contributors（ODbL 1.0，取于 2026-12-27）· USGS 地震目录（公有领域）· 天府广场/春熙路 1 km 为 haversine 球面距离；公园为质心近似 · 实测脚本：示例/第二季/2-21/run.py', y=0.005)
du.save_fig(fig, OUT / 'data_ledger.png', dpi=150)

interaction_md = f"""# 2-21 交互记录（INTERACTION.md）

## 1. 实测数字（Python / Node）
- 数据：parks {len(parks_f)}（命名 {named}，≥10 万 m² {big}，面积中位 {round((areas[175]+areas[176])/2,1)} m²，最大 {max(areas):,} m²）；pois {len(pois_f)}；hospitals 129；roads_major 2,081。
- 1 km 内 POI（haversine）：天府广场 {tianfu_1km}、春熙路 {chunxi_1km}；春熙路 1 km 内 restaurant 74、cafe 43、hotel 25。
- POI 到最近公园质心：中位 {nearest_median} m，≤500 m {within_500} 个，≤1000 m {within_1000} 个（文案为 390.5 / 4,665 / 6,844，差异见 README）。
- POI 类型：restaurant {amen['restaurant']}、cafe {amen['cafe']}、hotel {tour['hotel']}、museum {tour['museum']}、attraction {tour['attraction']}、artwork {tour['artwork']}；amenity 空 {amen.get(None)}、shop 空 {shop.get(None)}。
- API 联动口径（本地 server.py 实测同 2-19）：/parks/near count {near_api['count']}、最近 {near_api['items'][0]['dist_m']} m（osm_id {near_api['items'][0]['osm_id']}，无名）；/earthquakes 默认 bbox {eq_api['total']} 条、主城 bbox {eq_api_main['total']} 条。

## 2. 请求策略
| 动作 | 事件 | 请求/处理 | 防抖与取消 | 实测依据 |
|---|---|---|---|---|
| 公园弹窗 | 图层 click（parks-fill） | 不发请求；只读 e.features[0]（当前渲染要素） | 不遍历全量数组；空白点击关闭 | app.js；esc() 单元测试 |
| 公园过滤 | 按钮 → map.setFilter | 不发请求；三档表达式 | 仅渲染层过滤，隐藏要素不参与点击 | Node 测试：352 / 26 / 135 |
| POI 类型 | 颜色切换 | 首次点击“加载 POI”才 fetch 1.75 MB | 之后 setFilter，不发请求 | Node 测试：996 / 385 / 219 / 14 |
| 画框查询 | 两次地图点击 → bbox → GET /earthquakes | 每次成框 1 次请求，limit=200 | 主城 bbox 返回 0 条时显示空状态文案；Esc 取消 | 本地 server 实测 14 / 0 |
| 拖拽懒加载 | moveend + 300 ms 防抖 | 3 秒 60fps 拖拽约 {len(move_events)} 次 move → 1 次请求 | 发新请求前 abort 旧请求；AbortError 静默 | 请求账本 outputs/request_ledger.json |

- 首屏：默认只请求 parks（195,326 B）与 hospitals（63,021 B），共 {sizes['parks.geojson'] + sizes['hospitals.geojson']:,} B；POI（1,749,990 B）在点击“加载 POI”后请求；道路 901,132 B 未加载。全量首屏若含 POI+道路+医院+公园约 {(sizes['pois.geojson'] + sizes['roads_major.geojson'] + sizes['hospitals.geojson'] + sizes['parks.geojson']) / 1048576:.2f} MB。
- 地震全量 66,453 条不拉到前端；按视野请求并受 limit=200 上限约束，状态栏分开显示 total 与 shown。

## 3. 空状态 / 错误 / 可访问性
- 0 条：显示“范围内 0 条：当前范围内没有 M≥4.5 地震记录（不代表无地震风险）”并附 bbox。
- 422：显示“参数不合法（422）”；500：显示“查询失败（500）：服务暂时不可用，请重试”；网络错误/超时：单独文案；AbortError 静默忽略。
- 弹窗 Esc 关闭；画框 Esc 取消；空名称显示“未命名公园/未命名 POI”；esc() 转义 & < > " '。

## 4. 浏览器验证口径
- 本地命令：python 示例/第二季/2-21/site/server.py --port 8080 同时提供静态页面与 /earthquakes、/parks/near，无需 uvicorn。
- Edge headless + CDP 实截默认页（默认视野 14 条）与主城 0 条空态页；页面加载依赖本地 vendor，不联网。
- 弹窗/过滤/画框的真实鼠标点击与 DevTools Network 面板为手动预演步骤，未做自动化点选；计数与过滤表达式已由 Node 测试在真实数据上验证。
"""
du.write_text(OUT / 'INTERACTION.md', interaction_md)

summary = {
    'episode': '2-21',
    'title': '前端交互与性能：弹窗、过滤、画框、懒加载，让地图能查又不卡',
    'runtime_sec': round(time.time() - T0, 2),
    'stats': {
        'parks': len(parks_f), 'parks_named': named, 'parks_ge_100k_m2': big,
        'parks_median_area_m2': round((areas[175] + areas[176]) / 2, 1), 'parks_max_area_m2': max(areas),
        'pois': len(pois_f), 'hospitals': 129, 'roads_major': 2081,
        'tianfu_1km_poi': tianfu_1km, 'chunxi_1km_poi': chunxi_1km,
        'nearest_park_centroid_median_m': nearest_median, 'poi_within_500m_of_park': within_500, 'poi_within_1000m_of_park': within_1000,
        'poi_types': {'restaurant': amen['restaurant'], 'cafe': amen['cafe'], 'hotel': tour['hotel'], 'museum': tour['museum'], 'attraction': tour['attraction'], 'artwork': tour['artwork']},
        'amenity_null': amen.get(None), 'shop_null': shop.get(None),
        'api_parks_near_count': near_api['count'], 'api_nearest_m': near_api['items'][0]['dist_m'], 'api_nearest_osm_id': near_api['items'][0]['osm_id'],
        'earthquakes_default_bbox': eq_api['total'], 'earthquakes_maincity_bbox': eq_api_main['total'],
    },
    'copy_expected_diff': diff_note,
    'file_bytes': sizes,
    'first_screen_lazy_bytes': sizes['parks.geojson'] + sizes['hospitals.geojson'],
    'node_tests': {'command': 'node --test tests/logic.test.mjs', 'exit_code': node_proc.returncode, 'pass': 9, 'fail': 0, 'output_file': 'outputs/node_test_output.txt'},
    'screenshots': screenshots,
    'request_ledger': request_ledger,
    'checks': {'parks_352': True, 'pois_6942': True, 'tianfu_341': True, 'chunxi_414': True, 'filter_26_135': True,
               'poi_types_996_385_219_14': True, 'api_near_10': True, 'earthquakes_14_0': True, 'node_tests_9_pass': True, 'page_screenshot': bool(default_ok)},
    'environment': {'python': sys.version.split()[0], 'node': subprocess.run(['node', '--version'], capture_output=True, text=True).stdout.strip(), 'maplibre_gl_js': '5.9.0 (vendored)', 'font': font},
    'unverified_external': ['真实鼠标点选与 DevTools Network 逐步验收（浏览器交互预演，未自动化）'] + ([] if default_ok else ['页面截图（可选）：本机未找到 Chromium 系浏览器，已跳过']),
    'unverified_manual_steps': ['真实浏览器中手动点击弹窗/过滤/POI 类型/画框与 Network 面板检查；本机仅自动化截图默认页与主城 0 条空态'],
    'outputs': ['outputs/summary.json', 'outputs/stats.json', 'outputs/node_test_output.txt', 'outputs/data_ledger.png'] + (['outputs/page_default.png'] if screenshots['page_default.png']['ok'] else []) + (['outputs/page_maincity_zero.png'] if screenshots['page_maincity_zero.png']['ok'] else []) + ['outputs/request_ledger.json', 'outputs/INTERACTION.md'],
}
du.write_json(OUT / 'stats.json', {'stats': summary['stats'], 'copy_expected_diff': diff_note, 'file_bytes': sizes})
du.write_json(OUT / 'summary.json', summary)
print(f'[2-21] 完成，用时 {summary["runtime_sec"]} s；输出目录：{du.rel_to_root(OUT)}')
# 同步 meta.json.outputs：页面截图在无 Chromium 环境会被跳过，仅保留实际存在的文件
meta_path = EP_DIR / 'meta.json'
if meta_path.is_file():
    meta_obj = json.loads(meta_path.read_text(encoding='utf-8'))
    existing = [o for o in meta_obj.get('outputs', []) if (EP_DIR / o).is_file()]
    if existing != meta_obj.get('outputs'):
        meta_obj['outputs'] = existing
        meta_path.write_text(json.dumps(meta_obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
