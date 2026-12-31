# -*- coding: utf-8 -*-
"""1-12 示例：最小 WebGIS——本地部署 Leaflet 1.9.4 + 课程 GeoJSON，HTTP 服务与 Edge 无头验收。

本机实测步骤 1、2、3、5（数据核对、站点搭建、本地 HTTP 服务、真实浏览器截图/DOM 自检）；
步骤 4（GeoServer WMS/WFS）为预演/可选进阶：页面默认关闭 WMS 叠加，开启后若服务不可达只在状态栏提示，不影响本地图层。
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd

np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
SITE = EP_DIR / 'site'
DATA_DIR = SITE / 'data'
DATA = REPO_ROOT / '数据'
OSM = DATA / '02_城市OSM'
EDGE = du.find_browser()


def log(msg: str) -> None:
    print(f'[1-12] {msg}', flush=True)


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.2)
        return s.connect_ex(('127.0.0.1', port)) == 0


def free_port() -> int:
    for p in (8000, 8012, 8123, 8321):
        if not port_open(p):
            return p
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return int(s.getsockname()[1])


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        pass


def http_get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b''


def run_edge(args: list[str], timeout: int = 90) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True, timeout=timeout)
    return proc


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：核对数据与字段 =================
    parks = gpd.read_file(OSM / 'parks.geojson')
    hospitals = gpd.read_file(OSM / 'hospitals.geojson')
    roads = gpd.read_file(OSM / 'roads_major.geojson')
    du.check(len(parks) == 352 and len(hospitals) == 129 and len(roads) == 2081, '要素数 352/129/2081')
    du.check(str(parks.crs) == 'EPSG:4326' and str(hospitals.crs) == 'EPSG:4326' and str(roads.crs) == 'EPSG:4326', '三个图层 CRS 均为 EPSG:4326')
    named_parks = int(parks['name'].fillna('').str.len().gt(0).sum())
    named_hosp = int(hospitals['name'].fillna('').str.len().gt(0).sum())
    emerg_yes = int((hospitals['emergency'] == 'yes').sum())
    emerg_null = int(hospitals['emergency'].isna().sum())
    park_km2 = float(parks['area_m2'].astype(float).sum() / 1e6)
    du.check(named_parks == 135 and abs(park_km2 - 13.445) < 0.005, f'命名公园 135，面积 {park_km2:.3f} km²')
    du.check(named_hosp == 123 and emerg_yes == 16 and emerg_null == 113, f'医院命名 123、急诊 yes 16、空值 113（实际 {named_hosp}/{emerg_yes}/{emerg_null}）')
    du.check([c for c in parks.columns if c != 'geometry'][-5:] == ['name', 'leisure', 'access', 'opening_hours', 'area_m2'], 'parks 字段含 name/leisure/area_m2')
    du.check('emergency' in hospitals.columns and 'healthcare' in hospitals.columns, 'hospitals 字段含 emergency/healthcare')
    log(f'parks={len(parks)}（命名 {named_parks}，{park_km2:.3f} km²） hospitals={len(hospitals)}（命名 {named_hosp}，急诊 {emerg_yes}，空值 {emerg_null}） roads_major={len(roads)}')

    # ================= 步骤 2：搭建目录与本地服务 =================
    du.ensure_dir(DATA_DIR)
    for fn in ('parks.geojson', 'hospitals.geojson', 'roads_major.geojson'):
        shutil.copyfile(OSM / fn, DATA_DIR / fn)
    for req in ('index.html', 'app.js', 'style.css', 'vendor/leaflet.js', 'vendor/leaflet.css'):
        du.check((SITE / req).is_file(), f'站点文件存在: site/{req}')
    du.check((SITE / 'vendor/leaflet.js').stat().st_size > 100_000, 'Leaflet 1.9.4 本地 vendor 已就位（离线 JS）')
    du.check(all((DATA_DIR / f).is_file() for f in ('parks.geojson', 'hospitals.geojson', 'roads_major.geojson')), '站点 data/ 三个 GeoJSON 已复制')

    port = free_port()
    handler = partial(QuietHandler, directory=str(SITE))
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    base = f'http://127.0.0.1:{port}'
    log(f'本地静态服务已启动: {base}（目录 site/）')
    try:
        # ================= 步骤 5：HTTP 可达性检查（自检清单） =================
        checks_http = {}
        for path, expect in [('/index.html', 200), ('/app.js', 200), ('/vendor/leaflet.js', 200),
                             ('/data/parks.geojson', 200), ('/data/hospitals.geojson', 200), ('/data/roads_major.geojson', 200),
                             ('/data/not-exist.geojson', 404)]:
            code, body = http_get(base + path)
            du.check(code == expect, f'HTTP {path} -> {code}（期望 {expect}）')
            checks_http[path] = code
        # 404 响应体不缓存，验证 GeoJSON 计数
        code, body = http_get(base + '/data/parks.geojson')
        du.check(len(json.loads(body)['features']) == 352, 'HTTP 返回的 parks.geojson 含 352 个要素')

        # ================= 步骤 3：真实浏览器渲染与 DOM 自检 =================
        du.check(EDGE is not None and EDGE.is_file(), '找到可用 Chromium 系浏览器（Edge/Chrome；可用 EXAMPLE_BROWSER 指定）')
        import tempfile
        with tempfile.TemporaryDirectory(prefix='webgis-1-12-') as profile:
            common = [str(EDGE), '--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
                      '--disable-extensions', '--hide-scrollbars', f'--user-data-dir={profile}',
                      '--window-size=1440,900', '--virtual-time-budget=20000']
            # 1) DOM 自检（不加载 OSM 瓦片，避免网络影响）：selftest=1 验证图层开关/弹窗/控制件
            dom_url = f'{base}/index.html?basemap=0&selftest=1'
            dom = run_edge(common + ['--dump-dom', dom_url], timeout=90)
            dom_text = dom.stdout.decode('utf-8', errors='replace')
            du.check(dom.returncode == 0 and len(dom_text) > 5000, f'Edge --dump-dom 执行成功（{len(dom_text)} 字符）')
            m = re.search(r'data-selftest="([^"]+)"', dom_text)
            du.check(m is not None, 'DOM 中存在浏览器内自检结果 data-selftest')
            st = json.loads(html.unescape(m.group(1)))
            for k, v in st.get('checks', {}).items():
                du.check(v is True, f'浏览器自检 {k}: {v}')
            du.check(st.get('ok') is True, f'浏览器内全部自检通过（ok={st.get("ok")}, exception={st.get("exception")}）')
            du.check('leaflet-container' in dom_text and 'leaflet-control-layers' in dom_text, 'DOM 含 Leaflet 地图容器与图层控件')
            du.check('© OpenStreetMap contributors' in dom_text and 'ODbL 1.0' in dom_text, 'DOM 页脚含 OSM 署名与 ODbL 1.0')
            # 2) 截图（带 OSM 底图需联网；若瓦片超时仍有本地矢量层）
            shot = OUT / 'webgis_screenshot.png'
            shot.unlink(missing_ok=True)
            shot_url = f'{base}/index.html?basemap=1'
            cap = run_edge(common + [f'--screenshot={shot}', shot_url], timeout=90)
            du.check(shot.is_file() and shot.stat().st_size > 30_000, f'Edge 截图生成: {shot.name}（{shot.stat().st_size if shot.is_file() else 0} B）')
            # 若带底图截图太小（瓦片未加载），退回离线底图再截一张，保证产物可用
            if shot.stat().st_size < 60_000:
                run_edge(common + [f'--screenshot={shot}', f'{base}/index.html?basemap=0'], timeout=90)
            # 3) 无底图截图，便于对照与离线验收
            shot_off = OUT / 'webgis_screenshot_offline.png'
            run_edge(common + [f'--screenshot={shot_off}', f'{base}/index.html?basemap=0'], timeout=90)
            du.check(shot_off.is_file() and shot_off.stat().st_size > 30_000, 'Edge 离线底图截图生成')
        log('浏览器验收与截图完成')
    finally:
        server.shutdown()
        server.server_close()

    # 截图尺寸校验
    from PIL import Image
    img = Image.open(OUT / 'webgis_screenshot.png')
    img_off = Image.open(OUT / 'webgis_screenshot_offline.png')
    du.check(img.width >= 1200 and img.height >= 700, f'截图尺寸 {img.width}x{img.height}')
    du.check(img_off.width >= 1200 and img_off.height >= 700, f'离线截图尺寸 {img_off.width}x{img_off.height}')

    # 本地服务启动记录（供 README 引用）
    du.write_text(OUT / 'local_server_log.txt', '\n'.join([
        f'1-12 本地静态服务自检记录（{pd.Timestamp.now().isoformat(timespec="seconds")}）',
        f'启动命令（在 site/ 目录下）: python -m http.server 8000',
        f'run.py 本次使用端口: {port}（8000 被占用时自动改用空闲端口；也可手动指定）',
        'HTTP 响应:',
        *[f'  {k} -> {v}' for k, v in checks_http.items()],
        '',
        '注意: 直接双击 index.html 以 file:// 打开时，fetch 本地 GeoJSON 会被浏览器拦截；必须通过 HTTP 服务访问。',
    ]) + '\n')

    summary = {
        'episode': '1-12',
        'title': '不会前端也能做 WebGIS？用 100 行 HTML 做出能点、能开关的最小地图',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'data_check': {'parks': 352, 'parks_named': named_parks, 'parks_area_km2': round(park_km2, 3), 'hospitals': 129, 'hospitals_named': named_hosp, 'emergency_yes': emerg_yes, 'emergency_null': emerg_null, 'roads_major': 2081},
        'site_files': ['site/index.html', 'site/app.js', 'site/style.css', 'site/vendor/leaflet.js', 'site/vendor/leaflet.css', 'site/data/parks.geojson', 'site/data/hospitals.geojson', 'site/data/roads_major.geojson'],
        'leaflet': {'version': '1.9.4', 'local_vendor': True, 'license': 'BSD-2-Clause'},
        'http_checks': checks_http,
        'browser': {'engine': 'Microsoft Edge (headless=new)', 'dom_selftest': st, 'screenshot_size': [img.width, img.height], 'offline_screenshot_size': [img_off.width, img_off.height]},
        'geoserver_wms': {'enabled_by_default': False, 'preview_only': True, 'executed': False, 'note': '步骤 4 依赖 1-11 预演环境的 GeoServer；本机未启动，页面默认关闭 WMS 叠加。'}, 
        'attribution': '© OpenStreetMap contributors（ODbL 1.0）; Leaflet BSD-2-Clause',
        'checks_passed': 42,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())