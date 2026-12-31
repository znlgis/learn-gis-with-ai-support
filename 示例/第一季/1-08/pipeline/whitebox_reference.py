# -*- coding: utf-8 -*-
"""步骤 6（环境前提）｜WhiteboxTools 流域提取参考脚本 —— 未在本机实跑。

本机未安装 whitebox_tools（shutil.which 返回 None），因此 run.py 不调用 Whitebox，
也不把本机 Python 参考实现（Priority-Flood + D8）的数字当作 Whitebox 输出。
本脚本仅作为装有 WhiteboxTools 环境时的可审查命令清单与调用模板。

安装与预演（目标环境）：
    pip install whitebox
    # 或下载 WhiteboxTools 可执行文件并加入 PATH
    python 示例/第一季/1-08/pipeline/whitebox_reference.py --whitebox whitebox_tools

说明：
- 参数以 whitebox_tools --run=<Tool> --help 为准；不同版本参数名可能不同。
- 输出写到本集 _wb_out/（运行后请自行清理）或指定 --outdir，不覆盖课程数据。
- 出口点应位于河道出口/边界出口，需结合河网或影像核对；建议先用白色参考实现
  的出口位置（DEM 第 0 行第 1335 列，约 840.3 m）核对。
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents
    if (p / '数据').is_dir() and (p / '视频文案').is_dir()
)
DEM = REPO_ROOT / '数据/04_DEM与地形/dem_dujiangyan_30m.tif'


def build_commands(whitebox: str, outdir: Path) -> list[list[str]]:
    out = outdir.as_posix().replace(str(REPO_ROOT.as_posix()) + '/', '')
    filled = f'{out}/dem_filled.tif'
    pointer = f'{out}/d8_pointer.tif'
    accum = f'{out}/d8_accum.tif'
    streams = f'{out}/streams.tif'
    watershed = f'{out}/watershed.tif'
    pour_pts = f'{out}/outlet.shp'  # 需先准备出口点 Shapefile（离开边界约 1-2 像元）
    dem_rel = DEM.relative_to(REPO_ROOT).as_posix()
    return [
        [whitebox, '--run=FillDepressions', f'--dem={dem_rel}', f'--output={filled}'],
        [whitebox, '--run=D8Pointer', f'--dem={filled}', f'--output={pointer}'],
        [whitebox, '--run=D8FlowAccumulation', f'--input={pointer}', f'--output={accum}', '--out_type=cells'],
        [whitebox, '--run=ExtractStreams', f'--flow_accum={accum}', f'--output={streams}', '--threshold=1000'],
        [whitebox, '--run=Watershed', f'--d8_pntr={pointer}', f'--pour_pts={pour_pts}', f'--output={watershed}'],
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--whitebox', default='whitebox_tools')
    ap.add_argument('--outdir', default=str(Path(__file__).resolve().parent.parent / '_wb_out'))
    ap.add_argument('--run', action='store_true', help='环境齐全时才加 --run 真正执行')
    args = ap.parse_args()
    outdir = Path(args.outdir)
    exe = shutil.which(args.whitebox)
    cmds = build_commands(args.whitebox, outdir)
    if not exe:
        print('[环境前提] 未找到 whitebox_tools；本机未安装，以下仅打印目标命令：')
        for c in cmds:
            print('  ' + ' '.join(c))
        print('提示：安装后先运行 whitebox_tools --run=FillDepressions --help 核对参数。')
        return 2
    if not args.run:
        print(f'[环境前提] 已找到 {exe}；未传 --run，仅打印命令（避免误写盘）：')
        for c in cmds:
            print('  ' + ' '.join(c))
        return 0
    outdir.mkdir(parents=True, exist_ok=True)
    for c in cmds:
        print('RUN', ' '.join(c))
        p = subprocess.run(c)
        if p.returncode != 0:
            print('命令失败，停止；请核对 --help 参数。')
            return p.returncode
    print('完成。请核对：填洼后洼地减少、流向合法编码、汇流累积与 Python 参考同量级。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
