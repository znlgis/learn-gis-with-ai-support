# -*- coding: utf-8 -*-
"""示例目录公共工具（只读共享）。

用法（在每集 run.py 中）：
    from pathlib import Path
    import sys
    REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
    sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
    import demo_utils as du

约定：本模块只提供路径、字体、读写与少量校验辅助，不隐藏业务逻辑。
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def find_repo_root(start: Path | None = None) -> Path:
    """向上查找同时包含 数据/ 与 视频文案/ 的仓库根。"""
    p = (Path(start) if start is not None else Path(__file__)).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / '数据').is_dir() and (cand / '视频文案').is_dir():
            return cand
    # 兜底：示例/_shared/demo_utils.py -> 上两级
    return Path(__file__).resolve().parents[2]


REPO_ROOT = find_repo_root()
DATA_DIR = REPO_ROOT / '数据'
EXAMPLES_DIR = REPO_ROOT / '示例'
SEASON_DIRS = {'第一季': '第一季', '第二季': '第二季'}

OSM_ATTRIBUTION = '© OpenStreetMap contributors（ODbL 1.0）'
SENTINEL_ATTRIBUTION = 'Copernicus Sentinel-2 L2A（免费开放，需署名）'
WORLDCOVER_ATTRIBUTION = 'ESA WorldCover 2021 v200（CC BY 4.0）'
SRTM_ATTRIBUTION = 'Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）'
NATURAL_EARTH_ATTRIBUTION = 'Natural Earth 110m（公有领域）'
USGS_ATTRIBUTION = 'USGS / NASA（公有领域）'
COLUMBUS_ATTRIBUTION = 'GeoDa Columbus（教学研究使用，引用 Anselin 1988；局部坐标，不作位置图）'
NGS_ATTRIBUTION = 'NOAA/NGS（CC0 1.0，华盛顿特区 NAD83/NAVD88）'
LIDAR_ATTRIBUTION = 'USGS 3DEP LiDAR（公有领域）'
DRONE_ATTRIBUTION = 'Brighton Beach 公开样例（pierotofy/drone_dataset_brighton_beach，BSD-2-Clause；图片未单列许可）'


def episode_dir(episode: str, season: str | None = None) -> Path:
    """返回某集示例目录，例如 示例/第一季/1-01。"""
    ep = str(episode)
    if season is None:
        season = '第一季' if ep.startswith('1-') else '第二季'
    return EXAMPLES_DIR / SEASON_DIRS[season] / ep


def data_path(*parts: str) -> Path:
    """返回 数据/ 下的绝对路径（只读使用）。"""
    return DATA_DIR.joinpath(*parts)


def rel_to_root(path: Path | str) -> str:
    """返回相对仓库根的 POSIX 风格路径。"""
    p = Path(path).resolve()
    try:
        return p.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def ensure_dir(path: Path | str) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_json(path: Path | str, obj: Any, indent: int = 2) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=indent, default=str), encoding='utf-8')
    return p


def read_json(path: Path | str) -> Any:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_csv(path: Path | str, rows: Iterable[Mapping[str, Any]], fieldnames: Sequence[str] | None = None) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    rows = list(rows)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with p.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(fieldnames), extrasaction='ignore')
        w.writeheader()
        for row in rows:
            w.writerow(row)
    return p


def write_text(path: Path | str, text: str) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    p.write_text(text, encoding='utf-8')
    return p


def sha256_file(path: Path | str, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(chunk_size), b''):
            h.update(chunk)
    return h.hexdigest()


def fmt_bytes(n: int | float) -> str:
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return f'{n:.1f} {unit}' if unit != 'B' else f'{int(n)} B'
        n /= 1024
    return f'{n:.1f} GB'


_CHECK_COUNT = 0


def check(condition: bool, message: str) -> None:
    """断言式自检；失败时抛 AssertionError，并在输出中明确标出。"""
    global _CHECK_COUNT
    if not condition:
        raise AssertionError(message)
    _CHECK_COUNT += 1
    print(f'[CHECK] PASS: {message}')


def check_count() -> int:
    """本进程内 du.check 已通过的数量（用于 summary 动态记录，避免硬编码）。"""
    return _CHECK_COUNT


def find_browser() -> Path | None:
    """查找可用 Chromium 系浏览器（Edge/Chrome/Chromium）。

    优先级：环境变量 EXAMPLE_BROWSER > EDGE_PATH > CHROME_PATH > 常见安装位置 > PATH。
    找不到返回 None；调用方应给出清晰提示或跳过浏览器增强步骤。
    """
    for var in ('EXAMPLE_BROWSER', 'EDGE_PATH', 'CHROME_PATH'):
        val = os.environ.get(var)
        if val and Path(val).expanduser().is_file():
            return Path(val).expanduser()
    candidates: list[Path] = []
    if os.name == 'nt':
        bases = [os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')]
        for base in bases:
            if base:
                candidates += [
                    Path(base) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
                    Path(base) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                ]
    elif sys.platform == 'darwin':
        candidates += [
            Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
            Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
            Path('/Applications/Chromium.app/Contents/MacOS/Chromium'),
        ]
    else:
        candidates += [Path('/usr/bin/google-chrome'), Path('/usr/bin/chromium'),
                       Path('/usr/bin/chromium-browser'), Path('/usr/bin/microsoft-edge')]
    for c in candidates:
        if c.is_file():
            return c
    for name in ('msedge', 'chrome', 'google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge'):
        exe = shutil.which(name)
        if exe:
            return Path(exe)
    return None


def setup_matplotlib():
    """配置无界面 matplotlib 与中文字体，返回 (plt, font_name)。"""
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    preferred = ['Microsoft YaHei', 'SimHei', 'Noto Sans SC', 'DengXian', 'SimSun', 'Arial Unicode MS']
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = next((name for name in preferred if name in available), 'DejaVu Sans')
    plt.rcParams['font.sans-serif'] = [chosen, 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False
    plt.rcParams['figure.dpi'] = 110
    plt.rcParams['savefig.dpi'] = 150
    plt.rcParams['savefig.bbox'] = 'tight'
    plt.rcParams['font.size'] = 10
    plt.rcParams['axes.titlesize'] = 13
    plt.rcParams['axes.spines.top'] = False
    plt.rcParams['axes.spines.right'] = False
    return plt, chosen


def add_figure_note(fig, text: str, y: float = 0.01, fontsize: int = 8, color: str = '#475569') -> None:
    """在图底部添加数据署名/边界说明。"""
    fig.text(0.01, y, text, ha='left', va='bottom', fontsize=fontsize, color=color)


def save_fig(fig, path: Path | str, dpi: int = 150, close: bool = True) -> Path:
    """保存 matplotlib 图并关闭。"""
    p = Path(path)
    ensure_dir(p.parent)
    fig.savefig(p, dpi=dpi, bbox_inches='tight', facecolor='white')
    if close:
        import matplotlib.pyplot as plt

        plt.close(fig)
    return p
