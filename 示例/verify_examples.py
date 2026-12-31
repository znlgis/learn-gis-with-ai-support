# -*- coding: utf-8 -*-
"""校验 示例/ 下 50 集示例的结构、元数据、产物与可复现入口。

用法（仓库根目录）：
    python 示例/verify_examples.py                 # 校验全部 50 集结构
    python 示例/verify_examples.py --ep 1-01,2-05  # 校验指定集（逗号分隔或重复 --ep）
    python 示例/verify_examples.py --run           # 同时重新运行每集入口（串行，耗时较长）
    python 示例/verify_examples.py --ep 1-01 --run --timeout 180
    python 示例/verify_examples.py --report _tmp_plan/verify_report.json
退出码：0 全部通过；1 存在错误。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EXAMPLES = ROOT / '示例'
MANIFEST = EXAMPLES / '_shared' / 'episodes_manifest.json'
REQUIRED_META = [
    'episode', 'season', 'title', 'summary', 'kind', 'entry', 'run_command',
    'outputs', 'data_used', 'license', 'prerequisites', 'unverified_external',
    'steps_covered', 'verified',
]
FORBIDDEN_DIR_NAMES = {'out', 'work', 'webgis', 'deploy'}
PERSONAL_PATH_RE = re.compile(r'(?:[A-Za-z]:[\\/](?:self|Users)[\\/]|/Users/|/home/)')
PLACEHOLDER_RE = re.compile(r'(?:TODO|FIXME|PLACEHOLDER|待补充|占位符)', re.I)
TEMP_DIR_NAMES = {'_tmp', '_edge_profile', '_profile'}
CACHE_DIR_NAMES = {'__pycache__', '.pytest_cache'}
MD_LINK_RE = re.compile(r'\[[^\]]*\]\(([^)\s]+)\)')
STAMP_RE = re.compile(r'site-\d{8}-\d{6}(?:\.(?:zip|sha256))?')


def load_manifest() -> list[dict]:
    data = json.loads(MANIFEST.read_text(encoding='utf-8'))
    return data['episodes']


def select_eps(episodes: list[dict], wanted: list[str] | None, season: str | None) -> list[dict]:
    out = episodes
    if season:
        out = [e for e in out if e['season'] == season]
    if wanted:
        wanted_set = set()
        for item in wanted:
            wanted_set.update(x.strip() for x in item.split(',') if x.strip())
        out = [e for e in out if e['episode'] in wanted_set]
    return out


def check_episode(meta_expected: dict) -> tuple[list[str], list[str], dict]:
    ep = meta_expected['episode']
    season = meta_expected['season']
    d = EXAMPLES / season / ep
    errors: list[str] = []
    warnings: list[str] = []
    info: dict = {'episode': ep, 'season': season, 'dir': d.as_posix()}

    if not d.is_dir():
        return [f'{ep}: 缺少目录 示例/{season}/{ep}'], [], info
    for req in ('README.md', 'meta.json'):
        if not (d / req).is_file():
            errors.append(f'{ep}: 缺少 {req}')
    if not (d / 'outputs').is_dir():
        errors.append(f'{ep}: 缺少 outputs/ 目录')
    else:
        files = [p for p in (d / 'outputs').rglob('*') if p.is_file()]
        if not files:
            errors.append(f'{ep}: outputs/ 为空')

    meta = None
    if (d / 'meta.json').is_file():
        try:
            meta = json.loads((d / 'meta.json').read_text(encoding='utf-8'))
        except Exception as exc:
            errors.append(f'{ep}: meta.json 不是合法 JSON: {exc}')
    if isinstance(meta, dict):
        for key in REQUIRED_META:
            if key not in meta:
                errors.append(f'{ep}: meta.json 缺少字段 {key}')
        if meta.get('episode') != ep:
            errors.append(f'{ep}: meta.episode={meta.get("episode")!r} 不匹配')
        if meta.get('season') != season:
            errors.append(f'{ep}: meta.season={meta.get("season")!r} 不匹配')
        if meta.get('title') != meta_expected['title']:
            errors.append(f'{ep}: meta.title 与视频文案标题不一致（应为 {meta_expected["title"]!r}）')
        if meta.get('verified') is not True:
            errors.append(f'{ep}: meta.verified 必须为 true（本机实跑后才可置 true）')
        entry = meta.get('entry', 'run.py')
        entry_path = d / entry
        if not entry_path.is_file():
            errors.append(f'{ep}: meta.entry 指向的文件不存在: {entry}')
        if not str(entry).endswith('.py'):
            warnings.append(f'{ep}: meta.entry 不是 .py 文件: {entry}')
        expected_cmd = f'python 示例/{season}/{ep}/{entry}'.replace('\\', '/')
        if meta.get('run_command') != expected_cmd:
            errors.append(f'{ep}: meta.run_command 应为 {expected_cmd!r}')
        if isinstance(meta.get('summary'), str) and len(meta['summary'].strip()) < 8:
            errors.append(f'{ep}: meta.summary 过短')
        for key in ('kind', 'outputs', 'data_used', 'license', 'prerequisites', 'unverified_external', 'steps_covered'):
            if key in meta and not isinstance(meta[key], list):
                errors.append(f'{ep}: meta.{key} 必须是数组')
        outputs = meta.get('outputs') if isinstance(meta.get('outputs'), list) else []
        if not outputs:
            errors.append(f'{ep}: meta.outputs 不能为空')
        if not any(str(x).replace('\\', '/').endswith('outputs/summary.json') for x in outputs):
            errors.append(f'{ep}: meta.outputs 必须包含 outputs/summary.json')
        out_bytes = 0
        for rel in outputs:
            rel_s = str(rel).replace('\\', '/')
            p = d / rel_s
            if rel_s.startswith('/') or ':' in rel_s or '..' in Path(rel_s).parts:
                errors.append(f'{ep}: meta.outputs 路径必须是集目录内相对路径: {rel_s}')
                continue
            p = d / rel_s
            if not p.is_file():
                errors.append(f'{ep}: meta.outputs 列出的文件不存在: {rel_s}')
                continue
            size = p.stat().st_size
            out_bytes += size
            if size == 0:
                errors.append(f'{ep}: 产物为空文件: {rel_s}')
        info['outputs_bytes'] = out_bytes
        if out_bytes > 12 * 1024 * 1024:
            warnings.append(f'{ep}: outputs 合计 {out_bytes / 1048576:.1f} MB，超过建议上限 5–10 MB')
        summary_path = d / 'outputs' / 'summary.json'
        if summary_path.is_file():
            try:
                s = json.loads(summary_path.read_text(encoding='utf-8'))
                if not isinstance(s, (dict, list)) or not s:
                    errors.append(f'{ep}: outputs/summary.json 不能为空对象/空数组')
            except Exception as exc:
                errors.append(f'{ep}: outputs/summary.json 不是合法 JSON: {exc}')
        data_used = meta.get('data_used') if isinstance(meta.get('data_used'), list) else []
        if not data_used:
            errors.append(f'{ep}: meta.data_used 不能为空')
        for rel in data_used:
            rel_s = str(rel).replace('\\', '/')
            if not rel_s.startswith('数据/'):
                errors.append(f'{ep}: meta.data_used 应为 数据/... 相对路径: {rel_s}')
            elif not (ROOT / rel_s).exists():
                errors.append(f'{ep}: meta.data_used 路径不存在: {rel_s}')
        if not meta.get('license'):
            errors.append(f'{ep}: meta.license 不能为空')
        if not meta.get('prerequisites'):
            errors.append(f'{ep}: meta.prerequisites 不能为空')
        if not meta.get('steps_covered'):
            errors.append(f'{ep}: meta.steps_covered 不能为空')
        info['meta'] = {
            'title': meta.get('title'), 'summary': meta.get('summary'), 'kind': meta.get('kind'),
            'unverified_external': meta.get('unverified_external', []),
            'verified': meta.get('verified'), 'outputs': outputs,
        }

    readme = ''
    readme_path = d / 'README.md'
    if readme_path.is_file():
        readme = readme_path.read_text(encoding='utf-8', errors='replace')
        info['readme_chars'] = len(readme)
        if len(readme) < 800:
            errors.append(f'{ep}: README.md 过短（{len(readme)} 字符，至少 800）')
        if ep not in readme:
            errors.append(f'{ep}: README 未出现集号 {ep}')
        for kw in ('运行', '许可', '步骤'):
            if kw not in readme:
                errors.append(f'{ep}: README 缺少关键内容“{kw}”')
        if not re.search(r'(实测|运行结果|结果摘要)', readme):
            errors.append(f'{ep}: README 缺少实测结果说明')
        if '../../../视频文案/' not in readme:
            warnings.append(f'{ep}: README 未链接到 ../../../视频文案/ 原稿')
        if isinstance(meta, dict):
            for rel in meta.get('outputs', []) or []:
                name = Path(str(rel)).name
                if name and name not in readme:
                    errors.append(f'{ep}: README 未提及产物 {name}')
            if meta.get('unverified_external'):
                if not re.search(r'(环境前提|预演|未在本机|未实跑|未安装|不可用)', readme):
                    errors.append(f'{ep}: 存在 unverified_external，但 README 未标注环境前提/未实跑')
                for tool in meta.get('unverified_external', []):
                    key = str(tool).split('（')[0].split('(')[0].strip()
                    if key and key not in readme:
                        warnings.append(f'{ep}: README 未提及外部项“{key}”')
        if PLACEHOLDER_RE.search(readme):
            errors.append(f'{ep}: README 含占位/TODO 残留')
        if PERSONAL_PATH_RE.search(readme):
            errors.append(f'{ep}: README 含个人绝对路径')

    # 代码与配置检查
    for p in d.rglob('*'):
        if p.is_dir():
            if p.name in FORBIDDEN_DIR_NAMES:
                errors.append(f'{ep}: 存在会被 .gitignore 忽略的目录 {p.relative_to(d).as_posix()}/')
            continue
        if p.suffix.lower() in ('.py', '.json', '.md', '.html', '.js', '.mjs', '.css', '.sql', '.yaml', '.yml', '.conf', '.txt', '.log', '.csv', '.ps1', '.geojson', '.toml', '.ini', '.cfg'):
            if p.stat().st_size > 3 * 1024 * 1024:
                continue
            try:
                txt = p.read_text(encoding='utf-8', errors='replace')
            except Exception:
                continue
            if p.suffix.lower() != '.md' and PERSONAL_PATH_RE.search(txt):
                errors.append(f'{ep}: {p.relative_to(d).as_posix()} 含个人绝对路径')
            if p.suffix.lower() == '.py':
                try:
                    compile(txt, str(p), 'exec')
                except SyntaxError as exc:
                    errors.append(f'{ep}: Python 语法错误 {p.relative_to(d).as_posix()}: {exc}')

    # 临时目录检查（_tmp 等不应留在交付物中）；__pycache__/.pytest_cache 属运行时缓存，仅提示
    for p in d.rglob('*'):
        if p.is_dir() and p.name in TEMP_DIR_NAMES:
            errors.append(f'{ep}: 存在临时目录 {p.relative_to(d).as_posix()}/（请清理）')
        elif p.is_dir() and p.name in CACHE_DIR_NAMES:
            warnings.append(f'{ep}: 存在运行时缓存目录 {p.relative_to(d).as_posix()}/（可删除，不入库）')

    # Markdown 相对链接检查（README 与 outputs/ops 下的报告）
    for md in d.rglob('*.md'):
        txt = md.read_text(encoding='utf-8', errors='replace')
        for m in MD_LINK_RE.finditer(txt):
            target = m.group(1).strip('<>')
            if target.startswith(('http://', 'https://', '#', 'mailto:')):
                continue
            target = target.split('#')[0]
            if not target:
                continue
            if not (md.parent / target).resolve().exists():
                errors.append(f'{ep}: 断链 {md.relative_to(d).as_posix()} -> {target}')

    # 2-17 备份时间戳引用须与 ops/backup 实际文件一致
    if ep == '2-17':
        backup_dir = d / 'ops' / 'backup'
        actual = {x.name for x in backup_dir.glob('site-*')} if backup_dir.is_dir() else set()
        stale = set()
        for f in [d / 'README.md', d / 'outputs' / 'summary.json', d / 'outputs' / 'backup_restore_drill.json', d / 'outputs' / 'report.md', d / 'outputs' / 'runbook.md']:
            if f.is_file():
                stale |= set(STAMP_RE.findall(f.read_text(encoding='utf-8', errors='replace')))
        if actual and stale and stale != actual:
            errors.append(f'{ep}: 备份时间戳引用过期（实际 {sorted(actual)}，文档/产物引用 {sorted(stale)}；请重跑 run.py）')

    # 至少一个真实入口
    if isinstance(meta, dict):
        entry_path = d / meta.get('entry', 'run.py')
        if not entry_path.is_file() and not any(d.glob('*.py')):
            errors.append(f'{ep}: 未找到可运行入口脚本')
        if entry_path.is_file() and entry_path.suffix == '.py':
            etxt = entry_path.read_text(encoding='utf-8', errors='replace')
            if re.search(r'msedge\.exe', etxt) and 'find_browser' not in etxt:
                warnings.append(f'{ep}: entry 中硬编码 msedge.exe 路径，建议用 du.find_browser() 自动发现浏览器')
    elif not any(d.glob('*.py')):
        errors.append(f'{ep}: 未找到 .py 入口脚本')

    return errors, warnings, info


def run_episode(meta_expected: dict, timeout: int) -> tuple[bool, float, str]:
    ep = meta_expected['episode']
    season = meta_expected['season']
    d = EXAMPLES / season / ep
    meta_path = d / 'meta.json'
    entry = 'run.py'
    if meta_path.is_file():
        try:
            entry = json.loads(meta_path.read_text(encoding='utf-8')).get('entry', 'run.py')
        except Exception:
            pass
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    t0 = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(d / entry)],
            cwd=str(ROOT), env=env, capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=timeout,
        )
        elapsed = time.time() - t0
        tail = (proc.stdout or '')[-2000:] + ('\n[stderr]\n' + proc.stderr[-1500:] if proc.stderr.strip() else '')
        return proc.returncode == 0, elapsed, tail
    except subprocess.TimeoutExpired as exc:
        return False, time.time() - t0, f'TIMEOUT after {timeout}s\n{(exc.stdout or "")[-1000:]}\n{(exc.stderr or "")[-1000:]}'
    except Exception as exc:
        return False, time.time() - t0, f'ERROR: {exc}'


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    ap = argparse.ArgumentParser(description='校验 示例/ 下各集示例')
    ap.add_argument('--ep', action='append', help='只校验指定集号，可重复或逗号分隔')
    ap.add_argument('--season', choices=['第一季', '第二季'], help='只校验某一季')
    ap.add_argument('--run', action='store_true', help='重新运行每集入口后再校验')
    ap.add_argument('--timeout', type=int, default=300, help='单集运行超时秒数（默认 300）')
    ap.add_argument('--report', default=None, help='可选：把校验报告写入 JSON')
    args = ap.parse_args(argv)

    episodes = select_eps(load_manifest(), args.ep, args.season)
    if not episodes:
        print('没有匹配的集数')
        return 1

    all_errors: list[str] = []
    all_warnings: list[str] = []
    infos: list[dict] = []
    failed_run: list[str] = []
    for item in episodes:
        ep = item['episode']
        if args.run:
            ok, elapsed, tail = run_episode(item, args.timeout)
            print(f'[RUN] {ep}: {"OK" if ok else "FAIL"} ({elapsed:.1f}s)')
            if not ok:
                failed_run.append(ep)
                print(tail)
        errs, warns, info = check_episode(item)
        if args.run and ep in failed_run:
            errs.insert(0, f'{ep}: 入口运行失败')
        all_errors.extend(errs)
        all_warnings.extend(warns)
        infos.append(info)
        status = 'PASS' if not errs else 'FAIL'
        print(f'[{status}] {ep}  outputs={info.get("outputs_bytes", 0) / 1024:.0f} KB  readme={info.get("readme_chars", 0)} chars' + (f'  errors={len(errs)}' if errs else ''))
        for e in errs:
            print('   ERROR:', e)
        for w in warns:
            print('   WARN :', w)

    total_bytes = sum(i.get('outputs_bytes', 0) for i in infos)
    print('=' * 72)
    print(f'checked={len(episodes)} errors={len(all_errors)} warnings={len(all_warnings)} outputs_total={total_bytes / 1048576:.2f} MB')
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps({'checked': len(episodes), 'errors': all_errors, 'warnings': all_warnings, 'episodes': infos}, ensure_ascii=False, indent=2), encoding='utf-8')
        print('report ->', rp)
    return 0 if not all_errors else 1


if __name__ == '__main__':
    sys.exit(main())
