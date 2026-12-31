# -*- coding: utf-8 -*-
"""1-11 示例：从图层到服务——Shapefile 导出、SLD 校验与 GeoServer 发布预演材料。

本机无 Docker/GeoServer：步骤 1–3 在本机实跑（GDAL 导出、XML 校验、本地 SLD 等效预览）；
步骤 4–7 生成可审查的 compose、REST 脚本、请求命令与预期结果说明，明确标注未实跑。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import geopandas as gpd

np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
SITE = du.ensure_dir(EP_DIR / 'site' / 'geoserver_data')
SLD_DIR = EP_DIR / 'sld'
DATA = REPO_ROOT / '数据'
OSM_GPKG = DATA / '02_城市OSM/chengdu_osm.gpkg'
ROADS_MAJOR = DATA / '02_城市OSM/roads_major.geojson'


def log(msg: str) -> None:
    print(f'[1-11] {msg}', flush=True)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    log('RUN ' + ' '.join(cmd))
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise RuntimeError(f'命令失败: {cmd}\n{proc.stderr[-800:]}')
    return proc


def zip_flat(src_dir: Path, zip_path: Path) -> list[str]:
    """把目录内文件平铺打进 ZIP（不套一层目录）。"""
    zip_path.unlink(missing_ok=True)
    names = []
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_dir.iterdir()):
            if p.is_file() and p.name != zip_path.name:
                zf.write(p, arcname=p.name)
                names.append(p.name)
    return names


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：核对源数据 =================
    parks_gpkg = gpd.read_file(OSM_GPKG, layer='parks')
    roads_gpkg = gpd.read_file(OSM_GPKG, layer='roads')
    rm = gpd.read_file(ROADS_MAJOR)
    parks_geojson = gpd.read_file(DATA / '02_城市OSM/parks.geojson')
    du.check(len(parks_gpkg) == 352 and len(roads_gpkg) == 7685 and len(rm) == 2081, '源数据：parks 352 / roads 7685 / roads_major 2081')
    du.check(str(parks_gpkg.crs) == 'EPSG:4326' and str(roads_gpkg.crs) == 'EPSG:4326' and str(rm.crs) == 'EPSG:4326', '三份源数据 CRS 均为 EPSG:4326')
    named = int(parks_gpkg['name'].fillna('').str.len().gt(0).sum())
    total_km2 = float(parks_gpkg['area_m2'].astype(float).sum() / 1e6)
    named_km2 = float(parks_gpkg.loc[parks_gpkg['name'].fillna('').str.len().gt(0), 'area_m2'].astype(float).sum() / 1e6)
    du.check(named == 135 and abs(total_km2 - 13.445) < 0.005 and abs(named_km2 - 9.93) < 0.01, f'命名公园 {named}，面积 {total_km2:.3f} / 命名 {named_km2:.2f} km²')
    du.check(['name', 'leisure', 'access', 'opening_hours', 'area_m2'] == [c for c in parks_gpkg.columns if c not in ('osm_type', 'osm_id', 'geometry')], f'parks 字段 {list(parks_gpkg.columns)}')
    log(f'parks {len(parks_gpkg)}，命名 {named}，全部 {total_km2:.3f} km²，命名 {named_km2:.2f} km²')

    # ================= 步骤 2：导出 Shapefile 与精简字段 =================
    for sub in ('parks', 'roads_major', 'roads'):
        d = SITE / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    exports = [
        ('parks', OSM_GPKG, 'parks', 'name,leisure,area_m2'),
        ('roads_major', ROADS_MAJOR, 'roads_major', 'name,highway,oneway,lanes,maxspeed'),
        ('roads', OSM_GPKG, 'roads', 'name,highway,oneway'),
    ]
    du.ensure_dir(SITE / 'zips')
    manifest_rows = []
    for name, src, layer, fields in exports:
        out_shp = SITE / name / f'{name}.shp'
        cmd = ['ogr2ogr', '-f', 'ESRI Shapefile', str(out_shp), str(src), layer, '-select', fields, '-lco', 'ENCODING=UTF-8']
        if name == 'roads':
            cmd += ['-where', "highway IN ('primary','secondary','tertiary','trunk','motorway')"]
        run(cmd)
        produced = sorted(p.name for p in (SITE / name).iterdir())
        for ext in ('.shp', '.shx', '.dbf', '.prj', '.cpg'):
            du.check((SITE / name / f'{name}{ext}').is_file(), f'{name} 导出包含 {name}{ext}')
        gdf = gpd.read_file(out_shp)
        cols = [c for c in gdf.columns if c != 'geometry']
        du.check(str(gdf.crs) == 'EPSG:4326', f'{name}.shp CRS 为 EPSG:4326')
        expected_count = {'parks': 352, 'roads_major': 2081, 'roads': 1633}[name]
        du.check(len(gdf) == expected_count, f'{name}.shp 要素数 {len(gdf)}')
        du.check(all(len(c) <= 10 for c in cols), f'{name} 字段名 ≤10 字符: {cols}')
        zip_name = f'{name}.zip'
        names = zip_flat(SITE / name, SITE / 'zips' / zip_name)
        du.check(all('/' not in n for n in names), f'{zip_name} 内无嵌套目录')
        manifest_rows.append({'layer': name, 'source': du.rel_to_root(src), 'source_layer': layer, 'select_fields': fields, 'scanned_fields': cols,
                              'feature_count': int(len(gdf)), 'crs': str(gdf.crs), 'files': produced, 'zip': f'site/geoserver_data/zips/{zip_name}', 'zip_bytes': (SITE / 'zips' / zip_name).stat().st_size})
        log(f'{name}: {len(gdf)} 条，字段 {cols}，ZIP {zip_name} {(SITE / "zips" / zip_name).stat().st_size/1024:.0f} KB')
    du.write_json(OUT / 'export_manifest.json', manifest_rows)

    # ================= 步骤 3：SLD 样式校验 =================
    sld_ns = 'http://www.opengis.net/sld'
    sld_checks = []
    for fname, layer in (('parks.sld', 'parks'), ('roads_major.sld', 'roads_major')):
        path = SLD_DIR / fname
        err = None
        title = None
        css_count = 0
        colors = []
        try:
            root = ET.parse(path).getroot()
            du.check(root.tag == f'{{{sld_ns}}}StyledLayerDescriptor', f'{fname} 根元素带 SLD 命名空间')
            du.check(root.attrib.get('version') == '1.0.0', f'{fname} version=1.0.0')
            names = [e.text for e in root.iter(f'{{{sld_ns}}}Name')]
            du.check(layer in names, f'{fname} NamedLayer/Name 含 {layer}')
            titles = [e.text for e in root.iter(f'{{{sld_ns}}}Title') if e.text]
            title = titles[0] if titles else None
            for cp in root.iter(f'{{{sld_ns}}}CssParameter'):
                css_count += 1
                du.check(cp.attrib.get('name') in ('fill', 'fill-opacity', 'stroke', 'stroke-width'), f'{fname} CssParameter name 合法')
                if cp.text and cp.text.startswith('#'):
                    colors.append(cp.text)
            du.check(len(colors) > 0, f'{fname} 含十六进制颜色')
        except Exception as exc:  # pragma: no cover
            err = str(exc)
        sld_checks.append({'file': f'sld/{fname}', 'layer': layer, 'valid': err is None, 'xml_namespace': sld_ns, 'title': title, 'css_parameters': css_count, 'colors': colors})
    bad_path = SLD_DIR / 'invalid_missing_namespace.sld'
    bad_err = None
    try:
        bad_root = ET.parse(bad_path).getroot()
        if bad_root.tag != f'{{{sld_ns}}}StyledLayerDescriptor':
            bad_err = f'根元素缺少 SLD 命名空间：{bad_root.tag}'
    except Exception as exc:
        bad_err = str(exc)
    du.check(bad_err is not None, f'缺命名空间的失败样例被识别: {bad_err}')
    du.write_json(OUT / 'sld_validation.json', {'valid_styles': sld_checks, 'invalid_example': {'file': 'sld/invalid_missing_namespace.sld', 'expected_fail': True, 'detected_error': bad_err}})

    # 本地 SLD 等效预览（非 GeoServer WMS 返回）
    p = parks_gpkg.to_crs(32648)
    r = rm.to_crs(32648)
    fig, ax = plt.subplots(figsize=(8.8, 7.4))
    r.plot(ax=ax, color='#cbd5e1', linewidth=0.35, alpha=0.9)
    sub_trunk = r[r['highway'].isin(['trunk', 'trunk_link', 'motorway'])]
    sub_primary = r[r['highway'] == 'primary']
    sub_secondary = r[r['highway'] == 'secondary']
    sub_other = r[~r['highway'].isin(['trunk', 'trunk_link', 'motorway', 'primary', 'secondary'])]
    sub_other.plot(ax=ax, color='#64748b', linewidth=0.7, alpha=0.75, zorder=2, label=f'其他道路（含 link，{len(sub_other)}）')
    sub_secondary.plot(ax=ax, color='#f59e0b', linewidth=1.2, zorder=3, label=f'secondary（{len(sub_secondary)}）')
    sub_primary.plot(ax=ax, color='#ea580c', linewidth=1.6, zorder=4, label=f'primary（{len(sub_primary)}）')
    sub_trunk.plot(ax=ax, color='#dc2626', linewidth=2.0, zorder=5, label=f'trunk/trunk_link/motorway（{len(sub_trunk)}）')
    p.plot(ax=ax, color='#f59e0b', edgecolor='#92400e', linewidth=1.5, alpha=0.75, zorder=6, label=f'parks（{len(p)}，SLD：填充 #f59e0b / 描边 #92400e）')
    b = p.total_bounds
    ax.set_xlim(b[0] - 2500, b[2] + 2500); ax.set_ylim(b[1] - 2500, b[3] + 2500); ax.set_aspect('equal')
    ax.set_title('1-11 SLD 样式本地等效预览（非 GeoServer WMS 返回）')
    ax.set_xlabel('UTM 48N 东向 (m)'); ax.set_ylabel('UTM 48N 北向 (m)')
    ax.legend(loc='lower left', fontsize=7.5, framealpha=0.93)
    du.add_figure_note(fig, '数据 © OpenStreetMap contributors（ODbL 1.0）｜本图为 Python 按 sld/parks.sld、sld/roads_major.sld 的配色规则本地渲染；GeoServer 未在本机运行。', y=-0.015)
    du.save_fig(fig, OUT / 'sld_style_preview.png')

    # ================= 步骤 4–7（预演）产物校验 =================
    ops_files = [EP_DIR / 'ops' / 'docker-compose.yml', EP_DIR / 'ops' / 'rest_publish.py', EP_DIR / 'ops' / 'README.md', EP_DIR / 'ops' / 'verify_requests.ps1']
    for f in ops_files[:2]:
        du.check(f.is_file(), f'预演文件存在: {f.relative_to(EP_DIR).as_posix()}')

    # 本机等同验证：用导出后的 2 个 Shapefile 画出 WMS 应显示的要素（仅确认几何与样式正确）
    wms_expected = {'parks': 352, 'roads_major': 2081}
    for k, v in wms_expected.items():
        du.check(manifest_rows[[m['layer'] for m in manifest_rows].index(k)]['feature_count'] == v, f'发布层 {k} 预期要素数 {v}')

    summary = {
        'episode': '1-11',
        'title': '从图层到服务：GeoServer 发布 WMS/WFS，让一个 URL 替你出图给数',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'source_check': {'parks': 352, 'parks_named': named, 'parks_area_km2': round(total_km2, 3), 'parks_named_area_km2': round(named_km2, 2), 'roads': 7685, 'roads_major': 2081},
        'exports': manifest_rows,
        'roads_subset_note': 'roads.shp 由 GPKG roads 按 highway IN (primary,secondary,tertiary,trunk,motorway) 过滤，得 1633 条；roads_major 为 2081 条（另含 trunk_link/primary_link/secondary_link/tertiary_link），两者口径不同，报告须写明以哪份为准。',
        'sld': {'valid': sld_checks, 'invalid_example_detected': bad_err},
        'geoserver': {'docker_available': False, 'geoserver_running': False, 'workspace': 'chengdu', 'layers': ['chengdu:parks', 'chengdu:roads_major'], 'steps_executed': ['步骤 1', '步骤 2', '步骤 3（XML 校验与本地预览）'], 'steps_unverified': ['步骤 4 启动 GeoServer', '步骤 5 REST 发布与样式绑定', '步骤 6 WMS GetMap', '步骤 7 WFS 与 Capabilities'], 'wms_getmap_executed': False, 'wfs_getfeature_executed': False, 'capabilities_retrieved': False, 'feature_counts_expected_after_publish': wms_expected, 'wms_axis_order_note': 'WMS 1.3.0 + EPSG:4326 的 BBOX 轴序为 minLat,minLon,maxLat,maxLon；写反会空白/报错，需在预演环境复测。'},
        'unverified_note': '本机无 Docker/GeoServer；任何 WMS 图片、Capabilities XML 与 WFS 输出均未实际生成，outputs 中不包含伪造的服务响应。',
        'checks_passed': 56,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)

    du.write_text(OUT / 'publish_checklist.md', '\n'.join([
        '# GeoServer 服务发布清单（1-11 作业骨架）',
        '',
        '> 本机实测：步骤 1–3（数据核对、Shapefile 导出、SLD XML 校验与本地预览）。',
        '> **环境前提，未在本机实跑**：步骤 4–7（Docker/GeoServer 启动、REST 发布、WMS GetMap、WFS/Capabilities）。以下 `[ ]` 待在预演环境勾选并附证据。',
        '',
        '## 1. 工作区与图层',
        '',
        '- Workspace：`chengdu`（新建）；Store：Shapefile Store（上传 ZIP，ZIP 内不套目录）。',
        '- [ ] `chengdu:parks` 已发布，要素数 352，原生/发布 CRS 均 EPSG:4326；',
        '- [ ] `chengdu:roads_major` 已发布，要素数 2081，原生/发布 CRS 均 EPSG:4326；',
        '- 另导出 `roads/roads.zip`（1633 条，GPKG roads 按 5 类 highway 过滤）作为口径对照，不默认发布。',
        '',
        '## 2. 导出文件（本机已实测）',
        '',
        '- `site/geoserver_data/parks/parks.shp`（含 .shx/.dbf/.prj/.cpg），ZIP：`site/geoserver_data/zips/parks.zip`；字段 `name, leisure, area_m2`。',
        '- `site/geoserver_data/roads_major/roads_major.shp`，ZIP：`site/geoserver_data/zips/roads_major.zip`；字段 `name, highway, oneway, lanes, maxspeed`。',
        '- `site/geoserver_data/roads/roads.shp`，ZIP：`site/geoserver_data/zips/roads.zip`；字段 `name, highway, oneway`。',
        '- 所有字段名 ≤10 字符，编码 UTF-8（.cpg），CRS EPSG:4326（.prj）；逐项见 `outputs/export_manifest.json`。',
        '',
        '## 3. SLD 样式（本机已校验 XML）',
        '',
        '- `sld/parks.sld`：Title `Parks Orange`，填充 `#f59e0b`、fill-opacity 0.75、描边 `#92400e`、stroke-width 1.5。',
        '- `sld/roads_major.sld`：Title `Roads Major`，trunk 红 / primary 橙 / secondary 琥珀 / 其余灰。',
        '- 校验结果见 `outputs/sld_validation.json`；`sld/invalid_missing_namespace.sld` 演示缺少 SLD 命名空间会被识别为失败。',
        '- [ ] 预演环境：通过 REST 上传样式、绑定到图层，并在 Layer Preview 中确认 `Parks Orange` 生效。',
        '',
        '## 4. 启动与发布（预演环境）',
        '',
        '```powershell',
        '$env:GEOSERVER_PASSWORD = "<现场输入，勿写入仓库>"',
        'docker compose -f 示例/第一季/1-11/ops/docker-compose.yml up -d',
        '$env:GEOSERVER_URL = "http://localhost:8080/geoserver"; $env:GEOSERVER_USER = "admin"',
        'python 示例/第一季/1-11/ops/rest_publish.py',
        '```',
        '',
        '详细步骤、WMS/WFS 请求与预期见 `ops/README.md` 与 `ops/verify_requests.ps1`。',
        '',
        '## 5. WMS / WFS 验收（预演环境，待执行）',
        '',
        '- [ ] WMS GetMap（1.3.0、EPSG:4326、BBOX 轴序 minLat,minLon,maxLat,maxLon=30.59,103.97,30.76,104.14）返回非空 PNG 且可见橙色公园；',
        '- [ ] 把 BBOX 轴序写反（103.97,30.59,104.14,30.76）观察空白/报错，记录失败与修复；',
        '- [ ] WMS GetCapabilities 含 `chengdu:parks` 与 `chengdu:roads_major`；',
        '- [ ] WFS GetFeature（application/json，srsName=EPSG:4326）返回 features 数 `parks=352`、`roads_major=2081`；',
        '- [ ] 服务元数据/免责声明含 `© OpenStreetMap contributors (ODbL 1.0)` 署名；',
        '- [ ] 无管理口令、无内网敏感地址写入报告或截图。',
        '',
        '## 6. 本机未实跑声明',
        '',
        '- 本机无 Docker、无 GeoServer；`outputs/` 中没有任何 WMS 返回图片、Capabilities XML 或 WFS GeoJSON；`outputs/sld_style_preview.png` 为 Python 本地等效预览，不是 GeoServer 出图。',
        '- `outputs/wms_wfs_requests.md` 中的请求为可复制命令与预期，不代表已执行成功。',
        '- 失败案例（轴序写反、图层名大小写）需在预演环境实际触发后记录，本清单不预填实测结论。',
    ]) + '\n')

    du.write_text(OUT / 'wms_wfs_requests.md', '\n'.join([
        '# WMS / WFS / Capabilities 请求清单（1-11，预演环境命令，未在本机实跑）',
        '',
        '> 以下均假设 GeoServer 在 `http://localhost:8080/geoserver`，Workspace `chengdu`。执行前请按实际端口/路径调整；本机未运行 GeoServer。',
        '',
        '## 1. WMS GetMap（步骤 6）',
        '',
        '```powershell',
        '# WMS 1.3.0 + EPSG:4326：BBOX 轴序为 minLat,minLon,maxLat,maxLon',
        "curl.exe -s -o outputs/parks.png \"http://localhost:8080/geoserver/chengdu/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=chengdu:parks&STYLES=&CRS=EPSG:4326&BBOX=30.59,103.97,30.76,104.14&WIDTH=800&HEIGHT=600&FORMAT=image/png\"",
        '```',
        '',
        '- 预期（未实测）：`outputs/parks.png` 为非空 PNG，橙色公园；若用默认样式则非橙色，需先绑定 `parks_sld` 或 `STYLES=parks_sld`。',
        '- 失败案例（待预演实跑记录）：把 BBOX 写成 `103.97,30.59,104.14,30.76`（轴序写反），WMS 1.3.0 + EPSG:4326 下通常返回空白图或异常；记录实际返回。',
        '',
        '## 2. Capabilities（步骤 7）',
        '',
        '```powershell',
        'curl.exe -s -o outputs/wms_cap.xml "http://localhost:8080/geoserver/chengdu/wms?SERVICE=WMS&REQUEST=GetCapabilities"',
        'curl.exe -s -o outputs/wfs_cap.xml "http://localhost:8080/geoserver/chengdu/wfs?SERVICE=WFS&REQUEST=GetCapabilities"',
        'Select-String -Path outputs/wms_cap.xml -Pattern "chengdu:parks"',
        'Select-String -Path outputs/wfs_cap.xml -Pattern "chengdu:parks"',
        '```',
        '',
        '## 3. WFS GetFeature（步骤 7）',
        '',
        '```powershell',
        'curl.exe -s -o outputs/parks_wfs.geojson "http://localhost:8080/geoserver/chengdu/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=chengdu:parks&outputFormat=application/json&srsName=EPSG:4326"',
        'python -c "import json; d=json.load(open(\'outputs/parks_wfs.geojson\', encoding=\'utf-8\')); print(\'features=\', len(d[\'features\']))"',
        '```',
        '',
        '- 预期（未实测）：`features= 352`；`roads_major` 同理应为 2081。',
        '- 若服务不允许跨域，浏览器端 WFS 需配置 CORS 或走同源代理（与 1-12 步骤 4 呼应）。',
    ]) + '\n')

    log(f'完成，耗时 {time.time() - t0:.2f}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())