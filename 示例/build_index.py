# -*- coding: utf-8 -*-
"""根据 示例/_shared/episodes_manifest.json 与各集 meta.json 生成 示例/README.md。

用法（仓库根目录）：
    python 示例/build_index.py
    python 示例/build_index.py --check    # 只检查 README 是否最新，不写入
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
EXAMPLES = ROOT / '示例'
MANIFEST = EXAMPLES / '_shared' / 'episodes_manifest.json'
README = EXAMPLES / 'README.md'

HEADER = """# 《跟着AI学GIS》两季 50 集示例与 Demo

> 本目录是《跟着AI学GIS》两季 50 集视频文案的配套示例集：每集一个独立目录，按该集文案的
> **演示步骤 / 本期数据与许可 / 作业与验收 / AI 翻车现场** 生成可运行、可复现的示例或 Demo，
> 统一使用课程 `数据/` 中的真实数据，运行产物写入各集 `outputs/`。

## 快速开始

```powershell
# 仓库根目录执行：运行某一集（以 1-01 为例）
python 示例/第一季/1-01/run.py

# 校验全部 50 集结构、元数据、产物与 README（不重新运行）
python 示例/verify_examples.py

# 重新运行全部 50 集（串行；可加 --jobs 4 并行，--season 第一季 限定一季）
python 示例/run_all.py
python 示例/run_all.py --jobs 4 --timeout 300 --report _tmp_plan/run_report.json

# 只校验/运行指定集
python 示例/verify_examples.py --ep 1-01,2-25 --run
python 示例/run_all.py --ep 1-01,2-25

# 重新生成本索引
python 示例/build_index.py
```

- 环境：Windows + PowerShell、Python 3.12（OSGeo4W，含 GDAL 3.13+ / geopandas / shapely / pyproj /
  scikit-learn / statsmodels / matplotlib / duckdb spatial 等）、PDAL 2.10+、Node.js 22+、Microsoft Edge（可选截图）。
  依赖清单见 [requirements.txt](requirements.txt)，编写契约见 [_shared/AUTHORING_SPEC.md](_shared/AUTHORING_SPEC.md)。
- 每集目录结构：`README.md`（步骤对照、实测结果、许可与边界）、`run.py`（一键复现入口）、
  `meta.json`（结构化元数据）、`outputs/`（真实运行产物）；按需附带 `site/`、`app/`、`pipeline/`、
  `sql/`、`config/`、`tests/` 等。
- 外部服务类集（PostGIS、GeoServer、ODM、Docker、Cesium 等）若本机不可用，均提供**可运行的本地等价实现**
  与目标工具配置/脚本，并在各集 README 与 `meta.json.unverified_external` 中如实标注“环境前提，未在本机实跑”。
- 所有示例仅用于教学演示，不构成测绘、规划、灾害、投资或法律依据；数据许可与署名要求见各集 README 与
  [数据 README](../数据/README.md)。

## 目录结构

```text
示例/
├─ README.md                  # 本索引
├─ requirements.txt           # Python 依赖清单
├─ _shared/                   # 公共工具 demo_utils.py、编写规范、集数清单
├─ verify_examples.py         # 结构/元数据/产物校验
├─ run_all.py                 # 批量运行入口
├─ build_index.py             # 生成本索引
├─ 第一季/1-01 ... 1-25/      # 第一季 25 集示例
└─ 第二季/2-01 ... 2-25/      # 第二季 25 集示例
```

## 50 集示例总览
"""

FOOTER = """
## 数据、许可与边界

- 所有示例只读取课程 `数据/`，不修改原始数据；数据来源、许可与逐文件哈希以
  [数据/README.md](../数据/README.md)、[数据/MANIFEST.csv](../数据/MANIFEST.csv) 与各目录 README 为准。
- 主要署名：© OpenStreetMap contributors（ODbL 1.0）；Copernicus Sentinel-2 L2A（免费开放，需署名）；
  ESA WorldCover 2021（CC BY 4.0）；Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；Natural Earth（公有领域）；
  USGS/NASA Landsat、USGS 地震目录与 LiDAR（公有领域）；NOAA/NGS（CC0 1.0）；GeoDa Columbus（教学研究使用，
  引用 Anselin 1988）；CesiumGS 3D Tiles Samples（CC0）；Khronos glTF（Box CC BY 4.0、Duck SCEA 1.0）；
  Brighton Beach 样例（pierotofy/drone_dataset_brighton_beach，BSD-2-Clause，图片未单列许可）。
