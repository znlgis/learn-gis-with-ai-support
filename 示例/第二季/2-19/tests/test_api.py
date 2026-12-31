# -*- coding: utf-8 -*-
"""2-19 六个 pytest 用例：正向精确值 + 边界 + 非法输入。

运行：在集目录执行 python -m pytest -q（或从仓库根：python -m pytest 示例/第二季/2-19/tests -q）。
Playwright/浏览器均不需要；TestClient 直接调用 ASGI 应用。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

EP_DIR = Path(__file__).resolve().parents[1]
if str(EP_DIR) not in sys.path:
    sys.path.insert(0, str(EP_DIR))

import app.main as main  # noqa: E402


@pytest.fixture()
def client():
    return TestClient(main.app)


def test_healthz_counts(client):
    """健康检查必须真实反映内存中的数据规模：352 / 129 / 5432。"""
    r = client.get('/healthz')
    assert r.status_code == 200
    body = r.json()
    assert body['status'] == 'ok'
    assert body['data'] == {'parks': 352, 'hospitals': 129, 'quake_cells': 5432}


def test_parks_pagination(client):
    """/parks?limit=2：total 是总数 352，不是当前页条数。"""
    r = client.get('/parks', params={'limit': 2, 'offset': 0})
    assert r.status_code == 200
    body = r.json()
    assert body['total'] == 352
    assert body['limit'] == 2 and body['offset'] == 0
    assert len(body['items']) == 2
    assert body['items'][1]['name'] == '人民公园'
    assert body['items'][1]['area_m2'] == 114196.3


def test_parks_query_fenghuangshan(client):
    """中文用 params 传，不手拼 URL；只命中 1 条凤凰山公园。"""
    r = client.get('/parks', params={'q': '凤凰山'})
    assert r.status_code == 200
    body = r.json()
    assert body['total'] == 1
    assert body['items'][0]['name'] == '凤凰山公园'
    assert body['items'][0]['area_m2'] == 1503010.4


def test_near_parks_radius(client):
    """天府广场 1 km 内 10 个公园；最近 496.4 m（质心等距近似，无名称）。"""
    r = client.get('/parks/near', params={'lon': 104.0657, 'lat': 30.6570, 'radius_m': 1000, 'limit': 3})
    assert r.status_code == 200
    body = r.json()
    assert body['count'] == 10
    assert len(body['items']) == 3
    assert all(item['dist_m'] <= 1000 for item in body['items'])
    first = body['items'][0]
    assert first['dist_m'] == 496.4
    assert first['osm_id'] == 993208574
    assert first['name'] is None
    assert first['area_m2'] == 11682.7


def test_earthquakes_default_bbox(client):
    """默认 bbox 14 条、首条 5.8 级；min_mag=5.0 时只剩 4 条（过滤必须生效）。"""
    r = client.get('/earthquakes')
    assert r.status_code == 200
    body = r.json()
    assert body['total'] == 14
    assert body['items'][0]['mag'] == 5.8
    assert body['items'][0]['depth_km'] == 12.0
    assert body['items'][0]['place'] == '48 km W of Linqiong, China'
    assert body['items'][0]['time_utc'] == '2022-06-01T09:00:08Z'

    r2 = client.get('/earthquakes', params={'min_mag': 5.0})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2['total'] == 4
    assert [q['mag'] for q in b2['items']] == [5.8, 5.3, 5.0, 5.0]

    r3 = client.get('/earthquakes', params={'west': 104.0, 'south': 30.5, 'east': 104.2, 'north': 30.8})
    assert r3.status_code == 200
    assert r3.json()['total'] == 0


def test_invalid_bbox_and_limits(client):
    """非法 bbox、limit=0、limit=101、radius_m=999999 全部 422；404 不泄露内部细节。"""
    r = client.get('/earthquakes', params={'west': 105, 'east': 103, 'south': 29.5, 'north': 31.5})
    assert r.status_code == 422
    assert r.json()['detail'] == 'invalid bbox'

    r = client.get('/parks', params={'limit': 0})
    assert r.status_code == 422
    r = client.get('/parks', params={'limit': 101})
    assert r.status_code == 422

    r = client.get('/parks/near', params={'lon': 104.0657, 'lat': 30.6570, 'radius_m': 999999})
    assert r.status_code == 422

    r = client.get('/parks/1')
    assert r.status_code == 404
    assert r.json()['detail'] == 'park not found'
