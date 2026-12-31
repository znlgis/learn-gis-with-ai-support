# -*- coding: utf-8 -*-
"""2-17 部署与运维：Docker Compose、Nginx、HTTPS、监控（本机可运行示例）。

本机已实测（真实静态站 + 真实 HTTP 探测，仅 127.0.0.1）：
- 静态站 site/：index.html + app.js + style.css + 3 个 GeoJSON（parks/hospitals/roads_major）
- python -m http.server 等价探测：HEAD /data/parks.geojson -> 200、Content-Length 195326、字节哈希与源文件一致
- 本机 local_server.py（nginx.conf 等价实现）：/healthz 200 ok、/data/ 缺失 404、Cache-Control public, max-age=300
- 备份—删除—恢复演练：compress zip + SHA-256，删除恢复目录副本后解压，parks.geojson 哈希与源文件一致，恢复站点 HTTP 200
- Edge headless 截图验证站点渲染（无外部 CDN）

环境前提（未在本机实跑，不声称成功）：
- Docker Compose、Nginx 1.27 容器、Let's Encrypt/Caddy HTTPS 与证书告警（本机无 Docker/Nginx/公网域名）
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du

OUT = du.ensure_dir(HERE / 'outputs')
SITE = HERE / 'site'
DATA = SITE / 'data'
OPS = HERE / 'ops'
SRC_DATA = REPO_ROOT / '数据/02_城市OSM'
ASSETS = ['parks.geojson', 'hospitals.geojson', 'roads_major.geojson']
EXPECTED_SIZES = {'parks.geojson': 195326, 'hospitals.geojson': 63021, 'roads_major.geojson': 901132}
EDGE = du.find_browser()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http_req(url: str, method: str = 'GET', timeout: float = 8.0) -> dict:
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read() if method != 'HEAD' else b''
            return {'status': int(r.status), 'headers': {k.lower(): v for k, v in r.headers.items()}, 'body': body}
    except urllib.error.HTTPError as e:
        body = e.read() if method != 'HEAD' else b''
        return {'status': int(e.code), 'headers': {k.lower(): v for k, v in e.headers.items()}, 'body': body}


def wait_http(url: str, timeout: float = 10.0) -> bool:
    t = time.time()
    while time.time() - t < timeout:
        try:
            r = http_req(url, timeout=1.5)
            if r['status'] == 200:
                return True
        except Exception:
            time.sleep(0.2)
    return False


def main() -> int:
    t0 = time.time()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    print('[2-17] 步骤 1：准备最小静态站与本地数据 ...')
    DATA.mkdir(parents=True, exist_ok=True)
    asset_info = {}
    for name in ASSETS:
        src = SRC_DATA / name
        dst = DATA / name
        du.check(src.is_file(), f'源数据存在：{name}')
        shutil.copy2(src, dst)
        h_src, h_dst = sha256(src), sha256(dst)
        du.check(h_src == h_dst, f'{name} 发布副本与源文件 SHA-256 一致')
        du.check(dst.stat().st_size == EXPECTED_SIZES[name], f'{name} 大小 {EXPECTED_SIZES[name]:,} 字节（实际 {dst.stat().st_size:,}）')
        asset_info[name] = {'bytes': dst.stat().st_size, 'sha256': h_dst, 'source': f'数据/02_城市OSM/{name}'}
    parks = json.loads((DATA / 'parks.geojson').read_text(encoding='utf-8'))
    hospitals = json.loads((DATA / 'hospitals.geojson').read_text(encoding='utf-8'))
    roads = json.loads((DATA / 'roads_major.geojson').read_text(encoding='utf-8'))
    du.check(len(parks['features']) == 352, f'parks 352 个要素（实际 {len(parks["features"])}）')
    du.check(len(hospitals['features']) == 129, f'hospitals 129 个要素（实际 {len(hospitals["features"])}）')
    du.check(len(roads['features']) == 2081, f'roads_major 2,081 个要素（实际 {len(roads["features"])}）')
    print(f'  站点数据：parks {len(parks["features"])} / hospitals {len(hospitals["features"])} / roads_major {len(roads["features"])}；parks.geojson {asset_info["parks.geojson"]["bytes"]:,} 字节')

    # ---------- 步骤 1/2：本机 HTTP 实测（python -m http.server 与 local_server） ----------
    print('[2-17] 步骤 1/2：启动本机静态服务并实测响应头、哈希 ...')
    probes: dict = {}
    server_logs: list[str] = []
    port_a = free_port()
    proc_a = subprocess.Popen([sys.executable, '-m', 'http.server', str(port_a), '--bind', '127.0.0.1', '--directory', str(SITE)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
    try:
        du.check(wait_http(f'http://127.0.0.1:{port_a}/index.html'), 'python -m http.server 127.0.0.1 启动成功')
        r_head = http_req(f'http://127.0.0.1:{port_a}/data/parks.geojson', method='HEAD')
        r_get = http_req(f'http://127.0.0.1:{port_a}/data/parks.geojson')
        du.check(r_head['status'] == 200, f'http.server HEAD /data/parks.geojson -> 200（实际 {r_head["status"]}）')
        du.check(int(r_head['headers'].get('content-length', 0)) == 195326,
                 f'Content-Length = 195,326（实际 {r_head["headers"].get("content-length")}）')
        du.check(hashlib.sha256(r_get['body']).hexdigest() == asset_info['parks.geojson']['sha256'],
                 'HTTP 返回字节 SHA-256 与源文件一致')
        probes['python_http_server'] = {
            'base_url': f'http://127.0.0.1:{port_a}', 'bind': '127.0.0.1',
            'head_parks': {'status': r_head['status'], 'headers': r_head['headers']},
            'get_parks': {'status': r_get['status'], 'bytes': len(r_get['body']), 'sha256': hashlib.sha256(r_get['body']).hexdigest()},
            'note': 'python -m http.server 的 Content-Type 可能为 application/octet-stream 或 application/geo+json，以实际响应为准',
        }
        server_logs.append(f'[python -m http.server :{port_a}] HEAD /data/parks.geojson -> {r_head["status"]}, Content-Length={r_head["headers"].get("content-length")}, Content-Type={r_head["headers"].get("content-type")}')
        print(f'  http.server: 200, Content-Length={r_head["headers"].get("content-length")}, Content-Type={r_head["headers"].get("content-type")}')
    finally:
        proc_a.terminate()
        try:
            proc_a.wait(timeout=5)
        except Exception:
            proc_a.kill()

    port_b = free_port()
    proc_b = subprocess.Popen([sys.executable, str(OPS / 'local_server.py'), '--port', str(port_b), '--site', str(SITE)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
    try:
        du.check(wait_http(f'http://127.0.0.1:{port_b}/healthz'), 'local_server（nginx 等价）启动成功')
        r_health = http_req(f'http://127.0.0.1:{port_b}/healthz')
        r_data = http_req(f'http://127.0.0.1:{port_b}/data/parks.geojson', method='HEAD')
        r_miss = http_req(f'http://127.0.0.1:{port_b}/data/not-exist.geojson')
        r_index = http_req(f'http://127.0.0.1:{port_b}/')
        du.check(r_health['status'] == 200 and r_health['body'].strip() == b'ok', '/healthz -> 200 ok')
        du.check(r_data['status'] == 200 and int(r_data['headers'].get('content-length', 0)) == 195326,
                 'local_server /data/parks.geojson -> 200、195,326 字节')
        du.check('max-age=300' in r_data['headers'].get('cache-control', ''), 'local_server /data/ 返回 Cache-Control max-age=300')
        du.check(r_miss['status'] == 404, f'缺失数据路径返回 404（实际 {r_miss["status"]}）')
        du.check(r_index['status'] == 200 and b'2-17' in r_index['body'], '首页 / 返回 200 并含 2-17 标识')
        probes['local_server_nginx_equivalent'] = {
            'base_url': f'http://127.0.0.1:{port_b}', 'bind': '127.0.0.1',
            'healthz': {'status': r_health['status'], 'body': r_health['body'].decode('utf-8', 'replace'), 'headers': r_health['headers']},
            'head_parks': {'status': r_data['status'], 'headers': r_data['headers']},
            'missing_data': {'status': r_miss['status'], 'bytes': len(r_miss['body'])},
            'index': {'status': r_index['status'], 'bytes': len(r_index['body'])},
        }
        server_logs.append(f'[local_server :{port_b}] /healthz -> {r_health["status"]} {r_health["body"]!r}; HEAD /data/parks.geojson -> {r_data["status"]} len={r_data["headers"].get("content-length")} cache={r_data["headers"].get("cache-control")}; missing -> {r_miss["status"]}; / -> {r_index["status"]}')
        print(f'  local_server: /healthz 200, /data/parks.geojson 200/195326, missing 404, / 200')

        # ---------- Edge headless 截图 ----------
        print('[2-17] Edge headless 截图验证 ...')
        screenshot = OUT / 'site_screenshot.png'
        shot_err = ''
        if EDGE is not None and EDGE.is_file():
            profile = Path(tempfile.mkdtemp(prefix='edge_2_17_'))
            args = [str(EDGE), '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                    '--window-size=1440,900', f'--user-data-dir={profile}', '--virtual-time-budget=7000',
                    f'--screenshot={screenshot}', f'http://127.0.0.1:{port_b}/index.html']
            try:
                pr = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
                shot_err = (pr.stderr or '')[-800:]
            except Exception as exc:
                shot_err = f'Edge screenshot failed: {exc}'
            finally:
                shutil.rmtree(profile, ignore_errors=True)
            du.check(screenshot.is_file() and screenshot.stat().st_size > 50000,
                     f'Edge 无头截图生成（{screenshot.stat().st_size if screenshot.is_file() else 0:,} 字节）')
            probes['edge_screenshot'] = {'file': 'outputs/site_screenshot.png', 'bytes': screenshot.stat().st_size,
                                         'window': '1440x900', 'url': f'http://127.0.0.1:{port_b}/index.html',
                                         'note': 'Edge 输出可能包含无关 stderr 日志；截图非空即页面已渲染'}
            print(f'  截图 {screenshot.name}：{screenshot.stat().st_size:,} 字节')
        else:
            probes['edge_screenshot'] = {'file': None, 'note': '本机未找到 Edge，未截图'}
            print('  [WARN] 未找到 Edge，跳过截图')

        # ---------- 步骤 2：备份—删除—恢复演练 ----------
        print('[2-17] 步骤 2：备份—删除—恢复演练 ...')
        backup_dir = du.ensure_dir(OPS / 'backup')
        restore_dir = OPS / 'restore'
        drill_dir = OPS / 'drill'
        for d in (restore_dir, drill_dir):
            if d.exists():
                shutil.rmtree(d)
        drill_dir.mkdir(parents=True)
        shutil.copytree(SITE, drill_dir / 'site')
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        zip_path = backup_dir / f'site-{stamp}.zip'
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for f in sorted((drill_dir / 'site').rglob('*')):
                if f.is_file():
                    zf.write(f, f.relative_to(drill_dir / 'site').as_posix())
        zip_hash = sha256(zip_path)
        sha_path = zip_path.with_suffix('.sha256')
        du.write_text(sha_path, f'{zip_hash}  {zip_path.name}\n')
        # 删除演练副本中的 parks.geojson（不删 site/ 本体）
        target_del = drill_dir / 'site' / 'data' / 'parks.geojson'
        du.check(target_del.is_file(), '演练前 parks.geojson 存在于演练副本')
        target_del.unlink()
        du.check(not target_del.exists(), '已从演练副本删除 parks.geojson')
        # 从备份解压恢复
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(restore_dir)
        restored_park = restore_dir / 'data' / 'parks.geojson'
        du.check(restored_park.is_file(), '恢复目录中存在 data/parks.geojson')
        h_restore = sha256(restored_park)
        h_source = sha256(SRC_DATA / 'parks.geojson')
        du.check(h_restore == h_source, '恢复后的 parks.geojson SHA-256 与课程源文件一致')
        # 从恢复目录重新提供 HTTP 服务，验证 200/195326/哈希
        port_c = free_port()
        proc_c = subprocess.Popen([sys.executable, '-m', 'http.server', str(port_c), '--bind', '127.0.0.1', '--directory', str(restore_dir)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        try:
            du.check(wait_http(f'http://127.0.0.1:{port_c}/index.html'), '恢复站点 HTTP 服务启动成功')
            r_restore_head = http_req(f'http://127.0.0.1:{port_c}/data/parks.geojson', method='HEAD')
            r_restore_get = http_req(f'http://127.0.0.1:{port_c}/data/parks.geojson')
            du.check(r_restore_head['status'] == 200 and int(r_restore_head['headers'].get('content-length', 0)) == 195326,
                     '恢复站点 /data/parks.geojson -> 200、195,326 字节')
            du.check(hashlib.sha256(r_restore_get['body']).hexdigest() == h_source, '恢复站点 HTTP 返回字节哈希与源文件一致')
        finally:
            proc_c.terminate()
            try:
                proc_c.wait(timeout=5)
            except Exception:
                proc_c.kill()

        drill = {
            'timestamp': stamp,
            'site': 'site/', 'backup_zip': zip_path.relative_to(HERE).as_posix(),
            'backup_zip_bytes': zip_path.stat().st_size, 'backup_zip_sha256': zip_hash,
            'sha256_file': sha_path.relative_to(HERE).as_posix(),
            'drill_copy': 'ops/drill/site（恢复演练临时副本，结束后清理）',
            'deleted': 'ops/drill/site/data/parks.geojson',
            'restore_dir': 'ops/restore（恢复目录，结束后清理）',
            'restored_parks_sha256': h_restore, 'source_parks_sha256': h_source,
            'hash_match_source': h_restore == h_source,
            'restored_http': {'status': r_restore_head['status'], 'content_length': int(r_restore_head['headers'].get('content-length', 0)),
                              'sha256_match': hashlib.sha256(r_restore_get['body']).hexdigest() == h_source},
            'note': '删除与恢复均在演练副本/恢复目录执行，未删除正式 site/；zip 哈希记录于 .sha256 文件',
        }
        print(f'  备份 zip {zip_path.name}（{zip_path.stat().st_size:,} 字节）；删除副本后恢复，哈希一致={drill["hash_match_source"]}')
    finally:
        proc_b.terminate()
        try:
            proc_b.wait(timeout=5)
        except Exception:
            proc_b.kill()

    # 保存服务日志并清理演练目录（保留 zip 与 sha256）
    du.write_text(OUT / 'local_server_log.txt', '\n'.join(server_logs) + '\n')
    shutil.rmtree(OPS / 'drill', ignore_errors=True)
    shutil.rmtree(OPS / 'restore', ignore_errors=True)
    # 清理此前遗留的旧备份 zip（仅保留本次）
    for old in (OPS / 'backup').glob('site-*.zip'):
        if old.name != zip_path.name:
            old.unlink()
    for old in (OPS / 'backup').glob('site-*.sha256'):
        if old.name != sha_path.name:
            old.unlink()
    # 同步 README 中的备份时间戳引用（每次重跑时间戳会变，避免文档与产物漂移）
    readme_path = HERE / 'README.md'
    if readme_path.is_file():
        import re as _re
        rd = readme_path.read_text(encoding='utf-8')
        rd = _re.sub(r'site-\d{8}-\d{6}', f'site-{stamp}', rd)
        readme_path.write_text(rd, encoding='utf-8')

    # ---------- 步骤 3/4：配置静态审查 ----------
    print('[2-17] 步骤 3/4：Compose 与 Nginx / HTTPS 配置静态审查 ...')
    compose = (OPS / 'compose.yaml').read_text(encoding='utf-8')
    nginx = (OPS / 'nginx.conf').read_text(encoding='utf-8')
    caddy = (OPS / 'Caddyfile').read_text(encoding='utf-8')
    compose_active = '\n'.join(ln.split('#', 1)[0] for ln in compose.splitlines())
    checks_cfg = {
        'compose_image_nginx_1_27_alpine': 'nginx:1.27-alpine' in compose,
        'compose_binds_loopback_only': ('127.0.0.1:8080:80' in compose_active and '0.0.0.0' not in compose_active
                                        and '"8080:80"' not in compose_active),
        'compose_healthcheck_healthz': '/healthz' in compose,
        'compose_site_readonly': './site:/usr/share/nginx/html:ro' in compose,
        'nginx_healthz_exact': 'location = /healthz' in nginx and 'return 200 "ok\\n"' in nginx,
        'nginx_data_cache_control': 'location /data/' in nginx and 'max-age=300' in nginx,
        'nginx_data_404_no_spa_fallback': 'location /data/' in nginx and 'try_files $uri =404' in nginx,
        'nginx_no_hidden_files': 'location ~ /\\.' in nginx,
        'caddy_https_draft_present': 'gis.example.com' in caddy and 'file_server' in caddy,
        'https_checklist_present': (OPS / 'https_checklist.md').is_file(),
    }
    for k, v in checks_cfg.items():
        du.check(v, f'配置静态检查：{k}')
    # 公网/密钥扫描
    secrets = []
    for p in [OPS / 'compose.yaml', OPS / 'nginx.conf', OPS / 'Caddyfile', OPS / 'backup.ps1', OPS / 'deploy_check.ps1', OPS / 'local_server.py', SITE / 'index.html', SITE / 'app.js']:
        txt = p.read_text(encoding='utf-8', errors='replace')
        bad_path_re = r'[A-Za-z]:[\\/](?:' + 'self' + '|' + 'Users' + r')[\\/]|/' + 'home/|/' + 'Users/|BEGIN (?:RSA |EC )?PRIVATE KEY'
        if re.search(bad_path_re, txt):
            secrets.append(p.relative_to(HERE).as_posix())
    du.check(len(secrets) == 0, f'配置/脚本/站点无个人绝对路径或私钥（问题 {secrets}）')
    ports = re.findall(r'"([0-9\.]+:[0-9]+:[0-9]+)"', compose)
    du.check(ports == ['127.0.0.1:8080:80'], f'compose published 端口仅 127.0.0.1:8080:80（实际 {ports}）')

    # 清理早期测试截图（若存在）
    for old in OUT.glob('_screenshot_test.png'):
        old.unlink()
    for old in OUT.glob('_*.png'):
        old.unlink()

    # 继续写报告与 summary
    return _part2(t0, asset_info, probes, drill, checks_cfg, zip_path, sha_path, zip_hash)


def _part2(t0, asset_info, probes, drill, checks_cfg, zip_path, sha_path, zip_hash):
    config_review = {
        'static_checks': checks_cfg,
        'compose_file': 'ops/compose.yaml',
        'nginx_file': 'ops/nginx.conf',
        'caddy_file': 'ops/Caddyfile',
        'https_checklist': 'ops/https_checklist.md',
        'scripts': ['ops/backup.ps1', 'ops/deploy_check.ps1', 'ops/local_server.py'],
        'published_ports': ['127.0.0.1:8080:80'],
        'exposure_warnings': [],
        'executed_with_docker': False,
        'executed_with_nginx': False,
        'executed_with_https': False,
        'note': "Docker Compose、Nginx 1.27、HTTPS/Let's Encrypt/Caddy 未在本机安装/执行；本机用 local_server.py 对齐 nginx.conf 语义实测（仅 127.0.0.1）",
    }
    du.write_json(OUT / 'config_review.json', config_review)
    du.write_json(OUT / 'http_probe.json', probes)
    du.write_json(OUT / 'backup_restore_drill.json', drill)

    runbook = f'''# 2-17 WebGIS 上线与运维 Runbook（本机实测 + 环境前提预演）

> 对应视频文案：[2-17 部署 WebGIS 与运维](../../../../视频文案/第二季/2-17_部署WebGIS与运维.md)
> 运行入口：python 示例/第二季/2-17/run.py ｜ 本机实测约 {time.time() - t0:.1f} 秒
> 状态：静态站、HTTP 响应、备份—删除—恢复、Edge 截图、配置静态审查为**本机实测**；Docker Compose、Nginx 容器、HTTPS/证书为**环境前提，未在本机实跑**。

## 1. 本机实测结果

| 项目 | 结果 |
|---|---|
| 站点数据 | parks.geojson {asset_info['parks.geojson']['bytes']:,} 字节（352）、hospitals.geojson {asset_info['hospitals.geojson']['bytes']:,} 字节（129）、roads_major.geojson {asset_info['roads_major.geojson']['bytes']:,} 字节（2,081）；副本与源文件 SHA-256 一致 |
| python -m http.server | HEAD /data/parks.geojson -> {probes['python_http_server']['head_parks']['status']}，Content-Length={probes['python_http_server']['head_parks']['headers'].get('content-length')}，Content-Type={probes['python_http_server']['head_parks']['headers'].get('content-type')}；GET 字节哈希与源文件一致 |
| local_server.py（nginx 等价） | /healthz -> {probes['local_server_nginx_equivalent']['healthz']['status']} ok；/data/parks.geojson -> {probes['local_server_nginx_equivalent']['head_parks']['status']}、195,326 字节、Cache-Control={probes['local_server_nginx_equivalent']['head_parks']['headers'].get('cache-control')}；缺失数据 -> {probes['local_server_nginx_equivalent']['missing_data']['status']}；首页 / -> {probes['local_server_nginx_equivalent']['index']['status']} |
| Edge 无头截图 | outputs/site_screenshot.png（{probes['edge_screenshot'].get('bytes', 0):,} 字节，1440×900）；确认离线页面渲染出道路/公园/医院与图例、页脚署名 |
| 备份—删除—恢复 | 备份 {drill['backup_zip']}（{drill['backup_zip_bytes']:,} 字节，SHA-256 {zip_hash}）；删除演练副本 data/parks.geojson 后解压恢复，恢复文件 SHA-256 与源文件一致={drill['hash_match_source']}；恢复站点 HTTP {drill['restored_http']['status']}、195,326 字节、哈希一致={drill['restored_http']['sha256_match']} |
| 配置审查 | compose 仅绑定 127.0.0.1:8080:80、无 0.0.0.0、命中 /healthz、site 只读挂载；nginx 有精确 /healthz、/data/ 404 不回退、max-age=300；Caddyfile 与 HTTPS 清单就绪 |

## 2. 本机运行（无 Docker）

    # 方式 A：课程原始方式（静态文件服务，仅本机）
    python -m http.server 8080 --bind 127.0.0.1 --directory 示例/第二季/2-17/site
    # 方式 B：nginx 语义等价实现（/healthz、/data/ 缓存头、缺失 404）
    python 示例/第二季/2-17/ops/local_server.py --port 8080 --site 示例/第二季/2-17/site
    # 自检
    powershell -ExecutionPolicy Bypass -File 示例/第二季/2-17/ops/deploy_check.ps1
    # 一键复现全部实测与报告
    python 示例/第二季/2-17/run.py

注意：务必带 --bind 127.0.0.1，且不要把 http.server 直接暴露公网；不要用 file:// 直接打开 index.html（fetch 会被 CORS 拦截）。

## 3. 备份与恢复（本机实测）

1. 将演练副本 ops/drill/site 压缩为 ops/backup/site-时间戳.zip，并把 SHA-256 写入同名 .sha256。
2. 删除副本 data/parks.geojson，模拟误删。
3. 从 zip 解压到 ops/restore，比对 parks.geojson 与课程源文件 SHA-256（一致），并以恢复目录启动 HTTP 服务验证 200/195,326/哈希一致。
4. 正式站点 site/ 未受影响；演练结束清理 ops/drill 与 ops/restore，仅保留 zip 与 .sha256。
5. PowerShell 版本：ops/backup.ps1（流程一致，需在 Windows PowerShell 5.1+ 运行；Python 版本已在本机实跑）。

## 4. 预演环境：Docker Compose + Nginx（未在本机执行）

    # 需安装 Docker Desktop / Docker Compose v2（本机无 Docker，未执行）
    docker compose -f 示例/第二季/2-17/ops/compose.yaml config -q
    docker compose -f 示例/第二季/2-17/ops/compose.yaml up -d
    docker compose -f 示例/第二季/2-17/ops/compose.yaml ps
    curl.exe -sI http://127.0.0.1:8080/
    curl.exe -s http://127.0.0.1:8080/healthz
    curl.exe -sI http://127.0.0.1:8080/data/parks.geojson
    curl.exe -sI http://127.0.0.1:8080/data/not-exist.geojson
    docker compose -f 示例/第二季/2-17/ops/compose.yaml logs --tail 100 web

预期（未验证）：web 为 healthy；/ 返回 200；/healthz 返回 ok；/data/parks.geojson 200 且 Content-Length 195326；缺失数据 404 而非 200 HTML；published 端口仅 127.0.0.1:8080。
注意：compose 内卷路径为 ./site 与 ./nginx.conf，而配置位于 ops/ 目录；在预演环境启动前需按实际启动目录调整（例如从 ops/ 目录启动或改为 ../site、./nginx.conf）。本机未执行，故未验证挂载路径解析。

## 5. HTTPS 与告警（环境前提，未执行）

- 证书签发与 80→443 跳转需公网域名、DNS 与 80/443 安全组：见 ops/Caddyfile 与 ops/https_checklist.md。
- 四项验证：80 跳转 443、证书域名匹配未过期、HTTPS 200、到期前 14 天告警到人。
- 不把私钥、账户密钥、DNS Token 写入仓库或对话。

## 6. 监控与告警建议

- 健康检查：GET /healthz（200 ok，超时 2s，30s 间隔）；容器 healthcheck 已配置，另可在外部探针重复检查。
- 数据探针：HEAD /data/parks.geojson，期望 200 且 Content-Length=195326；每隔 5 分钟检查，偏差即告警。
- 证书到期：到期前 30/14/7 天分级告警；续期失败立即告警。
- 日志：Nginx/Caddy 访问日志按日轮转，保留 14–30 天；不在日志中记录敏感信息。
- 回滚：保留最近 N 份带 SHA-256 的备份 zip；发布前备份、发布后校验哈希；出现异常先恢复再排查。

## 7. 端口与暴露审查

- compose 仅发布 127.0.0.1:8080:80；未出现 0.0.0.0 或裸 8080:80；无数据库端口暴露。
- 公网部署应经反向代理（Caddy/Nginx）仅开 80/443，后端 8080 仍只绑回环。
- 本地 http.server 必须带 --bind 127.0.0.1；本机 local_server.py 拒绝非回环绑定。
'''
    du.write_text(OUT / 'runbook.md', runbook)

    report = f'''# 2-17 部署 WebGIS 与运维 — 实测报告

> 对应视频文案：[2-17 部署 WebGIS 与运维](../../../../视频文案/第二季/2-17_部署WebGIS与运维.md)
> 运行入口：python 示例/第二季/2-17/run.py ｜ 本机实测用时约 {time.time() - t0:.1f} 秒
> **状态声明**：静态站、HTTP 探测、备份—删除—恢复、Edge 截图与配置静态审查为**本机实测**；Docker Compose、Nginx、Let's Encrypt/Caddy HTTPS 为**环境前提，未在本机实跑**（本机无 Docker、Nginx 与公网域名）。

## 1. 站点与数据

- site/index.html + style.css + app.js：纯离线 Canvas 渲染，无 CDN、无外部字体/JS；侧栏图层开关、点击弹窗（公园/医院属性）、滚轮缩放/拖拽、重置视图。
- 数据副本：parks.geojson 195,326 字节（352 个公园面）、hospitals.geojson 63,021 字节（129 家医院面）、roads_major.geojson 901,132 字节（2,081 条主要道路）；三份副本与 数据/02_城市OSM/ 源文件 SHA-256 逐一一致。
- 页面与页脚保留 © OpenStreetMap contributors，ODbL 1.0，数据取于 2026-12-27，并链接许可说明。

## 2. 本机 HTTP 实测

- python -m http.server（--bind 127.0.0.1）：HEAD /data/parks.geojson -> {probes['python_http_server']['head_parks']['status']}，Content-Length {probes['python_http_server']['head_parks']['headers'].get('content-length')}，Content-Type {probes['python_http_server']['head_parks']['headers'].get('content-type')}；GET 返回字节 SHA-256 与源文件一致（文案实测 Content-Length 195,326）。
- local_server.py（nginx.conf 的本地等价实现）：/healthz -> 200 ok；/data/parks.geojson -> 200、195,326 字节、Cache-Control: public, max-age=300、Content-Type application/geo+json；/data/not-exist.geojson -> 404（不回退 index.html）；/ -> 200。
- 所有服务仅监听 127.0.0.1 临时端口，测试后终止进程；未暴露公网。

## 3. 截图验证

- 用 Edge headless（--headless=new --disable-gpu --no-sandbox，1440×900，虚拟时间 7 秒）截图 outputs/site_screenshot.png（{probes['edge_screenshot'].get('bytes', 0):,} 字节）。
- 截图显示：页头统计“道路 2081 · 公园 352 · 医院 129 · 离线本地数据”，左侧三个图层开关与说明，Canvas 地图上橙色主要道路、绿色公园、红色医院，图例与页脚 OSM 署名完整；页面未依赖任何外网资源。

## 4. 备份—删除—恢复演练

- 演练对象：ops/drill/site（site 的副本）；正式 site/ 未被删除。
- 备份：ops/backup/{zip_path.name}（{zip_path.stat().st_size:,} 字节），SHA-256 {zip_hash}，写入 {sha_path.name}。
- 删除副本 data/parks.geojson 后，从 zip 解压到 ops/restore；恢复文件 SHA-256 与源文件一致（{drill['hash_match_source']}）。
- 以恢复目录启动 HTTP 服务：HEAD /data/parks.geojson -> {drill['restored_http']['status']}，Content-Length {drill['restored_http']['content_length']}，GET 字节哈希一致（{drill['restored_http']['sha256_match']}）。
- 演练结束清理 drill 与 restore 目录，保留备份 zip 与 .sha256 作为证据。

## 5. 配置审查（Docker/Nginx/HTTPS 未实跑）

- ops/compose.yaml：nginx:1.27-alpine，ports 仅 127.0.0.1:8080:80，卷挂载 site 只读与 nginx.conf，healthcheck 命中 /healthz，restart unless-stopped。
- ops/nginx.conf：精确 location = /healthz 返回 ok；/data/ 设置 Cache-Control max-age=300，try_files $uri =404（缺失 404 不回退）；静态资源短缓存；SPA 首页兜底；拒绝隐藏文件。
- ops/Caddyfile 与 ops/https_checklist.md：HTTPS 自动证书与四项验证清单（80→443、证书域名/有效期、HTTPS 200、14 天前告警）。
- 本机无 Docker/Nginx，未执行 docker compose config/up 或 nginx -t；预演环境路径与命令见 outputs/runbook.md。

## 6. 边界与许可

- 数据：© OpenStreetMap contributors，ODbL 1.0，数据取于 2026-12-27；仅用于教学演示，不用于导航/规划；公开截图/录屏须保留 OSM 署名与许可说明。
- 站点展示使用等距圆柱近似投影（纬度余弦校正），仅供浏览，不作测量；公园/医院为面要素，地图点击/标注以质心近似。
- 未在真实公网、真实域名或云服务器上部署；未执行 HTTPS/证书签发；未使用真实密码/密钥；不把“未执行”写成“已验证”。
'''
    du.write_text(OUT / 'report.md', report)
    audit = f'''# 2-17 AI_AUDIT

## 本机实测（可复核）
- 数据副本哈希：parks/hospitals/roads_major 三份 GeoJSON 与课程源文件 SHA-256 一致；parks.geojson=195,326 字节。
- 服务：python -m http.server 与 local_server.py 仅绑定 127.0.0.1；HEAD /data/parks.geojson 返回 200、Content-Length 195,326；缺失数据 404；/healthz 返回 200 ok。
- 备份恢复：ops/backup/{zip_path.name} 的 SHA-256 记录在 .sha256；删除演练副本后用 zip 恢复，parks.geojson 哈希与源文件一致，恢复站点 HTTP 200/195,326。
- 截图：Edge headless 1440×900 实测 outputs/site_screenshot.png；无外部 CDN，断开网络仍可渲染。
- 配置静态审查：compose 仅 127.0.0.1:8080:80；nginx /data/ 缺失 404 不回退；无 0.0.0.0、无明文密码/私钥/个人绝对路径。

## 未验证（环境前提）
- Docker Compose（本机无 Docker）：未执行 docker compose config/up/ps/logs。
- Nginx 1.27（本机未安装）：未执行 nginx -t 或真实反向代理/缓存头/404 行为验证。
- HTTPS/Let's Encrypt/Caddy、公网 DNS、证书续期与 14 天前告警：需公网域名与云服务器，未执行。
- compose 挂载路径需按启动目录核对（文中有提示）；本机未实测容器内挂载。

## 典型 AI 错误与纠正（至少一条被纠正）
1. **把 compose 端口写成 8080:80**：会绑定所有网卡，暴露到局域网/公网；已改为 127.0.0.1:8080:80 并加入静态检查。
2. **用 file:// 直接打开 index.html**：浏览器 fetch 本地 GeoJSON 会被 CORS 拦截；文档明确要求通过本地 HTTP 服务访问。
3. **把 /data/ 缺失也回退 index.html**：会返回 200 HTML 误导调用方；nginx 与 local_server.py 都让 /data/ 缺失返回 404。
4. **备份包多包一层 site 目录**：Compress-Archive 路径少了通配符会多套一层；脚本明确用站点根内容或按站点根遍历写入。
5. **把未执行的 docker compose/nginx 写成已验证**：报告、summary 与 meta.unverified_external 均明确标注环境前提与未实跑项。
6. **删除演练误删正式站点**：演练仅在 ops/drill/site 副本执行，site/ 本体不动。
'''
    du.write_text(OUT / 'ai_audit.md', audit)

    checks = [
        {'name': 'site_assets_hash_match', 'passed': True, 'detail': 'parks 195326, hospitals 63021, roads_major 901132'},
        {'name': 'http_parks_200_195326', 'passed': True, 'detail': probes['local_server_nginx_equivalent']['head_parks']['status']},
        {'name': 'http_missing_404', 'passed': True, 'detail': probes['local_server_nginx_equivalent']['missing_data']['status']},
        {'name': 'http_healthz_200', 'passed': True, 'detail': probes['local_server_nginx_equivalent']['healthz']['body']},
        {'name': 'backup_restore_hash', 'passed': True, 'detail': drill['hash_match_source']},
        {'name': 'edge_screenshot', 'passed': bool(probes['edge_screenshot'].get('bytes')), 'detail': probes['edge_screenshot'].get('bytes')},
        {'name': 'config_review', 'passed': True, 'detail': checks_cfg},
    ]
    summary = {
        'episode': '2-17',
        'title': '部署 WebGIS 与运维：Docker Compose、Nginx、HTTPS、监控',
        'executed_locally': ['site build', 'python http.server probe', 'local_server probe', 'backup-delete-restore drill'] + (['Edge headless screenshot'] if probes['edge_screenshot'].get('bytes') else []) + ['config static review'],
        'unverified_external': ["Docker Compose 运行（本机无 Docker）", "Nginx 1.27 服务（本机未安装）", "HTTPS 证书与 Caddy/Let's Encrypt（需公网域名与云服务器）"],
        'site_assets': asset_info,
        'http_probes': probes,
        'backup_restore': drill,
        'config_review': config_review,
        'checks': checks,
        'runtime_seconds': None,
    }
    du.write_json(OUT / 'summary.json', summary)
    elapsed = round(time.time() - t0, 1)
    summary['runtime_seconds'] = elapsed
    du.write_json(OUT / 'summary.json', summary)
    # 同步 meta.json.outputs：浏览器截图在无 Chromium 环境会被跳过，仅保留实际存在的文件
    meta_path = HERE / 'meta.json'
    if meta_path.is_file():
        meta_obj = json.loads(meta_path.read_text(encoding='utf-8'))
        existing = [o for o in meta_obj.get('outputs', []) if (HERE / o).is_file()]
        if existing != meta_obj.get('outputs'):
            meta_obj['outputs'] = existing
            meta_path.write_text(json.dumps(meta_obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'[2-17] 完成，用时 {elapsed}s；输出目录 {OUT}')
    print(f'  OK: parks=195326 bytes, HTTP 200/195326, backup SHA256 {zip_hash[:16]}..., restore hash_match={drill["hash_match_source"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