- 已知边界：Columbus 为局部平面坐标，不作位置图；ST_B10 是亮度温度 K（非经发射率校正的 LST）；
  夜光原生约 500 m；NDVI 为单景年度值，不是严格变化检测；无人机为 Brighton Beach 18 张公开样例
  （非 100 张全量、无 GCP/RTK）；LiDAR 为美国马里兰小块（EPSG:3857）；IO LULC 2018/2023 已弃用，不在任何示例中使用。
- 视频文案中的外部工具（Docker、PostGIS、GeoServer、QGIS GUI、ODM、Cesium、WhiteboxTools、OSMnx 等）
  若本机未实测，示例均按“本地等价实现 + 预演配置/命令”处理，详见各集 README 的“外部环境与预演说明”。

## 校验与复现口径

- `python 示例/verify_examples.py` 检查：50 集目录齐全；每集含 README / 入口 / meta / outputs；
  meta 字段与集号、标题一致；outputs 与 data_used 路径真实存在；README 覆盖运行、步骤、实测结果、许可与边界；
  Python 语法、Markdown 相对链接、临时目录、个人绝对路径、占位符与禁止目录名等。
- `python 示例/run_all.py` 重新运行各集入口并记录耗时与退出码；失败集不会被静默忽略。
- 各集“实测结果”以本机实际运行 `run.py` 的真实输出为准（首次实测 2026-12-30，复审更新 2026-12-31），关键数字同时写入 `outputs/summary.json`；
  若与视频文案预期存在口径差异，会在该集 README 中说明。

---

*本索引由 `python 示例/build_index.py` 根据各集 `meta.json` 自动生成，请勿手工编辑表格；更新示例后请重新运行。*
"""


def load_data():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    eps = manifest['episodes']
    metas = {}
    for item in eps:
        d = EXAMPLES / item['season'] / item['episode']
        mp = d / 'meta.json'
        if mp.is_file():
            try:
                metas[item['episode']] = json.loads(mp.read_text(encoding='utf-8'))
            except Exception:
                metas[item['episode']] = None
        else:
            metas[item['episode']] = None
    return eps, metas


def esc(text: str) -> str:
    return str(text).replace('|', '\\|').replace('\n', ' ').strip()


def build_text(eps: list[dict], metas: dict) -> str:
    lines = [HEADER.rstrip()]
    for season in ('第一季', '第二季'):
        season_eps = [e for e in eps if e['season'] == season]
        done = sum(1 for e in season_eps if metas.get(e['episode']))
        lines += ['', f'### {season}（{done}/{len(season_eps)} 集已生成）', '',
                  '| 集数 | 主题 | 示例内容 | 入口与主要产物 | 实测状态 |',
                  '|---|---|---|---|---|']
        for item in season_eps:
            ep = item['episode']
            meta = metas.get(ep)
            if not meta:
                lines.append(f'| {ep} | {esc(item["title"])} | 待生成 | — | — |')
                continue
            script_link = f'../{item["script"]}'
            title = esc(meta.get('title', item['title']))
            summary = esc(meta.get('summary', ''))
            readme_rel = f'{season}/{ep}/README.md'
            entry = meta.get('entry', 'run.py')
            outs = meta.get('outputs', []) or []
            out_names = ', '.join(f'`{Path(str(o)).name}`' for o in outs[:4])
            if len(outs) > 4:
                out_names += f' 等 {len(outs)} 项'
            status = '✅ 已实测' if meta.get('verified') else '⚠️ 待实测'
            unv = meta.get('unverified_external') or []
            if unv:
                status += f'；外部预演 {len(unv)} 项'
            lines.append(
                f'| [{ep}](<{readme_rel}>) | [{title}](<{script_link}>) | {summary} | `python 示例/{season}/{ep}/{entry}`<br>{out_names} | {status} |'
            )
    lines += ['', FOOTER.strip(), '']
    return '\n'.join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='生成 示例/README.md')
    ap.add_argument('--check', action='store_true', help='只检查是否最新，不写文件')
    args = ap.parse_args(argv)
    eps, metas = load_data()
    text = build_text(eps, metas)
    old = README.read_text(encoding='utf-8') if README.is_file() else ''
    if args.check:
        if old != text:
            print('示例/README.md 不是最新，请运行 python 示例/build_index.py')
            return 1
        print('示例/README.md 已是最新')
        return 0
    README.write_text(text, encoding='utf-8')
    missing = [e['episode'] for e in eps if not metas.get(e['episode'])]
    print(f'written {README} ({len(text)} chars); episodes={len(eps)} ready={len(eps) - len(missing)} pending={len(missing)}')
    if missing:
        print('pending:', ', '.join(missing))
    return 0


if __name__ == '__main__':
    sys.exit(main())
