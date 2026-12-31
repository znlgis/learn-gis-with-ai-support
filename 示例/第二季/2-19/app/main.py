# -*- coding: utf-8 -*-
"""2-19 空间 API（FastAPI）：成都 OSM 公园/医院 + USGS 地震。

教学实现：数据在应用启动时加载到内存，四个 GET 端点 + 一个 404 端点。
可用环境变量：
  DATA_DIR     课程数据根目录（默认自动定位仓库根下的 数据/）
  API_TITLE    文档标题
不包含任何真实密钥；认证与 CORS 见 2-22。
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

# ---- 可注入 bug 的运行时配置（测试与注入实验读取这里）----
CONFIG = {
    "default_bbox": (102.5, 29.5, 105.0, 31.5),  # west, south, east, north
    "max_park_limit": 100,                        # /parks 的 limit 上限
    "apply_min_mag": True,                        # 是否执行 min_mag 过滤
}

M_PER_DEG_LON = 111320.0
M_PER_DEG_LAT = 110540.0


def find_repo_root(start: Path | None = None) -> Path:
    p = (Path(start) if start is not None else Path(__file__)).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / '数据').is_dir() and (cand / '视频文案').is_dir():
            return cand
    # 兜底：app/main.py -> 集目录 -> 第二季 -> 示例 -> 仓库根
    return Path(__file__).resolve().parents[4]


def data_root() -> Path:
    env = os.environ.get('DATA_DIR')
    if env:
        p = Path(env)
        if not p.is_absolute():
            p = find_repo_root() / p
        return p
    return find_repo_root() / '数据'


def _haversine(lon1, lat1, lon2, lat2, radius=6371008.8):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


@lru_cache(maxsize=1)
def load_data():
    """从 GPKG 读取真实课程数据并构造内存结构（启动时加载一次）。"""
    from osgeo import ogr

    ogr.UseExceptions()
    d = data_root()
    parks_gpkg = d / '02_城市OSM' / 'chengdu_osm.gpkg'
    quake_gpkg = d / '11_地震事件' / 'usgs_earthquakes_2015_2024_m45.gpkg'
    if not parks_gpkg.is_file() or not quake_gpkg.is_file():
        raise FileNotFoundError(f'课程数据缺失：{parks_gpkg} / {quake_gpkg}')

    ds = ogr.Open(str(parks_gpkg))
    parks = []
    for f in ds.GetLayerByName('parks'):
        g = f.GetGeometryRef()
        c = g.Centroid()
        p = f.items()
        parks.append({
            'osm_id': int(p.get('osm_id')) if p.get('osm_id') is not None else None,
            'name': p.get('name') or None,
            'area_m2': round(float(p.get('area_m2')), 1) if p.get('area_m2') is not None else None,
            'lon': round(c.GetX(), 6),
            'lat': round(c.GetY(), 6),
            'centroid_lon': c.GetX(),
            'centroid_lat': c.GetY(),
        })
    hospitals = []
    for f in ds.GetLayerByName('hospitals'):
        g = f.GetGeometryRef()
        c = g.Centroid()
        p = f.items()
        hospitals.append({
            'osm_id': int(p.get('osm_id')) if p.get('osm_id') is not None else None,
            'name': p.get('name') or None,
            'emergency': p.get('emergency') or None,
            'lon': round(c.GetX(), 6),
            'lat': round(c.GetY(), 6),
        })
    ds = None

    dsq = ogr.Open(str(quake_gpkg))
    qcells: dict[tuple[int, int], list[dict]] = {}
    qcount = 0
    for f in dsq.GetLayerByName('earthquakes'):
        p = f.items()
        g = f.GetGeometryRef()
        lon = float(p.get('lon', g.GetX()))
        lat = float(p.get('lat', g.GetY()))
        item = {
            'event_id': p.get('event_id'),
            'lon': lon,
            'lat': lat,
            'mag': float(p.get('mag')),
            'depth_km': float(p.get('depth_km')),
            'place': p.get('place'),
            'time_utc': p.get('time_utc'),
        }
        key = (math.floor(lon), math.floor(lat))
        qcells.setdefault(key, []).append(item)
        qcount += 1
    dsq = None
    return {'parks': parks, 'hospitals': hospitals, 'qcells': qcells, 'quake_count': qcount}


app = FastAPI(
    title=os.environ.get('API_TITLE', '成都空间数据 API（2-19 教学示例）'),
    version='1.0.0',
    description='基于课程真实数据的只读空间 API：公园分页/中文查询/附近公园、USGS 地震 bbox 查询。',
)


@app.get('/healthz', summary='健康检查：真实读取内存中的数据规模')
def healthz():
    data = load_data()
    return {
        'status': 'ok',
        'data': {
            'parks': len(data['parks']),
            'hospitals': len(data['hospitals']),
            'quake_cells': len(data['qcells']),
        },
    }


@app.get('/parks', summary='公园分页与中文模糊查询')
def list_parks(
    limit: int = Query(20, ge=1, description='每页条数（上限见运行时配置 max_park_limit）'),
    offset: int = Query(0, ge=0, description='偏移量'),
    q: str | None = Query(None, max_length=50, description='名称模糊匹配（包含）'),
):
    if limit > int(CONFIG['max_park_limit']):
        raise HTTPException(status_code=422, detail='limit exceeds max_park_limit')
    data = load_data()
    rows = data['parks']
    if q:
        rows = [p for p in rows if p['name'] and q in p['name']]
    total = len(rows)
    page = rows[offset:offset + limit]
    items = [{
        'osm_id': p['osm_id'], 'name': p['name'], 'area_m2': p['area_m2'],
        'lon': p['lon'], 'lat': p['lat'],
    } for p in page]
    return {'total': total, 'limit': limit, 'offset': offset, 'q': q, 'items': items}


@app.get('/parks/near', summary='附近公园：等距近似距离排序')
def parks_near(
    lon: float = Query(..., ge=-180, le=180, description='经度 WGS84'),
    lat: float = Query(..., ge=-90, le=90, description='纬度 WGS84'),
    radius_m: float = Query(1000, gt=0, le=10000, description='半径（米，≤10000）'),
    limit: int = Query(5, ge=1, le=20, description='返回条数'),
):
    data = load_data()
    m_lon = M_PER_DEG_LON * math.cos(math.radians(lat))
    m_lat = M_PER_DEG_LAT
    hits = []
    for p in data['parks']:
        dx = (p['centroid_lon'] - lon) * m_lon
        dy = (p['centroid_lat'] - lat) * m_lat
        dist = math.hypot(dx, dy)
        if dist <= radius_m:
            hits.append({
                'osm_id': p['osm_id'], 'name': p['name'], 'area_m2': p['area_m2'],
                'lon': p['lon'], 'lat': p['lat'], 'dist_m': round(dist, 1),
            })
    hits.sort(key=lambda x: x['dist_m'])
    return {
        'center': {'lon': lon, 'lat': lat},
        'radius_m': radius_m,
        'count': len(hits),
        'items': hits[:limit],
        'distance_note': '质心等距近似距离（111320*cos(lat) m/度经度、110540 m/度纬度），不代表边界或步行距离',
    }


@app.get('/parks/{osm_id}', summary='按 osm_id 查询单个公园（不存在返回 404）')
def park_by_id(osm_id: int):
    data = load_data()
    for p in data['parks']:
        if p['osm_id'] == osm_id:
            return {
                'osm_id': p['osm_id'], 'name': p['name'], 'area_m2': p['area_m2'],
                'lon': p['lon'], 'lat': p['lat'],
            }
    raise HTTPException(status_code=404, detail='park not found')


@app.get('/earthquakes', summary='地震目录 bbox + 最小震级查询（1° 网格索引）')
def earthquakes(
    west: float = Query(None, ge=-180, le=180),
    south: float = Query(None, ge=-90, le=90),
    east: float = Query(None, ge=-180, le=180),
    north: float = Query(None, ge=-90, le=90),
    min_mag: float = Query(0.0, ge=0, le=10, description='最小震级'),
    limit: int = Query(50, ge=1, le=200, description='最多返回条数'),
):
    dw, ds_, de, dn = CONFIG['default_bbox']
    west = dw if west is None else west
    south = ds_ if south is None else south
    east = de if east is None else east
    north = dn if north is None else north
    if west > east or south > north or west < -180 or east > 180 or south < -90 or north > 90:
        raise HTTPException(status_code=422, detail='invalid bbox')
    data = load_data()
    hits = []
    for gx in range(math.floor(west), math.floor(east) + 1):
        for gy in range(math.floor(south), math.floor(north) + 1):
            for q in data['qcells'].get((gx, gy), []):
                if not (west <= q['lon'] <= east and south <= q['lat'] <= north):
                    continue
                if CONFIG['apply_min_mag'] and q['mag'] < min_mag:
                    continue
                hits.append(q)
    hits.sort(key=lambda x: -x['mag'])
    total = len(hits)
    return {
        'bbox': {'west': west, 'south': south, 'east': east, 'north': north},
        'min_mag': min_mag,
        'limit': limit,
        'total': total,
        'items': hits[:limit],
    }


if __name__ == '__main__':  # pragma: no cover
    print('用 uvicorn app.main:app --port 8000 启动（见 README 预演说明）')
