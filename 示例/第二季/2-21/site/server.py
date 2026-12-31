# -*- coding: utf-8 -*-
"""2-21 本地联调服务（Python 标准库）：静态站点 + /earthquakes 与 /parks/near 接口。

说明：教学用轻量等价实现，不需要 uvicorn；接口口径与 2-19 一致（1° 网格 + bbox，等距近似质心距离）。
用法：python 示例/第二季/2-21/site/server.py --port 8080
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import mimetypes

mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('text/javascript', '.js')
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SITE_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '第二季' / '2-19'))
from app import main as api  # noqa: E402  复用 2-19 的真实内存数据与口径

DATA = api.load_data()
M_ALON = 111320.0
M_ALAT = 110540.0


def parse_float(qs, key, default=None):
    v = qs.get(key, [None])[0]
    if v is None or v == '':
        return default
    return float(v)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_DIR), **kwargs)

    def log_message(self, fmt, *args):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/earthquakes':
            return self.earthquakes(parse_qs(u.query))
        if u.path == '/parks/near':
            return self.parks_near(parse_qs(u.query))
        if u.path == '/healthz':
            return self._json(200, {'status': 'ok', 'parks': len(DATA['parks']), 'pois': 6942})
        return super().do_GET()

    def earthquakes(self, qs):
        try:
            west = parse_float(qs, 'west', 102.5); south = parse_float(qs, 'south', 29.5)
            east = parse_float(qs, 'east', 105.0); north = parse_float(qs, 'north', 31.5)
            min_mag = parse_float(qs, 'min_mag', 0.0); limit = int(parse_float(qs, 'limit', 50))
        except Exception:
            return self._json(422, {'detail': 'invalid query parameter'})
        if west > east or south > north or limit < 1 or limit > 200 or min_mag < 0:
            return self._json(422, {'detail': 'invalid bbox' if west > east or south > north else 'invalid limit/min_mag'})
        hits = []
        for gx in range(math.floor(west), math.floor(east) + 1):
            for gy in range(math.floor(south), math.floor(north) + 1):
                for q in DATA['qcells'].get((gx, gy), []):
                    if west <= q['lon'] <= east and south <= q['lat'] <= north and q['mag'] >= min_mag:
                        hits.append(q)
        hits.sort(key=lambda x: -x['mag'])
        return self._json(200, {'bbox': {'west': west, 'south': south, 'east': east, 'north': north},
                                'limit': limit, 'total': len(hits), 'items': hits[:limit]})

    def parks_near(self, qs):
        try:
            lon = parse_float(qs, 'lon'); lat = parse_float(qs, 'lat')
            radius = parse_float(qs, 'radius_m', 1000.0); limit = int(parse_float(qs, 'limit', 5))
        except Exception:
            return self._json(422, {'detail': 'invalid query parameter'})
        if lon is None or lat is None or radius <= 0 or radius > 10000 or limit < 1 or limit > 20:
            return self._json(422, {'detail': 'invalid parameter'})
        hits = []
        for p in DATA['parks']:
            dx = (p['centroid_lon'] - lon) * M_ALON * math.cos(math.radians(lat))
            dy = (p['centroid_lat'] - lat) * M_ALAT
            dist = math.hypot(dx, dy)
            if dist <= radius:
                hits.append({'osm_id': p['osm_id'], 'name': p['name'], 'area_m2': p['area_m2'],
                             'lon': p['lon'], 'lat': p['lat'], 'dist_m': round(dist, 1)})
        hits.sort(key=lambda x: x['dist_m'])
        return self._json(200, {'count': len(hits), 'radius_m': radius, 'items': hits[:limit]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8080)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'2-21 server: http://127.0.0.1:{args.port}/index.html', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()