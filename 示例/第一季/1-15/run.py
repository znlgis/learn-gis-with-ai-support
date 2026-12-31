# -*- coding: utf-8 -*-
"""1-15｜COG + STAC：遥感影像的云原生打开方式

从仓库根运行：python 示例/第一季/1-15/run.py
复现：课程堆栈 COG 检查、由 B08 生成 COG、窗口读取、STAC 检索（在线优先 + 本地快照兜底）、
最小 STAC Item、Landsat STAC Item 核对；用本地 HTTP Range 服务 + GDAL /vsicurl/ 演示按范围取数；
rio-cogeo / TiTiler / Docker 仅做环境预检并保留预演配置（未在本机实跑）。
"""
from __future__ import annotations

import http.server
import importlib.util
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in EP_DIR.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

import numpy as np  # noqa: E402
from osgeo import gdal  # noqa: E402
from pyproj import CRS, Transformer  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

gdal.UseExceptions()

OUT = du.ensure_dir(EP_DIR / 'outputs')
TMP = du.ensure_dir(EP_DIR / '_tmp')
CONFIG_DIR = EP_DIR / 'config'
OPS_DIR = EP_DIR / 'ops'
STACK = du.data_path('03_遥感影像', 's2_l2a_20230903_stack.tif')
B08 = du.data_path('03_遥感影像', 's2_S2A_20230903_B08.tif')
META = du.data_path('_staging', 'core_imagery_meta.json')
LANDSAT = du.data_path('08_夜间灯光与热红外', 'metadata', 'landsat_stac_item.json')
SNAPSHOT = CONFIG_DIR / 'es_search_snapshot.json'

STAC_ENDPOINT = 'https://earth-search.aws.element84.com/v1/search'
STAC_REQUEST = {
    'collections': ['sentinel-2-l2a'],
    'bbox': [103.88, 30.61, 104.05, 30.725],
    'datetime': '2023-09-01T00:00:00Z/2023-09-05T00:00:00Z',
    'limit': 3,
}
EXPECTED_IDS = ['S2A_48RUU_20230903_1_L2A', 'S2A_48RVU_20230903_1_L2A', 'S2A_48RUV_20230903_0_L2A']


def gdal_info(path_or_ds) -> dict:
    info = gdal.Info(path_or_ds, format='json')
    if isinstance(info, str):
        info = json.loads(info)
    return info


def image_meta(info: dict) -> dict:
    """合并默认元数据与 IMAGE_STRUCTURE（LAYOUT/COMPRESSION/PREDICTOR 等）。"""
    md = info.get('metadata', {})
    merged = dict(md.get('', {}))
    merged.update(md.get('IMAGE_STRUCTURE', {}))
    return merged


def raster_stats(ds, band=1):
    b = ds.GetRasterBand(band)
    arr = b.ReadAsArray()
    nd = b.GetNoDataValue()
    valid = arr != nd if nd is not None else np.ones_like(arr, dtype=bool)
    vals = arr[valid].astype('float64')
    return {
        'shape': [int(arr.shape[0]), int(arr.shape[1])],
        'min': int(arr.min()), 'max': int(arr.max()),
        'valid_min': int(vals.min()), 'valid_max': int(vals.max()),
        'valid_mean': round(float(vals.mean()), 3),
        'valid_pixels': int(valid.sum()), 'nodata': nd,
    }


