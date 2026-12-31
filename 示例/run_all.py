# -*- coding: utf-8 -*-
"""批量运行 示例/ 下各集入口脚本。

用法（仓库根目录）：
    python 示例/run_all.py                      # 串行运行全部 50 集
    python 示例/run_all.py --jobs 4             # 4 线程并行（各集入口为独立子进程）
    python 示例/run_all.py --season 第一季
    python 示例/run_all.py --ep 1-01,2-25       # 也可重复 --ep
    python 示例/run_all.py --timeout 300 --report _tmp_plan/run_report.json
退出码：0 全部成功；1 有失败。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EXAMPLES = ROOT / '示例'
MANIFEST = EXAMPLES / '_shared' / 'episodes_manifest.json'


def load_manifest() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding='utf-8'))['episodes']


def run_one(item: dict, timeout: int) -> dict:
    ep = item['episode']
    season = item['season']
    d = EXAMPLES / season / ep
    entry = 'run.py'
    meta_path = d / 'meta.json'
    if meta_path.is_file():
        try:
            entry = json.loads(meta_path.read_text(encoding='utf-8')).get('entry', 'run.py')
        except Exception:
            pass
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    t0 = time.time()
    if not (d / entry).is_file():
        return {'episode': ep, 'ok': False, 'elapsed': 0.0, 'error': f'入口不存在: {entry}', 'tail': ''}
    try:
        proc = subprocess.run(
            [sys.executable, str(d / entry)], cwd=str(ROOT), env=env,
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout,
        )
        tail = (proc.stdout or '')[-1200:] + ('\n[stderr]\n' + proc.stderr[-1000:] if proc.stderr.strip() else '')
        return {'episode': ep, 'ok': proc.returncode == 0, 'elapsed': time.time() - t0, 'returncode': proc.returncode, 'tail': tail}
    except subprocess.TimeoutExpired as exc:
        return {'episode': ep, 'ok': False, 'elapsed': time.time() - t0, 'error': f'TIMEOUT {timeout}s', 'tail': ((exc.stdout or '') + (exc.stderr or ''))[-1200:]}
    except Exception as exc:
        return {'episode': ep, 'ok': False, 'elapsed': time.time() - t0, 'error': str(exc), 'tail': ''}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    ap = argparse.ArgumentParser(description='批量运行 示例/ 各集入口')
    ap.add_argument('--ep', action='append', help='只运行指定集号，可重复或逗号分隔')
    ap.add_argument('--season', choices=['第一季', '第二季'])
    ap.add_argument('--jobs', type=int, default=1)
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--report', default=None)
    args = ap.parse_args(argv)

    eps = load_manifest()
    if args.season:
        eps = [e for e in eps if e['season'] == args.season]
    if args.ep:
        wanted = set()
        for x in args.ep:
            wanted.update(y.strip() for y in x.split(',') if y.strip())
        eps = [e for e in eps if e['episode'] in wanted]
    if not eps:
        print('没有匹配的集数')
        return 1

    t0 = time.time()
    results: list[dict] = []
    if args.jobs <= 1:
        for item in eps:
            res = run_one(item, args.timeout)
            results.append(res)
            print(f'[{"OK" if res["ok"] else "FAIL"}] {res["episode"]} ({res["elapsed"]:.1f}s)' + (f' {res.get("error", "")}' if not res['ok'] else ''), flush=True)
            if not res['ok']:
                print(res.get('tail', '')[-1500:], flush=True)
    else:
        with cf.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futs = {pool.submit(run_one, item, args.timeout): item for item in eps}
            for fut in cf.as_completed(futs):
                res = fut.result()
                results.append(res)
                print(f'[{"OK" if res["ok"] else "FAIL"}] {res["episode"]} ({res["elapsed"]:.1f}s)' + (f' {res.get("error", "")}' if not res['ok'] else ''), flush=True)
                if not res['ok']:
                    print(res.get('tail', '')[-1500:], flush=True)

    results.sort(key=lambda r: r['episode'])
    failed = [r for r in results if not r['ok']]
    print('=' * 72)
    print(f'ran={len(results)} passed={len(results) - len(failed)} failed={len(failed)} elapsed={time.time() - t0:.1f}s')
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps({'ran': len(results), 'failed': [r['episode'] for r in failed], 'results': results}, ensure_ascii=False, indent=2), encoding='utf-8')
        print('report ->', rp)
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
