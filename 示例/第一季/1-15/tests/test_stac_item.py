# -*- coding: utf-8 -*-
"""1-15 最小 STAC Item 自检（pytest；不联网）。

运行：python -m pytest 示例/第一季/1-15/tests/test_stac_item.py -q
前提：已运行 python 示例/第一季/1-15/run.py 生成 outputs/s2_20230903_item.json。
"""
import json
from pathlib import Path

EP = Path(__file__).resolve().parents[1]
ITEM = EP / 'outputs' / 's2_20230903_item.json'


def load_item():
    assert ITEM.is_file(), '请先运行 run.py 生成 outputs/s2_20230903_item.json'
    return json.loads(ITEM.read_text(encoding='utf-8'))


def test_required_fields():
    item = load_item()
    for key in ('type', 'stac_version', 'id', 'geometry', 'bbox', 'properties', 'assets', 'links'):
        assert key in item
    assert item['type'] == 'Feature'
    assert item['stac_version'] == '1.0.0'
    assert item['properties']['datetime']
    assert item['properties']['proj:epsg'] == 32648
    assert 'Sentinel' in item['properties']['license']


def test_bbox_order_and_aoi():
    item = load_item()
    w, s, e, n = item['bbox']
    assert w < e and s < n, 'bbox 必须为 [west, south, east, north]'
    assert w <= 103.88 and s <= 30.61 and e >= 104.05 and n >= 30.725, 'bbox 应覆盖成都 AOI'
    ring = item['geometry']['coordinates'][0]
    assert ring[0] == ring[-1], 'Polygon 环必须闭合'
    assert all(w <= x <= e and s <= y <= n for x, y in ring)


def test_asset_hrefs_exist():
    item = load_item()
    assert item['assets'], '至少一个资产'
    for name, asset in item['assets'].items():
        href = asset['href']
        assert not href.startswith(('http://', 'https://', 's3://')), f'{name}: 本地 Item 不应编造远端 URL'
        target = (ITEM.parent / href).resolve()
        assert target.is_file(), f'{name}: href 不存在 -> {href}'
        assert 'cloud-optimized' in asset['type']


def test_cog_layout_and_assets_consistent():
    item = load_item()
    cog = ITEM.parent / item['assets']['b08_cog']['href']
    assert cog.is_file() and cog.stat().st_size > 1_000_000
    # 可选：若 GDAL 可用，核对 LAYOUT=COG 与概览
    try:
        from osgeo import gdal
    except Exception:
        return
    gdal.UseExceptions()
    info = gdal.Info(str(cog), format='json')
    md = info['metadata']
    assert md.get('IMAGE_STRUCTURE', {}).get('LAYOUT') == 'COG'
    assert len(info['bands'][0].get('overviews', [])) == 2
