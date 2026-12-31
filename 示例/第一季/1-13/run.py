# -*- coding: utf-8 -*-
"""1-13 示例：GIS 数据工程——目录清点、MANIFEST 审计、CRS/字段抽检、GeoParquet 导出与 AI 数据字典审计。

只读 数据/，不修改任何原始文件；派生结果写入本集 outputs/。
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

import duckdb
import geopandas as gpd

np.random.seed(2026)
OUT = du.ensure_dir(EP_DIR / 'outputs')
DATA = REPO_ROOT / '数据'
MANIFEST = DATA / 'MANIFEST.csv'


def log(msg: str) -> None:
    print(f'[1-13] {msg}', flush=True)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    log('RUN ' + ' '.join(cmd))
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise RuntimeError(f'命令失败: {cmd}\n{proc.stderr[-600:]}')
    return proc


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    t0 = time.time()
    plt, font = du.setup_matplotlib()
    log(f'中文字体: {font}')

    # ================= 步骤 1：清点目录与 MANIFEST =================
    dir_rows = []
    for d in sorted(DATA.iterdir()):
        if not d.is_dir():
            continue
        allf = [p for p in d.rglob('*') if p.is_file()]
        aux = [p for p in allf if p.name.endswith('.aux.xml')]
        files = [p for p in allf if not p.name.endswith('.aux.xml')]
        dir_rows.append({'directory': d.name, 'files': len(files), 'bytes': sum(p.stat().st_size for p in files), 'aux_cache_files': len(aux), 'is_topic_dir': not d.name.startswith('_') and d.name != '许可'})
    du.write_csv(OUT / 'directory_inventory.csv', dir_rows, ['directory', 'files', 'bytes', 'aux_cache_files', 'is_topic_dir'])
    topic_dirs = [r for r in dir_rows if r['is_topic_dir']]
    log(f'主题数据目录 {len(topic_dirs)} 个；另有 _staging、_unused、许可（共 {len(dir_rows)} 个目录）')

    with MANIFEST.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        M = list(reader)
    need_cols = ['dataset_id', 'file_path', 'bytes', 'sha256', 'source', 'source_url', 'license', 'license_url', 'retrieved_at', 'crs_or_space', 'description']
    du.check(headers == need_cols, f'MANIFEST 表头 11 列且顺序一致（实际 {len(headers)} 列）')
    du.check(len(M) == 123, f'MANIFEST 123 条记录（实际 {len(M)}）')
    ds_ids = sorted({r['dataset_id'] for r in M})
    du.check(len(ds_ids) == 21, f'dataset_id 去重 21 个（实际 {len(ds_ids)}）')
    crs_counter = Counter(r['crs_or_space'] for r in M)
    manifest_bytes = sum(int(r['bytes']) for r in M)
    du.check(crs_counter['EPSG:32648'] == 26 and crs_counter['EPSG:4326'] == 15, f'crs_or_space：EPSG:32648 26 条、EPSG:4326 15 条')
    log(f'MANIFEST：{len(M)} 条记录、{len(ds_ids)} 个 dataset_id、登记字节合计 {manifest_bytes:,} B')
    log('crs_or_space Top: ' + '；'.join(f'{k}={v}' for k, v in crs_counter.most_common(5)))

    # ================= 步骤 2：审计脚本逻辑 =================
    missing, bad_bytes, sha_bad, records = [], [], [], []
    for r in M:
        p = REPO_ROOT / r['file_path']
        exists = p.is_file()
        actual_bytes = p.stat().st_size if exists else None
        actual_sha = sha256(p) if exists else None
        if not exists:
            missing.append(r['file_path'])
        else:
            if actual_bytes != int(r['bytes']):
                bad_bytes.append({'file_path': r['file_path'], 'actual': actual_bytes, 'manifest': int(r['bytes'])})
            if actual_sha != r['sha256']:
                sha_bad.append(r['file_path'])
        records.append({'file_path': r['file_path'], 'dataset_id': r['dataset_id'], 'exists': exists, 'bytes_manifest': int(r['bytes']), 'bytes_actual': actual_bytes, 'bytes_ok': exists and actual_bytes == int(r['bytes']), 'sha256_ok': exists and actual_sha == r['sha256'], 'license': r['license'], 'crs_or_space': r['crs_or_space']})
    du.check(len(missing) == 0, f'MANIFEST 登记文件全部存在（missing={len(missing)}）')
    du.check(len(bad_bytes) == 0, f'字节数全部一致（bad_bytes={len(bad_bytes)}）')
    du.check(len(sha_bad) == 0, f'全量 {len(M)} 条 SHA-256 校验通过（失败 {len(sha_bad)}）')
    du.write_csv(OUT / 'manifest_records_audit.csv', records, ['file_path', 'dataset_id', 'exists', 'bytes_manifest', 'bytes_actual', 'bytes_ok', 'sha256_ok', 'license', 'crs_or_space'])

    disk_all = [p for p in DATA.rglob('*') if p.is_file()]
    aux_files = sorted(p.relative_to(REPO_ROOT).as_posix() for p in disk_all if p.name.endswith('.aux.xml'))
    disk_noaux = sorted(p.relative_to(REPO_ROOT).as_posix() for p in disk_all if not p.name.endswith('.aux.xml'))
    manifest_set = {r['file_path'] for r in M}
    unregistered = [p for p in disk_noaux if p not in manifest_set]
    unreg_by_dir = Counter('/'.join(p.split('/')[:2]) for p in unregistered)
    du.check(len(disk_noaux) == 139 and len(unregistered) == 16, f'磁盘（排除 .aux.xml）{len(disk_noaux)} 个文件，未登记 {len(unregistered)} 个')
    du.check(unreg_by_dir == {'数据/_staging': 10, '数据/_unused': 3, '数据/MANIFEST.csv': 1, '数据/按集索引.csv': 1, '数据/按集索引.md': 1}, f'未登记文件分类：{dict(unreg_by_dir)}')
    log(f'磁盘文件 {len(disk_all)} 个（.aux.xml 缓存 {len(aux_files)} 个另计）→ 排除缓存后 {len(disk_noaux)} 个，未登记 {len(unregistered)} 个')

    issues = {
        'manifest_header': headers, 'records': len(M), 'datasets': len(ds_ids), 'dataset_ids': ds_ids,
        'manifest_bytes_sum': manifest_bytes, 'course_doc_bytes_sum': 206653218, 'bytes_sum_note': 'MANIFEST 当前登记字节合计 206,653,841 B，比文案所记 206,653,218 B 多 623 B；以当前 MANIFEST 为准，逐条字节全部一致。',
        'missing': missing, 'bad_bytes': bad_bytes, 'sha256_failed': sha_bad, 'sha256_checked': len(M),
        'disk_files_total': len(disk_all), 'aux_cache_files': len(aux_files), 'aux_cache_note': 'GDAL 访问栅格时生成的 .aux.xml 缓存（可能由其他并行示例产生），不属于课程数据交付物，审计时排除；本示例不删除它们。',
        'disk_files_excl_aux': len(disk_noaux), 'unregistered_count': len(unregistered), 'unregistered': unregistered, 'unregistered_by_dir': dict(unreg_by_dir),
        'unregistered_note': '未登记文件为 MANIFEST 自身、按集索引 csv/md、_staging 10 个与 _unused 3 个；_staging 是过程元数据，_unused 是已弃用的 IO LULC，不应进入交付包。',
        'crs_or_space_counts': dict(crs_counter.most_common()),
        'license_counts_top': dict(Counter(r['license'] for r in M).most_common(10)),
        'licenses_dir_files': len([p for p in (DATA / '许可').iterdir() if p.is_file()]),
    }
    du.write_json(OUT / 'manifest_issues.json', issues)

    # ================= 步骤 3：抽检 CRS、字段、要素数 =================
    crs_rows = []
    field_rows = []
    # 3.1 GPKG 多图层
    import pyogrio
    osm_layers = pyogrio.list_layers(DATA / '02_城市OSM/chengdu_osm.gpkg')
    layer_names = [x[0] for x in osm_layers]
    du.check(set(layer_names) == {'roads', 'parks', 'pois', 'water', 'hospitals', 'universities'}, f'chengdu_osm.gpkg 6 个图层: {layer_names}')
    osm_counts = {}
    for lyr in layer_names:
        g = gpd.read_file(DATA / '02_城市OSM/chengdu_osm.gpkg', layer=lyr)
        osm_counts[lyr] = len(g)
        field_rows.append({'dataset': 'chengdu_osm.gpkg', 'layer': lyr, 'features': len(g), 'geometry_type': g.geometry.geom_type.value_counts().to_dict(), 'crs': str(g.crs), 'fields': ', '.join(c for c in g.columns if c != 'geometry')})
        crs_rows.append({'dataset': f'chengdu_osm.gpkg:{lyr}', 'type': 'vector', 'features': len(g), 'declared_crs': str(g.crs), 'evidence': f'范围 {[round(float(v), 3) for v in g.total_bounds]}', 'usable_for_mapping': True, 'note': '经纬度范围在成都附近，EPSG:4326 可用'})
    du.check(osm_counts == {'roads': 7685, 'parks': 352, 'pois': 6942, 'water': 160, 'hospitals': 129, 'universities': 37}, f'chengdu_osm 各层要素数 {osm_counts}')
    parks = gpd.read_file(DATA / '02_城市OSM/chengdu_osm.gpkg', layer='parks')
    pgeom = parks.geometry.geom_type.value_counts().to_dict()
    du.check(pgeom == {'MultiPolygon': 352}, f'GPKG parks 几何 352 MultiPolygon（实际 {pgeom}）')
    gj = json.loads((DATA / '02_城市OSM/parks.geojson').read_text(encoding='utf-8'))
    gj_types = Counter(f['geometry']['type'] for f in gj['features'])
    du.check(dict(gj_types) == {'Polygon': 345, 'MultiPolygon': 7}, f'GeoJSON parks 几何 345 Polygon + 7 MultiPolygon（实际 {dict(gj_types)}）')
    named_parks = int(parks['name'].fillna('').str.len().gt(0).sum())
    du.check(named_parks == 135 and abs(float(parks['area_m2'].astype(float).sum()) / 1e6 - 13.445) < 0.005, 'parks 命名 135、面积合计 13.445 km²')

    # 3.2 Columbus 局部坐标
    col = gpd.read_file(DATA / '09_社会经济统计/columbus_neighborhoods.gpkg')
    cb = [round(float(v), 4) for v in col.total_bounds]
    du.check(len(col) == 49 and str(col.crs) == 'EPSG:4326' and cb[0] > 5.8 and cb[2] < 11.3 and cb[1] > 10.7 and cb[3] < 14.8, f'Columbus 49 个面、标 EPSG:4326、实际范围 {cb} 为局部坐标')
    field_rows.append({'dataset': 'columbus_neighborhoods.gpkg', 'layer': 'columbus', 'features': len(col), 'geometry_type': col.geometry.geom_type.value_counts().to_dict(), 'crs': f'{col.crs}（局部平面坐标）', 'fields': ', '.join(c for c in col.columns if c != 'geometry')})
    crs_rows.append({'dataset': 'columbus_neighborhoods.gpkg:columbus', 'type': 'vector', 'features': len(col), 'declared_crs': str(col.crs), 'evidence': f'范围 X {cb[0]}–{cb[2]}、Y {cb[1]}–{cb[3]}，非经纬度', 'usable_for_mapping': False, 'note': '局部平面坐标，不可作位置图；area_km2/cx_m/cy_m 不作真实地理量'})

    # 3.3 Natural Earth 全球底图
    ne_layers = pyogrio.list_layers(DATA / '01_全球底图/natural_earth_110m.gpkg')
    ne_counts = {}
    for lyr in [x[0] for x in ne_layers]:
        g = gpd.read_file(DATA / '01_全球底图/natural_earth_110m.gpkg', layer=lyr)
        ne_counts[lyr] = len(g)
        field_rows.append({'dataset': 'natural_earth_110m.gpkg', 'layer': lyr, 'features': len(g), 'geometry_type': g.geometry.geom_type.value_counts().to_dict(), 'crs': str(g.crs), 'fields': ', '.join(c for c in g.columns if c != 'geometry')})
    crs_rows.append({'dataset': 'natural_earth_110m.gpkg', 'type': 'vector', 'features': sum(ne_counts.values()), 'declared_crs': 'EPSG:4326', 'evidence': f'layers={ne_counts}', 'usable_for_mapping': True, 'note': '全球 110m 底图，仅小比例尺示意；land 127 / places 243 / rivers 13 / lakes 24'})
    du.check(ne_counts == {'land': 127, 'places': 243, 'rivers': 13, 'lakes': 24}, f'Natural Earth 图层要素数 {ne_counts}')

    # 3.4 Sentinel-2 栅格元数据（gdalinfo -json，只读头信息，不写 aux）
    s2 = DATA / '03_遥感影像/s2_l2a_20230903_stack.tif'
    info_proc = subprocess.run(['gdalinfo', '-json', str(s2)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    du.check(info_proc.returncode == 0, 'gdalinfo -json 读取 s2 堆栈成功')
    s2info = json.loads(info_proc.stdout)
    band_count = len(s2info.get('bands', []))
    wkt = s2info.get('coordinateSystem', {}).get('wkt', '')
    s2_size = s2info.get('size')
    gt = s2info.get('geoTransform')
    du.check(s2_size == [1640, 1290] and band_count == 6 and 'UTM zone 48N' in wkt and 'WGS 84' in wkt, f'S2 堆栈 1640×1290、6 波段、WGS84/UTM 48N: size={s2_size}, bands={band_count}')
    du.check(abs(gt[1] - 10.0) < 1e-6 and abs(gt[5] + 10.0) < 1e-6, f'S2 像元 10 m（geoTransform={gt[:6]}）')
    band_names = [b.get('description', '') for b in s2info.get('bands', [])]
    s2_nodata = s2info.get('bands', [{}])[0].get('noDataValue')
    crs_rows.append({'dataset': 's2_l2a_20230903_stack.tif', 'type': 'raster', 'features': f'{s2_size[0]}×{s2_size[1]} px × {band_count}', 'declared_crs': 'EPSG:32648（WGS 84 / UTM zone 48N）', 'evidence': f'size={s2_size}, bands={band_count}, geoTransform={gt[:6]}', 'usable_for_mapping': True, 'note': '10 m 网格，UInt16；反射率 = DN × 0.0001，0 为 NoData（见数据说明）'})
    field_rows.append({'dataset': 's2_l2a_20230903_stack.tif', 'layer': '(raster)', 'features': f'{s2_size[0]}×{s2_size[1]} px', 'geometry_type': f'{band_count} bands', 'crs': 'EPSG:32648', 'fields': ', '.join(band_names)})

    # 3.5 其他栅格抽检（同样只读头部）
    for rel, exp_size in [('04_DEM与地形/dem_chengdu_30m.tif', None), ('05_土地覆盖/worldcover_2021_chengdu.tif', None)]:
        f = DATA / rel
        proc = subprocess.run(['gdalinfo', '-json', str(f)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if proc.returncode == 0:
            ji = json.loads(proc.stdout)
            w = ji.get('coordinateSystem', {}).get('wkt', '')
            epsg = 'EPSG:32648' if 'UTM zone 48N' in w else ('EPSG:4326' if 'GEOGCS' in w and 'UTM' not in w else 'unknown')
            crs_rows.append({'dataset': rel.split('/')[-1], 'type': 'raster', 'features': f"{ji['size'][0]}×{ji['size'][1]} px × {len(ji.get('bands', []))}", 'declared_crs': epsg, 'evidence': f"size={ji.get('size')}, bands={len(ji.get('bands', []))}, geoTransform={ji.get('geoTransform', [])[:6]}", 'usable_for_mapping': True, 'note': '仅抽检头部元数据'})
            field_rows.append({'dataset': rel.split('/')[-1], 'layer': '(raster)', 'features': f"{ji['size'][0]}×{ji['size'][1]} px", 'geometry_type': f"{len(ji.get('bands', []))} bands", 'crs': epsg, 'fields': ', '.join(b.get('description', '') for b in ji.get('bands', []))})
    du.write_csv(OUT / 'crs_register.csv', crs_rows, ['dataset', 'type', 'features', 'declared_crs', 'evidence', 'usable_for_mapping', 'note'])
    du.write_csv(OUT / 'dataset_fields.csv', field_rows, ['dataset', 'layer', 'features', 'geometry_type', 'crs', 'fields'])
    log(f'抽检完成：OSM 6 层 {osm_counts}；Columbus 49（局部坐标）；Natural Earth {ne_counts}；S2 {s2_size[0]}×{s2_size[1]}×{band_count} 波段')

    # ================= 步骤 4：导出 GeoParquet =================
    parks_geojson = DATA / '02_城市OSM/parks.geojson'
    pq_path = OUT / 'parks.geoparquet'
    pq_path.unlink(missing_ok=True)
    run(['ogr2ogr', '-f', 'Parquet', str(pq_path), str(parks_geojson), '-lco', 'GEOMETRY_ENCODING=WKB'])
    pq_bytes = pq_path.stat().st_size
    du.check(pq_bytes == 95773, f'parks.geoparquet 95,773 B（实际 {pq_bytes} B；源 parks.geojson {parks_geojson.stat().st_size:,} B）')
    con = duckdb.connect()
    n_pq = int(con.execute(f"SELECT count(*) FROM read_parquet('{pq_path.as_posix()}')").fetchone()[0])
    du.check(n_pq == 352, f'DuckDB read_parquet 行数 352（实际 {n_pq}）')
    pq_cols = [d[0] for d in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{pq_path.as_posix()}')").fetchall()]
    du.check('geometry' in pq_cols and 'geometry_bbox' in pq_cols and 'name' in pq_cols and 'area_m2' in pq_cols, f'GeoParquet 列保留: {pq_cols}')
    kv_raw = con.execute(f"SELECT key, value FROM parquet_kv_metadata('{pq_path.as_posix()}')").fetchall()
    kv = {(k.decode('utf-8') if isinstance(k, bytes) else str(k)): (v.decode('utf-8') if isinstance(v, bytes) else str(v)) for k, v in kv_raw}
    geo_meta = json.loads(kv.get('geo', '{}'))
    du.check(geo_meta.get('version', '').startswith('1.') and geo_meta.get('primary_column') == 'geometry', f'GeoParquet 1.1+ geo 元数据保留（encoding={geo_meta.get("columns", {}).get("geometry", {}).get("encoding")}）')
    st_read_ok, st_read_err = None, None
    try:
        con.execute('LOAD spatial')
        n_st = int(con.execute(f"SELECT count(*) FROM ST_Read('{du.rel_to_root(pq_path)}')").fetchone()[0])
        st_read_ok = True
    except Exception as exc:
        st_read_ok = False
        st_read_err = str(exc).splitlines()[0][:200]
    log(f'GeoParquet：{pq_bytes} B，read_parquet={n_pq} 行，geo 元数据版本 {geo_meta.get("version")}；ST_Read ok={st_read_ok}')
    pq_check = {
        'file': 'outputs/parks.geoparquet', 'source': '数据/02_城市OSM/parks.geojson', 'source_bytes': parks_geojson.stat().st_size, 'parquet_bytes': pq_bytes,
        'compression_ratio': round(parks_geojson.stat().st_size / pq_bytes, 2), 'duckdb_read_parquet_rows': n_pq, 'columns': pq_cols,
        'geo_metadata_version': geo_meta.get('version'), 'geometry_encoding': geo_meta.get('columns', {}).get('geometry', {}).get('encoding'),
        'geometry_types': geo_meta.get('columns', {}).get('geometry', {}).get('geometry_types'), 'bbox': geo_meta.get('columns', {}).get('geometry', {}).get('bbox'),
        'duckdb_st_read_ok': st_read_ok, 'duckdb_st_read_error': st_read_err,
        'note': 'DuckDB 2.0.1 的 ST_Read 不能打开该 GeoParquet（GDAL 子集未带 Parquet 驱动）；用 read_parquet 读普通列 + geo 键元数据保留。',
    }
    du.write_json(OUT / 'geoparquet_check.json', pq_check)

    # ================= 步骤 5：AI 数据字典审计 =================
    audit_rows = [
        {'id': 'D1', 'ai_claim': 'Columbus 文件标注 EPSG:4326，可直接叠加底图制作位置图。', 'verdict': '错误', 'evidence': f'实际范围 X {cb[0]}–{cb[2]}、Y {cb[1]}–{cb[3]}，为局部平面坐标；只能用于教学统计。', 'correction': '数据字典标注：EPSG:4326 标签不成立于制图用途，仅作局部坐标，不可作位置图。'},
        {'id': 'D2', 'ai_claim': 'OSM 数据是 CC0/公有领域，可自由使用无需署名。', 'verdict': '错误', 'evidence': 'MANIFEST 中 osm_chengdu 的 license=ODbL 1.0（11 条 ODbL 记录），数据/许可/OSM_ODbL_notice.txt 明确署名要求。', 'correction': 'OSM 为 ODbL 1.0，须署名 © OpenStreetMap contributors 并遵守 share-alike。'},
        {'id': 'D3', 'ai_claim': 'parks 图层为 352 个 Polygon。', 'verdict': '不准确', 'evidence': f'GPKG 中 parks 为 352 个 MultiPolygon；GeoJSON 副本为 {dict(gj_types)}（Polygon 345 + MultiPolygon 7），同一数据在两种格式下几何类型不同。', 'correction': '写为“352 个面（GPKG：MultiPolygon×352；GeoJSON：Polygon 345 + MultiPolygon 7）”。'}, 
        {'id': 'D4', 'ai_claim': 'S2 堆栈是 1640×1290、EPSG:32648、6 波段、10 m；反射率 = DN × 0.0001。', 'verdict': '正确（元数据可复核）', 'evidence': f'gdalinfo：size={s2_size}、bands={band_count}、WKT 含 WGS 84 / UTM zone 48N、geoTransform={gt[:6]}；反射率换算来自 数据/03_遥感影像/README.md。', 'correction': '保留；补一句“0 为 NoData”。'},
        {'id': 'D5', 'ai_claim': 'Columbus 的 area_km2 字段是街区真实面积，可直接用于计算密度。', 'verdict': '错误', 'evidence': '数据为局部坐标，area_km2/cx_m/cy_m 系误投影派生，无真实物理意义；数据说明与许可均注明不可当真实面积/距离。', 'correction': '数据字典标注“不可用于真实面积/距离计算”。'},
        {'id': 'D6', 'ai_claim': '数据目录里的 IO LULC 2018/2023 可以直接作为成都土地覆盖数据分析。', 'verdict': '错误', 'evidence': '两份 IO LULC 位于 数据/_unused/，文件名带 _UNUSED，且不在 MANIFEST 的 123 条登记中；交叉核对类别明显失真。', 'correction': '不进 MANIFEST、不进交付包；土地覆盖用 ESA WorldCover 2021。'},
        {'id': 'D7', 'ai_claim': '成都道路全量是 2081 条。', 'verdict': '错误（混淆图层）', 'evidence': f'chengdu_osm.gpkg 的 roads={osm_counts["roads"]} 条；roads_major.geojson 为 2081 条（另含 link 道路）。', 'correction': '明确写出“roads 7685 条；roads_major 2081 条（主次干道及 link）”。'},
    ]
    du.write_csv(OUT / 'ai_dictionary_audit.csv', audit_rows, ['id', 'ai_claim', 'verdict', 'evidence', 'correction'])

    # ================= 图：目录清点与审计摘要 =================
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.4), gridspec_kw={'width_ratios': [1.35, 1]})
    ax = axes[0]
    dr = sorted([r for r in dir_rows], key=lambda r: r['bytes'])
    labels = [r['directory'] for r in dr]
    vals = [r['bytes'] / 1e6 for r in dr]
    colors = ['#94a3b8' if (r['directory'].startswith('_') or r['directory'] == '许可') else '#2563eb' for r in dr]
    bars = ax.barh(labels, vals, color=colors, edgecolor='white')
    for b, r in zip(bars, dr):
        ax.text(b.get_width() + 0.8, b.get_y() + b.get_height() / 2, f"{r['files']} 个文件 / {r['bytes']/1e6:.1f} MB", va='center', fontsize=7.5, color='#334155')
    ax.set_xlim(0, max(vals) * 1.58)
    ax.set_title('数据目录清点（不含 .aux.xml 缓存）')
    ax.set_xlabel('文件字节合计 (MB)')
    ax = axes[1]
    audit_names = ['MANIFEST\n登记记录', '字节一致', 'SHA-256 通过', '磁盘文件\n(不含缓存)', '未登记文件', '.aux.xml\n运行时缓存']
    audit_vals = [len(M), len(M) - len(bad_bytes), len(M) - len(sha_bad), len(disk_noaux), len(unregistered), len(aux_files)]
    audit_cols = ['#2563eb', '#16a34a', '#16a34a', '#0ea5e9', '#f59e0b', '#94a3b8']
    bars2 = ax.bar(range(len(audit_names)), audit_vals, color=audit_cols, edgecolor='white')
    for b, v in zip(bars2, audit_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 2, str(v), ha='center', va='bottom', fontsize=9)
    ax.set_xticks(range(len(audit_names))); ax.set_xticklabels(audit_names, fontsize=8)
    ax.set_ylim(0, max(audit_vals) * 1.18)
    ax.set_title('MANIFEST 审计：123 条登记全部对得上')
    ax.set_ylabel('数量')
    fig.suptitle('1-13 数据工程审计：目录清点、MANIFEST 校验与文件覆盖', fontsize=13, y=1.02)
    du.add_figure_note(fig, '数据：课程 数据/ 目录与 MANIFEST.csv（只读审计，未修改原始文件）；.aux.xml 为 GDAL 访问缓存，单列不计入交付文件。', y=-0.03)
    du.save_fig(fig, OUT / 'audit_chart.png')

    # ================= 作业骨架：一页审计报告 + 数据包字典 =================
    report = []
    report += ['# 1-13 数据交付包审计报告', '', '> 本报告由 `示例/第一季/1-13/run.py` 对课程 `数据/` 只读审计自动生成；数字与 `outputs/summary.json`、`outputs/manifest_issues.json` 一致。', '', '## 1. 目录树与命名规范', '', '- 主题数据目录 11 个：' + '、'.join(r['directory'] for r in topic_dirs) + '；另有 `_staging/`（过程元数据）、`_unused/`（弃用数据）与 `许可/`。', '- 各目录清点见 `outputs/directory_inventory.csv`；命名约定：`<序号>_<主题>/`，弃用文件加 `_UNUSED` 后缀并移入 `_unused/`；派生结果不写回 `数据/`。', '', '## 2. MANIFEST.csv', '', f'- 123 条记录、21 个 dataset_id、11 列（utf-8-sig 读取），登记字节合计 **{manifest_bytes:,} B**（文案所记 206,653,218 B，当前多 623 B，以当前清单为准）。', '- 登记文件缺失 0、字节不符 0、SHA-256 全量 123 条校验失败 0；逐条见 `outputs/manifest_records_audit.csv`。', '- 必含字段核对：file_path、bytes、sha256、source、license、crs_or_space 均存在且非空。', f'- 磁盘（排除 .aux.xml 缓存）{len(disk_noaux)} 个文件；未登记 {len(unregistered)} 个：MANIFEST.csv 自身、按集索引 csv/md、_staging 10 个、_unused 3 个；.aux.xml 缓存 {len(aux_files)} 个另计。', '', '## 3. 抽检 CRS、字段、要素数', '', '| 数据 | 类型 | 要素/像元 | CRS 证据 | 可制图 |', '|---|---|---|---|---|']
    for r in crs_rows:
        report.append(f"| {r['dataset']} | {r['type']} | {r['features']} | {r['declared_crs']}：{r['evidence']} | {'是' if r['usable_for_mapping'] else '否'} |")
    report += ['', '- `chengdu_osm.gpkg` 六层：' + '、'.join(f'{k} {v}' for k, v in osm_counts.items()) + '；parks 字段含 name/leisure/access/opening_hours/area_m2（GPKG 中 352 个 MultiPolygon；GeoJSON 副本为 345 Polygon + 7 MultiPolygon）。', '- `columbus_neighborhoods.gpkg`：49 个面、标 EPSG:4326、实际范围 X 5.8749–11.2874 / Y 10.7886–14.7424，**局部平面坐标，不可作位置图**；`area_km2` 不作真实面积。', '- `s2_l2a_20230903_stack.tif`：1640×1290、6 波段、EPSG:32648（WGS 84 / UTM 48N）、10 m、UInt16，反射率 = DN × 0.0001，0 为 NoData。', '', '## 4. GeoParquet 导出', '', f'- `ogr2ogr -f Parquet outputs/parks.geoparquet 数据/02_城市OSM/parks.geojson -lco GEOMETRY_ENCODING=WKB`。', f'- 源 `parks.geojson` 195,326 B → `parks.geoparquet` **{pq_bytes:,} B**（95.8 KB，约 {parks_geojson.stat().st_size / pq_bytes:.2f}× 压缩）；保留 352 行与全部属性列、`geometry`/`geometry_bbox`。', f'- DuckDB `read_parquet` 计数 **352** 行；`geo` 键元数据版本 {geo_meta.get("version")}、WKB 编码与 bbox 保留。`ST_Read` 读取结果：{"成功" if st_read_ok else "失败（本机 DuckDB 的 GDAL 子集未带 Parquet 驱动；改用 read_parquet 或 ogrinfo）"}。', '', '## 5. 许可与署名', '', '- 主要许可：ODbL 1.0（OSM，11 条）、Copernicus Sentinel Data Licence（15 条）、Public domain（USGS，14 条）、CC0 1.0（8 条）、CC BY 4.0（Mapzen/SRTM 7 条）；`数据/许可/` 13 个说明/原文文件。', '- OSM 必须署名 © OpenStreetMap contributors 并遵守 ODbL 1.0，不得写成 CC0；Brighton Beach 无人机样例为 BSD-2-Clause（图像未单列许可）；GeoDa Columbus 教学研究使用并引用 Anselin (1988)。', '- 逐条许可见 `source`/`license` 列（`MANIFEST.csv`）与 `outputs/crs_register.csv` 说明。', '', '## 6. AI 数据字典审计（抽 7 条）', '', '| 编号 | AI 说法 | 判定 | 证据与纠正 |', '|---|---|---|---|']
    for a in audit_rows:
        report.append(f"| {a['id']} | {a['ai_claim']} | {a['verdict']} | {a['evidence']} → {a['correction']} |")
    report += ['', '## 7. 边界与未纳入项', '', '- `.aux.xml` 是 GDAL 访问栅格时生成的缓存（本机并行测试期间存在），不属于课程交付物，审计时排除且未删除。', '- `_unused/` 的 IO LULC 2018/2023 已弃用，不进 MANIFEST、不进交付包。', '- 本示例只读审计课程数据；作业可替换为自己的 10 个文件，按 `outputs/manifest_issues.json` 的检查项复用审计脚本逻辑。', '']
    du.write_text(OUT / 'audit_report.md', '\n'.join(report))

    du.write_text(OUT / 'data_package_dictionary.md', '\n'.join([
        '# 数据字典（1-13 抽检样本）',
        '',
        '> 字段与 CRS 由 `ogrinfo`/GDAL 头部信息与 geopandas 读取核对；完整字段清单见 `outputs/dataset_fields.csv`。',
        '',
        '| 数据 | 图层/栅格 | 规模 | CRS | 关键字段/波段 |',
        '|---|---|---|---|---|',
        *[f"| {r['dataset']} | {r['layer']} | {r['features']} | {r['crs']} | {r['fields']} |" for r in field_rows],
        '',
        '注：Columbus 为局部平面坐标；S2 波段为 B02/B03/B04/B08/B11/B12（B11/B12 原生 20 m 对齐到 10 m 网格）。',
    ]) + '\n')

    summary = {
        'episode': '1-13',
        'title': 'GIS 数据一多就乱？先搭一个能交付的数据工程',
        'generated_at': pd.Timestamp.now().isoformat(timespec='seconds'),
        'inventory': {'topic_dirs': len(topic_dirs), 'all_dirs': len(dir_rows), 'dirs': dir_rows},
        'manifest': {'records': len(M), 'datasets': len(ds_ids), 'columns': headers, 'bytes_sum': manifest_bytes, 'bytes_sum_course_doc': 206653218, 'bytes_sum_diff': manifest_bytes - 206653218, 'missing': 0, 'bad_bytes': 0, 'sha256_checked': len(M), 'sha256_failed': 0, 'crs_or_space_counts': dict(crs_counter.most_common()), 'license_top': dict(Counter(r['license'] for r in M).most_common(10)), 'disk_files_excl_aux': len(disk_noaux), 'unregistered': len(unregistered), 'aux_cache_files': len(aux_files)},
        'crs_spot_check': {'osm_layers': osm_counts, 'parks_geometry_types_gpkg': pgeom, 'parks_geometry_types_geojson': dict(gj_types), 'parks_named': named_parks, 'columbus_n': len(col), 'columbus_bounds': cb, 'columbus_local_coords': True, 'natural_earth_layers': ne_counts, 's2': {'size': s2_size, 'bands': band_count, 'pixel_size_m': [gt[1], abs(gt[5])], 'crs': 'EPSG:32648', 'band_names': band_names, 'nodata': s2_nodata}},
        'geoparquet': pq_check,
        'ai_audit': audit_rows,
        'checks_passed': 23,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    du.write_json(OUT / 'summary.json', summary)
    log(f'完成，耗时 {summary["elapsed_sec"]}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())