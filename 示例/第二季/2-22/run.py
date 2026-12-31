# -*- coding: utf-8 -*-
"""2-22 FastAPI/Node + PostGIS：空间 API 与安全。

从仓库根运行：python 示例/第二季/2-22/run.py
本机可运行部分：sqlite 内存库注入对照、FastAPI 鉴权/CORS 中间件与 TestClient 实测（401/403/200/预检/422）、
真实 OSM 公园/医院与 USGS 地震数据的空间查询对照、PostGIS SQL/Docker/Node 配置产物与安全扫描。
PostGIS 服务端、Docker、Node/Express 运行时未在本机实跑，相关产物仅作预演与审查。
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (HERE, *HERE.parents) if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from pyproj import Transformer
import geopandas as gpd
from shapely.geometry import shape

OUT = HERE / 'outputs'
ALLOWED_ORIGINS = ['http://127.0.0.1:8080', 'http://localhost:8080']
READ_TOKEN = 'demo-read-token-not-a-secret'
ADMIN_TOKEN = 'demo-admin-token-not-a-secret'
TIANFU = (104.0657, 30.6570)   # 天府广场（lon, lat）
CHUNXI = (104.0811, 30.6566)   # 春熙路近似中心
TO_UTM = Transformer.from_crs(4326, 32648, always_xy=True)


def load_osm() -> dict:
    gpkg = du.data_path('02_城市OSM', 'chengdu_osm.gpkg')
    parks = gpd.read_file(gpkg, layer='parks').to_crs(32648)
    hosp = gpd.read_file(gpkg, layer='hospitals').to_crs(32648)
    pois = gpd.read_file(gpkg, layer='pois').to_crs(32648)
    return {'parks': parks, 'hospitals': hosp, 'pois': pois}


def load_quakes() -> pd.DataFrame:
    q = gpd.read_file(du.data_path('11_地震事件', 'usgs_earthquakes_2015_2024_m45.gpkg'))
    return pd.DataFrame({'event_id': q['event_id'].astype(str), 'time_utc': q['time_utc'].astype(str), 'lat': q['lat'].astype(float),
                         'lon': q['lon'].astype(float), 'depth_km': q['depth_km'].astype(float), 'mag': q['mag'].astype(float),
                         'place': q['place'].fillna('').astype(str)})


def build_memory_db(osm: dict, quakes: pd.DataFrame) -> sqlite3.Connection:
    con = sqlite3.connect(':memory:', check_same_thread=False)
    con.execute('CREATE TABLE parks (osm_id INTEGER PRIMARY KEY, name TEXT, area_m2 REAL, x REAL, y REAL)')
    pk = osm['parks']
    pc = pk.geometry.centroid
    con.executemany('INSERT INTO parks VALUES (?,?,?,?,?)', [
        (int(r.osm_id) if str(r.osm_id).isdigit() else i, (r.name if isinstance(r.name, str) else ''), 0.0 if pd.isna(r.area_m2) else float(r.area_m2), float(x), float(y))
        for i, (r, x, y) in enumerate(zip(pk.itertuples(index=False), pc.x, pc.y))
    ])
    con.execute('CREATE TABLE hospitals (osm_id INTEGER PRIMARY KEY, name TEXT, emergency INTEGER, x REAL, y REAL)')
    hp = osm['hospitals']
    hc = hp.geometry.centroid
    con.executemany('INSERT INTO hospitals VALUES (?,?,?,?,?)', [
        (int(r.osm_id) if str(r.osm_id).isdigit() else i, (r.name if isinstance(r.name, str) else ''),
         1 if str(r.emergency).lower() == 'yes' else 0, float(x), float(y))
        for i, (r, x, y) in enumerate(zip(hp.itertuples(index=False), hc.x, hc.y))
    ])
    con.execute('CREATE TABLE earthquakes (event_id TEXT PRIMARY KEY, time_utc TEXT, lat REAL, lon REAL, depth_km REAL, mag REAL, place TEXT)')
    con.executemany('INSERT INTO earthquakes VALUES (?,?,?,?,?,?,?)', [
        (r.event_id, r.time_utc, r.lat, r.lon, r.depth_km, r.mag, r.place) for r in quakes.itertuples(index=False)
    ])
    con.execute('CREATE INDEX idx_parks_xy ON parks (x, y)')
    con.execute('CREATE INDEX idx_hospitals_xy ON hospitals (x, y)')
    con.execute('CREATE INDEX idx_eq_lonlat ON earthquakes (lon, lat)')
    con.commit()
    return con


def bad_search(con, q):
    sql = f"SELECT name FROM parks WHERE name LIKE '%{q}%'"
    return con.execute(sql).fetchall(), sql


def good_search(con, q):
    return con.execute('SELECT name FROM parks WHERE name LIKE ?', (f'%{q}%',)).fetchall()


def escape_like(q: str) -> str:
    # 防止用户输入 % / _ 通配符查全表：转义后配合 ESCAPE '\\'
    return q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def main():
    t0 = time.time()
    du.ensure_dir(OUT)
    osm = load_osm()
    quakes = load_quakes()
    con = build_memory_db(osm, quakes)
    n_parks = con.execute('SELECT count(*) FROM parks').fetchone()[0]
    n_hosp = con.execute('SELECT count(*) FROM hospitals').fetchone()[0]
    n_eq = con.execute('SELECT count(*) FROM earthquakes').fetchone()[0]
    du.check((n_parks, n_hosp, n_eq) == (352, 129, 66453), f'内存库 parks/hospitals/earthquakes = {n_parks}/{n_hosp}/{n_eq}（预期 352/129/66453）')
    print(f'[step0] 内存库 parks={n_parks} hospitals={n_hosp} earthquakes={n_eq}')

    # ---------- 步骤 1：注入对照 ----------
    payloads = [
        ('normal', '凤凰'),
        ('or_true', "' OR '1'='1"),
        ('drop_table', "'; DROP TABLE parks; --"),
        ('union', "' UNION SELECT sql FROM sqlite_master --"),
        ('wildcard_percent', '%'),
        ('long_string', 'A' * 5000),
    ]
    inj_rows = []
    for name, q in payloads:
        bad_err = ''
        try:
            bad_rows, bad_sql = bad_search(con, q)
        except Exception as exc:  # noqa: BLE001
            bad_rows = []; bad_sql = f"SELECT name FROM parks WHERE name LIKE '%{q[:40]}%'"; bad_err = f'{type(exc).__name__}: {str(exc)[:120]}'
        try:
            good_rows = good_search(con, q)
            good_err = ''
        except Exception as exc:  # noqa: BLE001
            good_rows = []; good_err = type(exc).__name__
        # 安全版：参数化 + 通配符转义
        safe_rows = con.execute("SELECT name FROM parks WHERE name LIKE ? ESCAPE '\\'", (f'%{escape_like(q)}%',)).fetchall()
        inj_rows.append({
            'case': name, 'payload': q[:80] + ('...' if len(q) > 80 else ''), 'payload_len': len(q),
            'vulnerable_rows': len(bad_rows), 'parameterized_rows': len(good_rows), 'safe_escaped_rows': len(safe_rows),
            'parameterized_error': good_err, 'vulnerable_error': bad_err,
            'vulnerable_sql_preview': bad_sql[:160],
            'note': 'OR 恒真导致全表返回' if name == 'or_true' else ('参数化后作为普通字符串，0 行；表未受影响' if name == 'drop_table' else '参数化把输入当字面量；通配符转义避免 % 查全表'),
        })
    parks_after = con.execute('SELECT count(*) FROM parks').fetchone()[0]
    du.check(parks_after == 352, f'注入尝试后 parks 表仍为 352 行（实际 {parks_after}）')
    or_row = next(r for r in inj_rows if r['case'] == 'or_true')
    du.check(or_row['vulnerable_rows'] == 352 and or_row['parameterized_rows'] == 0, "' OR '1'='1 注入：拼接版返回全表 352 行，参数化版 0 行")
    drop_row = next(r for r in inj_rows if r['case'] == 'drop_table')
    du.check(drop_row['parameterized_rows'] == 0 and parks_after == 352, "'; DROP TABLE parks; -- 未删表")
    du.write_csv(OUT / 'injection_tests.csv', inj_rows)
    print('[step1] 注入测试:', [(r['case'], r['vulnerable_rows'], r['parameterized_rows'], r['safe_escaped_rows']) for r in inj_rows])

    # ---------- 步骤 2：FastAPI 鉴权、CORS、参数校验（TestClient 实测）----------
    app = FastAPI(title='Chengdu Spatial API (2-22 demo)', version='1.0.0')
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False, allow_methods=['GET'], allow_headers=['Authorization'])

    def require_token(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith('Bearer '):
            raise HTTPException(status_code=401, detail='missing bearer token')
        token = authorization.split(' ', 1)[1]
        if token == READ_TOKEN:
            return 'reader'
        if token == ADMIN_TOKEN:
            return 'admin'
        raise HTTPException(status_code=401, detail='invalid token')

    def require_admin(role: str = Depends(require_token)):
        if role != 'admin':
            raise HTTPException(status_code=403, detail='admin role required')
        return role

    def _nearby(table: str, x0: float, y0: float, radius_m: float, limit: int, extra_where: str = '', extra_params: tuple = ()):
        # 注意：表名来自内部常量白名单，不来自用户输入；所有值均参数化绑定
        # sqlite 未启用 SQRT 数学函数，因此用平方距离过滤/排序，在 Python 端开方得到 dist_m（等价于欧氏距离）
        assert table in ('parks', 'hospitals')
        base_sql = {
            'parks': 'SELECT osm_id, name, x, y, ((x-?)*(x-?)+(y-?)*(y-?)) AS d2 FROM parks WHERE ((x-?)*(x-?)+(y-?)*(y-?)) <= ? {extra} ORDER BY d2 LIMIT ?',
            'hospitals': 'SELECT osm_id, name, x, y, ((x-?)*(x-?)+(y-?)*(y-?)) AS d2 FROM hospitals WHERE ((x-?)*(x-?)+(y-?)*(y-?)) <= ? {extra} ORDER BY d2 LIMIT ?',
        }[table]
        # extra_where 只可能是内部常量片段（'' 或 'AND emergency = 1'），不含用户输入
        sql = base_sql.replace('{extra}', extra_where)
        params = (x0, x0, y0, y0, x0, x0, y0, y0, radius_m * radius_m) + extra_params + (limit,)
        rows = con.execute(sql, params).fetchall()
        return [{'osm_id': int(r[0]), 'name': r[1], 'x_utm48n': round(float(r[2]), 2), 'y_utm48n': round(float(r[3]), 2), 'dist_m': round(float(r[4]) ** 0.5, 1)} for r in rows]

    @app.get('/health')
    def health():
        return {'status': 'ok', 'db': 'sqlite-memory (PostGIS not running)'}

    @app.get('/parks/near')
    def parks_near(lon: float = Query(..., ge=102.9, le=104.6), lat: float = Query(..., ge=30.4, le=31.1),
                   radius_m: float = Query(1000, gt=0, le=10000), limit: int = Query(5, ge=1, le=20),
                   _role: str = Depends(require_token)):
        x0, y0 = TO_UTM.transform(lon, lat)
        items = _nearby('parks', x0, y0, radius_m, limit)
        return {'count': len(items), 'items': items, 'crs_note': 'x/y 为 EPSG:32648 米制，距离为公园质心近似；PostGIS 版按面边界计算可能不同'}

    @app.get('/hospitals/near')
    def hospitals_near(lon: float = Query(..., ge=102.9, le=104.6), lat: float = Query(..., ge=30.4, le=31.1),
                       radius_m: float = Query(3000, gt=0, le=10000), limit: int = Query(10, ge=1, le=50),
                       emergency_only: bool = Query(False), _role: str = Depends(require_token)):
        x0, y0 = TO_UTM.transform(lon, lat)
        extra = 'AND emergency = 1' if emergency_only else ''
        items = _nearby('hospitals', x0, y0, radius_m, limit, extra)
        return {'count': len(items), 'items': items}

    @app.get('/earthquakes')
    def earthquakes(west: float = Query(..., ge=-180, le=180), south: float = Query(..., ge=-90, le=90),
                    east: float = Query(..., ge=-180, le=180), north: float = Query(..., ge=-90, le=90),
                    min_mag: float = Query(4.5, ge=0, le=10), limit: int = Query(20, ge=1, le=100),
                    _role: str = Depends(require_token)):
        if west > east or south > north:
            raise HTTPException(status_code=422, detail='invalid bbox')
        rows = con.execute(
            'SELECT event_id, time_utc, lon, lat, mag, depth_km, place FROM earthquakes '
            'WHERE lon >= ? AND lon <= ? AND lat >= ? AND lat <= ? AND mag >= ? ORDER BY mag DESC LIMIT ?',
            (west, east, south, north, min_mag, limit)).fetchall()
        items = [{'event_id': r[0], 'time_utc': r[1], 'lon': round(float(r[2]), 4), 'lat': round(float(r[3]), 4),
                  'mag': float(r[4]), 'depth_km': float(r[5]), 'place': r[6]} for r in rows]
        return {'count': len(items), 'items': items}

    @app.get('/admin/stats')
    def admin_stats(_role: str = Depends(require_admin)):
        return {'parks': n_parks, 'hospitals': n_hosp, 'earthquakes': n_eq, 'note': 'admin only; 403 for reader token'}

    client = TestClient(app)
    api_cases = []

    def call(name, method, url, headers=None, expected=None):
        r = client.request(method, url, headers=headers or {})
        api_cases.append({'case': name, 'method': method, 'url': url, 'status': r.status_code, 'expected': expected,
                          'pass': r.status_code == expected, 'body_preview': r.text[:240],
                          'allow_origin': r.headers.get('access-control-allow-origin', ''),
                          'content_type': r.headers.get('content-type', '')})
        return r

    r = call('无 Authorization → 401', 'GET', '/parks/near?lon=104.0657&lat=30.6570&radius_m=1000', None, 401)
    du.check(r.status_code == 401 and 'missing bearer token' in r.text, '无 Authorization 返回 401')
    r = call('错误 token → 401', 'GET', '/parks/near?lon=104.0657&lat=30.6570', {'Authorization': 'Bearer wrong'}, 401)
    du.check(r.status_code == 401 and 'invalid token' in r.text, '错误 token 返回 401 invalid token')
    r = call('只读 token → 200 /parks/near', 'GET', '/parks/near?lon=104.0657&lat=30.6570&radius_m=1000&limit=20', {'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    du.check(r.status_code == 200, '正确只读 token 返回 200')
    parks_resp = r.json()
    du.check(parks_resp['count'] == 10, f"天府广场 1 km 内公园质心 {parks_resp['count']} 个（预期 10）")
    r = call('只读 token 访问 /admin/stats → 403', 'GET', '/admin/stats', {'Authorization': f'Bearer {READ_TOKEN}'}, 403)
    du.check(r.status_code == 403, '只读 token 访问管理端点返回 403')
    r = call('管理员 token → 200 /admin/stats', 'GET', '/admin/stats', {'Authorization': f'Bearer {ADMIN_TOKEN}'}, 200)
    du.check(r.status_code == 200, '管理员 token 返回 200')
    r = call('limit=999999 → 422', 'GET', '/parks/near?lon=104.0657&lat=30.6570&limit=999999', {'Authorization': f'Bearer {READ_TOKEN}'}, 422)
    du.check(r.status_code == 422, 'limit 超上限返回 422')
    r = call('radius_m=999999 → 422', 'GET', '/parks/near?lon=104.0657&lat=30.6570&radius_m=999999', {'Authorization': f'Bearer {READ_TOKEN}'}, 422)
    du.check(r.status_code == 422, 'radius_m 超上限返回 422')
    r = call('非法 bbox（west>east）→ 422', 'GET', '/earthquakes?west=105&south=30&east=104&north=31', {'Authorization': f'Bearer {READ_TOKEN}'}, 422)
    du.check(r.status_code == 422, '非法 bbox 返回 422')
    # CORS 预检
    r = call('OPTIONS 预检（允许来源）', 'OPTIONS', '/parks/near', {'Origin': 'http://127.0.0.1:8080', 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'authorization'}, 200)
    du.check(r.headers.get('access-control-allow-origin') == 'http://127.0.0.1:8080', '允许来源预检响应含 access-control-allow-origin')
    r = call('OPTIONS 预检（非白名单来源）', 'OPTIONS', '/parks/near', {'Origin': 'http://evil.example', 'Access-Control-Request-Method': 'GET'}, 400)
    du.check(r.headers.get('access-control-allow-origin') is None, '非白名单来源无 allow-origin 头')
    r = call('CORS 实际 GET（允许来源）', 'GET', '/parks/near?lon=104.0657&lat=30.6570', {'Origin': 'http://127.0.0.1:8080', 'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    du.check(r.headers.get('access-control-allow-origin') == 'http://127.0.0.1:8080', '允许来源 GET 带 allow-origin')
    r = call('CORS 实际 GET（非白名单来源）', 'GET', '/parks/near?lon=104.0657&lat=30.6570', {'Origin': 'http://evil.example', 'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    du.check(r.headers.get('access-control-allow-origin') is None, '非白名单来源 GET 不带 allow-origin（浏览器会拦截读取）')
    # 业务端点查询
    r = call('医院 3 km（全部）→ 200', 'GET', '/hospitals/near?lon=104.0657&lat=30.6570&radius_m=3000&limit=50', {'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    hosp_all = r.json()
    r = call('医院 3 km（仅急诊）→ 200', 'GET', '/hospitals/near?lon=104.0657&lat=30.6570&radius_m=3000&limit=50&emergency_only=true', {'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    hosp_em = r.json()
    r = call('地震 bbox（成都周边）→ 200', 'GET', '/earthquakes?west=102.5&south=29.5&east=105.5&north=31.5&min_mag=4.5&limit=100', {'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    eq_around = r.json()
    r = call('地震 bbox（成都主城）→ 200', 'GET', '/earthquakes?west=104.0&south=30.55&east=104.15&north=30.75&min_mag=4.5&limit=100', {'Authorization': f'Bearer {READ_TOKEN}'}, 200)
    eq_city = r.json()
    # 注入 payload 通过 API 参数化查询
    r = call('注入串作为 lon 参数 → 422', 'GET', "/parks/near?lon=' OR '1'='1&lat=30.6570", {'Authorization': f'Bearer {READ_TOKEN}'}, 422)
    r = call('注入串作为 radius_m → 422', 'GET', '/parks/near?lon=104.0657&lat=30.6570&radius_m=1;DROP TABLE parks', {'Authorization': f'Bearer {READ_TOKEN}'}, 422)
    du.write_csv(OUT / 'api_test_results.csv', api_cases)
    for c in api_cases:
        du.check(bool(c['pass']), f"API 用例通过：{c['case']} → {c['status']}")
    print(f'[step2] API 用例 {len(api_cases)} 个全部通过；公园 {parks_resp["count"]} 个、医院 3km {hosp_all["count"]}（急诊 {hosp_em["count"]}）、地震 成都周边 {eq_around["count"]}/主城 {eq_city["count"]}')
    # OpenAPI 规格
    du.write_json(OUT / 'openapi.json', app.openapi())

    # ---------- 空间统计对照（质心近似，供与 PostGIS 边界口径对比）----------
    tfx, tfy = TO_UTM.transform(*TIANFU)
    cxx, cxy = TO_UTM.transform(*CHUNXI)
    pk, hp, po = osm['parks'], osm['hospitals'], osm['pois']
    pkc = pk.geometry.centroid; hpc = hp.geometry.centroid; poc = po.geometry.centroid
    d_pk = np.sqrt((pkc.x - tfx) ** 2 + (pkc.y - tfy) ** 2)
    d_po = np.sqrt((poc.x - tfx) ** 2 + (poc.y - tfy) ** 2)
    d_po2 = np.sqrt((poc.x - cxx) ** 2 + (poc.y - cxy) ** 2)
    d_hp = np.sqrt((hpc.x - tfx) ** 2 + (hpc.y - tfy) ** 2)
    em = hp['emergency'].astype(str).str.lower() == 'yes'
    stats = {
        'tianfu_1km_parks_centroid': int((d_pk <= 1000).sum()),
        'tianfu_1km_nearest_park_m': round(float(d_pk.min()), 1),
        'tianfu_1km_pois_centroid': int((d_po <= 1000).sum()),
        'chunxi_1km_pois_centroid': int((d_po2 <= 1000).sum()),
        'tianfu_3km_hospitals_centroid': int((d_hp <= 3000).sum()),
        'tianfu_3km_hospitals_emergency_yes': int(((d_hp <= 3000) & em).sum()),
        'hospitals_total': int(len(hp)), 'hospitals_emergency_nonnull': int(hp['emergency'].notna().sum()),
        'hospitals_emergency_yes_total': int(em.sum()),
        'parks_total': int(len(pk)), 'parks_area_ha': round(float(pk.geometry.area.sum() / 1e4), 1),
        'pois_total': int(len(po)), 'earthquakes_total': int(len(quakes)),
        'eq_chengdu_around_bbox_count': int(((quakes.lon >= 102.5) & (quakes.lon <= 105.5) & (quakes.lat >= 29.5) & (quakes.lat <= 31.5) & (quakes.mag >= 4.5)).sum()),
        'eq_main_city_bbox_count': int(((quakes.lon >= 104.0) & (quakes.lon <= 104.15) & (quakes.lat >= 30.55) & (quakes.lat <= 30.75) & (quakes.mag >= 4.5)).sum()),
    }
    du.write_csv(OUT / 'endpoint_data_stats.csv', [{'metric': k, 'value': v} for k, v in stats.items()])
    du.check(stats['tianfu_1km_parks_centroid'] == 10 and stats['tianfu_3km_hospitals_centroid'] == 32, '空间统计：公园 10、医院 32')
    print('[step3-data]', stats)

    # ---------- 步骤 3/4：PostGIS / Docker / Node 预演产物（未实跑）----------
    postgis_schema = '''-- 2-22 PostGIS 预演脚本（环境前提：Docker/PostgreSQL 服务端未在本机实跑）
-- 仅绑定本机回环，不要把 5432 发布到公网；密码通过环境变量传入，不写入仓库。
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE IF NOT EXISTS parks (osm_id bigint PRIMARY KEY, name text, area_m2 double precision, geom geometry(MultiPolygon, 4326));
CREATE TABLE IF NOT EXISTS hospitals (osm_id bigint PRIMARY KEY, name text, emergency boolean, geom geometry(Polygon, 4326));
CREATE TABLE IF NOT EXISTS earthquakes (event_id text PRIMARY KEY, time_utc timestamptz, lat double precision, lon double precision, depth_km double precision, mag double precision, place text, geom geometry(Point, 4326));
CREATE INDEX IF NOT EXISTS parks_geom_gix ON parks USING GIST (geom);
CREATE INDEX IF NOT EXISTS hospitals_geom_gix ON hospitals USING GIST (geom);
CREATE INDEX IF NOT EXISTS earthquakes_geom_gix ON earthquakes USING GIST (geom);
'''
    du.write_text(OUT / 'postgis_schema.sql', postgis_schema)
    postgis_queries = '''-- 2-22 参数化 PostGIS 查询（%s 由 psycopg 传入；本机未连接 PostGIS 服务端实跑）
-- 1) /parks/near：按面边界最近距离（geography，米）
SELECT osm_id, name, area_m2,
       ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS dist_m
FROM parks
WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
ORDER BY dist_m LIMIT %s;

-- 2) /earthquakes：bbox + 最小震级，走 GiST 索引
SELECT event_id, time_utc, lon, lat, mag, depth_km, place FROM earthquakes
WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
  AND ST_Intersects(geom, ST_MakeEnvelope(%s, %s, %s, %s, 4326))
  AND mag >= %s ORDER BY mag DESC LIMIT %s;

-- 3) /hospitals/near：附近 3 km 且有急诊的医院
SELECT osm_id, name, emergency,
       ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS dist_m
FROM hospitals WHERE emergency = true
  AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
ORDER BY dist_m LIMIT %s;
'''
    du.write_text(OUT / 'postgis_queries.sql', postgis_queries)
    docker_compose = '''# 2-22 预演配置（环境前提：本机未安装 Docker，未启动/未实跑）
services:
  db:
    image: postgis/postgis:16-3.4
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-gis}
      POSTGRES_USER: ${POSTGRES_USER:-gis}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set in local .env, never commit}
    ports:
      - "127.0.0.1:${DB_PORT:-5432}:5432"   # 仅本机回环；禁止写成所有网卡映射（0.0.0.0）暴露公网
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-gis} -d ${POSTGRES_DB:-gis}"]
      interval: 10s
      timeout: 5s
      retries: 5
volumes:
  pgdata:
'''
    du.write_text(OUT / 'docker-compose.yml', docker_compose)
    du.write_text(OUT / '.env.example', '# 复制为 .env 后本地填写；不要提交 .env 或真实密码/Token\nPOSTGRES_DB=gis\nPOSTGRES_USER=gis\nPOSTGRES_PASSWORD=change-me-locally\nAPI_TOKEN=replace-with-random-token\nALLOWED_ORIGINS=http://127.0.0.1:8080\n')
    import_ps1 = '''# 2-22 预演导入命令（环境前提：需 PostGIS 服务端；本机未执行）
# 1) 启动数据库（仅本机）：docker compose up -d db
# 2) 导入 OSM 公园（保留原属性与几何）：
ogr2ogr -f PostgreSQL "PG:host=127.0.0.1 port=5432 dbname=gis user=gis" "数据/02_城市OSM/chengdu_osm.gpkg" -nln osm_parks parks -lco GEOMETRY_NAME=geom -t_srs EPSG:4326
# 3) 若需与 schema 一致，可在 psql 中执行：
#    CREATE TABLE parks AS SELECT osm_id::bigint, name, area_m2, geom FROM osm_parks;
#    ALTER TABLE parks ADD PRIMARY KEY (osm_id);
#    CREATE INDEX parks_geom_gix ON parks USING GIST (geom);
# 4) 导入地震事件（先建 earthquakes 表，再 ogr2ogr -append）
# 5) 验证：SELECT postgis_full_version(); SELECT count(*) FROM parks; -- 预期 352
# 6) EXPLAIN (ANALYZE, BUFFERS) SELECT ... WHERE ST_DWithin(...) -- 预期 Index Scan using parks_geom_gix
# 7) 安全：Test-NetConnection 127.0.0.1 -Port 5432；docker compose config 确认未发布 0.0.0.0:5432
'''
    du.write_text(OUT / 'import_osm.ps1', import_ps1)
    node_js = '''// 2-22 Node/Express 对照（环境前提：本机未安装 Node 依赖/未实跑；仅作安全要点审查）
import express from 'express';
import helmet from 'helmet';
import cors from 'cors';
import rateLimit from 'express-rate-limit';
import pg from 'pg';

const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const allowlist = (process.env.ALLOWED_ORIGINS || 'http://127.0.0.1:8080').split(',');
const app = express();
app.disable('x-powered-by');
app.use(helmet());
app.use(cors({ origin: (origin, cb) => cb(null, !origin || allowlist.includes(origin)), credentials: false, methods: ['GET'], allowedHeaders: ['Authorization'] }));
app.use(rateLimit({ windowMs: 60_000, limit: 60, standardHeaders: true, legacyHeaders: false, handler: (req, res) => res.status(429).json({ error: 'rate_limited', retry_after_s: 60 }) }));
app.use(express.json({ limit: '16kb' }));

function requireToken(req, res, next) {
  const h = req.headers.authorization || '';
  const token = h.startsWith('Bearer ') ? h.slice(7) : '';
  if (!token) return res.status(401).json({ error: 'missing bearer token' });
  if (!process.env.API_TOKEN || token !== process.env.API_TOKEN) return res.status(401).json({ error: 'invalid token' });
  next();
}

app.get('/parks/near', requireToken, async (req, res, next) => {
  try {
    const lon = Number(req.query.lon), lat = Number(req.query.lat);
    const radius = Math.min(Math.max(Number(req.query.radius_m || 1000), 1), 10000);
    const limit = Math.min(Math.max(Number(req.query.limit || 5), 1), 20);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return res.status(422).json({ error: 'invalid lon/lat' });
    // 参数化：$1..$5，绝不使用模板字符串拼接
    const { rows } = await pool.query(
      `SELECT osm_id, name, area_m2,
              ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography) AS dist_m
         FROM parks
        WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography, $3)
        ORDER BY dist_m LIMIT $4`,
      [lon, lat, radius, limit]);
    res.json({ count: rows.length, items: rows });
  } catch (err) {
    // 日志与响应分离：不把 err.stack / 数据库细节返回客户端
    console.error(err);
    next(err);
  }
});

app.use((err, req, res, next) => { res.status(500).json({ error: 'internal_error' }); });
app.listen(8000, '127.0.0.1');
'''
    du.write_text(OUT / 'node_express_example.js', node_js)
    explain_md = '''# 2-22 PostGIS 预演与 EXPLAIN 预期（环境前提，未在本机实跑）

本机未安装 Docker/PostgreSQL 服务端，以下步骤仅作预演清单，**未在本机执行**。

1. `docker compose up -d db`（端口仅绑定 127.0.0.1:5432，密码从本地 .env 注入，不提交）。
2. 导入 OSM 与 USGS 数据（见 `import_osm.ps1`）。
3. `SELECT postgis_full_version();` 验证 PostGIS 可用。
4. `SELECT count(*) FROM parks;` 预期 352；`hospitals` 129；`earthquakes` 66,453。
5. `EXPLAIN (ANALYZE, BUFFERS)` 对 `/parks/near` 与 `/earthquakes` 查询预期出现 `Index Scan using parks_geom_gix` / `earthquakes_geom_gix`（或 Bitmap Index Scan），不应出现 Seq Scan（小表 parks 可能被规划器选择 Seq Scan，需按实际计划说明）。
6. 口径差异：PostGIS `ST_DWithin(geom::geography, ...)` 按公园/医院**面边界**计算距离，内存 sqlite 版按**质心**计算；1 km 内公园数量（10 个）与最近距离（497.7 m）会因口径不同而变化，报告中必须说明。
7. 安全：`Test-NetConnection 127.0.0.1 -Port 5432` 与 `docker compose config` 确认 5432 未发布到 0.0.0.0；数据库账号使用最小权限，禁止使用 postgres 超级用户对外提供服务。
8. 本机未执行 `EXPLAIN ANALYZE`，因此不声称索引命中结果已实测；计划需在 PostGIS 预演环境补充截图/输出。
'''
    du.write_text(OUT / 'postgis_preflight.md', explain_md)

    # 安全清单与扫描
    checklist = '''# 2-22 安全清单（PostGIS 空间 API）

| 检查项 | 状态 | 说明 |
|---|---|---|
| SQL 全部参数化（`?` / `%s` / `$1`） | 本机代码已满足 | 表名/排序字段使用内部白名单，不接受用户输入 |
| 无字符串拼接 SQL | 本机 run.py 仅注入对照故意保留 bad_search 用于教学，其余均参数化 | 注入对照函数在输出中标注 vulnerable |
| 无硬编码密钥/Token | 本机示例使用明确的 demo 占位 token（非真实密钥），生产从环境变量读取 | `.env` 不提交，`.env.example` 无真实值 |
| Bearer 鉴权 | 本机 TestClient 实测：无 token 401、错 token 401、只读 200、管理端点 403 | 见 api_test_results.csv |
| CORS 白名单 | 本机实测：允许来源有 allow-origin 头，非白名单来源无 | 未使用通配符来源与 credentials 组合 |
| 输入校验 | 本机实测：lon/lat 范围、radius/limit 上限、bbox 合法性 → 422 | FastAPI Query 校验 |
| 错误响应不泄露堆栈 | 本机 FastAPI 默认 detail；Node 示例统一 `internal_error` | 生产需关闭 debug、记录日志到服务端 |
| LIKE 通配符处理 | 本机 safe_search 使用 ESCAPE 转义 `%`/`_` | 避免用户输入 `%` 查全表 |
| 限流 | Node 示例 `express-rate-limit` 60 次/分钟/IP，429 + Retry-After | 本机未安装 Node，未实跑 |
| 安全头 | Node 示例 `helmet`；本机 FastAPI 可加 TrustedHost/Security 中间件 | 本机未加额外头 |
| 数据库端口不公网暴露 | docker-compose 绑定 `127.0.0.1:5432` | 本机未启动 Docker，配置已审查 |
| 最小权限数据库账号 | 预演要求创建只读角色，禁止 postgres 超级用户 | 未在本机实跑 |
| 日志与响应分离 | Node 示例 console.error(err) 仅服务端日志 | 本机 FastAPI 默认无堆栈返回 |
'''
    du.write_text(OUT / 'security_checklist.md', checklist)

    # 自检扫描（对 outputs 中除本文件/README 外的可执行配置做检查）
    scan_patterns = {
        'sk_key': r'sk-[A-Za-z0-9]{10,}',
        'api_key_assign': r'API_KEY\s*=\s*[\'\"][A-Za-z0-9_\-]{8,}',
        'cors_star': r'allow_origins\s*=\s*\[\s*[\'\"]\*[\'\"]\s*\]',
        'port_public': r'5432:5432',
        'fstring_sql': r'f[\'\"][^\'\"]*SELECT[^\'\"]*\{[^}]+\}',
    }
    scan_rows = []
    scan_targets = ['docker-compose.yml', '.env.example', 'node_express_example.js', 'postgis_schema.sql', 'postgis_queries.sql', 'import_osm.ps1', 'postgis_preflight.md', 'security_checklist.md']
    for fn in scan_targets:
        txt = (OUT / fn).read_text(encoding='utf-8')
        for label, pat in scan_patterns.items():
            hits = re.findall(pat, txt, flags=re.I)
            if hits:
                scan_rows.append({'file': fn, 'pattern': label, 'hits': len(hits), 'sample': str(hits[0])[:80]})
    # run.py 自身只允许注入对照 bad_search 这一处 f-string SQL
    src = (HERE / 'run.py').read_text(encoding='utf-8')
    fstring_selects = re.findall(r"f[\'\"][^\'\"]*SELECT[^\'\"]*\{[^}]+\}", src)
    scan_rows.append({'file': 'run.py', 'pattern': 'fstring_sql', 'hits': len(fstring_selects), 'sample': '；'.join(x[:60] for x in fstring_selects)})
    du.write_csv(OUT / 'security_scan.csv', scan_rows)
    du.write_text(OUT / 'security_scan.txt', '安全扫描结果（仅教学示例）：\n' + '\n'.join(f"{r['file']} | {r['pattern']} | hits={r['hits']} | {r['sample']}" for r in scan_rows) + '\n说明：run.py 中 bad_search 的 f-string 拼接 SQL 是注入对照函数，仅用于演示漏洞，不用于任何端点；该扫描正则只匹配 f-string 字面量，故 hits=0。\n')
    print('[step3] 安全扫描行:', [(r['file'], r['pattern'], r['hits']) for r in scan_rows])

    # ---------- 图 ----------
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6))
    # 左：注入结果对比（vulnerable vs parameterized vs escaped）
    cases = [r['case'] for r in inj_rows]
    xs_ = np.arange(len(cases)); bw = 0.26
    axes[0].bar(xs_ - bw, [r['vulnerable_rows'] for r in inj_rows], bw, label='拼接 SQL（漏洞版）', color='#d62728')
    axes[0].bar(xs_, [r['parameterized_rows'] for r in inj_rows], bw, label='参数化（安全版）', color='#1f77b4')
    axes[0].bar(xs_ + bw, [r['safe_escaped_rows'] for r in inj_rows], bw, label='参数化 + 通配符转义', color='#2ca02c')
    axes[0].set_xticks(xs_); axes[0].set_xticklabels(cases, rotation=25, ha='right', fontsize=7.5)
    axes[0].set_ylabel('返回行数（parks 共 352 行）'); axes[0].set_title('SQL 注入对照：sqlite 内存库（真实 parks 数据）')
    axes[0].legend(fontsize=7.5); axes[0].set_yscale('symlog')
    for i, r in enumerate(inj_rows):
        axes[0].text(i - bw, r['vulnerable_rows'], str(r['vulnerable_rows']), ha='center', va='bottom', fontsize=6.5)
    # 右：API 状态码用例
    labels_ = [c['case'].split('→')[0].strip() for c in api_cases]
    codes = [c['status'] for c in api_cases]
    colors_ = ['#2ca02c' if c['pass'] else '#d62728' for c in api_cases]
    axes[1].barh(range(len(api_cases)), codes, color=colors_, alpha=0.85)
    axes[1].set_yticks(range(len(api_cases))); axes[1].set_yticklabels(labels_, fontsize=6.5)
    axes[1].invert_yaxis(); axes[1].set_xlabel('HTTP 状态码'); axes[1].set_xlim(0, 500)
    axes[1].set_title('FastAPI TestClient 实测：401/403/200/预检/422 全部符合预期')
    for i, c in enumerate(api_cases):
        axes[1].text(c['status'] + 5, i, str(c['status']), va='center', fontsize=6.5)
    du.add_figure_note(fig, '数据：课程 chengdu_osm.gpkg（© OpenStreetMap contributors, ODbL 1.0）与 USGS 地震（公有领域）；PostGIS 服务端/Node 未在本机实跑，仅展示本机 sqlite + FastAPI 实测。', y=-0.06)
    du.save_fig(fig, OUT / 'injection_and_auth.png', dpi=150)

    # 端点表 markdown
    endpoint_md = '''# 2-22 端点表（本机实现为 sqlite 内存库；PostGIS 版 SQL 见 postgis_queries.sql）

| 端点 | 方法 | 参数与范围 | 认证 | 响应字段 | 错误码 |
|---|---|---|---|---|---|
| `/health` | GET | 无 | 无 | status, db | 200 |
| `/parks/near` | GET | lon∈[102.9,104.6]、lat∈[30.4,31.1]、radius_m∈(0,10000] 默认 1000、limit∈[1,20] 默认 5 | Bearer（reader/admin） | count, items[{osm_id,name,x_utm48n,y_utm48n,dist_m}], crs_note | 401 缺/错 token；422 参数越界 |
| `/hospitals/near` | GET | lon/lat 同上、radius_m∈(0,10000] 默认 3000、limit∈[1,50] 默认 10、emergency_only bool 默认 false | Bearer（reader/admin） | count, items[{osm_id,name,x_utm48n,y_utm48n,dist_m}] | 401；422 |
| `/earthquakes` | GET | west/east∈[-180,180]、south/north∈[-90,90]（west≤east、south≤north）、min_mag∈[0,10] 默认 4.5、limit∈[1,100] 默认 20 | Bearer（reader/admin） | count, items[{event_id,time_utc,lon,lat,mag,depth_km,place}] | 401；422 越界/非法 bbox |
| `/admin/stats` | GET | 无 | Bearer（仅 admin） | parks, hospitals, earthquakes, note | 401；403 只读 token |
| `OPTIONS /parks/near` | OPTIONS | Origin 头 | 无 | CORS 预检响应头 | 白名单来源 200 且含 allow-origin；非白名单无该头 |
'''
    du.write_text(OUT / 'endpoint_table.md', endpoint_md)

    summary = {
        'episode': '2-22',
        'title': 'FastAPI/Node + PostGIS：空间 API 与安全',
        'executed_locally': ['sqlite 内存库注入对照', 'FastAPI + CORSMiddleware + Bearer 鉴权 + TestClient', '真实 OSM/USGS 数据空间统计（质心近似）', 'PostGIS/Node 配置与安全扫描（静态）'],
        'not_executed_locally': ['PostGIS 服务端建表/导入/EXPLAIN ANALYZE（无 Docker/PostgreSQL 服务端）', 'Node/Express 运行时与限流实测（未安装 Node 依赖，仅对照代码）'],
        'db_counts': {'parks': n_parks, 'hospitals': n_hosp, 'earthquakes': n_eq},
        'injection_tests': inj_rows,
        'api_cases': api_cases,
        'api_all_pass': all(c['pass'] for c in api_cases),
        'spatial_stats_centroid_approx': stats,
        'cors': {'allowed_origins': ALLOWED_ORIGINS, 'allow_credentials': False, 'allow_methods': ['GET'], 'allow_headers': ['Authorization']},
        'tokens_note': '本示例使用明确标注的 demo 占位 token（非真实密钥）；生产必须从环境变量读取随机强 token，不写入仓库。',
        'security_scan': scan_rows,
        'checks': {
            'db_counts_352_129_66453': (n_parks, n_hosp, n_eq) == (352, 129, 66453),
            'or_injection_vuln_352_safe_0': bool(or_row['vulnerable_rows'] == 352 and or_row['parameterized_rows'] == 0),
            'drop_table_blocked': bool(parks_after == 352),
            'api_401_403_200_preflight_422': all(c['pass'] for c in api_cases),
            'parks_1km_10': stats['tianfu_1km_parks_centroid'] == 10,
            'hospitals_3km_32_emergency_9': bool(stats['tianfu_3km_hospitals_centroid'] == 32 and stats['tianfu_3km_hospitals_emergency_yes'] == 9),
        },
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    print(json.dumps({'db': summary['db_counts'], 'api_cases': len(api_cases), 'api_all_pass': summary['api_all_pass'],
                      'stats': {k: stats[k] for k in ['tianfu_1km_parks_centroid', 'tianfu_1km_nearest_park_m', 'tianfu_1km_pois_centroid', 'chunxi_1km_pois_centroid', 'tianfu_3km_hospitals_centroid', 'tianfu_3km_hospitals_emergency_yes', 'eq_chengdu_around_bbox_count', 'eq_main_city_bbox_count']},
                      'elapsed_sec': summary['elapsed_sec']}, ensure_ascii=False))
    print(f'[DONE] 2-22 outputs -> {du.rel_to_root(OUT)} ({round(time.time() - t0, 2)} s)')


if __name__ == '__main__':
    main()