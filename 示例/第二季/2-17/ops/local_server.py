# -*- coding: utf-8 -*-
"""2-17 本机最小静态站服务（nginx 配置的本地等价实现，仅监听 127.0.0.1）。

用法：
    python 示例/第二季/2-17/ops/local_server.py --port 8080 --site 示例/第二季/2-17/site
行为对齐 ops/nginx.conf：
- GET /healthz -> 200 "ok\n"
- /data/* 命中则 200 且 Cache-Control: public, max-age=300；缺失则 404（不回退 index.html）
- 其他路径回退到 index.html（SPA 兜底），但不吞掉 /data/ 的 404
- geojson 使用 application/geo+json（python -m http.server 则为 application/octet-stream）
"""
from __future__ import annotations

import argparse
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Handler(SimpleHTTPRequestHandler):
    server_version = 'gis2-2-17/1.0'
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.geojson': 'application/geo+json; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
        '.html': 'text/html; charset=utf-8',
        '.js': 'application/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8',
    }

    def _is_health(self) -> bool:
        return self.path.split('?', 1)[0] == '/healthz'

    def do_GET(self):
        if self._is_health():
            body = b'ok\n'
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
            return
        path = self.path.split('?', 1)[0]
        if path.startswith('/data/'):
            rel = path.lstrip('/')
            target = (Path(self.directory) / rel).resolve()
            root = Path(self.directory).resolve()
            if not str(target).startswith(str(root) + os.sep) or not target.is_file():
                body = b'404 Not Found\n'
                self.send_response(404)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = target.read_bytes()
            ctype = self.extensions_map.get(target.suffix.lower(), 'application/octet-stream')
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'public, max-age=300')
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_HEAD(self):
        if self._is_health():
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', '3')
            self.end_headers()
            return
        path = self.path.split('?', 1)[0]
        if path.startswith('/data/'):
            target = (Path(self.directory) / path.lstrip('/')).resolve()
            root = Path(self.directory).resolve()
            if not str(target).startswith(str(root) + os.sep) or not target.is_file():
                self.send_response(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            self.send_response(200)
            self.send_header('Content-Type', self.extensions_map.get(target.suffix.lower(), 'application/octet-stream'))
            self.send_header('Content-Length', str(target.stat().st_size))
            self.send_header('Cache-Control', 'public, max-age=300')
            self.end_headers()
            return
        super().do_HEAD()

    def log_message(self, fmt, *args):
        sys.stderr.write('[local_server] %s - %s\n' % (self.address_string(), fmt % args))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--bind', default='127.0.0.1')
    ap.add_argument('--site', default=str(Path(__file__).resolve().parent.parent / 'site'))
    args = ap.parse_args()
    if args.bind not in ('127.0.0.1', 'localhost', '::1'):
        raise SystemExit('仅允许绑定本机回环地址，拒绝公网暴露')
    directory = str(Path(args.site).resolve())
    httpd = ThreadingHTTPServer((args.bind, args.port), lambda *a, **kw: Handler(*a, directory=directory, **kw))
    print(f'[local_server] Serving {directory} on http://{args.bind}:{args.port} (127.0.0.1 only)')
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
