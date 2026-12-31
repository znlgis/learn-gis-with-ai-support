# -*- coding: utf-8 -*-
"""1-11 预演脚本：通过 GeoServer REST API 发布 parks / roads_major 并上传 SLD。

本机无 GeoServer/Docker，**未在本机实跑**；脚本只从环境变量读取地址与口令，不落盘、不打印口令。
在预演环境执行：
    $env:GEOSERVER_URL='http://localhost:8080/geoserver'
    $env:GEOSERVER_USER='admin'
    $env:GEOSERVER_PASSWORD='<现场输入>'
    python 示例/第一季/1-11/ops/rest_publish.py
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import httpx

EP = Path(__file__).resolve().parent.parent
SITE = EP / 'site' / 'geoserver_data'
SLD = EP / 'sld'
WS = 'chengdu'


def main() -> int:
    url = os.environ.get('GEOSERVER_URL', 'http://localhost:8080/geoserver').rstrip('/')
    user = os.environ.get('GEOSERVER_USER', 'admin')
    password = os.environ.get('GEOSERVER_PASSWORD')
    if not password:
        print('缺少 GEOSERVER_PASSWORD 环境变量；请勿把口令写进脚本或仓库。', file=sys.stderr)
        return 2
    auth = 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()
    headers = {'Authorization': auth}
    cli = httpx.Client(base_url=url, headers=headers, timeout=60.0)

    # 1. workspace
    r = cli.post('/rest/workspaces', json={'workspace': {'name': WS}})
    print('workspace', r.status_code, r.text[:120])

    # 2. shapefile stores + upload zip (zip 内不要再套一层目录)
    for layer, fname in [('parks', 'parks.zip'), ('roads_major', 'roads_major.zip')]:
        r = cli.put(f'/rest/workspaces/{WS}/datastores/{layer}/file.shp?configure=all',
                    content=(SITE / 'zips' / fname).read_bytes(),
                    headers={**headers, 'Content-Type': 'application/zip'})
        print('upload', layer, r.status_code, r.text[:120])

    # 3. SLD style + bind to layer
    for layer in ('parks', 'roads_major'):
        sld_bytes = (SLD / f'{layer}.sld').read_bytes()
        r = cli.post('/rest/styles', json={'style': {'name': f'{layer}_sld', 'filename': f'{layer}.sld'}})
        print('style create', layer, r.status_code, r.text[:120])
        r = cli.put(f'/rest/styles/{layer}_sld', content=sld_bytes,
                    headers={**headers, 'Content-Type': 'application/vnd.ogc.sld+xml'})
        print('style upload', layer, r.status_code, r.text[:120])
        r = cli.put(f'/rest/layers/{WS}:{layer}', json={'layer': {'defaultStyle': {'name': f'{layer}_sld'}}})
        print('style bind', layer, r.status_code, r.text[:120])
    cli.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