def stac_search() -> tuple[dict, str, str]:
    """在线检索优先，失败时回退本地快照。返回 (响应 dict, 来源, 备注)。"""
    body = json.dumps(STAC_REQUEST).encode('utf-8')
    req = urllib.request.Request(
        STAC_ENDPOINT, data=body,
        headers={'Content-Type': 'application/json', 'User-Agent': 'gis-course-example/1.0'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode('utf-8')
            data = json.loads(raw)
            if not data.get('features'):
                raise ValueError('响应无 features')
            (OUT / 'es_search.json').write_text(raw, encoding='utf-8')
            return data, 'live', f'HTTP {resp.status}，实时检索成功'
    except Exception as exc:
        note = f'实时检索失败（{type(exc).__name__}: {str(exc)[:120]}），使用本地快照 config/es_search_snapshot.json'
        data = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
        (OUT / 'es_search.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        return data, 'fallback_snapshot', note


class _RangeHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    file_path: Path = OUT / 'b08_cog.tif'
    stats = {'requests': 0, 'range_requests': 0, 'bytes_sent': 0, 'status_206': 0}

    def log_message(self, *args):  # 静默
        return

    def _parse_range(self):
        rng = self.headers.get('Range')
        if not rng or not rng.startswith('bytes='):
            return None
        spec = rng[6:].split(',')[0].strip()
        s, e = spec.split('-')
        size = self.file_path.stat().st_size
        start = int(s) if s else 0
        end = int(e) if e else size - 1
        end = min(end, size - 1)
        return start, end, size

    def _serve(self, head: bool):
        self.stats['requests'] += 1
        r = self._parse_range()
        if r:
            start, end, size = r
            self.stats['range_requests'] += 1
            self.stats['status_206'] += 1
            length = end - start + 1
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.send_header('Content-Length', str(length))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Type', 'image/tiff')
            self.send_header('Connection', 'close')
            self.end_headers()
            if not head:
                with self.file_path.open('rb') as f:
                    f.seek(start)
                    data = f.read(length)
                self.wfile.write(data)
                self.stats['bytes_sent'] += len(data)
        else:
            size = self.file_path.stat().st_size
            self.send_response(200)
            self.send_header('Content-Length', str(size))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Type', 'image/tiff')
            self.send_header('Connection', 'close')
            self.end_headers()
            if not head:
                data = self.file_path.read_bytes()
                self.wfile.write(data)
                self.stats['bytes_sent'] += len(data)

    def do_HEAD(self):
        self._serve(head=True)

    def do_GET(self):
        self._serve(head=False)


class _ThreadingServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    t0 = time.time()
    np.random.seed(2026)
    print('== 1-15 COG + STAC ==')

    # ---------- 步骤 1：验证课程堆栈已是 COG ----------
    stack_info = gdal_info(str(STACK))
    meta = image_meta(stack_info)
    stack_bands = stack_info['bands']
    stack_epsg = CRS.from_wkt(gdal.Open(str(STACK)).GetProjection()).to_epsg()
    stack_check = {
        'driver': stack_info['driverShortName'],
        'size': stack_info['size'],
        'layout': meta.get('LAYOUT'),
        'compression': meta.get('COMPRESSION'),
        'block': stack_bands[0].get('block'),
        'overviews': [o['size'] for o in stack_bands[0].get('overviews', [])],
        'bands': len(stack_bands),
        'band_names': meta.get('BAND_NAMES'),
        'epsg': stack_epsg,
        'bytes': STACK.stat().st_size,
        'origin': stack_info['geoTransform'][:3],
        'pixel_size': stack_info['geoTransform'][1:2] + [stack_info['geoTransform'][5]],
    }
    du.check(stack_check['driver'] == 'GTiff' and stack_check['size'] == [1640, 1290], f"堆栈尺寸/驱动 = {stack_check['driver']} {stack_check['size']}")
    du.check(stack_check['layout'] == 'COG' and stack_check['compression'] == 'DEFLATE', f"LAYOUT={stack_check['layout']} COMPRESSION={stack_check['compression']}")
    du.check(stack_check['block'] == [512, 512], f"Block={stack_check['block']}")
    du.check(stack_check['overviews'] == [[820, 645], [410, 322]], f"Overviews={stack_check['overviews']}")
    du.check(stack_check['bands'] == 6, f"波段数={stack_check['bands']}")
    print('步骤1 堆栈:', stack_check)

    # ---------- 步骤 2：从单波段生成 COG ----------
    b08_cog = OUT / 'b08_cog.tif'
    if b08_cog.exists():
        b08_cog.unlink()
    src_info = gdal_info(str(B08))
    src_stats = raster_stats(gdal.Open(str(B08)))
    ds_cog = gdal.Translate(
        str(b08_cog), str(B08), format='COG',
        creationOptions=['COMPRESS=DEFLATE', 'PREDICTOR=2', 'OVERVIEWS=AUTO'],
    )
    ds_cog = None
    cog_info = gdal_info(str(b08_cog))
    cog_meta = image_meta(cog_info)
    cog_stats = raster_stats(gdal.Open(str(b08_cog)))
    # 像元值逐像元一致性
    src_arr = gdal.Open(str(B08)).ReadAsArray()
    cog_arr = gdal.Open(str(b08_cog)).ReadAsArray()
    arrays_equal = bool(np.array_equal(src_arr, cog_arr))
    cog_check = {
        'file': 'outputs/b08_cog.tif',
        'bytes': b08_cog.stat().st_size,
        'source_bytes': B08.stat().st_size,
        'driver': cog_info['driverShortName'],
        'size': cog_info['size'],
        'layout': cog_meta.get('LAYOUT'),
        'compression': cog_meta.get('COMPRESSION'),
        'predictor': cog_meta.get('PREDICTOR'),
        'block': cog_info['bands'][0].get('block'),
        'overviews': [o['size'] for o in cog_info['bands'][0].get('overviews', [])],
        'stats': cog_stats,
        'source_stats': src_stats,
        'arrays_equal_to_source': arrays_equal,
    }
    du.check(cog_check['layout'] == 'COG' and cog_check['compression'] == 'DEFLATE', f"新 COG LAYOUT={cog_check['layout']} COMPRESSION={cog_check['compression']}")
    du.check(cog_check['overviews'] == [[820, 645], [410, 322]] and cog_check['block'] == [512, 512], f"新 COG 概览/块 = {cog_check['overviews']} / {cog_check['block']}")
    # 源文件本身已是 COG；按同参数重写后布局/概览/像元值一致，文件大小仅差几百字节（元数据/概览细节），不硬凑字节数
    du.check(abs(cog_check['bytes'] - cog_check['source_bytes']) <= 1024, f"COG 大小 {cog_check['bytes']} B，与源 {cog_check['source_bytes']} B 相差 ≤1 KB")
    du.check(arrays_equal and cog_stats['valid_min'] == 47 and cog_stats['valid_max'] == 16776 and abs(cog_stats['valid_mean'] - 2551.894) < 0.01,
             f"COG 与源像元一致；min/max/mean = {cog_stats['valid_min']}/{cog_stats['valid_max']}/{cog_stats['valid_mean']}")
    print('步骤2 COG:', {k: cog_check[k] for k in ['bytes', 'layout', 'compression', 'predictor', 'block', 'overviews', 'arrays_equal_to_source']}, '| stats:', cog_stats)

    # ---------- 步骤 3：只读窗口 ----------
    ds = gdal.Open(str(STACK))
    win = gdal.Translate('', ds, srcWin=[700, 500, 200, 200], format='MEM', bandList=[4])
    a = win.ReadAsArray()
    b = ds.GetRasterBand(4).ReadAsArray()
    window_stats = {
        'srcWin': [700, 500, 200, 200], 'band': 'B08 (band 4)',
        'shape': [int(a.shape[0]), int(a.shape[1])],
        'min': int(a.min()), 'max': int(a.max()),
        'mean_nonzero': round(float(a[a != 0].mean()), 1),
        'full_min': int(b.min()), 'full_max': int(b.max()),
        'full_valid_mean': round(float(b[b != 0].mean()), 1),
        'full_valid_mean_reflectance': round(float(b[b != 0].mean()) * 0.0001, 4),
    }
    du.check(window_stats['shape'] == [200, 200] and window_stats['min'] == 390 and window_stats['max'] == 6047 and window_stats['mean_nonzero'] == 2186.1,
             f"窗口 200x200 min/max/mean = {window_stats['min']}/{window_stats['max']}/{window_stats['mean_nonzero']}")
    du.check(window_stats['full_min'] == 47 and window_stats['full_max'] == 16776 and window_stats['full_valid_mean'] == 2551.9,
             f"整景 min/max/valid_mean = {window_stats['full_min']}/{window_stats['full_max']}/{window_stats['full_valid_mean']}")
    print('步骤3 窗口:', window_stats)

    # 本地 HTTP Range 等价验证：自建 Range 服务 + GDAL /vsicurl/
    range_demo = {'success': False}
    server = None
    try:
        _RangeHandler.file_path = b08_cog
        _RangeHandler.stats = {'requests': 0, 'range_requests': 0, 'bytes_sent': 0, 'status_206': 0}
        server = _ThreadingServer(('127.0.0.1', 0), _RangeHandler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        req = urllib.request.Request(f'http://127.0.0.1:{port}/b08_cog.tif', headers={'Range': 'bytes=0-1023'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            head = resp.read()
            hdr = {'status': resp.status, 'bytes': len(head), 'content_range': resp.headers.get('Content-Range')}
        gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')
        url = f'/vsicurl/http://127.0.0.1:{port}/b08_cog.tif'
        remote_ds = gdal.Open(url)
        remote_win = gdal.Translate('', remote_ds, srcWin=[700, 500, 200, 200], format='MEM', bandList=[1]).ReadAsArray()
        range_demo = {
            'success': True,
            'note': '本机自建 HTTP Range 服务 + GDAL /vsicurl/，等价演示“只取需要的字节范围”；不是云端部署，也不依赖外网',
            'range_probe': hdr,
            'vsicurl_size': [remote_ds.RasterXSize, remote_ds.RasterYSize],
            'vsicurl_window_shape': [int(remote_win.shape[0]), int(remote_win.shape[1])],
            'vsicurl_window_min': int(remote_win.min()), 'vsicurl_window_max': int(remote_win.max()),
            'vsicurl_window_mean': round(float(remote_win.mean()), 1),
            'server_stats': dict(_RangeHandler.stats),
        }
        du.check(hdr['status'] == 206 and hdr['bytes'] == 1024 and hdr['content_range'].startswith('bytes 0-1023/'),
                 f"本地 HTTP Range 探测 206：{hdr}")
        du.check(int(remote_win.min()) == 390 and int(remote_win.max()) == 6047 and round(float(remote_win.mean()), 1) == 2186.1,
                 f"/vsicurl/ 窗口读取与本地一致：{range_demo['vsicurl_window_min']}/{range_demo['vsicurl_window_max']}/{range_demo['vsicurl_window_mean']}")
        remote_ds = None
        print('步骤3 本地 Range 等价验证:', {k: range_demo[k] for k in ['range_probe', 'vsicurl_size', 'vsicurl_window_min', 'vsicurl_window_max', 'vsicurl_window_mean', 'server_stats']})
    except Exception as exc:
        range_demo = {'success': False, 'error': f'{type(exc).__name__}: {str(exc)[:300]}', 'note': '本地 Range 等价演示失败；不影响 COG 生成与窗口读取主流程'}
        print('步骤3 本地 Range 等价验证失败（不阻塞主流程）:', range_demo['error'])
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()

    # ---------- 步骤 4：STAC 检索（在线优先 + 快照兜底） ----------
    es, es_source, es_note = stac_search()
    feats = es.get('features', [])
    ids = [f['id'] for f in feats]
    stac_summary = {
        'endpoint': STAC_ENDPOINT,
        'method': 'POST',
        'request': STAC_REQUEST,
        'source': es_source,
        'note': es_note,
        'numberMatched': es.get('numberMatched'),
        'numberReturned': es.get('numberReturned', len(feats)),
        'features': [
            {
                'id': f['id'],
                'datetime': f['properties'].get('datetime'),
                'eo:cloud_cover': f['properties'].get('eo:cloud_cover'),
                'platform': f['properties'].get('platform'),
                'grid:code': f['properties'].get('grid:code'),
                'bbox': f.get('bbox'),
                'assets_count': len(f.get('assets', {})),
                'asset_names_sample': list(f.get('assets', {}).keys())[:10],
            }
            for f in feats
        ],
        'raw_response': 'outputs/es_search.json',
        'fallback_snapshot': 'config/es_search_snapshot.json',
    }
    du.check(len(feats) == 3 and ids == EXPECTED_IDS, f"STAC 检索 3 景且顺序/ID 正确: {ids}")
    du.check(abs(feats[0]['properties']['eo:cloud_cover'] - 0.87074) < 1e-4, f"首条云量 = {feats[0]['properties']['eo:cloud_cover']}")
    du.write_json(OUT / 'stac_search_summary.json', stac_summary)
    print('步骤4 STAC 检索:', es_source, '|', es_note, '| ids:', ids, '| cloud:', [f['properties'].get('eo:cloud_cover') for f in feats])

    # ---------- 步骤 5：最小 STAC Item ----------
    gt = ds.GetGeoTransform()
    w, h = ds.RasterXSize, ds.RasterYSize
    corners_utm = [(gt[0], gt[3]), (gt[0] + w * gt[1], gt[3]), (gt[0] + w * gt[1], gt[3] + h * gt[5]), (gt[0], gt[3] + h * gt[5])]
    tr = Transformer.from_crs('EPSG:32648', 'EPSG:4326', always_xy=True)
    lons, lats = tr.transform([c[0] for c in corners_utm], [c[1] for c in corners_utm])
    ring = [[round(float(lo), 6), round(float(la), 6)] for lo, la in zip(lons, lats)]
    ring.append(ring[0])
    bbox = [min(r[0] for r in ring), min(r[1] for r in ring), max(r[0] for r in ring), max(r[1] for r in ring)]
    bbox = [round(v, 6) for v in bbox]
    stack_rel = os.path.relpath(STACK, OUT).replace('\\', '/')
    item = {
        'type': 'Feature',
        'stac_version': '1.0.0',
        'stac_extensions': ['https://stac-extensions.github.io/projection/v1.1.0/schema.json'],
        'id': 's2_l2a_20230903_chengdu_stack',
        'collection': 'sentinel-2-l2a',
        'geometry': {'type': 'Polygon', 'coordinates': [ring]},
        'bbox': bbox,
        'properties': {
            'datetime': meta.get('SOURCE_DATE', '2023-09-03T03:49:52.616Z'),
            'platform': 'sentinel-2a',
            'constellation': 'sentinel-2',
            'instruments': ['msi'],
            'eo:cloud_cover': 0.87074,
            'gsd': 10,
            'proj:epsg': 32648,
            'proj:shape': [h, w],
            'proj:transform': [gt[1], gt[2], gt[0], gt[4], gt[5], gt[3]],
            'license': 'Copernicus Sentinel Data Licence',
            'title': 'Sentinel-2 L2A 6-band stack over Chengdu AOI (2023-09-03)',
        },
        'links': [],
        'assets': {
            'b08_cog': {
                'href': 'b08_cog.tif',
                'type': 'image/tiff; application=geotiff; profile=cloud-optimized',
                'roles': ['data'],
                'title': 'B08 NIR COG generated in step 2 (EPSG:32648, 10 m)',
                'raster:bands': [{'scale': 0.0001, 'nodata': 0, 'data_type': 'uint16', 'spatial_resolution': 10}],
            },
            'stack': {
                'href': stack_rel,
                'type': 'image/tiff; application=geotiff; profile=cloud-optimized',
                'roles': ['data'],
                'title': 'Sentinel-2 L2A 6-band stack (B02,B03,B04,B08,B11,B12)',
            },
        },
    }
    item_path = OUT / 's2_20230903_item.json'
    du.write_json(item_path, item)
    # 校验：字段、bbox 顺序、href 真实存在
    item_back = du.read_json(item_path)
    href_checks = {name: (OUT / a['href']).resolve().is_file() for name, a in item_back['assets'].items()}
    item_checks = {
        'type_ok': item_back['type'] == 'Feature',
        'stac_version_ok': item_back['stac_version'] == '1.0.0',
        'id': item_back['id'],
        'bbox_west_south_east_north': item_back['bbox'],
        'bbox_covers_chengdu_aoi': item_back['bbox'][0] <= 103.88 and item_back['bbox'][1] <= 30.61
                                   and item_back['bbox'][2] >= 104.05 and item_back['bbox'][3] >= 30.725,
        'geometry_closed': ring[0] == ring[-1],
        'datetime': item_back['properties']['datetime'],
        'proj_epsg': item_back['properties']['proj:epsg'],
        'license': item_back['properties']['license'],
        'assets': {name: {'href': a['href'], 'exists': href_checks[name]} for name, a in item_back['assets'].items()},
        'hrefs_exist': all(href_checks.values()),
        'json_readback_ok': True,
    }
    du.check(item_checks['bbox_covers_chengdu_aoi'] and item_checks['geometry_closed'], f"Item bbox/geometry 合法: {bbox}")
    du.check(item_checks['hrefs_exist'], f"Item assets href 均存在: {item_checks['assets']}")
    du.check(item_checks['proj_epsg'] == 32648 and 'Sentinel' in item_checks['license'], 'Item 含 proj:epsg 与许可')
    print('步骤5 最小 STAC Item:', {k: item_checks[k] for k in ['id', 'bbox_west_south_east_north', 'bbox_covers_chengdu_aoi', 'datetime', 'proj_epsg', 'license', 'hrefs_exist']})

    # ---------- 步骤 6：外部工具预检与本地等价 ----------
    def has_cmd(name):
        return shutil.which(name) is not None

    def has_mod(name):
        return importlib.util.find_spec(name) is not None

    preflight = {
        'rio_cli': has_cmd('rio'),
        'uvicorn_cli': has_cmd('uvicorn'),
        'docker_cli': has_cmd('docker'),
        'python_modules': {m: has_mod(m) for m in ['rio_cogeo', 'titiler', 'pystac', 'pystac_client', 'rasterio', 'uvicorn']},
        'external_status': '环境前提，未在本机实跑：rio-cogeo / TiTiler / uvicorn / Docker 均不可用',
        'preview_artifacts': ['ops/rio_cogeo_and_titiler.ps1', 'config/titiler_compose.yml'],
        'local_equivalent': 'COG 由 GDAL COG driver 生成并用 gdal.Info 校验；按范围取数由本地 HTTP Range 服务 + GDAL /vsicurl/ 实测（见 cog_stats.json.range_demo）',
    }
    du.write_json(OUT / 'external_preflight.json', preflight)
    du.check(preflight['python_modules']['rio_cogeo'] is False and preflight['python_modules']['titiler'] is False,
             'rio_cogeo / titiler 未安装（如实记录）')
    print('步骤6 外部预检:', {k: preflight[k] for k in ['rio_cli', 'uvicorn_cli', 'docker_cli', 'python_modules']})

    # ---------- 步骤 7：核对 Landsat STAC Item ----------
    ls = du.read_json(LANDSAT)
    ls_assets = sorted(ls.get('assets', {}).keys())
    ls_check = {
        'file': '数据/08_夜间灯光与热红外/metadata/landsat_stac_item.json',
        'id': ls.get('id'),
        'collection': ls.get('collection'),
        'datetime': ls.get('properties', {}).get('datetime'),
        'bbox': ls.get('bbox'),
        'stac_version': ls.get('stac_version'),
        'stac_extensions_count': len(ls.get('stac_extensions', [])),
        'links_count': len(ls.get('links', [])),
        'links_rels': [l.get('rel') for l in ls.get('links', [])],
        'assets_count': len(ls_assets),
        'assets': ls_assets,
        'properties_keys': sorted(ls.get('properties', {}).keys()),
        'required_assets_present': all(a in ls_assets for a in ['qa', 'ang', 'red', 'blue', 'green', 'drad', 'emis', 'emsd', 'trad', 'urad', 'atran', 'cdist', 'nir08', 'lwir11', 'swir16', 'swir22']),
        'is_whole_scene_bbox': (ls['bbox'][0] < 102 and ls['bbox'][2] > 104.1),
    }
    du.check(ls_check['id'] == 'LC09_L2SP_130039_20230415_02_T1' and ls_check['collection'] == 'landsat-c2-l2', f"Landsat id/collection = {ls_check['id']} / {ls_check['collection']}")
    du.check(ls_check['datetime'] == '2023-04-15T03:39:24.760483Z', f"Landsat datetime = {ls_check['datetime']}")
    du.check(ls_check['bbox'] == [101.75010573, 29.21308475, 104.21079764, 31.38195525], f"Landsat bbox = {ls_check['bbox']}")
    du.check(ls_check['required_assets_present'], f"Landsat 关键资产齐全（共 {ls_check['assets_count']} 个）")
    comparison = {
        'ours': {
            'stac_version': item_back['stac_version'], 'stac_extensions': item_back['stac_extensions'],
            'links': item_back['links'], 'assets': sorted(item_back['assets'].keys()),
            'proj_fields': [k for k in item_back['properties'] if k.startswith('proj:')],
            'properties_keys': sorted(item_back['properties'].keys()),
            'is_whole_scene': False,
        },
        'landsat': {
            'stac_version': ls_check['stac_version'], 'stac_extensions_count': ls_check['stac_extensions_count'],
            'links_count': ls_check['links_count'], 'assets_count': ls_check['assets_count'],
            'proj_fields': [k for k in ls_check['properties_keys'] if k.startswith('proj:')],
            'properties_keys': ls_check['properties_keys'],
            'is_whole_scene': ls_check['is_whole_scene_bbox'],
        },
        'differences': [
            'Landsat Item 是整景范围（bbox 约 2.46°×2.17°），不是成都小 AOI；本示例 Item 由 1640×1290 堆栈实际边界反算，覆盖成都 AOI',
            'Landsat Item 含 7 个 STAC 扩展、5 个 links、25 个资产与完整 proj:shape/proj:transform；最小 Item 只保留 projection 扩展与 2 个本地资产',
            'Landsat 的 bbox 与 datetime 来自真实 STAC API；本示例 Item 的 href 指向本集 outputs/b08_cog.tif 与课程数据相对路径，均为本地可核验文件',
        ],
    }
    landsat_out = {'check': ls_check, 'comparison': comparison}
    du.write_json(OUT / 'landsat_item_check.json', landsat_out)
    print('步骤7 Landsat:', {k: ls_check[k] for k in ['id', 'collection', 'datetime', 'bbox', 'assets_count', 'links_count', 'stac_extensions_count']})

    # ---------- 图：B08 与窗口 / STAC 范围对照 ----------
    plt, font = du.setup_matplotlib()
    fig = plt.figure(figsize=(12.6, 5.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1.0], wspace=0.26)
    ax = fig.add_subplot(gs[0, 0])
    b08 = ds.GetRasterBand(4).ReadAsArray().astype('float32') * 0.0001
    b08[b08 == 0] = np.nan
    im = ax.imshow(b08, cmap='Greens', vmin=0.05, vmax=0.35, extent=[gt[0], gt[0] + w * gt[1], gt[3] + h * gt[5], gt[3]])
    wx = gt[0] + 700 * gt[1]; wy = gt[3] + 500 * gt[5]
    ax.add_patch(Rectangle((wx, wy), 200 * gt[1], 200 * gt[5], fill=False, edgecolor='#dc2626', linewidth=2.0))
    ax.annotate('窗口 [700,500,200,200]\nmin 390 / max 6047\n有效均值 2186.1 DN', xy=(wx + 1000, wy - 1000), xytext=(wx + 2200, wy - 2600),
                fontsize=8.5, color='#7f1d1d', arrowprops=dict(arrowstyle='->', color='#dc2626'),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#fca5a5', alpha=0.92))
    ax.set_title('Sentinel-2 B08 近红外（2023-09-03，反射率拉伸 0.05–0.35）\n红框为步骤 3 只读窗口', fontsize=11)
    ax.set_xlabel('UTM 48N 东坐标（m）'); ax.set_ylabel('UTM 48N 北坐标（m）')
    ax.ticklabel_format(style='plain', useOffset=False)
    cb = fig.colorbar(im, ax=ax, fraction=0.036, pad=0.02)
    cb.set_label('地表反射率（DN × 0.0001）', fontsize=8.5)

    axr = fig.add_subplot(gs[0, 1])
    # Landsat 整景
    lb = ls['bbox']
    axr.add_patch(Rectangle((lb[0], lb[1]), lb[2] - lb[0], lb[3] - lb[1], facecolor='#fde68a', edgecolor='#b45309',
                            linewidth=1.5, alpha=0.55, label='Landsat 整景 bbox（LC09，2023-04-15）'))
    # 课程 AOI
    sb = bbox
    axr.add_patch(Rectangle((sb[0], sb[1]), sb[2] - sb[0], sb[3] - sb[1], facecolor='#22c55e', edgecolor='#15803d',
                            linewidth=2.0, alpha=0.75, label='本示例 STAC Item bbox（Sentinel-2 堆栈）'))
    colors = ['#dc2626', '#2563eb', '#7c3aed']
    for i, f in enumerate(feats):
        fb = f['bbox']
        axr.add_patch(Rectangle((fb[0], fb[1]), fb[2] - fb[0], fb[3] - fb[1], facecolor='none',
                                edgecolor=colors[i % 3], linestyle='--', linewidth=1.4,
                                label=f"STAC 命中 {i+1}: {f['id'].split('_')[1]} 云量 {f['properties']['eo:cloud_cover']:.2f}%"))
    axr.scatter([104.066], [30.657], color='#111827', marker='*', s=130, zorder=6, label='成都')
    axr.set_xlim(101.45, 105.35); axr.set_ylim(28.95, 31.65)
    axr.set_title('STAC 检索 3 景 vs 课程 AOI vs Landsat 整景', fontsize=11)
    axr.set_xlabel('经度（°E）'); axr.set_ylabel('纬度（°N）')
    axr.grid(alpha=0.25, linestyle=':')
    axr.legend(loc='upper left', fontsize=7.2, framealpha=0.92)
    du.add_figure_note(fig, '数据：Copernicus Sentinel-2 L2A（S2A_48RUU_20230903_1_L2A，需署名）· USGS/NASA Landsat C2 L2（公有领域）· STAC 检索 Earth Search（Element84）· 本示例制图', y=-0.02)
    du.save_fig(fig, OUT / 'cog_stac_overview.png', dpi=100)

    # ---------- 结果文本与 summary ----------
    results_md = [
        '# 1-15 COG + STAC 实测结果',
        '',
        '## 步骤 1 课程堆栈 COG 检查',
        '',
        f"- 驱动 {stack_check['driver']}；尺寸 {stack_check['size'][0]}×{stack_check['size'][1]}；LAYOUT={stack_check['layout']}；COMPRESSION={stack_check['compression']}；Block={stack_check['block']}；Overviews={stack_check['overviews']}；EPSG:{stack_check['epsg']}；{stack_check['bytes']:,} B",
        f"- 波段：{stack_check['band_names']}",
        '',
        '## 步骤 2 由 B08 生成 COG',
        '',
        f"- outputs/b08_cog.tif：{cog_check['bytes']:,} B（源 {cog_check['source_bytes']:,} B）；LAYOUT={cog_check['layout']}；COMPRESSION={cog_check['compression']}；PREDICTOR={cog_check['predictor']}；Block={cog_check['block']}；Overviews={cog_check['overviews']}",
        f"- 与源逐像元一致：{arrays_equal}；min/max/valid_mean = {cog_stats['valid_min']}/{cog_stats['valid_max']}/{cog_stats['valid_mean']}（DN）",
        '',
        '## 步骤 3 只读窗口与本地 Range 等价验证',
        '',
        f"- 窗口 [700,500,200,200]（B08）：形状 {window_stats['shape']}；min {window_stats['min']}；max {window_stats['max']}；非零均值 {window_stats['mean_nonzero']} DN",
        f"- 整景 B08：min {window_stats['full_min']}；max {window_stats['full_max']}；有效均值 {window_stats['full_valid_mean']} DN ≈ {window_stats['full_valid_mean_reflectance']} 反射率",
        f"- 本地 HTTP Range 等价验证：{range_demo}",
        '',
        '## 步骤 4 STAC 检索',
        '',
        f"- 端点：{STAC_ENDPOINT}（POST）；来源：{es_source}；{es_note}",
        '- 请求：' + json.dumps(STAC_REQUEST, ensure_ascii=False),
        '',
        '| id | datetime | eo:cloud_cover | 资产数 | bbox |',
        '|---|---|---:|---:|---|',
        *[f"| {f['id']} | {f['properties']['datetime']} | {f['properties']['eo:cloud_cover']} | {len(f['assets'])} | {f['bbox']} |" for f in feats],
        '',
        '## 步骤 5 最小 STAC Item',
        '',
        f"- id={item_checks['id']}；bbox={item_checks['bbox_west_south_east_north']}（west,south,east,north）；覆盖成都 AOI：{item_checks['bbox_covers_chengdu_aoi']}；datetime={item_checks['datetime']}；proj:epsg={item_checks['proj_epsg']}；许可={item_checks['license']}",
        f"- assets：b08_cog → b08_cog.tif（存在）；stack → {stack_rel}（存在）；hrefs_exist={item_checks['hrefs_exist']}",
        '',
        '## 步骤 6 外部工具预检（环境前提，未在本机实跑）',
        '',
        f"- rio CLI：{preflight['rio_cli']}；uvicorn CLI：{preflight['uvicorn_cli']}；docker CLI：{preflight['docker_cli']}；Python 模块：{preflight['python_modules']}",
        '- 预演配置：ops/rio_cogeo_and_titiler.ps1、config/titiler_compose.yml；本地等价：GDAL COG driver + 本地 HTTP Range 服务 + /vsicurl/',
        '',
        '## 步骤 7 Landsat STAC Item 核对',
        '',
        f"- id={ls_check['id']}；collection={ls_check['collection']}；datetime={ls_check['datetime']}；bbox={ls_check['bbox']}",
        f"- stac_version={ls_check['stac_version']}；stac_extensions={ls_check['stac_extensions_count']}；links={ls_check['links_count']}；assets={ls_check['assets_count']}（含 qa/ang/red/blue/green/drad/emis/emsd/trad/urad/atran/cdist/nir08/lwir11/swir16/swir22）",
        f"- 整景 bbox 判断：{ls_check['is_whole_scene_bbox']}（不是成都小 AOI）",
        '- 与最小 Item 的差异见 outputs/landsat_item_check.json.comparison.differences',
        '',
    ]
    du.write_text(OUT / 'results.md', '\n'.join(results_md))

    cog_stats_out = {
        'stack_check': stack_check,
        'cog_check': cog_check,
        'window_stats': window_stats,
        'range_demo': range_demo,
    }
    du.write_json(OUT / 'cog_stats.json', cog_stats_out)

    summary = {
        'episode': '1-15',
        'title': 'COG + STAC：遥感影像的云原生打开方式',
        'stack': stack_check,
        'cog_generated': {k: cog_check[k] for k in ['file', 'bytes', 'source_bytes', 'layout', 'compression', 'predictor', 'block', 'overviews', 'stats', 'arrays_equal_to_source']},
        'window': window_stats,
        'range_demo': range_demo,
        'stac_search': stac_summary,
        'stac_item': {**item_checks, 'file': 'outputs/s2_20230903_item.json'},
        'external_preflight': preflight,
        'landsat_check': {k: ls_check[k] for k in ['id', 'collection', 'datetime', 'bbox', 'stac_version', 'stac_extensions_count', 'links_count', 'assets_count', 'required_assets_present', 'is_whole_scene_bbox']},
        'landsat_comparison_differences': comparison['differences'],
        'outputs': ['outputs/summary.json', 'outputs/results.md', 'outputs/cog_stac_overview.png', 'outputs/b08_cog.tif',
                    'outputs/es_search.json', 'outputs/stac_search_summary.json', 'outputs/s2_20230903_item.json',
                    'outputs/landsat_item_check.json', 'outputs/external_preflight.json', 'outputs/cog_stats.json'],
        'checks_passed': True,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    if TMP.exists():
        shutil.rmtree(TMP, ignore_errors=True)
    print(f'完成 1-15：{summary["elapsed_sec"]} s，产物写入 {du.rel_to_root(OUT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
